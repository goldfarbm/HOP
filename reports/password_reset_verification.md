# Password reset verification — October 6, 2026

Completed the deferred "password reset/recovery" item under the approved constraint: **accounts are reset by an Administrator; there is no self-service recovery** (no email, tokens, or owner-initiated reset). The gap it fills: an account *with* a password whose owner forgot it was previously stuck — self-service *change* requires the current password. An Administrator can now set a new one directly.

## What was added

- `AdminService.reset_password(record_id, password, revision)` in `config_repository.py`: replaces the credential on an active account **that has a password** without asking for the current one, bumps the session epoch (signs out every session for that user), and clears the failed-sign-in counter. Preconditions are symmetric with the existing flows: `set_password` requires *no* credential, `change_password` requires the *correct current* password, `reset_password` requires a credential — credential-less accounts are pointed at *set*, archived accounts stay read-only.
- Web route `POST /users/<id>/password/reset` in `admin/app.py`: Administrator-only via `require_admin()` — including on an Administrator's own account. Mismatched confirmation is refused; the flash notes that every previous session was signed out.
- `templates/user.html`: on accounts with a password, the reset form (new + confirm, no current password) is rendered **for Administrators only**, beside the existing Change form; the intro line notes the admin option. Credential-less accounts still show only *Set*, and non-Admins see the page exactly as before.
- Self-service is unchanged: a `User` may still set (credential-less) or change (with current password) their own password from their account page, but never reset it.

## Verification results

- Full suite on WSL (Python 3.14, `~/venvs/hop`, source installed editable from `/mnt/d/BIONIC/HOP`): `wsl -e bash -lc 'cd /mnt/d/BIONIC/HOP && ~/venvs/hop/bin/python -m pytest -q'` — **192 passed in 51.53 seconds** (189 pre-existing + 3 new). No failing tests.
- New tests in `tests/test_auth.py` (alongside the existing set/change coverage):
  1. `test_reset_password_web_admin_only` — admin sees both forms; mismatched confirm refused (400); reset succeeds without the current password; old password dead, new password signs in; a `User`'s own page hides the reset form and the route returns 403 for her.
  2. `test_reset_password_clears_lockout_and_revokes_sessions` — account locked after five failures (correct password 409 while locked); admin reset clears the lockout and revokes the admin's own session (epoch bump → "This session was revoked"); old password refused, new password signs in.
  3. `test_reset_password_service_preconditions` — credential-less account refused ("set one instead"), archived account refused ("Archived records are read-only"), unknown record refused.
- No schema, credential-format, or session-secret changes; no new dependencies; no new configuration.

## Deployment boundaries

The full suite was run under WSL (Python 3.14) in this session; native Windows is outside the supported scope. The server still binds to `127.0.0.1`, and local control of `config/` bypasses authentication by design (local control only, not hostile-user protection). An Administrator who can read `config/` can always reset any password; the reset flow adds no new exposure beyond that existing boundary. Per-asset permissions, group management, Supervisor/Lead divergence, and Houdini Package authoring remain deferred.

See [the Administrator guide](../admin_readme.md) for the password set/change/reset workflows and lockout behavior.
