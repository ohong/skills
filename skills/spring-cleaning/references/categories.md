# Conditional category guidance

Use only sections supported by the inventory. A large size is not removal evidence.

| Candidate | Evidence and preferred action | Verification |
| --- | --- | --- |
| Trash and Downloads | Review exact contents and retention needs. Remove only selected items. Being in Trash does not establish authorization to erase everything. | Check selected items and available space after permanent removal. |
| Dependencies and build output | Check project activity, lockfiles, package source access, and local modifications. Identify generated output separately from source or unique downloaded assets. Use the owning tool where practical. | Confirm the retained project can rebuild or reinstall when that check is justified. Report untested recovery. |
| Package or app caches | Check the specific app's documentation and activity. A cache may contain offline or expensive-to-recreate content. Prefer the tool's preview and supported cleanup controls (`uv cache prune`, `bun pm cache rm`, `npm cache clean --force`, `pnpm store prune`, `brew cleanup --prune=all`). Clear stale `~/Library/Caches/*.ShipIt` updater payloads and browser caches without touching `~/Library/Application Support` profiles or logins. | Reopen or exercise the affected feature; measure the volume. |
| AI agent and IDE state | Inspect `~/Library/Application Support/Claude/vm_bundles` (local VM disk images), `~/Library/Application Support/Cursor/snapshots` (Composer checkpoint blobs), `~/.codex/{tmp,.tmp,visualizations,archives,archived_sessions,worktrees}`, and `~/.cache/huggingface`. Quit the owning app (`pgrep`) before removing VM bundles or snapshots, confirm no unsaved files live only inside a local VM or unpushed worktree, and follow [worktrees.md](worktrees.md) for any Git or Codex worktree. Keep active session databases unless explicitly reviewed. | Relaunch the affected IDE or agent app to confirm healthy startup; measure the volume. |
| Device backups | Inspect device, date, and available independent recovery copies. Backups do not regenerate historical state. Use Finder's backup-management controls for selected backups. | Confirm the retained backup remains available; do not claim restore success without testing it. |
| Photos or other valuable libraries | Verify an independent backup and destination capacity. Follow the app's supported move process. Open the copied library successfully before removing the original. | Verify representative content and the library's selected location; a completed copy alone is insufficient. |
| Messages and cloud folders | Use the app's storage controls. Confirm deletion propagation and independent retained copies. Names such as “Folder 2” do not prove duplication. | Compare actual contents and confirm intended sync behavior. Never delete app database internals as a cleanup shortcut. |
| Duplicate installs | Group app bundles by bundle ID and command-line tools by `which -a`, resolving symlinks. Common pairs: a python.org or nodejs.org installer under `/Library/Frameworks` or `/usr/local` beside Homebrew or uv; a Homebrew formula beside the same vendor's app; a cask beside an App Store or direct-download copy. Also look for versioned folders that updaters keep inside the app's own data (Application Support `Versions/`, `depots/`, `.staging-*`, `app-<version>`). Keep the copy first on PATH or currently running (check `ps`), and keep the newest updater version. Find environments built on the copy being removed, such as `pyvenv.cfg` files pointing at it. Remove a Homebrew copy with `brew uninstall` and note any formulae it autoremoves. Leave an updater's live version and its current symlink alone. | Rerun `which -a` and confirm the kept copy and its version. Remove symlinks left dangling. Relaunch the app whose old versions were removed. List environments that need rebuilding. |
| Containers, VMs, and models | Identify the owning app, active use, persistent volumes, snapshots, and unique local data. Prefer selective app-managed removal. Unused images and stopped containers are not necessarily disposable. | Confirm retained workloads or models function; record recovery dependencies and untested conditions. |

For Photos, use [Apple's external-library instructions](https://support.apple.com/en-us/108345).
The destination must use APFS or Mac OS Extended (Journaled), and must not be a
Time Machine backup disk. Hold Option when opening Photos to select a library.
Do not prescribe arbitrary symlinks for app data or cloud-sync databases.

For offloading, inspect the destination and validate the copy before removing the
source. External storage can be disconnected; path absence is not deletion evidence.
APFS snapshots or shared blocks may keep blocks allocated after files disappear.

Use a mounted external SSD for large working media, render intermediates, and
recovery copies. Check the mount identity, available capacity, and live path
dependencies. Compare file counts and checksums, then reopen the project or
test a restore from the destination. Keep originals pending scoped approval.

Use streamed Google Drive for approved finished exports and cold documents.
Verify upload completion and reopen or download a sample independently before
using the provider's online-only control. Do not mirror the archive back to
the startup disk. Keep credentials, active Git trees, app databases, and
agent history out of synced folders.
