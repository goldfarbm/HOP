# HOP context resolution — Phases 3 and 4

The Python API and `hop` CLI inspect active registered projects, assets, episodes, sequences, shots, and tasks. They return a destination, identity, environment assignments/unsets, configuration revision, and structured diagnostics. They never create directories, change cwd/environment, run hooks, or activate Houdini custom paths.

See the [Admin guide](admin_readme.md) for configuration, the [creation guide](provisioning_readme.md) for provisioning, and the [plan](planning/planning.md) for subsequent phases.

## CLI

Refresh the editable install after upgrading an existing checkout:

```sh
.venv/bin/pip install -e .
.venv/bin/hop projects
.venv/bin/hop assets demo
.venv/bin/hop resolve demo
.venv/bin/hop resolve demo chr00001 --username alex
.venv/bin/hop resolve demo chr00001 --workspace mdl
```

Replace `demo` with a registered project code or ID. `--config-dir /absolute/config` goes before the command. `python -m hop.cli` is equivalent. Resolution output is always JSON; `--format json` is accepted. Success exits 0; validation, lookup, filesystem, and argument errors exit 1 with a structured JSON `error` and no partial environment plan. Help remains ordinary command-line help.

Supported validated legacy asset forms:

```sh
.venv/bin/hop resolve demo obj chr00001 mdl
.venv/bin/hop resolve demo o chr00001
.venv/bin/hop resolve demo chr 1
```

The last form pads to the configured asset width. Overflow and nonnumeric identifiers are rejected, never truncated. Full codes must already have the configured padding. Missing assets return suggestions of existing assets of the requested type; duplicate codes are errors with candidate paths. Listings are sorted and never choose an ambiguous asset automatically.

## Python

```python
from hop.config_repository import ConfigRepository
from hop.resolution import Resolver, ResolveRequest, CallerContext

resolver = Resolver(ConfigRepository())
plan = resolver.resolve(
    ResolveRequest(project="demo", asset="chr00001"),
    CallerContext(username="alex", environment={}),
)
print(plan.context["destination"])
print(plan.environment.set)
print(plan.diagnostics)
```

`Resolver.list_projects()` lists active configurations; `list_assets(project)` inspects existing directories under the configured asset pattern. `ResolutionError.code`, `.details`, and `.to_dict()` support structured failures. `ResolutionPlan.to_dict()` produces JSON-compatible data.

The library obtains caller information only from `CallerContext`; it does not read process environment or infer a user. The CLI supplies the OS-account name through `getpass.getuser()` and an environment snapshot. Neither mechanism authenticates anyone.

## User and workspace selection

An explicit username must identify an active HOP user. Otherwise, a unique active `system_username` mapping selects the HOP user. Missing or ambiguous mappings produce a diagnostic and no automatic user-workspace candidate.

Selection tries the explicit workspace, then the selected user's configured workspace, then the configured shared workspace. `--workspace` takes the exact configured asset-relative path (normally `mdl` or `mdl.alex`), not an arbitrary path. An unknown/archived user workspace is rejected; an allowed but missing workspace generates a warning and falls back. A missing shared workspace does not prevent using an existing user workspace, but shared exports are omitted. No usable destination is an error.

Project roots and asset/workspace destinations must exist. A complete scaffold is not required. Missing enabled directories generate diagnostics and no exports; existing files where directories are expected, dangling links, and escaping symlinks are errors. Internal symlinks are accepted only within the canonical project root. As in provisioning, configure the real root instead of a root symlink.

Discovery checks containment before descending through template components. Filesystem results are observations at resolution time; a returned plan does not lock the filesystem or guarantee that paths remain unchanged afterward. Mounted storage is inspected through the same POSIX filesystem interface.

## Admin export mappings

Open a project's **Environment export mappings** section. Add, edit, remove, or reorder mappings, then Save project. Each row contains:

- **Variable name:** uppercase directory variable ending in `_DIR` (for example `REFERENCE_DIR`). Identity variables are reserved. Houdini configuration/search-path variables are not supported.
- **Relative directory:** literal path beneath the selected context, without traversal or placeholders; `.` means the context root.
- **Context:** `project`, `selected_workspace`, `shared_workspace`, `episode`, `sequence`, `shot`, `asset_task`, or `shot_task`.

A mapping only exports a directory enabled in that context's layout, including implicit parents. Add custom directories to the corresponding directory list as well as adding their mappings. A disabled render/texture mount suppresses its whole subtree. Static project parents implied by asset/episode/sequence patterns count as layout directories. Mappings can remain dormant when their directory is absent or disabled.

Precedence is project → selected workspace → shared workspace → episode → sequence → shot → asset task → shot task, using only the applicable contexts. Within each context, later existing enabled mappings win. Missing or disabled mappings do not erase earlier successful assignments. Default shared mappings use `MDL_` names; the selected `REF_DIR` overrides project `REF_DIR`. Selected root `wip`/`app` mappings override `dgn/wip`/`dgn/app` only when those root directories are configured and present. Shared defaults retain the `dgn` paths.

Identity exports include `PROJ_DIR`, project code in `PROJECT_NAME` and `CONDOR_PROJECT_NAME`, asset identity, selected `MDL_DIR`, and existing shared `MDL_MDL_DIR`. Context metadata also contains the project's display name. `HIP_DIR` and `OTL_DIR` describe directories; they do not activate Houdini paths.

Mappings live in `layout.export_mappings` in the existing schema-1 YAML snapshot. Old layouts without that field use defaults in memory, without rewriting configuration. Opening and saving them in the Admin editor persists the displayed mappings. In a current layout, an explicit empty list disables optional mappings while retaining identity exports and required task overrides. Older layouts missing the Phase 4 directory groups receive default shot/task mappings for previously unconfigured contexts in memory. Saving through the Admin editor persists these additions and the new groups; reading does not rewrite YAML.

`environment.set` contains current exports. `unset` lists known HOP-owned variables present in the supplied environment but absent from the new context. To clean up custom variables from a prior plan, pass its `environment.managed_variables` into the next `CallerContext.managed_variables`. Unrelated variables remain untouched. The read-only CLI does not persist ownership. The sourced Phase 5 wrapper manages session ownership, original-value restoration, and PATH; see the [shell guide](shell_readme.md).

Shell application is available through the [Phase 5 integration](shell_readme.md). Legacy hooks, verified users, expanded roles, and Houdini Package authoring remain deferred.


## Episodes, sequences, shots, and tasks

Use each project's configured numeric widths. Short input is padded; overflow and nonnumeric input are errors. Existing directories with other widths are neither selected nor listed.

```sh
# Episodic project: inspect an episode, a sequence, a shot, then its task.
.venv/bin/hop resolve demo --episode 1
.venv/bin/hop resolve demo --episode 1 --sequence 2
.venv/bin/hop resolve demo --episode 1 --sequence 2 --shot 10
.venv/bin/hop resolve demo --episode 1 --sequence 2 --shot 10 --task lighting

# Film projects omit --episode. Asset tasks use an asset code.
.venv/bin/hop resolve filmone --sequence 2 --shot 10 --task lighting
.venv/bin/hop resolve demo chr00001 --task model

# Discovery: optional exact parent filters; results are sorted numerically.
.venv/bin/hop episodes demo
.venv/bin/hop sequences demo --episode 1
.venv/bin/hop shots demo --episode 1 --sequence 2
```

A sequence response contains its destination and `available_shots`; it never chooses a shot. An episode response also contains `available_sequences`. An empty sequence directory in a layout with a separate sequence path resolves with an empty shot list. In the default episodic layout, a sequence shares the episode folder and is known through its matching shot directories: an invented sequence number with no matching shots returns `sequence_not_found`. Discovery filters use exact identifiers, so sequence 002 does not match 012.

Recognized positional aliases are `e`/`epd EPISODE [SEQUENCE [SHOT [TASK]]]` and `s`/`seq SEQUENCE [SHOT [TASK]]`. The latter requires `--episode` for episodic projects. Flags cannot duplicate identifiers supplied positionally. Asset and shot selectors cannot be mixed.

The Python request adds `episode`, `sequence`, `shot`, and `task` fields:

```python
plan = resolver.resolve(ResolveRequest(
    project="demo", episode="1", sequence="2", shot="10", task="lighting"
))
shots = resolver.list_structure("demo", "shot", episode="1", sequence="2")
```

Both task types must be in their respective allowed list and already exist. Unknown tasks return `task_not_allowed`; missing allowed task directories return `task_missing`. There is no fallback. Asset tasks use the asset-relative pattern (default `{task}`), require no selected/modeling workspace, and retain available shared `MDL_*` exports. `workspace` cannot be combined with a task request. Shot tasks use the shot-relative pattern (default `build/{task}`).

## Phase 4 exports and directory groups

Episode, sequence, asset-task, and shot-task directory groups start empty. Add optional subdirectories in the layout editor when needed; the corresponding provisioning action creates them, and resolution exports them only when enabled and present. Existing shot/render definitions supply shot defaults. Mapping `.` exports an existing context root without requiring a child directory entry. Identity exports already supply episode/sequence roots, so those contexts need no optional mappings by default.

Identity values are:

| Variable | Meaning |
| --- | --- |
| `EPD_ID`, `EPD_DIR` | Padded episode number and existing episode directory |
| `SEQ_ID`, `SEQ_CODE`, `SEQ_DIR` | Padded sequence number and existing sequence directory |
| `SHOT_CODE`, `SHOT_ID`, `SHOT_DIR` | Padded shot number, shot folder basename, and shot directory |
| `TASK_ID`, `TASK_DIR` | Allowed task name and existing task directory |

The default shot mappings include HIP, SCENES, OTL, COMP, render paths, and other enabled shot directories. If explicitly enabled, existing `build/cmp` overrides `comp` for `COMP_DIR`. Task resolution preserves parent identity and applicable exports, then **always sets `HIP_DIR` and `SCENES_DIR` to the task root**, after configurable mappings. Those final overrides cannot be redirected by an Admin mapping. Episode identity likewise keeps `EPD_DIR` pointed at the selected episode rather than the project-level episode container.

Custom layouts may place shots separately from episode/sequence directories. Only the requested destination must exist: absent parent-context directories produce diagnostics and omit their directory exports while retaining numeric parent identity. No complete scaffold is required for resolution.

## Phase 5 environment planning

The resolver also includes applicable literal environment settings in `environment.set` and reports an enabled, existing project bin in `environment.path_prepend`. It remains read-only. The shell wrapper consumes this plan and maintains restoration state separately; the JSON CLI itself never applies it. `-seq`, `-sht`, and two numeric positional sequence/shot arguments are also accepted by `hop resolve`.

## Existing-project audit

`hop check PROJECT` and `hop.compatibility.check_project(repository, identity)` inspect a registered project without creating directories or changing configuration. See the [migration guide](migration_readme.md) for scope, report fields, and exit codes.
