---
name: disk-cleanup
description: "Audit a named project for regenerable caches and agent leftovers, delete approved caches, move uncertain scratch to macOS Trash, and report disk space freed."
---

# Disk Cleanup

Use `spring-cleaning` first for a low Mac disk, offloading, duplicate checkouts, or worktree decisions. Start here for one named project. Never treat `~` or a folder of independent repos as one cleanup root.

For unattended checks, run [pressure.py](../../scripts/pressure.py) with `--project dev/example` (measures top-level output directories below 30% free without writing an audit).

1. **Scan.** Confirm the physical project root and run [scan](scripts/scan) with `--no-stale`. Add `--include-agent-dirs` for a read-only inventory of standard agent/cache/tmp roots (including global AI-tool state such as `Claude/vm_bundles`, `Cursor/snapshots`, `~/.bun`, and `~/.npm`; hand any large global cleanup to `spring-cleaning`). Show the audit link, reclaimable bytes by class, and largest candidates before asking for approval.
2. **Approve & clean.** Stop active builds or agents first, and wait for explicit approval on `--path` or `--class` selections (never wipe `node_modules` without explicit approval).
   - **Regenerable outputs** (`.turbo/cache`, `test-results`, `__pycache__`, `.vite`, `.next`, merged git worktrees): delete directly (`clean --apply --class REGENERABLE` or `--path ...`) so disk space is reclaimed immediately.
   - **Uncertain scratch / agent leftovers** (`tmp/`, old exports, dumps): on macOS, move the approved directory or files to Trash (`/usr/bin/trash <path>`), which is reversible. On Linux or headless hosts without `trash`, fall back to `clean --apply --class AGENT_LEFTOVER` (quarantines under `~/.disk-cleanup/quarantine/YYYY-MM-DD/<id>/` with `restore` and `purge --days 7`).
   - Protect paths with `.disk-hygiene-keep` in the project root (one additive glob per line).
3. **Report space freed.** Lead the summary with `Freed now: X · Moved to Trash: Y · Disk free: Before → After` (from `df -h`), followed by completed actions, skips, and any proposed `.gitignore` updates.

## Run it

Requires Python 3.11+ and Git. Set `scripts` to the `scripts/` folder beside this file, following the symlink if the skill is installed as a link.

```sh
scripts="<skill-directory>/scripts"
"$scripts/scan" --root /path/to/project --no-stale
"$scripts/clean" --root /path/to/project --no-stale

# After approval:
"$scripts/clean" --root /path/to/project --no-stale --apply --path test-results
/usr/bin/trash /path/to/project/tmp   # macOS reversible scratch cleanup

# Headless/Linux fallback (when /usr/bin/trash is unavailable):
"$scripts/clean" --root /path/to/project --no-stale --apply --class AGENT_LEFTOVER
"$scripts/restore" --root /path/to/project YYYY-MM-DD/<id> --apply
"$scripts/purge" --days 7 --apply
```
