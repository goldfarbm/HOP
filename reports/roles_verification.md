# Roles verification — October 6, 2026

Implemented the approved per-project roles milestone: `User`/`Administrator` global roles, per-project `members` lists (supervisor/lead/artist), role-aware web guards with a members management page, shell access gating in `resolve()`, and schema v3 introduced lazily. Configuration stays file-backed YAML; no new dependencies.

## Verification results

- Full suite on WSL (Python 3.14, `~/venvs/hop`, source installed editable from `/mnt/d/BIONIC/HOP`): `~/venvs/hop/bin/python -m pytest -q` — **189 passed in 49.37 seconds** (174 pre-existing + 15 new). No failing tests. Re-run after the documentation step: still green.
- New suite `tests/test_roles.py` (15 tests) maps to the spec areas in [`roles_plan.md`](../planning/roles_plan.md):
  1. Schema v3 appears only on the first `User`-role or membership write; Administrator-only accounts and empty memberships stay v2; the version never decreases.
  2. New users default to `User`; invalid roles rejected; bootstrap stays Administrator.
  3. `set_project_members`: validation, inactive-user and archived-project refusal, stale-revision conflict, history snapshot, and clear semantics.
  4. `authorize_project`: admin passes any project, member passes, non-member denied, per-project scope, revoked session denied, archived user denied; archived projects deny members but keep admin read access (routes block edits).
  5. Web guards: Artist reads and previews but cannot manage members, edit settings, or apply; Supervisor and Lead assign and change roles; plain User sees a scoped overview, no Users nav, and only projects they belong to.
  6. Shell gating: admin/supervisor/lead hop their project, an OS-mapped artist resolves to the member, non-members and members of other projects get `no_access` on both caller paths, an archived member stays `inactive_user`, anonymous fallback unchanged.
  7. Non-admins (member and non-member alike) cannot create users, archive projects, or edit project settings.

## Behavior notes

- **Artist preview, no apply.** Artists see the creation preview, but the signed apply form is rendered only for Admin or Supervisor/Lead of the project.
- **Admin read access to archived projects.** `authorize_project` intentionally bypasses the project check for Administrators so archived projects stay viewable read-only; edits remain blocked by the route-level active-status checks and the service's archived-record refusal.
- **Epoch revocation.** Password set/change bumps the session epoch, and every web request re-checks the user record, epoch, and membership, so a lost role, archival, or password reset takes effect on the next request. The shell gate reads the same validated snapshot.
- **Membership is configuration only.** It grants project access inside HOP; it does not change sign-in access, OS permissions, or production files.

## Deployment boundaries

The full suite was run under WSL (Python 3.14) in this session; native Windows is outside the supported scope. This milestone adds no remote deployment: the server still binds to `127.0.0.1`, and local control of `config/` or the production roots bypasses authentication by design (local control only, not hostile-user protection). Per-asset permissions, group management, Supervisor/Lead divergence, password reset/recovery, and CLI sign-in remain deferred.

See [the Administrator guide](../admin_readme.md) for the role matrix and members workflow, and the [migration guide](../migration_readme.md) for the v2 → v3 lazy upgrade.
