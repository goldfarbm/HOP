"""Local desktop folder selection, without accepting executable client input."""
import subprocess
import sys
from threading import Lock

_picker_lock = Lock()


def choose_folder():
    """Return a selected absolute folder, or None when the user cancels."""
    if sys.platform != 'darwin':
        raise RuntimeError('The folder dialog currently requires macOS. Enter the absolute path manually.')
    if not _picker_lock.acquire(blocking=False):
        raise RuntimeError('A folder dialog is already open. Finish that selection first.')
    try:
        # Fixed source only: no request values are interpolated into AppleScript.
        script = '''try
    activate
    set selectedFolder to choose folder with prompt "Choose the HOP project root directory"
    return POSIX path of selectedFolder
on error number -128
    return ""
end try'''
        try:
            result = subprocess.run(['/usr/bin/osascript', '-e', script],
                                    capture_output=True, text=True, timeout=300, check=False)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('Folder selection timed out. Try again or enter the path manually.') from exc
        except OSError as exc:
            raise RuntimeError('Unable to open the folder dialog. Enter the path manually.') from exc
        if result.returncode:
            raise RuntimeError('Unable to open the folder dialog. Enter the path manually.')
        path = result.stdout.rstrip('\n')
        return path or None
    finally:
        _picker_lock.release()
