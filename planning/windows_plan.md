# Plan: Windows-native support — path model, provisioning, and PowerShell shell

**Owner-approved December 5, 2026 — all 12 decisions approved as proposed; one owner substitution within decision 1: the drill interpreter is CPython 3.14.3 (no 3.13 installed on the drill box; CI pins 3.13). Milestone completed December 5, 2026 — see [reports/windows_verification.md](../reports/windows_verification.md).**

## Owner decisions (approved December 5, 2026)

| # | Decision |
|---|---|
| 1 | **Support status:** HOP core, CLIs, and the Admin app run natively on Windows 10/11 with CPython (within the declared 3.9+; the drill verifies one version, proposed 3.13 on Windows 11). **WSL remains a supported alternative, not deprecated.** The readme's "Windows is not a supported runtime" line is replaced only after the Step 7 drill passes. |
| 2 | **Path model — storage:** the config format is unchanged (YAML strings; `/`-separated layout patterns). **No schema bump** — only validation widens. Windows builds accept POSIX-absolute, Windows-absolute (`C:\...` / `C:/...`), and UNC (`\\server\share\...`) project roots; POSIX builds keep rejecting non-`/` roots exactly as today (the existing contract is untouched). |
| 3 | **Canonical internal form:** paths normalize to slash-form inside the engine (discovery/resolution/exports already work in `as_posix()`); native conversion happens only at filesystem boundaries. New `src/hop/paths.py` module owns this. Relative layout values keep the single `/` dialect — backslashes stay rejected *inside* values; only the `root` field accepts native forms. |
| 4 | **Case policy (highest-risk item):** path equality/containment checks are **case-insensitive on Windows** (OS semantics); relative layout-pattern matching stays case-sensitive (configured names). POSIX behavior is unchanged — every behavior change is Windows-gated. |
| 5 | **UNC roots: approved for navigation and provisioning**, since pipeline shares are the core use case (owner may defer if preferred; UNC drills then move to Step 7 as documented-not-executed, mirroring the network-share milestone's macOS handling). |
| 6 | **Provisioning security model on Windows:** the dir-fd `O_NOFOLLOW` traversal in `Provisioner._mkdir` cannot be ported (verified on a Windows host: `os.O_NOFOLLOW`/`os.O_DIRECTORY` do not exist, `os.open(dir, O_RDONLY)` raises `PermissionError`, and `dir_fd` is unsupported). Replacement: full-path `lstat` traversal rejecting symlinks **and reparse points** (junctions) per component, plus a final-entry check. This is a **weaker guarantee** — a small TOCTOU window remains — documented per platform in `provisioning_readme.md` and the report. Owner accepts the weaker Windows guarantee or excludes directory creation on Windows. |
| 7 | **Locking:** POSIX `flock` stays exactly as is. Windows keeps the existing `msvcrt.locking` fallback, adding a bounded retry loop with a diagnostic naming the config directory (`LK_LOCK` currently raises after ~10 s of retries — different behavior under contention than POSIX blocking). The rejected alternative — switching both platforms to an exclusive-create lock — would risk POSIX regressions for no gain. SMB lock behavior is verified in the Step 7 drill. |
| 8 | **Shell: PowerShell is first-class; cmd.exe is deferred** (the tcsh tier). `hop init powershell` and `hop.shell_cli --shell powershell` implement the same sourceable contract via dot-sourcing: a session-state file using `Set-Location` (with the same failed-cd gate), `${env:NAME}` assignments, `Remove-Item Env:\NAME` unsets, and `hop leave` round-trip. PATH handling uses `os.pathsep`; variable-name comparisons are case-insensitive on Windows (reserved/identity lists in `environment.py`). |
| 9 | **Admin app:** the folder dialog falls back to `tkinter` on Windows (macOS keeps osascript; other platforms keep the manual-entry `RuntimeError`). Server binding, the 8765 goal port, fail-fast port diagnostics, and the loopback guard are unchanged. |
| 10 | **Tests + CI:** the suite becomes platform-aware with **capability-based skips** (symlink privilege, shell-binary presence, `os.name`) — never blanket skips that could mask real failures. A GitHub Actions matrix (ubuntu / macos / windows-latest) is added; the target is green on all three. |
| 11 | **Deliverables:** `reports/windows_verification.md`, a `planning/planning.md` milestone section, and updates to `readme.md`, `shell_readme.md`, `admin_readme.md`, `admin_how_to.md`, `user_how_to.md`, and `provisioning_readme.md`. |
| 12 | **Workflow:** plan first; per-step work with a report to the owner and an explicit GO before the next step; one commit per step; docs dated at completion. |

## Current state (verified from source and probed on a Windows host)

- **Suite on Windows today** (CPython 3.13.18, this checkout): 75 passed / 17 failed / 116 errors. Error sources: `project_data()` root validation (`models.py` requires `root.startswith('/')`) dominates setup errors; `tests/test_shells.py` requires bash/zsh/tcsh binaries; symlink and read-only resolution tests assume POSIX semantics.
- **Only Windows-aware code today:** `config_repository.py` — the `msvcrt.locking` fallback in `lock()` and the best-effort directory fsync in `_atomic()` (comment: "Windows denies O_RDONLY on directories" — confirmed by probe: `PermissionError`).
- **Provisioning blockers (probed):** `hasattr(os, 'O_NOFOLLOW')` and `O_DIRECTORY` are both `False`; `Provisioner._mkdir`'s dir-fd chain (`os.open(part, flags, dir_fd=fd)` → `os.mkdir(dir_fd=fd)` → `os.stat(dir_fd=..., follow_symlinks=False)`) is unusable; `contained()`/`inspect()` symlink policy relies on the same flags. `PureWindowsPath('C:/proj/x').anchor` works, so drive/UNC roots are representable.
- **Path plumbing is nearly portable:** `discovery.py`, `resolution.py`, `exports.py`, and `layouts.py` split on `/` and normalize with `as_posix()` — they work once roots are normalized (decision 3). `shell_integration.py:75` splits `PATH` on `':'` (needs `os.pathsep`).
- **Shell transport** hardcodes `['bash','zsh','tcsh']` in `cli.py:38` and `shell_cli.py:15`; generated bash/zsh wrappers hardcode `/usr/bin/mktemp`, `/bin/rm`, `/bin/test`; tcsh uses `src/hop/shell/driver.tcsh`.
- **Admin:** `admin/folder_picker.py` already fails gracefully on non-Darwin (`RuntimeError: ... requires macOS`); needs a Windows fallback (decision 9).
- **Credentials:** `credentials.py` `os.chmod(0o600)` on the session secret is a no-op beyond the read-only bit on Windows; NTFS ACLs govern. Single-user local model — documented, not fixed.
- **Dependencies:** everything in `requirements-lock.txt` is pure Python or ships Windows wheels (Flask 3.1.3, PyYAML 6.0.3); console-script `.exe` wrappers already generate correctly (`hop.exe` / `hop-admin.exe` present in `.venv/Scripts`).
- **Housekeeping:** stray `1` and `nul` files in the repo root are Windows shell-redirect artifacts.

## In scope

1. **Path layer** (`paths.py`) and widened root validation in `models.py`, Windows-gated, with an accept/reject test matrix per platform.
2. **Provisioning + containment on Windows** — the lstat/reparse-point `_mkdir` strategy (decision 6) with rejection tests.
3. **Locking hardening** — bounded `msvcrt` retry + diagnostic (decision 7).
4. **PowerShell shell integration** — `hop init powershell`, `shell_cli` transport, session-state file semantics, `hop leave` round-trip, `os.pathsep` PATH handling, case-insensitive variable-name comparison (decision 8).
5. **Admin app** — tkinter folder-dialog fallback; server/port behavior verified on Windows (decision 9).
6. **Platform-aware tests + CI matrix** (decision 10).
7. **Live Windows-host drill** — fresh install, full web flow, PowerShell navigation, suite run, SMB-share drill (Step 7 below).
8. **Documentation + report + readme platform-status flip** (decision 11, after the drill passes).

## Out of scope

- cmd.exe wrapper (deferred; decision 8).
- WSL deprecation (remains supported and documented).
- Multi-user concurrency / concurrent admins (deployment decisions #6/#7 stand).
- Houdini/DCC hosting on Windows (remains deferred; DCC-hosted Python unverified on every platform).
- Autostart implementation (documented only: Task Scheduler or the Startup folder — the systemd/login-item guidance gets a Windows twin).
- Config schema migration (storage format unchanged; decision 2).
- Replacing POSIX `flock` with a creation-based lock (decision 7).
- `system_username` mapping semantics on Windows (case-sensitivity decision #3 of the production-hardening milestone is POSIX-scoped; the Windows comparison rule follows decision 4 and is called out in docs).

## Step 1 — Path layer and root validation (code + tests; one commit)

- New `src/hop/paths.py`: `normalize` (backslash→slash for the `root` field only), `is_posix_root` / `is_windows_root` (drive-letter and UNC) / `is_unc_root`, `same_path` and `contained_by` implementing the decision-4 case policy, and boundary helpers for filesystem conversion.
- `models.py::project_data`: root validation routes through `paths.py` — Windows builds accept POSIX/Windows/UNC roots; POSIX builds keep the current rule byte-for-byte. `relative()` is unchanged (backslashes stay rejected inside values; only `root` widens).
- Audit `discovery.py` / `resolution.py` / `exports.py` / `layouts.py` for `/`-split assumptions beyond what `normalize` covers; fix Windows-gated only.
- Tests: root accept/reject matrix per platform; normalization round-trips; UNC forms; discovery/resolution against a Windows-style root (symlink cases stay skip-gated until Step 6).
- Housekeeping in the same commit (flagged): delete the stray `1` and `nul` artifacts; add a `.gitignore` rule for redirect artifacts if one fits.
- Suite green on POSIX before commit. Baseline: 201 tests (October 8).

## Step 2 — Provisioning and containment on Windows (code + tests; one commit)

- `Provisioner._mkdir` gains a Windows branch: walk the absolute path component by component with `lstat`, rejecting symlinks **and** `FILE_ATTRIBUTE_REPARSE_POINT` entries (junctions), then `os.mkdir`, then a final-entry `lstat` check with the same non-directory error as today. The POSIX dir-fd branch is untouched.
- `contained()` / `inspect()`: audit reparse-point handling on Windows (a junction is a directory to the OS but an escape hatch for containment); reject junction escapes with the existing escape diagnostic.
- Tests (skip-gated to Windows): full tree creation on a Windows root; symlink/junction component rejected; existing-directory skip semantics; re-apply idempotency; UNC root creation (decision 5).
- Suite green on both platforms before commit.

## Step 3 — Locking hardening (code; one commit)

- `config_repository.lock()` Windows branch: bounded retry around `msvcrt.locking` (proposed: 30 s wall-clock, module constant) then a `ValidationError`-class diagnostic naming the config directory and the lock file; no POSIX change.
- Unit test for the retry-exhaustion path (monkeypatch `msvcrt.locking` to always raise); contention behavior over SMB is drill evidence, not a unit test (Step 7).

## Step 4 — PowerShell shell integration (code + tests; one commit)

- `cli.py` / `shell_cli.py`: `choices` gain `'powershell'`.
- `shell_integration.py`: PowerShell session-state generator producing a dot-sourceable file — `Set-Location -LiteralPath` inside a failed-cd gate mirroring the bash `builtin cd` gate and the tcsh `$status` gate; `${env:NAME} = '...'` assignments; `Remove-Item Env:\NAME` unsets; the `hop leave` contract (return to the pre-hop directory via the session-state cwd key; legacy 3-key state still reads). `hop init powershell` emits a function for the user's `$PROFILE` using `$env:TEMP` instead of `/usr/bin/mktemp`, and the same regeneration-on-move warning as the other shells.
- `shell_integration.py:75`: PATH splitting via `os.pathsep`; reserved/identity variable-name comparisons in `environment.py` are case-insensitive on Windows (decision 8).
- Generated files use LF line endings (pwsh accepts LF; keeps repo convention) — flagged as a self-decision candidate.
- Tests: generator unit tests for all four shells; integration tests skip-gated on `pwsh` presence (PowerShell 7 and Windows PowerShell 5.1 both acceptable for the drill; record which); `hop leave` round-trip; failed-cd leaves no env changes.

## Step 5 — Admin app and server on Windows (code; one commit)

- `folder_picker.py`: tkinter `askdirectory` fallback on Windows, keeping the existing single-instance guard and the manual-entry error elsewhere.
- No server changes expected; binding/port behavior is verified in the Step 7 drill rather than unit-tested.

## Step 6 — Platform-aware tests and CI (tests + workflow; one commit)

- Convert POSIX-only tests to capability skips: symlink tests (require privilege/Developer Mode on Windows), read-only tests (attribute-based equivalent or skip), `test_shells.py` (skip when the shell binary is absent). Skips must be capability-based so a broken Windows build cannot pass by skipping everything.
- `.github/workflows/ci.yml`: matrix ubuntu-latest / macos-latest / windows-latest, CPython per the declared range (one version per OS is enough; the drill records the exact interpreter), `pip install -r requirements-lock.txt` + editable install + `pytest -q`.
- README dev-notes line pointing at the CI matrix.

## Step 7 — Live Windows-host drill (no repository changes)

Executed on a real Windows 10/11 host; evidence recorded for the report.

1. **Fresh install:** clean venv from `requirements-lock.txt` + editable install; record OS build and Python version; full suite run (green; skip counts recorded per test).
2. **Web flow:** `hop-admin` on 127.0.0.1:8765; first-run setup → artist user → project (Windows-absolute root, then a UNC root if decision 5 approved) → membership → directory preview/apply with the tree created; folder-dialog fallback exercised; taken-port diagnostic exercised.
3. **PowerShell navigation:** `hop init powershell` → `$PROFILE` → ENTER / switch / `hop leave` (return-to-pre-hop-directory included); bash/zsh unaffected (suite already covers).
4. **SMB drill (mirrors the network-share milestone):** project root on a UNC share and `--config-dir` on the share; Admin mutations commit; single-client lock contention; re-apply idempotency; share-drop during a config commit fails cleanly with `state.yaml` intact.
5. Record: environment (OS build, Python, PowerShell version), suite counts, key outputs, and any defect found — a defect inserts a fix step + regression test before Step 8 (network-share decision #6 pattern).

## Step 8 — Documentation + report (one commit)

- `readme.md`: install/run section gains the Windows path (venv, `pyproject`/lock install, `hop-admin`); the platform paragraph replaces "Windows is not a supported runtime" with the supported-status statement + caveats (decision-6 weaker guarantee; WSL still offered); deployment section adds the Windows autostart twin (Task Scheduler / Startup folder, documented-not-implemented) and the UNC-root note.
- `shell_readme.md`: PowerShell section — `$PROFILE` instructions, regeneration-on-move, command parity, `hop leave`.
- `admin_readme.md` / `admin_how_to.md` / `user_how_to.md`: UNC roots, folder-dialog behavior, Windows venv notes.
- `provisioning_readme.md`: the Windows provisioning guarantee difference (decision 6) with a pointer to the report.
- `planning/planning.md`: "Windows-native support milestone implementation decisions" section (same style as prior milestones).
- `reports/windows_verification.md`: modeled on the prior milestone reports — intro, approved-decisions table, per-step evidence, environment record, out-of-scope list, flagged self-decisions.

## Risks / notes

- **Decision 4 (case-insensitive containment) is the riskiest change.** Every behavior change must be Windows-gated; the POSIX suite (201 tests) must stay byte-identical in behavior. If the audit finds the case policy too invasive, the fallback is case-sensitive containment on Windows with a documented mismatch risk — an owner decision, not a silent downgrade.
- **Decision 6 weakens a security property on Windows.** It must appear in `provisioning_readme.md`, the report, and the readme caveats — not just the plan.
- `msvcrt.locking` retry changes only Windows contention timing; POSIX blocking is untouched.
- Windows environment-block/PATH length limits (~32 KB legacy) are not handled by HOP on any platform; the drill records observed PATH lengths.
- `os.chmod(0o600)` no-op on Windows (session secret) is documented, not fixed — the single-user local model bounds the exposure.
- The exact Windows Python version for the drill is an owner choice within 3.9+ (proposed: 3.13).
- CRLF: repo files stay LF (git normalizes; prior commits fine). Generated PowerShell session files use LF (flagged).
- `legacy_reference/` must never be committed.
- Suite baselines: POSIX 201 (October 8); Windows numbers recorded per step and in the report.

---

## Addendum — owner instruction (2026-12-05)

- **The Windows machine is the primary dev box.** Per owner instruction, WSL is disregarded for development and verification: per-step suite verification runs natively on Windows (`.venv/Scripts/python.exe -m pytest`), superseding the per-step "suite green on POSIX before commit" gate. The POSIX contract stays protected by build-gated tests — `tests/test_paths.py` exercises both platform branches on any host via build fixtures — and is re-verified when CI lands (Step 6).
- Windows suite baseline recorded on this machine before Step 1 (2026-12-05, clean caches): **17 failed / 75 passed / 116 errors — 208 tests total**. The plan's 201-test figure was the October 8 POSIX count; 7 tests have been added to the suite since. The count is reconciled per platform when Step 6 CI lands.
- Post-Step 1 Windows counts: **37 failed / 168 passed / 60 errors — 265 tests** (test_paths.py adds 57). Per-step counts and failure classification live in the step reports (`reports/windows_step1_paths.md`, `reports/windows_step2_provisioning.md`, …) and are re-verified in the Step 8 report.
