# Phase 1 verification — September 18, 2026

## Automated checks

Command: `.venv/bin/python -m pytest -q`

Result: **12 passed** on Python 3.9.6, using isolated temporary configuration directories.

Covered: YAML save/reload, immutable project codes and usernames, archived identity reservation, archive read-only behavior, template isolation, invalid template references and paths, padding validation, stale/concurrent saves, malformed/duplicate-key YAML, simulated failed commits preserving prior state, CSRF and origin/host checks, web form endpoints, and source-relative default configuration location.

## Browser checks

Used an isolated local instance on port 8766 with configuration under `/tmp/hop-phase1-browser-qa`. The normal application on port 8765 retained an empty real configuration.

- Inspected the overview visually and navigated the project form.
- Created a Film project; configured task names, disabled `client/ftp`, and added `reference/plates`.
- Verified the live structural preview reflected both customizations.
- Saved/reopened the Film project and verified values persisted; changed its display name and saved again.
- Archived the Film project and verified it appeared under Archived.
- Created a user, edited its display name, archived it, and verified archive visibility.
- Selected Episodic — Default from Templates and saved an episodic project.
- Stopped/restarted the test server; reopened the episodic record with its stored values and patterns intact.
- Verified YAML revision 7 contained the expected customizations/archive states.
- Verified neither test production root existed and no real `config/state.yaml` had been created.
- Checked captured browser warnings/errors: none.

## Limits

These checks cover the local Phase 1 configuration app. They do not claim directory creation, DCC integration, authentication, multi-role authorization, network deployment, Windows locking support, or complete legacy compatibility. The built-in Flask server is used for local operation only. Recovery from configuration damage is currently documented/manual, and the UI does not restore or permanently delete archived records.
