# Plan: Network-share verification — real NFS/CIFS mount drills

## Owner-approved decisions (October 7, 2026)

| # | Decision |
|---|---|
| 1 | **Protocols: both NFS and SMB/CIFS.** The full contract (Steps 2–5) is exercised on each. |
| 2 | **Host OS: WSL, Linux, and macOS.** Execution host for this session is **WSL2 (Ubuntu 26.04, real Linux kernel)** — that run covers the Linux NFS/SMB client path. **macOS** is a distinct client stack (its own `mount_nfs`/`mount_smbfs`) unreachable from this WSL session. The drill is one **host-agnostic script** that reproduces on all three. **Status: macOS run DEFERRED by owner (this session)** — recorded as *documented-not-executed*; the exact macOS procedure is captured in the Step 5 report so it can be run and pasted back on reactivation. |
| 3 | **Harness: stand up a disposable real NFS server and a real Samba (SMB) server inside WSL2 over loopback** and `mount -t nfs` / `mount -t cifs` them. Real kernel client + real server + real wire protocol — the layer where permission/lock/disconnection concerns live. |
| 4 | **Single-client only.** Cross-host, two-writers-on-the-same-`config/` locking stays out of scope (deployment decisions #6/#7 stand: one user per machine, one admin at a time). |
| 5 | **Both the project root and the `config/` directory live on the share**, so the atomic-commit + `flock` + history path runs on the real mount. |
| 6 | **Scope:** navigation/read + directory-creation + config commit/lock + a disconnection drill, all against the real mount, **on both protocols.** If any drill reveals a real defect, insert a fix step + test before continuing. |
| 7 | **Deliverable:** `reports/network_share_verification.md`, a `planning/planning.md` milestone section, and status updates to `provisioning_readme.md` / `migration_readme.md`. |
| 8 | **Workflow:** plan first; per-step work with a report to the owner and an explicit GO before the next step. No code changes are expected unless a defect is found. |

## Current state (verified from source)

- HOP has **no special network code**: mounted storage is "just another POSIX filesystem path." The whole storage contract is four primitives: `resolve()`/`contained()`/`inspect()` and the `O_NOFOLLOW` dir-fd `_mkdir` in `provisioning.py`, plus the `flock` + atomic-`os.replace` commit in `config_repository.py`.
- **Every** symlink/containment test is a local `tmp_path` + `Path.symlink_to()` fake (`test_resolution.py:140`, `test_provisioning.py:109/207`, `test_discovery.py:28`, `test_phase4.py:180/224`, `test_phase6.py:103/157`). Zero matches for `network`, `UNC`, or a real `mount`.
- The documented gap is explicit and recurring: permission/locking/disconnection behavior on a real network mount "still need a deployment check" (`provisioning_readme.md:87`); "validate the intended share before deploying creation workflows there" (`migration_readme.md:94`); "real mounted/network storage remain unverified" (`reports/phase6-verification.md:37`).
- Known NFS-sensitive spots to actually exercise: `os.replace` atomicity + `fsync`/dir-`fsync` reaching the server; `flock(LOCK_EX)` over NFS (advisory, via `lockd`); dir-fd `O_NOFOLLOW` open over NFS; inherited perms under NFS root-squash / export options; and clean failure (not hang, not corruption) when the share drops.

## In scope

1. **Harness (WSL2):** disposable real NFS server (and optionally Samba/SMB) exported over loopback, mounted; confirm the mount is a genuine `nfs`/`cifs` filesystem (`stat -f`, `df -T`, `mount`); record protocol + mount options.
2. **Navigation/read on the mount:** `resolve`/`inspect`/`contained`, `list_assets`/`existing_structure`, real symlink cases (internal allowed, escape rejected, dangling rejected), root-is-symlink rejection, ancestor canonicalization.
3. **Directory creation on the mount:** `Provisioner._plan` + `apply` building the full tree; `_mkdir` dir-fd `O_NOFOLLOW` traversal; inherited perms/umask/ownership under the share's export options (HOP does no chmod/chown — record actual behavior); root-parent-must-exist; unmounted-parent → conflict (not created); re-apply idempotency.
4. **Config commit + lock on the mount** (decision #5): `mutate` → `_atomic` (mkstemp+fsync+os.replace+dir-fsync), `flock` on `.write.lock`, history snapshot, optimistic-revision conflict detection.
5. **Disconnection drill:** drop the mount (unmount / stop server) mid-read, mid-creation, and mid-config-commit; verify clean failure (no hang), **no corruption**, prior `state.yaml` intact, and clean recovery after reconnect.
6. **Documentation + report** (decision #7).

## Out of scope

- Cross-host / multi-client concurrent locking (deployment decisions #6/#7 stand).
- Windows-native runtime (host only, not supported).
- Houdini/DCC-hosted verification (deployment decision #15 stands).
- Any new storage/protocol code — this is a verification milestone; a code change is only added if a drill exposes a real defect (decision #6).

## Step 1 — Harness (WSL2; no repository changes)

- In WSL2: install + start a real NFS server, export a scratch dir, `mount -t nfs 127.0.0.1:/<export> /mnt/hop_share`; confirm `stat -f -c %T` reports `nfs`. (Optionally: start Samba, `mount -t cifs //127.0.0.1/share /mnt/hop_smb`.)
- Record: protocol, server version, mount options, `df -T` line, and that writes/reads round-trip. This is the precondition for Steps 2–5.

## Step 2 — Navigation + creation on the real mount (WSL; no repository changes)

- Scratch config whose project root is on the NFS mount; run the full `resolve`/`list`/`existing_structure` set.
- Real symlink cases on the mount: internal (allowed), escape (rejected), dangling (rejected); root-is-symlink rejection.
- `hop-create preview` + `apply` building the full tree on the mount; inspect the created tree; re-apply (skip-existing); unmounted-parent conflict case.
- Record inherited perms/ownership/umask actually observed under the share's export options.

## Step 3 — Config commit + lock on the real mount (WSL; no repository changes)

- `--config-dir` on the NFS mount; perform a sequence of Admin mutations (create user/project, save) → verify `state.yaml` + history snapshot are valid on reload.
- Confirm `flock` serializes two local processes contending on `.write.lock` over the mount.
- Trigger an optimistic-revision conflict; verify the stale writer is refused cleanly.

## Step 4 — Disconnection drill (WSL; no repository changes)

- With the mount in use: drop it (unmount or stop the NFS server) during (a) a read, (b) a creation apply, (c) a config commit.
- Assert: clean non-zero failure with a diagnostic (no hang), **no partial/corrupt tree**, prior `state.yaml` intact (atomic `os.replace` held), and that HOP reloads cleanly after the mount is restored.
- If any of these hangs or corrupts, that is a real defect → insert a fix step + regression test here before Step 5.

## Step 5 — Documentation + report

- `provisioning_readme.md`: replace the "still need a deployment check" line with the verified status (protocol(s), host, single-client boundary, disconnection behavior) and link the report.
- `migration_readme.md`: update the "deferred" line to the verified status.
- `planning/planning.md`: "Network-share verification milestone implementation decisions" section (decisions, per-step evidence, environment record, out-of-scope, flagged self-decisions).
- `reports/network_share_verification.md`: modeled on the other milestone reports.
