---
name: gdrive-migrate
description: >-
  Safely migrate any scope of local user data—from a single folder to an external
  backup volume or an entire local disk—to Google Drive using the gdrive CLI so the
  local copy can be moved to Trash or deleted with full confidence. Handles smart
  user-data-only triage (skipping apps, system files, and rebuildable bloat),
  rate-limit-safe parallelization via subagents or /swarm, crash-safe atomic
  checkpointing and reboot resumption, independent byte/checksum verification, and
  optional user-approved Move to Trash. Use when the user invokes $gdrive-migrate
  or asks to migrate, archive, or offload local folders, backup volumes, or a whole
  Mac to Google Drive before deleting or factory-restoring.
---

# `gdrive-migrate` — Safe, Resumable, Parallel Local-to-Google-Drive Migration

Migrate any local target (a single folder, multiple directories, a Time Machine/external volume, or an entire live Mac) into Google Drive via the `gdrive` CLI while preserving the user's exact directory structure, preventing irreversible data loss, surviving power cuts/reboots without restarting, and offering safe Move-to-Trash only after independent verification passes.

## Core Invariants

1. **Strictly Read-Only Source Until Verified Phase 4:** NEVER delete, modify, or move any source file during Phases 1–3. Only touch local data in Phase 4 after 100% Phase 3 verification AND explicit user approval.
2. **Use `gdrive` CLI Exclusively:** Read the `gdrive` skill first. Use bare `gdrive readonly ...` and `gdrive mutate ...` only (request `gdrive.write({"id":"*"})` once upfront if sandbox-gated). Always pass `--json` to `gdrive mutate upload` and `--max 0 --json` to `gdrive readonly ls` (omitting `--max 0` silently truncates listings!).
3. **Preserve Exact File Structure:** Discover the target's actual directory layout dynamically—never assume or reorganize folders. Mirror paths 1:1 under `Archive - <TARGET_NAME> (<YYYY-MM-DD>)`, reserving only `_SYSTEM_AND_REBUILD/` (optional non-target configs/package lists) and `_MIGRATION_METADATA/` (manifests, symlink map, audit logs). Name dense-folder archives `<ExactFolderName>.zip`/`.tar`/`.tar.gz` in-place inside their exact parent folder alongside a `<ExactFolderName>_MANIFEST.md` (`<1 MB` per file) so future agents can locate anything via `gdrive readonly search --content-contains`.
4. **Crash-Safe Atomic Persistence (Never in `/tmp`):** Store all persistent migration state under `~/.local/state/gdrive-migrate/<migration_id>/` (deterministic from target canonical path so re-running after a reboot auto-detects and resumes). Write JSON state files atomically (`tmp` + `fsync` + `os.replace`) and append completed uploads to `fsync`'d `ledger.jsonl`. See [references/crash_recovery_and_trash.md](./references/crash_recovery_and_trash.md).
5. **Global Rate-Limit & `/tmp` Guards:** Enforce `<=6` simultaneous in-flight `gdrive` CLI calls globally via `fcntl.flock` slot pool, minute-boundary retry backoff (`15s–90s` full jitter, up to 12 attempts for `403 defaultPerMinutePerProject` / `429`), and an `fcntl.flock` `/tmp` disk-reservation ledger (`>=45 GiB` or `>=20%` free headroom, max 2 heavy `>2 GB` archive builds at once).

---

## Step 0: Check for Interrupted Migration (Auto-Resume) & Preflight

1. Compute the deterministic `migration_id` for the target path using [scripts/gdrive_migrate_lib.py](./scripts/gdrive_migrate_lib.py) (`--init` or `--status`).
2. **If `~/.local/state/gdrive-migrate/<migration_id>/state.json` already exists and `phase != "completed"`:**
   - Do **NOT** restart from scratch!
   - Clean any orphaned partial temp files in `/tmp/gdrive-migrate-<migration_id>/` and clear stale `/tmp` reservation locks.
   - Read `state.json`, `plan.json`, `folders.json`, and `ledger.jsonl` (ignoring any truncated trailing JSONL line from a power cut).
   - Tell the user you detected an interrupted migration (showing completed vs. remaining counts/bytes) and resume directly at the active phase (reconciling any in-flight Drive folders via `gdrive readonly ls --max 0 --json` so files uploaded right before a crash are adopted rather than duplicated).
3. **Fresh Preflight:**
   - Check `gdrive --version`, `gdrive readonly quota`, `df -h /` (and `/tmp`), and inspect the target root (`ls -la`, plus `diskutil apfs list` / `tmutil listbackups` if external/Time Machine volume).
   - **Live-Mac TCC Probe** (when target includes `~/` or `~/Library`): test read access on `~/Library/{Messages,Mail,Safari,Containers}`. If `EPERM`, stop and ask the user to grant Full Disk Access before continuing.

---

## Phase 1: Parallel Read-Only Discovery & Approval Gate

Consult [references/triage_and_live_mac.md](./references/triage_and_live_mac.md) for full triage rules.

1. **Choose Parallelism by Scope:**
   - **Small** (`<500 MB` & `<100` files): run [scripts/scan_source.py](./scripts/scan_source.py) directly (1 pass).
   - **Medium** (`0.5–15 GB` or `100–2,000` files): fan out 2–4 parallel workers (use `/swarm` Hydrogen workers if the user invoked `/swarm`; otherwise use `invoke_subagent`).
   - **Large** (`>15 GB`, `>2,000` files, backup volume, or full disk): fan out **5–8 parallel workers** dynamically partitioned across the target's actual top-level directories, git repos, cloud-sync folders, dotfiles/AI configs, and `~/Library` / non-home dirs.
2. **Mandatory Safety Checks During Scan:**
   - **Immediate safe pruning** of OS/app/cache bloat (never descend into `Caches`, `Logs`, Electron caches, or manifest-adjacent `node_modules`/`.venv`/`build`/`dist`/`target`).
   - **Context-aware dev pruning ONLY:** only skip `build`/`dist`/`target`/`env`/`node_modules`/`.venv` when adjacent to a project manifest (`package.json`, `Cargo.toml`, `pyproject.toml`, `pom.xml`, `.git`, etc.).
   - **NEVER blind-prune** `~/Library/Containers`, `/opt/homebrew/var`, `/usr/local/var`, `/private/var/at/tabs`, or Docker/VM volumes.
   - **`SF_DATALESS` Guard (`st_flags & 0x40000000`):** check before opening any file so cloud-evicted placeholders are cataloged without triggering kernel hydration onto the local SSD.
   - **Git Deep Audit:** run read-only `git -c safe.directory='*' --no-optional-locks` checking `status --ignored --porcelain`, `stash list`, and `for-each-ref` across ALL local branches/tags before calling any repo clean.
   - **Sensitive Local-Only Gate:** inventory filenames only (never secret contents) for `Keychains`, `.ssh`, `.gnupg`, `.aws`, `.kube`, `.netrc`, crypto wallets, password vaults, and `.env*`—require explicit user choice (encrypted archive vs. keep local vs. skip).
3. **Packaging Rules (Speed + Agent Findability):**
   - **Raw folder trees:** only for subtrees with `<=25–30` files AND keeping total raw files across the migration `<=1,500–2,000` (prioritizing searchable personal docs/PDFs/notes and large streamable media).
   - **`<ExactFolderName>.zip` + `_MANIFEST.md`** (in-place, Drive-previewable): dense folders exceeding the raw threshold.
   - **`<ExactFolderName>.tar` + `_MANIFEST.md`** (in-place, `followlinks=False`): already-compressed macOS bundles (`*.imovielibrary`, Lightroom Smart Previews) and `~/Library/Messages` (snapshot active SQLite DBs via `sqlite3 "file:<db>?mode=ro" ".backup '...'"`).
   - **`<ExactFolderName>.tar.gz` + `_MANIFEST.md`** (in-place): clean code/repos (preserving `.git`, branches, stashes, and valuable `.gitignored` data) and non-sensitive dotfiles/configs.
4. **Stop & Get User Approval:** Present the Keep vs. Skip manifest (sizes, file counts, packaging format, sensitive items, unpushed git work, unsynced cloud files) and wait for explicit approval before Phase 2. Save the approved plan atomically to `~/.local/state/gdrive-migrate/<migration_id>/plan.json`.

---

## Phase 2: Rate-Limit-Safe, Atomic Parallel Upload

1. **Coordinator Pre-Setup (Single-Threaded):**
   - Create `Archive - <TARGET_NAME> (<YYYY-MM-DD>)`, `_MIGRATION_METADATA`, and **ALL shared parent and shard-boundary Drive folders single-threaded** via `gdrive_migrate_lib.py`, persisting `folders.json` atomically so parallel workers can never race to create duplicate Drive folders.
2. **Balanced Sharding:**
   - Partition approved work across parallel workers balanced by **BOTH API call count AND byte volume** (split large multi-hundred-file directories by natural child subfolders, passing pre-created `parent_id`s).
3. **Atomic Execution via [scripts/gdrive_migrate_lib.py](./scripts/gdrive_migrate_lib.py):**
   - Acquire global `fcntl.flock` slot (`<=6` concurrent `gdrive` CLI calls across all workers).
   - Before building any archive in `/tmp/gdrive-migrate-<migration_id>/<worker>/`, acquire the `fcntl.flock` `/tmp` disk-budget reservation (`>=45 GiB` or `>=20%` free, max 2 heavy `>2 GB` builds at once).
   - Build archive (`followlinks=False`, skip sockets/FIFOs/`SF_DATALESS`), verify (`tar -tf`/`unzip -t`), compute `local_md5`, reconcile member count against source, generate `<ExactFolderName>_MANIFEST.md` (`<1 MB` per part), upload archive + manifest with `--json`, `fsync` into `ledger.jsonl`, then immediately unlink `/tmp` archive and release reservation.
   - For raw files, check pre/post `lstat` (mtime + size) to catch live-file drift during upload, compute `local_md5`, upload with `--json`, and `fsync` into `ledger.jsonl`.
4. **Upload Metadata:** Once all shards finish, upload `_ARCHIVE_INDEX.md` at the Drive archive root and upload `plan.json`, `ledger.jsonl`, and `_SYMLINKS.md` into `_MIGRATION_METADATA/`.

---

## Phase 3: Independent Parallel Verification

Run [scripts/verify_migration.py](./scripts/verify_migration.py) (parallelized across top-level Drive folders via workers for large migrations):

1. Reconcile Google Drive (`gdrive readonly ls --max 0 --json` & `gdrive readonly info --json`) **independently against the approved Phase 1 manifest (`plan.json`)**—not circularly against `ledger.jsonl` alone.
2. Assert for **100% of approved raw files and archives**:
   - Present in Drive and `trashed == false`
   - `drive_size == local_size` and (when returned by Drive) `drive_md5 == local_md5`
   - Zero duplicate sibling names in every Drive folder
   - Archive `member_count` matches expected source count; round-trip download + test-extract critical config/DB archives on full-disk migrations
   - Zero unresolved errors, zero mid-upload live-file drift, zero leftover `/tmp/gdrive-migrate-*` files
3. Present a concise verified report (Drive root link/ID, per-folder counts & bytes, archive IDs, intentionally skipped items, any unreadable/symlink/dataless/0-byte items, and explicit **SAFE / NOT SAFE** verdict).

---

## Phase 4: Ask Before Moving Local Copies to Trash

> [!CAUTION]
> **NEVER move to Trash or delete anything locally if Phase 3 had ANY missing file, size/MD5 mismatch, or unresolved error—or without explicit user confirmation.**

1. Only after **100% Phase 3 verification PASS**, ask the user clearly:
   - Summarize the exact local paths and bytes eligible to be moved to Trash (explicitly distinguishing **verified migrated items** vs. **un-migrated items that were skipped** so you NEVER accidentally trash a parent folder containing sensitive local-only files the user chose to keep local!).
   - Ask: *"All files are verified in Google Drive. Would you like me to move the migrated local copies to the Trash?"* (For an external APFS backup volume, ask if they want to delete the APFS volume by exact UUID instead; for a full-Mac factory wipe, present the Pre-Factory-Restore Checklist instead of trashing `~/`.)
2. **If and only if the user agrees:**
   - First run [scripts/move_to_trash.py](./scripts/move_to_trash.py) in `--dry-run` mode to verify the exact list of paths against `plan.json` + `verification.json` (refuses to trash anything not verified!).
   - Execute `move_to_trash.py --execute`, which safely moves each verified item to the OS Trash (macOS Finder / collision-safe `~/.Trash` fallback—NEVER `rm -rf`), appends every trashed path atomically to `trash_log.jsonl`, marks `state.json` as `"completed"`, and reports exact space freed / ready to empty from Trash.
