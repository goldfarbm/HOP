# Verified-user verification — October 6, 2026

Implemented the approved verified-user milestone: local-password authentication for the loopback Administrator, first-run first-Admin bootstrap, signed sessions with revocation, sign-in lockout, and re-authorized directory creation. Configuration stays file-backed YAML with no database, and shell users keep their OS identity (no CLI sign-in).

## Verification results

- Full suite on WSL (Python 3.14, source checkout with `PYTHONPATH=/mnt/d/BIONIC/HOP/src`): `python3 -m pytest tests/ -q` — **173 passed in 43.43 seconds**. No failing tests.
- Authentication suite `tests/test_auth.py` (10 cases): first-run bootstrap, sign-in success/failure, lockout, session revocation on password set/change, and set vs change over the web — all green.
- Routes and behavior verified against the running test client: `/` → `/setup` before bootstrap and 404 after; `/login`, `/logout`; per-user password set/change; the per-request authorization gate; and provisioning re-authorization at apply time.
- Password storage is scrypt (n=2^16, r=8, p=1, 16-byte salt, parameters stored per record with caps on stored values); plaintext never persists. Unknown and credential-less sign-ins run a dummy verification to keep timing even.
- Session secret: `config/session_secret.key`, 64 hex characters, mode 600, atomic replace; never written to `state.yaml`, history snapshots, or logs.

## Behavior covered by tests

- **First-run setup.** With no session secret, the setup form creates the first Administrator, signs that session in, and writes the session secret. With an active user present, bootstrap is refused ("An active user already exists; use the login form."). `/setup` returns 404 once the secret exists.
- **Gate.** Every non-static page requires a live session whose user record is still active and whose session epoch matches; stale or revoked sessions are cleared and redirected to sign-in. Authorization failures surface as 403.
- **Lockout.** Five failed sign-ins lock the account for 15 minutes; the sign-in page shows the UTC unlock time. A successful sign-in clears the counter. Locked attempts fail without recording further failures. Lockout is tracked only for accounts that have a password.
- **Revocation.** Password set and change bump the account's session epoch, invalidating every session for that user; both reset the lockout counter. Set and change are mutually exclusive per account state.
- **Directory creation.** Provisioning plans are re-authorized with the requesting actor at apply time, not only preview time.
- **Hygiene.** CSRF-protected forms; HttpOnly `SameSite=Strict` session cookies; CSP, `X-Content-Type-Options: nosniff`, and `Cache-Control: no-store` on all responses.

## Deployment boundaries

The full suite was run under WSL (Python 3.14) in this session. The macOS full suite, additional Python versions, DCC-hosted environments, and mounted/network storage remain unverified; native Windows is outside the shell-validation scope per the WSL requirement. This milestone adds no remote deployment: the server still binds to `127.0.0.1`, and local control of `config/` or the production roots bypasses authentication by design (local control only, not hostile-user protection). Roles beyond the Administrator, password reset/recovery, and CLI sign-in remain deferred.

See [the Administrator guide](../admin_readme.md) for first-run setup, password set/change, lockout, and session-secret recovery.
