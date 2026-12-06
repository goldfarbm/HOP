# Windows milestone — Step 7 report: Live Windows-host drill

Machine: Windows primary dev box, `D:\Dev\HOP`, branch `main`.
Drill date: 2026-12-05. Suite: fresh drill venv, `.venv` cross-check after the fix step.

## Environment record

| Item | Value |
|---|---|
| OS | Microsoft Windows 11 Pro, build 26300, DisplayVersion 26H2, UBR 9974 |
| Registry quirk | `HKLM\...\CurrentVersion\ProductName` still reads "Windows 10 Pro"; the WMI caption (`Win32_OperatingSystem`) and build number confirm Windows 11. Informational only. |
| Interpreter (plan proposed 3.13) | **CPython 3.14.3** — owner-approved substitution: no 3.13 installed on this box; the lock is platform-portable and drilling on a *newer* interpreter than CI (which pins 3.13) is the stricter forward-compat direction. Recorded here per plan ("record which"). |
| Drill venv | Fresh `python -m venv` + `requirements-lock.txt` (63 packages) + `--no-deps -e .`; console scripts `hop.exe` / `hop-admin.exe` / `hop-create.exe` generate correctly |
| PowerShell | pwsh **7.7.0** (plan: 7 or 5.1 acceptable; Step 4 recorded both) |
| SMB server | `\NumberStation` = 192.168.0.153 (LAN NAS); shares Archive/video/Text/music writable via UNC |
| PATH length | 1360 chars pre-drill (limit context: ~32 KB legacy env block; not a concern) |
| Privileges | Non-elevated throughout; no admin-only code paths exercised |

## Drill item 1 — Fresh install and full suite

- Clean venv, lock-file install, editable install: OK.
- Full suite: **275 passed / 41 skipped** in 58 s — identical to the Step 6 baseline.
- Capability gates fired with exact counts (Step 6 accounting reproduced):
  `shell:bash x8, shell:tcsh x6, shell:zsh x8, shells:bash,zsh,tcsh x2, symlink x15`.

## Drill item 2 — Web flow (driven over HTTP with real sessions, CSRF + revision tokens)

14/14 checks passed (`unsloth-tmp/drill/evidence_web.txt`):

1. First-run: fresh `--config-dir` → `GET /` → 302 → `/setup`. ✔
2. Setup form bootstraps the Administrator and signs in. ✔
3. Artist user created, listed, identified among records, password set. ✔
4. Project saved with **slash Windows root** (`D:/...`). ✔
5. Project saved with **backslash Windows root** (`D:\...`, normalized to slash form internally per decision 3). ✔
6. Project saved with **UNC root** (`\NumberStation\Archive\HOP_drill\project`). ✔
7. Relative/traversal root (`../escape`) still rejected: 400, "Root directory must be an absolute path without parent traversal." ✔
8. Project listing shows all created projects. ✔
9. Membership saved (artist role). ✔
10. Directory preview yields a signed plan token. ✔
11. Apply returns a success report. ✔
12. Tree created on disk (15 dirs under the `D:` root). ✔
13. Shot provisioning (`--sequence 1 --shot 10`) created the padded `seq/001/001_010` tree (21 dirs incl. task subdirs). ✔ (CLI path)
14. Taken-port diagnostic: second `hop-admin` on 8765 fails fast, exit 1, message names the port and suggests `--port 8766`. ✔

Notes: the drill script initially tripped over its own harness bugs (missing
`revision` form field — the server correctly rejected with "Missing or invalid
configuration revision"; and transport-level backslash mangling). Both were
drill-script issues, not HOP defects; the server's rejections were correct
behavior and are recorded as such.

## Drill item 3 — PowerShell navigation (pwsh 7.7.0)

`hop init powershell` emits the dot-sourceable `hop` function (`$env:TEMP`
transport, `$global:LASTEXITCODE`, `$hopApplied` gate) — Step 4 contract held
live (`unsloth-tmp/drill/evidence_pwsh.txt`):

- **ENTER**: `hop enter drill01` → cwd = project root, 17 env vars assigned
  (`PROJ_DIR`, `EDT_DIR`, …, `_HOP_STATE_V1`), PATH grew by 38 chars (one
  HOP-owned entry). "Configured directory missing; export omitted" diagnostics
  for unprovisioned scopes (objects/*, seq) — correct behavior. ✔
- **SWITCH**: `hop drill01 --sequence 1 --shot 10` → cwd =
  `...\seq\001\001_010`, 23 shot-scope vars (`SHOT_DIR`, `SEQ_CODE`, …). ✔
- **LEAVE**: env and PATH restored **byte-exact** to pre-hop values,
  `_HOP_STATE_V1` removed, cwd returned to the directory recorded when the
  current context was entered (documented single-level semantics: the direct
  enter→leave case returns to the pre-hop cwd — verified separately, True). ✔
- Repeat `hop leave`: harmless no-op, rc 0. ✔
- Failure gates: nonexistent project rc 1; project with missing root rc 1;
  environment unchanged after both failures. ✔

## Drill item 4 — SMB / UNC drill

Executed against the real NAS (`\NumberStation`, decision 5 UNC support):

- **Config dir on the share**: config copied to
  `\NumberStation\Archive\HOP_drill\config`; `hop projects` reads through UNC;
  `hop-admin --config-dir <UNC>` serves, login works, and a mutation committed
  — `state.yaml` on the share verified: revision 8, mutation present, file
  intact (`evidence_unc_mutation.txt`). ✔
- **Locking over SMB** (decision 7 evidence): holder process acquires
  `msvcrt.locking(LK_LOCK)` on `.write.lock` **over the share**; contender
  raises `ValidationError` after **37.0 s** with the diagnostic naming the
  config directory and lock file. The 30 s wall-clock budget plus one
  in-flight `LK_LOCK` internal retry cycle (~10 s worst case) bounds the total;
  recorded as a timing footnote, not a defect. ✔
- **UNC provisioning**: `hop-create preview drill03 project` first hit the
  designed safety gate — "Project root parent must already exist (check
  mounted storage)" — and apply was blocked cleanly; after creating the parent,
  preview rc 0, apply created 15 dirs, **re-apply idempotent** (0 created),
  tree verified on the share. ✔
- **Schema validation over UNC**: a mutation writing an unknown state field was
  rejected ("Configuration has missing or unknown fields") — validation is
  live on the share path. ✔ (Drill-script design error; correct rejection.)
- **Auth-rejected session**: an IP-keyed secondary session to the NAS was
  refused (WinError 1326) and surfaced as a clean `OSError` — no corruption,
  no partial writes. ✔

### Share-drop sub-drill: documented-not-executed

A true mid-commit share drop could not be exercised safely on this host:

- The NAS refuses a second IP-keyed SMB session (1326), so an isolated
  drop-and-test session was not possible without the owner's credentials.
- The only live session is shared with the owner's persistent W:/X:/Y:/Z:
  mappings to the same server; severing it would disrupt active drives.

This mirrors the plan's decision-5 documented-not-executed precedent
(network-share milestone, macOS handling). Mitigating evidence: the failure
*paths* were verified directly — auth failure (1326) and unreachable share
(WinError 53 via the Step 7a fix) both fail cleanly with `state.yaml` intact
throughout (re-verified after every probe, revision stable at 8).

## Defect found — fixed as Step 7a (commit `8850a55`)

**`ConfigRepository.read()` treated an unreachable config directory as a fresh
configuration.** `Path.exists()` swallows every OSError into `False`, so
WinError 53 (dead host), 64 (vanished name), 67 (missing share) and 1326
(auth failure) all masqueraded as "no config yet": `hop --config-dir <dead
UNC> projects` reported `success: true, projects: []`, and the Admin app would
offer first-run setup against a disconnected share.

- **Fix**: Windows-gated `_config_absent()` probe — when the state file is
  missing, re-stat the config directory and raise `ValidationError` naming the
  directory for any Win32 code outside {2, 3}. The boundary was measured on
  real SMB during this drill: missing leaf under a *reachable* share = 2
  (fresh stays correct — no false positive for new configs on shares), dead
  host = 53, missing share = 67, vanished name = 64, auth failure = 1326.
  `winerror` takes precedence with `errno` fallback for constructed
  exceptions. POSIX branch is a no-op — POSIX behavior byte-identical.
- **Tests**: `tests/test_config_reachability_windows.py`, 13 passed — hermetic
  monkeypatched code tests on any platform + one Windows-gated real dead-UNC
  end-to-end test. Full suite after fix: **288 passed / 41 skipped**
  (baseline 275 + 13 new, zero regressions).
- **Known cosmetic follow-up** (Step 8 candidate, not fixed): the Admin app
  surfaces the new error as a 500 on `/setup` rather than a clean error page.

## Pending owner-interactive evidence

The drill harness reaps background servers between calls, so two items need
the owner at the keyboard (~3 minutes):

1. Browser pass: run
   `unsloth-tmp\drill-venv\Scripts\hop-admin.exe --port 8765 --config-dir unsloth-tmp\drill-config`,
   sign in at `http://127.0.0.1:8765` (`drilladmin` / `Drill-2026-xK39`), and
   confirm the project list, a project's directories page, and the members
   page render correctly.
2. Folder dialog: on a project edit page click **Browse…** — the tkinter
   fallback dialog (decision 9) should open, and a selection should fill the
   root field.

### Owner-interactive results (December 5, 2026)

Both items completed by the owner at the keyboard on this host: everything
looked and behaved normally. Browser pass — sign-in, project list,
directories page, and members page rendered correctly. Folder dialog — the
tkinter **Browse…** picker opened and a selection filled the root field.
The drill is therefore complete; no items remain pending.

## Cleanup record

- Share: `\\NumberStation\Archive\HOP_drill` (drill project tree + config copy)
  removed after evidence capture.
- Local scratch retained for evidence: `unsloth-tmp/drill/` (drill scripts,
  `evidence_*.txt`, server logs) and `unsloth-tmp/drill-venv/` (disposable —
  safe to delete after Step 8).
- The repo's own `config/` was never touched; all drill state lived in
  `unsloth-tmp/drill-config` and the share copy.

## Findings summary

- **1 defect found and fixed** (Step 7a, commit `8850a55`, 13 regression tests).
- 0 other defects. Observations: `LK_LOCK` retry overshoot beyond the 30 s
  budget by one internal cycle (bounded, cosmetic); stale registry
  `ProductName` string (informational); `hop check` requires a project
  argument (by design); Admin-app 500 on unreachable config (cosmetic
  follow-up noted above).

