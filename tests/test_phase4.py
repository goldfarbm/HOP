from copy import deepcopy
from pathlib import Path
import json
import os
import re
import pytest
from hop.admin.app import create_app
from conftest import bootstrap, require_symlink
from hop.cli import main
from hop.config_repository import ConfigRepository, AdminService
from hop.exports import mappings, NEW_GROUPS
from hop.layouts import starter
from hop.provisioning import Provisioner, ProvisionRequest
from hop.resolution import Resolver, ResolveRequest, CallerContext, ResolutionError


@pytest.fixture(params=['film','episodic'])
def production(tmp_path,request):
    repo=ConfigRepository(tmp_path/'config');admin=AdminService(repo)
    layout=starter(request.param)
    layout['asset_tasks']=['model'];layout['shot_tasks']=['lighting']
    layout['directories']['episode']=['ref']
    layout['directories']['sequence']=['ref']
    layout['export_mappings'].extend([
        dict(context='episode',variable='REFERENCE_DIR',directory='ref'),
        dict(context='sequence',variable='REFERENCE_DIR',directory='ref'),
        dict(context='shot',variable='REFERENCE_DIR',directory='hip'),
        dict(context='shot_task',variable='REFERENCE_DIR',directory='.'),
        dict(context='asset_task',variable='REFERENCE_DIR',directory='.'),
    ])
    p=admin.save('projects',dict(name='Demo',code='demo',type=request.param,root=str(tmp_path/'root'),layout=layout),0)
    pro=Provisioner(repo)
    def create(kind,**values):
        result=pro.apply(pro.plan(ProvisionRequest(p['id'],kind,**values)))
        assert result.success
    create('project')
    parent={'episode':'1'} if request.param=='episodic' else {}
    if parent: create('episode',**parent)
    create('sequence',sequence='2',**parent)
    for shot in ('10','2','1'): create('shot',sequence='2',shot=shot,**parent)
    create('shot',sequence='12',shot='1',**parent)
    create('shot_task',sequence='2',shot='2',task='lighting',**parent)
    create('asset',asset_type='chr',asset_number='1',asset_name='bunny')
    create('asset_task',asset_type='chr',asset_number='1',asset_name='bunny',task='model')
    return repo,admin,p,Resolver(repo),parent


def test_sequence_exact_numeric_listing_and_shot_exports(production):
    repo,admin,p,resolver,parent=production
    plan=resolver.resolve(ResolveRequest('demo',sequence='2',**parent))
    assert plan.context['kind']=='sequence'
    assert [s['shot'] for s in plan.context['available_shots']]==['001','002','010']
    assert all(s['sequence']=='002' for s in plan.context['available_shots'])
    assert 'SHOT_DIR' not in plan.environment.set
    assert plan.environment.set['SEQ_CODE']=='002'
    shot=resolver.resolve(ResolveRequest('demo',sequence='2',shot='2',**parent))
    assert shot.context['kind']=='shot'
    assert shot.environment.set['HIP_DIR']==(Path(shot.context['destination'])/'hip').as_posix()
    assert shot.environment.set['GEO_DIR']==(Path(shot.context['destination'])/'rndr/geo').as_posix()
    assert shot.environment.set['SHOT_CODE']=='002'
    if parent:
        episode=resolver.resolve(ResolveRequest('demo',episode='1'))
        assert episode.context['available_sequences']==['002','012']
        assert episode.environment.set['EPD_DIR'].endswith('/epd/0001')
        with pytest.raises(ResolutionError,match='No shots establish'):
            resolver.resolve(ResolveRequest('demo',episode='1',sequence='99'))


def test_task_overrides_parent_exports_and_read_only(production):
    repo,admin,p,resolver,parent=production
    snapshot=repo.path.read_bytes(),dict(os.environ),Path.cwd()
    plan=resolver.resolve(ResolveRequest('demo',sequence='2',shot='2',task='lighting',**parent))
    assert plan.context['kind']=='shot_task'
    assert plan.environment.set['TASK_ID']=='lighting'
    assert plan.environment.set['TASK_DIR']==plan.context['destination']
    assert plan.environment.set['HIP_DIR']==plan.environment.set['SCENES_DIR']==plan.context['destination']
    assert plan.environment.set['REFERENCE_DIR']==plan.context['destination']
    assert plan.environment.set['SHOT_DIR']==plan.context['shot']['path']
    assert plan.environment.set['OTL_DIR']==(Path(plan.context['shot']['path'])/'otl').as_posix()
    assert snapshot==(repo.path.read_bytes(),dict(os.environ),Path.cwd())
    asset=resolver.resolve(ResolveRequest('demo',asset='chr00001',task='model'))
    assert asset.context['destination'].endswith('/chr00001_bunny/model')
    assert asset.environment.set['ASSET_NAME']=='bunny'
    assert 'MDL_HIP_DIR' in asset.environment.set
    assert 'MDL_DIR' not in asset.environment.set


def test_no_modeling_workspace_required_and_scope_enforcement(production):
    repo,admin,p,resolver,parent=production
    root=Path(p['root'])
    bare=root/'objects/chr/chr00003_bare';(bare/'model').mkdir(parents=True)
    plan=resolver.resolve(ResolveRequest('demo',asset='chr00003',task='model'))
    assert plan.context['destination']==(bare/'model').as_posix()
    assert not any(k.startswith('MDL_') for k in plan.environment.set)
    with pytest.raises(ResolutionError) as error:
        resolver.resolve(ResolveRequest('demo',asset='chr00003',task='lighting'))
    assert error.value.code=='task_not_allowed'
    with pytest.raises(ResolutionError) as error:
        resolver.resolve(ResolveRequest('demo',sequence='2',shot='1',task='lighting',**parent))
    assert error.value.code=='task_missing'
    with pytest.raises(ResolutionError) as error:
        resolver.resolve(ResolveRequest('demo',sequence='2',shot='2',task='model',**parent))
    assert error.value.code=='task_not_allowed'


def test_cleanup_across_shot_task_asset_project(production):
    repo,admin,p,resolver,parent=production
    shot=resolver.resolve(ResolveRequest('demo',sequence='2',shot='2',task='lighting',**parent))
    caller=CallerContext(environment=dict(shot.environment.set,UNRELATED='keep'),managed_variables=shot.environment.managed_variables)
    asset=resolver.resolve(ResolveRequest('demo',asset='chr00001'),caller)
    assert {'TASK_ID','TASK_DIR','SHOT_DIR','SHOT_ID','SEQ_ID','REFERENCE_DIR'} <= set(asset.environment.unset)
    assert 'UNRELATED' not in asset.environment.unset
    project=resolver.resolve(ResolveRequest('demo'),CallerContext(environment=asset.environment.set,managed_variables=asset.environment.managed_variables))
    assert {'MDL_DIR','ASSET_DIR','HIP_DIR'} <= set(project.environment.unset)


@pytest.mark.parametrize('values',[
    dict(sequence='1000'),dict(sequence='1a'),dict(shot='1'),dict(task='lighting'),
    dict(asset='chr00001',sequence='2'),dict(asset='chr00001',task='model',workspace='mdl'),
])
def test_invalid_requests(production,values):
    repo,admin,p,resolver,parent=production
    with pytest.raises(ResolutionError):resolver.resolve(ResolveRequest('demo',**dict(parent,**values)))


def test_new_context_admin_save_and_task_override_precedence(production):
    repo,admin,p,resolver,parent=production
    client=create_app(repo.directory).test_client();bootstrap(client);url='/projects/'+p['id'];page=client.get(url)
    csrf=re.search(r'name="csrf" value="([^"]+)"',page.text).group(1)
    data={k:p[k] for k in ('name','code','type','root')};layout=deepcopy(p['layout'])
    layout['export_mappings'].append(dict(context='shot_task',variable='HIP_DIR',directory='custom'))
    layout['directories']['shot_task'].append('custom')
    data.update(layout=json.dumps(layout),csrf=csrf,revision=2)
    assert client.post(url,data=data).status_code==302
    assert 'shot_task' in client.get(url).text
    plan=resolver.resolve(ResolveRequest('demo',sequence='2',shot='2',task='lighting',**parent))
    (Path(plan.context['destination'])/'custom').mkdir()
    plan=resolver.resolve(ResolveRequest('demo',sequence='2',shot='2',task='lighting',**parent))
    assert plan.environment.set['HIP_DIR']==plan.context['destination']


def test_cli_discovery_and_aliases(production,capsys):
    repo,admin,p,resolver,parent=production
    prefix=['--config-dir',str(repo.directory)]
    args=['--episode','1'] if parent else []
    assert main(prefix+['resolve','demo','--sequence','2']+args)==0
    output=json.loads(capsys.readouterr().out)
    assert output['context']['kind']=='sequence' and len(output['context']['available_shots'])==3
    assert main(prefix+['resolve','demo','s','2','2','lighting']+args)==0
    assert json.loads(capsys.readouterr().out)['context']['kind']=='shot_task'
    assert main(prefix+['shots','demo','--sequence','2']+args)==0
    assert [s['shot'] for s in json.loads(capsys.readouterr().out)['shots']]==['001','002','010']
    assert main(prefix+['sequences','demo']+args)==0
    assert [s['sequence'] for s in json.loads(capsys.readouterr().out)['sequences']]==['002','012']
    if parent:
        assert main(prefix+['resolve','demo','e','1'])==0
        assert json.loads(capsys.readouterr().out)['context']['kind']=='episode'
        assert main(prefix+['episodes','demo'])==0
        assert json.loads(capsys.readouterr().out)['episodes'][0]['episode']=='0001'


def test_old_layout_defaults_and_configured_width_only(production):
    repo,admin,p,resolver,parent=production
    data=deepcopy({k:p[k] for k in ('name','code','type','root','layout')})
    for group in NEW_GROUPS:data['layout']['directories'].pop(group)
    data['layout']['export_mappings']=[r for r in data['layout']['export_mappings'] if r['context'] in ('project','selected_workspace','shared_workspace')]
    admin.save('projects',data,1,p['id'])
    before=repo.path.read_bytes()
    plan=resolver.resolve(ResolveRequest('demo',sequence='2',shot='2',**parent))
    assert 'HIP_DIR' in plan.environment.set
    assert repo.path.read_bytes()==before
    # A legacy alternate-width path must not be selected or listed.
    pattern=p['layout']['patterns']['shot']
    path=Path(p['root'])/pattern.format(episode='001',sequence='03',shot='04')
    path.mkdir(parents=True)
    assert all(r['sequence']!='03' for r in resolver.list_structure('demo','shot'))
    with pytest.raises(ResolutionError):resolver.resolve(ResolveRequest('demo',sequence='3',shot='4',**parent))


def test_optional_dirs_disable_and_symlink_escape(production,tmp_path,can_symlink):
    require_symlink(can_symlink)
    repo,admin,p,resolver,parent=production
    plan=resolver.resolve(ResolveRequest('demo',sequence='2',shot='2',**parent));shot=Path(plan.context['destination'])
    (shot/'hip').rmdir()
    plan=resolver.resolve(ResolveRequest('demo',sequence='2',shot='2',**parent))
    assert 'HIP_DIR' not in plan.environment.set and any(d['code']=='directory_missing' for d in plan.diagnostics)
    outside=tmp_path/'outside';outside.mkdir();(shot/'hip').symlink_to(outside)
    with pytest.raises(ResolutionError,match='escapes'):resolver.resolve(ResolveRequest('demo',sequence='2',shot='2',**parent))


def test_custom_disjoint_layout_and_empty_sequence(tmp_path):
    repo=ConfigRepository(tmp_path/'config');layout=starter('film')
    layout['patterns']['sequence']='sequences/{sequence}'
    layout['patterns']['shot']='shots/{sequence}-{shot}'
    layout['padding'].update(sequence=2,shot=4)
    p=AdminService(repo).save('projects',dict(name='X',code='x',type='film',root=str(tmp_path/'root'),layout=layout),0)
    root=Path(p['root']);(root/'shots/02-0010/hip').mkdir(parents=True)
    resolver=Resolver(repo)
    plan=resolver.resolve(ResolveRequest('x',sequence='2',shot='10'))
    assert plan.context['destination']==(root/'shots/02-0010').as_posix()
    assert 'SEQ_DIR' not in plan.environment.set
    assert plan.environment.set['SEQ_ID']=='02'
    (root/'sequences/03').mkdir(parents=True)
    plan=resolver.resolve(ResolveRequest('x',sequence='3'))
    assert plan.context['available_shots']==[]


def test_task_subdirectories_provision_and_disabled_shot_exports(production):
    repo,admin,p,resolver,parent=production
    data=deepcopy({k:p[k] for k in ('name','code','type','root','layout')})
    data['layout']['directories']['asset_task']=['work']
    data['layout']['directories']['shot_task']=['work']
    data['layout']['disabled_directories']=['shot:rndr']
    admin.save('projects',data,1,p['id'])
    pro=Provisioner(repo)
    for kind,kw in [('asset_task',dict(asset_type='chr',asset_number='1',asset_name='bunny',task='model')),
                    ('shot_task',dict(sequence='2',shot='2',task='lighting',**parent))]:
        plan=pro.plan(ProvisionRequest(p['id'],kind,**kw))
        assert (Path(plan.destination)/'work').as_posix() in plan.paths
        assert pro.apply(plan).success
    plan=resolver.resolve(ResolveRequest('demo',sequence='2',shot='2',**parent))
    assert not {'RNDR_DIR','GEO_DIR','IMAGE_DIR'} & set(plan.environment.set)


def test_task_symlink_escape_is_rejected(production,tmp_path,can_symlink):
    require_symlink(can_symlink)
    repo,admin,p,resolver,parent=production
    root=Path(p['root']);asset=root/'objects/chr/chr00004_escape';asset.mkdir()
    outside=tmp_path/'external';outside.mkdir();(asset/'model').symlink_to(outside)
    with pytest.raises(ResolutionError,match='escapes'):
        resolver.resolve(ResolveRequest('demo',asset='chr00004',task='model'))


def test_episode_listing_excludes_missing_explicit_sequence_parents(tmp_path):
    repo=ConfigRepository(tmp_path/'config');layout=starter('episodic')
    layout['patterns']['sequence']='sequences/{episode}/{sequence}'
    layout['patterns']['shot']='shots/{episode}_{sequence}_{shot}'
    p=AdminService(repo).save('projects',dict(name='X',code='x',type='episodic',root=str(tmp_path/'root'),layout=layout),0)
    root=Path(p['root']);(root/'shots/0001_002_003').mkdir(parents=True);(root/'epd').mkdir()
    resolver=Resolver(repo)
    shot=resolver.resolve(ResolveRequest('x',episode='1',sequence='2',shot='3'))
    assert shot.environment.set['EPD_ID']=='0001' and 'EPD_DIR' not in shot.environment.set
    (root/'epd/0001').mkdir();(root/'sequences/0001/003').mkdir(parents=True)
    episode=resolver.resolve(ResolveRequest('x',episode='1'))
    assert episode.context['available_sequences']==['003']
