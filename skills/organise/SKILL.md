---
name: organise
description: Declutter, deduplicate, reorganise, rename and tag a folder, home directory, external drive or cloud drive so everything is easy to find by search. Use to organise or tidy files, clean up Desktop or Downloads, remove duplicates or empty folders, or rename cryptic filenames.
---

# Organise

Turn a messy folder or drive into a workspace where every file has one obvious home and a name that search can find. The default layout is Tiago Forte's PARA, ordered by actionability: `1_Projects`, `2_Areas`, `3_Resources`, `4_Archives`. If the user already has a structure they like, tidy within it.

Nothing is deleted. Removals go to the OS Trash, and every change is logged so it can be undone.

## Rules

1. Audit read-only first. Move, rename or trash nothing until the user has approved the plan.
2. Send removals to the OS Trash, or to a `_Review_Before_Delete` folder if the user prefers. Never delete permanently.
3. Append every trash, move and rename to `cleanup_log.jsonl` with time, source, destination and reason.
4. Check for cloud-only placeholders with `lstat` before reading a file's contents, so nothing downloads by surprise.
5. Leave files that are open, recording or syncing, and list them in the report.
6. Never overwrite on a name collision; add a suffix.
7. Leave these alone unless the user names them:
   - code repositories and their build folders;
   - app libraries and databases, such as Photos, Music, Calibre and Obsidian vaults;
   - packages and folders whose files link to each other, such as `.app`, `.rtfd`, `.textbundle`, saved web pages with their `_files` folder, and recording sessions;
   - shared folders, `~/Library` and `~/Applications`.

## Steps

1. **Audit.** Scan only the requested paths. Report:
   - size and file count per top-level folder, with cloud-only counts;
   - sync-conflict pairs such as `Folder` and `Folder 2`;
   - empty folders, stray build output and obvious clutter such as installers and already-extracted zips;
   - dump folders such as Desktop, Downloads and `Sort later`;
   - cryptic filenames;
   - the protected areas you will leave alone.
2. **Agree the plan.** Confirm with the user before changing anything:
   - which folders are in scope;
   - PARA or their existing structure;
   - whether you may download small cloud-only files to inspect or hash them;
   - Trash or a review folder for removals.
3. **Resolve sync conflicts.** For each pair, keep the populated copy. If both hold files, compare by hash, keep the newer or fuller version of each, merge the unique files and trash the superseded ones. Restore the clean name.
4. **Clear clutter.** Trash stray build output, installers for apps already installed, zips whose contents sit beside them, and empty folders, working bottom-up.
5. **Deduplicate.** Group files by size, then hash same-size files with SHA-256. Show the largest duplicate groups to the user before trashing any, because identical files inside a package or recording session are there on purpose. Keep the copy in the most organised location with the clearest name, and trash the rest.
6. **Reorganise.** Move files into a shallow hierarchy, two or three levels deep, using the decision tree in [references/para-and-work-clean.md](references/para-and-work-clean.md). Pull records still in use out of old dumps before archiving the rest. Leave folders an app expects, such as `Downloads`, in place and empty.
7. **Rename.** For cryptic names only, read the file's metadata or first page and rename it so it sorts and searches well. Naming patterns are in [references/recipes.md](references/recipes.md). Leave clear names as they are.
8. **Tag.** On macOS, add Finder tags by category and keyword, merging with existing tags, using the recipe in the same file. Elsewhere, rely on paths and filenames.
9. **Verify and report.** Recount the target and check a sample of moves and tags against the log. Report:
   - what was trashed, merged, moved, renamed and tagged, with counts and space reclaimed;
   - the final folder map;
   - anything left untouched and why;
   - the log path, with a reminder to review the Trash before emptying it.

Start slow background work, such as hashing and text extraction, before the steps that need judgment.
