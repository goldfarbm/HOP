"""Read-only, layout-scoped adoption audit; never imports or executes legacy code."""
from pathlib import Path
from string import Formatter
import re
from .layouts import allowed_tasks
from .models import ValidationError
from .provisioning import inspect, resolve
from .resolution import Resolver


def check_project(repository, identity):
    state = repository.read()
    project = Resolver(repository)._project(state, identity)
    root = Path(project['root'])
    layout = project['layout']
    anchor = resolve(root)
    if root.is_symlink() or anchor == Path(anchor.anchor):
        raise ValidationError('Configure a real project root, not a symlink or filesystem root.')
    issues, checked, entities = [], set(), {}

    def issue(code, path, message):
        row = dict(code=code, path=str(path), message=message)
        if row not in issues:
            issues.append(row)

    def directory(path, required=True):
        checked.add(str(path))
        try:
            exists = inspect(path, anchor)
            if not exists and required:
                issue('directory_missing', path, 'Enabled configured directory is missing.')
            return exists
        except (ValidationError, OSError) as exc:
            issue('directory_conflict', path, str(exc))
            return False

    disabled = set(layout['disabled_directories'])
    def enabled(group):
        return [p for p in layout['directories'].get(group, []) if group+':'+p not in disabled]

    def subtree(base, group):
        if not directory(base):
            return
        for entry in enabled(group):
            directory(base / entry)
        if group in ('workspace', 'shot') and 'rndr' in enabled(group):
            for entry in enabled('render'):
                directory(base / 'rndr' / entry)
        if group == 'workspace' and 'textures' in enabled(group):
            for entry in enabled('textures'):
                directory(base / 'textures' / entry)

    def scan(base, pattern, constraints):
        """Walk only configured pattern components, checking containment before descent."""
        if not pattern:
            return []
        rows = [(base, {})]
        for component in pattern.split('/'):
            next_rows = []
            for parent, values in rows:
                if not directory(parent, required=False):
                    continue
                chunks, names = [], set()
                for literal, field, _, _ in Formatter().parse(component):
                    chunks.append(re.escape(literal))
                    if field:
                        if field in values:
                            chunks.append(re.escape(values[field]))
                        elif field in names:
                            chunks.append('(?P='+field+')')
                        else:
                            chunks.append('(?P<'+field+'>'+constraints[field]+')')
                            names.add(field)
                regex = re.compile(''.join(chunks))
                try:
                    candidates = sorted(parent.iterdir()) if '{' in component else [parent/component]
                    for path in candidates:
                        match = regex.fullmatch(path.name)
                        if not match:
                            # Only directory-like entries at entity naming positions matter.
                            if path.is_symlink() or path.is_dir():
                                issue('name_mismatch', path, 'Directory does not match configured pattern: '+pattern)
                            continue
                        if directory(path, required=False):
                            next_rows.append((path, dict(values, **match.groupdict())))
                except OSError as exc:
                    issue('directory_conflict', parent, str(exc))
            rows = next_rows
        return rows

    subtree(root, 'project')
    constraints = {name: '[0-9]{'+str(width)+'}' for name, width in layout['padding'].items()}
    types = '(?:'+'|'.join(re.escape(t) for t in layout['asset_types'])+')'
    constraints.update(asset_type=types, asset_code=types+'[0-9]{'+str(layout['padding']['asset'])+'}',
                       asset_name='[a-z][a-z0-9_-]{0,63}')
    assets = scan(root, layout['patterns']['asset'], constraints)
    codes = set()
    for path, values in assets:
        code = values['asset_code']
        if code[:-layout['padding']['asset']] != values['asset_type'] or code in codes:
            issue('asset_identity_mismatch', path, 'Asset code must match its type and be unique within the project.')
        codes.add(code)
        subtree(path / layout['patterns']['workspace'], 'workspace')
        for user in state['users']:
            if user['status'] == 'active':
                workspace = path / layout['patterns']['user_workspace'].format(username=user['username'])
                if directory(workspace, required=False):
                    subtree(workspace, 'workspace')
        for task in allowed_tasks(layout, 'asset'):
            target = path / layout['patterns'].get('asset_task', '{task}').format(task=task)
            if directory(target, required=False):
                subtree(target, 'asset_task')
    entities['asset'] = len(assets)
    for kind in ('episode', 'sequence', 'shot'):
        rows = scan(root, layout['patterns'][kind], constraints)
        entities[kind] = len(rows)
        for path, _ in rows:
            subtree(path, kind)
            if kind == 'shot':
                for task in allowed_tasks(layout, 'shot'):
                    target = path / layout['patterns']['task'].format(task=task)
                    if directory(target, required=False):
                        subtree(target, 'shot_task')
    return dict(project=project['code'], revision=state['revision'], root=str(root),
                compatible=not issues, checked_directories=len(checked), entities=entities,
                issues=sorted(issues, key=lambda row: (row['path'], row['code'])),
                scope='Configured scaffold and discoverable entities; existing active-user workspaces and allowed tasks only. Unrelated content is not inventoried.')
