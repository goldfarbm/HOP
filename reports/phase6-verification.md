# Phase 6 verification — September 25, 2026

Implemented the approved compatibility and migration scope: read-only existing-project checks, complete temporary film/episodic workflows, selected source-based legacy comparisons, and source-checkout installation/migration/recovery guidance.

## Verification results

- Full suite: `.venv/bin/python -m pytest -q` — **140 passed in 51.83 seconds** (134 existing tests plus the first six Phase 6 cases).
- Expanded Phase 6 suite: `.venv/bin/python -m pytest tests/test_phase6.py -q` — **8 passed in 12.20 seconds**, including two subsequently added cases.
- Final additional case: `.venv/bin/python -m pytest tests/test_phase6.py::test_custom_layout_internal_symlink_and_duplicate_identity -q` — **1 passed in 0.24 seconds**.
- Together these runs cover all **143 current tests**, with nine Phase 6 cases. No failing tests remain.
- Verified on macOS 26.6.2 with Python 3.9.6 and the installed `/bin/bash`, `/bin/zsh`, and `/bin/tcsh`.
- Checked links in the updated documentation; targets resolve within the checkout.

The end-to-end fixtures use Flask's test client to submit actual Admin project/user forms with CSRF and revision validation, then signed preview/apply requests for project scaffolds, shots and missing parents, shot tasks, assets, user workspaces, and asset tasks. Both film and episodic layouts use temporary roots containing spaces, outside `/proj`. Actual shell subprocesses source generated initialization, navigate shot tasks and user/asset-task contexts, assert cwd and task/literal exports, run the compatibility check, and leave without changing cwd. This is automated route and shell verification, not a new manual browser session.

The new audit tests cover complete layouts, file conflicts, missing directories, incorrect padding, escaping symlinks, disabled entries, absent optional tasks, missing roots, archived projects, custom asset patterns/padding, allowed internal symlinks, and duplicate asset identities. Filesystem metadata and configuration bytes are compared before/after the mismatch audit. Existing tests continue to cover resolution precedence, explicit sequence selection, partial creation/retry, shell environment restoration, and PATH ownership.

The workflow exposed an existing asset discovery error for `chr00001_funny_bunny`: a greedy generic identifier expression consumed part of the descriptive name as the code. Discovery now constrains type and asset code to the configured types and numeric width. Both default and custom-pattern regression cases verify the fix.

## Selected legacy comparison evidence

Comparison uses the original sources as read-only reference inputs; neither original was executed or modified.

| Reference behavior | Verification / intentional difference |
| --- | --- |
| Legacy shell project lookup and cd use `/proj`; project exports occur near lines 230–320 | Temporary film/episodic roots and custom asset paths work independently of `/proj`; only active registered projects participate. |
| Asset shorthand padding and lookup near lines 346–390 | Configured-width asset discovery and aliases are covered by resolution and Phase 6 tests, including underscored names. Truncation/alternate widths are not reproduced. |
| Legacy `setenv` directory variable vocabulary | Static comparison confirms every current default mapping variable exists in legacy `setenv` statements except intentional `BOARDS_DIR`, derived from the directory-builder layout. This checks names, not blanket semantic equivalence. |
| Shot directory exports and task HIP/SCENES overrides near lines 719–793 | Phase 4 and full workflow tests verify retained parent identities and task overrides. Missing/unknown tasks now fail explicitly. |
| Legacy hook sourcing and custom Houdini paths near lines 315–335 | Hooks remain unexecuted; literal configuration is tested. Houdini activation remains deferred to Packages. |
| Legacy Python builder ownership changes at lines 122–123 | Inheritance-only provisioning and retained partial progress are covered by existing provisioning tests. The Python 2 module is not imported. |

The [migration guide](../migration_readme.md) records further intentional differences and the audit's exact scope and exit codes. Source comparison plus targeted current tests supports the approved workflow compatibility claim; it is not an exact runtime comparison against the legacy scripts.

## Deployment boundaries

The normal configuration and production roots were not used as test fixtures. Installation remains a source checkout and virtual environment with configuration beside the source; no distribution artifact or startup-file edits were made. Additional Python versions, other platforms, DCC-hosted environments, and real mounted/network storage remain unverified. The audit is layout-scoped and does not inventory arbitrary content or prove mount/write reliability. Authentication, broader roles, Houdini Package authoring, and executable hooks remain deferred.
