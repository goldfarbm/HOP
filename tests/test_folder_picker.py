import re
import subprocess
import sys
import types
from types import SimpleNamespace
import pytest
from hop.admin.app import create_app
from conftest import bootstrap
from hop.admin import folder_picker


def test_picker_route_protection_selection_and_cancel(tmp_path, monkeypatch):
    app = create_app(tmp_path/'config')
    client = app.test_client()
    assert not (tmp_path/'config').exists()
    bootstrap(client)
    page = client.get('/projects/new')
    assert 'id="choose-root"' in page.text
    csrf = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
    calls = []
    monkeypatch.setattr('hop.admin.app.choose_folder', lambda: calls.append(True) or '/tmp/Project Folder/')
    assert client.post('/folder-picker').status_code == 400
    assert client.post('/folder-picker', data={'csrf':csrf}, headers={'Origin':'https://example.com'}).status_code == 400
    assert not calls
    assert client.post('/folder-picker', data={'csrf':csrf}).json == {'path':'/tmp/Project Folder/'}
    monkeypatch.setattr('hop.admin.app.choose_folder', lambda: None)
    assert client.post('/folder-picker', data={'csrf':csrf}).json == {'path':None}


def test_native_selection_cancel_and_failure(monkeypatch):
    monkeypatch.setattr(folder_picker.sys, 'platform', 'darwin')
    monkeypatch.setattr(folder_picker.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=0,stdout='/tmp/a folder/\n'))
    assert folder_picker.choose_folder() == '/tmp/a folder/'
    monkeypatch.setattr(folder_picker.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=0,stdout='\n'))
    assert folder_picker.choose_folder() is None
    monkeypatch.setattr(folder_picker.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=1,stdout=''))
    with pytest.raises(RuntimeError, match='Unable'): folder_picker.choose_folder()
    def timeout(*a, **k): raise subprocess.TimeoutExpired('osascript', 300)
    monkeypatch.setattr(folder_picker.subprocess, 'run', timeout)
    with pytest.raises(RuntimeError, match='timed out'): folder_picker.choose_folder()
    assert not folder_picker._picker_lock.locked()


class _FakeTkError(Exception):
    pass


class _FakeTk:
    def __init__(self, log):
        self.log = log
        self.destroyed = False

    def withdraw(self):
        self.log.append('withdraw')

    def attributes(self, *args):
        self.log.append(('attributes', args))

    def destroy(self):
        self.destroyed = True


def _install_fake_tkinter(monkeypatch, askdirectory, log):
    """Inject a fake tkinter into sys.modules so the Windows branch runs on any host."""
    tk = types.ModuleType('tkinter')
    tk.TclError = _FakeTkError
    tk.Tk = lambda: _FakeTk(log)
    filedialog = types.ModuleType('tkinter.filedialog')
    filedialog.askdirectory = askdirectory
    tk.filedialog = filedialog
    monkeypatch.setitem(sys.modules, 'tkinter', tk)
    monkeypatch.setitem(sys.modules, 'tkinter.filedialog', filedialog)


def test_windows_selection_and_cancel(tmp_path, monkeypatch):
    monkeypatch.setattr(folder_picker.sys, 'platform', 'win32')
    log = []
    seen = []
    _install_fake_tkinter(monkeypatch, lambda **kw: seen.append(kw) or 'C:/Projects/Show', log)
    assert folder_picker.choose_folder() == 'C:/Projects/Show'
    assert seen and seen[0]['parent'] and seen[0]['title'].startswith('Choose the HOP')
    assert log == ['withdraw', ('attributes', ('-topmost', True))]
    assert seen[0]['parent'].destroyed
    assert not folder_picker._picker_lock.locked()
    _install_fake_tkinter(monkeypatch, lambda **kw: '', log)
    assert folder_picker.choose_folder() is None
    assert not folder_picker._picker_lock.locked()


def test_windows_dialog_failure_degrades_to_manual(monkeypatch):
    monkeypatch.setattr(folder_picker.sys, 'platform', 'win32')
    def fail(**kw):
        raise _FakeTkError('no display')
    _install_fake_tkinter(monkeypatch, fail, [])
    with pytest.raises(RuntimeError, match='Unable to open the folder dialog') as exc:
        folder_picker.choose_folder()
    assert 'Enter the path manually' in str(exc.value)
    assert not folder_picker._picker_lock.locked()
    # A Python build without tkinter takes the same diagnostic path.
    monkeypatch.setitem(sys.modules, 'tkinter', None)
    with pytest.raises(RuntimeError, match='Unable to open the folder dialog'):
        folder_picker.choose_folder()
    assert not folder_picker._picker_lock.locked()


def test_windows_single_instance_guard(monkeypatch):
    monkeypatch.setattr(folder_picker.sys, 'platform', 'win32')
    _install_fake_tkinter(monkeypatch, lambda **kw: 'C:/Projects/Show', [])
    assert folder_picker._picker_lock.acquire(blocking=False)
    try:
        with pytest.raises(RuntimeError, match='already open'):
            folder_picker.choose_folder()
    finally:
        folder_picker._picker_lock.release()
    # The refused call must not release a lock it does not hold: a second
    # holder still holds it, and a fresh call now succeeds.
    assert folder_picker.choose_folder() == 'C:/Projects/Show'


def test_other_platform_requires_dialog_platform(monkeypatch):
    monkeypatch.setattr(folder_picker.sys, 'platform', 'linux')
    with pytest.raises(RuntimeError, match='requires macOS or Windows') as exc:
        folder_picker.choose_folder()
    assert 'Enter the path manually' in str(exc.value)
    assert not folder_picker._picker_lock.locked()
