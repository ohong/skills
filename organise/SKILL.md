---
name: organise
description: Audit, clean up, deduplicate, reorganize, rename cryptic files, and tag any folder, home directory, or cloud drive (iCloud Drive, Google Drive, Dropbox, OneDrive) so everything is easy to find with keyword search. Use when the user asks to organise/organize files, clean up a messy folder or cloud drive, remove duplicates or empty folders, or rename vague filenames.
---

# Organise

Turn a messy folder, home directory, or cloud drive into a clean, shallow, keyword-searchable workspace without losing data or breaking apps, repos, or cloud sync.

## Hard safety rules

1. **Read-only audit first.** Never move, rename, or delete anything until you have audited the target and confirmed the plan with the user.
2. **Never permanently delete user data.** Move removed duplicates, empty folders, and stray artifacts to the OS Trash (`~/.Trash` on macOS, `gio trash` on Linux) or a user-approved `_Review_Before_Delete` folder. Never run `rm -rf` on user content.
3. **Log every mutation.** Append every `trash`, `move`, and `rename` to a JSONL audit log (`cleanup_log.jsonl`) with timestamp, source, destination, and reason so any action can be audited or reversed.
4. **Never trigger surprise cloud downloads.** On cloud-synced folders, inspect via `os.lstat()` first. Detect dataless/placeholder files (`st_size > 0 and st_blocks == 0` on macOS APFS File Provider, or `.icloud` / `.gdoc` / `.gsheet` stubs) before reading file contents.
5. **Protect app-managed, code, and shared trees by default.** Unless the user explicitly asks, do not modify:
   - Code repositories and build dirs (`.git`, `node_modules`, `.venv`, `~/dev`, AI coding workspaces)
   - App databases and libraries (`Calibre Library`, `.photoslibrary`, `.musiclibrary`, `Photo Booth Library`, iCloud app containers like `Obsidian`, `Logseq`, `Drafts`, `Keynote`, `Pages`)
   - Multi-file packages and linked asset bundles (`.app`, `.textbundle`, `.rtfd`, `.xcodeproj`, DAW/recorder session folders like `RØDE Connect`, saved webpage `*_files/`, markdown article folders with relative-linked images)
   - Shared folders ("Shared by Me", Google Drive Shared Drives) and OS system folders (`~/Library`, `~/Applications`)

## Workflow

### 1. Read-only audit

Identify the target backend and scan it safely without downloading cloud placeholders or hanging on deep build trees (`node_modules`, `.git`, `.photoslibrary`):

- **iCloud Drive (macOS):** `~/Library/Mobile Documents/com~apple~CloudDocs` (note `Desktop` and `Documents` may be symlinks to `~/Desktop` and `~/Documents`; app containers live alongside `com~apple~CloudDocs` and should be left alone).
- **Google Drive:** `~/Library/CloudStorage/GoogleDrive-*` (local mount) or use the `gdrive` CLI if available. Treat `.gdoc`/`.gsheet`/`.gslides` as cloud pointers, not local blobs.
- **Dropbox / OneDrive:** `~/Library/CloudStorage/{Dropbox,OneDrive-*}` or `~/Dropbox`. Watch for Smart Sync / Files On-Demand placeholders and `(Conflicted Copy)` files.
- **Local folder / home directory:** Scan only the requested paths.

Report a concise summary of what you found:
- Top-level folders with file counts, apparent size vs. local allocated size, and cloud-only (dataless) file counts.
- Sync-conflict folder pairs (e.g., `Folder` vs `Folder 2`, `Folder (Conflicted Copy)`).
- Empty folder counts and obvious stray build/temp artifacts (`app/`, `chunks/`, `.next/`, `dist/`).
- Large unsorted dump buckets (`Sort later`, `Downloads`, `Current Files`, old machine backups) and cryptic filenames (hex/UUID PDFs, `IMG_xxxx`, `Receipt_...`, `arXiv` IDs, URL-mangled files).
- Protected areas you plan to leave untouched.

### 2. Align before mutating

Ask the user to confirm four choices before making changes:

1. **Scope:** Which folders to clean and which protected areas to skip.
2. **Labeling & naming:** Clean topic folders + keyword-rich filenames for cryptic files + OS/cloud tags (recommended), or tags/folders only.
3. **Cloud-only files:** Hash all locally downloaded files + optionally download small cloud-only docs (e.g., `<= 10 MB`) to inspect cryptic PDFs and verify duplicates, vs. strictly zero downloads.
4. **Deletion target:** Move confirmed duplicates and stray files to OS Trash (recoverable, recommended) vs. a temporary `_Review_Before_Delete` folder.

### 3. Resolve sync-conflict folders

Cloud drives frequently create `Folder` / `Folder 2` / `Folder 3` shells during migrations or sync races:

1. Count real files in each variant (ignoring `.DS_Store`, `.localized`, `desktop.ini`, `Thumbs.db`).
2. If one folder has 0 real files and the numbered copy has all the files: trash the empty shell and rename the populated folder to the clean name.
3. If both folders have files: compare every overlapping path by `mtime`, size, and SHA-256. Keep the newer/richer version, move unique files across, trash superseded older copies, then restore the clean folder name.
4. If both folders are empty: trash both.
5. After renaming on iCloud Drive, re-check for sync-race `… 3` empty stubs and trash any that appear.

### 4. Trash stray build artifacts and empty folders

1. Trash obvious stray build outputs dropped outside a repo (e.g., Next.js/Turbopack `app/` + `chunks/ssr/` at a drive root).
2. Run a bottom-up multi-pass empty-folder sweep (ignoring `.DS_Store` and `.localized`), strictly skipping protected top-level trees and package/bundle interiors.

### 5. Safe SHA-256 deduplication

1. Collect regular files (`st_size > 0`) in in-scope trees and group by exact byte size.
2. Hash all locally downloaded size-collisions with SHA-256.
3. If the user approved small cloud downloads, hash cloud-only size-collisions only for real user documents/media (e.g., `10 KB` to `10 MB`) using parallel workers (`ThreadPoolExecutor`). Never pull large cloud videos or archived website assets just to hash them.
4. **Inspect the top ~20 largest duplicate groups before trashing.** Watch for false-positive traps:
   - Multi-track silent audio stems (`Sounds.wav` vs `System.wav` in recording sessions)
   - Embedded assets inside `.textbundle/assets/`, saved webpage `*_files/`, or article folders with relative image links
5. Rank each confirmed SHA-256 group to pick the **keeper**:
   - Tier 0: Protected bundles/article folders (never trash)
   - Tier 1: Active organized topic folders
   - Tier 2: Structured subfolders inside archives/backups
   - Tier 3+: Dump buckets (`Downloads`, `Current Files`, `Sort later`, `To Be Sorted`)
   - Tie-breakers: no copy suffix (`(1)`, `-2`, ` 2`, `copy`), non-generic name (avoid `IMG_`, `Chap_1`, `home`), more descriptive stem.
6. Move only non-keeper copies to Trash and log the keeper path in `cleanup_log.jsonl`.

### 6. Reorganize into a shallow topic hierarchy

Adapt to the user's existing clean folders rather than imposing an alien system. Keep depth to 2–3 levels:

- **Projects:** `Projects/<ProjectName>/` (group loose related files + folders)
- **Documents:** `Documents/{Finance & Taxes/{Statements, Receipts, Taxes}, Health, Personal/Security, Travel, Career, Papers, Books, Writing, Notes, Saved Articles, Conferences, Screenshots}`
- **Media:** `Media/{Photos, Screen Recordings, Videos, Wallpapers}`
- **Archive:** `Archive/{Old Macs/<Machine - Folder>, <Dated Dump>}` (pull high-value personal docs like taxes, bank info, recovery kits, travel docs, and resumes out of old dumps before archiving the rest)

Rules when moving:
- Never overwrite on collision — disambiguate cleanly (`name (2).ext`).
- Keep OS/app-expected folders (such as an empty `Downloads/` in iCloud Drive for Safari/iOS) rather than deleting them if apps write there.
- Trash custom dump folders (`Sort later/`, `Current Files/`) once verified empty.

### 7. Rename cryptic files for keyword search

Target files whose names cannot be found by keyword search: hex/UUID PDFs, `Receipt_...`, `INV-...`, `IMG_xxxx`, `Screenshot YYYY-MM-DD....pdf`, arXiv IDs (`2510.04618v1.pdf`), DOI names (`s41562-025-02194-6.pdf`), URL-mangled PDFs, and Gutenberg IDs (`pg1184...epub`).

1. Inspect PDF metadata and first-page text (macOS: native Swift + `PDFKit`; Linux: `pdftotext` or `pypdf`; see [references/recipes.md](references/recipes.md)).
2. Rename using sortable, keyword-rich conventions:
   - Dated records (statements, receipts, invoices, lab reports): `YYYY-MM-DD_<Vendor-or-Type>_<Key-Detail>.ext`
   - Monthly statements: `YYYY-MM_<Account-or-Card-Statement>_Due-YYYY-MM-DD.ext`
   - Papers and reports: `YYYY-MM_<Short-Title>_<Source-or-ID>.ext`
   - Books and articles: `<Type-or-Author>_<Short-Title>.ext`
3. Leave already-clear filenames intact unless the user asked for full standardization.

### 8. Apply tags for instant search

- **macOS (local disk, iCloud Drive, local CloudStorage mounts):** Write Finder Tags to `com.apple.metadata:_kMDItemUserTags` as a binary plist (`xattr -wx`), merging with any existing tags. Setting xattrs does not trigger iCloud downloads.
  - Use a small, consistent color-coded set: `Finance` (Green `2`), `Health`/`Security` (Red `6`), `Travel`/`Media`/`Conferences` (Purple `3`), `Papers`/`Career`/`Articles` (Blue `4`), `Writing`/`Notes` (Yellow `5`), `Projects`/`Books` (Orange `7`), `Archive`/`Screenshots` (Gray `1`).
  - Add targeted keyword sub-tags (`Statement`, `Receipt`, `Tax`, `AI`, `Resume`, `Screen-Recording`, `Medical`, `Investing`) based on folder and filename.
  - Run `mdimport` on tagged folders (note that iCloud File Provider Spotlight indexing updates asynchronously).
- **Google Drive / non-macOS:** Rely on the clean folder path + keyword-rich filenames, plus Drive file descriptions/labels when operating through the Drive API or CLI.

### 9. Verify and report

Run a final read-only check of the target root, key subfolders, sample Finder Tags (`xattr -l`), and action counts from `cleanup_log.jsonl`. Summarize:
- Sync conflicts resolved and empty folders / stray artifacts trashed
- Confirmed SHA-256 duplicates removed and space reclaimed
- New folder map and what stayed untouched
- Key cryptic files renamed (old → new)
- Tags applied and example search queries (`tag:Finance`, `tag:Receipt`, `tag:AI`, etc.)
- Path to the audit log and reminder that removed items remain recoverable in Trash.

## References

- [references/recipes.md](references/recipes.md) — Ready-to-adapt snippets for dataless-safe auditing, Trash + JSONL logging, parallel SHA-256 deduplication, Swift `PDFKit` inspection, and macOS Finder Tagging.
