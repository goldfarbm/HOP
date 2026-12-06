# HOP Python library: initial refactoring plan

Status: Phase 1 implemented September 18, 2026; Phases 2–5 implemented September 25, 2026; Phase 6 implemented (see below). Verified-user milestone implemented with local passwords (see "Verified-user milestone implementation decisions"). Roles milestone implemented October 6, 2026 (see "Roles milestone implementation decisions"). Shell usage is documented in [`shell_readme.md`](../shell_readme.md). Context resolution is documented in [`resolution_readme.md`](../resolution_readme.md). Directory creation usage and limits are in [`provisioning_readme.md`](../provisioning_readme.md). The local Administrator app is documented in [`admin_readme.md`](../admin_readme.md). Later-phase APIs remain proposals; the implementation decisions below supersede earlier proposed file partitioning and package organization. The legacy behavior inventory is in [`readme.md`](../legacy_reference/readme.md), based on [`hop`](../legacy_reference/hop). The companion filesystem module is documented in [`core_fs_readme.md`](../legacy_reference/core_fs_readme.md), based on [`core_fs.py`](../legacy_reference/core_fs.py). Both files are legacy reference inputs; neither has been modernized.

## Phase 1 implementation decisions

- Python 3.9+ with Flask, Jinja templates, browser JavaScript, and PyYAML; local loopback server on port 8765 by default.
- One atomic `config/state.yaml` snapshot contains projects, users, and embedded project layouts. This replaces the proposed per-record file partitioning below for the initial implementation. Schema version and global revision are explicit.
- Built-in Film/Episodic templates are versioned Python data. Each project saves an independent layout snapshot with template provenance and shared render/texture subtrees.
- POSIX file locking, optimistic revision checks, atomic replacement, and previous-revision YAML history provide persistence/conflict handling. Recovery is documented in the Administrator guide.
- Project codes and usernames use lowercase letters, digits, underscores, and hyphens, begin with a letter, and remain reserved after archival. Root paths must be absolute; layout paths must be relative and cannot traverse parents.
- The web UI supports the approved forms, optional-directory toggles, custom relative directories, naming/padding edits, and structural preview. Configuration operations do not touch production roots.
- Project/user creation, editing, and archival have been verified in an isolated browser instance. Automated tests cover persistence, validation, concurrency, failure behavior, and request protections. No production data was seeded.

## Phase 2 implementation decisions

- Shared `Provisioner.plan` / `Provisioner.apply` API, Admin preview/apply screens, and `hop-create` JSON CLI now implement all approved entity types.
- Plans are read-only. Apply rebuilds from the request under the configuration lock, rejects stale configuration/root changes and known conflicts, then reports created/skipped/failed/unattempted paths. Web plans are signed and expire after 30 minutes.
- The enabled project scaffold must exist before entity creation. User workspaces require an existing shared asset workspace; tasks require an existing shot. Episodic sequence requests share the configured episode folder by default.
- Inherited permissions only; no chmod/chown. Existing files and directories are preserved. Numeric identifiers use configured widths without truncation.
- Root parents must already exist. The root itself cannot be a symlink; internal symlinks may resolve only inside the canonical project root. POSIX directory-descriptor traversal rejects symlink swaps. Mounted storage is supported through the filesystem interface; no real network share was available for deployment testing.
- Verification: automated tests and isolated browser project/shot/task creation, with no changes to real project roots. See [`phase2-verification.md`](../reports/phase2-verification.md).

## Phase 3 implementation decisions

- `Resolver`, `ResolveRequest`, `CallerContext`, `ResolutionPlan`, and `EnvironmentDelta` implement read-only active project/asset inspection. The `hop` JSON CLI includes discovery and validated asset shorthand.
- Explicit active usernames take priority over unique active OS-account mappings. Only configured shared/active-user workspaces participate in fallback. Missing destinations fail; missing configured directories produce diagnostics without creation.
- `layout.export_mappings` is optional for schema-1 compatibility. Missing fields use defaults without rewriting YAML; the Admin editor persists its displayed mappings on save. An empty list disables optional mappings.
- Mapping contexts are project, selected workspace, and shared workspace, processed in that order. Later existing/enabled rows win within a context. Directory variables end in `_DIR`; identity and Houdini configuration names are reserved. Disabled mounts suppress their children. Custom directory mappings require enabled layout entries.
- The Python caller can carry forward managed variable names for cleanup. Shell/PATH ownership and activation remain Phase 5; no hooks or Houdini search paths are applied.
- Verification is recorded in [`phase3-verification.md`](../reports/phase3-verification.md). This implementation supersedes earlier proposed resolver module names and interface sketches.

## Phase 4 implementation decisions

- `ResolveRequest` now supports episode, sequence, shot, and task selectors. `Resolver.list_structure` and the JSON CLI list numeric contexts with exact parent filters. Existing asset interfaces remain supported.
- Discovery and resolution use configured padding only. Sequence requests return context and numerically sorted shots without selecting one. A sequence sharing an episode directory must have a matching shot to establish its identity; separate existing sequence directories may be empty.
- Both task scopes validate their allowed lists and require existing task directories, with no fallback. Asset tasks resolve directly beneath the asset without requiring a modeling workspace; available shared exports are retained.
- Export order is project → selected workspace → shared workspace → episode → sequence → shot → asset task → shot task, skipping inapplicable contexts. Later enabled/existing mappings win; required task HIP/SCENES overrides are applied last. `.` maps the context root.
- Optional episode, sequence, asset-task, and shot-task directory groups start empty and share the Admin/provisioning/resolution layout. Old snapshots are readable without writes and gain defaults for unconfigured new export contexts in memory; saving through the editor persists the expanded layout.
- Context identities and stale-variable cleanup now cover episode/sequence/shot/task variables. Missing optional or separately located parent directories produce diagnostics; requested destinations must exist.
- Verification is recorded in [`phase4-verification.md`](../reports/phase4-verification.md). Shell integration and Houdini Packages remain deferred.

## Phase 5 implementation decisions

- Bash, zsh, and tcsh integration scripts and `hop init` bind to the installed virtual-environment Python. Sourceable scripts are provided in `shell/`; startup files are never edited automatically.
- The interactive wrapper accepts long selectors, `-seq`/`-sht`, and numeric positional sequence/shot input, while keeping discovery and `hop resolve` read-only. `hop enter` disambiguates project codes that collide with command names.
- `_HOP_STATE_V1` holds per-session original exported values and PATH ownership. Context changes restore dropped variables; `hop leave` restores remaining values and removes only HOP-inserted PATH entries without changing cwd. Pre-existing PATH entries and unrelated user additions are preserved.
- `layout.environment_settings` stores context-scoped literal values. The Admin editor preserves values and supports ordering; validation reserves identity/directory exports, shell controls, PATH, internal names, loader/Python controls, and Houdini settings. Older snapshots default to no settings without writes.
- Application uses private temporary scripts with shell-specific quoting. Failed resolution emits no application commands. Bash/zsh preflight readonly and non-exported/specially typed conflicts; destination changes are checked before assignments. No general filesystem/shell-hook transaction is claimed.
- All three shells were tested in actual subprocesses, including special-character/multiline literals, equivalent command forms, failures, context transitions, PATH ownership, and leave restoration. See [`phase5-verification.md`](../reports/phase5-verification.md).
- Legacy hook execution, Houdini Package authoring, authentication, and expanded roles remain deferred.

## Phase 6 implementation decisions

- Added the read-only `hop check PROJECT` command and `check_project` API for layout-scoped adoption reports, without creation or configuration writes.
- Verified temporary film and episodic projects through Admin save, signed creation previews/application, and actual Bash/zsh/tcsh navigation.
- Fixed asset discovery for names containing underscores by constraining asset-code matching to configured type and numeric width.
- Published source-checkout installation, registration, compatibility differences, audit limits, and snapshot recovery instructions. Exact legacy runtime emulation, network-share verification, other platforms/interpreters, and DCC-hosted verification remain outside this milestone.
- Evidence: [Phase 6 verification](../reports/phase6-verification.md).

## Verified-user milestone implementation decisions

Approved for the future verified-user milestone. This selection supersedes the open verification-method question in "Initial configuration scope and later authentication" and the earlier email/token options under consideration; the remaining milestone work (sessions, role expansion, first-Admin controls beyond bootstrap) still follows the "Future version" section above.

- Authentication method is local passwords. HOP sends no email, requires no SMTP/MTA dependency, and stores no verification tokens, mail configuration, or expiry state. Email fields on user records remain contact information only.
- Scope is the local web Admin interface only. Shell identity is unchanged: explicit active HOP username, else the unique active `system_username` OS-account mapping (Phase 3 rules). Shell-only users may have no password; a password is required only for accounts that use the web Admin interface.
- Credential storage is schema version 2 in `config/state.yaml`: an optional `credentials` structure per user record containing a scrypt `salt`, `n`, `r`, `p`, and `hash`. No plaintext passwords, hashes of hashes, or shared secrets. Archived users retain their records, reserved usernames, and credential structures; no credential is ever deleted by archival.
- Hashing uses the standard library only: `hashlib.scrypt` with per-record salt and parameters, and `hmac.compare_digest` for verification. No third-party hashing package is added. Parameter values are chosen for interactive login and stored so verification does not depend on process environment.
- Sessions use Flask signed-cookie sessions. A per-installation session secret is generated on first-Admin setup and stored in a separate file under `config/` (not in `state.yaml`, so it does not enter revision history), documented as required for recovery. Sessions are server-side revocable; changing a password or archiving an account revokes that account's sessions.
- First-Admin bootstrap is a first-run form on loopback: when no active Administrator exists, the interface presents a one-time setup form that creates the initial Administrator record and sets its password. No CLI bootstrap path is required; the form is the only bootstrap mechanism. The interface must refuse to allow archiving or removing the last active Administrator, and password changes always require the current password.
- Protections: constant-time hash comparison, a bounded failed-attempt lockout per account with a structured lockout diagnostic, and login responses that distinguish invalid credentials from locked accounts only to the extent that does not reveal account enumeration beyond the already-visible active user list.
- Authorization enforcement stays in the shared application services, not the web layer: protected Admin mutations and provisioning preview/apply verify the authenticated actor and required abilities, and provisioning rechecks authorization at apply time because permissions may have changed since preview. Shell and CLI protected operations use the same service checks when they become protected.
- Role expansion remains deferred: `Administrator` stays fixed for this milestone. The credential and session design must not assume global-only roles, so future project-scoped assignments can be added without changing stored credentials.
- Verification coverage: password set/change with current-password check; scrypt verify with wrong and correct credentials; signed session issue, expiry, and revocation on password change/archival; non-Admin or credential-less accounts rejected from web mutations; last-Admin archive refusal; lockout trigger and recovery path; direct application-service calls bypassing the web layer still enforce checks; `state.yaml` history never contains secrets or the session secret; shell workflows succeed without any HOP password.
- Documented deployment boundary: this is a local control. A password on a loopback tool does not protect against other local users or processes with direct access to `config/` or production storage; the documentation states this plainly and does not present the tool as a secured multi-user service.

## Roles milestone implementation decisions

Implemented October 6, 2026 per [`roles_plan.md`](roles_plan.md). This supersedes "Role expansion remains deferred" under the Verified-user milestone: project-scoped roles are stored per project rather than in credentials, so the credential and session design is unchanged.

- User records carry a global `role` of `Administrator` or `User`; new users default to `User`, the first-run bootstrap account stays `Administrator`, and the user form exposes the choice. Invalid roles are rejected at the model layer.
- Project records gain an optional `members` list of `{user, role}` entries with `role` in `supervisor|lead|artist`: one membership per user, active users only. Membership is managed through `AdminService.set_project_members` (revision check, history snapshot, atomic write) and the `/projects/<id>/members` form — never through generic record save.
- Schema v3 appears only on the first write that introduces a `User`-role account or a non-empty `members` list; reads accept v1–v3 (missing `role` ⇒ `User`), and the version never decreases. See the [migration guide](../migration_readme.md).
- Web guards: non-admins see only their active projects (overview, listings, project pages); user management, project creation/settings, and archival stay Admin-only. Any member can preview directory creation; applying requires Admin or Supervisor/Lead of that project, and the apply form is hidden from Artists. The per-request gate re-checks session, epoch, and membership.
- Shell gating: `resolve()` identifies the caller (username or unique OS-account mapping) and denies non-members of the target project with `no_access`; Administrators, archived users (`inactive_user`), and the anonymous fallback behave as before, and `list_projects()` remains an unfiltered discovery aid.
- Supervisor and Lead are identical in this milestone; per-asset permissions, group management, and Supervisor/Lead divergence are out of scope.

Checklist (all complete October 6, 2026):

- [x] Step 1 — data model + service (`models.py`, `config_repository.py`); suite green.
- [x] Step 2 — web guards + members route + role-aware templates; suite green.
- [x] Step 3 — shell gating in `resolution.py`; suite green.
- [x] Step 4 — `tests/test_roles.py` (15 tests covering spec areas 1–7); suite green.
- [x] Step 5 — documentation + full-suite re-run; 189 passed.

Evidence: [roles verification](../reports/roles_verification.md).

## Password reset milestone implementation decisions

Completed October 6, 2026. Completes the deferred "password reset/recovery" item under the approved constraint: accounts are reset by an Administrator; there is no self-service recovery (no email, tokens, or owner-initiated reset).

- `AdminService.reset_password(record_id, password, revision)` replaces the credential on an active account that **has** a password, without the current password. Preconditions are symmetric with the other two flows: `set_password` requires no credential, `change_password` requires the correct current password, `reset_password` requires a credential. Credential-less and archived accounts are refused with the same messages as before.
- Like set and change, reset bumps the account's session epoch (signing out every session for that user) and clears the failed-sign-in counter, so a locked-out account is immediately usable with the new password.
- Web: `POST /users/<id>/password/reset` is Administrator-only — including on the Administrator's own account — and the reset form on the user page renders for Administrators only, beside the existing Change form. Self-service is unchanged: a `User` may still set (credential-less) or change (with current password) their own password, but never reset it.
- No schema or credential-format changes; no new dependencies or configuration.

Checklist (all complete October 6, 2026):

- [x] Service `reset_password` with symmetric preconditions; suite green.
- [x] Web route + admin-only form on the user page; suite green.
- [x] Tests in `tests/test_auth.py` (admin-only web flow, lockout clear + session revocation, service preconditions); 192 passed.
- [x] Documentation: `admin_readme.md` password section and scope, this section, verification report.

Evidence: [password reset verification](../reports/password_reset_verification.md).

## Deployment verification milestone implementation decisions

Completed October 6, 2026 per [`deployment_verification_plan.md`](deployment_verification_plan.md) (owner decisions #1–#17, plus the post-approval instruction that `legacy_reference/` not be committed). Steps 1–2 are code/configuration steps with commits; steps 3–4 are live drills against scratch configurations (no repository changes); step 5 is the documentation set.

- **Targets (decision #1):** WSL3+ (Ubuntu-based WSL), Ubuntu 24+ and similar distros, macOS. Windows is a host only (WSL), not a supported runtime. One OS account runs the server (#4); one user per machine (#6); one Administrator at a time (#7).
- **Git repository (Step 1, commit `a4cf364`):** `git init` (branch `main`) and an initial commit of the clean tree (74 files). `.gitignore` tidied: stray artifacts `nul`, `pip_out.txt`, `pip_show.txt` and `legacy_reference/` are ignored, not deleted. **Self-decided, flagged:** repo-local commit identity `HOP Developer <hop@localhost>` — no machine git identity was configured for this work.
- **Port behavior (Step 2, commit `708b47d`):** `hop-admin` now pre-binds the loopback port before serving. A taken port exits non-zero with a diagnostic naming the port and suggesting `hop-admin --port 8766` (default + 1) — a suggestion, not an auto-pick. `DEFAULT_PORT` remains 8765; loopback binding unchanged. New `tests/test_port.py` (default port, taken port, free port serves); suite 195/195.
- **Fresh-install drill (Step 3):** clean venv from `requirements-lock.txt` + editable install on Ubuntu 26.04.1 (WSL2), Python 3.14.4; **195 passed in 51.75s** in the fresh venv; server on goal port 8765 with an external config directory; loopback guard verified; full web flow (first-run setup → artist user → project → membership → directory preview/apply with production tree created); bash/zsh/tcsh navigation via per-user rc-sourced wrappers (#13); `HOP_CONFIG_DIR` honored (#9). Findings documented, not code defects: the Ubuntu `python3-venv`/`ensurepip` split (prerequisite `sudo apt install python3-venv` plus the `--without-pip`/`get-pip.py` fallback documented — **self-decided, flagged**), the "Configured directory missing; export omitted" diagnostics (expected by design in `resolution.py`), and the OS-account-mapping fallback notice (#8 deferred). macOS evidence (Python 3.9.6, macOS 26.6.2) carries over documented, not re-run this WSL-only session.
- **Recovery drills (Step 4):** (a) corrupted `state.yaml` restored from `history/revision-NNNNNN.yaml` — sign-in failed closed (400) while the config was damaged, and the whole-snapshot restore rolled back post-snapshot changes as designed (#12); (b) offline last-resort sole-Administrator recovery after lockout: fresh `hash_password` credential into `state.yaml`, `session_epoch` +1, lockout cleared, state re-validated, no revision bump — mirroring `AdminService.reset_password` exactly, old password refused, new password signs in (#17). No repository code changed in Step 4; suite stayed 195/195.
- **Documentation (Step 5):** `readme.md` gains a Deployment section and its stale "future work" lines are corrected; `admin_readme.md` gains the backup/restore/last-resort recovery procedures; `admin_how_to.md` and `user_how_to.md` provide example steps for all Admin and all user actions; this section and [the report](../reports/deployment_verification.md) carry the decisions, per-step evidence, environment record, out-of-scope list, and flagged self-decisions.
- **Deferred (carried forward):** `system_username` OS-account mapping (#8), upgrade/rollout over existing configuration (#11), multi-user and concurrent-admin scenarios (#6/#7), Houdini/DCC hosting and network shares (#15), autostart implementation (#3 — documented optional).

Checklist (all complete October 6, 2026):

- [x] Step 1 — git repository + initial commit; suite green; commit.
- [x] Step 2 — taken-port diagnostic + tests; suite green (195/195); commit.
- [x] Step 3 — fresh-install drill on WSL/Ubuntu 26.04.1; 195/195 in a clean venv; reported.
- [x] Step 4 — restore-from-snapshot and offline sole-Admin recovery drills; reported.
- [x] Step 5 — documentation set, this section, and the report; suite re-run green.

Evidence: [deployment verification](../reports/deployment_verification.md).

## Production hardening milestone implementation decisions

Completed October 7, 2026 (owner-local; WSL clock reads UTC 2026-10-07) per [`production_hardening_plan.md`](production_hardening_plan.md) (owner decisions #1–#9). Steps 1–2 are code/tests with commits; step 3 is a live WSL drill (no repository changes); steps 4–5 are the documentation set and the report. This milestone completes the two items the deployment milestone deferred — the `system_username` OS-account mapping (deployment #8) and the upgrade/rollout path (deployment #11).

- **Save-time uniqueness (Step 1, commit `8e9c87b`):** `AdminService.save()` now rejects a second *active* user claiming an already-mapped non-empty `system_username`, naming the holder: `System username is already mapped to active user '<holder>'; unmap it there first or choose another account.` Active-only (archiving releases the mapping, so it can be reassigned after archive), empty unconstrained, re-save to own value allowed (the `record_id` exclusion). The rule lives in the service `save` path (not `validate_state`), so a legacy configuration that already carries ambiguity still loads and degrades with its runtime diagnostic. `user.html` gains a one-line help note under the field; `tests/test_resolution.py`'s ambiguous pair is now created with a direct state edit under the repository lock (the same offline-edit seam the recovery procedure uses) rather than `admin.save`; a new `tests/test_admin.py` test covers uniqueness, self-resave, archive-releases, and empty-OK. Suite **196 passed** (195 baseline + 1).
- **Upgrade/rollout compatibility (Step 2, commit `14eb35b`):** new `tests/test_upgrade.py` (5 tests) proves "old file, new code" — v1 loads and resolves via explicit `--username` with web sign-in still closed (shell-only); v2 loads, authenticates, and resolves by mapped `system_username` (the never-drilled happy path), with case-sensitive matching (`OSLogin` → `user_mapping_missing`); the forward bump v1 → `set_password` → v2 → membership → v3 lands exactly; v4 is rejected (`Unsupported configuration schema version`) with the file left in place for backup-restore; the first save over a legacy file snapshots the prior state to `history/revision-000000.yaml` before the new state lands. Suite **201 passed** (195 baseline + 6 new).
- **Live drills (Step 3, WSL, no repository changes):** (a) mapping happy path — a unique active mapping selects the user workspace with no diagnostic; an unmapped caller degrades to the shared workspace with the documented diagnostic; a duplicate mapping through the Admin flow is rejected with the Step 1 error. (b) forward-migration drill — v1 scratch state (shell-only user, `--username` navigation) → `set_password` (v2, web sign-in verified) → membership (v3), with `hop check` clean and one navigation in bash, zsh, and the full tcsh, suite green at each boundary.
- **tcsh (Step 3):** the C-family navigation path was verified under a full tcsh — `/usr/bin/tcsh`, tcsh 6.24.13 (Astron, 2024-06-12): `hop init tcsh`, ENTER, and LEAVE all green, exit 0. **Self-decided, flagged:** the `bsd-csh` binary also present in the environment cannot drive the wrapper (its `source` takes a single argument and cannot feed `driver.tcsh` the Python path and `\!*`); the full tcsh was present on the drill host and is the C-shell this milestone uses.
- **Documentation (Step 4):** `admin_readme.md` gains **OS-account mapping** and **Upgrading HOP**; `admin_how_to.md` gains set/clear/reassign mapping steps and the end-to-end upgrade procedure; `user_how_to.md` gains a short "your OS-account mapping" section; `.gitignore` gains the stray artifact `1` (ignored, not deleted — the repository's existing pattern); this section and the report carry the decisions, per-step evidence, environment record, out-of-scope list, and flagged self-decisions.

Checklist (all complete October 7, 2026):

- [x] Step 1 — save-time `system_username` uniqueness + form help + tests; suite green (196); commit `8e9c87b`.
- [x] Step 2 — `tests/test_upgrade.py` (5 tests); suite green (201); commit `14eb35b`.
- [x] Step 3 — mapping happy path + forward-migration drills (bash/zsh/full tcsh) under WSL; reported.
- [x] Step 4 — documentation set (this section + admin/user guides + readmes).
- [x] Step 5 — [the report](../reports/production_hardening_verification.md) + final suite re-run (201 passed).

Evidence: [production hardening verification](../reports/production_hardening_verification.md).

## Network-share verification milestone implementation decisions

Completed October 8, 2026 (owner-local) per [`network_share_plan.md`](network_share_plan.md) (owner decisions #1–#8). All steps were live drills on WSL2 (no repository changes): no HOP defect was found and no product code was changed. The macOS client run was deferred by the owner (decision #2) and is recorded as documented-not-executed, with the exact procedure in the report.

- **Harness (Step 1, no repository changes):** real nfs-kernel-server + Samba inside WSL2 (Ubuntu 26.04) over loopback; both mounts are genuine network filesystems (`stat -f` → `nfs` / `smb2`). Two harness-setup defects fixed (not HOP): the Samba path initially pointed at `/root/...`; the CIFS mount needed `uid=1000,forceuid` for uid mapping.
- **Navigation + creation (Step 2, both protocols PASS):** 15 project dirs; asset `chr/chr00101_hero` + `mdl` (27); shot `seq/101/101_101` (21); re-apply idempotent (0 created / 15 skipped); resolves all `success: true`. Symlink guards verified on NFS — internal OK, escape/dangling/root-is-symlink rejected; CIFS client cannot create symlinks (documented). Missing root parent → conflict. Created tree owned `1000:1000`, dirs `0755` (inherited; HOP does no chmod/chown).
- **Config commit + lock (Step 3, both protocols PASS):** bootstrap rev 0→1 with `session_secret.key` persisted; save rev 2 + `history/revision-000001.yaml`; checked write 2→3; stale write → conflict, revision unchanged, no residue; two-process contention → exactly one wins; five-process last-writer-wins all succeed (delta 5, `flock` serialized); disconnect mid-commit → clean `FileNotFoundError`, prior state intact. Final rev 9, 8 history snapshots, identical on both protocols. SMB `file_mode=0755` keeps `session_secret` at `0664` client-side — flagged as a deployment consideration (single-user share mitigates), not a defect.
- **Disconnection drill (Step 4, all four case/protocol combinations PASS, no hangs ~0.8–1.0 s):** A read — stale views (80/60 shots) then 0, ENOENT on `state.yaml`, config unchanged, remount → full 120-shot/4-sequence reload. B apply — tripwire fired the drop at the first new dir; interrupted tree an exact prefix (24/22 dirs, 0 files, 0 symlinks); recovery 17+12 / 19+10 = 29; final 41/41. C config commit — cited from Step 3's `05_disconnect_drill` (proven on both protocols).
- **Documentation (Step 5):** this section, [the report](../reports/network_share_verification.md), and the status updates to `provisioning_readme.md` / `migration_readme.md`.
- **macOS (deferred by owner, decision #2):** documented-not-executed — the exact Option A/B procedure, paste-back checklist, and the Step 2–4 handover on reactivation are in the report.

Checklist (all complete October 8, 2026):

- [x] Step 1 — WSL2 harness with real NFS + Samba servers; genuine mounts verified; harness fixes only.
- [x] Step 2 — navigation + creation on both protocols PASS; symlink guards; idempotency; ownership.
- [x] Step 3 — config commit/lock on both protocols PASS (flock, stale-write conflict, disconnect).
- [x] Step 4 — disconnection drill, all four case/protocol combinations PASS; no hangs; no corruption.
- [x] Step 5 — report + this section + readme status updates; final suite re-run (201 passed).

Evidence: [network-share verification](../reports/network_share_verification.md).

## Windows-native support milestone implementation decisions

Completed December 5, 2026 (owner-local; Windows 11 Pro is the primary dev box) per [`windows_plan.md`](windows_plan.md) (owner decisions #1–#12, approved as proposed with one owner substitution within decision 1: the drill interpreter is CPython 3.14.3, not 3.13, because no 3.13 is installed on the drill box and CI pins 3.13). Steps 1–6 are code/test steps with commits; step 7 is the live Windows-host drill, which found one defect fixed as step 7a; step 8 is the documentation set. Every behavior change is Windows-gated — POSIX behavior is unchanged throughout (the POSIX suite's 201-test October baseline semantics hold; the Windows suite grew 201 → 288 passed with capability-based skips).

- **Path layer (Step 1, commit `11df0f3`):** new `src/hop/paths.py` — canonical slash-form roots, POSIX/drive/UNC dialect detection (device namespaces and share-less UNC rejected), traversal checks in both separator dialects, and the decision-4 case policy (`same_path`/`contained_by`, case-insensitive on Windows builds, pinned by test via `PureWindowsPath` equality). `models.project_data` root validation routes through it: Windows builds accept drive-absolute and UNC roots and store canonical slash form (decision 3); the POSIX rule is byte-identical including error text. Engine emissions converted to `as_posix()` (identity on POSIX). 57 new tests exercise both build branches on any host via build fixtures.
- **Provisioning + containment (Step 2, commit `822e7bd`):** `Provisioner._mkdir` gains a Windows branch — component-wise `lstat` walk rejecting symlinks **and** `FILE_ATTRIBUTE_REPARSE_POINT` junctions (decision 6; `O_NOFOLLOW`/`O_DIRECTORY`/`dir_fd` verified absent on Windows). `_plan` rejects junction project roots; `inspect()` gains a dangling-junction diagnostic; all 60 `O_DIRECTORY` fixture errors cleared. Weaker-guarantee caveat documented per platform in `provisioning_readme.md` and the report.
- **Locking (Step 3, commit `00b6c57`):** Windows `msvcrt.locking` wrapped in a bounded retry (`LOCK_TIMEOUT_SECONDS = 30.0`, 0.25 s backoff) raising a `ValidationError` naming the config directory and lock file (decision 7); POSIX `flock` blocking untouched. 4 new tests; SMB contention deferred to the Step 7 drill as evidence.
- **PowerShell shell (Step 4, commit `d958267`):** `hop init powershell` and the `shell_cli` transport — single-quote literal escaping, a `Set-Location` cd-gate mirroring bash's builtin-cd gate, `Remove-Item Env:` unsets, `$hopApplied` terminator, `$PROFILE`-dot-sourceable `hop` function with `$env:TEMP` transport and `$global:LASTEXITCODE` status (decision 8). Values travel base64 after live testing showed the PS parser normalizes raw LF in literals to CRLF. `environment.py` reserved-name comparisons are case-insensitive on Windows builds; PATH split/join via `os.pathsep` with drive/UNC entry validation. cmd.exe deferred. 32 new tests including real pwsh sessions with a nasty-literal fixture; pwsh 7.7.0 and Windows PowerShell 5.1 both recorded, output 5.1-compatible.
- **Admin app (Step 5, commit `e5a2268`):** `folder_picker.choose_folder()` dispatches on platform; the Windows branch is a hidden-root Tk + `filedialog.askdirectory` under the same single-instance lock guard (decision 9), tkinter imported lazily so a no-tkinter build degrades to the manual-entry error. 4 new tests via fake-tkinter injection; real Tk lifecycle probed live.
- **Tests + CI (Step 6, commit `1099c42`):** capability-based skips replace the 41 baseline environment failures — `tests/conftest.py` probes live symlink creation and the exact spawn-path shell executables (never `sys.platform` checks); a symlink gate firing on POSIX fails the run so a broken probe cannot mask regressions; fired gates are reported with counts in the pytest summary. Two chmod-dependent tests made platform-branched instead of skipped. `.github/workflows/ci.yml` runs the suite on ubuntu/macos/windows with CPython 3.13 (decision 10). Suite on the Windows box: 0 failed / 275 passed / 41 skipped.
- **Live Windows-host drill (Step 7, commit `351b828`):** fresh lock-venv install + suite (275/41, capability gates with exact Step 6 counts); 14/14 web-flow checks over HTTP with real CSRF/revision sessions (first-run setup, users, slash/backslash/UNC roots, traversal rejection, membership, preview→apply, shot tree, taken-port diagnostic); PowerShell enter/switch/leave byte-exact round-trip plus failure gates; SMB drill against the real NAS (`\\NumberStation`): config-dir on the share reads + mutations commit (revision 8 verified), `msvcrt` contention over SMB raises the naming diagnostic after 37.0 s (30 s budget + one internal `LK_LOCK` cycle — timing footnote), UNC provisioning create/idempotent re-apply, schema validation live over UNC, auth-rejected session (1326) fails cleanly. The share-drop sub-drill is **documented-not-executed** per the decision-5 precedent (the NAS refuses a second IP-keyed session and the only live session is shared with the owner's persistent drive mappings), with the failure paths verified directly instead. Owner-interactive items (browser pass, tkinter folder dialog) completed clean.
- **Defect found and fixed (Step 7a, commit `3f6fdca`):** `ConfigRepository.read()` treated an unreachable UNC config directory as a fresh configuration (`Path.exists()` swallows WinError 53/64/67/1326 into `False`) — the CLI reported success with 0 projects and Admin would offer first-run setup against a disconnected share. Fix: a Windows-gated `_config_absent()` probe re-stats the config directory when the state file is missing and raises a `ValidationError` naming the directory for any Win32 code outside {2, 3}; the boundary was measured on real SMB during the drill (reachable-share missing leaf = 2 keeps fresh-config behavior correct). POSIX branch is a documented no-op. 13 regression tests; suite **288 passed / 41 skipped**. Known cosmetic follow-up (not fixed): Admin surfaces this error as a 500 on `/setup` rather than a clean page.
- **Documentation (Step 8):** the readme platform-status flip (Windows 10/11 supported; WSL stays offered; Windows caveats), the Windows install/run path, PowerShell sections in `shell_readme.md`/`user_how_to.md`, UNC root + folder-dialog + unreachable-config notes in `admin_readme.md`/`admin_how_to.md`, the platform-split traversal guarantee in `provisioning_readme.md`, the verified-environments update in `migration_readme.md`, this section, and [the report](../reports/windows_verification.md).

Checklist (all complete December 5, 2026):

- [x] Step 1 — path layer + root validation; 57 new tests; commit `11df0f3`.
- [x] Step 2 — Windows provisioning/containment; junction rejection; commit `822e7bd`.
- [x] Step 3 — bounded `msvcrt` retry + diagnostic; commit `00b6c57`.
- [x] Step 4 — PowerShell shell integration; commit `d958267`.
- [x] Step 5 — tkinter folder-dialog fallback; commit `e5a2268`.
- [x] Step 6 — capability gates + CI matrix; commit `1099c42`.
- [x] Step 7 — live Windows-host drill (fresh install, web flow, PowerShell, SMB); owner-interactive items clean; commit `351b828`.
- [x] Step 7a — config-reachability defect fix + 13 regression tests; suite 288/41; commit `3f6fdca`.
- [x] Step 8 — documentation set, this section, and the report; suite re-run green.
- [x] Post-publication — first GitHub Actions run (repo now on github.com/goldfarbm/HOP after an identity rewrite of all milestone commits): five defects found and fixed across six runs — the legacy-export test's gitignored-file dependency (tracked derived fixture); interpreter-version-dependent `Path.exists()` semantics behind the reachability probe (Windows-gated routing fix); the `$env:TEMP` assumption in the generated PowerShell initialization (now `[System.IO.Path]::GetTempPath()`, cross-platform); and two hardcoded Windows pathseps in pwsh integration assertions (host `os.pathsep`). Verified on real Linux pwsh 7.7.0 in WSL and Windows pwsh 7.7.0; first fully green CI run on all three OSes: `a82e9c8`. Details in the report's post-publication section.

Evidence: [Windows verification](../reports/windows_verification.md) and the per-step reports (`windows_step1_paths.md` … `windows_step7_drill.md`).

## Objective

Build a reusable Python library that resolves production contexts, discovers relevant directories, describes their working environment, and creates production directory structures through an explicit provisioning API. Expose it through a small CLI and explicit shell integration so the same logic can serve interactive shells, Python tools, DCC integrations, and automation.

Preserve useful legacy conventions through a default layout profile. Make project roots, naming, workspace selection, directory mappings, and integration policies configurable without copying the resolver for every production.

Start with the web-based Admin configuration interface, then implement directory creation from the configuration it saves. Context resolution, environment setup, and shell integration follow. Administration data will live in configuration files, not a database; HOP configuration uses YAML and generated Houdini Packages use JSON. Verified-user authentication and role enforcement remain a future-version capability, while user records and Administrator configuration forms are implemented first. Houdini Package authoring and broader role/permission management are deferred; neither blocks Phase 1 or directory creation.

## Proposed boundaries

The library should accept a request plus explicit configuration and caller context, then return a structured result. Resolving a context must not call `os.chdir()`, mutate `os.environ`, print, or execute environment files. Filesystem reads are expected; “no mutation” does not mean the resolver is independent of filesystem state.

Separate these responsibilities:

| Component | Responsibility |
| --- | --- |
| Request models | Represent project, asset, episode, shot, and task requests without shell syntax |
| Legacy argument parser | Translate positional commands and aliases into requests |
| Layout/configuration | Define roots, templates, naming rules, directory exports, and policy |
| Filesystem discovery | Query directory existence and enumerate candidates deterministically |
| Resolver | Normalize identifiers, choose a destination, and create a context |
| Environment planner | Produce variables to set/unset and structured path modifications |
| Hook integration | Handle non-Houdini legacy hooks or declarative context configuration; never configure Houdini custom paths |
| Houdini Packages (deferred) | Represent, validate, and publish all Houdini custom-path configuration through packages |
| CLI/presentation | Render help, listings, diagnostics, JSON, and shell output |
| Shell adapters | Quote and apply a resolved plan in the calling shell |
| Directory provisioning | Plan and explicitly apply directory/file/link operations derived from layout data |
| Configuration repository | Validate, read, and persist versioned configuration files without a database |
| Identity and authorization (future version) | Verify users and check role-based abilities at service boundaries |
| Admin web interface (first milestone) | Manage user records, projects, customizable template-based layouts, and archival using the single Administrator role |

Do not start with a general plugin framework or a wholesale DCC environment manager. A database is outside the architecture. The Admin configuration interface is the first deliverable. Directory creation is the second required milestone and consumes the same validated project/layout configuration. Build the resolver afterward against that shared model; do not make a completed resolver a prerequisite for administration or creation. Introduce extension interfaces only where a concrete second use case requires them.

## Compatibility policy

Preserve the central workflows, applicable non-Houdini environment variable names, workspace fallback order, shared `MDL_*` context, episode aliases, and documented precedence. Track differences from the shell explicitly. Avoid copying accidental shell behavior into the default API.

| Legacy behavior | Proposed default | Compatibility consideration |
| --- | --- | --- |
| Hard-coded `/proj` | Configurable registered project root; no fixed default | Add multiple roots only with defined duplicate-project rules |
| `o`/`obj`, `s`/`seq`, `e`/`epd` | Explicit recognized aliases | Reject accidental first-character categories |
| Five-character asset shorthand | Validate identifier and pad to configured width | Do not silently truncate long numbers |
| Four- then three-character episode padding | Use the project’s configured padding only | Legacy alternate-width fallbacks are deferred |
| Explicit shot name before padded fallback | Normalize numeric input to configured padding | Reject malformed or overflowing identifiers; no alternate-width search |
| First shot via suffix glob and `ls` | Return sequence context and available shots, sorted numerically | Never select a shot automatically |
| Missing explicit/user asset workspace | Preserve fallback and structured warning | Allow strict requested-workspace policy as an option |
| Missing shot task silently continues | Structured error for unknown or missing asset/shot tasks | No task fallback in Phase 4 |
| Successful episode/listing exits 1 | Successful CLI operations exit 0 | Keep any status emulation in CLI compatibility behavior only |
| Delivery export can point to absent directory | Require existence by default | A rule may explicitly allow a prospective output path |
| Repeated `PATH` prefixes | Idempotent managed path update | Preserve unrelated caller entries; track ownership |
| Failure leaves partial environment | Resolve and validate before applying a plan | Executable legacy hooks cannot promise full rollback |
| Arbitrary `.env` shell execution | Declarative configuration preferred | Legacy shell hooks require a separate, explicit adapter and cannot configure Houdini custom paths |
| Legacy Houdini custom-path setup | Houdini Packages exclusively | No version-derived custom-directory exports or shell-hook fallback |

Avoid a single “compatibility mode” that implies exact emulation of every bug. Name and test individual policies when a real consumer needs them. The original script stays unchanged as the reference during this work.

## Proposed data model and API

Use typed dataclasses or similarly lightweight models. Prefer standard-library facilities initially; choose the supported Python version after checking intended host applications.

- `HopConfig`: root, layout profile, naming rules, export rules, and resolution policies.
- `CallerContext`: workspace username, an environment snapshot, current directory if needed, and prior HOP-managed path state. This username is not proof of identity; the future authenticated actor is separate.
- `ProjectConfig`: name, unique permanent code, type (`film` or `episodic`), root directory, and layout. Stable ID, schema/revision, template origin, and archive state are internal metadata, not additional required project form fields.
- Request types: `ProjectRequest`, `AssetRequest`, `EpisodeRequest`, and `ShotRequest` with an optional task. Keep legacy aliases in the parser.
- `ResolvedContext`: context kind, project identity/root, destination, optional asset/workspace/episode/shot/task identities, and discovered paths.
- `EnvironmentDelta`: `set` mapping, `unset` collection, and path operations with ownership metadata. Define application order and ensure a variable cannot be both set and unset in the final delta.
- `ResolutionPlan`: resolved context, environment delta, ordered hook references if requested, and structured diagnostics.
- `Candidate`: identity, path, and display metadata for discovery and ambiguity reporting.
- Domain errors: `InvalidRequest`, `ProjectNotFound`, `DestinationNotFound`, `AmbiguousAsset`, `WorkspaceNotFound`, `TaskNotFound`, and `ConfigurationError`.

Illustrative API:

```python
from hop import AssetRequest, CallerContext, HopConfig, resolve

config = HopConfig.legacy(project_root="/studio/projects")
caller = CallerContext(username="alex", environment=dict(existing_environment))
plan = resolve(
    AssetRequest(project="tud", asset_code="chr00100"),
    config=config,
    caller=caller,
)

# Read the destination and environment without changing this Python process.
destination = plan.context.destination
variables = plan.environment.set
```

Provide explicit discovery APIs such as `list_projects`, `list_assets`, `list_episodes`, and `list_shots`. Listing should not require changing the current directory or manufacturing a failed navigation request. Missing-target exceptions may carry candidate suggestions that the CLI formats separately.

A future convenience API for applying a context to the current Python process should be opt-in and clearly process-global. It is not required for the first library release.

## Layout and configuration design

Start with editable project and layout schemas for the Admin interface, including film and episodic project types. Use the legacy sources as reference data for a `LegacyLayout` profile. Validate these definitions for directory creation before implementing resolution and data-driven export rules. Exercise different roots, asset locations, and workspace naming conventions through configuration.

Proposed configuration concerns:

| Concern | Legacy default |
| --- | --- |
| Project root | `/proj` |
| Asset location | `objects/{asset_type}/{asset_code}_{asset_name}` |
| Asset type extraction | First three characters of the legacy code |
| Workspace candidates | Requested workspace, `mdl.{user}`, `mdl` |
| Shared workspace | `mdl` |
| Episode location | `epd/{episode_id}` |
| Shot location | `epd/{episode_id}/{sequence_code}_{shot_code}` |
| Task location | `{shot_dir}/build/{task}` |
| Asset/episode/shot widths | 5 / ordered 4 then 3 / 3 per shot component |
| Houdini custom paths | Defined exclusively through Houdini Packages; legacy path/version-variable discovery is not carried forward |
| Export precedence | Ordered rules reproducing selected-workspace, shared-workspace, and shot overrides |

Represent export rules using a base path, relative path, destination variable, existence policy, and explicit precedence. Reuse rule definitions for selected and shared workspaces while retaining their documented `wip`/`app` differences. Maintain one registry of owned variable names to generate reset behavior and prevent stale values across context transitions.

Implement the validated file schema and configuration repository with the Admin interface first; downstream library functions receive these validated configuration models. YAML is the selected persistence format. Store authoritative configuration in the repository-root `config/` directory beside `src/` (currently `/Users/goldfarb/Desktop/HOP/config`). Generated Houdini Packages use JSON. Configuration files, not a database, will be authoritative for the Admin interface. Before adding project overrides, define an order such as built-in defaults → site settings → project settings → allowed caller overrides, and specify how lists/rules merge or replace one another. Caller overrides must not alter identity, role assignments, or authorization policy. Reject unknown fields and unresolved template names with useful diagnostics.

Validate identifiers before template expansion. Use `pathlib` and directory iteration rather than shell commands. Define whether workspaces may be absolute or outside the asset root; propose relative contained paths by default. Also decide whether symlinks are allowed outside configured roots, since production storage often uses symlinks.

## First milestone: web Admin configuration; future verified-user access

### Confirmed requirements

- HOP will have verified users in a future version.
- Users will have roles that define their abilities and permissions.
- Start with a single role named `Administrator`. Additional roles, role editing, and permission-assignment controls are deferred.
- Admin tasks will be performed through a web-based interface that collects the relevant information and saves configuration files.
- The initial Admin interface runs locally, bound to the loopback interface.
- HOP configuration uses YAML in `config/` beside the source; no database.
- Generated Houdini Packages use JSON. Their publication destinations are configured separately.

The required Admin abilities are:

| Admin task | Information or action |
| --- | --- |
| Add, edit, and archive users | Manage user records; deletion archives rather than removes records |
| Add, edit, and archive projects | Manage name, code, type, root directory, and layout; codes are unique and permanent |
| Define project type | Select `film` or `episodic` |
| Customize project directory structure | Start from a template and customize the project layout |
| Change user permissions (deferred) | Introduce broader roles and permission management in a later version |
| Create and edit Houdini Packages (deferred) | Future Admin functionality; not required for Phase 1 or Phase 2 |

Use `Administrator` as the initial role name. The local configuration tool does not yet authenticate users or enforce a multi-role permission model. Future named actions and project-scoped assignments can be designed when role management resumes; do not build role editors or individual permission exceptions now.

### Initial configuration scope and later authentication

The first milestone includes forms and persistence for user records, projects, project types, and customizable template-based directory layouts, using only Administrator. Houdini Packages and broader role/permission management are deferred. Editing a user record does not verify that user or establish a login session. Keep the initial interface a local, trusted configuration tool; do not present it as a secured multi-user service before the future authentication and authorization milestone. The earlier requirement to implement verified users in a future version remains in place.

### Identity and authorization boundaries

Keep verified identity separate from an operating-system username or `USER` environment variable. The verification method is unresolved: do not assume that email verification, local passwords, or an external identity service has already been selected. The future model should distinguish a user record, verification status, authenticated session/actor, and assigned roles.

Proposed models are `UserRecord`, `RoleDefinition`, `AuthenticatedActor`, and an authorization service that evaluates an action against the current configuration. Decide whether future roles are global, scoped to projects, or both when that deferred capability is designed; this does not block the initial schema. HOP abilities also differ from Unix mode/owner/group settings: granting a HOP role does not itself change filesystem permissions.

Enforce abilities in the administration/application service, not just by hiding web controls. The future CLI and any service-based integrations must use the same checks for protected operations. The initial Admin configuration tool and library do not claim to enforce verified-user access. When adding authorization, explicitly define the deployment boundary: code running with direct write access to configuration files or production storage can bypass application checks. Keep authoritative configuration writes under the administration service's control.

Directory creation remains required in the initial library. The future version will authorize creation operations through explicit abilities; which non-Admin roles may create assets, shots, or workspaces remains to be defined. Recheck authorization when applying a provisioning plan, since permissions may have changed since preview.

### Project types and directory layouts

Store project type explicitly as `film` or `episodic`; do not infer it from existing folder names. The type selects an appropriate base layout, with Admin-defined project structure and validated overrides. A film project must not acquire a mandatory episode layer simply because the legacy shell used `epd` for all shot navigation.

The initial project form contains exactly these business fields: name, code, type (`film` or `episodic`), root directory, and layout. Validate code uniqueness across active and archived projects; a code cannot be edited after creation or reused after archival.

Administrators start from a template and can customize the resulting project layout. Preserve the template origin/revision and isolate project customizations so editing one project does not change other projects or the original template. Template-update propagation is not automatic. Creating a layout from a blank canvas is outside the initial workflow.

The approved Film and Episodic template hierarchies are specified in “Approved initial configuration” below. Both profiles must support the same resolution and provisioning interfaces. The Admin editor should collect directory names/templates, hierarchy, naming/padding rules, workspace/task conventions, and applicable creation metadata. Environment export mappings remain explicit, as established in the shared layout design.

Saving a project definition records configuration. Creating its directories applies a separate provisioning plan based on that definition. Editing a layout or changing project type must show its effect on existing contexts; it must not silently move or delete existing production files. Deleting a user or project means archiving its record. Retain its identity, history, and references; omit archived records from normal active selections and expose their archive status for inspection. Archived projects retain their permanent codes and cannot be selected for new provisioning operations. Never delete production directories as part of archival. Store archive state in YAML; hard deletion is outside Phase 1. Restoration controls can be specified later.

### File-based configuration proposal

The configuration location and formats are decided: repository-root `config/` beside `src/`, YAML for HOP configuration, and JSON for generated Houdini Packages. The record schemas and file partitioning below remain proposed. Resolve the configuration location from the application/source location rather than the shell working directory.

```text
config/
    site.yaml
    users.yaml
    projects/
        <project-id>.yaml
    layouts/
        <layout-id>.yaml
```

Use stable IDs for references so editing a display name does not break relationships. Each document should include a schema version and revision. Initial user records use the approved username, display name, optional email/system username, fixed Administrator designation, and automatic lifecycle metadata defined below. Verification metadata and broader role records are deferred. Project records contain type, root, and layout references. Layout records describe the directory tree and related rules. Deferred role and Houdini Package records can extend this structure later; do not create those editors or stores as Phase 1 prerequisites. This is a conceptual schema, not a set of files to create now.

YAML stores nested layout data directly. Use a data-only loader, schema validation, and an intentionally small subset: no executable tags, no ambiguous duplicate keys, and clearly defined scalar types. Validate cross-file references as well as individual documents. Do not store plaintext credentials or session secrets in these general configuration files; credential/session handling depends on the chosen verification method.

Put persistence behind a `ConfigRepository` interface so the library and web service share validation and the serialization format can change without rewriting domain logic. Propose a single authoritative writer initially. Use revision checks to reject stale edits, atomic replacement for individual files, and a defined commit/recovery approach for changes spanning users, projects, and layouts. Atomic replacement of one file does not make a multi-file edit transactional. Maintain recoverable prior revisions and an attributable change history in files, consistent with the no-database requirement.

A corrupt configuration or invalid cross-reference must produce a useful error and must not grant permissions. Define backup/restore, last-valid-snapshot behavior, and recovery from interrupted writes before web deployment.

### Admin web workflow

1. Open the local configuration interface in the initial milestone. In the future verified-user version, authenticate the actor and authorize the requested Admin action.
2. Present a form populated from the current configuration revision.
3. Collect changes and validate fields, permanent/unique project codes, references, template customizations, and archive state. Add effective-permission checks with the future role system.
4. Show the resulting user/project/layout changes and a structural directory preview. In the directory-creation milestone, add a filesystem provisioning preview.
5. Save validated configuration through the repository with conflict detection.
6. Report completion or actionable errors. Once directory creation is implemented in the second milestone, apply it only as an explicit operation and report its result separately.

Use the same application service for all Admin mutations. The web layer should not write YAML directly or duplicate resolver/provisioner rules. Define first-Admin setup, account deletion/session revocation, and protection against accidentally removing the last usable Admin as part of the future identity design.

## Approved initial configuration

The following templates, template fields, and user fields are approved for the initial implementation. They are requirements for Phase 1 configuration and Phase 2 directory creation, not additional open design proposals. They draw on the two legacy READMEs while retaining the agreed exclusions and deferred features.

### Project templates: Film and Episodic

Supply two starting templates, **Film — Default** and **Episodic — Default**, sharing reusable asset, modeling-workspace, shot, and render definitions. Both use this project scaffold:

```text
<project-root>/
├── bin/
├── logs/
├── lib/
│   ├── anim/
│   └── stock/
├── objects/
├── ref/
├── edt/
├── misc/
├── luts/
├── rnd/
└── client/
    ├── ftp/
    └── promo/
```

The root is the project's configured root directory. The shot hierarchy differs by project type:

| Template | Shot path relative to project root | Example |
| --- | --- | --- |
| Film | `seq/{sequence}/{sequence}_{shot}` | `seq/001/001_010` |
| Episodic | `epd/{episode}/{sequence}_{shot}` | `epd/0100/001_010` |

The episodic template retains the documented legacy convention. The film template introduces a sequence directory without requiring an episode layer. Both templates use the same shot-content definition.

### Asset and workspace definitions

Use this asset path and workspace convention:

```text
objects/{asset_type}/{asset_code}_{asset_name}/
├── mdl/
└── mdl.{username}/        # Created when requested
```

Start with `chr`, `prp`, `set`, `loc`, `efx`, and `sdr`. Administrators can add custom asset types or the additional legacy types `pkt`, `cam`, `shf`, `lgt`, `cmp`, `fur`, and `gag`. The initial default asset code consists of the asset type and a five-digit number, such as `chr00100`.

Each modeling workspace uses this shared definition:

```text
hip/
otl/
scenes/master/
ref/
dgn/wip/
dgn/app/
textures/
rndr/
```

The shared workspace is `mdl`; user-specific workspaces use the approved HOP username. Neither listing a user nor saving their configuration creates a workspace automatically.

### Shot and render definitions

Each shot uses:

```text
hip/
otl/
scenes/
comp/
tests/
grabs/
vox/
boards/
edt/
trk/
build/{task}/             # Created when requested
rndr/
```

Both modeling workspaces and shots reuse this render subtree:

```text
rndr/
├── geo/
├── image/
├── shd/
├── rib/
├── irc/
└── submits/
    └── delivery/
```

Texture-format subdirectories from the legacy definition (`psd`, `dpt`, `tif`, `tx`, `iff`, `map`, and `jpg`) are configurable options under `textures`. Administrators can disable optional texture-format and legacy render folders through project customization. Task names are configurable choices for `build/{task}`; no fixed task vocabulary is mandated by these initial defaults.

Project creation creates the project scaffold. Concrete asset, episode, sequence, shot, task, and user-workspace directories are created when those entities are requested; template placeholders are never created as literal directory names. Saving configuration in Phase 1 performs none of these filesystem operations.

### Template configuration fields

| Field | Initial contract |
| --- | --- |
| Name | Display name, initially Film — Default or Episodic — Default |
| Project type | `film` or `episodic` |
| Directory structure | Editable hierarchy with reusable subtree references |
| Naming patterns | Asset, episode, sequence, shot, and workspace paths |
| Number padding | Asset number: 5; episode: 4; sequence: 3; shot: 3 |
| Asset types | Configurable asset categories, initially the six listed above |
| Task names | Configurable choices for `build/{task}` |
| Enabled directories | Include or exclude optional folders |

Generate template IDs and revisions automatically. Preserve the starting template's ID/revision and save project customizations independently. Changing a project's layout must not mutate the source template or another project. These template fields belong inside the selected/customized layout; the top-level project form remains name, code, type, root directory, and layout.

Filesystem ownership/group policies follow in Phase 2. The initial templates do not introduce studio-specific accounts, legacy environment scripts, or Houdini custom-path activation. Houdini Packages remain deferred and remain the exclusive eventual mechanism for Houdini custom paths.

### User configuration fields

| Field | Required? | Initial contract |
| --- | --- | --- |
| Username | Yes | Unique, stable identifier used in workspace paths such as `mdl.alex` |
| Display name | Yes | Human-readable name in the Administrator interface |
| Email | No | Contact information only; does not imply verification |
| System username | No | Explicit OS-account mapping when different from the HOP username |
| Role | Fixed | `Administrator`, displayed read-only |

Automatically maintain `id`, `status` (`active` or `archived`), `created_at`, `updated_at`, and `archived_at`. Archiving retains the user record and reserves its username so existing workspaces cannot be accidentally reassigned to another person. A display-name change does not change the stable username or workspace paths.

Keep workspace naming separate from filesystem ownership: the HOP username identifies the workspace; the optional system username supplies an explicit OS-account mapping if ownership handling needs it in Phase 2. Do not copy the legacy implicit account substitutions. Passwords, verification flows, editable roles, and individual permission overrides remain deferred.

## Incorporating `core_fs.py`

The added module is a second source of legacy behavior, not an existing implementation of the proposed resolver. Its nested `proj`, `rndr`, `shot`, `mdl`, and `obj` dictionaries describe directory creation, while its in-scope functions handle permissions, recursive creation, environment-command generation, text output, path-prefix checks, and symlinks. See [`core_fs_readme.md`](../legacy_reference/core_fs_readme.md) for the in-scope function reference and defects found through source inspection.

### Shared layout data, separate operations

Extract a validated layout representation that both discovery and required directory provisioning can consume. A proposed `DirectorySpec` should carry a directory name/template, children, and optional creation metadata; environment export rules remain explicit and separate. Store group names as fields rather than embedding them in `directory:group` strings. Use immutable definitions or isolated copies so the shared `rndr` and `mdl` dictionaries do not leak mutations between profiles.

The library must distinguish “this directory can be created” from “this directory exists and should be exported.” Do not replace HOP's explicit mapping with `createEnvs`: it exports absent paths, mishandles group annotations, and collides on repeated child names. Shared-workspace prefixes and precedence still need the environment planner.

Reconcile these source differences before treating either template as canonical:

| Difference | Design action |
| --- | --- |
| Legacy Houdini customization directories | Replace automatic discovery/export rules with explicit package-managed paths; directory names do not activate Houdini configuration |
| Thirteen template asset types versus six dedicated HOP type exports | Allow configurable types independently of exported variable names |
| No shot `build`/tasks in `core_fs.shot` | Add optional task layout rules rather than claiming the template already provides them |
| Additional LUT, boards, texture, and script folders | Preserve available layout data without automatically widening the legacy export contract |
| `rndr/submits/delivery` is created by the template | Keep existence-based export policy for trees that were not provisioned by this library |

### Function migration map

| Legacy function | Proposed treatment |
| --- | --- |
| `changePermissions` | Explicit `PermissionPolicy` with separate file/directory modes and optional owner/group changes; no implicit `root` → `bob` substitution |
| `makeDir`, `createDirs` | `plan_directories` plus an explicit provisioning executor; distinguish existing directory, file conflict, and symlink |
| `createEnvs` | Replace with structured `EnvironmentDelta` and tested shell rendering; no generic shell-string concatenation |
| `saveList` | Explicit text writer with encoding, context-managed/atomic writing where appropriate, and an overwrite policy; fix the buffering-versus-mode confusion |
| `checkFullPath` | Path-aware existing-prefix helper only if a caller needs it; fix absolute paths and define whether files are valid prefixes |
| `createLink` | Explicit symlink operation with source/destination and relative-target semantics; remove the incorrect same-drive rule |

Keep POSIX account lookup in the permission adapter so read-only resolution does not depend on `grp`, `pwd`, or studio accounts. Initial provisioning inherits filesystem ownership and permissions without explicit chmod/chown operations. Preserve existing directory permissions. Configurable ownership/group policies are deferred beyond the initial Phase 2 implementation.

### Approved Phase 2 creation decisions

Approved September 25, 2026. These decisions govern the initial directory-creation implementation and supersede earlier open questions about storage, identifiers, and permissions.

| Area | Approved behavior |
| --- | --- |
| Storage | Support local disks and mounted/network storage. Reject symlinks that lead outside the configured project root. Check containment during preview and again during application. |
| Ownership and permissions | Inherit normal filesystem ownership/group and permission behavior initially, including the process umask and filesystem inheritance. Do not explicitly change ownership or permissions of new or existing directories. Custom permission policies are deferred. |
| Asset numbering | Administrators enter an asset number; HOP does not allocate numbers automatically. Construct the asset code from its configured type and padded number. |
| Episode/sequence/shot identifiers | Use numeric identifiers with approved padding: episode 4, sequence 3, shot 3; asset number 5. Project-configured padding overrides apply. Do not silently truncate oversized values. |
| Creation dependencies | Require the project scaffold before creating production entities. Include missing episode/sequence parents in the requested creation preview. New assets receive their shared `mdl` workspace (or configured shared-workspace name). |
| User workspaces | Require an active HOP user. Use the user's stable HOP username for the workspace name; an OS mapping does not imply an ownership change. |
| Tasks | Restrict task creation to the project's configured task list. An empty list allows no task creation until task names are configured. |
| Failures and retry | Stop at the first execution failure, retain successfully created directories, and report created, skipped, failed, and unattempted paths. A retry skips existing valid directories and fills in what remains. |

Preview remains read-only. Known file/path conflicts prevent application; runtime failures can still occur after preview. Revalidate project/user active status, configuration revision, path containment, and existing path types before application. Archiving a project excludes it from new provisioning. Existing files are preserved and are never replaced with directories.

The user-workspace directory structure reuses the approved modeling-workspace template; task directories use the configured `build/{task}` pattern. No package authoring, identity verification, role-management expansion, or production navigation resolver is required to begin this phase.

### Required directory provisioning contract

Proposed models are `ProvisionPlan` (ordered directory/file/link operations and conflicts), a future `PermissionPolicy`, and `ProvisionReport` (created, skipped, failed, and unattempted operations). Planning reads the filesystem but does not write it. Applying a plan is an explicit API call, never a side effect of `resolve` or listing.

Validate child paths and group metadata; reject traversal outside the intended base according to the configured symlink policy. Default to preserving existing files and reporting conflicts instead of truncating or replacing them. Support repeat application without unnecessary changes, while rechecking state at execution time because a plan may become stale. A multi-operation apply can partially succeed; report that accurately rather than promising filesystem-wide rollback.

Directory creation is a required deliverable, alongside context resolution. Implement it immediately after the Admin configuration milestone, using saved project/layout definitions. Project, asset/workspace, and shot/task directory creation must be implemented and verified before moving on to the full context-resolution workflow. Preserve `core_fs.py` alongside `hop` as an unchanged reference.

### Houdini custom paths: packages only

**Houdini Packages are the only allowed mechanism for setting Houdini custom paths.** This applies to Admin configuration, generated files, directory provisioning, environment plans, shell adapters, and any retained legacy integration.

- Remove legacy version-variable inputs, version-suffixed directory discovery, and custom-directory environment exports from the new configuration schema and implementation.
- Do not set Houdini custom paths through shell commands, environment hooks, direct process-environment changes, or alternate Houdini environment files. There is no legacy fallback for this behavior.
- Houdini Package creation/editing remains planned Admin functionality but is deferred. Later scope includes validation, rendered preview, YAML source-definition persistence, and explicit JSON export/publication.
- Phase 1 has no package editor, and Phase 2 directory creation consumes project/layout definitions without requiring package records or publication services. Creating a content directory does not activate it in Houdini.
- When package work resumes, define destination/discovery policy and supported Houdini versions against official package documentation. Version-specific conditions belong in package configuration.
- Keep general project/asset/shot variables separate from Houdini path activation. Deferring Packages does not permit a shell/environment fallback.

Current acceptance: no legacy mechanism sets Houdini custom paths. Deferred acceptance: an Administrator can create/edit/save/reopen package definitions and explicitly publish valid JSON package artifacts. Package publication remains separate from production directory creation.

## Environment and shell integration

A child Python CLI cannot change the calling shell. Provide a small shell function or wrapper that invokes the CLI, checks success, and applies commands generated for that shell. Library clients consume the plan directly.

Proposed interfaces:

- `hop resolve ... --format json` for tooling and inspection.
- `hop shell ... --shell <supported-shell>` for a quoted environment/directory plan.
- A user-facing `hop` shell function that delegates to the executable under an unambiguous command name.

The approved shell priority is Bash, then zsh, then tcsh. Share resolution code, but implement and test quoting separately for every supported shell.

For shell output, stdout contains only the machine-consumable plan; diagnostics go to stderr. Emit no application commands for a failed resolution. Quote all paths and values, including whitespace, quotes, dollar signs, and newlines as supported by the chosen shell. The wrapper must check the child exit code before evaluating output.

Apply unsets, assignments, managed path updates, and the destination change in a documented order. Validation minimizes partial changes but cannot eliminate filesystem races or failures while a shell applies commands. Keep the list of supported atomicity guarantees narrow and testable.

For `PATH`, record entries inserted by HOP so the next hop can replace those entries without deleting unrelated user entries. An existing identical entry needs an explicit ownership rule. Repeated application of the same plan should not duplicate entries.

## Legacy environment files: the main unresolved integration issue

`project.env`, `asset.env`, `shot.env`, and `project.post.env` are executable C-shell programs. Parsing them as dotenv or translating them mechanically would change their meaning.

The non-Houdini portion of the legacy execution order is significant. Houdini path setup is excluded from hook compatibility and moves exclusively to packages:

```text
project discovery → project.env → target resolution
asset discovery → asset.env → project.post.env
shot discovery → shot.env → task selection → project.post.env
```

Project-only and episode-only paths end earlier. Hooks may change variables used by later stages, or even the working directory. Therefore, resolving everything first and sourcing all hooks afterward is not equivalent to the original.

Proposed approach:

1. Ship a hook-free resolver with declarative environment overrides as the predictable core.
2. Inventory representative real hook files and the original shell wrapper before promising migration compatibility.
3. Prefer migrating simple hook assignments to structured project/context configuration.
4. If required, implement a separate trusted legacy-hook adapter with documented supported effects and execution boundaries.

Two adapter strategies need a small prototype before choosing: staged execution in the caller shell, or execution in a C-shell subprocess with environment/cwd capture between stages. Subprocess capture cannot transfer aliases, functions, all shell-local state, or undo external side effects; stdout from hooks must also be isolated from captured data. An environment diff alone is not full compatibility.

Any retained hook adapter must exclude Houdini custom-path configuration. Hooks that configure those paths require migration to packages and must not be executed as a compatibility fallback. If that boundary cannot be enforced for a hook, leave that hook unsupported.

## Proposed package structure

```text
pyproject.toml
src/hop/
    __init__.py          # Small public API
    models.py
    config.py
    config_repository.py # Validated file persistence
    authorization.py    # Future verified-user/role version
    admin/              # First milestone: configuration UI and services
    errors.py
    discovery.py
    resolver.py
    environment.py
    layouts/
        legacy.py
    integrations/
        hooks.py        # Add when the hook contract is settled
        shells.py
        houdini_packages.py # Deferred; exclusive Houdini custom-path integration
    provisioning.py     # Required directory plans/application
    cli.py
tests/
    fixtures/
    test_admin.py
    test_config_repository.py
    test_provisioning.py
    test_project.py
    test_assets.py
    test_shots.py
    test_environment.py
    test_shells.py
```

Treat this structure as a starting point. Split modules when the implementation warrants it, and avoid one class per legacy branch solely for symmetry.

## Verification strategy

Use temporary directory trees, not a live `/proj`. Test observable contracts: chosen destination, identities, set/unset variables, warning/error types, candidate ordering, and absence of process mutation.

The initial behavior matrix should cover:

| Area | Cases |
| --- | --- |
| Project | Present/missing root; optional folders; bin path; no legacy Houdini version-variable dependency |
| Houdini Packages (deferred) | Admin create/edit/save/reopen; rendered preview; invalid fields; stale edits; explicit export/publication; conflicts; no custom-path exports in environment/shell/hook output |
| Assets | Single/no/multiple matches; other type codes; missing underscore; non-directory match |
| Workspaces | Explicit, user, shared; fallback warnings; no usable workspace; shared exports alongside user exports |
| Identifiers | Numeric widths; suffixes; long values; invalid characters; raw-versus-padded precedence |
| Episodes | Configured padding only; reject overflow; episode-only success |
| Shots | Configured numeric padding; exact sequence selection; numeric shot listing; no automatic shot selection; no matches |
| Tasks | Separate allowed asset/shot tasks; TASK_ID/TASK_DIR and HIP/SCENES overrides; unknown/missing-task errors; asset tasks resolve without mdl |
| Exports | Optional directories; delivery existence; REF/WIP/APP/COMP precedence |
| Transitions | Asset → shot → project; stale values removed; unrelated environment preserved; idempotent PATH |
| Process state | Resolver leaves cwd and `os.environ` unchanged, including on failure |
| CLI/shell | Statuses; stdout/stderr separation; hostile-looking literal values; actual shell application where available |
| Configuration | Different layout/root; film/episodic profiles; invalid rules; unresolved tokens; duplicate project policy if multiple roots are added |
| Admin configuration (first) | User/project create/edit/archive; Administrator only; fixed project fields; film/episodic template selection/customization; persistence; no production directory changes |
| Verified access (future) | Unverified/unauthorized actors rejected; role changes take effect; direct service calls enforce checks |
| Configuration persistence (first) | YAML save/reload; source-relative configuration location independent of cwd; schema/reference errors; stale revisions; concurrent edits; interrupted writes; backup recovery; no database dependency |
| Project lifecycle (first) | Code uniqueness across active/archived records; code immutability; archive retention; template isolation; production files preserved |
| Template migration | All five dictionaries; group annotations; shared subtrees; deterministic traversal; layout/export differences |
| Directory provisioning | Dry run performs no writes; repeat apply; file/directory conflicts; missing ancestors; permission failures; partial reports; containment and symlinks |
| Text output (if retained) | Exact rendered content; explicit overwrite policy; file mode distinct from buffering |
| Path/link helpers (if retained) | Absolute/relative/empty paths; file prefixes; dangling links; existing destinations; relative targets from destination parent |

Phase 6 compares selected legacy source behavior with approved contracts and tests the current implementation in temporary trees; it does not claim runtime equivalence with the original script. Any future exact runtime comparison must characterize selected legacy cases in an isolated environment with a compatible C shell and utilities. The hard-coded `/proj` means these tests need a disposable filesystem/container or a clearly identified test-only copy with a substituted root. Do not alter the reference script or create production directories just to run comparisons. Capture environment, working directory, stdout/stderr, and exit status; allowlist intentional differences.

For `core_fs.py`, do not import the Python 2 module into the new runtime or execute its ownership changes as part of documentation checks. Extract data statically or migrate it explicitly; test future writes in temporary trees and use a fake permission adapter for studio account/privilege cases. Run actual permission integration checks only in a suitable disposable environment.

Executable hooks need separate integration fixtures and a clearly stated trust boundary. Full source characterization is a later implementation activity, not a claim made by the current documentation.

## Delivery phases and acceptance criteria

The implementation order is **web Admin configuration → directory creation → context resolution → shell integration and migration**. Verified-user access remains a separate future-version milestone. Shared schemas and service interfaces support that addition without delaying the configuration editor.

### Phase 0 — Configuration decisions and existing inventory

- [x] Document both legacy sources and their differences.
- [x] Confirm directory creation as a required HOP capability.
- [x] Record Admin abilities, film/episodic types, and file-only persistence.
- [x] Prioritize web Admin configuration first and directory creation second.
- [x] Select YAML for HOP configuration and JSON for generated Houdini Packages.
- [x] Place configuration in repository-root `config/` beside the source.
- [x] Run the initial Admin interface locally on loopback.
- [x] Implement schema version 1 with one atomic YAML snapshot and embedded project layouts.
- [x] Fix project fields: name, unique permanent code, type, root directory, and layout.
- [x] Start layouts from customizable templates.
- [x] Start with Administrator only; defer broader role management.
- [x] Archive users/projects on deletion.
- [x] Defer Houdini Package authoring.
- [x] Approve Film and Episodic templates, reusable asset/workspace/shot/render definitions, and template customization fields.
- [x] Approve username/display name, optional email/system username, fixed Administrator role, and automatic archive metadata.
- [x] Require Houdini Packages exclusively for Houdini custom paths.
- [ ] Define package fields/publication policy when deferred Package work resumes.
- [ ] Specify future role-assignment semantics when deferred role work resumes.
- [x] Select Python 3.9+, Flask/Jinja, and PyYAML for the local app.

Acceptance: enough schema and workflow detail is settled to implement configuration forms. Shell compatibility and executable hook decisions do not block this milestone.

### Phase 1 — Web-based Admin configuration (implemented)

- [x] Create packaging, configuration models, shared validation, and the file-backed `ConfigRepository`.
- [x] Implement the approved user form: required username/display name, optional email/system username, and read-only Administrator designation. Maintain automatic identity/timestamp/archive metadata and reserve archived usernames.
- [x] Implement project add/edit/archive forms with name, code, type (`film` or `episodic`), root directory, and layout. Enforce unique permanent codes, including archived records.
- [x] Supply the approved Film and Episodic templates and shared asset/workspace/shot/render definitions. Implement the approved template fields, selection, project-specific customization, structural preview, and validation; retain template origin and isolate customizations.
- [x] Defer Houdini Package and role/permission editors. Keep legacy Houdini custom-path controls excluded.
- [x] Persist configuration using stable IDs, schema versions, revision checks, and recoverable writes; use no database.
- [x] Handle invalid input, broken references, stale edits, and archival without touching production directories.
- [x] Build the UI on application services that can later enforce verified-user permissions.
- [x] Add focused persistence/service tests and browser-level checks of the main form workflows.

Acceptance: the local Administrator interface creates, edits, archives, and reloads users/projects from YAML. Projects expose only the agreed business fields; codes stay unique and immutable across active and archived records. Every project layout starts from an approved Film or Episodic template and can be customized independently, with the approved naming/padding defaults. User forms and generated lifecycle metadata match the approved schema; archived usernames remain reserved. Saved project/layout definitions feed Phase 2 without manual rewriting. No verified-user sessions, broader role editors, Houdini Package tools, or production directory mutations are required for this milestone.

First vertical slice: create a project with a unique permanent code, choose film or episodic and a starting template, customize the layout, set its root, save, restart, and reopen/edit it. Complete user-record management and user/project archival before moving to Phase 2.

### Phase 2 — Required directory creation (implemented)

- [x] Consume the project/layout definitions saved by the Admin interface.
- [x] Use the approved shared templates and inheritance-only permissions; do not carry over studio-specific ownership/group assignments.
- [x] Implement `ProvisionPlan`, an explicit executor, and `ProvisionReport` with conflict and partial-failure handling.
- [x] Support project, asset/shared/user workspace, episode, shot, and configured task directory creation.
- [x] Inherit normal filesystem permissions and ownership; preserve existing permissions and defer custom permission policies.
- [x] Add preview/apply actions to the Admin interface and expose the same operations through a Python API and CLI.
- [x] Consume saved project/layout definitions directly; reject new provisioning for archived projects. Package authoring/publication is deferred and does not block directory creation.
- [x] Enforce the approved storage/symlink, numeric identifier, scaffold dependency, active-user, and configured-task rules.
- [x] Preserve existing files, support repeat application, and recheck stale plans before applying them.
- [x] Stop at the first runtime failure and report created/skipped/failed/unattempted paths; retain completed work for retry.
- [x] Verify film/episodic layouts, temporary-tree behavior, and intended changes from the legacy directory helpers.

Acceptance: an Admin-configured project can be previewed and explicitly created using its saved layout. Planning performs no writes; repeated creation is idempotent; existing-file conflicts and partial failures are reported. Verify local/mounted storage handling, escaping-symlink rejection, inherited permissions, numeric padding, scaffold dependencies, active-user checks, task-list enforcement, and retry after partial failure. Configuration saves remain separate from filesystem application. A completed navigation resolver is not required for this phase.

### Phase 3 — Project and asset context resolution

#### Approved initial scope

The following decisions are approved for Phase 3:

| Area | Approved behavior |
| --- | --- |
| Project eligibility | Resolve active registered projects only, using the existing configuration repository and saved layout definitions. Archived projects and unregistered directories are outside the initial scope. |
| Caller username | An explicit active HOP username takes priority; otherwise use a unique active HOP user whose `system_username` matches the operating-system account. User selection is not authentication. Without a unique active mapping, no user workspace is selected automatically and the existing shared-workspace fallback applies. |
| Workspace scope | Support configured shared and user workspaces only. User workspaces must belong to active HOP users. Arbitrary or nested workspace overrides are deferred. Preserve explicit → user → shared fallback and structured fallback diagnostics. |
| Export configuration | Provide default environment mappings and an Admin editor for variable name, relative directory, and context. Export existing enabled directories only, preserving documented selected/shared workspace precedence. Store mappings in HOP's YAML configuration. Houdini custom-path activation remains deferred with Packages, which remain its exclusive mechanism. |
| Incomplete structures | Require the resolved destination to exist. Return diagnostics for missing configured directories and omit their exports. Resolution does not require a complete project scaffold and never creates missing directories. |

The existing numeric identifier/padding and escaping-symlink rules continue to apply. Resolution must not change the caller's working directory or environment. Episode, shot, and task resolution remains Phase 4; shell integration, authentication, expanded roles, and Houdini Packages do not block Phase 3.

#### Implementation work

- [x] Resolve existing or newly created active registered projects using the same configuration repository and layout definitions.
- [x] Build project identity, optional directory exports, and environment deltas without changing process state.
- [x] Implement asset lookup, suggestions, ambiguity handling, and explicit → user → shared workspace fallback.
- [x] Implement active-user selection and configured-workspace restrictions from the approved scope above.
- [x] Add default export mappings and the Admin mapping editor, with validation and YAML persistence.
- [x] Add selected/shared workspace exports, validated legacy shorthand, and a JSON CLI.
- [x] Report incomplete directory structures without provisioning or exporting missing/disabled directories.
- [x] Verify that contexts provisioned in Phase 2 resolve consistently under the same layout revision.

Acceptance: Python callers and the CLI can inspect active registered project/asset contexts without changing cwd, environment, or filesystem contents. Workspace fallback, active-user selection, containment, and export precedence pass the behavior matrix. Missing projects/assets or unusable destinations produce structured errors; missing configured directories produce diagnostics with no exports for those paths. Admin-edited mappings survive save/reopen and are used by the resolver. Existing Phase 1/2 configurations remain usable with default mappings.

### Phase 4 — Episode, sequence, shot, and task resolution

#### Approved initial scope

| Area | Approved behavior |
| --- | --- |
| Identifiers | Use each project’s configured padding only. Accept numeric identifiers, pad short input, and reject overflow. Do not search legacy alternate widths. |
| Sequence requests | Return the sequence context and available shots, sorted numerically. Never select a shot automatically. Follow the saved layout, including episodic layouts where sequences share the episode directory. |
| Task scope | Resolve both asset tasks and shot tasks against their separate allowed lists and configured patterns. Asset tasks live directly beneath the asset by default; shot tasks retain their shot-relative `build/{task}` default. Unknown or missing tasks produce structured errors without fallback. |
| Task exports | Both task types set `TASK_ID` and `TASK_DIR`, and redirect `HIP_DIR` and `SCENES_DIR` to the task directory. Retain the parent asset/shot identity and other applicable exports. |
| Asset-task dependencies | Require only the existing asset and task directories, not a modeling workspace or complete scaffold. Include shared-workspace exports when available; absence of `mdl` does not prevent resolution. |
| Admin mappings | Add episode, sequence, shot, asset-task, and shot-task contexts to the export editor, with appropriate defaults and explicit, documented override precedence. Preserve the required task overrides above. |

Continue the approved active-project, numeric-identifier, containment, and existing/enabled-directory rules. Resolution stays read-only and never changes cwd or process environment. Missing optional directories produce diagnostics and omitted exports. Shell integration, hooks, authentication, expanded roles, and Houdini Packages remain outside this phase.

#### Implementation work

- [x] Implement episode/sequence/shot discovery and resolution using configured padding and film/episodic patterns.
- [x] Return exact sequence contexts with numerically sorted shot listings; require explicit shot selection.
- [x] Resolve both allowed task scopes and report unknown/missing-task errors without fallback.
- [x] Resolve asset tasks independently of modeling workspace availability, retaining available shared exports.
- [x] Extend Admin mapping contexts/defaults and implement documented parent-to-task export precedence.
- [x] Set task identity/destination exports and override HIP/SCENES while preserving applicable parent exports.
- [x] Test cross-context environment cleanup, incomplete directory structures, configured layouts, and read-only behavior.

Acceptance: Python and JSON CLI results follow saved layouts and configured padding, never select a shot implicitly, and list shots numerically. Both task scopes enforce their respective allowed lists and existing destinations. Asset tasks resolve without `mdl`; shared exports remain available when present. Task identity and HIP/SCENES overrides are correct, new Admin mappings save/reopen, and context changes clear stale owned variables without altering unrelated state.

### Phase 5 — Shell and declarative environment integration

#### Approved initial scope

| Area | Approved behavior |
| --- | --- |
| Shell priority | Implement and verify Bash first, then zsh, then tcsh. Share resolution/environment logic; use shell-specific adapters and quoting. |
| Interactive command | `hop demo --sequence 2 --shot 10` resolves and applies a context. Also support `hop demo -seq 2 -sht 10` and `hop demo 2 10`. Keep explicit read-only resolution and discovery commands. |
| Project PATH | Prepend the enabled, existing project bin directory. Track entries inserted by HOP, remove those on project switches, preserve pre-existing entries, and never introduce duplicates. |
| Environment ownership | Remember original variable values, including whether a variable was originally unset. Restore them when HOP stops managing that variable. `hop leave` restores the pre-HOP environment and HOP-owned PATH changes while keeping the current directory. |
| Literal settings | Add an Admin editor for literal variable/value pairs scoped by context. More specific contexts override parent settings. No executable expressions or variable expansion initially. Reserve HOP identity variables, shell controls, PATH, and Houdini configuration variables. |
| Legacy hooks | Defer execution of `project.env`, `asset.env`, `shot.env`, and `project.post.env`. Migrate any needed assignments explicitly into declarative configuration. |
| Installation | Provide scripts that can be sourced for one terminal session and documented startup-file instructions, including `.zshrc` for zsh and the appropriate Bash/tcsh files. Never edit shell startup files automatically. |

Command parsing must preserve existing asset shorthand. Two numeric positional arguments mean sequence and shot; an asset-type name followed by a number retains its asset meaning. Episodic requests still require an explicit episode under the existing resolver rules, for example `hop demo 2 10 --episode 1`; no episode inference is introduced by the new shorthand. Reject conflicting duplicate selectors and malformed identifiers rather than guessing.

Keep literal settings separate from directory exports and preserve required identity/task overrides. “Literal” means values are transferred verbatim, never evaluated as shell code or interpolated. Houdini custom-path activation remains exclusively deferred to Packages.

#### Implementation work

- [x] Build and verify Bash, zsh, and tcsh adapters in the approved priority order.
- [x] Add an interactive wrapper with long, abbreviated, and numeric positional sequence/shot arguments while preserving read-only commands and asset shorthand.
- [x] Track HOP-owned environment/PATH changes across context switches and implement `hop leave` with original-value restoration.
- [x] Add validated context-scoped literal settings to YAML, the Admin editor, and the environment planner.
- [x] Test shell-specific quoting, literal values, duplicate-free PATH management, restoration of unset/empty values, repeated hops, context switches, and leave behavior.
- [x] Keep diagnostics separate from generated shell commands and emit no application commands for failed resolution.
- [x] Document session-only sourcing and optional startup-file setup for each supported shell without modifying those files automatically.

Acceptance: all three shells apply successful contexts using equivalent supported command forms. Failed resolution leaves the caller unchanged. Switching contexts restores values HOP no longer owns and replaces only HOP-inserted PATH entries. `hop leave` restores the original managed environment without changing cwd. Literal settings save/reopen through Admin and retain their exact values in the shell; hooks are never executed and Houdini custom paths are not activated.

### Phase 6 — Compatibility and migration

Approved scope:

| Area | Approved initial behavior |
| --- | --- |
| Compatibility | Preserve the approved workflows and environment variables, and document intentional differences from the legacy implementation. Exact legacy messages, exit statuses, and hook side effects are not a compatibility target. |
| Existing projects | Document registration of existing directories and provide a read-only compatibility check that reports layout mismatches. Automatic moving, renaming, and restructuring remain deferred. |
| Acceptance projects | Use temporary film and episodic projects covering the complete Admin → directory creation → navigation workflow. No existing production layout needs to be represented. |
| Verification platform | Verify standalone use on macOS first. Explicitly document other platforms, Python versions not exercised, and DCC-hosted environments as unverified. |
| Windows / WSL requirement | HOP requires a POSIX filesystem (absolute `/...` project roots, `PurePosixPath` validation, symlinks, bash/zsh/tcsh integration). Windows users must run HOP inside WSL; native Windows is a supported runtime only for the credentials/admin service layer, not for full test-suite or shell validation. |
| Mounted storage | Defer real network-share verification; it is not a Phase 6 completion requirement. Retain the existing mounted-storage support and containment requirements. |
| Installation | Retain a source checkout plus virtual environment, with YAML configuration beside the source. Publish complete installation, migration, and recovery instructions. No installable distribution is required. |

- [x] Complete selected legacy comparisons and record intentional changes.
- [x] Add the read-only existing-project compatibility check and document registration and mismatch handling.
- [x] Verify the complete configuration → creation → resolution/navigation workflow using temporary film and episodic projects on macOS.
- [x] Publish source-checkout installation, Admin configuration, creation API/CLI, shell setup, migration, and recovery guidance.
- [x] Confirm that legacy `/proj` assumptions do not leak into configurable workflows.
- [x] Record verification evidence and explicitly identify unverified environments and deferred network-share testing.

Acceptance: a user can define a project in the Admin interface, create its directories, and resolve/navigate its contexts through the same configuration. Existing directories can be registered using the documented process and checked for layout mismatches without modifying their contents. Approved workflows and environment variables are preserved, with intentional legacy differences documented. Installation, migration, and recovery instructions cover the source-checkout workflow. Both original source files remain reference inputs. Authentication, additional roles, Houdini Packages, and executable legacy hooks remain deferred.

### Future version — Verified users and role enforcement

This milestone extends the existing Admin interface; it does not postpone its configuration functionality. Its exact timing beyond the initial Admin and directory-creation work remains open.

- [x] Select user verification/authentication and first-Admin setup.
- [x] Add authenticated actors, sessions, and role-based checks to shared application services.
- [x] Enforce required Admin abilities consistently across web requests and other protected entry points.
- [x] Define session revocation, role changes, and last-Admin handling.
- [x] Authorize directory creation at application time as well as preview time.
- [x] Keep user/role/project configuration file-backed, with no database dependency.

Acceptance: a verified Admin can perform the previously implemented configuration tasks; unauthorized requests cannot. Permission changes and account archival affect access as defined. The existing configuration editor and provisioner use the same services with authorization enabled.

Local-password verification with first-run Admin setup is implemented (roles beyond the Administrator remain deferred); see [the verification report](../reports/verified_user_verification.md).

## Decisions to revisit

1. Which additional Python versions, platforms, and DCC hosts should receive verification after the initial standalone macOS scope?
2. Any additional shells beyond the approved Bash → zsh → tcsh priority are future scope.
3. Any future requirement for exact legacy messages, exit statuses, or hook side effects needs separate scope approval; Phase 6 preserves approved workflows and environment variables.
4. If later legacy compatibility requires alphanumeric identifiers, which forms should be added beyond Phase 2's approved numeric identifiers?
5. Any future automatic shot-selection feature requires separate approval; Phase 4 lists shots numerically and requires explicit selection.
6. Should a later version support multiple roots per project? Initial Phase 2 supports local or mounted roots and rejects escaping symlinks.
7. Should a later version add arbitrary/nested asset workspaces? Phase 3 is limited to configured shared workspaces and configured user workspaces belonging to active HOP users.
8. Which hook files can migrate to declarative configuration, and which require executable integration?
9. Which validation rules should constrain custom identifiers and task names beyond the approved naming/padding defaults?
10. Which optional ownership/group policies might be needed after the inheritance-only initial implementation? Existing permissions remain preserved.
11. Where should HOP publish/discover Houdini Packages for the supported Houdini versions? Asset- and shot-task locations are already approved.
12. How should schema revisions and multi-file YAML updates be committed?
13. How are users verified/authenticated, and how is the first Admin established?
14. Which other roles exist, are assignments project-scoped, and are individual permission overrides needed?

Phase 6 is implemented; see [the verification report](../reports/phase6-verification.md) and [migration guide](../migration_readme.md). Real network-share verification is deferred and should be completed before deployment on that storage. Deferred roles and Houdini Packages remain outside Phase 6 prerequisites.

## Task-scope update — September 25, 2026

Asset tasks and shot tasks now have independent allowed lists (`asset_tasks`, `shot_tasks`) in project layouts. The Admin editor and provisioning form expose both scopes; the provisioner validates against the corresponding list. Existing `tasks` lists remain shot-only for backward compatibility. New templates start with empty lists.

Approved asset-task placement is directly beneath the asset: `<asset>/{task}`, for example `objects/chr/chr00001_funny_bunny/model`. The `asset_task` pattern defaults to `{task}`. Shot tasks retain their existing shot-relative `task` pattern. Both require their respective entity to exist and start with an empty task directory. The CLI exposes `asset_task` and `shot_task`, retaining `task` as a shot-task alias. Phase 4 task resolution must use these separate scopes.
