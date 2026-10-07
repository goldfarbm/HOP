# Production hardening verification — October 7, 2026

Verified the two items the deployment milestone deferred: the `system_username` OS-account mapping (save-time uniqueness, documented rules, and the never-drilled happy path) and the upgrade/rollout path over an existing configuration (schema-compatibility tests plus a live forward-migration drill). Steps 1–2 are code/tests (committed); step 3 is live drills under WSL (no repository changes); steps 4–5 are the documentation set and this report. Windows-native remains unsupported; every drill ran under WSL.

## Approved decisions

| # | Decision |
|---|---|
| 1 | Save-time uniqueness: saving a second *active* user with an already-mapped non-empty `system_username` is a hard error naming the conflicting user (active-only; archiving releases the mapping; empty unconstrained) |
| 2 | No OS-account existence check; the documented rule is that the mapping must equal the OS login name on the machine where `hop` runs |
| 3 | Matching stays case-sensitive (POSIX semantics), documented as such |
| 4 | Scope: mapping = identity/workspace selection only; no `chown`/ownership/group policy (deferral stands) |
| 5 | Upgrade/rollout shape: documented procedure + schema-compatibility tests (v1→current, v2→current, future-version rejection) + one live forward-migration drill; no new CLI command |
| 6 | Downgrade: restore-from-backup is the only documented path (older builds reject newer schemas; the rejection is tested) |
| 7 | Interpreters: stay within declared 3.9+; no new Python verification beyond the WSL drill and existing macOS evidence |
| 8 | One milestone report with two workstream sections (this file) |
| 9 | Workflow: plan first; per-step work with a report to the owner and an explicit GO before the next step |

## Step 1 — save-time uniqueness (commit `e4faedc`)

- `AdminService.save()` in `src/hop/config_repository.py`: for a `users` save carrying a non-empty `system_username`, reject the save if another **active** user already holds that value — checked under the repository lock, in the same layer as username reservation. Error: `System username is already mapped to active user '<holder>'; unmap it there first or choose another account.`
- Semantics verified: re-saving a user to its own existing value is allowed; archiving the holder releases the mapping so another active user can claim it; empty values stay unconstrained (any number of unmapped users save fine).
- Layering: the rule is in the service `save` path, not in `validate_state` — a legacy configuration that already carries a duplicate mapping still loads and keeps its runtime fallback (`user_mapping_ambiguous`); only the *creation* of new ambiguity through the Admin UI is blocked.
- `admin/templates/user.html`: one line of help under **System username** (OS login on the machine where `hop` runs; unique across active users; case-sensitive).
- Tests: new test in `tests/test_admin.py` (second active user with the same mapping → `ValidationError` naming the holder; self-resave allowed; archive-releases; empty OK). `tests/test_resolution.py` re-pointed: its ambiguous pair is now created with a direct state edit under the repository lock — the same offline-edit seam the recovery procedure uses — since the save path no longer creates ambiguity; it still asserts the shared-workspace fallback plus the `user_mapping_ambiguous` diagnostic.
- Suite: **196 passed** (195 baseline + 1 new).

## Step 2 — upgrade/rollout compatibility tests (commit `d443fe9`)

New `tests/test_upgrade.py` (5 tests) proving "old file, new code":

1. **v1 loads and works** — hand-built v1 state (shell-only user, no credentials/roles/members) passes `validate_state` + `ConfigRepository.read()`; resolution with explicit `--username` works; web sign-in stays closed for the credential-less account.
2. **v2 loads and works** — a v2 credential-bearing user authenticates (`verify_login`), and resolution by mapped `system_username` selects the user workspace (the happy path); matching is case-sensitive (`OSLogin` → `user_mapping_missing`).
3. **Forward bump** — v1 → `set_password` → v2 → membership → v3, each transition landing exactly.
4. **Future-version rejection** — `schema_version: 4` → `ValidationError` (`Unsupported configuration schema version`); the file is left in place for backup-restore (decision #6 downgrade guard).
5. **First-save history** — the first save over a legacy file snapshots the prior state to `history/revision-000000.yaml` before the new state lands.

Suite: **201 passed** (195 baseline + 6 new across Steps 1–2).

## Step 3 — live drills (WSL, scratch configuration `~/hop_nav_drill`)

Executed in this WSL session against a scratch configuration; no repository code changed.

**3a — mapping happy path** (never drilled before; deployment decision #8).

- A unique active mapping selects **that user's workspace** — the resolution destination lands under the user's workspace with no mapping diagnostic.
- An unmapped caller (OS login matching no active mapping) degrades to the **shared workspace** with the documented diagnostic `No unique active OS-account mapping; shared workspace fallback is available.`
- Saving a second active user with the same mapping through the Admin flow is **rejected with the Step 1 error** naming the holder.

**3b — forward-migration drill** (decisions #5/#6).

- Start: v1 scratch state (shell-only Administrator `shell` with `system_username: oslogin`; project `demo` provisioned with asset `chr/1/hero` and its user workspace); `--username shell` navigation verified.
- `set_password` → **v2**; web sign-in verified against the new credential.
- Membership assignment → **v3**; `hop check demo` clean and one navigation in bash, zsh, and the full tcsh at the final stage.
- Suite green at each boundary; final **201 passed in 53.00s** in the persistent venv `~/venvs/hop`.

**3c — tcsh.** The C-family navigation path was verified under a full tcsh — `/usr/bin/tcsh`, tcsh 6.24.13 (Astron, 2024-06-12): `hop init tcsh`, ENTER, and LEAVE all green, exit 0. **Self-decided, flagged:** the `bsd-csh` binary also present in the environment cannot drive the wrapper (its `source` takes a single argument and cannot feed `driver.tcsh` the Python path and `\!*`); the full tcsh was present on the drill host and is the C-shell this milestone uses.

## Step 4 — documentation

- `admin_readme.md`: new **OS-account mapping** section (purpose; active-only uniqueness rule with the Step 1 error; case-sensitivity; no-existence-check rationale, decision #2; runtime fallback and diagnostics for legacy ambiguity; workspace-selection-only scope, decision #4) and **Upgrading HOP** section (backup first → stop → source → dependencies → start/verify → record; downgrade = restore-from-backup, decision #6).
- `admin_how_to.md`: set/clear/reassign `system_username` steps, and the end-to-end upgrade procedure (machine task) with the downgrade note.
- `user_how_to.md`: short "your OS-account mapping (set by your Admin)" section — the Admin sets it; a unique match selects the user's workspace; otherwise the shared workspace with the documented diagnostic.
- `planning/planning.md`: "Production hardening milestone implementation decisions".
- `.gitignore`: stray artifact `1` added to the ignored-artifacts block (ignored, not deleted — the repository's existing pattern).

## Step 5 — this report and final suite re-run

Final re-run in the persistent drill venv `~/venvs/hop` (editable install of this checkout): **201 passed in 53.00s**.

## Environment record

- Host: WSL2, Ubuntu 26.04.1 LTS, kernel 6.18.40.1-microsoft-standard-WSL2; account `goldfarb`.
- Python: 3.14.4 (persistent venv `~/venvs/hop`); pip 26.2.1.
- C-shell: `/usr/bin/tcsh` (tcsh 6.24.13, Astron, 2024-06-12); `bsd-csh` present but not used (see Step 3c).
- Suite: 195 baseline (deployment milestone); **201 passed** final (6 new across Steps 1–2).
- macOS: Python 3.9.6 on macOS 26.6.2 (Phase 6 evidence; documented, not re-run — this was a WSL-only session; decision #7).
- Dates: documentation is dated October 7, 2026 (owner-local; WSL clock reads UTC 2026-10-07).

## Out of scope

- `chown`/ownership/group policy (decision #4; the planning.md deferral stands).
- Multi-machine rollout and concurrent-Admin scenarios (deployment decisions #6/#7 stand).
- A new CLI command for upgrade/doctor (`hop doctor` not added; decision #5).
- New interpreter verification beyond the declared 3.9+ (decision #7).
- Windows-native runtime (WSL host only).
- `legacy_reference/` content: ignored, not committed.

## Self-decided items (flagged)

- Full tcsh (`/usr/bin/tcsh`, tcsh 6.24.13) was the C-shell for the drills; the `bsd-csh` binary in the environment is not a usable stand-in for the wrapper and was not used.
- The navigation drills reuse the v1 legacy drill configuration (shell-only user `shell`, `system_username: oslogin` — deliberately not the host login), so the fallback diagnostic `No unique active OS-account mapping; shared workspace fallback is available.` is exercised as expected behavior, not an error.
- `--config-dir` is a global CLI option (it precedes the subcommand); the `HOP_CONFIG_DIR` environment variable is honored through the shell wrapper / `shell_cli` path.
- macOS verification is documented, not re-run (WSL-only session; Phase 6 evidence carries over; decision #7).
