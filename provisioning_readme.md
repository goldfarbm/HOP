# HOP directory creation — Phase 2

Phase 2 creates directories from saved Administrator project layouts. It creates no files, links, environment scripts, or Houdini Packages. Configuration save and production filesystem application are separate actions.

## Administrator workflow

1. Save an active project with its root and layout.
2. Open **Projects → Create directories** (also available on the project detail page).
3. Select **Project scaffold**, then **Preview directories**. Inspect paths and conflicts.
4. Select **Create these directories** to apply that preview.
5. Return to the form to create an asset, user workspace, episode, sequence, shot, or configured task.

Preview reads filesystem state but creates nothing. The result lists **created**, **skipped**, **failed**, and **unattempted** paths. A runtime error stops the operation; successful directories remain. Fix the error, preview again, and retry. Existing directories are skipped without changing permissions.

Web previews are signed, expire after 30 minutes, and are invalidated by a server restart. Applying a preview rechecks configuration contents/revision, active project/user status, path containment, and filesystem conflicts. Changes requiring a new preview do not silently apply.

## Creation rules

| Request | Required input and behavior |
| --- | --- |
| Project scaffold | Creates the root and enabled project directories. The root's parent must already exist; HOP does not create mount points or missing ancestors outside the project root. |
| Asset | Configured type, explicit numeric asset number, and lowercase asset name. Creates the asset and its shared modeling workspace, including enabled render/texture subtrees. The same asset code cannot be used for a different matching name. |
| User workspace | Existing asset/shared workspace plus an active HOP username. Uses the modeling template and configured user-workspace naming pattern. |
| Episode | Episodic projects only; pads the numeric episode identifier. |
| Sequence | Pads the numeric sequence identifier. Film defaults create `seq/001`; episodic defaults share the episode directory and do not add a sequence layer. |
| Shot | Pads identifiers and includes missing episode/sequence parent directories in the preview. Creates enabled shot/render subtrees. |
| Task | Requires an existing shot and a task in the project's configured list. Creates an empty task directory and necessary `build` parent. An empty task list permits no task creation. |

The complete enabled project scaffold must exist before any non-project request. Preview reports missing scaffold paths; reapplying Project scaffold repairs them. An existing valid tree can satisfy this check without a special marker file.

Asset/episode/sequence/shot numeric input uses only ASCII digits, with the saved layout's widths (defaults 5/4/3/3). Oversized input is rejected, never truncated. Asset names follow the same lowercase slug convention as project codes. Named entities are created only on request.

Disabled workspace `rndr`/`textures` mounts suppress their entire shared subtree. Disabled individual render/texture entries are omitted. Existing directories are not removed when a layout disables them.

## Python API

```python
from hop.config_repository import ConfigRepository
from hop.provisioning import Provisioner, ProvisionRequest

repository = ConfigRepository()  # source-adjacent config/
project = next(p for p in repository.read()['projects'] if p['code'] == 'demo')
creator = Provisioner(repository)
plan = creator.plan(ProvisionRequest(project['id'], 'project'))

print(plan.to_dict())           # inspect paths, existing entries, conflicts
if not plan.conflicts:
    report = creator.apply(plan)  # explicit filesystem mutation
    print(report.to_dict())
```

`ProvisionRequest` also accepts `asset_type`, `asset_number`, `asset_name`, `username`, `episode`, `sequence`, `shot`, and `task`. Numeric identifiers are strings. `ProvisionPlan` contains the configuration revision/hash, root, resolved root, destination, ordered paths, existing paths, and conflicts. `ProvisionReport.success` is false after an execution failure.

Validation and preflight failures raise `ValidationError` or `ConflictError` before any production writes. Once execution begins, directory-operation failures are captured in the report. The executor rebuilds the operation list from the request and current configuration; it does not execute arbitrary paths supplied in a serialized plan.

## CLI

Reinstall the editable project once to register the new command:

```sh
.venv/bin/pip install -e '.[test]'
```

Preview, inspect the JSON, then explicitly apply:

```sh
.venv/bin/hop-create preview demo project > /tmp/hop-project-plan.json
.venv/bin/hop-create apply /tmp/hop-project-plan.json

.venv/bin/hop-create preview demo asset --asset-type chr --asset-number 100 --asset-name hero > /tmp/hop-asset-plan.json
.venv/bin/hop-create apply /tmp/hop-asset-plan.json

.venv/bin/hop-create preview demo shot --episode 1 --sequence 2 --shot 3 > /tmp/hop-shot-plan.json
.venv/bin/hop-create apply /tmp/hop-shot-plan.json
```

Use a project code or ID. The global `--config-dir` option selects another configuration repository and must precede `preview`/`apply`. `python -m hop.provision_cli` is equivalent. Successful operations exit 0; validation, conflicts, and partial failure exit 1. Plans/reports are JSON on stdout; preflight error messages go to stderr. CLI plan files are local user-controlled artifacts, not authorization credentials.

## Storage and permissions

Local and already-mounted storage use the same filesystem interface. Mounting shares, detecting whether an existing mount point is currently connected, and granting OS access are outside HOP. The root's parent must already be a directory. Verify the intended mount is present before application.

The configured root itself cannot be a symlink (on Windows builds, neither can it be a junction/reparse point); configure its real directory instead. Ancestor aliases such as macOS `/var` are canonicalized. Symlinks inside the project are allowed only when they resolve within its canonical root; dangling links and links escaping the root are conflicts. Root/path resolution is checked again during application.

The traversal guarantee differs by platform. POSIX builds open ancestors with directory-descriptor `O_NOFOLLOW` traversal, which rejects symlink swaps while opening each component. Windows builds have no equivalent primitive and instead walk the full path with `lstat`, refusing symlinked and reparse-point (junction) components — a **weaker guarantee**: a small time-of-check/time-of-use window remains between checking a component and creating through it. Neither platform promises filesystem-wide transactions or protection against a privileged external process concurrently moving directories; coordinate external tree changes separately. See the [Windows verification report](reports/windows_verification.md).

New directories inherit normal OS ownership, group, ACL behavior, and umask. HOP performs no chmod/chown and does not reinterpret a user's system username as permission to change ownership. Existing files are preserved; a file where a directory is required blocks application. On Windows builds the `chmod 0o600` call on the session secret is a documented no-op beyond the read-only bit; NTFS ACLs govern, and the single-user local model bounds the exposure.

Both supported platform families are implemented: POSIX builds use directory-descriptor traversal and `flock` (macOS/Linux); Windows builds use the lstat/reparse-point traversal above and `msvcrt` locking with a bounded retry (contended locks raise a diagnostic naming the config directory after ~30 s rather than blocking indefinitely). Automated checks use local temporary filesystems with capability-based skips. Real network mounts are verified twice over: on POSIX, navigation, directory creation, configuration commit and `flock` locking, and disconnection behavior (clean non-hanging failure, prior state intact, clean recovery) all pass on both NFS and SMB over real loopback-mounted servers under WSL2 (Ubuntu 26.04), within the single-client boundary — see [network-share verification](reports/network_share_verification.md); on native Windows, UNC project roots and a UNC configuration directory pass reads, provisioning, preview/apply, commit, and SMB lock contention against a real NAS — see [Windows verification](reports/windows_verification.md). The macOS client run is documented and deferred.

## Verification

Run `.venv/bin/python -m pytest -q`. See [Phase 2 verification](reports/phase2-verification.md) for coverage and browser results. Phase 3 context resolution and the previously deferred identity/role/Package features are not implemented here.

## Asset tasks and shot tasks

Projects have independent `asset_tasks` and `shot_tasks` allowed-name lists. Configure them in the project layout editor. Both lists start empty in new projects; names follow the same lowercase identifier rules as other task names.

Choose **Asset task** to create an allowed task beneath an existing asset, initially `<asset>/<task>`. The asset-task pattern is configurable as `patterns.asset_task`. Choose **Shot task** for an allowed task beneath an existing shot, using `patterns.task` (initially `<shot>/build/<task>`). Task directories start empty by default; optional task subdirectories can be configured in their corresponding layout groups. Tasks require the project scaffold and their respective existing parent entity.

The CLI preview kinds are `asset_task` and `shot_task`; supply asset type/number/name for the former, and episode (episodic only)/sequence/shot for the latter, plus `--task`. The old `task` kind remains a shot-task alias. Existing YAML `tasks` lists retain their shot-only meaning, with no allowed asset tasks. Opening and saving an old layout in the Admin editor writes the separate lists. No existing production directories are moved.
