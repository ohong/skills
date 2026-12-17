# Triage, Live-Mac Safety & Agent Findability Reference

## 1. Strict Data-Safety Triage Matrix

### Always Safe to Prune Immediately (No User Data)
- **OS & Apps:** `/System`, `/Applications`, `/Library/{Caches,Logs,Updates,Developer,Frameworks,Printers}`, `/usr/{bin,lib,libexec,share}`, `/boot`, `~/Applications`
- **User Caches & Logs:** `~/Library/{Caches,Logs,Developer,Android,Enthought,Saved Application State,WebKit,HTTPStorages}`
- **Electron App Cache Subdirs:** `Cache`, `Code Cache`, `GPUCache`, `Service Worker`, `CachedData`, `CachedExtensionVSIXs`, `blob_storage` (inside Chrome, Arc, Brave, Code, Cursor, Slack, Spotify, Discord, Superhuman, Steam, Notion, Figma, Zoom)
- **Regenerable Runtimes & Package Stores:** `.npm`, `.nvm`, `.pnpm-store`, `.yarn`, `.cargo`, `.rustup`, `.gradle`, `.m2`, `.cocoapods`, `.rvm`, `.rbenv`, `.pyenv`, `.virtualenvs`, `.conda`, `.ollama` (models), `.cache`, `.vagrant.d`, `.android/avd`, `.vscode/extensions`
- **Junk & Temp:** `.DS_Store`, `.localized`, `Icon\r`, `.%cb_defense`, Word `~$*` lockfiles, `.dmg`/`.pkg` installers, commercial `.mkv`/`.mp4` feature films (confirm with user if ambiguous)

### Context-Aware Dev Pruning ONLY
Only skip these directories when **adjacent to a project/package/VCS manifest** (`package.json`, `Cargo.toml`, `pyproject.toml`, `requirements.txt`, `setup.py`, `pom.xml`, `build.gradle`, `pubspec.yaml`, `Podfile`, `Makefile`, `CMakeLists.txt`, `go.mod`, `.git`):
- `node_modules`, `.venv`, `venv`, `env`, `VenvDjango`, `__pycache__`, `*.pyc`, `build`, `dist`, `target`, `.next`, `.nuxt`, `.dart_tool`, `ios/Flutter`, `Pods`, `DerivedData`, `.tox`, `.pytest_cache`, `.mypy_cache`, `.parcel-cache`, `.meteor/local`, `vendor/bundle`, `bower_components`
- **Never** blindly skip a non-code personal folder named `Target/`, `build/`, or `env/`.

### NEVER Blind-Prune (Inspect & Surface in Phase 1)
- `~/Library/Containers` — prune only `*/Data/Library/Caches` inside; size-rank containers to catch local WeChat/WhatsApp/Telegram media, UTM VMs (`com.utmapp.UTM`), GoodNotes, Notability, Apple Books (`com.apple.iBooksX`), Voice Memos, Freeform, and containerized Mail.
- `/opt/homebrew/var` & `/usr/local/var` — local Postgres, MySQL, MongoDB, Redis databases.
- `/opt/homebrew/etc`, `/private/var/at/tabs` (user crontabs), `/private/etc/{hosts,ssh,wireguard,pam.d/sudo_local}`.
- Docker / OrbStack / Parallels / UTM volumes and VM disk images.

### Confirmed Cloud-Synced Data (Verify Before Skipping)
- `Photos Library.photoslibrary` (check for referenced-outside-bundle originals and upload errors), `~/Library/Mobile Documents`, `~/Library/CloudStorage/*`, `~/Dropbox`, `~/Library/Group Containers`.
- Check `SF_DATALESS` flags, `brctl status`, and `.nosync` files before trusting that nothing local-only is stranded.

### Mandatory Sensitive Local-Only Gate (NEVER Auto-Skip)
- `~/Library/Keychains`, `~/.ssh`, `~/.gnupg`, `~/.netrc`, `~/.aws`, `~/.kube`, `~/.config/gh`, crypto wallets (`Exodus`, `Ledger Live`, browser vault extensions), password manager vaults/exports (`1Password`, `KeePass`), `.env*` secrets, passports/IDs.
- Inventory **filenames only** (never read or print secret contents). Require explicit user decision in Phase 1: encrypted archive vs. manual offline transfer vs. skip (and flag non-exportable Secure Enclave keys).

---

## 2. Live-Mac Hazards

1. **TCC / Full Disk Access Probe:** Attempt `os.listdir` on `~/Library/{Messages,Mail,Safari,Containers}` at the start of Phase 1 when scanning `~/`. If `PermissionError` (`EPERM`), pause and ask the user to grant Full Disk Access rather than silently skipping inaccessible data.
2. **Dataless Cloud-Evicted Files (`SF_DATALESS = 0x40000000`):** On macOS APFS, evicted iCloud / FileProvider files report full `st_size` via `lstat`, and opening them causes the kernel to silently download them onto local SSD (potentially filling the disk). Always check `(os.lstat(path).st_flags & 0x40000000) != 0` **before opening any file**; catalog dataless files separately without reading them.
3. **Live SQLite Databases (`-wal` / `-shm`):** Copying an active SQLite DB (`Messages/chat.db`, `NoteStore.sqlite`, `Mail` `Envelope Index`, `Safari/Bookmarks`, `Lightroom Catalog.lrcat`, VS Code/Cursor `state.vscdb`) with raw `tar` can produce a torn/corrupt DB. Snapshot live DBs into `/tmp` first via:
   ```bash
   sqlite3 "file:<db_path>?mode=ro" ".backup '/tmp/gdrive-migrate-<id>/<name>.sqlite'"
   ```
4. **Git Deep Audit:** Run read-only `git -c safe.directory='*' --no-optional-locks` (with `GIT_OPTIONAL_LOCKS=0`):
   - `git status --ignored --porcelain` (catches `.gitignored` `.env*`, `.sqlite`, datasets, model weights)
   - `git stash list`
   - `git for-each-ref` across ALL local branches & tags vs. remotes
5. **macOS Extended Attributes (`xattr`) & Special Files:**
   - Skip UNIX domain sockets (`S_ISSOCK`), FIFOs (`S_ISFIFO`), and device nodes so `tar` never errors.
   - Exclude the active migration's own `~/.local/state/gdrive-migrate/` and active Antigravity scratch folder (`~/.gemini/antigravity/brain/<current-conv>`) to prevent self-recursion.
   - Scan for non-quarantine extended attributes (`com.apple.metadata:_kMDItemUserTags`, Finder comments, Skim PDF notes) and export `_xattrs.jsonl` if present rather than silently dropping them with `COPYFILE_DISABLE=1`.

---

## 3. Speed vs. Agent Findability Packaging Rules

Google Drive indexes raw docs/PDFs/Markdown for `gdrive readonly search --content-contains`, while each `gdrive mutate upload` incurs ~0.5–1.5s CLI/wrapper overhead. Balance both:

| Content Type | Format | Naming & Placement | Companion Index |
|---|---|---|---|
| Searchable personal docs/notes/PDFs in small trees (`<=25–30` files/subtree AND `<=1,500–2,000` raw files globally) | **Raw folder tree** | Exact original path | None needed (natively indexed) |
| Large streamable personal videos/photos (e.g., Photo Booth `.mov`s) | **Raw folder tree** | Exact original path | None needed |
| Dense doc/PDF/screenshot/font folders (`>30` small files or exceeding global raw cap) | **`.zip`** (Drive-previewable in browser) | `<ExactFolderName>.zip` in exact parent folder | `<ExactFolderName>_MANIFEST.md` (`<1 MB` per part) |
| Already-compressed macOS media bundles & `~/Library/Messages` | **Uncompressed `.tar`** (`followlinks=False`) | `<ExactFolderName>.tar` in exact parent folder | `<ExactFolderName>_MANIFEST.md` |
| Clean dev repos (stripped of manifest-adjacent deps) & dotfiles/configs | **`.tar.gz`** (`followlinks=False`) | `<ExactFolderName>.tar.gz` in exact parent folder | `<ExactFolderName>_MANIFEST.md` (lists repos, git remotes, branches, files) |

- Cap every `_MANIFEST.md` at **`<1 MB`** (shard as `_MANIFEST_part2.md`, etc.) because Google Drive truncates full-text indexing on huge text files.
- Upload a root `_ARCHIVE_INDEX.md` listing every top-level folder ID, archive Drive ID, MD5, and companion manifest so future agents can locate anything with a single `gdrive readonly search`.
