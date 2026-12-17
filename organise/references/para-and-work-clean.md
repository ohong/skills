# PARA & Work Clean Reference

Operational decision rules adapted from **Tiago Forte's PARA Method** and **Dan Charnas' *Work Clean*** (*mise en place*).

## 1. PARA decision tree (where does this file go?)

Ask in strict order of **actionability** (most actionable first):

1. **Is this for an active effort with a specific goal AND a finish line?**
   → `1_Projects/<Project Name>/`
   - Examples: `Presidio Mission Control`, `2026 Tax Return`, `Home Purchase`, `Q4 Launch Video`, `Japan Trip Oct 2026`.
   - Test: Can you cross it off and archive the folder when it's done? If yes, it's a Project.
   - Put *every* asset for that project (notes, PDFs, slides, screenshots, contracts, drafts) in that single folder.

2. **Is this for an ongoing role or responsibility with a standard to maintain and NO end date?**
   → `2_Areas/<Area Name>/`
   - Examples: `Finance & Taxes`, `Health`, `Career`, `Travel`, `Personal/Security`, `Writing`, `Home`, `Company Ops`.
   - Test: If you stop paying attention to it, does a standard slip — yet it never "finishes"? If yes, it's an Area.

3. **Is this a topic of interest, learning material, or reusable asset you might draw on later?**
   → `3_Resources/<Topic Name>/`
   - Examples: `Papers`, `Books`, `Saved Articles`, `Conferences`, `Fonts`, `Whisky Reviews`, `Design Inspiration`, `Media Assets`.
   - Test: Is it "just in case / when needed" rather than tied to an active commitment? If yes, it's a Resource.
   - When a Resource becomes an active goal (e.g., `Habits` → `Build Morning Routine`), move the whole folder into `1_Projects/`.

4. **Is this completed, paused, historical, or no longer relevant right now?**
   → `4_Archives/<Bucket>/`
   - Examples: finished projects, prior-year taxes, old Mac backups, dated download dumps.
   - Don't delete good reference material out of guilt — archive it. `4_Archives` should be bigger than `1_Projects`, `2_Areas`, and `3_Resources` combined.

## 2. Work Clean (*mise en place*) checklist for digital cleanup

| Chef's Principle | Digital Workspace Application |
|---|---|
| **Space has intelligence** | Give every recurring input one predictable home (`1_Projects`–`4_Archives`) so your folder layout remembers and routes things for you. |
| **Order of operations** | Audit → resolve sync conflicts → establish folder skeleton → deduplicate → move → rename → tag → verify. Never rename before deduplicating. |
| **Background before immersive** | Kick off parallel SHA-256 hashing, batch PDF text extraction, and `mdimport` *before* spending attention on judgment calls (naming, project classification). |
| **Placeholders for open loops** | Externalize unresolved items into `0_Inbox/` or a short "Open Loops" section in the summary — never leave half-decided files scattered on `Desktop`. |
| **Finishing mindset** | Sweep `Desktop` and `Downloads` all the way to zero, trash emptied dump folders (`Sort later/`, `Current Files/`), verify tags, and prompt the user to review/empty Trash. |

## 3. Fast workstation sweep heuristics (Desktop & Downloads)

When sweeping `Desktop`, `Downloads`, or a weekly review inbox:

- **Safe ephemeral trash candidates** (move to OS Trash, never `rm -rf`):
  - `.dmg` and `.pkg` installers for apps already installed in `/Applications`
  - `.zip` archives whose unzipped folder already sits right next to them
  - One-off social-media/chat screenshots that already served their purpose
  - Failed or superseded export experiments (e.g., partial `.html`/`.pdf` test exports)
- **Leave untouched (active work in progress):**
  - Files currently being recorded, rendered, or edited (very recent `mtime` or open file handles)
- **Cross-platform consistency:**
  - Mirror the same `1_Projects` / `2_Areas` / `3_Resources` / `4_Archives` top-level structure across local disk, iCloud Drive, Google Drive, Dropbox, OneDrive, and external drives so you never have to translate mental models between devices.

## 4. Sources

- Tiago Forte — [The PARA Method: The Simple System for Organizing Your Digital Life in Seconds](https://fortelabs.com/blog/para/)
- Tiago Forte — [Organize Your ENTIRE Digital Life in Seconds (The PARA Method)](https://www.youtube.com/watch?v=T6Mfl1OywM8)
- Tiago Forte — [How I Tidy Up My Digital Workspace](https://www.youtube.com/watch?v=BJI6XUISQJI)
- Tiago Forte (on Dan Charnas' *Work Clean*) — [Work Clean: The Surprisingly Simple Way to Get More Done](https://www.youtube.com/watch?v=Wbznh-bPoEg)
- Dan Charnas — *Work Clean: The life-changing power of mise-en-place to organize your life, work, and mind* (2016)
