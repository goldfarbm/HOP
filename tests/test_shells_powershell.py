"""PowerShell shell integration (windows_plan Step 4).

Unit tests run on any host: the platform gates read ``os.name``/``os.pathsep``
at call time, so build fixtures exercise both dialects everywhere. Integration
tests drive a real PowerShell session and skip when no interpreter is present
(pwsh 7 preferred, Windows PowerShell 5.1 acceptable per plan; the Step 7 drill
records which was used). Set HOP_TEST_SHELL_EXE to force a specific interpreter.
"""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import pytest
from hop.config_repository import ConfigRepository, AdminService
from hop.cli import run as cli_run
from hop.environment import literal_reserved, shell_reserved, variable_name
from hop.layouts import starter
from hop.models import ValidationError
from hop.shell_integration import STATE_VARIABLE, initialization, quote, read_state, render, transition


@pytest.fixture
def windows_build(monkeypatch):
    monkeypatch.setattr(os, 'name', 'nt')
    monkeypatch.setattr(os, 'pathsep', ';')


@pytest.fixture
def posix_build(monkeypatch):
    monkeypatch.setattr(os, 'name', 'posix')
    monkeypatch.setattr(os, 'pathsep', ':')


def test_powershell_quote_is_literal_with_doubled_quotes():
    assert quote("it's", 'powershell') == "'it''s'"
    assert quote(r'C:\a b $x `y`', 'powershell') == r"'C:\a b $x `y`'"
    assert quote('line1\nline2', 'powershell') == "'line1\nline2'"
    with pytest.raises(ValidationError):
        quote('bad\x00value', 'powershell')


def test_render_powershell_gate_and_ordering():
    # Values travel base64: PowerShell's parser turns a raw LF inside a string
    # literal into CRLF, which would corrupt any multi-line config value.
    b64 = lambda v: base64.b64encode(v.encode('utf-8')).decode('ascii')
    script = render('powershell', {'FOO':'bar','BAZ':"it's\nnext\tline"}, ['GONE'], 'D:/proj/bin')
    assert script == (
        "Set-Location -LiteralPath 'D:/proj/bin' -ErrorAction SilentlyContinue\n"
        'if ($?) {\n'
        'Remove-Item -LiteralPath Env:\\GONE -ErrorAction SilentlyContinue\n'
        "${env:FOO} = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"+b64('bar')+"'))\n"
        "${env:BAZ} = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"+b64("it's\nnext\tline")+"'))\n"
        '$hopApplied = $true\n'
        '}\n')
    # Base64 round-trips any non-NUL content the transport must carry.
    for value in ('', 'a\nb\r\nc', '  trailing  ', '\u00e9\u4e2d', 'x'*10000):
        script = render('powershell', {'V':value}, [], None)
        assert script == ("${env:V} = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"
                          +b64(value)+"'))\n$hopApplied = $true\n")
    with pytest.raises(ValidationError, match='NUL'):
        render('powershell', {'V':'bad\x00value'}, [], None)


def test_render_powershell_without_destination():
    script = render('powershell', {'FOO':'bar'}, ['GONE'], None)
    assert 'Set-Location' not in script and 'if ($?)' not in script
    assert script == ('Remove-Item -LiteralPath Env:\\GONE -ErrorAction SilentlyContinue\n'
                      "${env:FOO} = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('YmFy'))\n"
                      '$hopApplied = $true\n')
    assert render('powershell', {}, [], None) == '$hopApplied = $true\n'


def test_render_rejects_unknown_shell():
    with pytest.raises(ValidationError):
        render('cmd', {}, [], None)


@pytest.mark.parametrize('shell', ['bash','zsh','tcsh','powershell'])
def test_render_smoke_all_shells(shell):
    script = render(shell, {'REVIEW_MODE':'shot value'}, ['TASK_SETTING'],
                    'D:/dest' if shell == 'powershell' else '/tmp/dest')
    assert script.endswith('\n') and 'REVIEW_MODE' in script and 'TASK_SETTING' in script
    if shell == 'powershell':
        assert 'Set-Location -LiteralPath' in script and '$hopApplied = $true' in script


def test_initialization_powershell():
    script = initialization('powershell')
    assert 'function hop {' in script
    # GetTempPath(), not $env:TEMP: the latter is a Windows-only convention,
    # undefined on Linux/macOS pwsh (first CI run failure on those runners).
    assert '[System.IO.Path]::GetTempPath()' in script and '/usr/bin/mktemp' not in script
    assert '-m hop.shell_cli --shell powershell --output $hopFile -- @args' in script
    # `if (& cmd)` would test stdout, not the exit code; the wrapper must not.
    assert 'if ($LASTEXITCODE -eq 0) {' in script
    assert quote(str(Path(sys.executable).absolute()), 'powershell') in script
    assert '$global:LASTEXITCODE = $hopResult' in script
    assert cli_run(['init','powershell'])['shell_initialization'] == script


def test_transition_windows_pathsep_and_drive_entries(windows_build):
    plan = {'environment': {'set': {'FOO':'new'}, 'path_prepend': ['D:/proj/bin']}}
    updates, _ = transition({'PATH': r'C:\a;D:/b'}, plan, cwd=r'C:\Users\me')
    assert updates['PATH'] == 'D:/proj/bin;' + r'C:\a;D:/b'
    active = dict(updates)
    updates, unsets = transition(active)
    assert updates['PATH'] == r'C:\a;D:/b' and STATE_VARIABLE in unsets


def test_transition_rejects_separator_in_bin_path(windows_build):
    bad = {'environment': {'set': {}, 'path_prepend': [r'D:/bad;entry/bin']}}
    with pytest.raises(ValidationError, match='semicolon'):
        transition({'PATH': r'C:\a'}, bad)


def test_transition_posix_rules_unchanged(posix_build):
    plan = {'environment': {'set': {'FOO':'new'}, 'path_prepend': ['/proj/bin']}}
    updates, _ = transition({'PATH': '/a:/b'}, plan, cwd='/origin')
    assert updates['PATH'] == '/proj/bin:/a:/b'
    bad = {'environment': {'set': {}, 'path_prepend': ['/bad:entry']}}
    with pytest.raises(ValidationError, match='colon'):
        transition({'PATH': '/a'}, bad)
    with pytest.raises(ValidationError):
        transition({'PATH': '/a'}, {'environment': {'set': {}, 'path_prepend': ['D:/x']}}, cwd='/o')


@pytest.mark.parametrize('cwd,valid', [
    (r'C:\Users\me', True), ('D:/proj', True), ('//srv/share/x', True),
    (r'C:x', False), ('relative', False), ('C:\bad\x00dir', False), ('/x', True),
])
def test_cwd_validation_dialects(windows_build, cwd, valid):
    plan = {'environment': {'set': {'FOO':'new'}}}
    if valid:
        assert read_state(dict(transition({}, plan, cwd=cwd)[0]))['cwd'] == cwd
    else:
        with pytest.raises(ValidationError):
            transition({}, plan, cwd=cwd)


def test_cwd_validation_posix_build(posix_build):
    plan = {'environment': {'set': {'FOO':'new'}}}
    transition({}, plan, cwd='/origin')
    with pytest.raises(ValidationError):
        transition({}, plan, cwd=r'C:\Users\me')


def test_read_state_entry_dialects(windows_build):
    def state(entry):
        raw = base64.b64encode(json.dumps(
            {'version':1,'originals':{},'path_entry':entry}).encode()).decode()
        return read_state({STATE_VARIABLE: raw})['path_entry']
    assert state(r'D:/proj/bin') == r'D:/proj/bin'
    assert state(r'\\srv\share\bin') == r'\\srv\share\bin'
    for bad in (r'D:/bad;entry', 'relative', r'C:x', 'D:/bad\x00'):
        with pytest.raises(ValidationError):
            state(bad)


@pytest.mark.parametrize('name', ['path','Hfs','HOP_X','ps1'])
def test_reserved_comparisons_case_insensitive_on_windows(windows_build, name):
    assert shell_reserved(name)
    assert literal_reserved(name, {})


@pytest.mark.parametrize('name', ['path','proj_dir'])
def test_reserved_comparisons_posix_build_unchanged(posix_build, name):
    assert not shell_reserved(name)
    assert not literal_reserved(name, {})


def test_variable_name_acceptance_unchanged_on_both_builds():
    assert variable_name('REVIEW_MODE') and variable_name('A1_B')
    assert not variable_name('review_mode') and not variable_name('1ABC')


# --- integration: real PowerShell session ---------------------------------

def find_powershell():
    forced = os.environ.get('HOP_TEST_SHELL_EXE')
    if forced:
        return forced if (shutil.which(forced) or Path(forced).exists()) else None
    return shutil.which('pwsh') or shutil.which('powershell')

POWERSHELL = find_powershell()
needs_powershell = pytest.mark.skipif(not POWERSHELL, reason='no pwsh/Windows PowerShell interpreter available')

SNAP_CODE = ("import json,os,sys\n"
             "print('SNAP '+json.dumps({'label':sys.argv[1],"
             "'status':0 if sys.argv[2] in ('True','0') else 1,"
             "'cwd':os.getcwd(),'env':dict(os.environ)}))\n")


def norm(path):
    """Case/separator-normalized comparison (decision-4 policy) for cwd checks."""
    return os.path.normcase(str(path).replace('\\', '/'))


@pytest.fixture
def workspace(tmp_path):
    repo = ConfigRepository(tmp_path/'config'); admin = AdminService(repo)
    literal = "  'quotes' \"double\" $VALUE `literal` !history \\!\nnext\tline  "
    for code in ('demo','other'):
        root = tmp_path/(code+" space '$!`"); (root/'bin').mkdir(parents=True)
        layout = starter('film'); layout['shot_tasks'] = ['lighting']
        if code == 'demo':
            layout['environment_settings'] = [
                dict(context='project', variable='REVIEW_MODE', value=literal),
                dict(context='project', variable='ORIGINAL_EMPTY', value='changed'),
                dict(context='shot', variable='REVIEW_MODE', value='shot value'),
                dict(context='shot_task', variable='TASK_SETTING',
                     value='$(touch '+str(tmp_path/'executed')+')'),
            ]
        admin.save('projects', dict(name=code, code=code, type='film', root=str(root), layout=layout),
                   repo.read()['revision'])
        (root/'seq/002/002_010/build/lighting').mkdir(parents=True)
    return repo, literal


@needs_powershell
def ps_session(tmp_path, repo, commands, environment=None, start=None):
    init = tmp_path/'init.ps1'; init.write_text(initialization('powershell'), encoding='utf-8-sig')
    snap = tmp_path/'snap.py'; snap.write_text(SNAP_CODE, encoding='utf-8')
    py = quote(str(Path(sys.executable).absolute()), 'powershell')
    # The Store pwsh alias prepends its package directory to $env:PATH at
    # startup; set PATH from inside the script so assertions are deterministic.
    # Start with the pwsh process cwd at tmp_path (never deleted) and move to
    # `start` as the PowerShell location: the hop function reads the PS
    # location, but Windows keeps the OS process cwd (the subprocess start
    # dir) locked for its lifetime, which would make removing a start-dir
    # origin fail with a sharing violation before the test could exercise it.
    lines = ['$env:PATH = '+quote(str(tmp_path/'fakebin'), 'powershell'),
             '. '+quote(str(init), 'powershell')]
    if start is not None:
        lines.insert(0, 'Set-Location -LiteralPath '+quote(str(start), 'powershell'))
    for item in commands:
        if isinstance(item, tuple):
            label, expr = item[1], (item[2] if len(item) > 2 else '$LASTEXITCODE')
            lines.append('& '+py+' '+quote(str(snap), 'powershell')+' '+quote(label, 'powershell')+' "'+expr+'"')
        else:
            lines.append(item)
    script = tmp_path/'run.ps1'
    script.write_text('\n'.join(lines)+'\n', encoding='utf-8-sig')
    env = dict(os.environ, HOP_CONFIG_DIR=str(repo.directory),
               PATH=str(tmp_path/'fakebin'), PROJ_DIR='original project',
               REVIEW_MODE='before', ORIGINAL_EMPTY='')
    env.pop(STATE_VARIABLE, None)
    if environment:
        env.update(environment)
    args = [POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(script)]
    result = subprocess.run(args, cwd=tmp_path, env=env, capture_output=True,
                            text=True, encoding='utf-8', timeout=90)
    snapshots = [json.loads(line[5:]) for line in result.stdout.splitlines() if line.startswith('SNAP ')]
    assert len(snapshots) == sum(isinstance(c, tuple) for c in commands), (result.stdout, result.stderr)
    return snapshots, result


@needs_powershell
def test_powershell_enter_switch_failure_leave_roundtrip(tmp_path, workspace):
    repo, literal = workspace
    snaps, _ = ps_session(tmp_path, repo, [
        'hop demo', ('snap','first'), 'hop demo', ('snap','repeat'),
        'hop demo -seq 2 -sht 10 --task lighting', ('snap','task'),
        'hop missing', ('snap','failed'),
        'hop other', ('snap','other'), 'hop leave', ('snap','leave'),
        'hop leave', ('snap','leave_again'),
    ])
    first, repeat, task, failed, other, left, again = snaps
    assert first['status'] == 0 and first['env']['REVIEW_MODE'] == literal
    assert repeat['env']['PATH'] == first['env']['PATH']
    # Split on the host separator: transition() prepends with the real
    # os.pathsep (';' on Windows, ':' on Linux/macOS pwsh runners), so the
    # assertion must not hardcode the Windows dialect (first CI run failure).
    assert first['env']['PATH'].split(os.pathsep).count(first['env']['PROJ_DIR']+'/bin') == 1
    assert task['env']['REVIEW_MODE'] == 'shot value'
    assert norm(task['env']['HIP_DIR']) == norm(task['env']['TASK_DIR']) == norm(task['cwd'])
    assert task['env']['TASK_SETTING'].startswith('$(touch ')
    assert not (tmp_path/'executed').exists()
    # Resolution failure changes nothing: status, cwd, and environment all hold.
    assert failed['status'] != 0 and norm(failed['cwd']) == norm(task['cwd'])
    for key in ('PROJ_DIR','PATH','REVIEW_MODE','TASK_SETTING',STATE_VARIABLE):
        assert failed['env'][key] == task['env'][key]
    assert other['env']['REVIEW_MODE'] == 'before' and other['env']['ORIGINAL_EMPTY'] == ''
    assert 'TASK_SETTING' not in other['env'] and 'TASK_DIR' not in other['env']
    other_root = repo.read()['projects'][1]['root'].replace('\\', '/')
    # Host separator again: this integration test reads the real environment,
    # so the expected PATH must not hardcode the Windows ';' dialect
    # (second CI-run failure on the pwsh-equipped ubuntu/macos runners).
    assert other['env']['PATH'] == other_root+'/bin'+os.pathsep+str(tmp_path/'fakebin')
    assert left['env']['PROJ_DIR'] == 'original project'
    assert left['env']['PATH'] == str(tmp_path/'fakebin')
    assert left['env']['REVIEW_MODE'] == 'before' and left['env']['ORIGINAL_EMPTY'] == ''
    # Leave returns to the cwd recorded by the last enter ('hop other' ran from the task dir).
    assert STATE_VARIABLE not in left['env'] and norm(left['cwd']) == norm(task['cwd'])
    assert again['status'] == 0 and norm(again['cwd']) == norm(task['cwd'])
    assert again['env']['PATH'] == left['env']['PATH']


@needs_powershell
def test_leave_returns_to_pre_hop_directory(tmp_path, workspace):
    repo, _ = workspace
    origin = tmp_path/'origin'; origin.mkdir()
    root = repo.read()['projects'][0]['root']
    snaps, _ = ps_session(tmp_path, repo,
        ['hop demo', ('snap','in'), 'hop leave', ('snap','out')], start=origin)
    inn, out = snaps
    assert inn['status'] == 0 and norm(inn['cwd']) == norm(root)
    assert out['status'] == 0 and norm(out['cwd']) == norm(origin)
    assert out['env']['PROJ_DIR'] == 'original project' and out['env']['PATH'] == str(tmp_path/'fakebin')
    assert out['env']['REVIEW_MODE'] == 'before' and STATE_VARIABLE not in out['env']


@needs_powershell
def test_leave_refuses_deleted_origin(tmp_path, workspace):
    repo, _ = workspace
    origin = tmp_path/'origin'; origin.mkdir()
    root = repo.read()['projects'][0]['root']
    snaps, _ = ps_session(tmp_path, repo,
        ['hop demo', ('snap','in'),
         'Remove-Item -LiteralPath '+quote(str(origin), 'powershell')+' -Recurse -Force',
         'hop leave', ('snap','out')], start=origin)
    inn, out = snaps
    assert inn['status'] == 0 and norm(inn['cwd']) == norm(root)
    # Gone origin: leave fails, changes nothing, and stays put.
    assert out['status'] != 0 and norm(out['cwd']) == norm(root)
    assert out['env']['PROJ_DIR'] == root and STATE_VARIABLE in out['env']


@needs_powershell
def test_inactive_leave_help_and_stale_file(tmp_path, workspace):
    repo, _ = workspace
    stale = tmp_path/'stale.ps1'
    stale.write_text(render('powershell', {'REVIEW_MODE':'must not apply'}, [], str(tmp_path/'gone')),
                     encoding='utf-8-sig')
    snaps, _ = ps_session(tmp_path, repo, [
        'hop leave', ('snap','inactive'),
        'hop', ('snap','help'),
        '. '+quote(str(stale), 'powershell'), ('snap','failed_cd','$hopApplied'),
    ])
    inactive, help_snap, failed_cd = snaps
    assert inactive['status'] == 0 and help_snap['status'] == 0
    # A directly-sourced stale file with a dead destination applies nothing.
    assert failed_cd['status'] != 0
    assert all(norm(s['cwd']) == norm(tmp_path) and s['env']['REVIEW_MODE'] == 'before' for s in snaps)
