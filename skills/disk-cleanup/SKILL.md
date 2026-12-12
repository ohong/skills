---
name: disk-cleanup
description: "Audit a named project for generated files and agent leftovers. Preview or apply approved cleanup, quarantine, restore, and purge."
---

# Disk Cleanup

Use `spring-cleaning` first for a low Mac disk, offloading, duplicate checkouts,
or worktree decisions. Start here for a specific project. Never treat an entire
home directory or a folder of independent checkouts as one cleanup root.

For unattended checks, use the checkout's [pressure helper](../../scripts/pressure.py)
with `--project dev/example`. It measures top-level output directories below
20% free without writing a project audit. A directory name does not establish
that its contents are disposable. Run the full review before any action.

1. **Scan.** Confirm the physical project root and run [scan](../disk-hygiene/scripts/scan). The only output it writes is the project audit. Add `--include-agent-dirs` for a read-only inventory of the usual agent directories, caches, and temporary storage. Show the audit link, reclaimable space, and largest candidates before seeking approval.
2. **Review.** Group the dry-run plan by deletion and quarantine. Flag age-based candidates and content duplicates for closer review. Protect paths with `.disk-hygiene-keep` in the target root. It accepts one additive glob per line. A leading slash anchors the match to the root. A bare name matches any component. Directory matches protect descendants. Select a separate root to clean an optional machine directory. Review orphaned worktrees with unverifiable indexes manually.
3. **Clean.** Run `clean --apply` only with the user-approved `--class` or `--path` selections. A directory selection covers eligible descendants. Report completed actions, skips, and the quarantine batch ID. Quarantine uses same-filesystem renames and preserves a manifest under `~/.disk-cleanup/quarantine/YYYY-MM-DD/<id>/`. Purge later to reclaim those bytes. Preview recovery from the original project root with `restore YYYY-MM-DD/<id>`, then add `--apply` to restore without overwrites. Archive valuable material only to a user-selected destination and retain the originals.
4. **Prevent.** Present the audit's proposed `.gitignore` diff and project guidance alongside the context rot candidates. Let the user decide which tracked files and practices to change.

## Run it

Use Python 3.11+ and the project's existing Git on macOS or Linux. Resolve this skill to its checkout before locating its sibling helper directory.

```sh
scripts="$HOME/dev/skills/skills/disk-hygiene/scripts"
"$scripts/scan" --root /path/to/project
"$scripts/clean" --root /path/to/project
# After reviewing the audit and receiving approval:
"$scripts/clean" --root /path/to/project --apply --class REGENERABLE
"$scripts/clean" --root /path/to/project --apply --path tmp/agent/test-db.sql.gz
# Later, preview expired batches. Apply only after approval.
"$scripts/purge" --days 7
"$scripts/purge" --days 7 --apply
```

Class approval covers eligible matches at apply time. Generated output directories containing tracked files require path approval. Use exact file paths when approval covers individual files, and stop active builds or agents before applying cleanup.

Use `--no-stale` on both scan and clean to skip age-based guesses. Use `archive --root PROJECT --path audit --output /path/to/drive/audit.tar.zst --apply` with Python 3.14+ and its standard-library zstd support.

Run a scan weekly and before and after long agent runs. Review quarantine at the next weekly check, after the seven-day recovery window.
