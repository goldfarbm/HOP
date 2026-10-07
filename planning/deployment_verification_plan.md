# Plan: Deployment verification

## Owner-approved decisions (October 6, 2026)

| # | Decision |
|---|---|
| 1 | Target platforms: **WSL3+ (Ubuntu-based), Ubuntu 24+ and similar distros, macOS.** Windows is not supported (only as a WSL host). |
| 2 | **Creating the git repository is part of this milestone** (the repo did not exist before). |
| 3 | Service lifetime: **manual terminal or login autostart, both acceptable** (documented, not required). |
| 4 | **One OS account** runs the server. |
| 5 | **Port 8765 is the goal**; the install test must test the port and, if taken, **suggest another port**. |
| 6 | **One user per machine** — multi-user concurrency is not a supported scenario. |
| 7 | **Only one admin at a time** — concurrent-admin verification is out of scope. |
| 8 | `system_username` OS-account mapping: **deferred**. |
| 9 | Configuration lives **externally** via `--config-dir` / `HOP_CONFIG_DIR`. |
| 10 | **Backup is an Admin task**; backup frequency is an **Admin policy (documented)**; restore **must be drilled**. |
| 11 | Upgrade/rollout path over existing config: **deferred**. |
| 12 | Corrupted `state.yaml`: **restore from history snapshot, performed by the Admin**. |
| 13 | Shell integration: **per-user rc files**. |
| 14 | Acceptance workflows: not answered — see flag below. |
| 15 | Houdini/DCC-hosted verification and network shares: **out of scope** (confirmed). |
| 16 | Deliverable: **`reports/deployment_verification.md`**, like the other milestones. |
| 17 | Last-resort Admin recovery (sole Admin locked out / lost password): **offline — generate a new scrypt credential into `state.yaml`; document and drill it**. |

## In scope

1. **Git repository** — `git init`; `.gitignore` tidied (stray artifacts `nul`, `pip_out.txt`, `pip_show.txt`, and `legacy_reference/` added to ignore per owner decision, files left in place); initial commit of the clean tree. `config/` stays ignored (decision #9).
2. **Port behavior** — `hop-admin` already binds `127.0.0.1:8765` and accepts `--port`. New: if the port is taken, the tool exits non-zero with a clear diagnostic that **suggests another port** (no hang, no silent auto-pick).
3. **Fresh-install drill** — clean venv from `requirements-lock.txt`, editable install, full suite green, server start, first-run setup, standard workflow, per-user rc shell wiring, external config dir.
4. **Recovery drills** — (a) restore from history snapshot after `state.yaml` corruption; (b) offline last-resort sole-Admin credential recovery.
5. **Documentation** — deployment section in `readme.md`, Admin backup/restore/recovery procedures in `admin_readme.md`, decisions appended to `planning/planning.md`, and the report with drill evidence.

## Out of scope

- `system_username` OS-account mapping, upgrade/rollout over existing config (deferred, decisions #8/#11).
- Multi-user or concurrent-Admin scenarios (decisions #6/#7).
- Houdini/DCC hosting, network shares, Windows-native (decision #15).
- Autostart *implementation* — documented as an optional step (systemd user unit for Ubuntu 24+, login item for macOS), not a required deliverable (decision #3).

## Git repository step

- `git init` at the repo root (default branch `main`).
- `.gitignore` additions: `nul`, `pip_out.txt`, `pip_show.txt` (stray build artifacts), `legacy_reference/` (owner decision: not part of the repo) — all ignored, not deleted.
- Committed: source, tests, reports, planning, readmes, `config/README.md`.
- Not committed: `.venv/`, `__pycache__/`, `.pytest_cache/`, `*.egg-info/`, `config/` (except `README.md`), `legacy_reference/`, stray artifacts.
- One initial commit; subsequent work lands as further commits (one per step, suite-green before commit).

## Port behavior (code change)

- `main()` in `src/hop/admin/app.py` wraps `app.run(...)`; on bind failure (`OSError`, `EADDRINUSE`/`EADDRINUSE`) it prints a diagnostic to stderr: port is in use, **suggests another port** (default + 1, i.e. 8766, plus the `--port` flag), and exits non-zero. No change to the default (8765) or loopback binding.
- Suggestion is a message, not a silent auto-pick (decision #5 says "suggested").

## Fresh-install drill (executed in this WSL session; macOS steps documented)

1. Scratch directory + fresh venv: `python3 -m venv venv`.
2. `pip install -r requirements-lock.txt`, then `pip install --no-deps -e <checkout>`.
3. Full suite: `python -m pytest -q` — green.
4. Start `hop-admin --config-dir <fresh-config>`; verify `127.0.0.1:8765` serves (setup redirect), loopback guard still rejects non-loopback hosts.
5. First-run setup: create the Administrator (sole admin), create a project, assign members.
6. Provisioning: preview, apply (directory creation).
7. Shell: `hop init` sourced from per-user rc files; `hop` navigation verified in bash, zsh, tcsh; `HOP_CONFIG_DIR` external config honored by the shell wrapper.
8. Record evidence: distro/Python versions, timestamps, key outputs.
9. macOS: identical steps documented (the Phase 6 macOS 3.9.6 evidence stands); noted in the report as documented-not-rerun for this session.

## Recovery drills (executed, evidenced in the report)

**Restore from history snapshot** (decision #12, Admin-performed):
1. Stop HOP. Preserve the damaged `state.yaml` under a separate filename.
2. Copy the latest `config/history/revision-NNNNNN.yaml` to `state.yaml`.
3. Restart; sign in; verify projects/users intact at the snapshot's revision.

**Last-resort offline sole-Admin recovery** (decision #17):
1. Stop HOP (sole Admin cannot sign in; no second Admin exists).
2. Generate a fresh scrypt credential with the public API: `from hop.credentials import hash_password; hash_password(new_password)` → `{salt, n, r, p, hash}`.
3. In `state.yaml`, on the Administrator's user record: replace `credentials` with the new value, increment `session_epoch` (revokes all sessions), and reset `lockout` to `{failures: 0, locked_until: None}` (clears any lockout). This mirrors `reset_password` with no server running.
4. Restart; sign in with the new password; the old password fails.

## Tests (pytest additions)

1. **Taken port** — hold a listener on a known free port; run `hop-admin --port <that> --config-dir <tmp>` in a subprocess: non-zero exit, stderr names the taken port and suggests another (and mentions `--port`).
2. **Free port serves** — `hop-admin --port <free> --config-dir <tmp>` starts; `GET /` → 302 to `/setup`; clean shutdown.
3. **Default is 8765** — `main()`'s `--port` default stays 8765 (guards the documented goal port).
4. Loopback rejection and existing coverage remain green (baseline 192 + new tests).

## Documentation

- `readme.md`: **Deployment** section — supported targets (WSL3+/Ubuntu 24+/macOS, Windows unsupported), install (venv + lock file), run (one OS account, manual or optional autostart), config location (`--config-dir`/`HOP_CONFIG_DIR`), port policy (8765 default, suggestion on conflict, `--port`), one user / one admin model, deferred items (`system_username`, upgrade path), shell setup (per-user rc). Correct the stale "authentication and role enforcement are future work" line (implemented).
- `admin_readme.md`: Admin **backup procedure** (back up the entire configuration folder including history; frequency is the Admin's policy), **restore-from-history-snapshot procedure**, **last-resort offline recovery procedure** (both with the "Admin-performed" framing), plus the existing session-secret recovery.
- `planning/planning.md`: append "## Deployment verification milestone implementation decisions" after the password-reset section, before `## Objective`.
- `reports/deployment_verification.md`: decisions, per-step evidence (install drill, port tests, recovery drills), environment record, out-of-scope list.

## Execution order (suite-green gate after each step)

1. **Git repository** — init, `.gitignore` tidied, initial commit (snapshots the pre-migration baseline).
2. **Port behavior** — `main()` diagnostic + the three tests; suite green; commit.
3. **Fresh-install drill** — clean venv + full drill above; evidence captured (no code change expected; if the drill surfaces a defect, fix at root cause, re-run suite).
4. **Recovery drills** — both procedures executed against a scratch config; evidence captured.
5. **Documentation + report** — `readme.md`, `admin_readme.md`, `planning/planning.md`, `reports/deployment_verification.md`; final suite re-run; commit.

## Assumptions and self-decided items (flagged)

- **Q14 (acceptance workflows) was not answered.** Assumed: the standard workflow (setup → project → members → preview/apply → `hop` in bash/zsh/tcsh) re-run on the fresh install, as exercised by the prior milestones. Confirm or amend at plan approval.
- The taken-port suggestion is a **diagnostic message** (suggests 8766 / `--port`), not a silent auto-pick — consistent with "suggested" in decision #5.
- `legacy_reference/` is **not committed** (owner decision, October 6, 2026); stray artifacts `nul`/`pip_out.txt`/`pip_show.txt` are **ignored, not deleted**.
- Autostart is documented as an **optional** systemd-user-unit / login-item step, since decision #3 accepts manual terminal too.
- macOS verification is **documented, not re-run** in this WSL-only session (Phase 6 evidence carries over).
