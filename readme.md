# HOP

HOP configures production projects, creates their directory structures through explicit previews, and resolves/navigates project, asset, episode, sequence, shot, and task contexts. A local Administrator web interface stores configuration in YAML beside the source. No database is required.

## Install and run

Use a source checkout and a virtual environment. Python 3.9+ is declared; the verified interpreters are Python 3.9.6 on macOS 26.6.2, Python 3.14.4 on Ubuntu 26.04.1 under WSL (deployment verification), and Python 3.14.3 on Windows 11 (Windows milestone drill). **Windows 10/11 is a supported native runtime** for the HOP core, CLIs, the Admin app, and the PowerShell shell (see [Windows verification](reports/windows_verification.md)); WSL remains a supported alternative on Windows machines, not a deprecated one. Two Windows caveats: the directory-creation security guarantee is weaker than on POSIX (see the [provisioning guide](provisioning_readme.md)), and cmd.exe is deferred — PowerShell is the Windows shell. DCC-hosted Python environments remain unverified. No installable distribution is supplied.

From the checkout directory, in Bash or zsh (macOS/Linux/WSL):

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m pytest -q
.venv/bin/hop-admin
```

On Windows (PowerShell or cmd), the same steps with the venv's Scripts directory:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-lock.txt
.venv\Scripts\python -m pip install --no-deps -e .
.venv\Scripts\python -m pytest -q
.venv\Scripts\hop-admin
```

Throughout these docs, `.venv/bin/<tool>` and `.venv\Scripts\<tool>` (or `<tool>.exe`) are the same command on the two platforms.

On Ubuntu/WSL, the `python3-venv` package must be present (`sudo apt install python3-venv`); if it is unavailable, create the venv with `python3 -m venv --without-pip` and bootstrap pip with `get-pip.py`.

Dev notes: CI (`.github/workflows/ci.yml`) runs the full suite on ubuntu-latest, macos-latest, and windows-latest with CPython 3.13. Platform-specific tests are capability-gated by live probes in `tests/conftest.py` (symlink creation, shell-interpreter presence), never by platform checks: capability skips are reported in the pytest summary, and a symlink gate firing on a POSIX host fails the run so a broken probe cannot mask regressions.

Open [HOP Administrator](http://127.0.0.1:8765). Keep the server local: this is a local control for a shared workstation, not protection against a hostile local user. Verified-user sign-in (local passwords, lockout, sessions) and role enforcement (Administrator plus per-project Supervisor/Lead/Artist) are implemented. Ctrl+C stops the server. Configuration defaults to `config/state.yaml` beside `src/`, regardless of the launch working directory. The first successful save creates it. Back up the entire configuration folder, including history.

For a separate configuration, use `--config-dir` with an absolute path (`.venv/bin/hop-admin --config-dir /absolute/config`; on Windows a UNC path such as `--config-dir \\server\share\config` works too). Pass the same `--config-dir` to CLI commands; for sourced/dot-sourced shell wrappers, `HOP_CONFIG_DIR` also selects it.

## Deployment

Verified by the deployment milestone (October 6, 2026; see [the report](reports/deployment_verification.md)):

- **Supported targets:** macOS, Ubuntu 24+ and similar distros, WSL3+ (Ubuntu-based WSL distros), and Windows 10/11 native (core, CLIs, Admin app, PowerShell shell — drilled on Windows 11; caveats above). WSL stays offered as the Windows alternative.
- **Model:** one OS account runs the server; one user per machine; one Administrator at a time. Multi-user concurrency and concurrent-admin scenarios are outside the supported model.
- **Install:** source checkout, virtual environment, `requirements-lock.txt`, editable install (above). On Ubuntu/WSL, install `python3-venv` first (or use the `--without-pip` + `get-pip.py` fallback).
- **Run:** `hop-admin` in a terminal (Ctrl+C stops it), or an optional login autostart — a systemd user unit on Ubuntu 24+, a login item on macOS, or a scheduled task at logon / Startup-folder shortcut on Windows. Autostart is optional, documented, and not implemented by HOP.
- **Port:** `127.0.0.1:8765` is the goal. If the port is taken, `hop-admin` exits non-zero with a diagnostic that names the port and suggests another (for example `hop-admin --port 8766`); it never auto-picks.
- **Configuration location:** external via `--config-dir` (server and CLIs) or `HOP_CONFIG_DIR` (sourced shell wrappers); the default is `config/` beside the source.
- **Shell:** per-user rc files (PowerShell: `$PROFILE`). Generate the wrapper with `hop init bash|zsh|tcsh|powershell` and source/dot-source it from your own startup file; HOP never edits startup files.
- **Network shares:** a project root may live on a mounted share — a UNC path on Windows builds, a mount point on POSIX. The share must already be connected; HOP does not mount, reconnect, or verify mounts, and a configuration directory on an unreachable share fails closed with a diagnostic rather than starting fresh.
- **Backup:** the entire configuration folder (state, history, session secret). Frequency is an Administrator policy; restore-from-snapshot and last-resort recovery are drilled and documented in the [Administrator guide](admin_readme.md).
- **Deferred:** the `system_username` OS-account mapping and the upgrade/rollout path over existing configuration.

## First project

1. Add an active HOP user in Admin. The username is permanent; an optional unique OS-account mapping supports workspace selection.
2. Add a project with a permanent unique code, film/episodic type, and absolute root. Start from a template and customize padding, paths, task lists, directory exports, and literal environment settings. Saving configuration does not create production directories.
3. Open **Create directories**, preview the project scaffold, then explicitly apply. The root's parent must already exist. Preview and apply assets/shots/workspaces/tasks as needed. Asset tasks live directly under the asset by default; shot tasks live under its `build/` directory.
4. Inspect or audit the configured project:

```sh
.venv/bin/hop projects
.venv/bin/hop check demo
.venv/bin/hop resolve demo --sequence 2 --shot 10
```

These examples require a project with code `demo` and the requested existing contexts. For episodic projects add `--episode 1`.

Generate shell setup scripts with this installation's interpreter:

```sh
.venv/bin/hop init bash > shell/hop.bash
.venv/bin/hop init zsh > shell/hop.zsh
.venv/bin/hop init tcsh > shell/hop.tcsh
.venv/bin/hop init powershell > shell/hop.ps1   # Windows
source shell/hop.zsh
hop demo -seq 2 -sht 10
hop leave
```

Source the matching script for your shell; in PowerShell, dot-source it (`. shell/hop.ps1`). For later zsh sessions, manually add `source /absolute/path/to/HOP/shell/hop.zsh` to `.zshrc`; in PowerShell, add the matching `. "C:\absolute\path\to\HOP\shell\hop.ps1"` line to your `$PROFILE`. HOP never edits startup files. Regenerate the scripts whenever the checkout or virtual environment moves. `hop leave` restores the managed environment and returns you to the directory you were in before the hop.

## Guides

- [Administrator how-to — example steps for all Admin actions](admin_how_to.md)
- [User how-to — example steps for all user actions](user_how_to.md)
- [Administrator configuration](admin_readme.md)
- [Directory creation API and CLI](provisioning_readme.md)
- [Resolution API and JSON CLI](resolution_readme.md)
- [Bash, zsh, tcsh, and PowerShell setup and environment ownership](shell_readme.md)
- [Existing-project registration, compatibility audit, migration, and recovery](migration_readme.md)
- [Verification reports](reports/) — [deployment](reports/deployment_verification.md), [roles](reports/roles_verification.md), [password reset](reports/password_reset_verification.md), [network share](reports/network_share_verification.md), [Windows](reports/windows_verification.md), Phases 1–6
- [Implementation plan](planning/planning.md)

The original files in `legacy_reference/` are reference inputs, not launch scripts for this implementation. Executable hooks and Houdini Package authoring remain deferred. Houdini Packages are the only allowed future mechanism for Houdini custom-path activation.
