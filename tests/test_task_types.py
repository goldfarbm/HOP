from copy import deepcopy
import pytest
from hop.config_repository import ConfigRepository, AdminService
from hop.layouts import starter, allowed_tasks
from hop.models import ValidationError


def test_independent_lists_and_legacy_shot_tasks(tmp_path):
    repo=ConfigRepository(tmp_path/'config');admin=AdminService(repo)
    layout=starter('film');layout['asset_tasks']=['model','rig'];layout['shot_tasks']=['lighting']
    data=dict(name='Demo',code='demo',type='film',root=str(tmp_path/'prod'),layout=layout)
    project=admin.save('projects',data,0)
    saved=repo.read()['projects'][0]['layout']
    assert allowed_tasks(saved,'asset')==['model','rig']
    assert allowed_tasks(saved,'shot')==['lighting']
    old=deepcopy(data);old['layout'].pop('asset_tasks');old['layout']['tasks']=old['layout'].pop('shot_tasks')
    admin.save('projects',old,1,project['id'])
    before=repo.path.read_bytes();saved=repo.read()['projects'][0]['layout']
    assert allowed_tasks(saved,'asset')==[] and allowed_tasks(saved,'shot')==['lighting']
    assert repo.path.read_bytes()==before


@pytest.mark.parametrize('scope',['asset_tasks','shot_tasks'])
def test_task_name_validation(tmp_path,scope):
    repo=ConfigRepository(tmp_path/'config');layout=starter('film');layout[scope]=['Invalid task']
    with pytest.raises(ValidationError):
        AdminService(repo).save('projects',dict(name='Demo',code='demo',type='film',root=str(tmp_path/'prod'),layout=layout),0)


def test_asset_and_shot_task_creation_are_separate(tmp_path):
    from hop.provisioning import Provisioner, ProvisionRequest
    repo=ConfigRepository(tmp_path/'config');layout=starter('film')
    layout['asset_tasks']=['model'];layout['shot_tasks']=['lighting']
    project=AdminService(repo).save('projects',dict(name='Demo',code='demo',type='film',root=str(tmp_path/'prod'),layout=layout),0)
    pro=Provisioner(repo)
    def request(kind,**kw): return ProvisionRequest(project['id'],kind,**kw)
    pro.apply(pro.plan(request('project')))
    asset=dict(asset_type='chr',asset_number='1',asset_name='hero')
    missing=pro.plan(request('asset_task',task='model',**asset))
    assert any('Create the asset first' in c for c in missing.conflicts)
    pro.apply(pro.plan(request('asset',**asset)))
    plan=pro.plan(request('asset_task',task='model',**asset))
    assert plan.destination.endswith('objects/chr/chr00001_hero/model')
    assert pro.apply(plan).success
    assert not pro.apply(plan).created
    with pytest.raises(ValidationError,match='asset task list'):pro.plan(request('asset_task',task='lighting',**asset))
    pro.apply(pro.plan(request('shot',sequence='1',shot='2')))
    plan=pro.plan(request('shot_task',sequence='1',shot='2',task='lighting'))
    assert pro.apply(plan).success and plan.destination.endswith('seq/001/001_002/build/lighting')
    with pytest.raises(ValidationError,match='shot task list'):pro.plan(request('shot_task',sequence='1',shot='2',task='model'))
