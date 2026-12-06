"""Windows reachability probe (milestone Step 7a fix): read() must never treat an
unreachable config directory as a fresh configuration.

Step 7 drill evidence (real SMB, Windows 11 build 26300): a dead host yields
WinError 53, a vanished network name 64, a missing share 67, and an auth
failure 1326 — while a missing leaf under a *reachable* share yields 2, so
{2, 3} is exactly the "genuinely absent" set. The winerror mapping is
Windows-only; the simulated-code tests monkeypatch so they run hermetically
on any platform, and one Windows-gated test exercises a real dead UNC name.
POSIX behavior is asserted unchanged (the probe is a no-op there).
"""
import os
from pathlib import Path

import pytest

from hop.config_repository import ConfigRepository
from hop.models import ValidationError


def test_fresh_state_when_directory_genuinely_missing(tmp_path):
    # Runs for real on every platform: a nonexistent local directory is absent.
    repo = ConfigRepository(tmp_path / 'no-such-config')
    state = repo.read()
    assert state['revision'] == 0 and state['projects'] == [] and state['users'] == []


def test_fresh_state_when_state_file_absent_but_dir_exists(tmp_path):
    (tmp_path / 'config').mkdir()
    repo = ConfigRepository(tmp_path / 'config')
    assert repo.read()['revision'] == 0


def test_posix_branch_is_a_noop(tmp_path, monkeypatch):
    # POSIX keeps its exact prior behavior: no probe, fresh state for anything absent.
    # Build the repository first — pathlib picks its flavor from os.name at
    # instantiation, so the faked name must not be in effect yet.
    repo = ConfigRepository(tmp_path / 'whatever')
    monkeypatch.setattr(os, 'name', 'posix')
    assert repo.read()['revision'] == 0


@pytest.fixture
def nt_repo(tmp_path, monkeypatch):
    """A repository whose reads take the Windows probe branch, hermetically.

    Constructed under the real os.name (pathlib flavor is fixed at
    instantiation), then the probe branch is selected by faking os.name.
    """
    repo = ConfigRepository(tmp_path / 'config')
    monkeypatch.setattr(os, 'name', 'nt')
    return repo


def _raise_stat(code):
    def boom(self, *args, **kwargs):
        raise OSError(code, 'simulated WinError ' + str(code))
    return boom


@pytest.mark.parametrize('code', [53, 64, 67, 1222, 5, 1326])
def test_unreachable_codes_raise_validationerror(nt_repo, monkeypatch, code):
    monkeypatch.setattr(Path, 'stat', _raise_stat(code))
    with pytest.raises(ValidationError, match='unreachable or unavailable'):
        nt_repo.read()


@pytest.mark.parametrize('code', [2, 3])
def test_absent_codes_stay_fresh(nt_repo, monkeypatch, code):
    monkeypatch.setattr(Path, 'stat', _raise_stat(code))
    assert nt_repo.read()['revision'] == 0


@pytest.mark.parametrize('code,expect_fresh', [(53, False), (64, False), (67, False), (1326, False), (2, True), (3, True)])
def test_exists_raising_directly_routes_to_probe(nt_repo, monkeypatch, code, expect_fresh):
    # CPython <= 3.13 pathlib re-raises everything outside its internal
    # ignore-whitelist from exists() instead of swallowing it into False
    # (3.14+ swallows every OSError; CI pins 3.13). read() must route that
    # raise-flavor into the probe as well, so the contract — ValidationError
    # for unreachable, fresh for absent — holds on every interpreter version.
    # Pinned hermetically here; reproduced for real on 3.13.18 when the first
    # GitHub Actions run failed identically on all three OSes.
    def boom(*args, **kwargs):
        raise OSError(code, 'simulated WinError ' + str(code))
    monkeypatch.setattr(Path, 'exists', boom)
    monkeypatch.setattr(Path, 'stat', _raise_stat(code))
    if expect_fresh:
        assert nt_repo.read()['revision'] == 0
    else:
        with pytest.raises(ValidationError, match='unreachable or unavailable'):
            nt_repo.read()


def test_reachable_directory_without_state_file_stays_fresh(nt_repo, monkeypatch):
    # The probe's stat succeeds (directory reachable) — only the state file is absent.
    nt_repo.directory.mkdir(parents=True)
    assert nt_repo.read()['revision'] == 0


@pytest.mark.skipif(os.name != 'nt', reason='requires real Win32 network-path errors')
def test_real_dead_unc_raises_validationerror(tmp_path):
    # End-to-end through actual Winsock: a reserved .test name resolves to nothing.
    bs = chr(92)
    dead = Path(bs * 2 + 'hopdrillnosuchhost.test' + bs + 'archive' + bs + 'config')
    repo = ConfigRepository(dead)
    with pytest.raises(ValidationError, match='unreachable or unavailable'):
        repo.read()
