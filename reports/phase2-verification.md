# Phase 2 verification — September 25, 2026

Automated command: `.venv/bin/python -m pytest -q`

Result: **31 passed**, including all 12 original Phase 1 checks.

New coverage includes read-only previews; project scaffolds; film/episodic shots and parents; asset/shared/user workspaces; render/texture mounts and disabled subtrees; empty/configured task lists; active/archived user/project checks; numeric padding validation; immutable configuration previews; forged plan paths; file conflicts; external/internal/dangling/root symlinks; swaps between preview/apply and during execution; inherited umask; existing mode preservation; missing root-parent rejection; partial failure/retry; signed web previews; and CLI preview/apply.

Browser verification used a new temporary configuration and production root on port 8766:

- Selected project Create directories; previewed 15 project scaffold paths.
- Independently verified preview had not created the production root.
- Applied scaffold: 15 created, 0 failures.
- Previewed episode 1 / sequence 2 / shot 3; saw padded `epd/0001/002_003` and missing parents.
- Applied shot: 21 created, 1 skipped, 0 failures.
- Selected configured task `lighting`; previewed and applied `build/lighting`: 2 created, 4 skipped, 0 failures.
- Inspected the result page visually and verified filesystem results independently.

All production writes during verification stayed within temporary QA roots. Real project configurations and production directories were not modified.

Limits: tested on macOS/local temporary storage, not a live studio network mount. POSIX APIs are required. Mount availability and network permission/disconnection behavior need verification in deployment. HOP does not provide filesystem-wide rollback or protection against privileged external directory moves during an operation. Authentication, extra roles, Houdini Packages, and context navigation remain deferred.
