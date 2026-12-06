# Windows milestone — Step 6 report: Platform-aware tests and CI

Machine: Windows primary dev box, `D:\Dev\HOP`, branch `main`, commit pending.
Interpreter: `.venv` (Python 3.14). Suite: `.venv\Scripts\python.exe -m pytest`.

## Scope delivered

1. **Capability gates in `tests/conftest.py`** (plan Step 6: "skips must be
   capability-based so a broken Windows build cannot pass by skipping
   everything"):
   - `can_symlink` — session fixture; probes actual symlink creation in a
     scratch dir (pure OS calls, never HOP code, never `sys.platform`), so a
     build regression cannot fool the probe and a platform check cannot mask
     one.
   - `require_symlink(can_symlink)`, `require_shell(shell)`,
     `require_shells(*shells)` — skip helpers that record every fired gate in
     `CAPABILITY_SKIPS`.
   - `require_shell` probes **the exact executable the tests spawn**
     (`/bin/<shell>`), not `shutil.which`: live-testing caught Git Bash on
     this box satisfying `which('bash')` while the tests spawn `/bin/bash`
     and die with `WinError 2` instead of skipping. The gate now matches the
     spawn path verbatim.
   - `capability_guard` — session autouse fixture: capability skips are
     legitimate on Windows (privilege, absent shells) but a **symlink** gate
     firing on a POSIX host fails the run (symlinks are universal there, so
     it means the probe or tmp filesystem is broken). Shell skips on POSIX
     are allowed by design (the plan skips shell tests when a binary is
     absent) and are only reported.
   - `pytest_terminal_summary` prints the fired gates with counts, e.g.
     `capability skips: shell:bash x8, shell:tcsh x6, shell:zsh x8,
     shells:bash,zsh,tcsh x2, symlink x15`.
2. **Gates applied** — exactly the 39 environment-dependent failures from
   the Step 2–5 baseline, no others:
   - 15 symlink test instances (phase4 4, phase6 3, provisioning 3,
     resolution 4, discovery 1) → `require_symlink`.
   - 22 `test_shells.py` tests → `require_shell(shell)` per parameter; 2
     `test_complete_admin_creation_navigation` instances →
     `require_shells('bash','zsh','tcsh')` (they spawn `/bin/<shell>`).
   - 2 chmod tests → platform-branched assertions instead of skips, keeping
     the platform-independent contract running everywhere:
     - `test_auth` session secret: POSIX keeps `st_mode & 0o777 == 0o600`;
       Windows asserts the attribute equivalent (not
       `FILE_ATTRIBUTE_READONLY`) — chmod 0o600 is the documented no-op
       (plan risk list), bounded by the single-user local model.
     - `test_scaffold_preview_apply_idempotent_and_inheritance`: apply +
       re-apply idempotency + skip-count contract run on both platforms;
       umask/`st_mode` assertions are POSIX-gated (Windows `os.umask` is a
       no-op and `st_mode` carries no permission bits).
3. **`.github/workflows/ci.yml`** — matrix ubuntu-latest / macos-latest /
   windows-latest, CPython 3.13 (one version per OS per plan; the Step 7
   drill records the exact interpreters). Steps: checkout, setup-python with
   pip cache, `pip install -r requirements-lock.txt` (includes pytest 8.4.2),
   `pip install --no-deps -e .` (matches the readme flow), `pytest -q`.
   `fail-fast: false` so one OS regression does not hide the others. The
   Windows job exercises the Step 4 PowerShell integration tests for real
   (runners ship pwsh 7 and Windows PowerShell 5.1).
4. **`readme.md`** — dev-notes paragraph after the install snippet: CI
   matrix, capability-probe gating, summary reporting, POSIX symlink guard.
   (The readme platform paragraph still says "Windows is not a supported
   runtime" — Step 8 replaces it, per plan.)

## Verification

- Suite before: **41 failed / 273 passed / 2 skipped**. After:
  **0 failed / 275 passed / 41 skipped** — every former failure accounted
  for: 39 environment skips (24 shell + 15 symlink) + the 2 chmod tests now
  passing (+2 passes = 275) + the 2 pre-existing capability skips in
  `test_provisioning_windows.py` (UNC share, symlink privilege).
- Skip accounting pinned with `-rs`: 15 conftest symlink + 8 bash + 8 zsh +
  6 tcsh + 2 navigation + 2 provisioning_windows = 41.
- `capability_guard` branches driven directly (both platforms, skip/no-skip):
  win32 quiet for symlink and shell skips; linux **and** darwin raise the
  guard `AssertionError` on a symlink skip; shell-only skips pass on linux.
- `ci.yml` parsed and structurally checked (matrix, steps).
- POSIX contract: protected by build-gated tests (`test_paths.py` etc.) and
  re-verified by the CI matrix on the first push (per the plan addendum);
  this box cannot execute POSIX runners.

## Notes

- The 15 symlink skips on this box are the expected no-Developer-Mode state;
  junction coverage runs unconditionally (`test_provisioning_windows.py`),
  so Windows containment stays tested without privilege. Step 7 drill
  evidence may enable Developer Mode and turn the skips into real runs.
- First CI run is the real check that ubuntu/macos runners have bash, zsh,
  and tcsh at `/bin` (GitHub runner images ship all three; if not, those
  tests skip loudly in the summary rather than failing — except symlinks,
  which fail the run by design).
