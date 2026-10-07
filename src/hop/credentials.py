"""Scrypt credential hashing, lockout state, and session-secret helpers.

Standard library only (hashlib.scrypt) per the approved milestone decisions.
Parameters are stored per record so rehashing never depends on process state.
"""
import hashlib
import hmac
import os
import secrets
import tempfile
from datetime import datetime
from pathlib import Path
from .models import ValidationError

SCRYPT_N = 2 ** 16
SCRYPT_R = 8
SCRYPT_P = 1
SALT_BYTES = 16
PASSWORD_MAX = 128

# Caps on stored parameters so a corrupted or malicious snapshot cannot
# force a large scrypt allocation or CPU burn. Memory is 128*n*r bytes and
# CPU scales with n*r*p, so n*r is capped separately from p: allowing
# n=2**20 and r=64 (the old caps) would mean ~16 GiB of memory, a denial
# of service on a workstation. The default (n=2**16, r=8) uses 64 MiB.
MAX_N = 2 ** 18
MAX_R = 64
MAX_P = 8
MAX_NR = 2 ** 19  # 128 bytes * n * r <= 128 MiB

LOCKOUT_MAX_FAILURES = 5
LOCKOUT_SECONDS = 900

SECRET_NAME = 'session_secret.key'


class AuthorizationError(ValidationError):
    """The session actor is missing, revoked, or no longer authorized."""


class LockedOutError(ValidationError):
    """The account is inside a failed-attempt lockout window."""


def hash_password(password):
    if not isinstance(password, str) or not password or len(password) > PASSWORD_MAX:
        raise ValidationError('Password must be 1 to %d characters of text.' % PASSWORD_MAX)
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.scrypt(password.encode('utf-8'), salt=salt,
                            n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, maxmem=SCRYPT_N * SCRYPT_R * 256)
    return {'salt': salt.hex(), 'n': SCRYPT_N, 'r': SCRYPT_R, 'p': SCRYPT_P, 'hash': digest.hex()}


def _structure_ok(credentials):
    if not isinstance(credentials, dict) or set(credentials) != {'salt', 'n', 'r', 'p', 'hash'}:
        return False
    if any(type(credentials[k]) is not int or credentials[k] < 1 for k in ('n', 'r', 'p')):
        return False
    if credentials['n'] > MAX_N or credentials['r'] > MAX_R or credentials['p'] > MAX_P:
        return False
    if credentials['n'] * credentials['r'] > MAX_NR:
        return False
    try:
        salt = bytes.fromhex(credentials['salt'])
        digest = bytes.fromhex(credentials['hash'])
    except (TypeError, ValueError):
        return False
    return bool(salt) and 8 <= len(digest) <= 128


def verify_password(credentials, password):
    if not _structure_ok(credentials):
        raise ValidationError('Credential structure is invalid.')
    if not isinstance(password, str) or not password or len(password) > PASSWORD_MAX:
        raise ValidationError('Password must be 1 to %d characters of text.' % PASSWORD_MAX)
    derived = hashlib.scrypt(password.encode('utf-8'), salt=bytes.fromhex(credentials['salt']),
                             n=credentials['n'], r=credentials['r'], p=credentials['p'],
                             maxmem=credentials['n'] * credentials['r'] * 256)
    return hmac.compare_digest(derived, bytes.fromhex(credentials['hash']))


def dummy_verify():
    """Equalize timing when the account or credentials do not exist."""
    hashlib.scrypt(b'hop-timing-equalizer', salt=b'\x00' * SALT_BYTES,
                   n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, maxmem=SCRYPT_N * SCRYPT_R * 256)


def new_lockout():
    return {'failures': 0, 'locked_until': None}


def _aware_until(until):
    """Parse a stored lockout timestamp; it must carry a UTC offset, or it
    cannot be compared with the aware login clock."""
    parsed = datetime.fromisoformat(until)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError('Timestamp must include a UTC offset.')
    return parsed


def lockout_active(lockout, clock):
    until = (lockout or {}).get('locked_until')
    if not isinstance(until, str):
        return False
    try:
        return _aware_until(until) > clock
    except (TypeError, ValueError):
        return False


def valid_lockout_structure(lockout):
    if not isinstance(lockout, dict) or set(lockout) != {'failures', 'locked_until'}:
        return False
    if type(lockout['failures']) is not int or lockout['failures'] < 0:
        return False
    until = lockout['locked_until']
    if until is None:
        return True
    if not isinstance(until, str):
        return False
    try:
        _aware_until(until)
    except (TypeError, ValueError):
        return False
    return True


def write_session_secret(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.secret-', dir=str(directory))
    try:
        with os.fdopen(fd, 'w') as handle:
            handle.write(secrets.token_hex(32))
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, directory / SECRET_NAME)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_session_secret(directory):
    path = Path(directory) / SECRET_NAME
    try:
        value = path.read_text().strip()
    except OSError:
        return None
    if len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
        raise ValidationError('Session secret file is malformed. Restore config/session_secret.key '
                              'from your configuration-folder backup, or replace its contents with a fresh '
                              '64-hex value (python3 -c "import secrets;print(secrets.token_hex(32))"), which '
                              'signs out every existing session while sign-in itself still works. Do not '
                              'delete the file while an active user exists: Admin then treats the '
                              'installation as pre-bootstrap and /setup refuses to create another Administrator.')
    return value
