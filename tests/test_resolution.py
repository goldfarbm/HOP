from copy import deepcopy
import json
import os
from pathlib import Path
import re
import pytest
from hop.admin.app import create_app
from conftest import sign_in, require_symlink
from hop.cli import main
from hop.config_repository import ConfigRepository, AdminService
from hop.layouts import starter
from hop.models import ValidationError
from hop.provisioning import Provisioner, ProvisionRequest
from hop.resolution import Resolver, ResolveRequest, CallerContext, ResolutionError


@pytest.fixture(params=['film', 'episodic'])
def scene(tmp_path, request):
    repo = ConfigRepository(tmp_path/'config')
    admin = AdminService(repo)
    project = admin.save('projects', dict(name='Example', code='demo', type=request.param,
                         root=str(tmp_path/'production'), layout=starter(request.param)), 0)
    user = admin.save('users', dict(username='alex', display_name='Alex', email='', system_username='artist',
                                    role='Administrator'), 1)
    provisioner = Provisioner(repo)
    def create(kind, **kw):
        result = provisioner.apply(provisioner.plan(ProvisionRequest(project['id'], kind, **kw)))
        assert result.success
    create('project')
    create('asset', asset_type='chr', asset_number='1', asset_name='hero')
    create('workspace', asset_type='chr', asset_number='1', asset_name='hero', username='alex')
    return repo, admin, project, user, Resolver(repo)


def asset_root(project):
    return Path(project['root'])/'objects/chr/chr00001_hero'


def update(repo, admin, project, edit):
    data = deepcopy({k: project[k] for k in ('name','code','type','root','layout')})
    edit(data['layout'])
    return admin.save('projects', data, repo.read()['revision'], project['id'])


def test_read_only_resolution_and_precedence(scene):
    repo, admin, project, user, resolver = scene
    before = repo.path.read_bytes(), Path.cwd(), dict(os.environ)
    plan = resolver.resolve(ResolveRequest('demo', 'chr00001'), CallerContext(username='alex'))
    base = asset_root(project)
    assert plan.revision == repo.read()['revision']
    assert plan.context['destination'] == (base/'mdl.alex').as_posix()
    assert plan.environment.set['HIP_DIR'] == (base/'mdl.alex/hip').as_posix()
    assert plan.environment.set['MDL_HIP_DIR'] == (base/'mdl/hip').as_posix()
    assert plan.environment.set['REF_DIR'] == (base/'mdl.alex/ref').as_posix()
    assert not [d for d in plan.diagnostics if d['context'] != 'project']
    assert before == (repo.path.read_bytes(), Path.cwd(), dict(os.environ))
    assert not any(k.startswith(('HOUDINI','HFS')) for k in plan.environment.set)
    assert 'PATH' not in plan.environment.set


def test_explicit_user_mapping_and_fallback(scene):
    repo, admin, project, user, resolver = scene
    req = ResolveRequest('demo', 'chr00001')
    assert resolver.resolve(req, CallerContext(system_username='artist')).context['username']=='alex'
    plan = resolver.resolve(ResolveRequest('demo', 'chr00001', 'mdl'), CallerContext(username='alex'))
    assert plan.context['workspace']=='mdl'
    # Ambiguity can no longer be *created* through the Admin save path (save-time
    # uniqueness); simulate the legacy configuration that still carries it with a
    # direct state edit under the repository lock, as the recovery procedure does.
    def make_ambiguous(state):
        stamp = '2026-10-06T00:00:00+00:00'
        state['users'].append({'id': 'pat', 'status': 'active', 'created_at': stamp, 'updated_at': stamp,
                               'archived_at': None, 'username': 'pat', 'display_name': 'Pat',
                               'email': '', 'system_username': 'artist', 'role': 'Administrator'})
        return state['users'][-1]
    repo.mutate(2, make_ambiguous)
    ambiguous = resolver.resolve(req, CallerContext(system_username='artist'))
    assert ambiguous.context['workspace']=='mdl'
    assert ambiguous.diagnostics[0]['code']=='user_mapping_ambiguous'
    assert resolver.resolve(req, CallerContext(username='alex', system_username='artist')).context['workspace']=='mdl.alex'
    missing = resolver.resolve(ResolveRequest('demo','chr00001','mdl.pat'), CallerContext(username='alex'))
    assert missing.context['workspace']=='mdl.alex'
    assert missing.diagnostics[0]['code']=='workspace_missing'
    admin.archive('users', user['id'], 3)
    with pytest.raises(ResolutionError, match='active HOP user'):
        resolver.resolve(req, CallerContext(username='alex'))
    with pytest.raises(ResolutionError, match='active user workspace'):
        resolver.resolve(ResolveRequest('demo','chr00001','mdl.alex'))


def test_incomplete_structure_and_transition(scene):
    repo, admin, project, user, resolver = scene
    base = asset_root(project)
    (base/'mdl/hip').rmdir()
    plan = resolver.resolve(ResolveRequest('demo','chr00001'))
    assert 'HIP_DIR' not in plan.environment.set
    assert any(d['path']==(base/'mdl/hip').as_posix() for d in plan.diagnostics)
    assert not (base/'mdl/hip').exists()
    (Path(project['root'])/'logs').rmdir()
    project_plan = resolver.resolve(ResolveRequest('demo'), CallerContext(environment=plan.environment.set))
    assert 'MDL_DIR' in project_plan.environment.unset
    assert 'ASSET_CODE' in project_plan.environment.unset
    assert 'LOGS_DIR' not in project_plan.environment.set
    assert project_plan.context['destination']==project['root']


def test_disabled_paths_and_ordered_overrides(scene):
    repo, admin, project, user, resolver = scene
    base = asset_root(project)
    (base/'mdl/wip').mkdir()
    def edit(layout):
        layout['directories']['workspace'].append('wip')
        layout['disabled_directories'].extend(['workspace:textures','workspace:rndr'])
    update(repo, admin, project, edit)
    plan = resolver.resolve(ResolveRequest('demo','chr00001'))
    assert plan.environment.set['WIP_DIR']==(base/'mdl/wip').as_posix()
    assert plan.environment.set['MDL_WIP_DIR']==(base/'mdl/dgn/wip').as_posix()
    assert 'TX_DIR' not in plan.environment.set and 'GEO_DIR' not in plan.environment.set


def test_asset_ambiguity_suggestions_and_validation(scene):
    repo, admin, project, user, resolver = scene
    for code in ('chr1','chr000001','../chr00001','chr*'):
        with pytest.raises(ResolutionError) as error:
            resolver.resolve(ResolveRequest('demo',code))
        assert error.value.code=='invalid_asset'
    with pytest.raises(ResolutionError) as error:
        resolver.resolve(ResolveRequest('demo','chr00002'))
    assert error.value.code=='asset_not_found' and error.value.details['suggestions'][0]['code']=='chr00001'
    (asset_root(project).parent/'chr00001_duplicate').mkdir()
    with pytest.raises(ResolutionError) as error:
        resolver.resolve(ResolveRequest('demo','chr00001'))
    assert error.value.code=='asset_ambiguous' and len(error.value.details['candidates'])==2
    assert len(resolver.list_assets('demo'))==2
    admin.archive('projects', project['id'], 2)
    assert resolver.list_projects()==[]
    with pytest.raises(ResolutionError): resolver.resolve(ResolveRequest('demo'))


def test_symlink_containment(scene, tmp_path, can_symlink):
    require_symlink(can_symlink)
    repo, admin, project, user, resolver = scene
    base = asset_root(project)
    (base/'mdl/hip').rmdir()
    outside = tmp_path/'outside'; outside.mkdir()
    (base/'mdl/hip').symlink_to(outside)
    with pytest.raises(ResolutionError, match='escapes'): resolver.resolve(ResolveRequest('demo','chr00001'))
    (base/'mdl/hip').unlink()
    (base/'mdl/hip').symlink_to(base/'mdl.alex/hip')
    assert resolver.resolve(ResolveRequest('demo','chr00001')).environment.set['HIP_DIR']==(base/'mdl/hip').as_posix()
    (base/'mdl/hip').unlink()
    (base/'mdl/hip').symlink_to(base/'nonexistent')
    with pytest.raises(ResolutionError, match='Dangling'): resolver.resolve(ResolveRequest('demo','chr00001'))


def test_custom_layout_and_old_snapshot(scene):
    repo, admin, project, user, resolver = scene
    def edit(layout):
        layout['patterns']['asset']='assets/{asset_type}/{asset_name}/{asset_code}'
        layout['patterns']['workspace']='shared/model'
        layout['patterns']['user_workspace']='artists/{username}'
        layout.pop('export_mappings')
    project=update(repo,admin,project,edit)
    base=Path(project['root'])/'assets/chr/hero/chr00001'
    (base/'shared/model/hip').mkdir(parents=True)
    before=repo.path.read_bytes()
    plan=resolver.resolve(ResolveRequest('demo','chr00001'))
    assert plan.context['destination']==(base/'shared/model').as_posix()
    assert plan.environment.set['HIP_DIR']==(base/'shared/model/hip').as_posix()
    assert before==repo.path.read_bytes()


@pytest.mark.parametrize('variable', ['PATH','HOUDINI_PATH','HOUDINICUSTOM_DIR','HFS_DIR','PROJ_DIR','bad_DIR'])
def test_mapping_rejects_reserved_variables(tmp_path, variable):
    repo=ConfigRepository(tmp_path/'config');layout=starter('film')
    layout['export_mappings'].append(dict(context='project',variable=variable,directory='ref'))
    with pytest.raises(ValidationError):
        AdminService(repo).save('projects',dict(name='X',code='x',type='film',root=str(tmp_path/'prod'),layout=layout),0)
    assert not repo.path.exists()


def test_admin_mapping_save_reopen_and_resolve(scene):
    repo, admin, project, user, resolver=scene
    # Scene already has a credential-less user; give it a web password and sign in.
    admin.set_password(user['id'], 'correct horse battery staple', 2)
    client=create_app(repo.directory).test_client();sign_in(client,username='alex')
    url='/projects/'+project['id']
    page=client.get(url)
    csrf=re.search(r'name="csrf" value="([^"]+)"',page.text).group(1)
    data={k:project[k] for k in ('name','code','type','root')}
    layout=deepcopy(project['layout'])
    layout['export_mappings'].append(dict(context='project',variable='REFERENCE_DIR',directory='ref'))
    data.update(layout=json.dumps(layout),revision=3,csrf=csrf)
    assert client.post(url,data=data).status_code==302
    assert 'REFERENCE_DIR' in client.get(url).text
    assert resolver.resolve(ResolveRequest('demo')).environment.set['REFERENCE_DIR']==(Path(project['root'])/'ref').as_posix()
    assert client.post(url,data=data).status_code==409
    layout['export_mappings'][-1]['directory']='../escape';data.update(layout=json.dumps(layout),revision=4)
    assert client.post(url,data=data).status_code==400


def test_json_cli_and_shorthand(scene,capsys):
    repo, admin, project, user, resolver=scene
    prefix=['--config-dir',str(repo.directory)]
    for target in [['chr00001'],['obj','chr00001'],['o','chr00001','mdl'],['chr','1']]:
        assert main(prefix+['resolve','demo']+target)==0
        result=json.loads(capsys.readouterr().out)
        assert result['success'] and result['context']['asset']['code']=='chr00001'
    assert main(prefix+['resolve','demo','chr','100000'])==1
    assert not json.loads(capsys.readouterr().out)['success']
    assert main(prefix+['assets','demo'])==0
    assert len(json.loads(capsys.readouterr().out)['assets'])==1
    assert main(prefix+['resolve','missing'])==1
    assert json.loads(capsys.readouterr().out)['error']['code']=='project_not_found'


def test_no_destination_and_contained_discovery(scene,tmp_path,can_symlink):
    require_symlink(can_symlink)
    repo, admin, project, user, resolver=scene
    empty=asset_root(project).parent/'chr00002_empty';empty.mkdir()
    with pytest.raises(ResolutionError) as error:
        resolver.resolve(ResolveRequest('demo','chr00002'))
    assert error.value.code=='destination_missing'
    (empty/'mdl.alex/hip').mkdir(parents=True)
    plan=resolver.resolve(ResolveRequest('demo','chr00002'),CallerContext(username='alex'))
    assert 'MDL_MDL_DIR' not in plan.environment.set
    assert any(d['code']=='shared_workspace_missing' for d in plan.diagnostics)
    outside=tmp_path/'external';outside.mkdir()
    (asset_root(project).parent/'chr00003_escape').symlink_to(outside)
    with pytest.raises(ResolutionError,match='escapes'):resolver.list_assets('demo')


def test_custom_export_cleanup_and_empty_mappings(scene):
    repo, admin, project, user, resolver=scene
    def edit(layout): layout['export_mappings']=[]
    update(repo,admin,project,edit)
    caller=CallerContext(environment={'CUSTOM_DIR':'old','PATH':'keep','HIP_DIR':'old'}, managed_variables=('CUSTOM_DIR',))
    plan=resolver.resolve(ResolveRequest('demo'),caller)
    assert plan.environment.unset==['CUSTOM_DIR','HIP_DIR']
    assert set(plan.environment.set)=={'PROJ_DIR','PROJECT_NAME','CONDOR_PROJECT_NAME'}


def test_cli_argument_errors_are_json(capsys):
    assert main(['resolve'])==1
    assert json.loads(capsys.readouterr().out)['error']['code']=='invalid_arguments'


def test_missing_configuration_and_root_are_read_only(tmp_path):
    repo=ConfigRepository(tmp_path/'config')
    with pytest.raises(ResolutionError): Resolver(repo).resolve(ResolveRequest('unknown'))
    assert not repo.directory.exists()
    AdminService(repo).save('projects',dict(name='Missing',code='missing',type='film',root=str(tmp_path/'missing'),layout=starter('film')),0)
    with pytest.raises(ResolutionError) as error: Resolver(repo).resolve(ResolveRequest('missing'))
    assert error.value.code=='destination_missing'
    assert not (tmp_path/'missing').exists()
