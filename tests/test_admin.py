import json
import re
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import pytest
import yaml
from hop.config_repository import ConfigRepository, AdminService
from hop.layouts import starter
from hop.models import ValidationError, ConflictError
from hop.admin.app import create_app
from conftest import bootstrap


def project(code='filmone', kind='film'):
    return dict(name='First production', code=code, type=kind, root='/not-created/production', layout=starter(kind))


def user(username='alex'):
    return dict(username=username, display_name='Alex Example', email='', system_username='')

@pytest.fixture
def repo(tmp_path):
    return ConfigRepository(tmp_path / 'config')


def test_persistence_archive_identity_and_no_production_writes(repo, tmp_path):
    service = AdminService(repo)
    data = project(); data['root'] = str(tmp_path / 'production')
    record = service.save('projects', data, 0)
    assert not (tmp_path / 'production').exists()
    reloaded = ConfigRepository(repo.directory).read()
    assert reloaded['projects'][0]['layout'] == starter('film')
    edited = deepcopy(data); edited['code'] = 'changed'
    with pytest.raises(ValidationError, match='permanent'):
        service.save('projects', edited, 1, record['id'])
    service.archive('projects', record['id'], 1)
    assert repo.read()['projects'][0]['status'] == 'archived'
    with pytest.raises(ValidationError, match='reserved'):
        service.save('projects', data, 2)
    with pytest.raises(ValidationError, match='read-only'):
        service.save('projects', data, 2, record['id'])
    assert not (tmp_path / 'production').exists()
    assert (repo.directory / 'history/revision-000001.yaml').exists()


def test_user_fields_archival_and_immutable_username(repo):
    service=AdminService(repo)
    record=service.save('users', user(), 0)
    assert record['role']=='User'
    assert all(k in record for k in ('id','created_at','updated_at','archived_at'))
    with pytest.raises(ValidationError, match='permanent'):
        service.save('users', user('other'), 1, record['id'])
    with pytest.raises(ValidationError, match='last active user'):
        service.archive('users', record['id'], 1)
    helper=service.save('users', user('helper'), 1)
    service.archive('users',record['id'],2)
    with pytest.raises(ValidationError,match='reserved'):
        service.save('users',user(),3)


def test_system_username_unique_across_active_users(repo):
    service=AdminService(repo)
    first=service.save('users', dict(user('alex'), system_username='artist-os'), 0)
    with pytest.raises(ValidationError, match=r"already mapped to active user 'alex'"):
        service.save('users', dict(user('pat'), system_username='artist-os'), 1)
    # Re-saving a user to its own existing mapping is allowed, and empty values
    # (no mapping) remain unconstrained.
    service.save('users', dict(user('alex'), system_username='artist-os'), 1, first['id'])
    service.save('users', user('plain'), 2)
    service.save('users', user('helper'), 3)
    # Archiving the holder releases the mapping; another active user can claim it.
    service.archive('users', first['id'], 4)
    service.save('users', dict(user('pat'), system_username='artist-os'), 5)
    # ...and it is mapped again: no second active user can take it.
    with pytest.raises(ValidationError, match=r"already mapped to active user 'pat'"):
        service.save('users', dict(user('third'), system_username='artist-os'), 6)


def test_stale_and_concurrent_saves(repo):
    service=AdminService(repo)
    def save(code):
        try: service.save('projects',project(code),0); return True
        except ConflictError: return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save,['one','two'])) == [False,True]
    assert repo.read()['revision']==1


def test_template_isolation_and_invalid_references(repo):
    first=project(); first['layout']['directories']['project'].append('custom')
    second=project('other')
    service=AdminService(repo)
    service.save('projects',first,0); service.save('projects',second,1)
    assert 'custom' not in repo.read()['projects'][1]['layout']['directories']['project']
    assert 'custom' not in starter('film')['directories']['project']
    second['layout']['template_id']='unknown'
    with pytest.raises(ValidationError,match='reference'):
        service.save('projects',second,2)


@pytest.mark.parametrize('change',[
    lambda p:p['layout']['directories']['shot'].append('../outside'),
    lambda p:p['layout']['patterns'].update(shot='seq/{unexpected}'),
    lambda p:p['layout']['disabled_directories'].append('shot:missing'),
    lambda p:p['layout']['padding'].update(shot=0),
])
def test_invalid_layout_rejected(repo,change):
    data=project();change(data)
    with pytest.raises(ValidationError):AdminService(repo).save('projects',data,0)
    assert not repo.path.exists()


def test_corrupt_and_duplicate_yaml_fail_closed(repo):
    repo.directory.mkdir()
    repo.path.write_text('schema_version: 1\nschema_version: 1\n')
    with pytest.raises(ValidationError,match='unique'):repo.read()
    repo.path.write_text('unexpected: 42\n')
    with pytest.raises(ValidationError):repo.read()


def test_failed_commit_preserves_previous_snapshot(repo, monkeypatch):
    service=AdminService(repo);service.save('users',user(),0)
    before=repo.path.read_bytes()
    original=repo._atomic
    def fail(path, content):
        if path==repo.path:raise OSError('simulated write failure')
        original(path,content)
    monkeypatch.setattr(repo,'_atomic',fail)
    with pytest.raises(OSError):service.save('users',user('second'),1)
    assert repo.path.read_bytes()==before


def test_web_forms_and_csrf(repo):
    app=create_app(repo.directory);app.testing=True;client=app.test_client()
    bootstrap(client)
    assert client.get('/').status_code==200
    assert client.get('/templates').status_code==200
    response=client.get('/projects/new')
    csrf=re.search(rb'name="csrf" value="([^"]+)"',response.data).group(1).decode()
    data=project();data['layout']=json.dumps(data['layout']);data.update(csrf=csrf,revision='1')
    assert client.post('/projects/new',data={**data,'csrf':'bad'}).status_code==400
    assert client.post('/projects/new',data=data).status_code==302
    record=repo.read()['projects'][0]
    assert client.get('/projects/'+record['id']).status_code==200
    assert client.post('/projects/new',data=data).status_code==409
    assert client.post('/projects/'+record['id']+'/archive',data={'csrf':csrf,'revision':2}).status_code==302
    assert b'First production' in client.get('/projects?status=archived').data
    assert client.get('/',headers={'Host':'attacker.example'}).status_code==400
    assert client.post('/users/new',data={**user(),'csrf':csrf,'revision':3},headers={'Origin':'http://other.test'}).status_code==400


def test_source_relative_default(monkeypatch,tmp_path):
    from hop.config_repository import DEFAULT_CONFIG
    monkeypatch.chdir(tmp_path)
    assert ConfigRepository().directory==DEFAULT_CONFIG
    assert DEFAULT_CONFIG.name=='config'
