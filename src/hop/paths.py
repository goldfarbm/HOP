"""Root path dialects for the project-root field (windows_plan Step 1).

The configuration stores the project root as a string in slash form, the
canonical internal form. POSIX builds accept only POSIX-absolute roots; Windows
builds additionally accept drive-absolute (``C:/...``) and UNC
(``//server/share/...``) roots and normalize backslashes at validation time.
The helpers here are pure functions; the platform gate lives in
``models.project_data``. Case policy (windows_plan decision #4): path
equality/containment comparisons are case-insensitive on Windows and
case-sensitive elsewhere.
"""
import os
import re
from pathlib import PurePosixPath

_DRIVE_ABSOLUTE = re.compile(r'^[A-Za-z]:[/\\]')
_UNC_SERVER = re.compile(r'^[/\\]{2}([^/\\?]+)[/\\]')


def normalize_root(value):
    """Canonical slash form: backslashes become forward slashes."""
    return value.replace('\\', '/')


def is_posix_root(value):
    return value.startswith('/')


def is_windows_root(value):
    """Drive-absolute or UNC root in either slash dialect.

    Rejected: drive-relative forms (``C:x``), device namespaces (``\\\\?\\``,
    ``\\\\.\\``), share-root-less server references (``//srv``), and UNC
    servers ``.``/``..``.
    """
    if _DRIVE_ABSOLUTE.match(value):
        return True
    server = _UNC_SERVER.match(value)
    return bool(server) and server.group(1) not in ('.', '..')


def is_absolute_root(value):
    return is_posix_root(value) or is_windows_root(value)


def has_parent_traversal(value):
    """True when ``..`` appears as a whole component in either separator dialect."""
    return any(part == '..' for part in re.split(r'[/\\]+', value))


def is_valid_posix_root(value):
    """The pre-Windows-support POSIX root rule, unchanged: '/'-absolute with no
    '..' component (PurePosixPath parts; a backslash is a legal POSIX filename
    character and stays inside the component)."""
    return value.startswith('/') and '..' not in PurePosixPath(value).parts


def is_valid_windows_root(value):
    """Windows-build root rule: POSIX-absolute, drive-absolute, or UNC, with no
    '..' component in either separator dialect."""
    return is_absolute_root(value) and not has_parent_traversal(value)


def same_path(left, right, windows=None):
    """Path equality under the decision-#4 case policy."""
    if windows is None:
        windows = os.name == 'nt'
    left, right = normalize_root(left), normalize_root(right)
    if windows:
        left, right = left.lower(), right.lower()
    return left == right


def contained_by(path, anchor, windows=None):
    """Lexical containment: ``path`` is ``anchor`` itself or lies under it.

    Component-boundary aware (``C:/projx`` is not under ``C:/proj``). This is
    the lexical counterpart to the physical, symlink-resolving check in
    ``provisioning.contained``; wiring lands in windows_plan Step 2.
    """
    if windows is None:
        windows = os.name == 'nt'
    path, anchor = normalize_root(path), normalize_root(anchor)
    if windows:
        path, anchor = path.lower(), anchor.lower()
    if not anchor.endswith('/'):
        anchor += '/'
    return path == anchor[:-1] or path.startswith(anchor)
