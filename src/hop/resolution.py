"""Read-only production context resolution against one configuration snapshot."""
from dataclasses import dataclass, field, asdict
from pathlib import Path
from string import Formatter
import re
from .exports import CONTEXTS, IDENTITY_VARIABLES, mappings, enabled_paths, default_mappings
from .models import ValidationError
from .layouts import allowed_tasks
from .discovery import discover
from .provisioning import contained, inspect, resolve, numeric


class ResolutionError(ValidationError):
    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code, self.details = code, details

    def to_dict(self):
        return dict(code=self.code, message=str(self), **self.details)


@dataclass(frozen=True)
class ResolveRequest:
    project: str
    asset: str = ''
    workspace: str = ''
    episode: str = ''
    sequence: str = ''
    shot: str = ''
    task: str = ''


@dataclass(frozen=True)
class CallerContext:
    username: str = ''
    system_username: str = ''
    environment: dict = field(default_factory=dict)
    managed_variables: tuple = ()


@dataclass
class EnvironmentDelta:
    set: dict
    unset: list
    managed_variables: list
    path_prepend: list = field(default_factory=list)


@dataclass
class ResolutionPlan:
    context: dict
    revision: int
    environment: EnvironmentDelta
    diagnostics: list

    def to_dict(self):
        return asdict(self)


def asset_code(layout, kind, number):
    if kind not in layout['asset_types']:
        raise ResolutionError('invalid_asset', 'Asset type is not configured.')
    return kind + numeric(number, layout['padding']['asset'], 'Asset number')


def pattern_regex(pattern, fields=None):
    parts, seen = [], set()
    for literal, name, _, _ in Formatter().parse(pattern):
        parts.append(re.escape(literal))
        if name:
            parts.append('(?P='+name+')' if name in seen else '(?P<'+name+'>'+((fields or {}).get(name, '[a-z][a-z0-9_-]*'))+')')
            seen.add(name)
    return re.compile(''.join(parts))


class Resolver:
    def __init__(self, repository):
        self.repository = repository

    def _project(self, state, identity):
        project = next((p for p in state['projects'] if identity in (p['id'], p['code']) and p['status']=='active'), None)
        if not project:
            raise ResolutionError('project_not_found', 'Select an active registered project.')
        return project

    def _root(self, project):
        root = Path(project['root'])
        anchor = resolve(root)
        if root.is_symlink() or anchor == Path(anchor.anchor):
            raise ResolutionError('invalid_root', 'Configure a real project directory, not a symlink or filesystem root.')
        if not inspect(root, anchor):
            raise ResolutionError('destination_missing', 'Project root does not exist.', path=root.as_posix())
        return root, anchor

    def _assets(self, project, root, anchor):
        """Walk only template depth; inspect containment before directory iteration."""
        pattern = project['layout']['patterns']['asset']
        types = '(?:'+'|'.join(re.escape(t) for t in project['layout']['asset_types'])+')'
        fields = dict(asset_type=types, asset_code=types+'[0-9]{'+str(project['layout']['padding']['asset'])+'}', asset_name='[a-z][a-z0-9_-]{0,63}')
        candidates = [root]
        for component in pattern.split('/'):
            regex = pattern_regex(component, fields)
            next_paths = []
            for base in candidates:
                contained(base, anchor)
                if not base.is_dir():
                    continue
                if '{' not in component:
                    entries = [base / component]
                else:
                    entries = sorted(base.iterdir())
                for entry in entries:
                    if regex.fullmatch(entry.name) and inspect(entry, anchor):
                        next_paths.append(entry)
            candidates = next_paths
        regex = pattern_regex(pattern, fields)
        assets = []
        for path in candidates:
            match = regex.fullmatch(path.relative_to(root).as_posix())
            if not match:
                continue
            values = match.groupdict()
            kind, code = values['asset_type'], values['asset_code']
            if kind not in project['layout']['asset_types']:
                continue
            if not re.fullmatch(re.escape(kind)+r'[0-9]{'+str(project['layout']['padding']['asset'])+'}', code):
                continue
            assets.append(dict(type=kind, code=code, name=values['asset_name'], path=path.as_posix()))
        return sorted(assets, key=lambda a:(a['code'], a['name'], a['path']))

    def list_projects(self):
        return [dict(id=p['id'], code=p['code'], name=p['name'], root=p['root'])
                for p in sorted(self.repository.read()['projects'], key=lambda p:p['code']) if p['status']=='active']

    def list_assets(self, project):
        try:
            state = self.repository.read()
            project = self._project(state, project)
            root, anchor = self._root(project)
            return self._assets(project, root, anchor)
        except ResolutionError:
            raise
        except (OSError, RuntimeError, ValidationError) as exc:
            raise ResolutionError('filesystem_or_configuration_error', str(exc)) from exc

    def list_structure(self, identity, kind, episode='', sequence=''):
        """List existing numeric contexts, with optional exact parent filters."""
        try:
            if kind not in ('episode', 'sequence', 'shot'):
                raise ResolutionError('invalid_request', 'Choose episode, sequence, or shot discovery.')
            project = self._project(self.repository.read(), identity)
            self._root(project)
            if project['type']=='film' and (episode or kind=='episode'):
                raise ResolutionError('invalid_request', 'Film projects do not have episodes.')
            if sequence and kind!='shot' or episode and kind=='episode':
                raise ResolutionError('invalid_request', 'Unsupported discovery filter.')
            filters = {}
            for key, raw in [('episode', episode), ('sequence', sequence)]:
                if raw: filters[key] = numeric(raw, project['layout']['padding'][key], key.capitalize())
            rows = discover(project, kind, filters)
            if kind=='sequence' and '{sequence}' not in project['layout']['patterns']['sequence']:
                rows = []
                seen = set()
                for shot in discover(project, 'shot', filters):
                    key = (shot.get('episode',''),shot['sequence'])
                    if key not in seen:
                        seen.add(key)
                        path = Path(project['root']) / project['layout']['patterns']['sequence'].format(**shot)
                        if inspect(path, resolve(Path(project['root']))):
                            rows.append(dict(episode=key[0], sequence=key[1], path=path.as_posix()))
            return rows
        except ResolutionError:
            raise
        except (OSError, RuntimeError, ValidationError) as exc:
            raise ResolutionError('filesystem_or_configuration_error', str(exc)) from exc

    def resolve(self, request, caller=None):
        try:
            return self._resolve(request, caller or CallerContext(), self.repository.read())
        except ResolutionError:
            raise
        except (OSError, RuntimeError, ValidationError) as exc:
            raise ResolutionError('filesystem_or_configuration_error', str(exc)) from exc

    def _resolve(self, request, caller, state):
        project = self._project(state, request.project)
        layout = project['layout']
        root, anchor = self._root(project)
        if request.asset and (request.episode or request.sequence or request.shot):
            raise ResolutionError('invalid_request', 'Asset and episode/sequence/shot requests cannot be combined.')
        if request.task and not (request.asset or request.shot):
            raise ResolutionError('invalid_request', 'A task requires an asset or a shot.')
        if request.task and request.workspace:
            raise ResolutionError('invalid_request', 'Asset tasks are independent of modeling workspace selection.')
        if request.shot and not request.sequence:
            raise ResolutionError('invalid_request', 'A shot requires a sequence.')
        if project['type']=='film' and request.episode:
            raise ResolutionError('invalid_request', 'Film projects do not have episodes.')
        if project['type']=='episodic' and (request.sequence or request.shot) and not request.episode:
            raise ResolutionError('invalid_request', 'An episodic sequence or shot requires an episode.')
        diagnostics = []
        active = [u for u in state['users'] if u['status']=='active']
        username = ''
        if caller.username:
            if not any(u['username']==caller.username for u in active):
                raise ResolutionError('inactive_user', 'Explicit username must identify an active HOP user.')
            username = caller.username
        elif caller.system_username:
            matches = [u for u in active if u['system_username']==caller.system_username]
            if len(matches)==1:
                username = matches[0]['username']
            else:
                diagnostics.append(dict(code='user_mapping_ambiguous' if matches else 'user_mapping_missing',
                                        message='No unique active OS-account mapping; shared workspace fallback is available.'))
        if username:
            # Roles milestone: an identified non-admin caller must be a member of the target project.
            record = next(u for u in active if u['username']==username)
            if record.get('role','User')!='Administrator' and not any(m.get('user')==record['id'] for m in project.get('members') or []):
                raise ResolutionError('no_access', 'This user is not a member of '+project['code']+'.')
        destination = root
        context = dict(kind='project', project=dict(id=project['id'], code=project['code'], name=project['name'], root=root.as_posix()),
                       username=username, destination=root.as_posix())
        exports = dict(PROJ_DIR=root.as_posix(), PROJECT_NAME=project['code'], CONDOR_PROJECT_NAME=project['code'])
        bases = {'project':root}
        if request.workspace and not request.asset:
            raise ResolutionError('invalid_request', 'A workspace requires an asset.')
        if request.asset:
            # A complete canonical code is required; shorthand is normalized by the CLI.
            if not any(re.fullmatch(re.escape(t)+r'[0-9]{'+str(layout['padding']['asset'])+'}', request.asset) for t in layout['asset_types']):
                raise ResolutionError('invalid_asset', 'Use a configured asset type and the full padded numeric code.')
            assets = self._assets(project, root, anchor)
            matches = [a for a in assets if a['code']==request.asset]
            if len(matches)!=1:
                raise ResolutionError('asset_ambiguous' if matches else 'asset_not_found',
                                      'Asset code must identify exactly one existing asset.',
                                      candidates=matches, suggestions=[a for a in assets if a['type'] in [t for t in layout['asset_types'] if request.asset.startswith(t)]])
            asset = matches[0]
            base = Path(asset['path'])
            shared = layout['patterns']['workspace']
            if not request.task:
                user_paths = {layout['patterns']['user_workspace'].format(username=u['username']) for u in active}
                if request.workspace and request.workspace not in user_paths | {shared}:
                    raise ResolutionError('invalid_workspace', 'Choose a configured shared workspace or an active user workspace.')
                candidates = [request.workspace] if request.workspace else []
                if username:
                    candidates.append(layout['patterns']['user_workspace'].format(username=username))
                candidates.append(shared)
                destination = None
                for workspace in dict.fromkeys(candidates):
                    path = base / workspace
                    if inspect(path, anchor):
                        destination = path
                        break
                    diagnostics.append(dict(code='workspace_missing', path=path.as_posix(), message='Workspace missing; trying fallback.'))
                if destination is None:
                    raise ResolutionError('destination_missing', 'No usable asset workspace exists.', diagnostics=diagnostics)
                bases['selected_workspace'] = destination
            shared_path = base / shared
            if inspect(shared_path, anchor):
                bases['shared_workspace'] = shared_path
                exports['MDL_MDL_DIR'] = shared_path.as_posix()
            else:
                diagnostics.append(dict(code='shared_workspace_missing', path=shared_path.as_posix(), message='Shared exports omitted.'))
            exports.update(ASSET_TYPE=asset['type'], ASSET_CODE=asset['code'], ASSET_NAME=asset['name'], ASSET_DIR=asset['path'])
            context.update(kind='asset', asset=asset)
            if request.task:
                if request.task not in allowed_tasks(layout, 'asset'):
                    raise ResolutionError('task_not_allowed', 'Task must be in the asset task list.')
                destination = base / layout['patterns'].get('asset_task', '{task}').format(task=request.task)
                if not inspect(destination, anchor):
                    raise ResolutionError('task_missing', 'Asset task directory does not exist.', path=destination.as_posix())
                bases['asset_task'] = destination
                context.update(kind='asset_task', task=dict(name=request.task, path=destination.as_posix(), scope='asset'))
            else:
                exports['MDL_DIR'] = destination.as_posix()
                context['workspace'] = destination.relative_to(base).as_posix()
        if request.episode or request.sequence or request.shot:
            values = {}
            for key in ('episode', 'sequence', 'shot'):
                raw = getattr(request, key)
                if raw:
                    try:
                        values[key] = numeric(raw, layout['padding'][key], key.capitalize())
                    except ValidationError as exc:
                        raise ResolutionError('invalid_identifier', str(exc)) from exc
            requested_scope = 'shot' if request.shot else 'sequence' if request.sequence else 'episode'
            for scope in ('episode', 'sequence', 'shot'):
                if scope not in values:
                    continue
                destination = root / layout['patterns'][scope].format(**values)
                if not inspect(destination, anchor):
                    if scope == requested_scope:
                        raise ResolutionError('destination_missing', scope.capitalize()+' directory does not exist.', path=destination.as_posix())
                    diagnostics.append(dict(code='parent_directory_missing', context=scope, path=destination.as_posix(), message='Parent context directory missing; its directory exports are omitted.'))
                    context[scope] = dict(id=values[scope], path=destination.as_posix())
                    if scope == 'episode': exports['EPD_ID'] = values[scope]
                    else: exports.update(SEQ_ID=values[scope], SEQ_CODE=values[scope])
                    continue
                bases[scope] = destination
                context.update(kind=scope)
                context[scope] = dict(id=values[scope], path=destination.as_posix())
                if scope == 'episode':
                    exports.update(EPD_ID=values['episode'], EPD_DIR=destination.as_posix())
                elif scope == 'sequence':
                    exports.update(SEQ_ID=values['sequence'], SEQ_CODE=values['sequence'], SEQ_DIR=destination.as_posix())
                else:
                    exports.update(SHOT_CODE=values['shot'], SHOT_ID=destination.name, SHOT_DIR=destination.as_posix())
            filters = {key:values[key] for key in ('episode','sequence') if key in values}
            if not request.shot:
                shots = discover(project, 'shot', filters)
                context['available_shots'] = shots
                if request.sequence and '{sequence}' not in layout['patterns']['sequence'] and not shots:
                    raise ResolutionError('sequence_not_found', 'No shots establish this sequence in the shared episode directory.')
                if not request.sequence:
                    sequences = discover(project, 'sequence', filters)
                    sequence_rows = sequences if '{sequence}' in layout['patterns']['sequence'] else shots
                    numbers = sorted({r['sequence'] for r in sequence_rows if 'sequence' in r}, key=int)
                    context['available_sequences'] = numbers
            if request.task:
                if request.task not in allowed_tasks(layout, 'shot'):
                    raise ResolutionError('task_not_allowed', 'Task must be in the shot task list.')
                destination = destination / layout['patterns']['task'].format(task=request.task)
                if not inspect(destination, anchor):
                    raise ResolutionError('task_missing', 'Shot task directory does not exist.', path=destination.as_posix())
                bases['shot_task'] = destination
                context.update(kind='shot_task', task=dict(name=request.task, path=destination.as_posix(), scope='shot'))
        rows = mappings(layout)
        for scope in CONTEXTS:
            if scope not in bases:
                continue
            base = bases[scope]
            enabled = enabled_paths(layout, scope)
            existing = set()
            for directory in sorted(enabled):
                path = base / directory
                if inspect(path, anchor):
                    existing.add(directory)
                else:
                    diagnostics.append(dict(code='directory_missing', context=scope, path=path.as_posix(), message='Configured directory missing; export omitted.'))
            for row in rows:
                if row['context']==scope and row['directory'] in existing:
                    exports[row['variable']] = (base / row['directory']).as_posix()
        settings = layout.get('environment_settings', [])
        for scope in CONTEXTS:
            if scope in bases or scope in context:
                for row in settings:
                    if row['context'] == scope:
                        exports[row['variable']] = row['value']
        if 'episode' in bases:
            exports['EPD_DIR'] = bases['episode'].as_posix()
        elif request.episode:
            exports.pop('EPD_DIR', None)
        # Task identity and destination overrides are required, not optional mappings.
        if request.task:
            exports.update(TASK_ID=request.task, TASK_DIR=destination.as_posix(),
                           HIP_DIR=destination.as_posix(), SCENES_DIR=destination.as_posix())
        owned = IDENTITY_VARIABLES | {r['variable'] for r in default_mappings()} | {r['variable'] for r in rows} | {r['variable'] for r in settings} | set(caller.managed_variables)
        context['destination'] = destination.as_posix()
        bin_path = root / 'bin'
        path_prepend = [bin_path.as_posix()] if 'bin' in enabled_paths(layout, 'project') and inspect(bin_path, anchor) else []
        return ResolutionPlan(context, state['revision'],
                              EnvironmentDelta(exports, sorted((owned & set(caller.environment)) - set(exports)), sorted(owned), path_prepend), diagnostics)
