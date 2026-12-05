"""Shared validation for browser forms, services, and persisted YAML."""
import os
import re
from string import Formatter
from .layouts import starter
from .environment import variable_name, literal_reserved
from .exports import CONTEXTS, IDENTITY_VARIABLES, NEW_GROUPS
from .paths import is_valid_posix_root, is_valid_windows_root, normalize_root

class ValidationError(ValueError):
    pass

class ConflictError(ValidationError):
    pass


def text(value, label, required=True, maximum=200):
    if not isinstance(value, str):
        raise ValidationError(label + ' must be text.')
    value = value.strip()
    if (required and not value) or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValidationError(label + ' is empty, too long, or contains control characters.')
    return value


def slug(value, label):
    value = text(value, label, maximum=64)
    if not re.fullmatch(r'[a-z][a-z0-9_-]*', value):
        raise ValidationError(label + ' must start with a lowercase letter and contain only lowercase letters, numbers, hyphens, or underscores.')
    return value


def relative(value, label, fields=()):
    value = text(value, label, maximum=300)
    if value.startswith('/') or '\\' in value or any(p in ('', '.', '..') for p in value.split('/')):
        raise ValidationError(label + ' must be a relative path without empty, dot, or parent components.')
    try:
        for _, field, spec, conv in Formatter().parse(value):
            if field is not None and (field not in fields or spec or conv):
                raise ValidationError(label + ' contains an unsupported placeholder.')
    except ValueError as exc:
        raise ValidationError(label + ': invalid template syntax.') from exc
    # Literal names are deliberately constrained for portable directory templates.
    stripped = re.sub(r'\{[a-z_]+\}', 'value', value)
    if not re.fullmatch(r'[A-Za-z0-9_./ -]+', stripped):
        raise ValidationError(label + ' contains unsupported path characters.')
    return value


def exact_keys(value, keys, label):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValidationError(label + ' has missing or unknown fields.')


def validate_layout(value, kind):
    base = starter(kind)
    # The optional field keeps existing schema-1 snapshots readable without writes.
    keys = set(base)
    if isinstance(value, dict) and 'environment_settings' not in value:
        keys.remove('environment_settings')
    if isinstance(value, dict) and 'export_mappings' not in value:
        keys.remove('export_mappings')
    if isinstance(value, dict) and 'tasks' in value:
        keys -= {'asset_tasks', 'shot_tasks'}
        keys.add('tasks')
    exact_keys(value, keys, 'Layout')
    if value['template_id'] != base['template_id'] or value['template_revision'] != 1 or value['project_type'] != kind:
        raise ValidationError('Layout template reference does not match the project type.')
    value['name'] = text(value['name'], 'Layout name')
    pattern_keys = set(base['patterns'])
    if isinstance(value['patterns'], dict) and 'asset_task' not in value['patterns']:
        pattern_keys.remove('asset_task')
    exact_keys(value['patterns'], pattern_keys, 'Naming patterns')
    allowed = {
        'asset': {'asset_type', 'asset_code', 'asset_name'}, 'episode': {'episode'},
        'sequence': {'episode', 'sequence'} if kind == 'episodic' else {'sequence'},
        'shot': {'episode', 'sequence', 'shot'} if kind == 'episodic' else {'sequence', 'shot'},
        'workspace': set(), 'user_workspace': {'username'}, 'task': {'task'}, 'asset_task': {'task'},
    }
    required = {'asset': {'asset_type', 'asset_code', 'asset_name'}, 'shot': allowed['shot'],
                'user_workspace': {'username'}, 'task': {'task'}, 'asset_task': {'task'},
                'sequence': {'episode'} if kind == 'episodic' else {'sequence'}, 'episode': {'episode'}}
    for key, path in value['patterns'].items():
        if key == 'episode' and kind == 'film':
            if path != '':
                raise ValidationError('Film layouts do not have an episode pattern.')
            continue
        relative(path, key + ' pattern', allowed[key])
        present = {field for _, field, _, _ in Formatter().parse(path) if field}
        if not required.get(key, set()).issubset(present):
            raise ValidationError(key + ' pattern is missing a required placeholder.')
    if value['patterns']['workspace'] == value['patterns']['user_workspace']:
        raise ValidationError('Shared and user workspace patterns must differ.')
    exact_keys(value['padding'], base['padding'], 'Padding')
    for number in value['padding'].values():
        if type(number) is not int or not 1 <= number <= 12:
            raise ValidationError('Padding must be an integer from 1 to 12.')
    for key in (('asset_types', 'tasks') if 'tasks' in value else ('asset_types', 'asset_tasks', 'shot_tasks')):
        items = value[key]
        if not isinstance(items, list) or len(items) > 100 or (key == 'asset_types' and not items):
            raise ValidationError(key + ' must be a list (asset types cannot be empty).')
        for item in items:
            slug(item, key)
        if len(items) != len(set(items)):
            raise ValidationError(key + ' contains duplicate names.')
    groups = set(base['directories'])
    if isinstance(value['directories'], dict):
        groups -= {key for key in NEW_GROUPS if key not in value['directories']}
    exact_keys(value['directories'], groups, 'Directory groups')
    all_entries = set()
    for group, paths in value['directories'].items():
        if not isinstance(paths, list) or len(paths) > 200:
            raise ValidationError('Directory groups must be lists with at most 200 entries.')
        for path in paths:
            relative(path, group + ' directory')
            all_entries.add(group + ':' + path)
        if len(paths) != len(set(paths)):
            raise ValidationError(group + ' contains duplicate paths.')
    disabled = value['disabled_directories']
    if not isinstance(disabled, list) or any(not isinstance(x, str) for x in disabled) or not set(disabled).issubset(all_entries):
        raise ValidationError('Disabled directories must reference defined directory entries.')
    if len(disabled) != len(set(disabled)):
        raise ValidationError('Disabled directories contain duplicates.')
    # Avoid ambiguous parent disable semantics for the provisioning consumer.
    for entry in disabled:
        if any(other.startswith(entry + '/') and other not in disabled for other in all_entries):
            raise ValidationError('Disable child directories too when disabling their parent: ' + entry)
    if 'export_mappings' in value:
        rows = value['export_mappings']
        if not isinstance(rows, list) or len(rows) > 300:
            raise ValidationError('Export mappings must be a list with at most 300 entries.')
        for row in rows:
            exact_keys(row, ['variable', 'directory', 'context'], 'Export mapping')
            variable = row['variable']
            # Directory-only namespace excludes search-path, loader, and shell controls.
            if (not isinstance(variable, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]*_DIR', variable)
                or len(variable) > 100 or variable in IDENTITY_VARIABLES
                or variable.startswith(('HOUDINI', 'HFS', 'HSITE', 'HOUDINICUSTOM'))):
                raise ValidationError('Export variable must be a non-reserved uppercase directory name ending in _DIR; Houdini custom paths require Packages.')
            if row['context'] not in CONTEXTS:
                raise ValidationError('Unknown export context.')
            if row['directory'] != '.':
                relative(row['directory'], 'Export directory')
    settings = value.get('environment_settings', [])
    if not isinstance(settings, list) or len(settings) > 300:
        raise ValidationError('Environment settings must be a list with at most 300 entries.')
    for row in settings:
        exact_keys(row, ['context', 'variable', 'value'], 'Environment setting')
        if row['context'] not in CONTEXTS:
            raise ValidationError('Unknown environment setting context.')
        if not variable_name(row['variable']) or literal_reserved(row['variable'], value):
            raise ValidationError('Environment variable must be uppercase and non-reserved; shell controls, directory/identity exports, PATH, and Houdini settings are reserved.')
        if not isinstance(row['value'], str) or len(row['value']) > 8192 or '\x00' in row['value']:
            raise ValidationError('Environment value must be literal text of at most 8192 characters without NUL.')
    return value


def project_data(data):
    exact_keys(data, ['name', 'code', 'type', 'root', 'layout'], 'Project')
    kind = data['type']
    if kind not in ('film', 'episodic'):
        raise ValidationError('Project type must be film or episodic.')
    root = text(data['root'], 'Root directory', maximum=1000)
    # Root dialects are platform-gated (windows_plan decisions #2/#3/#5): POSIX
    # builds keep the historical rule byte-for-byte; Windows builds additionally
    # accept drive-absolute and UNC roots and store the canonical slash form.
    windows = os.name == 'nt'
    if not (is_valid_windows_root(root) if windows else is_valid_posix_root(root)):
        raise ValidationError('Root directory must be an absolute path without parent traversal.')
    if windows:
        root = normalize_root(root)
    return {'name': text(data['name'], 'Project name'), 'code': slug(data['code'], 'Project code'),
            'type': kind, 'root': root, 'layout': validate_layout(data['layout'], kind)}


USER_ROLES = ('Administrator', 'User')
PROJECT_ROLES = ('supervisor', 'lead', 'artist')


def member_list(members):
    """Validate a project membership list; one entry per user, known project roles."""
    if not isinstance(members, list) or len(members) > 100:
        raise ValidationError('Members must be a list of at most 100 entries.')
    seen = set()
    for entry in members:
        if not isinstance(entry, dict) or set(entry) != {'user', 'role'}:
            raise ValidationError('Each membership needs a user and a role.')
        if type(entry['user']) is not str or not entry['user'] or entry['user'] in seen:
            raise ValidationError('Each user can appear at most once per project.')
        if entry['role'] not in PROJECT_ROLES:
            raise ValidationError('Project role must be supervisor, lead, or artist.')
        seen.add(entry['user'])
    return [{'user': entry['user'], 'role': entry['role']} for entry in members]


def user_data(data):
    keys = ['username', 'display_name', 'email', 'system_username']
    if 'role' in data:
        keys.append('role')
    exact_keys(data, keys, 'User')
    role = data.get('role', 'User')
    if role not in USER_ROLES:
        raise ValidationError('Role must be Administrator or User.')
    email = text(data['email'], 'Email', False)
    if email and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        raise ValidationError('Enter a valid contact email or leave it blank.')
    system = text(data['system_username'], 'System username', False, 64)
    if system and not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.-]*', system):
        raise ValidationError('System username contains unsupported characters.')
    return {'username': slug(data['username'], 'Username'), 'display_name': text(data['display_name'], 'Display name'),
            'email': email, 'system_username': system, 'role': role}
