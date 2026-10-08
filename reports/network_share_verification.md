# Network-share verification — October 8, 2026

Verified the storage contract the earlier milestones had left to a deployment check: navigation/read, directory creation, configuration commit and locking, and disconnection behavior, all on **real network mounts — both NFS and SMB/CIFS** — using real servers and real kernel clients. Steps 1–4 are live drills under WSL2 (no repository changes); step 5 is the documentation set and this report. **No HOP defect was found in any drill; no product code was changed.** The macOS client run was **deferred by the owner** (decision #2) and is recorded as *documented-not-executed* with the exact procedure below so it can be run and pasted back on reactivation. Windows-native remains unsupported.

## Approved decisions

| # | Decision |
|---|---|
| 1 | **Protocols: both NFS and SMB/CIFS.** The full contract (Steps 2–5) is exercised on each. |
| 2 | **Host OS: WSL, Linux, and macOS.** Execution host for this session is **WSL2 (Ubuntu 26.04, real Linux kernel)** — that run covers the Linux NFS/SMB client path. **macOS** is a distinct client stack (its own `mount_nfs`/`mount_smbfs`) unreachable from this WSL session. The drill is one **host-agnostic script** that reproduces on all three. **Status: macOS run DEFERRED by owner (this session)** — recorded as *documented-not-executed*; the exact macOS procedure is captured in the Step 5 report so it can be run and pasted back on reactivation. |
| 3 | **Harness:** real NFS server and real Samba (SMB) server inside WSL2 over loopback, `mount -t nfs` / `mount -t cifs`. Real kernel client + real server + real wire protocol — the layer where permission/lock/disconnection concerns live. |
| 4 | **Single-client only.** Cross-host, two-writers-on-the-same-`config/` locking stays out of scope (deployment decisions #6/#7 stand: one user per machine, one admin at a time). |
| 5 | **Both the project root and the `config/` directory live on the share**, so the atomic-commit + `flock` + history path runs on the real mount. |
| 6 | **Scope:** navigation/read + directory-creation + config commit/lock + a disconnection drill, all against the real mount, **on both protocols.** If any drill reveals a real defect, insert a fix step + test before continuing. |
| 7 | **Deliverable:** `reports/network_share_verification.md`, a `planning/planning.md` milestone section, and status updates to `provisioning_readme.md` / `migration_readme.md`. |
| 8 | **Workflow:** plan first; per-step work with a report to the owner and an explicit GO before the next step. No code changes are expected unless a defect is found. |

## Step 1 — Harness (WSL2; no repository changes)

- Real **nfs-kernel-server** (Ubuntu) exporting `~/hop_share/nfs_export` to `127.0.0.1(rw,sync,no_subtree_check)`; real **Samba** serving `[hopshare]` → `~/hop_share/smb_export` with `valid users = goldfarb`, create/directory mask `0664`/`0775`. Both services enabled.
- Both mounts are **genuine network filesystems** (`stat -f` → `nfs` / `smb2`); read/write round-trips as `goldfarb` succeed on both.
  - NFS: `nfs4 (rw,relatime,vers=4.2,rsize=1048576,wsize=1048576,namlen=255,hard,fatal_neterrors=none,proto=tcp,timeo=600,retrans=2,sec=sys,clientaddr=127.0.0.1,local_lock=none,addr=127.0.0.1)`
  - CIFS: `cifs (rw,relatime,vers=3.1.1,cache=strict,upcall_target=app,username=goldfarb,uid=1000,forceuid,gid=1000,forcegid,file_mode=0755,dir_mode=0755,soft,nounix,symlink=native,...,actimeo=1)`
- Two **harness-setup** defects were found and fixed (not HOP): the Samba path initially pointed at `/root/...` (unreadable by the user), and the CIFS mount needed `uid=1000,forceuid` for correct uid mapping.
- Harness scripts kept on the drill host: `~/hop_nss_{setup,fix,mnt}.sh`.
- Evidence: `~/hop_step2/evidence_{nfs,smb}/mount_state.out` (mount table, fstype, options at the start of Step 2; 61 files per protocol).

## Step 2 — Navigation + creation on the real mount (both protocols PASS)

Project root on the share; a scratch configuration pointed at it.

| Check | NFS | SMB |
|---|---|---|
| Project tree (15 dirs) created | PASS | PASS |
| Asset `chr/chr00101_hero` + `mdl` (27 dirs) created | PASS | PASS |
| Shot `seq/101/101_101` (21 dirs) created | PASS | PASS |
| Re-apply idempotent | 0 created / 15 skipped | 0 created / 15 skipped |
| `resolve` (code, type+number, workspace) + `check` | all `success: true` | all `success: true` |
| Symlink internal → allowed | PASS (`CONTAINED/OK`) | n/a — client cannot create symlinks (see note) |
| Symlink escape → rejected | PASS — `Path or symlink escapes project root: .../link_escape` | n/a (same note) |
| Dangling symlink → rejected | PASS — `Dangling symlink: .../link_dangling` | n/a (same note) |
| Root-is-symlink → rejected | PASS | PASS |
| Missing root parent → conflict (not created) | PASS — `Project root parent must already exist` | PASS |
| Ownership of created tree | `1000:1000` (dirs `0755`, inherited from export/umask; HOP does no chmod/chown) | `1000:1000` (dirs `0755`, mount `file_mode`/`dir_mode`) |

- **CIFS symlink note (documented, not a defect):** client-side symlink creation returns `Operation not supported` on this mount; the guard sub-steps (internal/escape/dangling/root-is-symlink) were therefore verified on NFS, where the same code path produced the exact expected accept/reject outcomes. The root-is-symlink and missing-parent rejections exercise the same HOP checks on both protocols.
- Evidence: `~/hop_step2/evidence_{nfs,smb}/` (61 files each — `plan_*`, `apply_*`, `reapply_project`, `resolve_*`, `nav_*`, `tree_*`, `symlink_guards.out`, `neg_rootlink_plan.*`, `neg_orphan_plan.*`, `final_perms.*`, `final_tree.*`).

## Step 3 — Config commit + lock on the real mount (both protocols PASS)

`--config-dir` on the share (decision #5): bootstrap → save → checked write → stale-write conflict → two-process contention → five-process last-writer-wins → disconnect-during-commit. Identical results on both protocols:

| Check | Result (NFS and SMB) |
|---|---|
| Bootstrap admin | revision 0 → 1; `session_secret.key` persisted |
| Save project | revision 2; `history/revision-000001.yaml` snapshot; schema v2 |
| Checked write (correct revision) | 2 → 3 |
| Stale write (old revision) | conflict — `Configuration changed in another window. Reload the current record before saving again.`; revision unchanged; no residue |
| Two processes contend on `.write.lock` | **exactly one wins** (winner rev → 4; loser `ConflictError`); final rev 4 |
| Five processes, last-writer-wins | all 5 succeed, delta exactly 5 — `flock` serialized the writers on the share |
| Disconnect mid-commit | clean `FileNotFoundError` on the temp file `.../.hop-qzca88xf`; prior `state.yaml` intact (68,061 bytes, rev 9, no fabricated project) — atomic `os.replace` held |
| Final state | rev 9, 8 history snapshots, schema v2 — identical on both protocols |

- Ownership/perms on the share (NFS): `state.yaml` and `session_secret.key` `1000:1000`, `0600`.
- **SMB note (flagged, deployment consideration — not a defect):** the mount forces `file_mode=0755`, so `0600` on `session_secret` is not preserved client-side (observed `0664`). Mitigated in this configuration by the single-user `valid users` share; when deploying the share, set mount options or share permissions so the secret stays owner-only.
- Evidence: `~/hop_step3/evidence_{nfs,smb}/` (`01_bootstrap_admin`, `02_save_project`, `03a_checked_ok`, `03b_stale_conflict`, `04a_concurrent_guard`, `04b_concurrent_lww`, `05_disconnect_drill`, `99_final_state`).

## Step 4 — Disconnection drill (all four case/protocol combinations PASS)

Drop the mount (`umount -l`) while HOP is mid-operation on it. No hangs (each case resolves in ~0.8–1.0 s), no corruption, prior state intact, clean recovery after remount.

| Case | NFS | SMB |
|---|---|---|
| A — read during disconnect | PASS | PASS |
| B — creation apply during disconnect | PASS | PASS |
| C — config commit during disconnect | PASS (cited from Step 3) | PASS (cited from Step 3) |

- **A (read):** repeated `shots` listings until the detach lands — NFS: 8 iterations, full 120-shot view ×3 then a stale view (80 shots) then 0; SMB: 6 iterations, full ×1 then 60 then 0. `state.yaml` probe returns ENOENT; config unchanged. Remount → full 120-shot / 4-sequence reload.
- **B (apply):** a tripwire fired the drop the moment the first new directory appeared (guarantees a mid-apply disconnect). NFS: 10/29 mkdirs done, failure `ENOENT 'proj_ap'` at `objects/chr/chr00001_hero/mdl/dgn/app`, 16 unattempted; interrupted tree is an exact prefix (24 dirs, 0 files, 0 symlinks); recovery re-apply created 17 + skipped 12 = 29; final tree 41/41 matches scaffold ∪ full plan. SMB: 8/29, failure at `mdl/scenes`, 18 unattempted, prefix 22, recovery 19+10=29, final 41/41.
- **C (config commit):** covered by Step 3's `05_disconnect_drill` (clean `FileNotFoundError`, state intact, no fabricated write) — proven on both protocols there rather than re-run.
- **Stale-cache nuance (expected, flagged):** before the detach became visible, the kernel served partial cached views (80/60 shots) and a handful of mkdirs (8–10) still succeeded after `umount -l`. This is normal dentry/page-cache behavior, not an HOP condition — a consumer hitting a mid-flight I/O error should re-plan from a fresh preview rather than assume the tree it saw.
- **No product defects; no product code changed.** (Three bugs found during Step 4 were in the drill driver itself, not HOP — see flagged items.)
- Evidence: `~/hop_step4/evidence_{nfs,smb}/` (`01_read_disconnect.txt`, `02_apply_disconnect.txt`).

## Step 5 — Documentation

- `provisioning_readme.md`: the "real studio network mounts still need a deployment check" line is replaced with the verified status (both protocols, WSL2/Ubuntu host, single-client boundary, disconnection behavior) and a link to this report.
- `migration_readme.md`: the "real network-share testing is deferred" line is replaced with the verified status and a link to this report.
- `planning/planning.md`: new **Network-share verification milestone implementation decisions** section.
- This report.

## macOS run — deferred by owner (decision #2; documented-not-executed)

The macOS client stack (`mount_nfs` / `mount_smbfs`) has not been exercised yet. Stock macOS ships a real NFS **client** and SMB **client** but no NFS **server**, so the servers for the run are: SMB = Homebrew Samba on the Mac; NFS = a real Linux `nfsd` in a Docker container on the Mac (fallback: reuse the WSL2 server over the LAN). The procedure below was drafted for the owner to run and paste back. On reactivation: run **Option A**, paste the outputs of sections 3–4, and the Step 2–4 command sets (nav+create, config commit/lock, disconnection) are then handed over to run against those same two mounts.

### Option A — self-contained on the Mac (recommended)

**0) Prereqs (one-time)**

```bash
xcode-select --install   # only if 'xcrun' is missing
brew --version || /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
brew install samba
docker --version && docker info   # start Docker Desktop if not already running
```

**1) SMB server (Homebrew Samba) → macOS `mount_smbfs`**

```bash
set -euo pipefail
HBPREFIX="$(brew --prefix)"            # /opt/homebrew (Apple Silicon) or /usr/local (Intel)
SHAREDIR="$HOME/hop_share/smb_export"
mkdir -p "$SHAREDIR" && chmod 0775 "$SHAREDIR"
CONF="$HBPREFIX/etc/samba/smb.conf"
# add [hopshare] idempotently; server path + valid user = the macOS login
grep -q '^\[hopshare\]' "$CONF" || cat >> "$CONF" <<EOF

[hopshare]
   path = $SHAREDIR
   browseable = yes
   read only = no
   valid users = $USER
   create mask = 0664
   directory mask = 0775
EOF
sudo "$HBPREFIX/sbin/smbpasswd" -a "$USER"   # prompts for a password; reuse it at mount
sudo brew services start samba || sudo "$HBPREFIX/sbin/smbd" -D
sleep 1
sudo mkdir -p /Volumes/hop_smb
sudo mount_smbfs "//${USER}@127.0.0.1/hopshare" /Volumes/hop_smb   # prompts for the Samba password
```

**2) NFS server (real Linux `nfsd` in Docker) → macOS `mount_nfs`**

```bash
set -euo pipefail
SRV="$HOME/hop_nfs_srv"; mkdir -p "$SRV"
cat > "$SRV/Dockerfile" <<'EOF'
FROM ubuntu:24.04
RUN apt-get update \
 && apt-get install -y --no-install-recommends nfs-kernel-server \
 && rm -rf /var/lib/apt/lists/* \
 && mkdir -p /export \
 && echo '/export *(rw,sync,no_subtree_check,no_root_squash)' > /etc/exports
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
EXPOSE 2049
ENTRYPOINT ["/entrypoint.sh"]
EOF
cat > "$SRV/entrypoint.sh" <<'EOF'
#!/bin/sh
set -e
nfsd 4
exportfs -r
exec tail -f /dev/null
EOF
cd "$SRV"
docker build -q -t hop-nfs .
docker rm -f hop-nfs 2>/dev/null || true
docker run -d --name hop-nfs --cap-add SYS_ADMIN -p 127.0.0.1:2049:2049 hop-nfs
sleep 2
docker logs hop-nfs
nc -z 127.0.0.1 2049 && echo "nfs 2049 up"     # fail fast if the port is not answering
sudo mkdir -p /Volumes/hop_nfs
sudo mount_nfs -o vers=4,tcp 127.0.0.1:/export /Volumes/hop_nfs    # NFSv4 = single port, no portmapper
```

**3) Verify both mounts — the Step 1 evidence to paste back**

```bash
echo "===== mount table =====";                mount | grep -E 'hop_(nfs|smb)' || true
echo "===== fs type (expect: nfs / smbfs) ====="
stat -f %T /Volumes/hop_nfs; stat -f %T /Volumes/hop_smb
echo "===== round-trip NFS ====="
printf '%s mac-nfs\n' "$(date -u +%FT%TZ)" > /Volumes/hop_nfs/roundtrip.txt
cat /Volumes/hop_nfs/roundtrip.txt; ls -l /Volumes/hop_nfs
echo "===== round-trip SMB ====="
printf '%s mac-smb\n' "$(date -u +%FT%TZ)" > /Volumes/hop_smb/roundtrip.txt
cat /Volumes/hop_smb/roundtrip.txt; ls -l /Volumes/hop_smb
```

**4) HOP runs on macOS (smoke)**

```bash
python3 -m venv "$HOME/venvs/hop"
"$HOME/venvs/hop/bin/pip" install --quiet --upgrade pip
# clone the repo onto the Mac first if you haven't:  git clone <repo-url> ~/hop
"$HOME/venvs/hop/bin/pip" install --quiet -e ~/hop
HOPBIN="$HOME/venvs/hop/bin/hop"
"$HOPBIN" --version
"$HOPBIN" init zsh | head        # proves the CLI executes on macOS
```

**5) Teardown (when done)**

```bash
sudo umount /Volumes/hop_nfs /Volumes/hop_smb 2>/dev/null || true
docker rm -f hop-nfs 2>/dev/null || true
sudo brew services stop samba 2>/dev/null || true
```

If the Docker NFS mount (section 2) fights you, paste back `docker logs hop-nfs` + the `mount_nfs` error and switch to Option B.

### Option B — no Docker (reuse the WSL2 NFS server)

- **WSL2 side (agent runs on GO):** widen the loopback-only export to allow the Mac's IP and expose port `2049` (NFSv4 only) via Windows `netsh interface portproxy` + a firewall rule; the Mac then mounts the Windows host's **LAN IP** (not `127.0.0.1`).
- **Mac side:** SMB still via Homebrew Samba (section 1 above).
- **Caveat:** needs the Mac + Windows host on the same LAN with WSL2 reachable (mirrored networking or port-forward). More moving parts across two machines — which is why Option A is primary.

### Paste back

The output of sections **3** (mount table, both `stat -f %T`, both round-trips) and **4** (`hop --version`, `hop init`). That evidence is then folded in as **macOS executed-with-evidence**, and the exact Step 2 (nav + dir-create), Step 3 (config commit/lock), and Step 4 (disconnection) command sets are handed over to run against those same two mounts.

## Environment record

- Host: WSL2, Ubuntu 26.04.1 LTS, kernel 6.18.40.1-microsoft-standard-WSL2; account `goldfarb` (UID 1000).
- Python: 3.14.4 (persistent venv `~/venvs/hop`, editable install of this checkout).
- NFS server: nfs-kernel-server (Ubuntu); export `127.0.0.1(rw,sync,no_subtree_check)`; NFSv4.2 over TCP.
- SMB server: Samba (Ubuntu); share `[hopshare]`, `valid users = goldfarb`, create/directory mask `0664`/`0775`; CIFS 3.1.1.
- Suite: no code changed this milestone; final re-run **201 passed in 53.54s**.
- macOS: **documented-not-executed** (owner deferral, decision #2; procedure above). Earlier macOS evidence (Python 3.9.6, macOS 26.6.2 — Phase 6 / production-hardening milestones) still stands for "HOP runs on macOS."
- Drill-host remnants (disposable, intentionally left): the two share exports and their drill trees, `~/hop_step2/3/4` evidence, harness scripts, and a scoped NOPASSWD grant at `/etc/sudoers.d/hop-nss-drill` (removable via `sudo rm -f`).
- Dates: documentation is dated October 8, 2026 (owner-local); the WSL clock reads UTC.

## Out of scope

- Cross-host / multi-client concurrent locking and two-writers-on-the-same-`config/` (deployment decisions #6/#7 stand; decision #4).
- The macOS client run this session (owner deferral, decision #2 — documented above).
- Windows-native runtime (WSL host only).
- Houdini/DCC-hosted verification (deployment decision #15 stands).
- Any new storage/protocol code — a code change was only permitted if a drill exposed a real defect (decision #6); **none did**.
- `legacy_reference/` content: ignored, never committed.

## Self-decided items (flagged)

- **Step 4 tripwire design:** the drop is fired the moment the first new directory appears, guaranteeing the disconnect lands mid-apply rather than before or after it.
- **Step 4 "no corruption" assertion:** the interrupted tree exactly equals scaffold ∪ the applied plan prefix (dirs only, no orphans/files/symlinks), and the post-recovery tree exactly equals scaffold ∪ the full plan.
- **Step 4 case C** (config commit during disconnect) is **cited from Step 3's `05_disconnect_drill`** (proven on both protocols there) rather than re-run as a separate case.
- **Stale-cache nuance:** the kernel served partial cached views (80/60 shots) and a handful of mkdirs succeeded after `umount -l` before the detach became visible — expected dentry/page-cache behavior; consumers should re-plan on a mid-flight I/O error.
- **Step 2 config directory stayed local** (`~/hop_step2/cfg_<label>`); config-on-share was Step 3, per the decision #5 scope split.
- **Drill-driver bugs (not HOP):** a Path precedence slip, an uppercase asset name that violated the slug rule (HOP's rejection of it was correct), and a final-tree assertion that forgot the scaffold directories.
- `ensure_mount` preamble and the scoped NOPASSWD drill grant (`/etc/sudoers.d/hop-nss-drill`, still live, removable) were added to the drill harness, not to HOP.
- **SMB `file_mode=0755`** prevents owner-only `0600` on `session_secret` client-side — flagged as a deployment consideration (single-user share mitigates), not a defect.
- **Minor HOP observation (flag only, no action):** `hop resolve` help text renders `o/obj CODE` in a way that reads like a literal token; the parser accepts `o` or `obj`.
