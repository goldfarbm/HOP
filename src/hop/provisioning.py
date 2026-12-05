"""Read-only directory plans and explicit, resumable application.

POSIX uses dir-fd + O_NOFOLLOW walks; Windows builds swap in a component-wise
lstat walk that rejects symlinks and junctions (windows_plan Step 2).
"""
from dataclasses import asdict, dataclass, field
from pathlib import Path
import hashlib
import json
import os
import re
import stat
from .config_repository import AdminService
from .layouts import allowed_tasks
from .models import ValidationError, ConflictError, slug

KINDS = ('project', 'asset', 'workspace', 'episode', 'sequence', 'shot', 'asset_task', 'shot_task', 'task')

_REPARSE_POINT = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT; Windows symlinks and junctions both set it


def _is_reparse_point(info):
    """Windows-only: True for reparse points (junctions, symlinks, mounts)."""
    return bool(getattr(info, 'st_file_attributes', 0) & _REPARSE_POINT)

@dataclass(frozen=True)
class ProvisionRequest:
    project_id: str
    kind: str = 'project'
    asset_type: str = ''
    asset_number: str = ''
    asset_name: str = ''
    username: str = ''
    episode: str = ''
    sequence: str = ''
    shot: str = ''
    task: str = ''

@dataclass
class ProvisionPlan:
    request: ProvisionRequest
    revision: int
    root: str
    resolved_root: str
    destination: str
    paths: list
    existing: list
    conflicts: list
    configuration_hash: str

    def to_dict(self):
        return asdict(self)

@dataclass
class ProvisionReport:
    created: list = field(default_factory=list)
    skipped: list = field(default_factory=list)
    failed: list = field(default_factory=list)
    unattempted: list = field(default_factory=list)

    @property
    def success(self):
        return not self.failed

    def to_dict(self):
        return dict(success=self.success, **asdict(self))


def numeric(value, width, label):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]+', value):
        raise ValidationError(label + ' must contain only numeric digits.')
    if len(value) > width:
        raise ValidationError(label + ' exceeds the configured padding width.')
    return value.zfill(width)


def resolve(path):
    try:
        return path.resolve()
    except (OSError, RuntimeError) as exc:
        raise ValidationError('Cannot resolve path: ' + path.as_posix()) from exc


def contained(path, anchor):
    physical = resolve(path)
    if physical != anchor and anchor not in physical.parents:
        raise ValidationError('Path or symlink escapes project root: ' + path.as_posix())
    return physical


def inspect(path, anchor):
    contained(path, anchor)
    # lstat distinguishes missing entries from dangling links and unreadable paths.
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(info.st_mode) and not path.exists():
        raise ValidationError('Dangling symlink: ' + path.as_posix())
    if os.name == 'nt' and _is_reparse_point(info) and not path.exists():
        # A junction is a directory to the OS but dangles like a symlink;
        # existing junctions are containment-checked by contained() above.
        raise ValidationError('Dangling junction: ' + path.as_posix())
    if not path.is_dir():
        raise ValidationError('A non-directory occupies the requested path: ' + path.as_posix())
    return True


class Provisioner:
    def __init__(self, repository):
        self.repository = repository

    def plan(self, request):
        return self._plan(request, self.repository.read())

    def _plan(self, request, state):
        if request.kind not in KINDS:
            raise ValidationError('Unknown directory request.')
        project = next((p for p in state['projects'] if p['id'] == request.project_id), None)
        if not project or project['status'] != 'active':
            raise ValidationError('Select an active project.')
        layout = project['layout']; patterns = layout['patterns']
        root = Path(project['root']); anchor = resolve(root)
        if root.is_symlink():
            raise ValidationError('Project root itself must not be a symlink; configure its real directory instead.')
        if os.name == 'nt':
            # Windows junctions are not symlinks to is_symlink(); catch them here.
            try:
                root_info = root.lstat()
            except OSError:
                root_info = None
            if root_info is not None and _is_reparse_point(root_info):
                raise ValidationError('Project root itself must not be a symlink or junction; configure its real directory instead.')
        if anchor == Path(anchor.anchor):
            raise ValidationError('The filesystem root cannot be a project root.')
        disabled = set(layout['disabled_directories'])
        conflicts = []
        paths = set()
        def enabled(group):
            return [p for p in layout['directories'].get(group, []) if group + ':' + p not in disabled]
        def add(path):
            if path != root and root not in path.parents:
                raise ValidationError('Requested path is outside project root.')
            while True:
                paths.add(path)
                if path == root: break
                path = path.parent
        def subtree(base, group):
            add(base)
            for entry in enabled(group): add(base / entry)
            for mount, shared in [('rndr','render'),('textures','textures')]:
                if group not in ('workspace','shot') or (shared == 'textures' and group != 'workspace'):
                    continue
                if mount in enabled(group):
                    for entry in enabled(shared): add(base / mount / entry)
        scaffold = [root] + [root / p for p in enabled('project')]
        if request.kind != 'project':
            for path in scaffold:
                try:
                    if not inspect(path, anchor):
                        conflicts.append('Create or repair the project scaffold first: ' + path.as_posix())
                except (ValidationError, OSError) as exc: conflicts.append(str(exc))
        else:
            # Do not manufacture missing mount points/ancestors outside the root.
            if not root.parent.is_dir():
                conflicts.append('Project root parent must already exist (check mounted storage): ' + root.parent.as_posix())
        values = {}
        destination = root
        if request.kind == 'project':
            for path in scaffold: add(path)
        elif request.kind in ('asset','workspace','asset_task'):
            if request.asset_type not in layout['asset_types']:
                raise ValidationError('Asset type must be configured for this project.')
            number = numeric(request.asset_number, layout['padding']['asset'], 'Asset number')
            name = slug(request.asset_name, 'Asset name')
            values.update(asset_type=request.asset_type, asset_code=request.asset_type+number, asset_name=name)
            asset = root / patterns['asset'].format(**values)
            # Search the configured asset pattern with only the descriptive name variable.
            glob_values = dict(values, asset_name='*')
            glob_pattern = patterns['asset'].format(**glob_values)
            search_base = root
            for part in Path(glob_pattern).parts:
                if '*' in part: break
                search_base = search_base / part
            try:
                contained(search_base, anchor)
                for candidate in root.glob(glob_pattern):
                    contained(candidate, anchor)
                    if candidate != asset:
                        conflicts.append('Asset code already has another name: ' + candidate.as_posix())
            except (ValidationError, OSError) as exc: conflicts.append(str(exc))
            if request.kind == 'asset':
                destination = asset / patterns['workspace']
            elif request.kind == 'asset_task':
                if request.task not in allowed_tasks(layout, 'asset'):
                    raise ValidationError('Task must be in the asset task list.')
                if not inspect(asset, anchor):
                    conflicts.append('Create the asset first: ' + asset.as_posix())
                destination = asset / patterns.get('asset_task', '{task}').format(task=request.task)
            else:
                if not any(u['username']==request.username and u['status']=='active' for u in state['users']):
                    raise ValidationError('User workspace requires an active HOP user.')
                try:
                    if not inspect(asset / patterns['workspace'], anchor):
                        conflicts.append('Create the asset and shared workspace first: ' + asset.as_posix())
                except (ValidationError, OSError) as exc: conflicts.append(str(exc))
                destination = asset / patterns['user_workspace'].format(username=request.username)
            if request.kind == 'asset_task': subtree(destination, 'asset_task')
            else: subtree(destination, 'workspace')
        else:
            if request.kind == 'episode' and project['type'] != 'episodic':
                raise ValidationError('Film projects do not have episodes.')
            if project['type'] == 'episodic':
                values['episode'] = numeric(request.episode, layout['padding']['episode'], 'Episode')
            if request.kind != 'episode':
                values['sequence'] = numeric(request.sequence, layout['padding']['sequence'], 'Sequence')
            if request.kind in ('shot','task','shot_task'):
                values['shot'] = numeric(request.shot, layout['padding']['shot'], 'Shot')
            destination = root / patterns['episode' if request.kind=='episode' else 'sequence' if request.kind=='sequence' else 'shot'].format(**values)
            if request.kind in ('task', 'shot_task'):
                if request.task not in allowed_tasks(layout, 'shot'):
                    raise ValidationError('Task must be in the shot task list.')
                try:
                    if not inspect(destination, anchor):
                        conflicts.append('Create the shot first: ' + destination.as_posix())
                except (ValidationError, OSError) as exc: conflicts.append(str(exc))
                destination = destination / patterns['task'].format(task=request.task)
                subtree(destination, 'shot_task')
            elif request.kind == 'shot': subtree(destination, 'shot')
            else: subtree(destination, request.kind)
        ordered = sorted(paths, key=lambda p:(len(p.parts),p.as_posix()))
        existing = []
        for path in ordered:
            try:
                if inspect(path, anchor): existing.append(path.as_posix())
            except (ValidationError, OSError) as exc: conflicts.append(str(exc))
        fingerprint = hashlib.sha256(json.dumps(state,sort_keys=True).encode()).hexdigest()
        return ProvisionPlan(request,state['revision'],root.as_posix(),anchor.as_posix(),destination.as_posix(),
                             [p.as_posix() for p in ordered],existing,list(dict.fromkeys(conflicts)),fingerprint)

    def apply(self, plan, actor=None):
        """Rebuild from the request; never trust serialized caller-supplied paths.

        When ``actor`` (a ``record_id, session_epoch`` pair) is supplied, the admin
        is re-authorized inside the apply lock — permissions may have changed since
        the preview was signed. Local CLI callers pass no actor (local-control).
        """
        with self.repository.lock():
            if actor is not None:
                AdminService(self.repository).authorize(*actor)
            current = self._plan(plan.request, self.repository.read())
            if (current.revision != plan.revision or current.configuration_hash != plan.configuration_hash
                or current.resolved_root != plan.resolved_root or current.paths != plan.paths):
                raise ConflictError('Configuration or root changed. Generate a new preview.')
            if current.conflicts:
                raise ConflictError('Creation blocked: ' + '; '.join(current.conflicts))
            report = ProvisionReport()
            anchor = Path(current.resolved_root)
            for index, raw in enumerate(current.paths):
                try:
                    # Check lexical targets each time; operate using directory descriptors
                    # with O_NOFOLLOW so a symlink swap cannot redirect mkdir.
                    path = Path(raw)
                    if resolve(Path(current.root)) != anchor:
                        raise ValidationError('Project root changed during creation.')
                    physical = contained(path, anchor)
                    made = self._mkdir(physical)
                    (report.created if made else report.skipped).append(raw)
                except (OSError, ValidationError, RuntimeError) as exc:
                    report.failed.append({'path':raw, 'error':str(exc)})
                    report.unattempted = current.paths[index+1:]
                    break
            return report

    @staticmethod
    def _mkdir(path):
        """Open existing canonical ancestors without following symlinks."""
        if os.name == 'nt':
            return _mkdir_windows(path)
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        fd = os.open(path.anchor, flags)
        try:
            for part in path.parent.parts[1:]:
                next_fd = os.open(part, flags, dir_fd=fd)
                os.close(fd); fd = next_fd
            try:
                os.mkdir(path.name, dir_fd=fd)  # default mode filtered by umask; no chmod/chown
                return True
            except FileExistsError:
                info = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
                if not stat.S_ISDIR(info.st_mode):
                    raise ValidationError('Path changed to a non-directory: ' + path.as_posix())
                return False
        finally:
            os.close(fd)


def _mkdir_windows(path):
    """Windows counterpart of Provisioner._mkdir: no O_NOFOLLOW/dir_fd available.

    Each ancestor is lstat-checked instead, so a symlink or junction swapped into
    the chain is rejected rather than followed (the dir_fd race guard's Windows
    equivalent; a residual TOCTOU window remains, bounded by the caller's
    repository lock and the contained() re-check). Drive roots ('C:\\') cannot be
    links and are not checked; UNC anchors are. An existing final entry gets the
    same lstat non-directory check as the POSIX branch — reparse points count as
    non-directories there, matching how the POSIX branch treats symlinks.
    """
    walked = path.anchor
    if len(walked) > 3:  # UNC anchor ('\\\\srv\\share\\'); 'X:\\' drive roots are skipped
        info = os.lstat(walked)
        if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info):
            raise ValidationError('Symlink or junction in path: ' + walked)
    for part in path.parts[1:-1]:
        walked = os.path.join(walked, part)
        info = os.lstat(walked)
        if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info):
            raise ValidationError('Symlink or junction in path: ' + walked)
    try:
        os.mkdir(path)
        return True
    except FileExistsError:
        info = os.lstat(path)
        if not stat.S_ISDIR(info.st_mode) or _is_reparse_point(info):
            raise ValidationError('Path changed to a non-directory: ' + path.as_posix())
        return False
