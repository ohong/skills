# Whole-Mac and home-folder migrations

Read this when the target is a home folder, a system volume or a whole Mac. These are the cases an agent gets wrong without being told.

## Before scanning

- **Full Disk Access.** When scanning only personal directories under the saved defaults, verify `os.listdir` on `~/Desktop`, `~/Documents` and `~/Pictures`. If the user overrides the defaults to include `~/Library`, run `scan_source.py` with `--tcc-probe` (`~/Library/{Messages,Mail,Safari,Containers}`) and stop if any raises `EPERM`.
- **Google Drive for desktop.** Check whether it is mirroring or streaming (`SF_DATALESS` inside `~/Library/CloudStorage/GoogleDrive-*` and `0` mirrored roots in DriveFS DB). If it mirrors My Drive to this disk, every upload is downloaded back — ask the user to switch to streaming or pause it.
- **Scope.** Under the saved defaults, scan personal local directories (`~/Downloads`, `~/Music`, non-Photos `~/Pictures`, personal `~/Movies`, `~/Screen Studio Projects`, `~/Creative Cloud Files`, `~/Public`, `/Users/Shared`, personal shell/git dotfiles, and any unexpected non-standard folders in `~/`) plus all git repositories (including inside `~/Documents` and `~/Library/Mobile Documents/com~apple~CloudDocs/dev`). List other users' homes and other volumes without scanning them.
- **Self-reference.** Exclude the running agent's own live logs and sockets with `--exclude`. The scan already excludes this skill's state directory.

## What to skip (saved defaults)

Skip without asking unless the user explicitly overrides:

- **All iCloud & Apple-synced data:** iCloud Drive (`~/Library/Mobile Documents`, plus `~/Desktop` and `~/Documents` when verified synced via `com~apple~CloudDocs/{Desktop,Documents}` symlinks or `SF_DATALESS` — **still keep** local-only git repos with no remote), Apple Photos Libraries (`Photos Library.photoslibrary`, `~/Library/Photos`), Messages, Notes, Contacts, Calendars, Safari and Keychains.
- **All app data & rebuild lists:** `~/Library/{Application Support,Containers,Group Containers,Preferences,Mail,WebKit,HTTPStorages,Cookies,Caches,Logs,Saved Application State}`, app dot-folders (`.cursor`, `.vscode`, `.windsurf`, `.lmstudio`, `.claude`, `.antigravity`, `.gemini`, `.t3`, `.ollama`), installed applications and rebuild lists (user reinstalls apps fresh and relies on SaaS sync). Keep personal shell/git dotfiles (`.zshrc`, `.gitconfig`, `.p10k.zsh`, `.tmux.conf`, `.profile`, `.bashrc`, `.zprofile`, `.zshenv`, `.gitignore_global`).
- **All `~/.Trash` and re-downloadable bloat:** 100% of `~/.Trash`, Docker/VM disks (`Docker.raw`, UTM, OrbStack, Parallels), raw macOS `ScreenRecordings`, commercial films/standup, local AI models (`faraday`, `.lmstudio`, `ollama`, `MacWhisper`, `FluidAudio`), cloud sync DBs (`FileProvider`, `CloudDocs`, `DriveFS`), standalone rebuildable venvs, package/toolchain stores (`.npm`, `.cargo`, `.rustup`, `.elan`, `.bun`, `.gradle`, `.cache`), and Xcode `DerivedData`/simulators.
- **Project dependencies only inside projects:** `node_modules`, `.venv`, `venv`, `build`, `dist`, `target`, `.next`, `.lake/packages` only when adjacent to a project manifest (`.git`, `package.json`, `Cargo.toml`, `pyproject.toml`, `lakefile.lean`, etc.). Never skip a personal folder with one of those names.
- **All sensitive files** (see Secrets below).
- **Expected root/daemon-only `EACCES` paths:** document in `errors.json` without failing the verdict — `~/Library/CloudStorage/GoogleDrive-*/.tmp`, `/private/var/at/tabs` (verify `crontab -l` is empty), `/private/etc/cups/certs`, and root-only macOS upgrade leftovers such as `/Users/Shared/Previously Relocated Items/.../SystemPolicy.system_default`.

Only ask the user about **unexpected** large local folders outside the categories above.

## Cloud copies & APFS pitfalls

- **Cloud placeholders:** Check both `os.lstat(path).st_flags & 0x40000000` (`SF_DATALESS`) and `.*.icloud` filenames before opening, hashing, archiving or running `git`. Never hydrate cloud-only files onto the SSD.
- **APFS sparse vs. preallocated files:** Sparse files (e.g. `Docker.raw`: 1.1 TB `st_size`, 5.7 GB `st_blocks`) and APFS preallocated caches (e.g. `com.apple.podcasts/Data/tmp`: 0 B `st_size`, 61 GB `st_blocks`) distort naive size sums. Always estimate upload size with `min(st_size, st_blocks * 512)` and skip `*/Data/tmp` caches.
- **`gdrive` CLI quirks:** `readonly info --json` and `readonly ls --max 0 --json` omit `md5Checksum` and `trashed`, and omit `"size"` on 0-byte files (treat omitted `"size"` as `0`, check trash via `readonly ls --trashed --max 0 --json`). `mutate upload` and `mutate mkdir` print plain text (`Uploaded: <name> (ID: <id>)`) even with `--json`. Cap concurrent `gdrive` calls at `4–6` inside one script to avoid shared-project HTTP 403 `RATE_LIMIT_EXCEEDED` storms.

## Secrets

Detect sensitive files by path/name (`.ssh`, `.gnupg`, `.aws`, `.kube`, `Keychains`, `1Password`, `~/.config/op/config`, crypto wallets, `.env*`, `*.pem`, `*.key`, browser `Login Data`/`Web Data`/`Cookies`/`*.binarycookies`, shell histories) and by content scanning (private-key headers, API-key prefixes) on kept or git-staged files.

Under the saved defaults, **skip all sensitive files** from both Drive uploads and git snapshot commits, listing them by path only and never prompting for an encrypted image. If the user explicitly asks to back up secrets on a specific run, give them the `hdiutil create -encryption AES-256` command to run themselves so the passphrase never passes through an agent.

## Git snapshots & live data

- **Remote git repos:** For each user repo with a remote that has unpushed commits or dirty/untracked files, create `oh-<machine>-snapshot` (plus `-<branch>` for extra unpushed branches), exclude sensitive files, `SF_DATALESS` and build/dep dirs, commit, push (`GIT_TERMINAL_PROMPT=0`), verify via `git ls-remote`, and skip the repo from Drive. If push is denied (read-only third-party remote), keep it as a Drive `.tar.gz` fallback.
- **No-remote git repos:** Always archive with `.git` intact (`<RepoName>.tar.gz` + `<RepoName>_MANIFEST.txt`), even if the repo sits inside iCloud-synced `~/Documents` or `CloudDocs/dev`.
- **SQLite databases inside kept bundles** (e.g. `Music Library.musiclibrary`, `iMovie Library.imovielibrary`, kept repos): copy with `snapshot_sqlite_ro` in the library (backup API + `PRAGMA integrity_check`), never raw-copy `-wal`/`-shm` files.
- **Detached execution:** Run uploads under `caffeinate -dims` with `compresslevel=1` `.tar.gz` archives (100% lossless, 3–5× faster CPU on media) and keep enough free disk for the Mac to stay usable.

## Final pass

Run an incremental pass after initial upload to catch anything created or changed mid-run, repeating until a pass finds zero changes. Only ask the user to quit apps if a kept file is actively changing during the pass (when app data is skipped under the saved defaults, the final pass usually finishes clean without interruption).

## Pre-erase checklist for the user

The agent never erases, signs out or deactivates anything. Before running **Erase All Content and Settings**, the user should:

- confirm iCloud sync has finished (Photos, iCloud Drive, Messages, Notes, Contacts, Calendars, Safari, Keychain);
- spot-check pushed `oh-<machine>-snapshot` GitHub branches (and any read-only fallback repos in Drive);
- double-check whether any skipped sensitive file needs manual transfer (if an encrypted `.dmg` was created, verify opening it from another device);
- move or verify authenticator apps, passkeys and device-bound/hardware keys;
- deactivate seat-locked licences;
- sign out of iCloud and Find My.

Drive is then the only copy of the archived local files. Recommend a second copy (such as an external SSD) for anything irreplaceable.
