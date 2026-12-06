# Windows-native support verification — December 5, 2026

Windows 10/11 is now a **supported native runtime** for the HOP core, CLIs, the Admin app, and the PowerShell shell, per [`planning/windows_plan.md`](../planning/windows_plan.md) (owner decisions #1–#12, approved December 5, 2026). The milestone was executed on the primary dev box — Windows 11 Pro, the owner's machine — under the plan-first / GO-per-step / one-commit-per-step workflow. Steps 1–6 are code/test steps; step 7 is a live Windows-host drill that found **one defect**, fixed as step 7a with regression tests; step 8 is this documentation set. **POSIX behavior is unchanged throughout: every behavior change is Windows-gated, and the POSIX suite's behavior is byte-identical** (all platform tests exercise both build branches on any host via build fixtures).

Final suite on the Windows box: **288 passed / 41 skipped** (baseline 275 at Step 6 + 13 from the Step 7a fix; capability skips counted and reported). CI runs the same suite on ubuntu / macos / windows-latest with CPython 3.13.

## Approved decisions

| # | Decision | As executed |
|---|---|---|
| 1 | Windows 10/11 supported natively; WSL stays a documented alternative; readme flips only after the drill passes | Executed. Drill passed; readme flipped in Step 8. **Owner substitution:** drill interpreter is CPython 3.14.3 (no 3.13 installed on the box; the lock is platform-portable; drilling on a newer interpreter than CI's pinned 3.13 is the stricter forward-compat direction). Windows 10 itself was not drilled — support is declared within the 3.9+ range and the CI matrix covers windows-latest (Windows Server). |
| 2 | No schema bump; only root validation widens; POSIX builds keep rejecting Windows roots | Executed. Config format unchanged; the POSIX root rule is byte-identical including error text (Step 1). |
| 3 | Canonical slash-form internally via `paths.py`; only the `root` field accepts native forms | Executed. `src/hop/paths.py` owns normalization/dialect detection; engine emissions converted to `as_posix()`; backslashes stay rejected inside relative layout values. |
| 4 | Case-insensitive path equality/containment on Windows; layout-pattern matching stays case-sensitive; POSIX unchanged | Executed, and pinned by test rather than re-implemented — `contained()` probed and verified already case-insensitive via `PureWindowsPath` equality on Windows builds (Step 2). |
| 5 | UNC roots approved for navigation and provisioning | Executed and drilled live against a real NAS (`\\NumberStation`): UNC roots read, provision, and serve; a UNC config directory reads and commits. The share-drop sub-drill is documented-not-executed (see below). |
| 6 | Weaker provisioning guarantee on Windows: lstat/reparse-point traversal replaces dir-fd `O_NOFOLLOW`, with a documented TOCTOU caveat | Executed. `Provisioner._mkdir` Windows branch walks components with `lstat`, rejecting symlinks and `FILE_ATTRIBUTE_REPARSE_POINT` junctions; `_plan` rejects junction roots; `inspect()` diagnoses dangling junctions. Caveat documented in `provisioning_readme.md`, the readme, and this report. |
| 7 | Keep POSIX `flock`; bounded retry + diagnostic on the `msvcrt` fallback | Executed. 30 s wall-clock budget, 0.25 s backoff, `ValidationError` naming the config directory and lock file. SMB contention drilled live: the diagnostic fired after 37.0 s (30 s budget + one in-flight `LK_LOCK` internal retry cycle — bounded, recorded as a timing footnote). |
| 8 | PowerShell first-class; cmd.exe deferred | Executed. `hop init powershell` + `shell_cli` transport; base64 value transport (PowerShell normalizes raw LF in literals to CRLF — found by live testing); `Set-Location` cd-gate; `$PROFILE` dot-sourcing; `hop leave` round-trip byte-exact. pwsh 7.7.0 and Windows PowerShell 5.1 both tested; output is 5.1-compatible. |
| 9 | tkinter folder-dialog fallback on Windows | Executed and confirmed by the owner interactively: the **Browse…** picker opens and a selection fills the root field. A no-tkinter build degrades to the manual-entry error. |
| 10 | Capability-based test skips + GitHub Actions matrix | Executed. Live-probe gates (symlink creation; the exact spawn-path shell executables) replace 41 baseline environment failures; a symlink gate firing on POSIX fails the run; fired gates are reported with counts. CI matrix green target on all three OSes. |
| 11 | Deliverables: report, planning.md milestone section, doc updates | Executed — this report, the planning.md section, and updates to `readme.md`, `shell_readme.md`, `admin_readme.md`, `admin_how_to.md`, `user_how_to.md`, `provisioning_readme.md` (plus the verified-environments note in `migration_readme.md`). |
| 12 | Plan first, GO per step, one commit per step | Followed throughout: commits `11df0f3` (1), `822e7bd` (2), `00b6c57` (3), `d958267` (4), `e5a2268` (5), `1099c42` (6), `3f6fdca` (7a), `351b828` (7), and the Step 8 documentation commit. |

## Environment record

| Item | Value |
|---|---|
| OS | Microsoft Windows 11 Pro, build 26300, DisplayVersion 26H2, UBR 9974 (registry `ProductName` still reads "Windows 10 Pro" — stale string, informational; WMI caption and build number confirm Windows 11) |
| Interpreter | CPython 3.14.3 (owner-approved substitution; CI pins 3.13) |
| PowerShell | pwsh 7.7.0 and Windows PowerShell 5.1.26100.9818; harness prefers pwsh; all generated output is 5.1-compatible |
| SMB server | `\\NumberStation` = 192.168.0.153 (LAN NAS), shares writable via UNC |
| Install path | Fresh `python -m venv` + `requirements-lock.txt` (63 packages) + `--no-deps -e .`; `hop.exe` / `hop-admin.exe` / `hop-create.exe` console scripts generate correctly |
| Privileges | Non-elevated throughout; no admin-only code paths exercised |

Full details per step live in the step reports: [`windows_step1_paths.md`](windows_step1_paths.md), [`windows_step2_provisioning.md`](windows_step2_provisioning.md), [`windows_step3_locking.md`](windows_step3_locking.md), [`windows_step4_powershell.md`](windows_step4_powershell.md), [`windows_step5_admin.md`](windows_step5_admin.md), [`windows_step6_tests_ci.md`](windows_step6_tests_ci.md), [`windows_step7_drill.md`](windows_step7_drill.md).

## Per-step evidence (summary)

- **Step 1 — path layer (commit `11df0f3`):** `paths.py` (normalize, dialect detection rejecting device namespaces and share-less UNC, traversal in both separator dialects, decision-4 case policy); `models.project_data` root validation widened on Windows builds only; engine emissions `as_posix()`; 57 new tests covering both build branches on any host.
- **Step 2 — provisioning/containment (commit `822e7bd`):** Windows `_mkdir` lstat/reparse-point walk; junction-root rejection in `_plan`; dangling-junction diagnostic; all 60 `O_DIRECTORY` fixture errors cleared; 9 new tests + 2 capability skips (junction equivalents run unconditionally).
- **Step 3 — locking (commit `00b6c57`):** bounded `msvcrt` retry (30 s / 0.25 s backoff) with a naming diagnostic chained from the `PermissionError`; POSIX `flock` untouched; 4 new tests pinning the constant, acquire/release, retry exhaustion, and retry-then-succeed.
- **Step 4 — PowerShell (commit `d958267`):** full enter/switch/failure/leave round-trip in real pwsh sessions with a nasty-literal fixture (quotes, `$`, backtick, newline, tab); byte-exact env/PATH restore; failed-cd and missing-project gates change nothing; 32 new tests; two live-session bugs found and fixed (exit-code vs stdout test; LF→CRLF literal normalization → base64 transport).
- **Step 5 — Admin app (commit `e5a2268`):** tkinter `askdirectory` fallback under the single-instance picker lock, hidden-root Tk, cancel/`TclError` mapped to the unchanged route contract; 4 new tests via fake-tkinter injection; real Tk 8.6.15 lifecycle probed live.
- **Step 6 — tests + CI (commit `1099c42`):** capability gates replace 41 environment failures with probe-based skips (Git Bash satisfying `which()` while `/bin/bash` spawn fails with WinError 2 — the gate matches the spawn path verbatim); POSIX symlink-gate failure guard; summary counts; `.github/workflows/ci.yml` ubuntu/macos/windows × CPython 3.13. Suite: 0 failed / 275 passed / 41 skipped.
- **Step 7 — live drill (commit `351b828`):** fresh-install suite 275/41 with exact capability-gate counts; 14/14 web-flow checks over HTTP with real CSRF/revision sessions (first-run `/setup`, admin bootstrap, artist user + password, slash/backslash/UNC project roots, traversal rejection 400, membership, preview→apply with 15-dir tree on disk, shot tree `seq/001/001_010`, taken-port fail-fast diagnostic exit 1); PowerShell enter (17 vars, PATH +38) / switch (23 shot-scope vars) / leave byte-exact + repeat-leave no-op + both failure gates; SMB: config-dir on the share reads + mutation commits (state.yaml revision 8 verified), `msvcrt` contention diagnostic after 37.0 s, UNC provisioning create + idempotent re-apply + parent-exists safety gate, schema validation live over UNC, auth-rejected session (1326) clean. Owner-interactive items (browser pass on sign-in/projects/directories/members pages; tkinter **Browse…** folder dialog) completed clean on December 5, 2026.
- **Step 7a — defect fix (commit `3f6fdca`):** see below.
- **Step 8 — documentation (this commit):** readme platform-status flip + Windows install/run path + deployment autostart twin + UNC note; PowerShell sections in `shell_readme.md` and `user_how_to.md`; UNC roots, folder-dialog behavior, unreachable-config fail-closed note, and Windows venv notes in `admin_readme.md` / `admin_how_to.md`; the platform-split traversal guarantee in `provisioning_readme.md`; verified-environments update in `migration_readme.md`; the planning.md milestone section; and this report.

## Defect found and fixed — Step 7a (commit `3f6fdca`)

**`ConfigRepository.read()` treated an unreachable UNC config directory as a fresh configuration.** `Path.exists()` swallows every OSError into `False`, so WinError 53 (dead host), 64 (vanished name), 67 (missing share), and 1326 (auth failure) all masqueraded as "no config yet": the CLI reported success with 0 projects, and the Admin app would offer first-run setup against a disconnected share.

- **Fix:** a Windows-gated `_config_absent()` probe — when the state file is missing, re-stat the config directory and raise a `ValidationError` naming the directory for any Win32 code outside {2, 3} (`ERROR_FILE_NOT_FOUND` / `ERROR_PATH_NOT_FOUND`). The boundary was measured on real SMB during the drill: a missing leaf under a *reachable* share returns 2, so the fresh-config path stays correct for genuinely new configs on shares. `winerror` takes precedence with an errno fallback for constructed exceptions. The POSIX branch is a documented no-op — POSIX behavior byte-identical. `mutate()` already failed loudly and is untouched.
- **Tests:** `tests/test_config_reachability_windows.py`, 13 passed — fresh-dir / state-file-absent / POSIX-no-op cases run on any platform; unreachable {53, 64, 67, 1222, 5, 1326} vs absent {2, 3} codes monkeypatched hermetically; one Windows-gated test drives a real dead UNC name end-to-end. In-test note: `pathlib` picks its flavor at instantiation, so the repository must be constructed before faking `os.name`.
- Suite after fix: **288 passed / 41 skipped**, zero regressions.

## Post-publication: first CI run and two fixes

The repository was published to `github.com/goldfarbm/HOP` on December 5, 2026 (after an author/committer identity rewrite of all 17 milestone commits — hashes cited in the docs were remapped to the rewritten values in a housekeeping commit). The first GitHub Actions run then failed **identically on all three OS jobs**, and debugging it produced two real findings:

1. **CI fixture defect (commit `ac60550`).** `test_static_legacy_export_comparison` read `legacy_reference/hop`, which the deployment milestone gitignored and never pushed — a fresh checkout (i.e., CI) has no such file. Fixed with a tracked derived fixture `tests/fixtures/legacy_hop_setenv.txt` (all 85 `setenv NAME` identifiers the legacy script exports, regeneration recipe in the header); the audit stays alive without committing `legacy_reference/`.
2. **Interpreter-version-dependent reachability semantics (commit `5790b88`).** Reproduced locally on CPython 3.13.18: `pathlib.Path.exists()` re-raises every error outside its internal ignore-whitelist on ≤ 3.13, while 3.14+ swallows all `OSError`s into `False` — so the Step 7a fix's swallow-then-probe assumption held only on 3.14, and `read()` leaked a raw `OSError` for unreachable configs on ≤ 3.13. Fixed by routing the raise-flavor of `exists()` into `_config_absent()` on Windows builds only (POSIX re-raises exactly as before on every version); 6 new hermetic tests pin the ≤ 3.13 flavor on any interpreter. **Lesson recorded:** the Step 7a defect analysis described `exists()` behavior as universal when it is interpreter-version dependent — the drill ran on 3.14 only.

Suite after both fixes: **294 passed / 41 skipped on CPython 3.13.18** (fresh clone + lock venv, mirroring CI) **and on 3.14.3** (main venv). Also from publication housekeeping: `.gitignore` gained home-directory-spill patterns (`8c342bd`) because `HOME` points at the checkout on this dev box, so per-app data (`.ssh/`, Chrome user-data, caches) lands inside the working tree and must never be committable.

## Documented-not-executed and known limitations

- **Share-drop sub-drill (Step 7): documented-not-executed**, per the decision-5 precedent from the network-share milestone. The NAS refuses a second IP-keyed SMB session (1326), so an isolated drop-and-test session was impossible, and the only live session is shared with the owner's persistent W:/X:/Y:/Z: drive mappings — severing it would disrupt active drives. Mitigating evidence: the failure *paths* were verified directly — auth failure (1326) and unreachable share (WinError 53, via the Step 7a fix) both fail cleanly with `state.yaml` intact throughout (revision stable at 8, re-verified after every probe).
- **Windows provisioning guarantee is weaker than POSIX** (decision 6): lstat/reparse-point traversal leaves a small TOCTOU window; documented in `provisioning_readme.md`, the readme caveats, and here.
- **`msvcrt` lock contention timing:** the 30 s budget can overshoot by one in-flight `LK_LOCK` internal retry cycle (observed 37.0 s over SMB) — bounded and diagnostic-backed, recorded as a timing footnote, not a defect. POSIX blocking is untouched.
- **Admin app cosmetic follow-up:** the Step 7a error surfaces as a 500 on `/setup` when the config directory is unreachable, rather than a clean error page. Documented, not fixed.
- **`os.chmod(0o600)` on the session secret is a no-op** on Windows builds beyond the read-only bit; NTFS ACLs govern and the single-user local model bounds the exposure — documented, not fixed (plan risk note).
- **Windows environment-block/PATH length limits** (~32 KB legacy) are not handled by HOP on any platform; the drill recorded a 1360-char PATH (no concern).
- **Windows 10 not drilled:** support is declared for the 3.9+ CPython range and windows-latest CI, but the live drill ran on Windows 11 only.
- **DCC-hosted Python** remains unverified on every platform.

## Flagged self-decisions

- **Drill interpreter CPython 3.14.3 instead of the plan-proposed 3.13** — owner-approved substitution recorded in the plan header and Step 7 report (no 3.13 installed on the box; newer-than-CI is the stricter forward-compat direction).
- **`legacy_reference/`** never committed; scratch drill artifacts kept out of the repo via `.gitignore` (`unsloth-tmp/`).
- **Stale readme line fixed while flipping platform status:** the guides footer's "real network-share verification remain deferred" predated the completed network-share milestone and was corrected in Step 8.
- **Docs state the OS-account mapping comparison is an exact, case-sensitive string match on every platform including Windows** (verified from source: `resolution.py` compares with `==`) — the decision-4 case policy applies to filesystem path checks only. This wording was added to `admin_readme.md` / `user_how_to.md` so the two policies are not conflated.
- **Repo files stay LF** (git normalizes); generated PowerShell session files use LF, flagged in the plan.

## Out of scope (carried)

cmd.exe wrapper (deferred; decision 8); WSL deprecation (remains supported); multi-user concurrency / concurrent admins (deployment decisions stand); Houdini/DCC hosting on Windows; autostart implementation (documented only: Task Scheduler / Startup folder); config schema migration; replacing POSIX `flock`; `system_username` mapping semantics changes (comparison rule unchanged and now explicitly documented).
