import re
import subprocess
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
