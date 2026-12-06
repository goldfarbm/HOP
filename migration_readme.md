# HOP migration and recovery

Phase 6 preserves the approved workflows and applicable environment variables. It does not promise exact emulation of legacy output, exit statuses, or executable hooks. Use a source checkout and virtual environment as described in the [installation guide](readme.md).

## Existing configurations

Existing `state.yaml` files work unchanged; there is no migration step. The Administrator reads them as-is, and `schema_version` bumps to 2 lazily only when a credential, session-epoch, or lockout write occurs (first-run setup, password set/change, or a failed sign-in). Project, asset, shot, layout, and user fields are untouched by the verified-user change.

Per-project roles extend this lazily: `schema_version` bumps to 3 only when a write introduces a `User`-role account or a non-empty project `members` list. Reads accept v1 through v3 — a user record without `role` is treated as `User`, and a project without `members` has none. Configurations whose accounts are all Administrators and whose projects carry no memberships stay at v2, and the stored version never decreases. Role and membership fields carry no credentials, and nothing else in a v2 file changes on read.

## Register an existing project

1. Back up the configuration folder. Registration itself does not modify production directories.
2. In Admin, add the project's name, permanent unique code, film/episodic type, and existing absolute root. The root must be a real directory rather than a symlink. Start with the matching template.
3. Adjust the project's layout snapshot to describe its existing structure: asset types, numeric widths, episode/sequence/shot patterns, workspace names, separate asset/shot task lists, and enabled directory groups. Disable optional entries the project does not use. Configure directory export mappings separately from literal environment values.
4. Register active users and their optional OS-account mappings. Existing user workspace discovery is limited to active HOP users; registration does not prove identity or grant OS permissions.
5. Save and run the read-only compatibility check before applying any creation plan:

```sh
.venv/bin/hop check demo
.venv/bin/hop --config-dir /absolute/config check demo
```

With a sourced wrapper, `hop check demo` performs the same audit without changing the terminal's directory or managed environment. If a project is named `check`, use `hop enter check` to navigate to it.

6. Review reported mismatches. Correct configuration when it describes the intended existing layout incorrectly. For genuinely missing desired directories, use the normal creation preview and explicit apply workflow. HOP does not automatically move, rename, delete, or restructure existing content. Unsupported layouts may require separate manual migration; the audit does not convert them.
7. Try `hop resolve demo` and specific asset/shot/task requests, then navigate in a fresh sourced shell. Verify the reported destination and exports before using production tools.

## Compatibility check contract

Python API:

```python
from hop.config_repository import ConfigRepository
from hop.compatibility import check_project

report = check_project(ConfigRepository(), "demo")
print(report["compatible"], report["issues"])
```

The check reads one validated configuration snapshot, selects an active registered project by code or ID, and inspects the enabled project scaffold and entities discoverable through its configured patterns. It checks configured numeric widths, asset type/code consistency and duplicate asset codes, shared asset workspaces, enabled child directories, and render/texture subtrees. Existing allowed task directories and active-user workspaces are checked; their absence is not a mismatch. No future shots, sequences, assets, or episodes are inferred to be required.

Reports include configuration revision, root, inspected-path count, entity counts, and sorted issues with `code`, `path`, and `message`. Codes are `directory_missing`, `directory_conflict` (including unsafe/dangling symlinks, files occupying directory paths, and inspection errors), `name_mismatch`, and `asset_identity_mismatch`. For default episodic layouts, the sequence-pattern directory count represents episode containers; use `hop sequences` for distinct sequence identities.

CLI exit codes:

| Status | Meaning |
| --- | --- |
| 0 | Audit completed with no mismatches within its scope. |
| 2 | Audit completed and reported mismatches. JSON has `success: true` and `compatibility.compatible: false`. |
| 1 | Invalid configuration, unknown/archived project, invalid root, or another error prevented the audit. JSON has `success: false`. |

A compatible result is not an inventory or certification of all files. The check follows only configured naming positions; directories at those positions with unsupported names are reported and not traversed. Unrelated content, unconfigured tasks, and unregistered/archived-user workspaces are not inventoried. Missing optional export paths are diagnosed by `hop resolve`; the audit checks the directory layout, not every context-specific export. It does not test write permissions, mount reliability, DCC loading, or file contents. It does not execute legacy code, acquire a write lock, create directories, or save configuration. Like other read-only inspections, it is a point-in-time view and not a filesystem transaction against concurrent changes.

## Intentional legacy differences

| Legacy behavior | Approved HOP behavior |
| --- | --- |
| Scans hard-coded `/proj` | Uses active registered projects and each saved absolute root; no `/proj` deployment assumption. |
| Fixed and alternate-width identifier lookups | Uses each project's configured numeric padding; rejects overflow and malformed identifiers. |
| Implicit first-shot selection | Returns sequence context and available shots in numeric order; shot selection is explicit. |
| Shell parsing and direct process mutation | Library and JSON CLI return structured resolution; sourced Bash/zsh/tcsh wrappers apply successful plans. |
| Environment cleanup discards prior caller values | Tracks owned exported values and PATH entries; switching/leave restores prior values. |
| Repeated project-bin PATH prefixes | Prepends an enabled existing bin only when absent, tracks ownership, and preserves pre-existing entries. |
| Exports may describe absent directories | Exports only existing enabled directories; missing optional directories produce diagnostics. |
| Missing task may fall through | Unknown/missing tasks fail; asset and shot task lists are separate. Both set TASK_ID/TASK_DIR and point HIP_DIR/SCENES_DIR at the task. |
| Shared asset workspace assumptions | Asset creation includes shared mdl; asset-task navigation requires only asset/task directories, with shared exports included when available. |
| Executable environment hooks | Literal Admin settings with context precedence; no shell expressions or expansion. Migrate needed values explicitly. |
| Legacy Houdini custom-path activation | Deferred; Houdini Packages exclusively when implemented. No shell-hook fallback. |
| Ownership-changing legacy directory builder | Inherited permissions, explicit preview/apply, retained successful directories on failure, retry fills remaining paths. |
| Legacy success/listing status conventions | Structured output with conventional success/error statuses; audit mismatch has documented status 2. |

`BOARDS_DIR` is an intentional addition from the directory-builder layout. Applicable identity and directory variable names, shared `MDL_*` exports, recognized `o`/`obj`, `s`/`seq`, `e`/`epd` aliases, and documented context precedence are retained. See the [resolution guide](resolution_readme.md) for exact current behavior. Legacy comparison is based on source inspection and targeted tests, not execution of the original shell or Python 2 ownership-changing script.

## Backup, upgrade, and recovery

Keep a copy of the source version, `requirements-lock.txt`, and the complete configuration folder (`state.yaml` plus `history/`). Production files require their own backup. Configuration history is not a production-data backup and remains local indefinitely.

Before updating a checkout, stop the Admin server and other configuration writers, back up configuration, and leave active HOP shell contexts. Install the checkout's locked dependencies and editable source again, run tests, regenerate shell scripts, and reopen Admin forms. Test against a copied configuration first; passing `--config-dir` does not change the production roots recorded in that copy, so use read-only commands or deliberately replace roots with disposable locations before creation tests.

To recover a damaged configuration:

1. Stop Admin and all configuration writers; close stale browser forms.
2. Preserve the entire current configuration folder separately, including the damaged snapshot and history.
3. Select a known-good `history/revision-NNNNNN.yaml` and copy it over `state.yaml`. Restore the entire snapshot, not individual fragments. The initial empty state has no saved history snapshot.
4. Validate it without starting a writer: `.venv/bin/hop projects`. Use the same explicit `--config-dir` when recovering a non-default folder. Validation errors return nonzero; do not resume writes until resolved.
5. Run `hop check PROJECT` for affected active projects and inspect mismatches before any directory creation. Restoring YAML does not undo created directories, filesystem edits, or archived-record changes made after that snapshot.
6. Restart Admin and reload forms. Restored snapshots carry their earlier revision. Keep the separate backup: subsequent saves can reuse history revision filenames and overwrite the corresponding local history entries.

There is no unarchive UI. Whole-snapshot recovery also restores other records to their earlier state; use it only when that is the intended recovery. Stale preview plans must be regenerated. A failed creation retains completed directories: inspect its created/skipped/failed/unattempted report, fix the cause, and generate a fresh preview to fill what remains.

If shell state becomes unusable, open a fresh terminal and source the regenerated script. Normally `hop leave` restores HOP-managed values and returns you to the directory you were in before the hop; it does not undo arbitrary external changes. Never run the reference scripts as a recovery step.

Verified environments now cover macOS (initial), Linux native and WSL (deployment verification), and Windows 10/11 native (Windows milestone drill, CPython 3.14.3 on Windows 11) — see [Windows verification](reports/windows_verification.md). Additional Python versions and DCC-hosted environments remain unverified. Real network-share testing is complete: navigation, directory creation, configuration commit/locking, and disconnection behavior were verified on both NFS and SMB over real loopback-mounted servers under WSL2 (Ubuntu 26.04), single-client boundary — see [network-share verification](reports/network_share_verification.md) — and UNC project roots plus a UNC configuration directory were verified on native Windows against a real SMB NAS. Validate the intended share before deploying creation workflows there; the macOS client run is documented and deferred.
