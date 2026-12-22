---
name: gdrive-migrate
description: Copy local files to Google Drive with the gdrive CLI, prove the copy, and only then offer to trash the local originals. Encodes saved fast-path defaults (skip iCloud/Photos/Messages/Notes/app data/Trash/sensitive files, auto-push dirty remote git repos to an archive branch, keep local-only repos and personal files, standard verification + restore tests). Use to migrate, archive, or offload a folder, an external or backup volume, or a whole Mac before deleting or erasing it.
---

# gdrive-migrate

Copy a local target to Google Drive, prove the copy, and report what is safe to remove. Removing local files is a separate step that needs a passed verification and the user's explicit yes.

Read the `gdrive` skill first for its commands and write permission, and confirm with `gdrive <namespace> <command> --help` anything this run depends on. The helpers in `scripts/` handle state, resume, retries and the limit on concurrent `gdrive` calls; run each with `--help` for its options.

When the target is a home folder, a system volume or a whole Mac, read [references/whole-mac.md](references/whole-mac.md) before scanning.

## Saved defaults (do not re-ask unless overridden)

Apply these standing preferences automatically on every run so you skip repetitive triage questions:

- **Skip iCloud & Apple-synced data:** iCloud Drive (`~/Library/Mobile Documents`, plus `~/Desktop` and `~/Documents` when verified iCloud-synced — **still keep** local-only git repos with no remote), Apple Photos Libraries (`Photos Library.photoslibrary`, `~/Library/Photos`), Messages, Notes, Contacts, Calendars, Safari and Keychains.
- **Skip app data & rebuild lists:** `~/Library/{Application Support,Containers,Group Containers,Preferences,Mail,WebKit,HTTPStorages,Cookies,Caches,Logs,Saved Application State}`, app dot-folders (`.cursor`, `.vscode`, `.windsurf`, `.lmstudio`, `.claude`, `.antigravity`, `.gemini`, `.t3`, `.ollama`), and installed-app rebuild lists. Still keep personal shell/git dotfiles (`.zshrc`, `.gitconfig`, `.p10k.zsh`, `.tmux.conf`, `.profile`, `.bashrc`, `.zprofile`, `.zshenv`, `.gitignore_global`).
- **Skip Trash & large re-downloadable bloat:** all of `~/.Trash`, Docker/VM disks (`Docker.raw`, UTM, OrbStack, Parallels), raw macOS `ScreenRecordings`, commercial films/standup, local AI models, cloud sync DBs (`FileProvider`, `CloudDocs`, `DriveFS`), and standalone rebuildable venvs.
- **Skip sensitive files:** exclude `.ssh`, Keychains, password managers (`1Password`, `~/.config/op/config`), crypto wallets, `.env*`, `.pem`/`.key`, browser `Login Data`/`Web Data`/`Cookies`/`*.binarycookies`, shell histories, and secret-pattern matches from both Drive and git pushes. Do not prompt for an encrypted `.dmg` unless requested.
- **Git repos:**
  - *With a remote:* if clean and pushed, skip. If dirty, untracked or unpushed, create branch `oh-<machine>-snapshot` (plus `-<branch>` for extra unpushed branches), stage only non-sensitive, non-dataless, non-dep changes, commit, push (`GIT_TERMINAL_PROMPT=0`), verify exact SHA via `git ls-remote`, then skip from Drive. If push is denied (read-only upstream), fall back to archiving it to Drive.
  - *With no remote:* keep and archive to Drive as `<RepoName>.tar.gz` + `<RepoName>_MANIFEST.txt`.
- **Drive naming:** `<Machine Short Name> Archive (<Mon YYYY>)` (e.g. `M1 MacBook Pro Archive (Dec 2026)`), or `<Target Name> Archive (<Mon YYYY>)`.
- **Verification depth:** standard verification (100% presence, non-trashed, zero duplicates, non-Google-Workspace format, exact byte size + live download-and-MD5 restore test of one item per uploaded kind).

## Rules

1. Leave the source unchanged until step 6, except creating and pushing `oh-<machine>-snapshot` branches on dirty remote git repos under the saved defaults. Write local state only under `~/.local/state/gdrive-migrate/`, and scratch archives only under `/tmp/gdrive-migrate-<id>/`.
2. On Drive, create items only inside this migration's root folder, tracked by its ID. Leave everything else on the user's Drive alone.
3. Keep personal files by default; skip only what the saved defaults or a reinstall/rebuild cover, and record the reason. When unsure about an unexpected personal folder, keep it or ask.
4. An unreadable user-data path is unresolved, not empty. Record every permission error and carry it into the report (distinguishing expected root/daemon-only OS paths from user data).
5. Read no cloud-only placeholder. Check `is_dataless` (`SF_DATALESS`) and `.*.icloud` before listing, reading, hashing, archiving or running `git` on a path.
6. Store symlinks as links and record their targets.
7. Keep secrets out of plain uploads, git pushes, logs, manifests and messages; list sensitive files by path only.
8. Mirror the source's folder structure and names. Reorganising is out of scope.

## Steps

1. **Resume or start.** Run `scripts/gdrive_migrate_lib.py <target>`. If it reports an unfinished migration, tell the user what is done and what remains, then continue from that phase; the uploader skips finished items and adopts files that reached Drive just before a crash. Otherwise check `gdrive readonly quota` and local free space.
2. **Scan.** Run `scripts/scan_source.py <target> --fast-profile --out <state_dir>/scan.json` (drop `--fast-profile` only if the user opts back into app data or `~/Library`). Also audit git repos inside iCloud-synced `~/Documents` and `CloudDocs/dev` so no local-only or unpushed repo is missed. Mark each remaining folder keep, skip (with reason) or sensitive, using `min(st_size, st_blocks * 512)` for upload sizing so APFS sparse and preallocated files never distort ETAs.
   Done when every non-skipped folder has one mark, git repos are classified (push vs. archive vs. clean), and every unreadable path is listed.
3. **Plan and confirm (one screen).** Choose packaging:
   - Upload loose documents and personal media as raw files, so Drive can search and preview them.
   - Make one lossless `.tar.gz` (`compresslevel=1`, `<19.5 GB`/part) per unit that only works whole (a kept git repository with its `.git`, an app/media bundle such as `Photo Booth Library` or `*.musiclibrary`) and per folder with too many small files (`>=20–30`) to upload one by one. Name it `<ExactFolderName>.tar.gz` and put it where the folder sits. Keep unrelated folders in separate archives.
   - Beside each archive, plan a `<ExactFolderName>_MANIFEST.txt` listing its original path, members and (for repos) remotes and branches.

   Write `plan.json` to the state directory with `expected_items` (one `{drive_path, size_bytes}` per raw file, one `{drive_path}` per archive and manifest) and `trashable_verified_paths` (the local paths the plan fully covers). Show one compact summary: kept folders with total size vs. free Drive space and ETA, git repos queued for `oh-<machine>-snapshot` push vs. Drive archive, and any unexpected large local items outside the saved defaults. Do not re-ask questions already answered by the saved defaults. Upload nothing until approved (or proceed directly if the user asked to run with saved defaults).
4. **Git snapshots & upload.** First push `oh-<machine>-snapshot` on dirty/unpushed remote repos (strictly excluding sensitive files, `SF_DATALESS` and deps), verify via `git ls-remote`, and move any push-failed repo into `plan.json` as a Drive archive fallback. Then create the Drive root `<Machine Short Name> Archive (<Mon YYYY>)`, record its ID in `state.json` as `drive_root_id`, and pre-create all parent Drive folders single-threaded so concurrent workers never race. Drive every upload through `ResumableDriveUploader` in `scripts/gdrive_migrate_lib.py` (`4–6` concurrent `gdrive` workers inside one detached `caffeinate` process; more agents add nothing because the shared GCP project caps concurrent calls around 5–6), building archives with `build_tar(..., compresslevel=1)`. Pass an archive's source paths to `upload_file` as `extra={"source_paths": [...]}`. Delete a scratch archive only after its upload is verified via `readonly info --json`. Run incremental pass(es) until a pass finds `0` new or changed files. If uploads keep failing on a rate or daily limit (750 GB/24h), stop and rerun later: finished items are skipped.
   Done when the ledger has no `error` entries, every plan item is recorded, and the final incremental pass found zero changes.
5. **Verify.** Run `scripts/verify_migration.py <state_dir>`, ideally from a worker that did not upload. Note that `gdrive` CLI omits `md5Checksum` and `trashed` from `readonly ls --json` / `readonly info --json` (and omits `"size"` on 0-byte files); the script checks `readonly ls --trashed --max 0 --json`, exact byte sizes, zero duplicates, zero Google Workspace MIME conversions and zero live drift. Then download one raw file and one archive of each uploaded kind (no-remote git repo with `git fsck`, package archive with SQLite `PRAGMA integrity_check` if applicable, split archive if any), verify exact MD5 and contents against the source, and clean up staging. Upload `_ARCHIVE_INDEX.md`, `_RESTORE_INSTRUCTIONS.md`, `plan.json`, the ledger and verification/audit records (non-sensitive only) into `_MIGRATION_METADATA/`.
   Report NOT SAFE unless the script passes, every restore test matches, and no user-data errors remain. List what you verified, what you could not, Drive root link with per-folder sizes, git snapshot results, and what was skipped.
6. **Trash, only if asked.** After a passed verification, list the exact local paths that are verified and those that stayed local, and ask whether to move the verified ones to Trash. On a yes, run `scripts/move_to_trash.py <state_dir>` as a dry run, show the list, then run it with `--execute`. It refuses without a passed verification and moves items to the Trash, never deletes them. For a whole Mac, never trash `~/`; give the pre-erase checklist from [references/whole-mac.md](references/whole-mac.md) instead.
