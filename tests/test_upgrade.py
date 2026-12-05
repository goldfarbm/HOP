"""Upgrade/rollout compatibility: hand-written legacy state files must load and work
under current code — the "old file, new code" evidence for the upgrade drill.

Coverage already asserted elsewhere (do not duplicate):
* v1 file loads; v1 -> v3 on the first default-role user write; set_password after
  (tests/test_credentials.py::test_v1_file_reads_and_upgrades_when_roles_appear);
* bootstrap -> v2; v2 -> v3 on the first membership; version never decreases
  (tests/test_credentials.py, tests/test_roles.py).

This file adds the transitions not yet asserted, one test twin per drill stage:
* v1 state resolves with an explicit --username (shell-only flow on a legacy config);
* a hand-written v2 state loads, authenticates, and resolves via its mapped
  system username (the mapping happy path, never drilled before);
* v1 -> set_password lands exactly on v2, then membership lands on v3;
* a future (v4) state is rejected — the documented downgrade guard;
* the first save over a legacy file keeps its revision history intact.
"""
import pytest
import yaml
from hop.config_repository import ConfigRepository, AdminService, validate_state
from hop.credentials import hash_password, new_lockout
from hop.layouts import starter
from hop.models import ValidationError
from hop.resolution import Resolver, ResolveRequest, CallerContext


STAMP = '2025-01-01T00:00:00+00:00'


def user_record():
    return {'id': 'u1', 'status': 'active', 'created_at': STAMP, 'updated_at': STAMP,
            'archived_at': None, 'username': 'shell', 'display_name': 'Shell', 'email': '',
            'system_username': 'oslogin', 'role': 'Administrator'}


def legacy_state(tmp_path, schema_version, password=None):
    """Hand-built legacy snapshot: one active admin user, one film project.

    With no password the user is shell-only (valid v1); with a password the
    credential trio makes it a v2 record. `role: 'Administrator'` (rather than
    the `User` default) keeps the fixtures out of v3 territory.
    """
    user = user_record()
    if password is not None:
        user.update(credentials=hash_password(password), session_epoch=1, lockout=new_lockout())
    return {'schema_version': schema_version, 'revision': 0, 'updated_at': STAMP,
            'projects': [{'id': 'p1', 'status': 'active', 'created_at': STAMP, 'updated_at': STAMP,
                          'archived_at': None, 'name': 'Example', 'code': 'demo', 'type': 'film',
                          'root': (tmp_path / 'production').as_posix(), 'layout': starter('film')}],
            'users': [user]}


@pytest.fixture
def repo(tmp_path):
    return ConfigRepository(tmp_path / 'config')


def write(repo, doc):
    repo.directory.mkdir(parents=True)
    text = yaml.safe_dump(doc, sort_keys=False)
    repo.path.write_text(text)
    return text


def test_v1_state_loads_and_resolves_with_explicit_username(repo, tmp_path):
    write(repo, legacy_state(tmp_path, 1))
    state = repo.read()
    assert state['schema_version'] == 1
    assert 'credentials' not in state['users'][0]
    (tmp_path / 'production').mkdir()
    plan = Resolver(repo).resolve(ResolveRequest('demo'), CallerContext(username='shell'))
    assert plan.context['username'] == 'shell'
    assert plan.context['destination'] == (tmp_path / 'production').as_posix()
    # Shell-only legacy account: the web login stays closed.
    with pytest.raises(ValidationError, match='Invalid username or password'):
        AdminService(repo).verify_login('shell', 'anything')


def test_v2_state_loads_authenticates_and_resolves_by_mapping(repo, tmp_path):
    write(repo, legacy_state(tmp_path, 2, password='legacy-pass'))
    assert repo.read()['schema_version'] == 2
    service = AdminService(repo)
    assert service.verify_login('shell', 'legacy-pass')['id'] == 'u1'
    with pytest.raises(ValidationError, match='Invalid username or password'):
        service.verify_login('shell', 'wrong')
    (tmp_path / 'production').mkdir()
    resolver = Resolver(repo)
    # Mapped OS login resolves to the unique active holder (the happy path).
    assert resolver.resolve(ResolveRequest('demo'), CallerContext(system_username='oslogin')).context['username'] == 'shell'
    # Matching is case-sensitive (POSIX); a differently-cased name degrades
    # with the documented diagnostic instead of a silent match.
    miss = resolver.resolve(ResolveRequest('demo'), CallerContext(system_username='OSLogin'))
    assert miss.context['username'] == ''
    assert any(d['code'] == 'user_mapping_missing' for d in miss.diagnostics)


def test_forward_bump_v1_to_v2_to_v3(repo, tmp_path):
    write(repo, legacy_state(tmp_path, 1))
    service = AdminService(repo)
    service.set_password('u1', 'shell-pass', 0)
    state = repo.read()
    assert state['schema_version'] == 2  # credentials only: v2, not v3
    assert state['users'][0]['session_epoch'] == 1
    assert service.verify_login('shell', 'shell-pass')['id'] == 'u1'
    service.set_project_members('p1', [{'user': 'u1', 'role': 'artist'}], 1)
    assert repo.read()['schema_version'] == 3  # first membership: v3


def test_future_schema_version_is_rejected(repo, tmp_path):
    doc = legacy_state(tmp_path, 4, password='future-pass')
    with pytest.raises(ValidationError, match='Unsupported configuration schema version'):
        validate_state(doc)
    write(repo, doc)
    # The file is left in place: restore from the pre-upgrade backup instead.
    with pytest.raises(ValidationError, match='Unsupported configuration schema version'):
        repo.read()


def test_first_save_over_legacy_file_writes_history(repo, tmp_path):
    original = write(repo, legacy_state(tmp_path, 2, password='legacy-pass'))
    service = AdminService(repo)
    # Administrator role keeps the round-trip on v2 (a default `User` would bump v3).
    service.save('users', dict(username='extra', display_name='Extra', email='',
                               system_username='', role='Administrator'), 0)
    state = repo.read()
    assert state['revision'] == 1
    assert state['schema_version'] == 2
    assert {u['username'] for u in state['users']} == {'shell', 'extra'}
    assert service.verify_login('shell', 'legacy-pass')['id'] == 'u1'
    # The replaced revision is snapshotted before the new state lands.
    snapshot = repo.directory / 'history' / 'revision-000000.yaml'
    assert snapshot.read_text() == original
    assert [p.name for p in (repo.directory / 'history').iterdir()] == ['revision-000000.yaml']
