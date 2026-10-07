# HOP

HOP configures production projects, creates their directory structures through explicit previews, and resolves/navigates project, asset, episode, sequence, shot, and task contexts. A local Administrator web interface stores configuration in YAML beside the source. No database is required.

## Install and run on macOS

Use a source checkout and a virtual environment. Python 3.9+ is declared; the verified interpreter is Python 3.9.6 on macOS 26.6.2. Other Python versions, Linux, Windows, and DCC-hosted Python environments are unverified. The implementation uses POSIX filesystem operations and `fcntl`; Windows is not currently a supported runtime. On a Windows development machine, run the test suite inside WSL (for example `wsl -e bash -lc 'cd /mnt/d/BIONIC/HOP && .venv/bin/python -m pytest -q'`) rather than natively. No installable distribution is supplied.

From the checkout directory, in Bash or zsh:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m pytest -q
.venv/bin/hop-admin
```

Open [HOP Administrator](http://127.0.0.1:8765). Keep the server local; authentication and role enforcement are future work. Ctrl+C stops the server. Configuration defaults to `config/state.yaml` beside `src/`, regardless of the launch working directory. The first successful save creates it. Back up the entire configuration folder, including history.

For a separate configuration, use `.venv/bin/hop-admin --config-dir /absolute/config`. Pass the same `--config-dir` to CLI commands; for sourced shell wrappers, `HOP_CONFIG_DIR` also selects it.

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
source shell/hop.zsh
hop demo -seq 2 -sht 10
hop leave
```

Source the matching script for your shell. For later zsh sessions, manually add `source /absolute/path/to/HOP/shell/hop.zsh` to `.zshrc`. HOP never edits startup files. Regenerate the scripts whenever the checkout or virtual environment moves. `hop leave` restores the managed environment and keeps the current directory.

## Guides

- [Administrator configuration](admin_readme.md)
- [Directory creation API and CLI](provisioning_readme.md)
- [Resolution API and JSON CLI](resolution_readme.md)
- [Bash, zsh, and tcsh setup and environment ownership](shell_readme.md)
- [Existing-project registration, compatibility audit, migration, and recovery](migration_readme.md)
- [Implementation plan](planning/planning.md) and [Phase 6 verification](reports/phase6-verification.md)
- [Legacy shell reference documentation](legacy_reference/readme.md) and [legacy directory-builder documentation](legacy_reference/core_fs_readme.md)

The original files in `legacy_reference/` are reference inputs, not launch scripts for this implementation. Executable hooks, verified users/additional roles, Houdini Package authoring, and real network-share verification remain deferred. Houdini Packages are the only allowed future mechanism for Houdini custom-path activation.
