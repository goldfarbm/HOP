# HOP Administrator — Phases 1–6

A local web interface for project/user configuration and explicit production directory creation. It uses YAML files beside the source, with no database. The original `legacy_reference/hop` and `legacy_reference/core_fs.py` remain unchanged reference files.

## Run

From the HOP directory:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install -e '.[test]'
.venv/bin/hop-admin
```

Open [HOP Administrator](http://127.0.0.1:8765). The server binds to `127.0.0.1`; after the one-time first-run setup, every page requires a signed-in Administrator. Keep this as a local tool. Stop it with Ctrl+C. Debug mode is disabled.

On Windows, the same commands use the venv's Scripts directory: `.venv\Scripts\python -m pip install -e '.[test]'` and `.venv\Scripts\hop-admin` (see the [readme](readme.md) for the full Windows install).

Python 3.9 or later is required. The current file lock uses POSIX `fcntl` on macOS/Linux and `msvcrt` locking with a bounded 30-second retry and a naming diagnostic on Windows builds. The source checkout and editable install are the supported deployment for this milestone. The tested dependency versions are recorded in `requirements-lock.txt`.

If `--config-dir` points at a network location that is unreachable — a dead host, a missing share, a vanished name, or a rejected sign-in — startup and the CLIs fail closed with a diagnostic naming the directory rather than offering first-run setup against it (Windows builds probe share reachability explicitly; a genuinely empty new folder is still the normal fresh start).

Optional arguments:

```sh
.venv/bin/hop-admin --port 8766 --config-dir /tmp/hop-sandbox
```

The default configuration folder is resolved from the source location, not the current working directory. Starting the app from elsewhere still uses `<HOP>/config/`.

## Workflows

**Projects:** **Browse…** beside Root directory opens a native folder dialog on the local Admin server’s desktop (macOS) or a standard folder picker (Windows builds). Selection fills the absolute path; cancelling preserves the field. You can still type a path manually, including a directory to create later. Other platforms currently use manual entry. On Windows builds the root may also be drive-absolute (`C:\...` or `C:/...`) or a UNC path (`\\server\share\...`); roots are stored internally in slash form, and a share must be connected before saving or creating directories — HOP does not mount shares.

Choose Add project, enter name, permanent code, film/episodic type, and absolute root directory. The matching template supplies the layout. Customize its name, asset types, task names, naming patterns, padding, and directory entries. Check/uncheck optional directories; add/remove relative paths. The layout preview updates as fields change. Save stores configuration only. Once saved, select **Create directories** for filesystem preview and explicit application. Create the project scaffold first, then its production entities.

Changing project type or resetting the template asks before replacing the current layout customizations. Each project owns its own layout snapshot, including the source template ID/revision. Shared render and texture definitions are represented once per layout and are mounted under `rndr/` and `textures/` by the provisioner. The preview labels these separate subtree definitions.

Advanced layout JSON edits the same structured data; persisted configuration is YAML. The server validates either editing path. Invalid input retains the form for correction. Codes/usernames must begin with a lowercase letter and contain lowercase letters, numbers, underscores, or hyphens (up to 64 characters). These are initial validation rules, not legacy shell parsing.

**Users:** enter a required username and display name, optional contact email and OS-account mapping, and a global role — User or Administrator; new users default to User. Username is permanent; changing the display name does not rename future workspace paths. A user can be created without a web password (shell-only); the password section on the user page sets or changes one later. User management is Admin-only; a signed-in user may still set or change their own password from their account page. An Administrator can also reset a forgotten password on any account, including their own.

**Members:** open a project, choose its members page, and assign each active user a project role — Supervisor, Lead, or Artist — or no role. Saving replaces the project's membership list; an empty list removes all memberships. An Administrator or a Supervisor/Lead of that project manages it. Membership is configuration only; it does not change sign-in access. See [Roles and project membership](#roles-and-project-membership).

**Archive:** open a record, select Archive, and confirm on the archive page. Records remain visible in the Archived tab as read-only; their codes/usernames stay reserved. Archival does not delete or modify production files. Restore and hard-delete controls are not part of Phase 1.

**Templates:** inspect Film — Default and Episodic — Default, then use one to start a project. The starter templates are versioned built-in definitions. Project-specific customization is supported; editing the global starters in the web interface is not part of this milestone.

## Sign-in and verified users

Authentication is local password verification for this loopback tool; shell users keep their OS identity. No email or external identity service is involved.

**First-run setup.** Until the session secret exists, `/` redirects to the setup form: username, display name, password, and confirm. It creates the first Administrator, signs that session in, and writes the session secret. Afterwards `/setup` returns 404, so the form cannot be used again for that configuration.

**Signing in.** Enter username and password on the sign-in page. The form is CSRF-protected; sessions are HttpOnly, `SameSite=Strict` cookies. The sign-out button ends the session. Every page re-checks the session's user record and session epoch against the live configuration on each request, so archival, password changes, and revocations take effect immediately.

**Password set, change, and reset** (on each user page; an account offers Set *or* Change, and an Administrator also sees Reset):

- **Set a password** — for accounts without one (shell-only). Asks for new and confirm; no current password is required.
- **Change password** — for accounts with one. Asks for current, new, and confirm. This is the only self-service path: a signed-in user may do it on their own account; reset is not available to non-Administrators.
- **Reset password** — Administrator-only, for accounts whose owner cannot supply the current password. Asks for new and confirm; no current password is required. Available to an Administrator on any account, including their own; there is no self-service recovery (no email, tokens, or owner-initiated reset).
- All three actions bump the account's session epoch, signing out every session for that user, and reset the failed-sign-in counter — a reset therefore un-locks a locked-out account immediately.

**Lockout.** Five failed sign-ins lock the account for 15 minutes; the sign-in page shows the unlock time in UTC. After the window expires the failure count is preserved, so one more wrong password re-locks the account for another 15 minutes; only a successful sign-in resets the counter. Lockout is tracked only for accounts that have a password.

**Session secret and recovery.** `config/session_secret.key` (64 hex characters, mode 600) signs session cookies. It appears only in that file — never in `state.yaml`, history snapshots, or logs.

- To sign out every session while keeping accounts: replace the file with a fresh value, for example `python3 -c "import secrets;print(secrets.token_hex(32))"`, `chmod 600` it, and restart Admin.
- If the file is missing, Admin falls back to first-run state: sign-in and every page redirect to `/setup`, which can create a new Administrator only while no active user exists. For an existing setup, regenerate the file or restore the configuration folder rather than deleting it.
- A malformed file stops Admin at startup. Restore `session_secret.key` from your configuration-folder backup, or replace its contents with a fresh 64-hex value (for example `python3 -c "import secrets;print(secrets.token_hex(32))"` into the file, mode 600): this signs out every existing session, but sign-in itself still works. Do not delete the file while an active user exists — every page then redirects to /setup, and /setup refuses to create another Administrator.

**Local control only.** This protects against casual use of a shared workstation, not a hostile local user: anyone who can read `config/` or the production roots can bypass or reset it.

## Roles and project membership

The Administrator role is global. Project access is granted per project with one of three project roles:

| Role | Web | Shell (`hop`) |
|---|---|---|
| **Administrator** | Everything (unchanged) | All projects |
| **Supervisor** (of a project) | View project; manage its members; preview + apply its provisioning | `hop` into that project |
| **Lead** (of a project) | Same as Supervisor | `hop` into that project |
| **Artist** (of a project) | View project (read-only) | `hop` into that project |
| **User** (no assignment) | Sign in, no projects visible | No hop |

Supervisor and Lead are identical in this milestone; the distinction is organizational and can diverge later without a schema change.

- **Global role** lives on the user record (User or Administrator, chosen in the user form). New users default to User; the first-run bootstrap account is Administrator.
- **Project roles** live in the project's `members` list, managed at `/projects/<id>/members` by an Administrator or a Supervisor/Lead of that project, from existing active users. Saving replaces the list.
- A non-Administrator sees only the projects they belong to: the overview card, project listings, and project pages. Users management, project creation, project settings, and archival remain Admin-only.
- Directory creation: any member can preview a plan; applying requires an Administrator or the project's Supervisor/Lead. Artists see the preview but not the apply form.
- Every request re-checks the session's user record, epoch, and membership, so role changes, archival, and password resets take effect immediately.

## OS-account mapping

A user record has an optional **System username** field — the OS-account mapping. It ties a HOP account to the login name of the OS account that runs `hop` on a machine, so that when a caller's OS login matches exactly one active user's mapping, `hop` selects **that user's workspace** instead of the shared one. This is the mapping happy path; the shell identity order is unchanged (explicit `--username` first, then a unique active mapping, then the shared-workspace fallback).

Rules:

- **Unique across active users.** Saving a second *active* user with an already-mapped, non-empty `system_username` is a hard error that names the holder: `System username is already mapped to active user '<holder>'; unmap it there first or choose another account.` Uniqueness is among *active* users only — archiving a user releases its mapping, so a mapping can be reassigned after archive. Empty values are unconstrained (any number of users may be unmapped), and re-saving a user to its own existing value is always allowed.
- **Exact, case-sensitive string match on every platform**, Windows builds included — this comparison is not a filesystem path check and does not follow the case-insensitive path policy Windows builds apply to directory containment. A mapping of `goldfarb` does not match a caller `Goldfarb`; the miss degrades to the shared workspace with a diagnostic instead of a silent near-match.
- **No OS-account existence check.** HOP never checks whether the mapped name is a real account: the server's account table knows nothing about the client machine where `hop` runs. The rule is that the mapping must equal the OS login name on the machine where `hop` runs.
- **Workspace selection only.** Mapping chooses the workspace a resolution uses (selected vs shared). It grants no project access, sets no permissions, and never changes ownership — `chown`/group policy remains deferred (this milestone's decision #4).
- **Legacy ambiguity degrades, it does not fail.** A configuration created before the save-time rule may already carry a duplicate mapping. Such a config still loads and runs; the affected caller simply falls back to the shared workspace with a `user_mapping_missing`/`user_mapping_ambiguous` diagnostic (the same notice a user may see in the shell). The save-time rule only prevents *creating* new ambiguity through the Admin UI; it does not reject a legacy file.

The help text under a user's **System username** field states these rules in the form. For the signed-in user's point of view, see [user_how_to.md](user_how_to.md).

## Persistence and recovery

`config/state.yaml` is created on the first successful save. It holds:

- `schema_version`, global `revision`, and `updated_at`.
- `projects`: records with identity, archive/timestamp metadata, approved project fields, a complete independent layout, and an optional `members` list of active users with project roles.
- `users`: records with approved fields, global role (Administrator or User), and archive/timestamp metadata.

One authoritative YAML snapshot avoids partial changes across separately stored user/project/layout files. Embedded layouts retain reusable subtree definitions. No production path is read or written during configuration operations.

Every save takes a filesystem lock, reloads/validates the snapshot, checks the form revision, and atomically replaces the file. A stale form receives a conflict message instead of overwriting another edit. The previous snapshot is retained as `config/history/revision-NNNNNN.yaml`. The first save has no preceding snapshot. The UI does not auto-merge conflicts: reload before editing again. Browser forms expire after server restart and should also be reloaded.

The lock file is `config/.write.lock`; it is not a database. YAML is loaded as data only; aliases, duplicate keys, unsupported schemas, unknown fields, invalid layouts, and duplicate identities are rejected. Writes use a temporary file in the same directory, file flush/fsync, and atomic replacement. Unexpected storage errors are reported without claiming success; reload to inspect state if a filesystem error occurred during commit.

Recovery is an Administrator task — see [Backup and recovery (Administrator tasks)](#backup-and-recovery-administrator-tasks) below. History is retained indefinitely in this milestone. Runtime configuration and history are excluded from source control by `.gitignore`.

## Backup and recovery (Administrator tasks)

Backup and recovery are Administrator tasks performed on the machine; none of them is a web action. Both recovery procedures were drilled end-to-end in the [deployment verification](reports/deployment_verification.md) (Step 4).

**Backup.** Back up the *entire configuration folder* — `state.yaml`, `history/` (all replaced snapshots), `session_secret.key`, and `.write.lock` — to storage off the machine, for example:

```sh
cp -a config /backup/hop-config-$(date +%F)
```

Backing up only `state.yaml` loses history; losing `session_secret.key` signs out every session and can strand the setup form. Repeat after any significant change set (new project, membership change, password reset). Frequency is Administrator policy, not a tool setting.

**Restore from a history snapshot** — for a corrupted or bad `state.yaml` (Administrator):

1. Stop HOP.
2. Preserve the damaged file: `mv config/state.yaml config/state.yaml.pre-corruption`.
3. Choose the newest acceptable snapshot. `history/revision-NNNNNN.yaml` names the *replaced* state; the live `state.yaml` holds the current revision and is not in `history/` until it is next replaced.
4. Copy it over: `cp config/history/revision-NNNNNN.yaml config/state.yaml`.
5. Restart, sign in, and verify the restored revision and that users/projects are intact. Restoration is a whole snapshot: anything saved after that snapshot is rolled back.

**Last-resort offline sole-Administrator recovery** — the sole Administrator cannot sign in (forgotten password or lockout) and no second Administrator exists (Administrator):

1. Stop HOP.
2. Rewrite the Administrator's credential record directly in `state.yaml`, mirroring `AdminService.reset_password` exactly: fresh scrypt credential, `session_epoch` +1 (revokes every session), lockout cleared, `updated_at` stamped, state re-validated. Use the installation's Python:

```python
# Adjust the path, username, and password before running.
import os, tempfile
from datetime import datetime, timezone
import yaml
from hop.credentials import hash_password, new_lockout
from hop.config_repository import validate_state

path = 'config/state.yaml'
with open(path) as f:
    state = yaml.safe_load(f)
record = next(u for u in state['users'] if u['username'] == 'admin')
record['credentials'] = hash_password('NEW-PASSWORD')
record['session_epoch'] = int(record.get('session_epoch', 0)) + 1
record['lockout'] = new_lockout()
record['updated_at'] = datetime.now(timezone.utc).isoformat()
validate_state(state)
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)))
with os.fdopen(fd, 'w') as f:
    yaml.safe_dump(state, f, sort_keys=False)
os.replace(tmp, path)
```

3. Restart and sign in with the new password. The old password is refused and the lockout is gone. The revision is unchanged — credential surgery is not a new save.

**Session-secret operations** (sign out every session, or a malformed/missing key) remain as described under [Sign-in and verified users](#sign-in-and-verified-users).

## Upgrading HOP

Upgrading an existing configuration to a newer HOP build is an Administrator machine task. The configuration format is forward-compatible — older files (schema v1/v2) load and work under current code — so an upgrade is a source-and-dependency update, not a data migration. There is no `hop` command for it; the procedure is manual.

1. **Back up first.** Back up the *entire configuration folder* (see [Backup and recovery](#backup-and-recovery-administrator-tasks)). This is the only supported way to go back.
2. **Stop the server** (Ctrl+C, or stop the autostart unit).
3. **Update the source** — `git pull` on the checkout, or replace the tree with the new version.
4. **Update the dependencies** in the same virtual environment:

   ```sh
   .venv/bin/python -m pip install --upgrade pip
   .venv/bin/pip install -r requirements-lock.txt
   .venv/bin/pip install -e .
   ```

   The editable reinstall re-binds `hop`/`hop-admin` to this installation's Python. If the checkout or venv moved, regenerate the shell wrappers (`hop init bash|zsh|tcsh|powershell`).
5. **Start and verify.** Run `hop-admin`, then confirm: web sign-in works, `hop projects` lists the projects, `hop check <project>` is clean, one navigation (`hop <project>` then `hop leave`) applies and restores, and the version output matches the new build.
6. **Record it.** Note the date, version, and the configuration's resulting `schema_version` and `revision`. The version never decreases; the first write over a legacy file bumps it forward and snapshots the prior state to `config/history/`.

**Downgrade.** Stop the server, copy the backed-up configuration folder back over `config/`, and restart. Older builds hard-reject newer schemas with `Unsupported configuration schema version`, so an old binary pointed at a file saved by a newer one fails closed rather than corrupting data; the backup is the only supported way back.

## Scope

Implemented: local forms, templates/customization, preview, validation, YAML persistence, conflict handling, archives, snapshot history, explicit directory preview/creation through web, Python API, and CLI, verified-user sign-in with sessions, lockout, and per-user password set/change/reset, and per-project roles and membership. See [the directory creation guide](provisioning_readme.md).

Deferred: per-asset permissions, group management, Supervisor/Lead divergence, Houdini Package authoring, and OS ownership changes. Houdini Packages remain the only permitted future custom-path mechanism; this app does not configure Houdini paths.

## Verification

```sh
.venv/bin/python -m pytest -q
```

Tests use temporary folders and cover persistence/reload, no production writes, immutable/reserved identities, archival, layout validation/isolation, concurrent saves, failed commits, malformed YAML, browser form endpoints/CSRF, verified-user sign-in, lockout, session revocation, password set/change/reset, and per-project role guards, membership, and shell access gating.

Interactive browser checks use an isolated configuration directory, not the user's actual `config/`. See `reports/phase1-verification.md` for the checked workflows, `reports/verified_user_verification.md` for the verified-user milestone, `reports/roles_verification.md` for the roles milestone, and `reports/password_reset_verification.md` for the password reset item, `reports/deployment_verification.md` for the deployment verification, and `reports/windows_verification.md` for the Windows-native milestone.

## Context exports (Phases 3 and 4)

Project layouts now include an **Environment export mappings** editor for variable names, relative directories, and project, selected/shared workspace, episode, sequence, shot, asset-task, and shot-task contexts. Use `.` for a context root. Optional episode/sequence/task directory groups can be configured alongside the existing groups; new groups start empty. Rows can be reordered to control precedence within a context. Saving changes YAML only. Existing configurations without mappings use defaults. See the [resolution guide](resolution_readme.md) for mapping rules, Python usage, and the JSON CLI.

## Literal environment settings (Phase 5)

Project layouts now include **Literal environment settings** for exact variable/value pairs by context. Specific contexts override parent settings; later rows win within a context. Values are not expanded or executed. Identity/directory exports, shell controls, PATH, and Houdini configuration names are reserved. These settings apply on the next interactive hop, not when saved. See the [shell guide](shell_readme.md) for supported shells, setup, PATH ownership, and `hop leave`.

## Adoption and compatibility

See the [migration and recovery guide](migration_readme.md) for existing-project registration and the read-only `hop check PROJECT` audit. Navigation is implemented; see the [shell guide](shell_readme.md).
