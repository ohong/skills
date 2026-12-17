# Crash Recovery, Atomic Persistence & Safe Move-to-Trash Protocol

## 1. Persistent State Layout (Survives Power Loss & Reboots)

Never store durable migration state in `/tmp` (macOS wipes `/tmp` on reboot). Store all migration state in:

```text
~/.local/state/gdrive-migrate/<migration_id>/
├── state.json         # Current phase, target root, Drive root ID, timestamps (atomic replace)
├── plan.json          # Approved Phase 1 Keep/Skip manifest + shards (atomic replace)
├── folders.json       # Pre-created Drive folder path -> folder_id map (atomic replace)
├── ledger.jsonl       # Append-only fsync'd log of every completed upload (raw & archive)
├── verification.json  # Phase 3 independent verification results (atomic replace)
├── trash_log.jsonl    # Append-only fsync'd log of Phase 4 moved-to-Trash items
├── gdrive.lock        # Global fcntl concurrency pool lock directory (6 slot files)
└── tmp_budget.json    # fcntl-locked /tmp reservation ledger (cleared on reboot resume)
```

`migration_id` is deterministic from `os.path.realpath(source_root)`: `<sanitized_basename>-<sha256[:8]>`.

### Atomic Write Rule
Every JSON state file MUST be written via:
1. Write full UTF-8 JSON to `<path>.tmp.<pid>` in the same directory.
2. `f.flush(); os.fsync(f.fileno())`.
3. `os.replace(tmp_path, path)` (POSIX atomic rename).
4. `fsync` parent directory when creating new files.

Every JSONL ledger append MUST write a single newline-terminated JSON line followed by `f.flush(); os.fsync(f.fileno())`.

---

## 2. Interrupted-Run Resume Protocol (After Crash / Reboot / Cancel)

When `gdrive-migrate` starts for a target whose `state.json` already exists and `phase != "completed"`:

1. **Sanitize Ledger:** Read `ledger.jsonl` line-by-line; if the very last line is incomplete/corrupt JSON (power cut mid-write), truncate that incomplete trailing line safely and rewrite atomically.
2. **Clean Orphaned `/tmp` Staging:** Delete `/tmp/gdrive-migrate-<migration_id>/` (any half-built `.tar`/`.zip` from before the reboot) and reset `tmp_budget.json` to empty reservations.
3. **Reuse Existing Drive Root & Folders:** Load `root_id` from `state.json` and `folders.json`. Verify `root_id` still exists and is not trashed via `gdrive readonly info <root_id> --json`.
4. **Reconcile In-Flight Uploads (No Duplicates):** Before uploading a file/archive not marked `uploaded` in `ledger.jsonl`, `DriveUploader` lists the target `parent_id` via `gdrive readonly ls <parent_id> --max 0 --json` (normalized to NFC Unicode). If a non-folder child with the exact same name AND `drive_size == local_size` already exists (meaning it finished uploading milliseconds before power loss, prior to `ledger.jsonl` fsync), record it in `ledger.jsonl` with `"status": "adopted_existing"` instead of re-uploading!
5. **Resume Remaining Work Only:** Skip all items already marked `uploaded` or `adopted_existing` in `ledger.jsonl`. Proceed straight through Phase 2 -> Phase 3 -> Phase 4.

---

## 3. Global Rate-Limit & Disk-Space Concurrency Controls

- **Global `gdrive` CLI Slot Pool (`<=6` Concurrent Calls):** Each worker acquires one of 6 `fcntl.flock` slot files (`slot-0.lock` .. `slot-5.lock`) before invoking `gdrive`, releasing it immediately when `gdrive` exits. This guarantees that even 8 parallel swarm workers never exceed 6 simultaneous `gdrive` CLI calls.
- **Minute-Boundary Quota Backoff:** Google Drive's shared OAuth project enforces a rolling 60-second `Queries` limit (`defaultPerMinutePerProject`). On `403` (`rateLimitExceeded` / `RATE_LIMIT_EXCEEDED` / `defaultPerMinutePerProject`) or `429`, back off `15s–90s` with full jitter across up to **12 attempts** (`>=5 min` total retry budget). Fail fast on non-retryable 404/401/permission errors.
- **Shared `/tmp` Disk-Budget Reservation:** Before building any archive, acquire `fcntl.flock` on `tmp_budget.json`, check:
  - `(shutil.disk_usage('/tmp').free - sum(active_reservations) - estimated_bytes) >= max(45 GiB, 20% of disk)` (capped at `free - 10 GiB` if the host disk is tiny), AND
  - At most **2** active heavy (`>2 GiB`) archive builds globally.
  If unavailable, sleep briefly and retry until another worker finishes uploading and unlinks its `/tmp` archive.

---

## 4. Phase 4 Safe Move-to-Trash Protocol

1. **Strict Pre-Conditions (Enforced by `scripts/move_to_trash.py`):**
   - `verification.json` MUST exist and show `all_passed == true`, `missing_drive_ids == []`, `size_mismatches == []`, `md5_mismatches == []`, `unresolved_errors == []`.
   - User MUST explicitly confirm moving local copies to Trash after reading the Phase 3 report.
2. **Preventing Accidental Loss of Un-Migrated Siblings:**
   - Never trash a parent directory that contains **kept-local** items (e.g., sensitive keys, `.ssh`, crypto wallets, or skipped personal folders the user chose not to upload).
   - `move_to_trash.py` only accepts explicit verified file/directory paths from the approved migration manifest. If a directory had mixed migrated + kept-local items, trash only the individual verified files/subfolders (and explicitly ask before trashing regenerable bloat like `node_modules` inside it).
3. **OS Trash Mechanism (Reversible — Never `rm -rf`):**
   - On macOS: prefers Finder AppleScript (`tell application "Finder" to delete POSIX file ...`, which preserves macOS "Put Back" metadata!), falling back to atomic collision-safe `shutil.move` into `~/.Trash/` (appending a timestamp suffix if a same-named item already exists in `~/.Trash`).
   - On Linux: follows FreeDesktop Trash spec (`~/.local/share/Trash/{files,info}`).
   - Appends every moved item (`src`, `trash_path`, `size_bytes`, `ts`) to `fsync`'d `trash_log.jsonl`.
4. **Special Cases:**
   - **External Time Machine / APFS Volume:** Moving a whole Time Machine volume to Trash doesn't work; instead, after explicit confirmation, run `diskutil apfs deleteVolume <EXACT_VOLUME_UUID>` (verified immediately beforehand with `diskutil info`).
   - **Full Live Mac Pre-Factory-Restore:** Do NOT trash `~/`; instead present the Pre-Factory-Restore Checklist (zero unpushed git work, cloud sync verified, deactivate seat-locked app licenses like Adobe/JetBrains/iLok, transfer device-bound 2FA/Passkeys/Secure Enclave keys, sign out of iCloud & Find My, then run macOS **Erase All Content and Settings**).
