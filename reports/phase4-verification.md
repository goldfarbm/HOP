# Phase 4 verification — September 25, 2026

Implemented read-only episode, sequence, shot, asset-task, and shot-task resolution; numeric discovery; new Admin export contexts; optional matching directory groups; and JSON CLI flags, listings, and aliases.

## Automated checks

The full pytest suite covers prior phases plus Film/Episodic resolution, exact sequence matching, numerically ordered shot listings without implicit selection, configured padding only, malformed/overflowing identifiers, task-list enforcement and missing-task failures, asset tasks without modeling workspaces, retained shared exports, required task overrides, cross-context variable cleanup, custom/disjoint layouts, empty explicit sequences, symlink containment, disabled shot exports, new optional task directory provisioning, old snapshot defaults without writes, Admin mapping save/reopen, and CLI listings/aliases.

Final run: `.venv/bin/python -m pytest -q` — **104 passed** (25.20 seconds).

## Browser and CLI verification

Used a temporary episodic configuration and production tree, independent of the real configuration. The Admin editor displayed all five new context options and corresponding new directory groups. Changed a mapping through the browser to `QA_TASK_DIR`, relative directory `.`, context `shot_task`, and saved it. The installed CLI resolved episode 1 / sequence 2 / shot 2 / task lighting and returned the saved mapping equal to `TASK_DIR`, `HIP_DIR`, and `SCENES_DIR`, with `TASK_ID=lighting`.

Existing local YAML was read and validated without modification. Only temporary production trees were provisioned during verification. The local Admin server was restarted to load the implementation.

## Limits

Filesystem checks used local temporary directories; an actual network share still requires deployment verification. Resolution is a read-only observation, not a filesystem lock. Shell activation/PATH ownership, executable hooks, verified users, expanded roles, and Houdini Package authoring remain deferred. No legacy shell compatibility claim is made beyond the explicitly implemented aliases and export conventions.
