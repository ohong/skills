---
name: organise
description: Audit, declutter, deduplicate, reorganize (using Tiago Forte's PARA method and Dan Charnas' Work Clean / mise en place principles), rename vague files, and tag any local folder, home directory, external drive, or cloud drive (iCloud Drive, Google Drive, Dropbox, OneDrive) so everything is easy to find with keyword search. Use when the user asks to organise/organize files, tidy up their digital workspace, clean up Desktop/Downloads or a cloud drive, remove duplicates or empty folders, or rename cryptic filenames.
---

# Organise

Turn any messy folder, home directory, external drive, or cloud drive into a clean, actionable, keyword-searchable workspace — combining **Tiago Forte's PARA method** (organize by actionability, not academic subject) with **Dan Charnas' *Work Clean* (*mise en place*)** and safe, verifiable file operations.

## Core philosophy

1. **Organize by actionability, not abstract subject (PARA).** Broad subject buckets ("Ideas", "Business", "Documents") force you to hunt across folders when shipping real work. Use four universal, numbered categories so folders sort from most actionable to least actionable across *every* drive and platform:
   - `1_Projects` — Active short-term efforts with a **specific outcome** and a **finish line** (everything needed for that outcome lives in one folder).
   - `2_Areas` — Ongoing roles and responsibilities with a **standard to maintain** and **no end date** (`Finances`, `Health`, `Career`, `Travel`, `Personal/Security`, `Writing`).
   - `3_Resources` — Topics of ongoing interest, reference material, and reusable assets ("just in case / when needed": `Papers`, `Books`, `Saved Articles`, `Fonts`, `Media Assets`). Promote a resource folder to `1_Projects` in one move when activated.
   - `4_Archives` — Cold storage for completed/paused projects, inactive areas, past years' records, and old machine backups. **`4_Archives` should be larger than the other three combined** — archive aggressively to keep active space spotless while preserving searchability.
   *(If the user already has a clean existing structure and prefers adapting it over migrating to `1_Projects`–`4_Archives`, offer PARA as the recommended default and respect their choice.)*
2. **Space has intelligence (*Work Clean* / *mise en place*).** Your digital workspace should remember, remind, and route things without burning attention. Give every recurring input one predictable home, and treat `Desktop` and `Downloads` as **active prep counters** that sweep back to zero — never long-term storage.
3. **Order of operations & background-first execution.** Early structural steps shape everything downstream. Resolve sync conflicts and folder skeleton first; kick off slow **background tasks** (parallel SHA-256 hashing, batch PDF text extraction, Spotlight re-indexing) before doing **immersive tasks** that need judgment (triage, naming, project classification).
4. **Placeholders for open loops.** Never leave ambiguous clutter on the prep counter. Externalize unresolved decisions into an explicit placeholder (`0_Inbox/` or `_Review_Before_Delete/`) or a short action list in your final report.
5. **Finishing mindset.** A 99%-finished cleanup leaves mental drag. Close every loop: clear empty dump folders, verify zero broken links/tags, leave `Desktop` and `Downloads` clean, and hand the user a crisp summary of what was archived, renamed, tagged, and sent to Trash.

## Hard safety rules

1. **Read-only audit first.** Never move, rename, or delete anything until you have audited the target and confirmed the plan with the user.
2. **Never permanently delete user data.** Move removed duplicates, ephemeral installers, empty folders, and stray artifacts to the OS Trash (`~/.Trash` on macOS, `gio trash` on Linux) or a user-approved `_Review_Before_Delete` folder. Never run `rm -rf` on user content.
3. **Log every mutation.** Append every `trash`, `move`, and `rename` to an append-only JSONL audit log (`cleanup_log.jsonl`) with timestamp, source, destination, and reason.
4. **Never trigger surprise cloud downloads.** Inspect cloud drives via `os.lstat()` first. Detect dataless/placeholder files (`st_size > 0 and st_blocks == 0` on macOS APFS File Provider, or `.icloud` / `.gdoc` / `.gsheet` stubs) before reading contents.
5. **Never disturb files actively in use.** Skip files currently open for recording, editing, or syncing (check recent `mtime` within minutes or `lsof` if unsure).
6. **Protect app-managed, code, and shared trees by default.** Unless explicitly asked, never modify:
   - Code repositories and build dirs (`.git`, `node_modules`, `.venv`, `~/dev`, AI coding workspaces)
   - App databases and libraries (`Calibre Library`, `.photoslibrary`, `.musiclibrary`, `Photo Booth Library`, iCloud app containers like `Obsidian`, `Logseq`, `Drafts`, `Keynote`, `Pages`)
   - Multi-file packages and linked asset bundles (`.app`, `.textbundle`, `.rtfd`, `.xcodeproj`, DAW/recorder sessions like `RØDE Connect`, saved webpage `*_files/`, article folders with relative-linked images)
   - Shared folders ("Shared by Me", Google Drive Shared Drives) and OS system folders (`~/Library`, `~/Applications`)

## Workflow (Order of Operations)

### 1. Read-only audit

Identify the target backend and scan safely without downloading cloud placeholders or hanging on deep build trees:

- **iCloud Drive (macOS):** `~/Library/Mobile Documents/com~apple~CloudDocs` (`Desktop` and `Documents` may be symlinks to `~/Desktop` and `~/Documents`; leave sibling app containers untouched).
- **Google Drive:** `~/Library/CloudStorage/GoogleDrive-*` or `gdrive` CLI. Treat `.gdoc`/`.gsheet`/`.gslides` as cloud pointers.
- **Dropbox / OneDrive:** `~/Library/CloudStorage/{Dropbox,OneDrive-*}` or `~/Dropbox`. Watch for Smart Sync / Files On-Demand placeholders and `(Conflicted Copy)` files.
- **Local folder / home / external drive:** Scan only the requested paths (check `Desktop` and `Downloads` if cleaning a home directory).

Report a concise audit:
- Top-level inventory: file counts, apparent vs. local allocated size, cloud-only (dataless) counts.
- Sync-conflict folder pairs (`Folder` vs `Folder 2`, `(Conflicted Copy)`).
- Empty folders, stray build artifacts (`app/`, `chunks/`, `.next/`), and obvious ephemeral clutter (`.dmg` installers, already-unzipped `.zip` archives, one-off screenshots).
- Unsorted dump buckets (`Desktop`, `Downloads`, `Sort later`, `Current Files`, old Mac backups) and cryptic filenames (hex/UUID PDFs, `IMG_xxxx`, `Receipt_...`, `arXiv` IDs, URL-mangled PDFs).
- Protected areas you will leave untouched.

### 2. Align before mutating

Confirm four choices with the user before changing anything:

1. **Scope:** Which folders to clean and which protected areas to skip.
2. **Structure & labeling:** PARA (`1_Projects`, `2_Areas`, `3_Resources`, `4_Archives`) + keyword-rich renames for cryptic files + OS/cloud tags (recommended), or adapt existing topic folders without renaming them to PARA.
3. **Cloud-only files:** Hash all local files + optionally download small cloud-only docs (`<= 10 MB`) to inspect cryptic PDFs and verify duplicates, vs. strictly zero downloads.
4. **Deletion target:** Move confirmed duplicates, ephemeral installers, and stray files to OS Trash (recoverable, recommended) vs. a temporary `_Review_Before_Delete` staging folder.

### 3. Resolve sync-conflict folders

1. Count real files in each conflict pair (ignoring `.DS_Store`, `.localized`, `desktop.ini`, `Thumbs.db`).
2. Empty shell + populated copy: trash the empty shell, restore the clean name.
3. Both populated: compare overlapping paths by `mtime`, size, and SHA-256 — keep the newer/richer copy, merge unique files, trash superseded older copies, restore the clean name.
4. Both empty: trash both.
5. On iCloud Drive, re-check after renames for sync-race `… 3` empty stubs and trash any that appear.

### 4. Sweep ephemeral clutter, stray build artifacts, and empty folders

Apply fast workstation triage (especially on `Desktop` and `Downloads`):
- Trash stray build outputs dropped outside a repo (`app/`, `chunks/ssr/`, `.next/`).
- Trash confirmed ephemeral waste (only when safe/approved): `.dmg`/`.pkg` installers for already-installed apps, `.zip` files whose extracted contents already exist alongside them, and failed/empty exports.
- Run a bottom-up multi-pass empty-folder sweep (ignoring `.DS_Store`/`.localized`), skipping protected trees and bundle interiors.

### 5. Parallel SHA-256 deduplication (background-first)

1. Group regular files (`st_size > 0`) by exact byte size.
2. Hash all locally downloaded size-collisions with SHA-256 in parallel (`ThreadPoolExecutor`). If small cloud downloads were approved, hash cloud-only user documents/media (`10 KB`–`10 MB`) in parallel; never pull large cloud videos or archived website assets just to hash.
3. **Preview the top ~20 largest duplicate groups before trashing** to catch traps:
   - Multi-track silent WAV stems in recording/DAW sessions (`Sounds.wav` vs `System.wav`)
   - Embedded assets inside `.textbundle/assets/`, saved webpage `*_files/`, or markdown article folders with relative image paths
4. Pick the **keeper** by actionability and quality:
   - Tier 0: Protected bundles/article folders (never trash)
   - Tier 1: `1_Projects` / `2_Areas` / active organized topic folders
   - Tier 2: `3_Resources` / structured archive subfolders
   - Tier 3+: Dump buckets (`Desktop`, `Downloads`, `Current Files`, `Sort later`, `To Be Sorted`)
   - Tie-breakers: no copy suffix (`(1)`, `-2`, ` 2`, `copy`), non-generic stem (avoid `IMG_`, `Chap_1`, `home`), more descriptive name.
5. Move non-keeper copies to Trash and log the keeper path in `cleanup_log.jsonl`.

### 6. Reorganize by actionability (PARA)

Route files into a shallow (2–3 level) hierarchy so every active outcome has one home:

- `1_Projects/<Project>/` — Active deliverables with a finish line (group all notes, slides, scripts, media, and drafts for that project together).
- `2_Areas/<Area>/` — Ongoing responsibilities (`Finance & Taxes/{Statements, Receipts, Taxes}`, `Health`, `Personal/Security`, `Travel`, `Career`, `Writing`).
- `3_Resources/<Topic>/` — Reusable references & interests (`Papers`, `Books`, `Saved Articles`, `Conferences`, `Fonts`, `Media/{Photos, Screen Recordings, Videos, Wallpapers}`, `Screenshots`).
- `4_Archives/<Bucket>/` — Completed projects, old machine backups (`Old Macs/<Machine>`), and dated dumps — after pulling high-value active records (taxes, bank info, recovery kits, travel docs, resumes) into `1_Projects` or `2_Areas`.

Rules when moving:
- Never overwrite on collision — disambiguate cleanly (`name (2).ext`).
- Leave OS/app-expected folders (like an empty `Downloads/` in iCloud Drive for Safari/iOS) in place, swept to zero.
- Trash custom dump buckets (`Sort later/`, `Current Files/`) once verified empty.
- Leave actively open/in-use files untouched and note them as open loops.

### 7. Rename cryptic files for keyword search

Kick off batch text extraction in parallel for vague filenames (hex/UUID PDFs, `Receipt_...`, `INV-...`, `IMG_xxxx`, `Screenshot YYYY-MM-DD....pdf`, arXiv/DOI IDs, URL-mangled PDFs, Gutenberg IDs):

1. Inspect PDF metadata and first-page text (macOS: native Swift + `PDFKit`; Linux: `pdftotext` or `pypdf`; see [references/recipes.md](references/recipes.md)).
2. Rename with sortable, keyword-rich patterns:
   - Dated records (receipts, invoices, lab reports, trade confirmations): `YYYY-MM-DD_<Vendor-or-Type>_<Key-Detail>.ext`
   - Monthly statements: `YYYY-MM_<Account-Statement>_Due-YYYY-MM-DD.ext`
   - Papers & reports: `YYYY-MM_<Short-Title>_<Source-or-ID>.ext`
   - Books & saved articles: `<Author-or-Type>_<Short-Title>.ext`
3. Leave already-clear filenames intact unless the user requested full standardization.

### 8. Tag for instant search

- **macOS (local, iCloud Drive, local CloudStorage mounts):** Write Finder Tags to `com.apple.metadata:_kMDItemUserTags` as a binary plist (`xattr -wx`), merging with existing tags without triggering cloud downloads:
  - Color-coded category tags: `Finance` (Green `2`), `Health`/`Security` (Red `6`), `Travel`/`Media`/`Conferences` (Purple `3`), `Papers`/`Career`/`Articles` (Blue `4`), `Writing`/`Notes` (Yellow `5`), `Projects`/`Books` (Orange `7`), `Archive`/`Screenshots` (Gray `1`).
  - Targeted keyword sub-tags (`Statement`, `Receipt`, `Tax`, `AI`, `Resume`, `Screen-Recording`, `Medical`, `Investing`).
  - Run `mdimport` on tagged folders (iCloud File Provider Spotlight indexing finishes asynchronously).
- **Google Drive / non-macOS:** Rely on consistent PARA paths + keyword-rich filenames, plus Drive descriptions/labels via CLI or API.

### 9. Close the loop (Verify & Workstation Reset)

Run a final read-only check of the target root, PARA folders, sample Finder Tags (`xattr -l`), and action counts from `cleanup_log.jsonl`. Report:
- Sync conflicts resolved, empty folders/stray artifacts/ephemeral clutter trashed
- Confirmed SHA-256 duplicates removed and space reclaimed
- Final folder map (and protected areas left untouched)
- Key cryptic files renamed (`old → new`)
- Tags applied + example search queries (`tag:Finance`, `tag:Receipt`, `tag:AI`)
- Any remaining **open loops** (files left untouched because they were in use or ambiguous)
- Audit log path and reminder to review and empty Trash for a clean-slate reset.

## References

- [references/para-and-work-clean.md](references/para-and-work-clean.md) — PARA decision tree (Project vs. Area vs. Resource vs. Archive), *Work Clean* (*mise en place*) checklist, and weekly workstation sweep heuristics.
- [references/recipes.md](references/recipes.md) — Ready-to-adapt Python and Swift (`PDFKit`) snippets for dataless-safe auditing, Trash + JSONL logging, PDF peeking, and macOS `xattr` Finder Tagging.
