"""Full web configuration/creation and actual shell navigation in disposable trees."""
import json
import os
from pathlib import Path
import re
import subprocess
import pytest
from hop.admin.app import create_app
from conftest import bootstrap, require_shells, require_symlink
from hop.cli import main
from hop.compatibility import check_project
from hop.config_repository import ConfigRepository, AdminService
from hop.layouts import starter
from hop.shell_integration import initialization


def csrf(page):
    return re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)


@pytest.fixture(params=['film', 'episodic'])
def workflow(tmp_path, request):
    repo = ConfigRepository(tmp_path / 'config')
    client = create_app(repo.directory).test_client()
    bootstrap(client)
    layout = starter(request.param)
    layout['asset_tasks'] = ['model']
    layout['shot_tasks'] = ['lighting']
    layout['environment_settings'] = [dict(context='project', variable='REVIEW_MODE', value='daily')]
    root = tmp_path / 'production space'
    response = client.post('/projects/new', data=dict(
        csrf=csrf(client.get('/projects/new')), revision=1, name='Demo', code='demo',
        type=request.param, root=str(root), layout=json.dumps(layout)))
    assert response.status_code == 302 and not root.exists()
    user = client.post('/users/new', data=dict(csrf=csrf(client.get('/users/new')), revision=2,
        username='artist', display_name='Artist', email='', system_username='', role='User'))
    assert user.status_code == 302
    project = repo.read()['projects'][0]
    # Roles milestone: the shell hop below runs as 'artist', so grant that user
    # an Artist membership in demo (non-members are denied at resolve()).
    artist_id = next(u['id'] for u in repo.read()['users'] if u['username']=='artist')
    AdminService(repo).set_project_members(project['id'], [{'user':artist_id,'role':'artist'}], repo.read()['revision'])
    url = '/projects/'+project['id']+'/directories'

    def create(kind, **values):
        token = csrf(client.get(url))
        page = client.post(url, data=dict(csrf=token, action='preview', kind=kind, **values))
        assert page.status_code == 200
        signed = re.search(r'name="plan_token" value="([^"]+)"', page.text).group(1)
        result = client.post(url, data=dict(csrf=token, action='apply', plan_token=signed))
        assert result.status_code == 200

    create('project')
    parent = dict(episode='1') if request.param == 'episodic' else {}
    create('shot', sequence='2', shot='10', **parent)
    create('shot_task', sequence='2', shot='10', task='lighting', **parent)
    asset = dict(asset_type='chr', asset_number='1', asset_name='funny_bunny')
    create('asset', **asset)
    create('workspace', username='artist', **asset)
    create('asset_task', task='model', **asset)
    return repo, root, parent


def test_complete_admin_creation_navigation(workflow, tmp_path):
    require_shells('bash', 'zsh', 'tcsh')
    repo, root, parent = workflow
    before = repo.path.read_bytes()
    report = check_project(repo, 'demo')
    assert report['compatible'], report['issues']
    assert report['entities']['asset'] == report['entities']['shot'] == 1
    assert repo.path.read_bytes() == before
    shot = root / ('epd/0001/002_010' if parent else 'seq/002/002_010')
    for shell in ('bash', 'zsh', 'tcsh'):
        init = tmp_path / ('init.'+shell)
        init.write_text(initialization(shell))
        suffix = ' --episode 1' if parent else ''
        script = '\n'.join([
            'source "'+str(init)+'"',
            'hop demo -seq 2 -sht 10 --task lighting'+suffix,
            'pwd', 'printenv TASK_ID', 'printenv HIP_DIR', 'printenv REVIEW_MODE',
            'hop demo chr00001 --username artist', 'pwd',
            'hop demo chr00001 --task model', 'pwd',
            'hop check demo', 'hop leave', 'pwd',
        ])
        result = subprocess.run(['/bin/'+shell, '-f' if shell == 'tcsh' else '--norc' if shell == 'bash' else '-f', '-c', script],
            env=dict(os.environ, HOP_CONFIG_DIR=str(repo.directory)), capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        lines = result.stdout.splitlines()
        assert lines[:4] == [str(shot/'build/lighting'), 'lighting', str(shot/'build/lighting'), 'daily']
        asset = root/'objects/chr/chr00001_funny_bunny'
        assert lines[4:6] == [str(asset/'mdl.artist'), str(asset/'model')]
        assert '"compatible": true' in result.stdout
        # Leave returns to the cwd recorded by the last enter ('hop demo chr00001 --task model').
        assert lines[-1] == str(asset/'mdl.artist')
    assert repo.path.read_bytes() == before


def test_audit_mismatches_no_writes(workflow, tmp_path, capsys, can_symlink):
    require_symlink(can_symlink)
    repo, root, parent = workflow
    (root/'logs').rmdir()
    (root/'logs').write_text('keep this file')
    (root/'objects/chr/chr0001_bad').mkdir()
    asset = root/'objects/chr/chr00001_funny_bunny'
    (asset/'mdl/hip').rmdir()
    outside = tmp_path/'outside'; outside.mkdir()
    (asset/'mdl/hip').symlink_to(outside, target_is_directory=True)
    snapshot = {str(p): p.lstat().st_mtime_ns for p in tmp_path.rglob('*')}
    report = check_project(repo, 'demo')
    assert not report['compatible']
    assert {'name_mismatch', 'directory_conflict'} <= {r['code'] for r in report['issues']}
    assert any('escapes' in r['message'] for r in report['issues'])
    assert snapshot == {str(p): p.lstat().st_mtime_ns for p in tmp_path.rglob('*')}
    assert main(['--config-dir', str(repo.directory), 'check', 'demo']) == 2
    assert json.loads(capsys.readouterr().out)['success'] is True
    assert main(['--config-dir', str(repo.directory), 'check', 'unknown']) == 1
    assert json.loads(capsys.readouterr().out)['success'] is False


def test_disabled_and_missing_optional_contexts(workflow):
    repo, root, parent = workflow
    p = repo.read()['projects'][0]
    data = {k:p[k] for k in ('name','code','type','root','layout')}
    data['layout']['disabled_directories'].append('project:logs')
    data['layout']['asset_tasks'].append('rig')
    data['layout']['shot_tasks'].append('comp')
    AdminService(repo).save('projects', data, repo.read()['revision'], p['id'])
    (root/'logs').rmdir()
    assert check_project(repo,'demo')['compatible']
    (root/'objects/chr/chr00001_funny_bunny/mdl/otl').rmdir()
    assert any(row['code']=='directory_missing' for row in check_project(repo,'demo')['issues'])


def test_missing_root_and_archived_project(tmp_path):
    from hop.config_repository import AdminService
    from hop.models import ValidationError
    repo = ConfigRepository(tmp_path/'config')
    service = AdminService(repo)
    p = service.save('projects', dict(name='Existing', code='existing', type='film',
        root=str(tmp_path/'missing'), layout=starter('film')), 0)
    report = check_project(repo, 'existing')
    assert report['issues'][0]['code'] == 'directory_missing'
    assert not (tmp_path/'missing').exists()
    service.archive('projects', p['id'], 1)
    with pytest.raises(ValidationError):
        check_project(repo, 'existing')


def test_static_legacy_export_comparison():
    from hop.exports import default_mappings
    # legacy_reference/ is never committed (deployment-milestone decision), so the
    # audit compares against a fixture derived from it: every `setenv NAME` the
    # legacy hop script exports. Regeneration recipe is in the fixture header.
    fixture = Path(__file__).resolve().parent/'fixtures'/'legacy_hop_setenv.txt'
    exported = {line.strip() for line in fixture.read_text().splitlines()
                if line.strip() and not line.startswith('#')}
    current = {r['variable'] for r in default_mappings()}
    # BOARDS_DIR is an intentional directory-builder-derived addition.
    assert current - exported == {'BOARDS_DIR'}
    assert {'HIP_DIR', 'SCENES_DIR', 'MDL_HIP_DIR', 'DELIVERY_DIR'} <= current & exported
    assert 'HOUDINICUSTOM_DIR' not in current


def test_custom_layout_internal_symlink_and_duplicate_identity(tmp_path, can_symlink):
    require_symlink(can_symlink)
    from hop.config_repository import AdminService
    from hop.provisioning import Provisioner, ProvisionRequest
    repo = ConfigRepository(tmp_path/'config')
    layout = starter('film')
    layout['patterns']['asset'] = 'assets/{asset_type}/{asset_code}-{asset_name}'
    layout['padding']['asset'] = 2
    p = AdminService(repo).save('projects', dict(name='Custom', code='custom', type='film',
        root=str(tmp_path/'root'), layout=layout), 0)
    pro = Provisioner(repo)
    for kind, values in [('project', {}), ('asset', dict(asset_type='chr', asset_number='1', asset_name='funny_bunny'))]:
        assert pro.apply(pro.plan(ProvisionRequest(p['id'], kind, **values))).success
    root = Path(p['root'])
    hip = root/'assets/chr/chr01-funny_bunny/mdl/hip'
    hip.rmdir()
    (root/'shared_hip').mkdir()
    hip.symlink_to(root/'shared_hip', target_is_directory=True)
    assert check_project(repo, 'custom')['compatible']
    from hop.resolution import Resolver
    assert Resolver(repo).list_assets('custom')[0]['name'] == 'funny_bunny'
    (root/'assets/chr/chr01-other').mkdir()
    report = check_project(repo, 'custom')
    assert any(row['code']=='asset_identity_mismatch' for row in report['issues'])
    assert any(row['code']=='directory_missing' for row in report['issues'])
