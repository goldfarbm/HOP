"""Single-snapshot YAML persistence with a process lock and atomic commits."""
import os

if os.name == 'posix':
    import fcntl
else:  # Windows
    import msvcrt
import tempfile
import time
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
import yaml
from .models import ValidationError, ConflictError, exact_keys, member_list, project_data, user_data
from .credentials import (AuthorizationError, LockedOutError, hash_password, verify_password,
                          dummy_verify, new_lockout, lockout_active, valid_lockout_structure,
                          _structure_ok, write_session_secret, LOCKOUT_MAX_FAILURES, LOCKOUT_SECONDS,
                          SECRET_NAME)

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / 'config'

# Windows contention bound for the write lock (seconds, wall clock). msvcrt.locking(LK_LOCK)
# gives up after ~10 s by itself; the retry loop below extends the wait, then raises a
# diagnostic instead of hanging forever. POSIX flock keeps its blocking semantics.
LOCK_TIMEOUT_SECONDS = 30.0

# Win32 codes for "genuinely absent": ERROR_FILE_NOT_FOUND (2) and
# ERROR_PATH_NOT_FOUND (3). Step 7 drill evidence: a missing leaf under a
# *reachable* share reports 2, while a dead host reports 53, a vanished
# network name 64, and a missing share 67 — so this set is what separates a
# fresh configuration from an unreachable one on Windows.
_ABSENT_WINERRORS = frozenset({2, 3})

class StrictLoader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise ValidationError('YAML aliases are not supported.')
        return super().compose_node(parent, index)


def mapping(loader, node, deep=False):
    result = {}
    for k, v in node.value:
        key = loader.construct_object(k, deep=deep)
        if not isinstance(key, str) or key in result:
            raise ValidationError('YAML keys must be unique strings.')
        result[key] = loader.construct_object(v, deep=deep)
    return result

StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)


def now():
    return datetime.now(timezone.utc).isoformat()


def validate_state(state):
    exact_keys(state, ['schema_version', 'revision', 'updated_at', 'projects', 'users'], 'Configuration')
    if type(state['schema_version']) is not int or state['schema_version'] not in (1, 2, 3):
        raise ValidationError('Unsupported configuration schema version.')
    if type(state['revision']) is not int or state['revision'] < 0:
        raise ValidationError('Invalid configuration revision.')
    ids = set()
    meta = {'id', 'status', 'created_at', 'updated_at', 'archived_at'}
    # Optional keys are newer additions that legacy records may lack: user `role`
    # (missing role reads as the `User` default) and project `members` (v3).
    for collection, fields, optional, identity in [
            ('projects', {'name','code','type','root','layout'}, {'members'}, 'code'),
            ('users', {'username','display_name','email','system_username'}, {'role'}, 'username')]:
        if not isinstance(state[collection], list):
            raise ValidationError(collection + ' must be a list.')
        names = set()
        user_extra = {'credentials', 'session_epoch', 'lockout'} if (collection == 'users' and state['schema_version'] in (2, 3)) else set()
        for record in state[collection]:
            # v2 user extras are optional keys: shell-only users may lack all three.
            if not isinstance(record, dict) or not (fields | meta).issubset(record) or not set(record).issubset(fields | meta | optional | user_extra):
                raise ValidationError(collection + ' record has missing or unknown fields.')
            if not isinstance(record['id'], str) or record['id'] in ids:
                raise ValidationError('Duplicate or invalid record ID.')
            ids.add(record['id'])
            if record['status'] not in ('active', 'archived'):
                raise ValidationError('Invalid archive status.')
            if (record['status'] == 'archived') != bool(record['archived_at']):
                raise ValidationError('Archive timestamp does not match status.')
            for field in ('created_at', 'updated_at'):
                if not isinstance(record[field], str):
                    raise ValidationError('Invalid timestamp.')
            data = {k: deepcopy(record[k]) for k in fields}
            if collection == 'projects':
                validated = project_data(data)
                if 'members' in record:
                    member_list(record['members'])
            else:
                if 'role' in record:
                    data['role'] = record['role']
                validated = user_data(data)
            if any(record[k] != v for k, v in validated.items() if k in record):
                raise ValidationError('Record contains non-normalized values.')
            if record[identity] in names:
                raise ValidationError('Duplicate ' + identity + ' (including archived records).')
            names.add(record[identity])
            if collection == 'users' and state['schema_version'] in (2, 3):
                if 'credentials' in record and not _structure_ok(record['credentials']):
                    raise ValidationError('Invalid credential structure in user record.')
                if 'session_epoch' in record and (type(record['session_epoch']) is not int or record['session_epoch'] < 0):
                    raise ValidationError('Invalid session epoch in user record.')
                if 'lockout' in record and not valid_lockout_structure(record['lockout']):
                    raise ValidationError('Invalid lockout state in user record.')
    return state


class ConfigRepository:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory else DEFAULT_CONFIG
        self.path = self.directory / 'state.yaml'

    @contextmanager
    def lock(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        with (self.directory / '.write.lock').open('a+') as handle:
            if os.name == 'posix':
                fcntl.flock(handle, fcntl.LOCK_EX)
            else:
                deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
                while True:
                    try:
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                        break
                    except OSError as exc:
                        if time.monotonic() >= deadline:
                            raise ValidationError(
                                'Cannot acquire the write lock ' + str(self.directory / '.write.lock') +
                                ' within ' + str(int(LOCK_TIMEOUT_SECONDS)) + ' seconds; another process '
                                'may be holding it or the directory is unreachable.') from exc
                        time.sleep(0.25)
            try:
                yield
            finally:
                if os.name == 'posix':
                    fcntl.flock(handle, fcntl.LOCK_UN)
                else:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

    def _config_absent(self):
        """Confirm the config directory is genuinely absent; raise when unreachable.

        On CPython 3.14+ ``Path.exists()`` swallows every OSError into
        ``False``; on 3.13 and earlier it re-raises everything outside its
        internal ignore-whitelist (CI pins 3.13 — verified: the swallow-vs-raise
        difference is interpreter-version dependent, not OS dependent). Either
        way, on Windows an unreachable UNC share (WinError 53/64/67, auth
        failures) must not be mistaken for a fresh install, so ``read()``
        routes both flavors here and the directory is re-probed with the Win32
        code inspected. Genuinely absent paths (WinError 2/3) keep returning a
        fresh state. POSIX behavior is deliberately unchanged on every version.
        """
        if os.name != 'nt':
            return
        try:
            self.directory.stat()
            return  # directory reachable; the state file itself is simply absent
        except OSError as exc:
            code = getattr(exc, 'winerror', None)
            if code is None:
                code = exc.errno
            if code in _ABSENT_WINERRORS:
                return
            raise ValidationError(
                'Configuration directory is unreachable or unavailable: '
                + str(self.directory) + ' (' + str(exc) + ')') from exc

    def read(self):
        try:
            state_present = self.path.exists()
        except OSError:
            if os.name != 'nt':
                raise  # POSIX behavior byte-identical on every interpreter version
            # Python <= 3.13 pathlib re-raises non-whitelisted errors from
            # exists() (3.14+ swallows them); route the raise-flavor into the
            # probe so unreachable-config detection is version-independent.
            state_present = False
        if not state_present:
            self._config_absent()  # raises when the directory is unreachable, not absent
            return {'schema_version': 1, 'revision': 0, 'updated_at': None, 'projects': [], 'users': []}
        try:
            if self.path.stat().st_size > 5_000_000:
                raise ValidationError('Configuration exceeds the 5 MB limit.')
            return validate_state(yaml.load(self.path.read_text(), Loader=StrictLoader))
        except (yaml.YAMLError, UnicodeError, RecursionError) as exc:
            raise ValidationError('Cannot read configuration YAML; restore a valid snapshot. ' + str(exc)) from exc

    def _atomic(self, path, content):
        fd, temporary = tempfile.mkstemp(prefix='.hop-', dir=str(path.parent))
        try:
            with os.fdopen(fd, 'w') as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
            # Directory fsync is best-effort: Windows denies O_RDONLY on directories.
            try:
                directory_fd = os.open(str(path.parent), os.O_RDONLY)
            except OSError:
                pass
            else:
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def mutate(self, expected_revision, operation):
        # expected_revision=None means last-write-wins under the exclusive lock;
        # the operation itself must re-validate against the state it receives.
        with self.lock():
            state = self.read()
            if expected_revision is not None and expected_revision != state['revision']:
                raise ConflictError('Configuration changed in another window. Reload the current record before saving again.')
            result = operation(state)
            # Capture the revision being replaced before incrementing. On
            # checked mutations this equals expected_revision (original
            # behavior); it also names the archive correctly when
            # expected_revision is None (last-write-wins bookkeeping).
            replaced_revision = state['revision']
            state['revision'] += 1
            state['updated_at'] = now()
            validate_state(state)
            content = yaml.safe_dump(state, sort_keys=False, allow_unicode=True)
            if len(content.encode()) > 5_000_000:
                raise ValidationError('Configuration exceeds the 5 MB limit.')
            if self.path.exists():
                history = self.directory / 'history'
                history.mkdir(exist_ok=True)
                self._atomic(history / ('revision-%06d.yaml' % replaced_revision), self.path.read_text())
            self._atomic(self.path, content)
            return deepcopy(result)

    def ensure_session_secret(self):
        """Create the session secret if it is missing, under the repository lock.

        The existence check and the write must be one critical section: two
        concurrent first-run requests must not each persist a different
        secret, or last write wins and the other writer's sessions break.
        """
        with self.lock():
            if not (self.directory / SECRET_NAME).exists():
                write_session_secret(self.directory)


class AdminService:
    def __init__(self, repository):
        self.repository = repository

    @staticmethod
    def _find_user(state, record_id):
        return next((r for r in state['users'] if r['id'] == record_id), None)

    @staticmethod
    def _bump_schema(state):
        """Raise the schema version when the state carries newer structures.

        v2 = user credentials; v3 = a user with the `User` role or a non-empty
        project membership list. The version never decreases, and legacy v1
        records (no role key) do not imply v3 on their own.
        """
        has_v3 = any(u.get('role') == 'User' for u in state['users']) or any(p.get('members') for p in state['projects'])
        has_v2 = has_v3 or any('credentials' in u for u in state['users'])
        state['schema_version'] = max(state['schema_version'], 3 if has_v3 else 2 if has_v2 else 1)

    def bootstrap_admin(self, username, display_name, password, revision):
        """First-run bootstrap: sole path to the first Administrator account."""
        validated = user_data({'username': username, 'display_name': display_name, 'email': '', 'system_username': '',
                               'role': 'Administrator'})
        credentials = hash_password(password)
        def apply(state):
            if any(r['status'] == 'active' for r in state['users']):
                raise ValidationError('An active user already exists; use the login form.')
            if any(r['username'] == validated['username'] for r in state['users']):
                raise ValidationError('Username is already reserved, including archived records.')
            stamp = now()
            record = {'id': str(uuid4()), 'status': 'active', 'created_at': stamp, 'updated_at': stamp, 'archived_at': None}
            record.update(validated)
            record['credentials'] = credentials
            record['session_epoch'] = 1
            state['users'].append(record)
            self._bump_schema(state)
            return record
        self.repository.ensure_session_secret()
        return self.repository.mutate(revision, apply)

    def set_password(self, record_id, password, revision):
        """Give a credential-less (shell-only) account a web password."""
        credentials = hash_password(password)
        def apply(state):
            record = self._find_user(state, record_id)
            if record is None:
                raise ValidationError('Record does not exist.')
            if record['status'] != 'active':
                raise ValidationError('Archived records are read-only.')
            if record.get('credentials'):
                raise ValidationError('This account already has a password; change it instead.')
            record['credentials'] = credentials
            record['session_epoch'] = int(record.get('session_epoch', 0)) + 1
            record['lockout'] = new_lockout()
            record['updated_at'] = now()
            self._bump_schema(state)
            return record
        self.repository.ensure_session_secret()
        return self.repository.mutate(revision, apply)

    def change_password(self, record_id, current, password, revision):
        def apply(state):
            record = self._find_user(state, record_id)
            if record is None:
                raise ValidationError('Record does not exist.')
            if record['status'] != 'active':
                raise ValidationError('Archived records are read-only.')
            if not record.get('credentials'):
                raise ValidationError('This account has no password; set one instead.')
            if not verify_password(record['credentials'], current):
                raise ValidationError('Current password is incorrect.')
            record['credentials'] = hash_password(password)
            record['session_epoch'] = int(record.get('session_epoch', 0)) + 1
            record['lockout'] = new_lockout()
            record['updated_at'] = now()
            self._bump_schema(state)
            return record
        self.repository.ensure_session_secret()
        return self.repository.mutate(revision, apply)

    def reset_password(self, record_id, password, revision):
        """Administrator override: replace a forgotten password without the current one.

        Credential-less accounts use set_password instead. Like change_password,
        revokes every session for the account and clears the lockout window.
        """
        def apply(state):
            record = self._find_user(state, record_id)
            if record is None:
                raise ValidationError('Record does not exist.')
            if record['status'] != 'active':
                raise ValidationError('Archived records are read-only.')
            if not record.get('credentials'):
                raise ValidationError('This account has no password; set one instead.')
            record['credentials'] = hash_password(password)
            record['session_epoch'] = int(record.get('session_epoch', 0)) + 1
            record['lockout'] = new_lockout()
            record['updated_at'] = now()
            self._bump_schema(state)
            return record
        self.repository.ensure_session_secret()
        return self.repository.mutate(revision, apply)

    def verify_login(self, username, password, clock=None):
        """Check credentials and maintain the lockout window. Returns the active user record."""
        clock = clock or datetime.now(timezone.utc)
        state = self.repository.read()
        record = next((r for r in state['users'] if r['status'] == 'active' and r['username'] == username), None)
        if record is not None and lockout_active(record.get('lockout'), clock):
            raise LockedOutError('Account is locked until ' + record['lockout']['locked_until'] +
                                 ' UTC; wait for the lockout window to expire before trying again.')
        if record is not None and record.get('credentials'):
            ok = verify_password(record['credentials'], password)
        else:
            dummy_verify()
            ok = False
        if not ok:
            # Only credential-bearing accounts have a lockout window to maintain;
            # unknown users and credential-less (shell-only) accounts are untracked.
            # Bookkeeping must never change the credential outcome: if a concurrent
            # writer wins the revision, the attempt is simply unrecorded.
            if record is not None and record.get('credentials'):
                try:
                    self._record_failure(username, clock)
                except ConflictError:
                    pass
            raise ValidationError('Invalid username or password.')
        if (record.get('lockout') or {}).get('failures'):
            try:
                self._record_success(record['id'])
            except ConflictError:
                pass
        return deepcopy(record)

    def _record_failure(self, username, clock):
        # No optimistic-revision check: the count must be evaluated against the
        # state current under the lock. This also prevents concurrent failed
        # logins from losing an increment.
        def apply(state):
            record = next((r for r in state['users'] if r['status'] == 'active' and r['username'] == username), None)
            if record is None:
                return None
            failures = int((record.get('lockout') or {}).get('failures', 0)) + 1
            locked_until = (clock + timedelta(seconds=LOCKOUT_SECONDS)).isoformat() if failures >= LOCKOUT_MAX_FAILURES else None
            record['lockout'] = {'failures': failures, 'locked_until': locked_until}
            record['updated_at'] = now()
            self._bump_schema(state)
            return record
        return self.repository.mutate(None, apply)

    def _record_success(self, record_id):
        def apply(state):
            record = self._find_user(state, record_id)
            if record is None or record['status'] != 'active':
                return None
            record['lockout'] = new_lockout()
            record['updated_at'] = now()
            self._bump_schema(state)
            return record
        return self.repository.mutate(None, apply)

    def _session_actor(self, state, record_id, expected_epoch):
        record = self._find_user(state, record_id)
        if record is None or record['status'] != 'active':
            raise AuthorizationError('This session is no longer valid; sign in again.')
        if record.get('session_epoch', 0) != expected_epoch:
            raise AuthorizationError('This session was revoked; sign in again.')
        return record

    def authorize(self, record_id, expected_epoch):
        """Re-check a session actor against the live record. Raises AuthorizationError."""
        return deepcopy(self._session_actor(self.repository.read(), record_id, expected_epoch))

    def authorize_project(self, record_id, expected_epoch, project_id):
        """Session-valid and (Administrator or a member of the named active project)."""
        state = self.repository.read()
        actor = self._session_actor(state, record_id, expected_epoch)
        if actor.get('role') != 'Administrator':
            project = next((p for p in state['projects'] if p['id'] == project_id), None)
            if (project is None or project['status'] != 'active'
                    or not any(m.get('user') == actor['id'] for m in project.get('members', []))):
                raise AuthorizationError('You do not have access to this project.')
        return deepcopy(actor)

    def save(self, collection, data, revision, record_id=None):
        if collection not in ('projects', 'users'):
            raise ValidationError('Unknown collection.')
        validated = project_data(deepcopy(data)) if collection == 'projects' else user_data(deepcopy(data))
        identity = 'code' if collection == 'projects' else 'username'
        def apply(state):
            existing = next((r for r in state[collection] if r['id'] == record_id), None)
            if record_id and not existing:
                raise ValidationError('Record does not exist.')
            if existing:
                if existing['status'] != 'active':
                    raise ValidationError('Archived records are read-only.')
                if existing[identity] != validated[identity]:
                    raise ValidationError(identity.capitalize() + ' is permanent and cannot be changed.')
            if any(r[identity] == validated[identity] and r['id'] != record_id for r in state[collection]):
                raise ValidationError(identity.capitalize() + ' is already reserved, including archived records.')
            # Mapping uniqueness is a save-time rule among *active* users (archiving
            # releases it); legacy configs created before this rule may still carry
            # ambiguity, which resolution degrades with its runtime diagnostic.
            if collection == 'users' and validated['system_username']:
                holder = next((r for r in state['users'] if r['id'] != record_id and r['status'] == 'active'
                               and r['system_username'] == validated['system_username']), None)
                if holder is not None:
                    raise ValidationError("System username is already mapped to active user '" + holder['username'] +
                                         "'; unmap it there first or choose another account.")
            stamp = now()
            if existing is None:
                existing = {'id': str(uuid4()), 'status': 'active', 'created_at': stamp, 'archived_at': None}
                state[collection].append(existing)
            existing.update(validated)
            existing['updated_at'] = stamp
            self._bump_schema(state)
            return existing
        return self.repository.mutate(revision, apply)

    def set_project_members(self, project_id, members, revision):
        """Assign project roles (supervisor/lead/artist) to active users; an empty list clears all."""
        validated = member_list(members)
        def apply(state):
            record = next((r for r in state['projects'] if r['id'] == project_id), None)
            if record is None:
                raise ValidationError('Record does not exist.')
            if record['status'] != 'active':
                raise ValidationError('Archived projects are read-only.')
            active_users = {u['id'] for u in state['users'] if u['status'] == 'active'}
            for entry in validated:
                if entry['user'] not in active_users:
                    raise ValidationError('Members must be active users.')
            record['members'] = [dict(entry) for entry in validated]
            record['updated_at'] = now()
            self._bump_schema(state)
            return record
        return self.repository.mutate(revision, apply)

    def archive(self, collection, record_id, revision):
        if collection not in ('projects', 'users'):
            raise ValidationError('Unknown collection.')
        def apply(state):
            record = next((r for r in state[collection] if r['id'] == record_id), None)
            if record is None:
                raise ValidationError('Record does not exist.')
            if record['status'] == 'archived':
                raise ValidationError('Record is already archived.')
            if collection == 'users':
                if all(other['status'] != 'active' for other in state['users'] if other['id'] != record_id):
                    raise ValidationError('The last active user cannot be archived; create another user first.')
            record.update(status='archived', archived_at=now(), updated_at=now())
            return record
        return self.repository.mutate(revision, apply)
