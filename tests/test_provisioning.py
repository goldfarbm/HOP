from pathlib import Path
from dataclasses import replace
import json
import os
import re
import subprocess
import sys
import pytest
from hop.config_repository import ConfigRepository, AdminService
from hop.credentials import AuthorizationError
from hop.layouts import starter
from hop.models import ValidationError, ConflictError
from hop.provisioning import Provisioner, ProvisionRequest
from hop.admin.app import create_app
from conftest import sign_in, require_symlink

@pytest.fixture
def setup(tmp_path):
    repo=ConfigRepository(tmp_path/'config');admin=AdminService(repo)
    layout=starter('episodic');layout['shot_tasks']=['lighting','comp']
    project=admin.save('projects',dict(name='Test',code='test',type='episodic',root=str(tmp_path/'production'),layout=layout),0)
    user=admin.save('users',dict(username='alex',display_name='Alex',email='',system_username=''),1)
    return repo,admin,project,user,Provisioner(repo)


def request(project, kind='project', **kwargs):
    return ProvisionRequest(project['id'],kind,**kwargs)


def scaffold(setup):
    repo,admin,p,u,pro=setup
    plan=pro.plan(request(p));assert not plan.conflicts
    assert pro.apply(plan).success
    return Path(p['root'])


def test_scaffold_preview_apply_idempotent_and_inheritance(setup):
    repo,admin,p,u,pro=setup;root=Path(p['root'])
    plan=pro.plan(request(p));assert not root.exists()
    # umask/mode semantics are POSIX-only; on Windows os.umask is a no-op and
    # st_mode carries no permission bits (plan: chmod 0o600 is a documented
    # no-op there), so the mode assertions are platform-gated while the
    # apply/idempotency contract runs everywhere.
    if os.name=='posix':
        old=os.umask(0o027)
        try: result=pro.apply(plan)
        finally: os.umask(old)
        assert root.stat().st_mode & 0o777 == 0o750
    else:
        result=pro.apply(plan)
    assert result.success and result.created and not result.failed
    if os.name=='posix':
        os.chmod(root/'logs',0o700)
    again=pro.apply(plan)
    assert not again.created and again.skipped==plan.paths
    if os.name=='posix':
        assert (root/'logs').stat().st_mode & 0o777==0o700


def test_entities_and_shared_subtrees(setup):
    repo,admin,p,u,pro=setup
    shot=request(p,'shot',episode='1',sequence='2',shot='3')
    assert pro.plan(shot).conflicts
    root=scaffold(setup)
    plan=pro.plan(shot)
    assert (root/'epd/0001').as_posix() in plan.paths
    assert pro.apply(plan).success
    assert (root/'epd/0001/002_003/rndr/submits/delivery').is_dir()
    task=pro.plan(request(p,'task',episode='1',sequence='2',shot='3',task='lighting'))
    assert pro.apply(task).success
    assert list((root/'epd/0001/002_003/build/lighting').iterdir())==[]
    asset=request(p,'asset',asset_type='chr',asset_number='100',asset_name='hero')
    assert pro.apply(pro.plan(asset)).success
    assert (root/'objects/chr/chr00100_hero/mdl/textures/tx').is_dir()
    workspace=replace(asset,kind='workspace',username='alex')
    assert pro.apply(pro.plan(workspace)).success
    assert (root/'objects/chr/chr00100_hero/mdl.alex/hip').is_dir()
    assert pro.plan(replace(asset,asset_name='other')).conflicts
    # The last active user cannot be archived; add a second account first.
    admin.save('users',dict(username='backup',display_name='Backup',email='',system_username=''),2)
    admin.archive('users',u['id'],3)
    with pytest.raises(ValidationError,match='active HOP user'):pro.plan(workspace)


@pytest.mark.parametrize('kind,values',[
 ('shot',dict(episode='1a',sequence='1',shot='1')),
 ('shot',dict(episode='1',sequence='1000',shot='1')),
 ('shot',dict(episode='1',sequence='../',shot='1')),
 ('asset',dict(asset_type='chr',asset_number='-1',asset_name='hero')),
 ('asset',dict(asset_type='bad',asset_number='1',asset_name='hero')),
 ('task',dict(episode='1',sequence='1',shot='1',task='unconfigured')),
])
def test_invalid_inputs(setup,kind,values):
    *_,p,u,pro=setup
    with pytest.raises(ValidationError):pro.plan(request(p,kind,**values))


def test_conflicts_prevent_all_writes(setup):
    repo,admin,p,u,pro=setup;root=Path(p['root']);root.mkdir()
    (root/'logs').write_text('keep')
    plan=pro.plan(request(p));assert plan.conflicts
    with pytest.raises(ConflictError):pro.apply(plan)
    assert (root/'logs').read_text()=='keep' and not (root/'bin').exists()


def test_stale_config_archival_and_forged_paths(setup,tmp_path):
    repo,admin,p,u,pro=setup;plan=pro.plan(request(p))
    forged=replace(plan,paths=[str(tmp_path/'outside')])
    with pytest.raises(ConflictError):pro.apply(forged)
    data={k:p[k] for k in ('name','code','type','root','layout')};data['name']='Changed'
    admin.save('projects',data,2,p['id'])
    with pytest.raises(ConflictError):pro.apply(plan)
    latest=pro.plan(request(p));admin.archive('projects',p['id'],3)
    with pytest.raises(ValidationError,match='active project'):pro.apply(latest)
    assert not Path(p['root']).exists()


def test_symlink_escape_internal_and_dangling(setup,tmp_path,can_symlink):
    require_symlink(can_symlink)
    repo,admin,p,u,pro=setup;root=Path(p['root']);root.mkdir()
    outside=tmp_path/'outside';outside.mkdir()
    (root/'lib').symlink_to(outside,target_is_directory=True)
    plan=pro.plan(request(p));assert any('escapes' in c for c in plan.conflicts)
    with pytest.raises(ConflictError):pro.apply(plan)
    assert not list(outside.iterdir())
    (root/'lib').unlink();(root/'shared').mkdir();(root/'lib').symlink_to(root/'shared',target_is_directory=True)
    assert pro.apply(pro.plan(request(p))).success
    assert (root/'shared/anim').is_dir()
    (root/'bin').rmdir();(root/'bin').symlink_to(root/'missing')
    assert any('Dangling' in c for c in pro.plan(request(p)).conflicts)


def test_swap_after_preview_and_during_apply(setup,tmp_path,monkeypatch,can_symlink):
    require_symlink(can_symlink)
    repo,admin,p,u,pro=setup;root=Path(p['root']);root.mkdir();outside=tmp_path/'outside';outside.mkdir()
    plan=pro.plan(request(p));(root/'lib').symlink_to(outside,target_is_directory=True)
    with pytest.raises(ConflictError):pro.apply(plan)
    (root/'lib').unlink()
    real=pro._mkdir
    def swap(path):
        if path==root/'lib':
            path.symlink_to(outside,target_is_directory=True)
        return real(path)
    monkeypatch.setattr(pro,'_mkdir',swap)
    report=pro.apply(pro.plan(request(p)))
    assert not report.success and report.unattempted
    assert not list(outside.iterdir())


def test_partial_failure_retry(setup,monkeypatch):
    repo,admin,p,u,pro=setup;plan=pro.plan(request(p));real=pro._mkdir
    def fail(path):
        if path==Path(p['root'])/'logs':raise PermissionError('simulated denial')
        return real(path)
    monkeypatch.setattr(pro,'_mkdir',fail)
    result=pro.apply(plan)
    assert result.created and result.failed and result.unattempted
    assert result.failed[0]['path'].endswith('/logs')
    monkeypatch.setattr(pro,'_mkdir',real)
    retry=pro.apply(pro.plan(request(p)))
    assert retry.success and retry.skipped and retry.created


def test_film_disabled_directories_and_nested_parent(setup):
    repo,admin,p,u,pro=setup
    data={k:p[k] for k in ('name','code','type','root','layout')};data['type']='film';data['layout']=starter('film')
    data['layout']['disabled_directories']=['project:client/ftp','render:rib','textures:iff']
    p=admin.save('projects',data,2,p['id']);root=Path(p['root'])
    pro.apply(pro.plan(request(p)))
    assert not (root/'client/ftp').exists()
    with pytest.raises(ValidationError,match='episodes'):pro.plan(request(p,'episode',episode='1'))
    plan=pro.plan(request(p,'shot',sequence='1',shot='2'))
    assert pro.apply(plan).success
    assert (root/'seq/001/001_002/rndr/image').is_dir()
    assert not (root/'seq/001/001_002/rndr/rib').exists()


def test_missing_root_parent_not_created(setup,tmp_path):
    repo,admin,p,u,pro=setup
    data={k:p[k] for k in ('name','code','type','root','layout')};data['root']=str(tmp_path/'unmounted'/'production')
    p=admin.save('projects',data,2,p['id'])
    plan=pro.plan(request(p));assert plan.conflicts
    with pytest.raises(ConflictError):pro.apply(plan)
    assert not (tmp_path/'unmounted').exists()


def test_web_preview_requires_explicit_signed_apply(setup):
    repo,admin,p,u,pro=setup;app=create_app(repo.directory);app.testing=True;client=app.test_client()
    # Setup already has a credential-less user; give it a web password, make it a
    # supervisor of the project (web apply requires Supervisor/Lead), and sign in.
    admin.set_password(u['id'],'correct horse battery staple',2)
    admin.set_project_members(p['id'],[{'user':u['id'],'role':'supervisor'}],3)
    sign_in(client,username='alex')
    url='/projects/'+p['id']+'/directories'
    response=client.get(url);assert response.status_code==200
    csrf=re.search(rb'name="csrf" value="([^"]+)"',response.data).group(1).decode()
    response=client.post(url,data=dict(csrf=csrf,kind='project',action='preview'))
    assert not Path(p['root']).exists()
    token=re.search(rb'name="plan_token" value="([^"]+)"',response.data).group(1).decode()
    assert client.post(url,data=dict(csrf=csrf,action='apply',plan_token='invalid')).status_code==409
    response=client.post(url,data=dict(csrf=csrf,action='apply',plan_token=token))
    assert response.status_code==200 and b'Creation complete' in response.data
    assert Path(p['root']).is_dir()


def test_cli_preview_apply(setup,tmp_path):
    repo,admin,p,u,pro=setup
    base=[sys.executable,'-m','hop.provision_cli','--config-dir',str(repo.directory)]
    result=subprocess.run(base+['preview','test','project'],capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    assert not Path(p['root']).exists()
    file=tmp_path/'plan.json';file.write_text(result.stdout)
    result=subprocess.run(base+['apply',str(file)],capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    assert json.loads(result.stdout)['created']


def test_project_root_symlink_rejected(setup,tmp_path,can_symlink):
    require_symlink(can_symlink)
    repo,admin,p,u,pro=setup
    outside=tmp_path/'other-project';outside.mkdir()
    Path(p['root']).symlink_to(outside,target_is_directory=True)
    with pytest.raises(ValidationError,match='root itself'):pro.plan(request(p))
    assert not list(outside.iterdir())


def test_disabled_workspace_subtree_and_empty_task_list(setup):
    repo,admin,p,u,pro=setup
    data={k:p[k] for k in ('name','code','type','root','layout')}
    data['layout']['disabled_directories']=['workspace:rndr','workspace:textures']
    data['layout']['shot_tasks']=[]
    p=admin.save('projects',data,2,p['id'])
    pro.apply(pro.plan(request(p)))
    asset=request(p,'asset',asset_type='prp',asset_number='1',asset_name='box')
    plan=pro.plan(asset);assert pro.apply(plan).success
    destination=Path(plan.destination)
    assert not (destination/'rndr').exists() and not (destination/'textures').exists()
    with pytest.raises(ValidationError,match='task list'):
        pro.plan(request(p,'task',episode='1',sequence='1',shot='1',task='comp'))


def test_apply_actor_recheck(setup):
    """Plan §7.9: apply re-checks the actor inside the apply lock."""
    repo,admin,p,u,pro=setup
    plan=pro.plan(request(p));assert not plan.conflicts
    # CLI path: no actor (local control) — unchanged behavior
    assert pro.apply(plan).success
    # Web path: valid actor (record, current epoch) — idempotent re-apply succeeds
    assert pro.apply(plan,actor=(u['id'],int(u.get('session_epoch',0)))).success
    # Password change bumps session_epoch → stale actor is rejected
    admin.set_password(u['id'],'correct horse battery staple',repo.read()['revision'])
    with pytest.raises(AuthorizationError):
        pro.apply(plan,actor=(u['id'],0))
    # Archived user is rejected even when the epoch still matches
    admin.save('users',dict(username='bianca',display_name='Bianca',email='',system_username=''),repo.read()['revision'])
    admin.archive('users',u['id'],repo.read()['revision'])
    with pytest.raises(AuthorizationError):
        pro.apply(plan,actor=(u['id'],1))
