---
name: gdrive-migrate
description: Copy local files to Google Drive with the gdrive CLI, prove the copy, and only then offer to trash the local originals. Use to migrate, archive, or offload a folder, an external or backup volume, or a whole Mac before deleting or erasing it.
---

# gdrive-migrate

Copy a local target to Google Drive, prove the copy, and report what is safe to remove. Removing local files is a separate step that needs a passed verification and the user's explicit yes.

Read the `gdrive` skill first for its commands and write permission, and confirm with `gdrive <namespace> <command> --help` anything this run depends on. The helpers in `scripts/` handle state, resume, retries and the limit on concurrent `gdrive` calls; run each with `--help` for its options.

When the target is a home folder, a system volume or a whole Mac, read [references/whole-mac.md](references/whole-mac.md) before scanning.

## Rules

1. Leave the source unchanged until step 6. Write local state only under `~/.local/state/gdrive-migrate/`, and scratch archives only under `/tmp/gdrive-migrate-<id>/`.
2. On Drive, create items only inside this migration's root folder, tracked by its ID. Leave everything else on the user's Drive alone.
3. Keep by default. Skip only what a reinstall or rebuild recreates exactly, and record the reason. When unsure, keep it or ask.
4. An unreadable path is unresolved, not empty. Record every permission error and carry it into the report.
5. Read no cloud-only placeholder. The scripts check the `SF_DATALESS` flag before reading a file; `tar`, `git` and hashing tools do not, so check `is_dataless` in the library before running anything else on a path.
6. Store symlinks as links and record their targets.
7. Keep secrets out of plain uploads, logs, manifests and messages; list sensitive files by path only. The user decides per group: an encrypted disk image they create themselves, an offline transfer, or stay local.
8. Mirror the source's folder structure and names. Reorganising is out of scope.

## Steps

1. **Resume or start.** Run `scripts/gdrive_migrate_lib.py <target>`. If it reports an unfinished migration, tell the user what is done and what remains, then continue from that phase; the uploader skips finished items and adopts files that reached Drive just before a crash. Otherwise check `gdrive readonly quota` and local free space.
2. **Scan.** Run `scripts/scan_source.py <target> --out <state_dir>/scan.json`. It reports size per top-level folder, repositories with local-only work, sensitive paths, cloud-only placeholders and unreadable paths. Mark each folder keep, skip (with reason) or sensitive, going deeper where a folder mixes them.
   Done when every folder under the target has one mark and every unreadable path is listed.
3. **Plan and approve.** Choose packaging:
   - Upload documents and large media as raw files, so Drive can search and preview them.
   - Make one `.tar.gz` per unit that only works whole (a git repository with its `.git`, an app bundle, a document package) and per folder with too many small files to upload one by one. Name it `<ExactFolderName>.tar.gz` and put it where the folder sits. Keep unrelated folders in separate archives.
   - Beside each archive, plan a `<ExactFolderName>_MANIFEST.txt` listing its original path and members.

   Write `plan.json` to the state directory with `expected_items` (one `{drive_path, size_bytes}` per raw file, one `{drive_path}` per archive and manifest) and `trashable_verified_paths` (the local paths the plan fully covers). Show the user total size against free Drive space, what is skipped and why, what is sensitive, and anything unreadable. Upload nothing until they approve.
4. **Upload.** Create the root `Archive - <target name> (<date>)` and record its ID in `state.json` as `drive_root_id`. Drive every upload through `ResumableDriveUploader` in `scripts/gdrive_migrate_lib.py`, and build archives with its `build_tar`, which checks each archive against its file list. Pass an archive's source paths to `upload_file` as `extra={"source_paths": [...]}`. Delete a scratch archive only after its upload is recorded. For a large target, run the uploader as one detached process; several agents add nothing, because bandwidth and Drive's limits set the speed. If uploads keep failing on a rate or daily limit, stop and rerun later: finished items are skipped.
   Done when the ledger has no `error` entries and every plan item is recorded.
5. **Verify.** Run `scripts/verify_migration.py <state_dir>`, ideally from a worker that did not upload. It passes only when every plan item is on Drive with matching size and md5, nothing is trashed or duplicated, and no source file changed during upload. Then download one raw file and one archive of each kind, extract, and compare with the source. Upload `plan.json`, the ledger and a short restore note into `_MIGRATION_METADATA/`.
   Report NOT SAFE unless the script passes and every restore test matches. List what you verified, what you could not, and what was skipped.
6. **Trash, only if asked.** After a passed verification, list the exact local paths that are verified and those that stayed local, and ask whether to move the verified ones to Trash. On a yes, run `scripts/move_to_trash.py <state_dir>` as a dry run, show the list, then run it with `--execute`. It refuses without a passed verification and moves items to the Trash, never deletes them. For a whole Mac, give the pre-erase checklist from the reference instead.
