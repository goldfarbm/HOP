from copy import deepcopy
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import pytest
from hop.config_repository import ConfigRepository, AdminService
from hop.layouts import starter
from hop.models import ValidationError
from hop.resolution import Resolver, ResolveRequest
from hop.shell_integration import initialization, quote, transition, read_state, STATE_VARIABLE
from hop.admin.app import create_app
from conftest import bootstrap, require_shell

SHELLS=['bash','zsh','tcsh']

@pytest.fixture
def workspace(tmp_path):
    repo=ConfigRepository(tmp_path/'config');admin=AdminService(repo)
    literal="  'quotes' \"double\" $VALUE `literal` !history \\!\nnext\tline  "
    for code in ('demo','other'):
        root=tmp_path/(code+" space '$!`");(root/'bin').mkdir(parents=True)
        layout=starter('film');layout['shot_tasks']=['lighting']
        if code=='demo':
            layout['environment_settings']=[
                dict(context='project',variable='REVIEW_MODE',value=literal),
                dict(context='project',variable='ORIGINAL_EMPTY',value='changed'),
                dict(context='shot',variable='REVIEW_MODE',value='shot value'),
                dict(context='shot_task',variable='TASK_SETTING',value='$(touch '+str(tmp_path/'executed')+')'),
            ]
        admin.save('projects',dict(name=code,code=code,type='film',root=str(root),layout=layout),repo.read()['revision'])
        (root/'seq/002/002_010/build/lighting').mkdir(parents=True)
    return repo,literal


def session(tmp_path,shell,repo,commands,environment=None,start=None):
    init=tmp_path/('init.'+shell);init.write_text(initialization(shell))
    interpreter=quote(sys.executable,shell)
    code='import os,json,sys; print("SNAP "+json.dumps(dict(label=sys.argv[1],status=int(sys.argv[2]),cwd=os.getcwd(),env=dict(os.environ))))'
    def snap(label):
        status='$status' if shell=='tcsh' else '$?'
        return interpreter+' -c '+quote(code,shell)+' '+quote(label,shell)+' '+status
    lines=['source '+quote(str(init),shell)]
    for item in commands:
        lines.append(snap(item[1]) if isinstance(item,tuple) else item)
    script=tmp_path/('run.'+shell);script.write_text('\n'.join(lines)+'\n')
    env=dict(os.environ,HOP_CONFIG_DIR=str(repo.directory),PATH='/usr/bin:/bin',PROJ_DIR='original project',REVIEW_MODE='before',ORIGINAL_EMPTY='')
    env.pop(STATE_VARIABLE,None)
    if environment:env.update(environment)
    args=['/bin/bash','--noprofile','--norc'] if shell=='bash' else ['/bin/'+shell,'-f']
    result=subprocess.run(args+[str(script)],cwd=start or tmp_path,env=env,capture_output=True,text=True,timeout=30)
    snapshots=[json.loads(line[5:]) for line in result.stdout.splitlines() if line.startswith('SNAP ')]
    assert result.returncode==0,(result.stdout,result.stderr)
    assert len(snapshots)==sum(isinstance(c,tuple) for c in commands),(result.stdout,result.stderr)
    return snapshots,result


@pytest.mark.parametrize('shell',SHELLS)
def test_hop_switch_failure_leave_and_literal_roundtrip(tmp_path,workspace,shell):
    require_shell(shell)
    repo,literal=workspace
    snaps,result=session(tmp_path,shell,repo,[
        'hop demo',('snap','first'),'hop demo',('snap','repeat'),
        'hop demo -seq 2 -sht 10 --task lighting',('snap','task'),
        'hop missing',('snap','failed'),
        'hop other',('snap','other'),'hop leave',('snap','leave'),
        'hop leave',('snap','leave_again'),
    ])
    first,repeat,task,failed,other,left,again=snaps
    assert first['status']==0 and first['env']['REVIEW_MODE']==literal
    assert repeat['env']['PATH']==first['env']['PATH']
    assert first['env']['PATH'].split(':').count(first['env']['PROJ_DIR']+'/bin')==1
    assert task['env']['REVIEW_MODE']=='shot value'
    assert task['env']['HIP_DIR']==task['env']['TASK_DIR']==task['cwd']
    assert task['env']['TASK_SETTING'].startswith('$(touch ')
    assert not (tmp_path/'executed').exists()
    assert failed['status']!=0 and failed['cwd']==task['cwd']
    for key in ('PROJ_DIR','PATH','REVIEW_MODE','TASK_SETTING',STATE_VARIABLE):assert failed['env'][key]==task['env'][key]
    assert other['env']['REVIEW_MODE']=='before' and other['env']['ORIGINAL_EMPTY']==''
    assert 'TASK_SETTING' not in other['env'] and 'TASK_DIR' not in other['env']
    assert other['env']['PATH']==other['env']['PROJ_DIR']+'/bin:/usr/bin:/bin'
    assert left['env']['PROJ_DIR']=='original project' and left['env']['PATH']=='/usr/bin:/bin'
    assert left['env']['REVIEW_MODE']=='before' and left['env']['ORIGINAL_EMPTY']==''
    # Leave returns to the cwd recorded by the last enter ('hop other' was run from the task dir).
    assert STATE_VARIABLE not in left['env'] and left['cwd']==task['cwd']==again['cwd']
    assert again['env']['PATH']==left['env']['PATH']


@pytest.mark.parametrize('shell',SHELLS)
def test_leave_returns_to_pre_hop_directory(tmp_path,workspace,shell):
    require_shell(shell)
    repo,_=workspace
    origin=tmp_path/'origin';origin.mkdir()
    root=repo.read()['projects'][0]['root']
    snaps,_=session(tmp_path,shell,repo,
        ['hop demo',('snap','in'),'hop leave',('snap','out')],start=origin)
    inn,out=snaps
    assert inn['status']==0 and inn['cwd']==str(root)
    # Leave restores the environment and cd's back to the origin directory.
    assert out['status']==0 and out['cwd']==str(origin)
    assert out['env']['PROJ_DIR']=='original project' and out['env']['PATH']=='/usr/bin:/bin'
    assert out['env']['REVIEW_MODE']=='before' and STATE_VARIABLE not in out['env']


@pytest.mark.parametrize('shell',SHELLS)
def test_leave_refuses_a_deleted_origin(tmp_path,workspace,shell):
    require_shell(shell)
    repo,_=workspace
    origin=tmp_path/'origin';origin.mkdir()
    root=repo.read()['projects'][0]['root']
    snaps,_=session(tmp_path,shell,repo,
        ['hop demo',('snap','in'),'rm -rf '+quote(str(origin),shell),'hop leave',('snap','out')],start=origin)
    inn,out=snaps
    assert inn['status']==0 and inn['cwd']==str(root)
    # Gone origin: leave fails, changes nothing, and stays put.
    assert out['status']!=0 and out['cwd']==str(root)
    assert out['env']['PROJ_DIR']==str(root) and STATE_VARIABLE in out['env']


@pytest.mark.parametrize('shell',SHELLS)
def test_three_command_forms_and_inspection_do_not_apply(tmp_path,workspace,shell):
    require_shell(shell)
    repo,_=workspace
    snaps,_=session(tmp_path,shell,repo,[
        'hop demo --sequence 2 --shot 10',('snap','long'),
        'hop demo -seq 2 -sht 10',('snap','short'),
        'hop demo 2 10',('snap','positional'),
        'hop resolve other',('snap','inspect'),
        'hop demo -seq 2 --sequence 2 --shot 10',('snap','duplicate'),
    ])
    assert snaps[0]['cwd']==snaps[1]['cwd']==snaps[2]['cwd']==snaps[3]['cwd']==snaps[4]['cwd']
    assert all(s['status']==0 for s in snaps[:4]) and snaps[4]['status']!=0
    assert snaps[3]['env']['PROJ_DIR']==snaps[2]['env']['PROJ_DIR']


@pytest.mark.parametrize('shell',SHELLS)
def test_preexisting_bin_and_user_path_changes_survive(tmp_path,workspace,shell):
    require_shell(shell)
    repo,_=workspace;root=repo.read()['projects'][0]['root'];path='/usr/bin:'+root+'/bin:/bin'
    add='setenv PATH "/custom:$PATH"' if shell=='tcsh' else 'export PATH="/custom:$PATH"'
    snaps,_=session(tmp_path,shell,repo,['hop demo',('snap','first'),add,'hop other','hop leave',('snap','left')],{'PATH':path})
    assert snaps[0]['env']['PATH']==path
    assert snaps[1]['env']['PATH']=='/custom:'+path


@pytest.mark.parametrize('shell',['bash','zsh'])
@pytest.mark.parametrize('declaration',['readonly REVIEW_MODE=locked','REVIEW_MODE=local; export -n REVIEW_MODE' ])
def test_shell_local_or_readonly_conflict_prevents_changes(tmp_path,workspace,shell,declaration):
    require_shell(shell)
    repo,_=workspace
    if shell=='zsh' and 'export -n' in declaration:declaration='typeset +x REVIEW_MODE; REVIEW_MODE=local'
    snaps,_=session(tmp_path,shell,repo,[declaration,('snap','before'),'hop demo',('snap','after')])
    assert snaps[1]['status']!=0 and snaps[1]['cwd']==snaps[0]['cwd']
    assert snaps[1]['env']['PROJ_DIR']=='original project' and STATE_VARIABLE not in snaps[1]['env']


def test_pure_transition_restores_absent_and_empty_path():
    plan={'environment':{'set':{'FOO':'new'},'path_prepend':['/project/bin']}}
    for initial in ({},{'PATH':''}):
        updates,unsets=transition(initial,plan);active=dict(initial,**updates)
        updates,unsets=transition(active)
        for key in unsets:active.pop(key,None)
        active.update(updates)
        assert active==initial
    with pytest.raises(ValidationError):transition({STATE_VARIABLE:'bad'})
    # The invalid entry carries the build's PATH separator (windows_plan Step 4:
    # ':' is a legal character in a drive-absolute Windows PATH entry).
    bad=deepcopy(plan);bad['environment']['path_prepend']=['/bad'+os.pathsep+'path/bin']
    with pytest.raises(ValidationError):transition({},bad)


def test_transition_records_and_validates_origin_cwd():
    plan={'environment':{'set':{'FOO':'new'}}}
    updates,_=transition({},plan,cwd='/origin')
    assert read_state(dict(updates))['cwd']=='/origin'
    # No cwd supplied (legacy behavior): leave will not cd.
    updates,_=transition({},plan)
    assert read_state(dict(updates))['cwd'] is None
    # A legacy 3-key state still reads.
    legacy=base64.b64encode(json.dumps({'version':1,'originals':{},'path_entry':None}).encode()).decode()
    assert read_state({STATE_VARIABLE:legacy})['cwd'] is None
    with pytest.raises(ValidationError):transition({},plan,cwd='relative')
    with pytest.raises(ValidationError):transition({},plan,cwd='/bad\x00dir')


@pytest.mark.parametrize('name',['PATH','HOME','BASH_ENV','PROMPT_COMMAND','LD_PRELOAD','DYLD_LIBRARY_PATH','HOUDINI_PATH','HFS','PROJ_DIR','HIP_DIR','HOP_CONFIG_DIR'])
def test_literal_reserved_names_rejected(tmp_path,name):
    layout=starter('film');layout['environment_settings']=[dict(context='project',variable=name,value='anything')]
    with pytest.raises(ValidationError):AdminService(ConfigRepository(tmp_path/'config')).save('projects',dict(name='X',code='x',type='film',root=str(tmp_path/'root'),layout=layout),0)


def test_admin_literal_preserves_whitespace_and_old_snapshots(workspace):
    repo,literal=workspace;project=repo.read()['projects'][0];client=create_app(repo.directory).test_client();bootstrap(client)
    url='/projects/'+project['id'];page=client.get(url);csrf=re.search(r'name="csrf" value="([^"]+)"',page.text).group(1)
    data={k:project[k] for k in ('name','code','type','root')};layout=deepcopy(project['layout'])
    layout['environment_settings'].append(dict(context='project',variable='EXACT_VALUE',value=' \n $VALUE\t '))
    data.update(layout=json.dumps(layout),csrf=csrf,revision=3)
    assert client.post(url,data=data).status_code==302
    assert 'EXACT_VALUE' in client.get(url).text
    plan=Resolver(repo).resolve(ResolveRequest('demo'))
    assert plan.environment.set['EXACT_VALUE']==' \n $VALUE\t '
    layout.pop('environment_settings');data['layout']=layout
    AdminService(repo).save('projects',{k:data[k] for k in ('name','code','type','root','layout')},4,project['id'])
    assert 'EXACT_VALUE' not in Resolver(repo).resolve(ResolveRequest('demo')).environment.set


@pytest.mark.parametrize('shell',SHELLS)
def test_help_inactive_leave_and_failed_cd(tmp_path,workspace,shell):
    require_shell(shell)
    from hop.shell_integration import render
    repo,_=workspace
    stale=tmp_path/('stale.'+shell)
    stale.write_text(render(shell,{'REVIEW_MODE':'must not apply'},[],str(tmp_path/'gone')))
    snaps,result=session(tmp_path,shell,repo,[
        'hop leave',('snap','inactive'), 'hop',('snap','help'),
        'source '+quote(str(stale),shell),('snap','failed_cd')])
    assert snaps[0]['status']==snaps[1]['status']==0
    assert snaps[2]['status']!=0
    assert all(s['cwd']==str(tmp_path) and s['env']['REVIEW_MODE']=='before' for s in snaps)


def test_disabled_bin_and_literal_validation(workspace):
    repo,_=workspace;admin=AdminService(repo);project=repo.read()['projects'][0]
    data=deepcopy({k:project[k] for k in ('name','code','type','root','layout')})
    data['layout']['disabled_directories']=['project:bin']
    admin.save('projects',data,2,project['id'])
    assert Resolver(repo).resolve(ResolveRequest('demo')).environment.path_prepend==[]
    data['layout']['environment_settings'][0]['value']='bad\x00value'
    with pytest.raises(ValidationError):admin.save('projects',data,3,project['id'])
