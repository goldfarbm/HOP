# Windows milestone — Step 5 report: Admin app and server on Windows

Machine: Windows primary dev box, `D:\Dev\HOP`, branch `main`, commit pending.
Interpreter: `.venv` (Python 3.14). Suite: `.venv\Scripts\python.exe -m pytest`.

## Scope delivered

1. **`admin/folder_picker.py`** — tkinter `askdirectory` fallback (decision 9):
   - `choose_folder()` dispatches on `sys.platform`: `darwin` keeps the
     osascript branch verbatim; `win32` uses tkinter; everything else keeps the
     manual-entry `RuntimeError` (message updated to "requires macOS or Windows").
   - Windows branch: the same single-instance `_picker_lock` guard (refused call
     does not release a lock it does not hold); tkinter imported **lazily** so a
     Python build without tkinter degrades to the manual-entry diagnostic
     ("Unable to open the folder dialog. Enter the path manually.") instead of
     failing at module import; hidden `Tk()` root (`withdraw()`, `-topmost`),
     `filedialog.askdirectory`, root always destroyed; `''` on cancel maps to
     `None` (unchanged route contract); `TclError` maps to the same diagnostic.
   - `askdirectory` returns slash-form selections (`C:/...`) — already the
     engine's canonical form from Step 1 (decision 3), so no conversion.
   - Route contract untouched: `/folder-picker` turns any `RuntimeError` into
     the 503 JSON error the browser JS already displays; cancel stays `200 {"path": null}`.
2. **Server: no changes** — as the plan anticipated. Binding, the 8765 goal
   port, fail-fast port diagnostics, and the loopback guard are unchanged and
   are verified in the Step 7 drill, not unit-tested (per plan).

## Tests

`tests/test_folder_picker.py` gains 4 tests (6 total, all passing), following
the Step 1/4 house style — the Windows branch runs on any host via fake-tkinter
`sys.modules` injection:

- selection returns the path; hidden-root lifecycle (`withdraw` → `-topmost` →
  `destroy`) pinned; lock released after use; cancel (`''`) returns `None`.
- `TclError` and missing-tkinter (`sys.modules['tkinter'] = None`) both raise
  the manual-entry diagnostic with the cause chained; lock not leaked.
- single-instance guard: refused while another holder holds the lock, refused
  call releases nothing, next call succeeds.
- non-darwin/non-win platform still raises the manual-entry `RuntimeError`.

Existing darwin branch tests untouched and passing.

## Live probes on this host

- Real tkinter present: **Tk 8.6.15** (CPython 3.14 `.venv`); `Tk()` +
  `withdraw()` + `attributes('-topmost', True)` + `destroy()` verified
  non-interactively. The blocking dialog itself is exercised in the Step 7
  web-flow drill ("folder-dialog fallback exercised"), per plan.
- Note for the drill record: Flask serves routes on worker threads, and the
  macOS branch is subprocess-based (thread-safe); the Windows branch creates a
  fresh Tk root in the calling thread. A worker-thread Tk failure would surface
  as the manual-entry diagnostic — acceptable degradation, to be confirmed by
  the drill.

## Suite

`.venv` full run: **41 failed / 273 passed / 0 errors / 2 skipped**. Failure set
verified byte-identical to the Step 3/4 baseline via stash-and-rerun diff (all
41 remain classified to Steps 4/6: 24 shell-binary, 15 symlink privilege,
2 chmod st_mode). +4 passes are exactly the new tests.
