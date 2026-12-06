# Windows milestone — Step 4 report: PowerShell shell integration

Machine: Windows primary dev box, `D:\Dev\HOP`, branch `main`, commit pending.
Interpreter: `.venv` (Python 3.14). Suite: `.venv\Scripts\python.exe -m pytest`.

Interpreters present on this box (drill evidence, per plan): **pwsh 7.7.0** and
**Windows PowerShell 5.1.26100.9818**. The integration harness prefers `pwsh`
(`HOP_TEST_SHELL_EXE` forces either); all render/initialization output is
5.1-compatible ([Text.Encoding]::UTF8 / [Convert]::FromBase64String,
`Set-Location -LiteralPath`, `Remove-Item Env:\`, utf-8-sig transport).

## Scope delivered

1. **`environment.py`** — `shell_reserved`/`literal_reserved` compare case-insensitively
   on Windows builds (decision 8): Windows env names are case-insensitive, so a literal
   setting named `path`, `Hfs`, `ps1`, etc. must be refused on Windows builds. The gate
   reads `os.name` at call time, so both dialects are testable on any host.
2. **`shell_integration.py`**
   - `quote(value, 'powershell')`: single-quoted literal with doubled `'`; NUL rejected.
   - `_valid_path_entry()` / `_valid_cwd()`: platform gates — on Windows builds a
     drive-absolute or UNC entry/cwd is accepted and `;`-injection rejected; the `:` of
     a drive letter is a legal character inside a Windows PATH component (decision 5).
   - `transition()`: PATH split/join via `os.pathsep` (was hard-coded `:`).
   - `render(..., 'powershell', ...)`: `Set-Location -LiteralPath ... -ErrorAction
     SilentlyContinue` inside an `if ($?)` cd-gate — the mirror of bash's
     `builtin cd` gate; unsets via `Remove-Item -LiteralPath Env:\NAME`; assignments
     via `${env:NAME} = ...`; `$hopApplied` terminator tells the wrapper whether the
     gate passed (nothing applies when it fails — same contract as bash/tcsh).
   - **Values travel base64** (`[Text.Encoding]::UTF8.GetString(
     [Convert]::FromBase64String('...'))`), decoded at apply time. Found by live
     session testing: PowerShell's parser normalizes a raw LF inside a string literal
     to CRLF, so a single-quoted literal cannot carry a multi-line config value; the
     base64 transport is byte-exact for any non-NUL content (NUL still rejected).
   - `initialization('powershell')`: dot-sourceable `$PROFILE` file defining a `hop`
     function. Transport file in `$env:TEMP` (replaces `/usr/bin/mktemp`); result in
     `$global:LASTEXITCODE`; an empty transport (help/inspection) means "nothing to
     apply" and succeeds, mirroring sourcing an empty file.
3. **`cli.py` / `shell_cli.py`** — `powershell` added to both `choices` sets; the
   transport file is written `utf-8-sig` on Windows builds (PowerShell 5.1 reads
   BOM-less `.ps1` as ANSI; pwsh 7 accepts the BOM). POSIX encoding untouched.
4. **`tests/test_shells_powershell.py`** — 32 passed:
   - unit tests (14) run on any host: build fixtures patch `os.name`/`os.pathsep` so
     both dialects are exercised everywhere (reserved-name case policy, quote
     literalness, render gate/ordering/base64/NUL, transition pathsep + entry
     validation, cwd/read-state dialects);
   - integration tests (4, skip when no pwsh/Windows PowerShell present) drive real
     sessions through a nasty-literal fixture (quotes, `$`, backtick, `!history \!`,
     newline, tab, trailing spaces): full enter → switch → failed-resolution →
     switch-back → leave → leave-again round-trip; leave-to-pre-hop-cwd; leave
     refuses a deleted origin (fails, changes nothing, stays put); inactive
     leave/help and a directly-sourced stale file with a dead destination applies
     nothing.

## Bugs found by live-session testing (fixed)

- **`if (& python ...)` tests stdout, not the exit code** — stdout is empty by
  contract (diagnostics go to stderr), so every session would fail. The wrapper now
  tests `if ($LASTEXITCODE -eq 0)`; a unit test pins this.
- **PowerShell LF→CRLF literal normalization** (above) — base64 value transport.
- **Store-installed pwsh alias injects its package dir into `$env:PATH` at startup**
  (Windows PowerShell 5.1 does not) — a harness artifact, not product behaviour; the
  test script now sets `$env:PATH` from inside itself.
- **Windows locks the OS process cwd**: pwsh keeps the subprocess start directory
  locked for its lifetime even after `Set-Location`, so a mid-session
  `Remove-Item` of the start dir fails with a sharing violation. The harness now
  starts pwsh at `tmp_path` and moves the *PowerShell* location (which is what the
  `hop` function reads) to the origin dir.

## Test-side update outside the new file

- `tests/test_shells.py::test_pure_transition_restores_absent_and_empty_path` — the
  invalid bin-path entry now carries `os.pathsep` instead of a hard-coded `:`; on
  Windows builds `:` is a legal character in a drive-absolute PATH component
  (windows_plan decision 5), so the old POSIX-only literal is no longer invalid
  there. Intent unchanged: a PATH entry containing the build's separator is refused.

## Suite

`.venv` **41 failed / 269 passed / 0 errors / 2 skipped** — failure set verified
**byte-identical** to the Step 3 baseline via stash-and-rerun diff (41 = the
classified Steps 4/6 backlog: bash/zsh/tcsh session tests needing a POSIX shell,
symlink-privilege, and chmod `st_mode` cases). The +32 passes are exactly the new
PowerShell test file.
