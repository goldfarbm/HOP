# HOP User — how-to (example steps)

Example steps for every user action: one-time shell setup, your own-account web actions, and shell navigation. The [shell guide](shell_readme.md) explains the rules; Admin-only actions live in [admin_how_to.md](admin_how_to.md).

Examples use a film project with code `demo` (add `--episode 1` for episodic projects) and your OS account on this machine.

## One-time: set up your shell

1. Generate the wrapper bound to the HOP installation's Python (regenerate if the checkout or virtual environment moves):

   ```sh
   .venv/bin/hop init bash > ~/hop.bash     # or zsh, or tcsh
   ```

   On Windows, generate the PowerShell wrapper and dot-source it:

   ```powershell
   .venv\Scripts\hop init powershell > $HOME\hop.ps1
   . $HOME\hop.ps1
   ```

2. Source it now: `source ~/hop.bash` (PowerShell: `. $HOME\hop.ps1`).
3. Add the same line to your own startup file (`~/.bashrc`, `~/.zshrc`, `~/.tcshrc`, or your PowerShell `$PROFILE`). HOP never edits startup files — this is a manual, per-user step.

## Web: sign in and manage your own account

1. Sign in at <http://127.0.0.1:8765> with the username and password your Admin gave you (or set yourself below).
2. On your account page, the password section offers:
   - **No password yet?** **Set a password** — new + confirm.
   - **Has one?** **Change password** — current + new + confirm. This is the only self-service path.
   - **Forgot it?** Ask your Admin to reset it — a user can never reset their own account.
3. Sign out when done.

What a non-Admin can do in the web interface: see the projects they belong to (overview and project pages), preview directory creation, and — if they are Supervisor/Lead of that project — manage its membership and apply directory creation. Creating users or projects, archival, password reset, and backup are Admin-only — see [admin_how_to.md](admin_how_to.md).

## Your OS-account mapping (set by your Admin)

Your account has an optional **OS-account mapping**: the OS login name your Admin ties to your HOP account on a machine. It is not a password, and you cannot set or change it — an Admin does.

- When you run `hop` as the OS account that matches your mapping (exactly — an exact, case-sensitive string match on every platform, Windows included), HOP selects **your** workspace instead of the shared one.
- With no mapping — or no unique match for your OS login — `hop` uses the **shared workspace** and prints: `No unique active OS-account mapping; shared workspace fallback is available.` That is configuration state, not an error; your shell still works.
- The mapping only chooses the workspace; it grants no project access and changes no file ownership.

## Shell: enter a project context

```sh
hop demo                        # enter the project root
hop demo chr 1                  # asset context (type chr, number 1)
hop demo chr 1 --username alex  # that user's workspace
hop demo 2 10                   # sequence 2, shot 10
hop demo -seq 2 -sht 10 --task lighting
hop demo e 1 2 10 --task lighting       # episodic: episode 1, sequence 2, shot 10
hop enter demo                  # when `demo` collides with a command name
hop leave                       # restore the pre-hop environment and return to your previous directory
```

Inside a context you get `PROJ_DIR`, `PROJECT_NAME`, `CONDOR_PROJECT_NAME`, the project's PATH and exported/literal environment settings. `hop leave` removes the HOP-managed parts and returns you to the directory you were in before the hop. If that directory was deleted in the meantime, `hop leave` fails and changes nothing.

## Shell: inspect (read-only)

```sh
hop projects                                  # your projects
hop resolve demo --sequence 2 --shot 10       # one context (JSON)
hop check demo                                # configuration audit (JSON)
hop assets demo
hop episodes demo
hop sequences demo --episode 1
hop shots demo --episode 1 --sequence 2
```

These never write. Exit codes: 0 ok, 1 error, and 2 for `check` when the audit reports incompatibility.

## Use a different configuration directory

- Per shell session: `export HOP_CONFIG_DIR=/absolute/config` before running `hop …` (PowerShell: `$env:HOP_CONFIG_DIR = 'C:\path\to\config'`)
- Per command (wrapper form): `hop --config-dir /absolute/config demo`
- Raw CLI: `.venv/bin/hop --config-dir /absolute/config projects` (Windows: `.venv\Scripts\hop --config-dir C:\path\to\config projects`; a UNC path also works if the share is connected)

## Diagnostics you may see (expected)

- `Configured directory missing; export omitted` — a configured directory has not been created yet; its export is skipped, nothing else is affected.
- `No unique active OS-account mapping; shared workspace fallback is available.` — your account has no unique OS-account mapping; the shared workspace is used.

Both describe configuration state, not errors in your shell.

## Boundaries

One user per machine; local-only tooling. If you need an action the interface does not offer (create users/projects, archive, reset a password, backup/restore), ask your Admin — see [admin_how_to.md](admin_how_to.md).
