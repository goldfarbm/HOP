# Plan: Production hardening — OS-account mapping + upgrade/rollout

## Owner-approved decisions (October 6, 2026)

| # | Decision |
|---|---|
| 1 | **Save-time uniqueness:** saving a second *active* user with an already-mapped non-empty `system_username` is a **hard error** naming the conflicting user. (Uniqueness is among *active* users only; archiving releases the mapping. Empty values are unconstrained.) |
| 2 | **No OS-account existence check.** The server's account table says nothing about the client machine where `hop` runs. Documented rule instead: the mapping must match the OS login name on the machine where `hop` runs. |
| 3 | **Matching stays case-sensitive** (POSIX semantics) and is documented as such. |
| 4 | **Scope:** mapping = identity/workspace selection only. No `chown`/ownership/group policies in this milestone (they remain deferred per planning.md). |
| 5 | **Upgrade/rollout shape:** documented procedure + schema-compatibility tests (v1→current, v2→current, future-version rejection) + one live forward-migration drill. **No new CLI command** (`hop doctor` not added). |
| 6 | **Downgrade:** restore-from-backup is the only documented downgrade path (older builds already reject newer schemas; the rejection is tested). |
| 7 | **Interpreters:** stay within declared 3.9+; no new Python verification beyond the WSL drill and existing macOS evidence. |
| 8 | **One milestone report:** `reports/production_hardening_verification.md` with two workstream sections. |
| 9 | **Workflow:** plan first; per-step work with a report to the owner and an explicit GO before the next step; docs dated October 6, 2026. |

## Current state (verified from source)

**Mapping:** the field, format validation, and runtime fallback already exist — `resolution.py` resolves caller identity as explicit `--username` → unique active `system_username` match (case-sensitive) → shared-workspace fallback with `user_mapping_missing`/`user_mapping_ambiguous` diagnostics. Gaps: **no save-time uniqueness** (an Admin can create a permanently-ambiguous config), the **happy path was never drilled** (only the fallback, in the deployment milestone Step 3), and the rules are **undocumented**.

**Upgrade:** `validate_state` accepts schema v1–v3; `_bump_schema` raises on save and never lowers; older builds hard-reject newer schemas (`Unsupported configuration schema version`). Missing: any documented rollout procedure, and no tests proving a v1/v2 config loads and works under current code.

## In scope

1. **Save-time uniqueness enforcement** for `system_username` in `AdminService.save()` (users collection only), with a clear error naming the conflicting active user.
2. **Form guidance** in `admin/templates/user.html` (what the field means, unique-across-active-users, case-sensitive).
3. **Schema-compatibility test suite** for the upgrade path: v1 and v2 fixtures load, resolve, and authenticate under current code; forward bumps v1→v2→v3; future (v4) state is rejected; round-trip save preserves invariants and writes history.
4. **Live drill (WSL):** mapping happy path (unique mapping selects the user workspace; no mapping degrades with the documented diagnostic; duplicate mapping rejected at save) and the forward-migration drill (v1 shell-only → password set → v2 web sign-in → membership → v3, verified at each stage).
5. **Documentation:** mapping rules + upgrade/downgrade procedure in `admin_readme.md`; example steps in `admin_how_to.md` and `user_how_to.md`; a `planning/planning.md` milestone section; the report.

## Out of scope

- `chown`/ownership/group policy enforcement (planning.md deferral stands, decision #4).
- Multi-machine rollout, multi-admin concurrency (deployment decisions #6/#7 stand).
- Any new CLI command for upgrade/doctor (decision #5).
- New interpreter verification (decision #7).

## Step 1 — Save-time uniqueness (code + tests; one commit)

- `AdminService.save()` in `src/hop/config_repository.py`: inside `apply` (under the repository lock), for `collection == 'users'` with a non-empty `validated['system_username']`, reject if any **other active** user already holds the same value. Error names the conflicting user, e.g. `System username is already mapped to active user 'bob'; unmap it there first or choose another account.`
  - Layering: the rule lives in the service `save` path (like username reservation), **not** in `validate_state` — a legacy/offline config that already contains ambiguity must still *load* and keep its runtime fallback behavior; the rule only prevents *creating* ambiguity through the Admin UI.
  - Self-check: re-saving a user to its own existing value is allowed (the `record_id` exclusion handles it).
  - Archiving the holder releases the mapping (active-only check), so a mapping can be reassigned after archive.
- `admin/templates/user.html`: one line of help under the System username input — OS login on the machine where `hop` runs; unique across active users; case-sensitive.
- Tests (extend `tests/test_admin.py` and `tests/test_resolution.py`):
  - second active user with the same non-empty `system_username` → `ValidationError` naming the holder;
  - re-save to own value → allowed;
  - archive the holder → another active user can claim the mapping;
  - empty values remain unconstrained (multiple unmapped users save fine);
  - **update existing test:** `tests/test_resolution.py` currently *creates* the ambiguous pair through `admin.save` (lines 67–71). After Step 1 that save fails, so the test is re-pointed to create the ambiguity the only remaining way — a direct state edit via `repository.mutate` (the same offline-edit seam the recovery procedure uses) — and then still asserts the shared-workspace fallback + `user_mapping_ambiguous` diagnostic. The runtime fallback is preserved behavior for legacy configs; only its *creation* through the Admin UI is blocked.
- Suite green before commit. Baseline: 195 tests.

## Step 2 — Upgrade/rollout compatibility tests (tests; one commit)

New `tests/test_upgrade.py`:

1. **v1 loads and works:** hand-built v1 state (shell-only users, no credentials/roles/members, `schema_version: 1`) → `validate_state` + `ConfigRepository.read()` pass; resolution with explicit `--username` works (the shell-only path).
2. **v2 loads and works:** v2 state (credential-bearing user) → `read()` passes; `verify_login` authenticates; mapped-`system_username` resolution works.
3. **Forward bumps:** shell-only v1 → `set_password` → state is v2; add role/membership → v3. (Verify against existing `test_auth.py`/`test_roles.py` coverage first; add only the transitions not already asserted, so the drill has a test twin for each stage.)
4. **Future-version rejection:** `schema_version: 4` fixture → `ValidationError` (`Unsupported configuration schema version`) — the downgrade guard (decision #6).
5. **Round-trip:** v2 read → mutate → save → reload passes all invariants; a history snapshot is written.

Suite green before commit.

## Step 3 — Live drills (WSL; no repository changes)

Executed under `wsl -e bash -lc` against scratch configs; evidence recorded for the report.

**Mapping happy path** (never drilled before):
1. Scratch config; Admin + two active users; set a unique `system_username` on one matching the WSL login name.
2. `hop <project> <asset> <workspace>` as that OS user → **user workspace selected** (destination under the user's workspace), no mapping diagnostic.
3. Same command for the unmapped user → shared-workspace fallback with `user_mapping_missing` diagnostic.
4. Attempt to save a second active user with the same mapping (Admin web flow) → **rejected with the Step 1 error**.
5. Case-sensitivity evidence: mapping `goldfarb` does not match caller `Goldfarb` (fallback + diagnostic), documenting decision #3 behavior.

**Forward-migration drill** (upgrade path, decisions #5/#6):
1. Start from a v1 scratch state (shell-only user, project). Verify shell flow with explicit `--username`.
2. Set a password → v2. Verify web sign-in.
3. Assign project membership → v3. Verify `hop check` and one navigation in bash, zsh, tcsh (per-user rc, as in the deployment drill).
4. Full suite in the drill venv at each stage boundary (green required).
5. Record: distro/Python versions, `schema_version` observed at each stage, key outputs.

## Step 4 — Documentation (one commit)

- `admin_readme.md`:
  - **OS-account mapping** section: purpose, the unique-across-active-users rule (and the Step 1 error), case-sensitivity, no-existence-check rationale (decision #2), the runtime fallback + diagnostics for legacy ambiguity, and that mapping affects workspace selection only (decision #4).
  - **Upgrading HOP** section: backup first (existing backup procedure; frequency is Admin policy) → stop server → update source (`git pull` or tree copy) → `pip install -r requirements-lock.txt` + editable reinstall → start → verify checklist (web sign-in, `hop projects`, `hop check <project>`, one shell navigation, version output) → note the date/version/revision. **Downgrade:** restore the backup — older builds reject newer schemas (decision #6).
- `admin_how_to.md`: example steps — set/clear/reassign a user's `system_username`; perform the upgrade procedure end to end.
- `user_how_to.md`: short section — what the system username means for the user, that an Admin sets it, and that without a unique mapping the shared workspace is used.
- `planning/planning.md`: new `## Production hardening milestone implementation decisions` section after the deployment section (same style).

## Step 5 — Report (one commit)

`reports/production_hardening_verification.md` (decision #8): one report, two sections (mapping, upgrade/rollout), same structure as the prior four reports — intro, approved-decisions table, per-step evidence, environment record, out-of-scope list, flagged self-decisions.

## Risks / notes

- `tests/test_resolution.py` ambiguity setup must move off `admin.save` (see Step 1) — the only existing-test change in the milestone.
- Tool-created files on the Windows host come out CRLF; keep repo files LF (git normalizes; prior commits fine).
- `legacy_reference/` must never be committed.
- Suite baseline 195; Step 1 and Step 2 add tests (expected final count recorded in the report).
