# Windows milestone — Step 2 report: provisioning and containment

Machine: Windows primary dev box, `D:\Dev\HOP`, branch `windows-support`, commit pending.
Interpreter: `.venv` (Python 3.14). Suite: `.venv\Scripts\python.exe -m pytest`.

## Scope delivered

1. **`Provisioner._mkdir` Windows branch.** Windows has no `O_NOFOLLOW` and no `dir_fd`,
   so the POSIX descriptor walk cannot be mirrored directly. `_mkdir_windows` instead
   lstat-checks every ancestor component and rejects symlinks and reparse points before
   the final `os.mkdir`; an existing final entry is lstat-checked and reparse points are
   rejected there too. The POSIX dir-fd branch is untouched.
2. **`_is_reparse_point` + `_REPARSE_POINT` (0x400).** Junctions are directories to the OS
   and are an escape hatch for containment; `stat.S_ISLNK` alone does not catch them.
3. **Project-root junction check.** `_plan` already rejected a symlinked root; a junction
   root passed `is_symlink()` and would have been provisioned through the link. Now
   rejected with the same wording plus "or junction".
4. **`inspect()` dangling-junction diagnostic.** A dangling junction previously fell through
   to the generic non-directory error; it now reports `Dangling junction:` explicitly.
5. **`tests/test_provisioning_windows.py`** — 9 passed, 2 skipped (both skips are
   capability gates, see below).

## Decision-4 finding: containment is already case-insensitive on Windows

The plan listed wiring the case policy into `contained()` as Step 2 work. Probing first
showed it is unnecessary: `PureWindowsPath` normalizes case for equality, so
`physical != anchor and anchor not in physical.parents` is already case-insensitive.
Adding an explicit fold would have been redundant and would have obscured that the
guarantee comes from pathlib, not from HOP code.

**No production change was made for decision 4 in `contained()`.** Instead the behaviour is
pinned by `test_case_insensitive_containment_decision4`, so a future pathlib change or a
move to string comparison would fail loudly. `paths.same_path` / `paths.contained_by` (Step 1)
remain available for callers that compare path *strings* rather than `Path` objects.

This is flagged as a self-decision: the plan's Step 2 bullet implied code here; the
evidence said the guarantee already exists. Documented rather than silently skipped.

## Test skips (capability gates, not Step 6 work)

Two tests in the new file skip on this machine by design:

* `test_unc_root_creation` — needs a real writable UNC share (`HOP_TEST_UNC_ROOT`).
  Step 7's SMB drill covers live UNC; a unit test cannot fabricate a share.
* `test_symlink_root_rejected_when_symlink_privilege_available` — symlink creation needs
  `SeCreateSymbolicLink` (admin or Developer Mode); this box does not hold it. The junction
   equivalent runs unconditionally and passes, so root-link rejection is still verified.

The 15 `WinError 1314` failures in the pre-existing suite (symlink-creating tests in
test_phase4/test_phase6/test_provisioning/test_resolution/test_discovery) are **not**
Step 2 work — they are Step 6 capability skips, listed in the Step 1 report.

## Windows suite counts

| | failed | passed | errors | total |
|---|---|---|---|---|
| After Step 1 | 37 | 168 | 60 | 265 |
| After Step 2 | **41** | **233** | **0** | **276** |

All 60 `O_DIRECTORY` errors are gone; provisioning now runs on Windows. The failed count
rose 37 → 41 because tests that previously died in fixture setup now execute their bodies
and reach platform gaps that Step 6 will skip-gate. Every remaining failure is classified:

* 24 — `test_shells` (22) + `test_complete_admin_creation_navigation` (2): POSIX shells. **Steps 4/6.**
* 15 — `WinError 1314`, symlink-creation privilege. **Step 6** capability skips.
* 2 — `st_mode & 0o777` chmod assertions (test_auth, test_scaffold_preview). **Step 6.**

No failure is unexplained, and no failure indicates a Step 2 defect.

## Verification detail

`_mkdir` semantics confirmed by direct probe before writing tests: junction ancestor
rejected with `Symlink or junction in path:`, missing directory created (`True`), existing
directory skipped (`False`), `is_junction()` True where `is_symlink()` is False, and
`resolve()` following the junction to its target.

## Carried to Step 3

Locking hardening (`msvcrt.locking` bounded retry). Nothing in this step touched
`config_repository.lock()`.
