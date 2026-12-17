# Whole-Mac and home-folder migrations

Read this when the target is a home folder, a system volume or a whole Mac. These are the cases an agent gets wrong without being told.

## Before scanning

- **Full Disk Access.** Run `scan_source.py` with `--tcc-probe`. If `~/Library/Messages`, `Mail`, `Safari` or `Containers` is unreadable, stop and ask the user to grant Full Disk Access.
- **Google Drive for desktop.** If it mirrors My Drive to this disk, every upload is downloaded back. Ask the user to switch to streaming or pause it.
- **Scope.** Scan the Data volume once, including hidden files, Trash, `/Users/Shared`, `/opt`, `/usr/local`, `/private/etc` and crontabs. List other users' homes and other volumes, and ask before scanning them.
- **Self-reference.** Exclude the running agent's own live logs and sockets with `--exclude`. The scan already excludes this skill's state directory.

## What to skip

Skip without asking:

- macOS system files, caches, logs and saved application state.
- Package and toolchain stores such as `.npm`, `.cargo` and `.gradle`, except the config and credential files inside them.
- Dependency and build folders such as `node_modules`, `.venv`, `build` and `target`, only inside a code project that regenerates them. A personal folder with one of those names is kept.
- Xcode `DerivedData` and simulator caches. Xcode Archives and UserData are kept.
- Applications that a rebuild list covers. Write rebuild lists (Homebrew, App Store, applications, editor extensions, global packages) into the state directory, passing an explicit output path to every tool.

Everything else is kept, including all of `~/Library` and every dot-folder. `Application Support`, `Containers` and `Group Containers` hold local app data; none of them is a sync folder.

Ask the user about large items they may not want: films, disk images, installers, iPhone backups and virtual machines.

## Cloud copies need evidence

- In iCloud Drive, Dropbox and similar folders, a placeholder is evidence of a cloud copy. A local file whose upload state is unknown is kept.
- Photos, Messages, Notes, Contacts and Calendars are local until the user confirms each iCloud setting. Back up the local Messages and Notes data regardless.

## Secrets

Find sensitive files by name (SSH and GPG keys, `.env*`, `*.pem`, keychains, wallets, password-manager data, credential and token files, shell histories) and by scanning contents for private-key headers and API-key prefixes. Git-ignored files inside repositories count. For an encrypted image, give the user the `hdiutil create -encryption AES-256` command to run themselves, so the passphrase never passes through an agent.

Some app data does not restore from a file copy, such as Signal and browser passwords tied to this Mac's keychain. Tell the user which.

## Live data

- Copy SQLite databases with `snapshot_sqlite_ro` in the library, which uses the backup API and checks integrity. A plain copy of a database with a `-wal` file can be torn.
- Dump Postgres, MySQL, Mongo and Redis with their own tools.
- Copy virtual machine and Docker disks only while stopped.
- For repositories, the scan reports uncommitted changes, stashes, branches and notable ignored files. Archive each repository with its `.git`, so local work survives whatever the report says.
- Run uploads under `caffeinate`, and keep enough free disk for the Mac to stay usable.

## Final pass

Before the verdict, ask the user to quit their apps and stop using the Mac. Re-send everything created or changed since it was uploaded, and repeat until a pass finds nothing new.

## Pre-erase checklist for the user

The agent never erases, signs out or deactivates anything. Before erasing, the user should:

- open the encrypted image from Drive on another device;
- confirm iCloud sync has finished;
- push or accept unpushed git work;
- move authenticator apps, passkeys and device-bound keys;
- deactivate seat-locked licences;
- sign out of iCloud and Find My.

Drive is then the only copy. Recommend a second one, such as a Time Machine backup, for anything irreplaceable.
