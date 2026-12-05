"""Windows lock hardening (milestone Step 3): bounded retry around msvcrt.locking.

Contention behaviour over a real SMB share is drill evidence for Step 7, not a unit
test; msvcrt.locking is monkeypatched here so the retry loop is exercised on any
Windows box. POSIX flock blocking is deliberately untouched.
"""
import os
import time

import pytest

from hop import config_repository
from hop.config_repository import ConfigRepository, LOCK_TIMEOUT_SECONDS
from hop.models import ValidationError

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows locking semantics')


def test_lock_timeout_constant_matches_plan():
    assert LOCK_TIMEOUT_SECONDS == 30.0


def test_uncontended_lock_acquires_and_releases(tmp_path):
    repo = ConfigRepository(tmp_path / 'config')
    with repo.lock():
        assert (tmp_path / 'config' / '.write.lock').exists()
    with repo.lock():  # the unlock path must not wedge the next acquirer
        pass


def test_contention_exhausts_retry_with_named_diagnostic(tmp_path, monkeypatch):
    calls = []

    def always_contended(fd, mode, count):
        calls.append(mode)
        raise PermissionError(13, 'denied', 'lock')

    monkeypatch.setattr(config_repository.msvcrt, 'locking', always_contended)
    monkeypatch.setattr(config_repository, 'LOCK_TIMEOUT_SECONDS', 0.5)
    repo = ConfigRepository(tmp_path / 'config')
    start = time.monotonic()
    with pytest.raises(ValidationError) as excinfo:
        with repo.lock():
            pass  # pragma: no cover — must never be reached
    elapsed = time.monotonic() - start
    # The loop must have actually retried (each attempt raises immediately here),
    # waited close to the bound, and then given up.
    assert len(calls) > 1
    assert elapsed >= 0.5
    message = str(excinfo.value)
    assert '.write.lock' in message
    assert str(tmp_path / 'config') in message
    assert '30 seconds' not in message  # diagnostic quotes the configured bound, not the default
    assert isinstance(excinfo.value.__cause__, PermissionError)


def test_retry_succeeds_after_contention(tmp_path, monkeypatch):
    attempts = []
    real_locking = config_repository.msvcrt.locking

    def contended_then_free(fd, mode, count):
        if mode == config_repository.msvcrt.LK_UNLCK:
            return real_locking(fd, mode, count)
        attempts.append(mode)
        if len(attempts) <= 2:
            raise PermissionError(13, 'denied', 'lock')
        return real_locking(fd, mode, count)

    monkeypatch.setattr(config_repository.msvcrt, 'locking', contended_then_free)
    repo = ConfigRepository(tmp_path / 'config')
    with repo.lock():
        pass
    assert len(attempts) == 3
