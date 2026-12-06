"""Shared helpers for web-level tests: first-run bootstrap and sign-in,
plus capability probes for platform-gated tests (Windows milestone Step 6).

Skips in this suite must be capability-based: the probes test what the
environment can actually do right now, never ``sys.platform``, so a broken
Windows build cannot pass behind blanket platform skips. The probes are pure
OS calls that never touch HOP code, so a build regression cannot fool them
either — on POSIX the symlink gate firing means the probe or tmp filesystem
is broken and the run fails (see ``capability_guard`` below).
"""
from pathlib import Path
import re
import shutil
import sys

import pytest

CSRF_RE = re.compile(rb'name="csrf" value="([^"]+)"')
REVISION_RE = re.compile(rb'name="revision" value="([^"]+)"')


def _csrf(data):
    match = CSRF_RE.search(data)
    assert match, 'csrf token not found in page'
    return match.group(1).decode()


def bootstrap(client, username='admin', display_name='Administrator',
              password='correct horse battery staple', confirm=None):
    """Complete the one-time /setup form and return the redirect response."""
    data = client.get('/setup').data
    response = client.post('/setup', data=dict(
        csrf=_csrf(data), revision=REVISION_RE.search(data).group(1).decode(),
        username=username, display_name=display_name, password=password,
        confirm=confirm if confirm is not None else password))
    assert response.status_code == 302, response.data
    return response


def sign_in(client, username='admin', password='correct horse battery staple'):
    """Submit the /login form and return the redirect response."""
    data = client.get('/login').data
    response = client.post('/login', data=dict(csrf=_csrf(data), username=username, password=password))
    assert response.status_code == 302, response.data
    return response


# --- Capability probes (Windows milestone Step 6) ---------------------------

CAPABILITY_SKIPS = []


@pytest.fixture(scope='session')
def can_symlink(tmp_path_factory):
    """True when this environment can create symlinks right now.

    Windows needs SeCreateSymbolicLink (elevation or Developer Mode); on
    POSIX this is effectively always true, which is what makes the
    POSIX-side guard below meaningful.
    """
    root = tmp_path_factory.mktemp('cap-symlink')
    try:
        (root / 'target').mkdir()
        (root / 'link').symlink_to(root / 'target', target_is_directory=True)
        return (root / 'link').is_symlink() and (root / 'link').is_dir()
    except OSError:
        return False
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _record(kind):
    CAPABILITY_SKIPS.append(kind)


def require_symlink(can_symlink):
    """Skip the calling test when symlinks cannot be created here."""
    if not can_symlink:
        _record('symlink')
        pytest.skip('capability: cannot create symlinks (Windows needs elevation or Developer Mode)')


def _shell_exe(shell):
    """The exact path the shell tests spawn.

    The tests launch POSIX shells by absolute path (``/bin/<shell>``), so the
    gate must probe that path — a same-named binary elsewhere in PATH (e.g.,
    Git Bash on Windows) is not what the test runs, and probing it would let
    the test die on a missing ``/bin/bash`` instead of skipping.
    """
    return Path('/bin') / shell


def require_shell(shell):
    """Skip the calling test when the shell interpreter is absent."""
    if not _shell_exe(shell).exists():
        _record('shell:' + shell)
        pytest.skip('capability: no %s interpreter at %s' % (shell, _shell_exe(shell)))


def require_shells(*shells):
    """Skip the calling test unless every listed interpreter is available."""
    missing = [s for s in shells if not _shell_exe(s).exists()]
    if missing:
        _record('shells:' + ','.join(missing))
        pytest.skip('capability: shell interpreters not available: ' + ', '.join(missing))


@pytest.fixture(scope='session', autouse=True)
def capability_guard():
    """Fail the run when a capability gate fires on a POSIX host.

    Symlinks are universally available on every POSIX system the suite
    targets; a symlink-gate skip there means the probe or tmp filesystem is
    broken and the run must not pass silently. Shell-gate skips are allowed
    on POSIX (runners may lack an optional interpreter — the plan skips
    those tests by design) but are reported in the summary below.
    """
    yield
    if sys.platform.startswith('win32'):
        return
    broken = sorted({k for k in CAPABILITY_SKIPS if k == 'symlink'})
    assert not broken, (
        'symlink capability gate fired on a POSIX host (%s): symlinks are '
        'universally available here, so the probe or tmp filesystem is '
        'broken; capability skips are only legitimate on Windows' % ', '.join(broken))


def pytest_terminal_summary(terminalreporter):
    if CAPABILITY_SKIPS:
        counts = {}
        for kind in CAPABILITY_SKIPS:
            counts[kind] = counts.get(kind, 0) + 1
        terminalreporter.write_line('capability skips: ' + ', '.join(
            '%s x%d' % (kind, counts[kind]) for kind in sorted(counts)))
