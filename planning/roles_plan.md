# Plan: Per-project roles and permissions

## Approved role matrix

| Role | Web | Shell (`hop`) |
|---|---|---|
| **Administrator** | Everything (unchanged) | All projects |
| **Supervisor** (of a project) | View project; manage its members; preview + apply its provisioning | `hop` into that project |
| **Lead** (of a project) | Same as Supervisor | `hop` into that project |
| **Artist** (of a project) | View project (read-only) | `hop` into that project |
| **User** (no assignment) | Sign in, no projects visible | No hop |

Supervisor and Lead are identical in this milestone (organizational distinction,
extensible later without schema change).

## Scope

- Per-project membership: which users belong to which project, with which project role.
- Web route guards: non-admins see only their active projects; user management and
  project-settings editing stay Admin-only; provisioning apply stays Supervisor/Lead.
- Shell gating: `hop` resolves only for Administrators and members of the target project.
- No database, no email, no new dependencies. File-backed YAML, schema v2 → v3.
- Out of scope: per-asset permissions, group management, Supervisor/Lead divergence.

## Data model

- **User record**: `role: Administrator | User`. New users default to **`User`**;
  the first-run bootstrap account is `Administrator` (unchanged).
- **Project record**: gains optional `members: [{user: <user-id>, role: supervisor|lead|artist}]`.
  One membership per user per project. `members` is managed by a dedicated service
  method (not generic `save()`), the same way user credentials are kept out of
  `project_data`'s exact-keys check.
- **Schema v3**: appears only on the first write that introduces `role: User` or a
  non-empty `members` list. Reads accept v1–v3 (missing role ⇒ treat as `User`).

## Service layer (`config_repository.py`)

- `validate_state`: accept `role` in `Administrator|User` on users; accept optional
  `members` (validated) on active projects.
- `_bump_schema`: v1 → v2 (existing); → v3 when a write introduces the new fields.
- `save('users', ...)`: `role` is a validated field, defaulting to `User`.
- New `set_project_members(project_id, members, revision)`: revision check,
  `_bump_schema`, `updated_at`, history entry, atomic write.
- New `authorize_project(record_id, expected_epoch, project_id)`: session-valid
  **and** (Administrator **or** member of that project). Shell and web both use it.

## Web layer (`admin/app.py` + templates)

- `home()`: non-admins see only their active projects; Users card + create buttons hidden.
- `listing('users')`: Admin-only. `listing('projects')`: filtered to membership for non-admins.
- `project()`: GET → Admin or member; POST create → Admin-only; POST settings edit → Admin-only.
- `directories()`: GET → Admin or member; POST apply → Admin or Supervisor/Lead (Artist 403).
- `archive()`: Admin-only for both collections.
- User routes (new/edit/password): Admin-only; forms gain a `role` selector (Admin field).
- New `/projects/<id>/members` GET+POST: Admin or Supervisor/Lead; assigns the three
  project roles from existing active users (no user creation by non-admins).
- New template `project_members.html`; `base.html`/`home.html`/`listing.html`/
  `project.html` become role-aware.

## Shell gating (`resolution.py`)

- In `_resolve()`, after the caller is resolved to an active user (both
  `username` and `system_username` paths): if the user is not Administrator and is
  not a member of the target project, raise `ResolutionError('no_access', ...)`.
- Unknown/archived users keep the existing `inactive_user` error.
- Anonymous/ambiguous fallback behavior is unchanged.
- `list_projects()` stays unfiltered (discovery aid); `resolve()` is the enforcement gate.

## Tests (additions, numbered)

1. v1/v2 state loads unchanged; v3 introduced only by the first role/members write.
2. `user_data` default role `User`; invalid role rejected; bootstrap stays Administrator.
3. `set_project_members`: validation, duplicate user rejected, revision conflict, history.
4. `authorize_project`: admin passes; member passes; non-member 403; revoked session 403.
5. Web guards per role: Artist read-only (settings 403, apply 403, members 403);
   Supervisor/Lead manage members + apply; User sees no projects, no Users nav.
6. Shell gating per role: admin hops; supervisor/lead/artist hop their project;
   non-member gets `no_access`; archived user still `inactive_user`.
7. Non-admin cannot create users, archive projects, or edit project settings.

## Documentation

- `admin_readme.md`: role matrix, members workflow.
- `migration_readme.md`: v2 → v3 lazy upgrade.
- `planning/planning.md`: new milestone section + checklist.
- `reports/roles_verification.md`: green-suite evidence.

## Execution order

1. Data model + service (`models.py`, `config_repository.py`) + fixture/test fixes
   (`test_resolution.py` scene gets `role='Administrator'` for alex;
   `test_admin.py:49` asserts default `User`). Run suite.
2. Web guards + members route + templates. Run suite.
3. Shell gating in `resolution.py`. Run suite.
4. New `tests/test_roles.py` covering items 1–7. Run suite.
5. Docs + full-suite re-run.

## Open question (surfaced, leaning decided)

- **New-user default role**: `User` (per spec) — requires updating
  `test_admin.py:49` from `Administrator` to `User`. Bootstrap remains `Administrator`.
