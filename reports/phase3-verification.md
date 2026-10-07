# Phase 3 verification — September 25, 2026

Implemented project/asset context resolution, workspace fallback, declarative environment plans, the `hop` JSON CLI, and the Admin export-mapping editor.

## Automated checks

`.venv/bin/python -m pytest -q`: **61 passed** (31 existing Phase 1/2 cases and 30 Phase 3 cases).

Coverage includes Film and Episodic layouts provisioned by Phase 2; read-only resolution; explicit active users and unique/missing/ambiguous OS mappings; archived users/projects; explicit/user/shared fallback; missing shared workspaces; absent destinations; incomplete scaffolds; export precedence and disabled mounts; ambiguous asset codes and suggestions; custom nested layouts; old schema-1 snapshots without mappings; reserved export names and traversal rejection; internal/escaping/dangling symlinks; environment cleanup; Admin save/reopen and stale-save rejection; CLI shorthand, JSON argument errors, and discovery.

## Browser and installed CLI

Used an isolated temporary configuration and production root with one `ref` directory. Opened the project editor in the in-app browser, changed a mapping to `QA_REFERENCE_DIR` → `ref` in project context, saved, and reopened the editor to confirm persistence. Inspected the editor visually. The installed `.venv/bin/hop ... resolve qa` returned the saved custom export at configuration revision 2 and diagnostics for absent directories. No absent directories were created.

The editable installation was refreshed using normal build isolation to register `hop`; the existing environment's older setuptools did not support a no-build-isolation editable install. The local Admin app was restarted with Phase 3 code.

## Limits

Tests used temporary local storage, not a live network share. The resolver observes filesystem state without locking it; later filesystem changes can invalidate returned paths. No shell activation, PATH management, hooks, authentication, shot/task resolution, or Houdini Package creation is included. Legacy reference scripts were not executed or modified, and verification did not seed production configuration.
