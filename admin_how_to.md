# HOP Administrator — how-to (example steps)

Example steps for every Admin action. Web actions use the local interface at `http://127.0.0.1:8765` (or your chosen `--port`); backup and recovery are machine tasks. The [Administrator guide](admin_readme.md) explains rules and behavior — this file is the step-by-step reference.

Examples use an Administrator account `admin`, artist users `alice` and `bob`, and a film project with code `demo`. Codes and usernames must begin with a lowercase letter and contain lowercase letters, numbers, underscores, or hyphens (up to 64 characters).

## Start and stop the server

1. Start (defaults: port 8765, configuration folder beside the source):

   ```sh
   .venv/bin/hop-admin
   ```

   Then open <http://127.0.0.1:8765>.
2. Different port and/or external configuration directory:

   ```sh
   .venv/bin/hop-admin --port 8766 --config-dir /absolute/config
   ```
3. Port already taken: the command exits non-zero, names the port, and suggests an alternative, for example `hop-admin --port 8766`. It never picks a port for you.
4. Stop: Ctrl+C.

Optional login autostart (documented optional; not implemented by HOP): a systemd user unit on Ubuntu 24+, a login item on macOS, or a scheduled task at logon / Startup-folder shortcut on Windows running `hop-admin`. Keep it single-user — exactly one OS account runs the server.

## First-run setup (one-time)

1. Open <http://127.0.0.1:8765> — until the session secret exists, `/` redirects to the setup form (`/setup`).
2. Enter username (for example `admin`), display name, password, and confirm; submit.
3. This creates the first Administrator, signs the session in, and writes `config/session_secret.key`. `/setup` then returns 404 for this configuration — it cannot be reused.

## Sign in and sign out

1. Sign in: username + password at <http://127.0.0.1:8765/login>.
2. Five failed sign-ins lock the account for 15 minutes; the sign-in page shows the unlock time in UTC.
3. Sign out: click **Sign out** on any page.

## Users

### Create a user

1. Open `/users/new`.
2. Enter username (permanent), display name, optional contact email, optional OS-account mapping (verification deferred), and role — User (default) or Administrator.
3. Save. The account starts without a web password (shell-only is fine); give it one below if it will use the web interface.

### Edit a user

1. Open `/users/<id>` from the users listing.
2. Change display name, email, OS-account mapping, or role. The username cannot be changed.
3. Save.

### Set / clear / reassign the OS-account mapping

The **System username** field is the OS-account mapping (the OS login name on the machine where `hop` runs). See [Administrator guide — OS-account mapping](admin_readme.md#os-account-mapping) for the rules.

1. **Set** — open `/users/<id>`, enter the exact OS login name in **System username**, save. Case-sensitive; unique across active users.
2. **Clear** — open `/users/<id>`, blank out **System username**, save. The user then resolves to the shared workspace.
3. **Reassign** — clear it on the current holder (step 2), then set it on the new user (step 1). Saving the same value on a second active user is rejected: `System username is already mapped to active user '<holder>'; unmap it there first or choose another account.` Clear it there (or archive that user) first.

### Set a password (account has none)

On `/users/<id>`, in the password section: new password + confirm, then submit.

### Change a password (account has one; the owner or an Admin)

On `/users/<id>`: current + new + confirm, then submit. This is the only self-service path.

### Reset a password (Admin only, any account including your own)

On `/users/<id>`: new + confirm, then submit. No current password is needed. The reset signs out every session for that account and clears its lockout.

### Archive a user

1. Open `/users/<id>`, choose **Archive**, and confirm on the archive page.
2. The user stays visible in the Archived tab, read-only; the username stays reserved.

## Projects

### Create a project

1. Open `/projects/new`.
2. Enter name, permanent code (for example `demo`), type (film or episodic), and the absolute root directory — **Browse…** on macOS or Windows, or type it (on Windows builds a UNC path such as `\\server\share\project` is also valid; the share must already be connected). The root's parent must already exist.
3. Choose the starter template and customize: asset types, tasks, naming patterns, padding, optional directory groups, relative paths, environment export mappings, and literal environment settings.
4. Save — configuration only; no production directories are created.

### Edit a project

1. Open `/projects/<id>` from the projects listing.
2. Edit the same fields. Changing the type/template asks before replacing the layout's customizations.
3. Save.

### Inspect starter templates

Open `/templates` to view Film — Default and Episodic — Default. The starters are read-only; customize the project's own layout after creation.

### Manage project membership

1. Open `/projects/<id>/members` (an Admin, or the project's Supervisor/Lead).
2. Assign each active user a project role — Supervisor, Lead, or Artist — or leave them out.
3. Save. Saving **replaces the whole list**; an empty list removes all memberships.

### Create production directories

1. Open `/projects/<id>/directories` (any member can preview).
2. Choose a kind — project, asset, workspace, episode, sequence, shot, asset task, or shot task — and enter its identifiers (for example, asset: type, number, name, and task; shot: episode, sequence, shot, and task).
3. Submit **Preview** to review the plan. The plan is signed and expires after 30 minutes.
4. Submit **Apply** to create the directories — this requires an Admin or the project's Supervisor/Lead. The report lists what was created, skipped (already present), or failed.

### Archive a project

1. Open `/projects/<id>`, choose **Archive**, and confirm on the archive page.
2. The project stays visible in the Archived tab, read-only; its code stays reserved and members can no longer modify it.

## Backup (machine task)

Back up the *entire configuration folder* — `state.yaml`, `history/`, `session_secret.key`, `.write.lock` — to storage off the machine:

```sh
cp -a config /backup/hop-config-$(date +%F)
```

Repeat after any significant change set (new project, membership change, password reset). Frequency is Administrator policy, not a tool setting. Details: [Administrator guide — Backup and recovery](admin_readme.md#backup-and-recovery-administrator-tasks).

## Restore from a history snapshot (machine task)

For a corrupted or bad `state.yaml`:

1. Stop HOP.
2. Preserve the damaged file: `mv config/state.yaml config/state.yaml.pre-corruption`.
3. Choose the newest acceptable snapshot in `config/history/` (`revision-NNNNNN.yaml` names the state it replaces; the live `state.yaml` is not archived until it is next replaced).
4. `cp config/history/revision-NNNNNN.yaml config/state.yaml`.
5. Restart, sign in, and verify. Restoration is a whole snapshot — anything saved after it is rolled back.

## Last-resort offline sole-Admin recovery (machine task)

When the sole Admin cannot sign in (forgotten password or lockout) and no second Admin exists:

1. Stop HOP.
2. Rewrite the Admin's credential record in `state.yaml` — fresh scrypt credential, `session_epoch` +1 (revokes every session), lockout cleared, `updated_at` stamped, state re-validated — using the installation's Python:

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

## Session-secret operations (machine task)

- Sign out every session while keeping accounts: replace `config/session_secret.key` with a fresh 64-hex value (`python3 -c "import secrets;print(secrets.token_hex(32))"`), `chmod 600` it, and restart.
- Missing or malformed file: restore it from your configuration-folder backup, or replace its contents with a fresh 64-hex value (this signs out every session; sign-in itself still works).

## Upgrade HOP (machine task)

1. Back up the whole configuration folder: `cp -a config /backup/hop-config-$(date +%F)`.
2. Stop the server (Ctrl+C).
3. Update the source: `git pull` (or replace the tree).
4. In the venv: `.venv/bin/python -m pip install --upgrade pip && .venv/bin/pip install -r requirements-lock.txt && .venv/bin/pip install -e .` (re-binds `hop`/`hop-admin`; regenerate shell wrappers if the checkout/venv moved).
5. Start `hop-admin`; verify web sign-in, `hop projects`, `hop check <project>`, one `hop <project>`/`hop leave`, and the version output.
6. Note the date, version, and `schema_version`/`revision` (version never decreases).

**Downgrade:** stop the server, copy the backup back over `config/`, and restart. Older builds reject newer schemas (`Unsupported configuration schema version`); the backup is the only supported way back. Details: [Administrator guide — Upgrading HOP](admin_readme.md#upgrading-hop).

## Boundaries

Local control only — this guards a shared workstation against casual misuse, not a hostile local user. One OS account runs the server; one user per machine; one Administrator at a time. Windows 10/11 is a supported native runtime (WSL remains an alternative); project roots and the configuration folder may live on mounted network shares within the single-client boundary. Houdini/DCC hosting remains out of scope. See the [Administrator guide](admin_readme.md#scope) for full scope.
