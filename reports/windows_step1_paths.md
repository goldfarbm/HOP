# Windows milestone — Step 1 report: path layer and root validation

Date: 2026-12-05 · Host: Windows dev box `D:\Dev\HOP` (Python 3.13 venv) · Plan: `planning/windows_plan.md` (incl. 2026-12-05 addendum: Windows is the primary dev box; per-step verification runs natively here, POSIX gate waived by owner instruction)

Verdict: **Step 1 complete, one commit.** Windows suite went from 17 failed / 75 passed / 116 errors (208 tests) to **37 failed / 168 passed / 60 errors (265 tests)**. Every remaining failure/error is classified to a later step below; no test that passed at baseline fails now.

## What changed

1. **New `src/hop/paths.py`** — the root-dialect layer (decision #2/#3/#4):
   - `normalize_root` (backslashes → slashes; canonical internal form), `is_posix_root`, `is_windows_root` (drive-absolute + UNC; rejects `\\?\`/`\\.\` device namespaces, share-less `//srv`, drive-relative `C:x`), `is_absolute_root`, `has_parent_traversal` (both separator dialects), `is_valid_posix_root` / `is_valid_windows_root`.
   - `same_path` / `contained_by` implement the decision-4 case policy (case-insensitive on Windows, case-sensitive elsewhere) with an explicit `windows=None` parameter so they are testable on any host; `contained_by` is component-boundary aware. Wiring into `provisioning.contained` lands in Step 2.
2. **`models.py::project_data`** — root validation routes through `paths.py`, platform-gated on `os.name` at call time: POSIX builds keep the historical rule byte-for-byte (including the historical error text, asserted in tests); Windows builds additionally accept drive-absolute and UNC roots and store the canonical slash form. `relative()` is unchanged; layout patterns stay slash-dialect.
3. **Audit fix (the step's Windows-gated-fix clause).** The plan assumed discovery/resolution/exports "already work in `as_posix()`" — true for *matching*, false for *emission*: context/exports/diagnostics/plan paths were emitted via `str(Path)`, which reverts to native backslashes on Windows and contradicted the stored slash-form root (the `test_roles` destination≠root failure). Converted all path-string emissions in `resolution.py`, `provisioning.py` (plan fields + conflict messages), and `discovery.py` (row paths + symlink diagnostics) to `.as_posix()`. On POSIX `as_posix() == str()` — behavior there is untouched.
4. **New `tests/test_paths.py`** (57 tests, all green) — dialect detection, normalization, traversal, case policy, containment boundary, and the full root accept/reject matrix for **both** build branches on any host via `windows_build`/`posix_build` monkeypatch fixtures (the production gate reads `os.name` at call time).
5. **Test-side dialect fixes** — `test_upgrade` legacy fixture now writes canonical slash-form roots (a real legacy *Windows* build never wrote Windows roots; hand-edited non-canonical values are correctly rejected by the unchanged non-normalized-values guard); comparison expectations in `test_resolution` (6), `test_phase4` (5), `test_provisioning` (1) use `.as_posix()` — identity on POSIX.
6. **Housekeeping (same commit)** — stray `nul` deleted (required the `\\?\` prefix delete; Windows reserved name); stray `1` was already gone; `pip_out.txt`/`pip_show.txt` deleted (same artifact class); `.gitignore` gains `unsloth-tmp/` (pytest tmp root) and `appdata/` (redirected pip cache); stale `__pycache__` trees carrying dead `/mnt/d/BIONIC/HOP` paths cleared.

## Environment repair (not a repository change)

The Windows venv had a **broken editable install** — console scripts existed but `import hop` failed from a bare interpreter, so every test spawning `python -m hop.*` subprocesses died with `ModuleNotFoundError` (this was the baseline `test_port` failure). Fixed with `pip install --no-deps -e .`; both port tests pass. Step 7's fresh-install drill will confirm from `requirements-lock.txt`.

## Remaining failures/errors, classified

All 37 failures + 60 errors verified by traceback to later-step platform gaps:

| Count | Category | Cause | Step |
|---|---|---|---|
| 60 errors | test_phase4 (32), test_resolution (22), test_phase6 (6) | fixture setup → `Provisioner._mkdir` → `os.O_DIRECTORY` missing on Windows | **2** |
| 11 + 1 | test_provisioning, test_task_types | same `_mkdir` blocker + symlink-privilege tests (`WinError 1314`, needs admin/Developer Mode) | **2 / 6** |
| 22 | test_shells (bash/zsh/tcsh wrappers) | POSIX shell generators vs Windows interpreter paths | **4 / 6** |
| 3 | test_auth (`st_mode & 0o777 == 0o600`), test_discovery + test_phase6 (symlink `WinError 1314`) | chmod no-op and symlink privileges on Windows | **6** (capability skips) |

Also expected until later steps: the 6 Flask 500s inside those provisioning POST tests (same `_mkdir` path), and test_phase6's `/bin/bash|zsh|tcsh` navigation test (Step 4 PowerShell twin + Step 6 skips).

## Flagged self-decisions

1. **Emission dialect** (`str()` → `as_posix()`): beyond the literal Step-1 wording, but squarely inside its audit clause and required by decision #3 for engine-internal consistency; identity on POSIX. Flagged because it changes JSON/CLI output *shape* on Windows only.
2. **No standalone `is_unc_root`** (plan listed one): UNC detection lives inside `is_windows_root`; the separate helper will be extracted in Step 2 where UNC-root provisioning (decision #5) needs it.
3. **`test_upgrade` fixture semantics**: legacy files are simulated in canonical form; the non-normalized-values rejection for hand-edited backslash roots on Windows builds is intended behavior, not a gap.
4. **POSIX-side branches verified only via build fixtures** on this host (owner waived the WSL/POSIX run); CI in Step 6 re-verifies natively per platform.

## Carry-forward to Step 2

`_mkdir` Windows branch (component-wise `lstat` + reparse-point/junction rejection), `contained()`/`inspect()` junction audit, decision-4 case policy wiring, and the 60 fixture errors + provisioning failures above become the Step-2 verification surface.