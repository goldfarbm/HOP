# Verified-user milestone — implementation plan

Status: proposed, pending approval. Implements the approved decisions in [planning.md](planning.md#verified-user-milestone-implementation-decisions). No email, no MTA, no new runtime dependencies beyond existing Flask/itsdangerous.

## 1. Scope

In: local-password login for the web Admin, first-run setup form, sessions with revocation, lockout, last-Admin protection, actor checks in shared services (including provisioning apply), schema v2 credential storage, docs, tests.

Out: role expansion beyond `Administrator`, CLI/shell authentication (shell identity rules unchanged), project-scoped abilities, password reset/recovery flows, forced migration of existing v1 files.

## 2. Data model (schema v2)

`validate_state` in [config_repository.py](../src/hop/config_repository.py) accepts `schema_version` 1 or 2. v2 adds three optional keys to user records only (all absent = v1-compatible):

- `credentials`: `{salt, n, r, p, hash}` — salt/hash hex strings, `n`/`r`/`p` ints. Absent = account cannot log in (shell-only user).
- `session_epoch`: int ≥ 0. Bumped on password change and archival; mismatched epoch in a session cookie = revoked session.
- `lockout`: `{failures: int, locked_until: iso-string or null}` — bounded failed-attempt state.

Rules:

- `user_data` in [models.py](../src/hop/models.py) is unchanged; credentials are managed by dedicated service methods so they never round-trip through the generic `save()` payload (the web user form stays username/display-name/email/system-username only).
- `schema_version` bumps to 2 lazily on the first write of any of the three keys; v1 files remain readable and writable without change.
- `state.yaml` history and the 5 MB limit apply unchanged. The session signing secret is never written to `state.yaml` or its history.

## 3. New module: `src/hop/credentials.py`

- `hash_password(password) -> dict` — `hashlib.scrypt` with fresh 16-byte salt, fixed parameters `n=2**16, r=8, p=1, maxlen=64`; returns the `credentials` structure (hex-encoded salt/hash). Parameters stored per record so future rehashing never depends on process environment.
- `verify_password(creds, password) -> bool` — recompute with the record's stored parameters, compare with `hmac.compare_digest`. Raises a distinct `ValidationError` for malformed structures.
- Constants `LOCKOUT_MAX_FAILURES = 5`, `LOCKOUT_SECONDS = 900` at module level so tests can import/patch them; clock read through a single `utcnow()` helper for testability.

## 4. Service layer: `AdminService` in [config_repository.py](../src/hop/config_repository.py)

New methods (all take `expected_revision` and run through `repository.mutate`, so revision checks and history apply):

- `bootstrap_admin(username, display_name, password, revision)` — creates the first Administrator with `credentials` and `session_epoch: 1`; refuses if any active user already exists. Generates the session secret (see §5) as part of the same operation.
- `set_password(record_id, password, revision)` — for an active record without credentials; sets `credentials`, bumps `session_epoch`.
- `change_password(record_id, current, password, revision)` — verifies `current` first, then replaces credentials and bumps `session_epoch` (revokes all sessions).
- `verify_login(username, password, now=None)` — outside mutate: finds the active record, checks lockout, `verify_password`; on failure increments `lockout.failures` (mutate) and opens a lockout window at the threshold; on success clears the lockout and returns the record.
- `authorize(record_id, expected_epoch)` — pure check: record exists, active, role `Administrator`, `session_epoch == expected_epoch`. Raises a dedicated `AuthorizationError(ValidationError)` so web handlers can answer 403 without conflating with form errors.
- `archive()` — gains the last-Admin guard: archiving the last active user is refused (single fixed role, so "last active Administrator" = last active user).
- `Provisioner.apply` in [provisioning.py](../src/hop/provisioning.py) gains optional `actor=None`: when supplied, it re-runs `AdminService.authorize` inside the existing apply lock (permissions may have changed since preview). `plan()` is unchanged. Web always passes the actor; [provision_cli.py](../src/hop/provision_cli.py) and shell workflows pass none and remain local-control, as documented.

## 5. Session secret and sessions

- Secret lives at `config/session_secret.key` (64 hex chars, written `0600` by `bootstrap_admin`). `create_app` loads it when present; absent = pre-bootstrap state.
- [app.py](../src/hop/admin/app.py): replace the per-call `secrets.token_hex(32)` `SECRET_KEY` with the loaded file secret (fall back to a random key pre-bootstrap — no sessions exist yet). The existing `URLSafeTimedSerializer` for directory plans keeps working unchanged.
- On successful login/bootstrap: `session.update(user=record['username'], user_id=record['id'], epoch=record['session_epoch'])`.
- `before_request` gate (after the existing loopback/CSRF checks): unauthenticated requests may reach only `GET /login`, `GET /setup`, and static assets; every other route requires an authenticated actor. Each protected route additionally calls `AdminService.authorize(user_id, epoch)` so a stale cookie is rejected even if signed.
- `POST /logout` clears the session.

## 6. Web layer and templates

Routes in [app.py](../src/hop/admin/app.py):

- `GET /setup` — first-run form (username, display name, password, confirm). Shown at `/` when no active user exists; hidden (404) once one does. POST → `bootstrap_admin` → session established.
- `GET/POST /login` — username + password → `verify_login` → session. Distinct messages for invalid credentials vs. locked account (with unlock time); no account enumeration beyond the already-visible user list.
- `POST /logout`.
- `GET /` and existing listings/forms — unchanged except the auth gate; `home.html` becomes the post-login landing (no redirect logic needed beyond the gate).
- User detail form: two optional, mutually exclusive actions — "Set password" (only when the record has no credentials) and "Change password" (requires current password) — as separate POST endpoints `/users/<id>/password/set` and `/users/<id>/password/change`, keeping the main form's payload clean.

Templates: add `login.html`, `setup.html`; extend `base.html` nav with current username + logout; extend `user.html` with the password actions; existing CSP/CSRF/no-store headers already cover the new forms.

## 7. Tests

New `tests/test_credentials.py` (service-level) and `tests/test_auth.py` (web-level, using `create_app` + Flask test client, following [test_admin.py](../tests/test_admin.py) fixtures):

1. Bootstrap: setup form creates admin + secret file; `/setup` 404s afterwards; bootstrap refuses when an active user exists.
2. `set_password` / `change_password` with current-password verification; wrong current rejected.
3. `verify_password`: correct accepted, wrong rejected, malformed structure raises; timing-independent compare path exercised.
4. Login flow: valid login sets session; invalid login does not; locked account message includes unlock time.
5. Lockout: 5th failure opens a window; attempts during window rejected without further failure counting; window expiry (patched clock) restores login and resets count.
6. Session revocation: password change and archival both invalidate an existing session via epoch mismatch.
7. Last-Admin guard: archiving the only active user refused; with two active users, archiving one allowed.
8. Gate coverage: unauthenticated requests to `/projects`, `/users`, provisioning apply are rejected; authenticated non-matching epoch rejected even with a validly signed cookie.
9. Provisioning: apply with a valid actor succeeds; with a revoked/stale actor fails; without an actor (CLI path) still succeeds — local-control behavior asserted explicitly.
10. Shell-only user: record without `credentials` resolves through `CallerContext`/`system_username` exactly as today (no regression).
11. Secrets hygiene: `state.yaml` and every `history/revision-*.yaml` contain no plaintext password and no session secret; secret file is the only copy.
12. Backward compatibility: a hand-written v1 `state.yaml` (no new keys) reads, saves, and upgrades to v2 only when a credential/epoch/lockout write occurs.

## 8. Documentation

- [admin_readme.md](../admin_readme.md): login and first-run setup sections, password set/change, lockout behavior, session-secret recovery (regenerating `session_secret.key` revokes all sessions), and the plain statement that this is a local control only — direct access to `config/` or production storage bypasses it.
- [migration_readme.md](../migration_readme.md): note that existing v1 configs work unchanged; no migration step required.

## 9. Execution order

1. `credentials.py` + schema v2 validation + `AdminService` credential/lockout/last-Admin methods + tests 1–4, 7, 11 (partial), 12.
2. Session secret, gate, login/setup/logout routes, templates + tests 5, 6, 8.
3. Provisioning actor recheck + test 9.
4. User-page password endpoints + tests 2, 3 (web).
5. Docs, full suite run, verification report (`reports/`), then tick the [planning.md](planning.md#future-version--verified-users-and-role-enforcement) checklist items that are satisfied.

## 10. Open questions (none blocking)

- Lockout window length (15 min) and failure threshold (5) are module constants; easy to tune before approval.
- Whether `GET /` pre-bootstrap should render the setup form directly instead of a redirect — implementation detail, no decision needed.
