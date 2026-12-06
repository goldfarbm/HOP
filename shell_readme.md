# HOP shell integration — Phase 5

HOP supports Bash, zsh, tcsh, and PowerShell. Source the matching script (dot-source for PowerShell) to enable the interactive `hop` command in that terminal session. No startup files are edited automatically. All four shells accept the same commands and the same environment contract; the examples below use POSIX conventions, and the PowerShell notes call out the differences.

## Start a session

From this checkout, use the command for your shell:

```sh
# Bash
source /Users/goldfarb/Desktop/HOP/shell/hop.bash

# zsh
source /Users/goldfarb/Desktop/HOP/shell/hop.zsh

# tcsh
source /Users/goldfarb/Desktop/HOP/shell/hop.tcsh

# PowerShell (Windows) — dot-source, from the checkout or any directory
. "C:\Dev\HOP\shell\hop.ps1"
```

These generated scripts are bound to this checkout's virtual-environment Python. If the checkout or virtual environment moves, regenerate the scripts from the new installation:

```sh
.venv/bin/hop init bash > shell/hop.bash
.venv/bin/hop init zsh > shell/hop.zsh
.venv/bin/hop init tcsh > shell/hop.tcsh
```

```powershell
.venv\Scripts\hop init powershell > shell\hop.ps1
```

Use `source` — dot-source (`. `) in PowerShell — not execution in a child process: only a sourced wrapper can change the current terminal's directory and environment. Initialization defines the wrapper but does not activate a project or change PATH. If PowerShell's execution policy blocks the script, allow locally created scripts for your user (for example `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`); that is an OS setting HOP neither sets nor needs beyond this.

For automatic setup in new terminals, manually add the matching absolute `source` line to `.bashrc` (or your Bash login startup configuration), `.zshrc`, or `.tcshrc`, or the matching dot-source line to your PowerShell `$PROFILE`. This is optional. HOP does not edit any of those files.

## Commands

The same commands work in every supported shell, including all forms below, which resolve the same film shot and apply its environment:

```sh
hop demo --sequence 2 --shot 10
hop demo -seq 2 -sht 10
hop demo 2 10
```

For episodic projects, specify the episode explicitly:

```sh
hop demo 2 10 --episode 1
hop demo -seq 2 -sht 10 --episode 1 --task lighting
```

Project and asset commands are also supported:

```sh
hop demo
hop demo chr00001 --username alex
hop demo chr 1
hop demo chr00001 --task model
hop leave
```

Two numeric positional arguments mean sequence and shot. An asset type followed by a number retains its asset meaning. Duplicate selectors, including a long/short combination, are errors. The existing `o`/`obj`, `e`/`epd`, and `s`/`seq` forms remain supported.

Inspection commands stay read-only and print JSON:

```sh
hop resolve demo --sequence 2 --shot 10
hop projects
hop check demo
hop assets demo
hop episodes demo
hop sequences demo --episode 1
hop shots demo --episode 1 --sequence 2
```

If a project code is also a command name such as `leave` or `projects`, use `hop enter PROJECT` to request interactive activation explicitly. To select a different configuration, put `--config-dir /absolute/config` before the project/command, or set `HOP_CONFIG_DIR` in the terminal. The default remains the configuration folder beside the source.

The executable `.venv/bin/hop` alone (`.venv\Scripts\hop.exe` on Windows) remains an inspection/initialization CLI; interactive activation is supplied by the sourced wrapper.

## Applying and leaving contexts

HOP resolves and validates the entire request first. Errors return a nonzero status without changing the caller's directory, environment, or HOP state. Diagnostics go to stderr; generated application commands travel through a private temporary file, not stdout. The file is removed after normal success or failure.

On success, the wrapper changes to the existing destination, restores variables no longer managed, assigns the new values, updates PATH, and records ownership. Original **exported environment** values are remembered when HOP first manages each variable, including the distinction between absent and empty values. Switching contexts restores values HOP no longer manages. Unrelated variables are preserved.

`hop leave` restores all still-managed original values, removes HOP-owned PATH entries and session state, and returns you to the directory you were in when the current context was entered. If that directory no longer exists, leave fails and changes nothing. Repeated leave is harmless. Leave does not need the project configuration to remain present or valid. Session state is stored in the exported `_HOP_STATE_V1` variable, never in project YAML; it is inherited by child shells, whose changes do not affect their parent. Do not edit this internal variable. Invalid state fails closed; use a fresh shell to start a new session.

Bash/zsh reject a hop before changing directories if it would overwrite a readonly, non-exported, or specially typed variable. Export or unset a conflicting shell-local variable first. This avoids treating a shell-local value as an absent environment value. Tcsh's ordinary shell variables are separate from `setenv` values. PowerShell applies through a gated `Set-Location` (a failed `cd` changes nothing, mirroring bash's `cd` gate), and its variables travel base64-encoded through the transport file so multi-line literal values survive byte-exact.

The wrapper checks for a failed `cd` before applying assignments. Shell execution is not a filesystem transaction: later filesystem changes, interruption, or custom shell behavior can still affect application. HOP does not execute legacy environment files or provide rollback for arbitrary user shell hooks/aliases.

## PATH ownership

HOP uses the actual enabled and existing `<project>/bin` directory, independently of optional BIN_DIR export customization. If its exact path is absent, HOP prepends it and records ownership. If it is already present, HOP preserves that entry and its position without claiming ownership or adding a duplicate.

Switching projects or leaving removes only the entry HOP inserted. Other entries, including user additions during the session and pre-existing duplicates, remain untouched. If users manually duplicate an owned entry, HOP removes its first exact occurrence; shell PATH strings contain no provenance for distinguishing identical copies. Project bin paths containing `:` cannot be represented as one PATH component and cause activation to fail without changes. On Windows builds PATH components are separated by `;` instead; a drive-absolute or UNC bin path is a valid component and a `;` inside a path is refused, leaving activation unchanged.

## Literal environment settings

In the project layout editor, open **Literal environment settings**. Add a variable, its exact value, and a context. The editor supports row reordering and removal. Saving stores `layout.environment_settings` in YAML without applying anything to the terminal.

Names start with an uppercase letter and use uppercase letters, digits, and underscores, up to 100 characters. Reserved-name checks (identity/directory exports, shell controls, and the rest of the reserved list below) are case-insensitive on Windows builds, because Windows environment-variable names are case-insensitive; POSIX builds stay case-sensitive. Values may be empty or contain spaces, quotes, dollar signs, backticks, and line breaks; they are transferred literally. No expansion or executable expressions occur. Values are limited to 8,192 characters and cannot contain NUL. There are at most 300 settings; encoded session-restoration state is limited to 64 KB.

Applicable context precedence is project → selected workspace → shared workspace → episode → sequence → shot → asset task → shot task. Later rows win within a context. Parent settings are inherited. Identity/directory exports, PATH, HOP internal names, shell startup/prompt controls, Python/loader controls, and Houdini configuration names are reserved. Use directory mappings for directory exports and future Houdini Packages for Houdini custom paths.

Old configuration snapshots without `environment_settings` behave as an empty list. Reading does not rewrite them; saving through the editor persists the displayed settings.

See the [resolution guide](resolution_readme.md), [Admin guide](admin_readme.md), and [verification report](reports/phase5-verification.md).

The read-only `check` command reports layout mismatches and returns status 2 when mismatches are found. See the [migration guide](migration_readme.md) for its scope and report fields.
