"""Local desktop folder selection, without accepting executable client input."""
import subprocess
import sys
from threading import Lock

_picker_lock = Lock()


def choose_folder():
    """Return a selected absolute folder, or None when the user cancels."""
    if sys.platform == 'darwin':
        return _choose_folder_macos()
    if sys.platform == 'win32':
        return _choose_folder_windows()
    raise RuntimeError('The folder dialog currently requires macOS or Windows. Enter the path manually.')


def _choose_folder_macos():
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


def _choose_folder_windows():
    if not _picker_lock.acquire(blocking=False):
        raise RuntimeError('A folder dialog is already open. Finish that selection first.')
    try:
        # Imported lazily so a Python build without tkinter degrades to the
        # manual-entry diagnostic instead of failing at module import time.
        try:
            import tkinter as tk
            from tkinter import filedialog
        except ImportError as exc:
            raise RuntimeError('Unable to open the folder dialog. Enter the path manually.') from exc
        root = None
        try:
            root = tk.Tk()
            root.withdraw()
            root.attributes('-topmost', True)
            # askdirectory returns '' on cancel and the selection in slash
            # form (C:/...), which is already the engine's canonical form.
            path = filedialog.askdirectory(parent=root, title='Choose the HOP project root directory')
        except tk.TclError as exc:
            raise RuntimeError('Unable to open the folder dialog. Enter the path manually.') from exc
        finally:
            if root is not None:
                root.destroy()
        return path or None
    finally:
        _picker_lock.release()
