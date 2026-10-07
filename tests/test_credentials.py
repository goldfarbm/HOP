"""Step 1: credentials, admin auth service methods, lockout, sessions, v1 compat."""
import re
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest
import yaml
from hop.config_repository import ConfigRepository, AdminService
from hop.credentials import (AuthorizationError, LockedOutError, hash_password, verify_password,
                             new_lockout, read_session_secret, SECRET_NAME,
                             LOCKOUT_MAX_FAILURES, LOCKOUT_SECONDS)
from hop.models import ValidationError, ConflictError


def user(username='alex'):
    return dict(username=username, display_name='Alex Example', email='', system_username='')


@pytest.fixture
def repo(tmp_path):
    return ConfigRepository(tmp_path / 'config')


def v1_state():
    stamp = '2025-01-01T00:00:00+00:00'
    return {'schema_version': 1, 'revision': 0, 'updated_at': stamp, 'projects': [],
            'users': [{'id': 'u1', 'status': 'active', 'created_at': stamp, 'updated_at': stamp,
                       'archived_at': None, 'username': 'shell', 'display_name': 'Shell',
                       'email': '', 'system_username': 'shell', 'role': 'Administrator'}]}


# --- hashing primitives -----------------------------------------------------

def test_hash_roundtrip_and_salt_uniqueness():
    record = hash_password('hunter2')
    assert set(record) == {'salt', 'n', 'r', 'p', 'hash'}
    assert verify_password(record, 'hunter2')
    assert not verify_password(record, 'wrong')
    other = hash_password('hunter2')
    assert other['salt'] != record['salt']
    assert other['hash'] != record['hash']


def test_hash_rejects_bad_lengths():
    with pytest.raises(ValidationError):
        hash_password('')
    with pytest.raises(ValidationError):
        hash_password('x' * 129)


def test_verify_rejects_malformed_structures():
    good = hash_password('pw')
    broken = dict(good); del broken['salt']
    with pytest.raises(ValidationError):
        verify_password(broken, 'pw')
    for key in ('salt', 'hash'):
        bad = dict(good, **{key: 'not-hex'})
        with pytest.raises(ValidationError):
            verify_password(bad, 'pw')
    for key, value in (('n', 0), ('r', 2 ** 65), ('p', '1')):
        bad = dict(good, **{key: value})
        with pytest.raises(ValidationError):
            verify_password(bad, 'pw')


# --- bootstrap ---------------------------------------------------------------

def test_bootstrap_creates_admin_schema_and_secret(repo):
    service = AdminService(repo)
    record = service.bootstrap_admin('admin', 'Admin', 'first-pass', 0)
    state = repo.read()
    assert state['schema_version'] == 2
    assert state['users'][0]['session_epoch'] == 1
    assert state['users'][0]['credentials'] == record['credentials']
    assert re.fullmatch(r'[0-9a-f]{64}', read_session_secret(repo.directory))
    assert 'first-pass' not in repo.path.read_text()


def test_bootstrap_refuses_when_active_user_exists(repo):
    service = AdminService(repo)
    service.bootstrap_admin('admin', 'Admin', 'first-pass', 0)
    with pytest.raises(ValidationError, match='active user already exists'):
        service.bootstrap_admin('other', 'Other', 'second-pass', 1)


def test_username_reserved_even_after_archive(repo):
    # save() enforces identity reservation across archived records: once a username
    # exists (active or archived), it cannot be reused by another record.
    service = AdminService(repo)
    service.bootstrap_admin('admin', 'Admin', 'first-pass', 0)
    first = repo.read()['users'][0]
    service.save('users', user('helper'), 1)
    service.archive('users', first['id'], 2)
    with pytest.raises(ValidationError, match='reserved'):
        service.save('users', user('admin'), 3)


def test_bootstrap_keeps_existing_secret(repo):
    service = AdminService(repo)
    service.bootstrap_admin('admin', 'Admin', 'first-pass', 0)
    before = read_session_secret(repo.directory)
    service.save('users', user('helper'), 1)
    with pytest.raises(ValidationError):
        service.bootstrap_admin('helper2', 'H', 'x', 2)
    assert read_session_secret(repo.directory) == before


# --- set / change password ----------------------------------------------------

def test_concurrent_bootstrap_persists_a_single_secret(repo, monkeypatch):
    """Two first-run requests racing must not each persist a different secret."""
    import threading
    from concurrent.futures import ThreadPoolExecutor
    import hop.config_repository as config_repository
    calls = []
    def fake_write(directory):
        calls.append(threading.get_ident())
        (directory / SECRET_NAME).write_text('0' * 64)
    monkeypatch.setattr(config_repository, 'write_session_secret', fake_write)
    service = AdminService(repo)
    barrier = threading.Barrier(2)
    def attempt():
        barrier.wait()
        try:
            service.bootstrap_admin('admin', 'Admin', 'first-pass', 0)
            return 'created'
        except ConflictError:
            return 'conflict'
        except ValidationError as exc:
            return 'error: ' + str(exc)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(attempt) for _ in range(2)]
        outcomes = sorted(future.result() for future in futures)
    assert outcomes == ['conflict', 'created']
    # Exactly one writer won the check-then-write critical section.
    assert len(calls) == 1
    assert re.fullmatch(r'[0-9a-f]{64}', read_session_secret(repo.directory))


def test_set_password_enables_login(repo):
    service = AdminService(repo)
    record = service.save('users', user(), 0)
    assert 'credentials' not in record
    service.set_password(record['id'], 'web-pass', 1)
    state = repo.read()
    assert state['schema_version'] == 3  # default role `User` makes this a v3 state
    assert state['users'][0]['session_epoch'] == 1
    assert service.verify_login('alex', 'web-pass')['id'] == record['id']


def test_set_password_refuses_credentialed_and_archived(repo):
    service = AdminService(repo)
    first = service.bootstrap_admin('admin', 'Admin', 'first-pass', 0)
    helper = service.save('users', user('helper'), 1)
    with pytest.raises(ValidationError, match='already has a password'):
        service.set_password(first['id'], 'another', 2)
    service.archive('users', first['id'], 2)
    with pytest.raises(ValidationError, match='read-only'):
        service.set_password(first['id'], 'x', 3)
    # helper is now the last active user
    with pytest.raises(ValidationError, match='last active user'):
        service.archive('users', helper['id'], 3)


def test_change_password_rotates_and_bumps_epoch(repo):
    service = AdminService(repo)
    record = service.bootstrap_admin('admin', 'Admin', 'old-pass', 0)
    # one failed attempt, then a successful change clears lockout
    with pytest.raises(ValidationError, match='Invalid username or password'):
        service.verify_login('admin', 'nope')
    assert repo.read()['users'][0]['lockout']['failures'] == 1
    old_hash = repo.read()['users'][0]['credentials']
    with pytest.raises(ValidationError, match='Current password is incorrect'):
        service.change_password(record['id'], 'wrong-current', 'new-pass', 2)
    assert repo.read()['users'][0]['credentials'] == old_hash
    service.change_password(record['id'], 'old-pass', 'new-pass', 2)
    state = repo.read()
    assert state['users'][0]['session_epoch'] == 2
    assert state['users'][0]['credentials'] != old_hash
    assert state['users'][0]['lockout'] == new_lockout()
    with pytest.raises(ValidationError, match='Invalid username or password'):
        service.verify_login('admin', 'old-pass')
    assert service.verify_login('admin', 'new-pass')['id'] == record['id']


def test_change_password_refuses_credential_less(repo):
    service = AdminService(repo)
    record = service.save('users', user(), 0)
    with pytest.raises(ValidationError, match='no password'):
        service.change_password(record['id'], 'old', 'new', 1)


# --- lockout ------------------------------------------------------------------

def test_lockout_window_and_recovery(repo):
    service = AdminService(repo)
    service.bootstrap_admin('admin', 'Admin', 'correct-horse', 0)
    base = datetime(2025, 6, 1, tzinfo=timezone.utc)
    for _ in range(LOCKOUT_MAX_FAILURES - 1):
        with pytest.raises(ValidationError, match='Invalid username or password'):
            service.verify_login('admin', 'wrong', clock=base)
    lock = repo.read()['users'][0]['lockout']
    assert lock['failures'] == LOCKOUT_MAX_FAILURES - 1
    assert lock['locked_until'] is None
    with pytest.raises(ValidationError, match='Invalid username or password'):
        service.verify_login('admin', 'wrong', clock=base)
    lock = repo.read()['users'][0]['lockout']
    assert lock['locked_until'] == (base + timedelta(seconds=LOCKOUT_SECONDS)).isoformat()
    within = base + timedelta(seconds=60)
    with pytest.raises(LockedOutError, match='locked until'):
        service.verify_login('admin', 'correct-horse', clock=within)
    after = base + timedelta(seconds=LOCKOUT_SECONDS + 1)
    record = service.verify_login('admin', 'correct-horse', clock=after)
    assert record['username'] == 'admin'
    assert repo.read()['users'][0]['lockout'] == new_lockout()


def test_locked_account_is_not_recounted(repo):
    service = AdminService(repo)
    service.bootstrap_admin('admin', 'Admin', 'pw', 0)
    base = datetime(2025, 6, 1, tzinfo=timezone.utc)
    for _ in range(LOCKOUT_MAX_FAILURES):
        with pytest.raises(ValidationError):
            service.verify_login('admin', 'wrong', clock=base)
    failures = repo.read()['users'][0]['lockout']['failures']
    with pytest.raises(LockedOutError):
        service.verify_login('admin', 'wrong', clock=base + timedelta(seconds=10))
    assert repo.read()['users'][0]['lockout']['failures'] == failures


def test_unknown_user_is_generic_and_untracked(repo):
    service = AdminService(repo)
    service.bootstrap_admin('admin', 'Admin', 'pw', 0)
    revision = repo.read()['revision']
    for _ in range(LOCKOUT_MAX_FAILURES + 3):
        with pytest.raises(ValidationError, match='Invalid username or password'):
            service.verify_login('ghost', 'nope')
    assert repo.read()['revision'] == revision


# --- authorize / last-admin guard ----------------------------------------------

def test_authorize_gates_sessions(repo):
    service = AdminService(repo)
    record = service.bootstrap_admin('admin', 'Admin', 'pw', 0)
    assert service.authorize(record['id'], 1)['username'] == 'admin'
    with pytest.raises(AuthorizationError):
        service.authorize('missing', 1)
    service.change_password(record['id'], 'pw', 'pw2', 1)
    with pytest.raises(AuthorizationError):
        service.authorize(record['id'], 1)
    assert service.authorize(record['id'], 2)['username'] == 'admin'
    helper = service.save('users', user('helper'), 2)
    service.archive('users', record['id'], 3)
    with pytest.raises(AuthorizationError):
        service.authorize(record['id'], 2)


def test_last_admin_guard_projects_unaffected(repo):
    from hop.layouts import starter
    service = AdminService(repo)
    record = service.bootstrap_admin('admin', 'Admin', 'pw', 0)
    with pytest.raises(ValidationError, match='last active user'):
        service.archive('users', record['id'], 1)
    service.save('users', user('helper'), 1)
    assert service.archive('users', record['id'], 2)['status'] == 'archived'
    data = dict(name='P', code='p1', type='film', root='/x', layout=starter('film'))
    project = service.save('projects', data, 3)
    assert service.archive('projects', project['id'], 4)['status'] == 'archived'


# --- secret hygiene --------------------------------------------------------------

def test_no_plaintext_or_secret_in_persisted_files(repo):
    service = AdminService(repo)
    record = service.bootstrap_admin('admin', 'Admin', 'plain-one', 0)
    service.change_password(record['id'], 'plain-one', 'plain-two', 1)
    blob = repo.path.read_text()
    for path in (repo.directory / 'history').glob('*.yaml'):
        blob += path.read_text()
    assert 'plain-one' not in blob
    assert 'plain-two' not in blob
    assert read_session_secret(repo.directory) not in blob


# --- v1 backward compatibility -----------------------------------------------------

def test_v1_file_reads_and_upgrades_when_roles_appear(repo):
    repo.directory.mkdir(parents=True)
    repo.path.write_text(yaml.safe_dump(v1_state(), sort_keys=False))
    service = AdminService(repo)
    assert repo.read()['schema_version'] == 1
    assert 'credentials' not in repo.read()['users'][0]
    with pytest.raises(ValidationError, match='Invalid username or password'):
        service.verify_login('shell', 'anything')
    # saving a user materializes the default role `User`, the first v3 write
    service.save('users', user('extra'), 0)
    assert repo.read()['schema_version'] == 3
    # setting a password keeps the newer schema and login works
    service.set_password('u1', 'shell-pass', 1)
    assert repo.read()['schema_version'] == 3
    assert service.verify_login('shell', 'shell-pass')['id'] == 'u1'


def test_v1_file_rejects_v2_keys(repo):
    state = v1_state()
    state['users'][0]['credentials'] = hash_password('x')
    repo.directory.mkdir(parents=True)
    repo.path.write_text(yaml.safe_dump(state, sort_keys=False))
    with pytest.raises(ValidationError):
        repo.read()
