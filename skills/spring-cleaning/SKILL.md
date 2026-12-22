---
name: spring-cleaning
description: Diagnose low Mac disk space, plan offloads, audit duplicate checkouts and worktrees, and verify approved recovery. Keep audits and plans read-only.
---

# Spring Cleaning

Recover useful disk space and verify the result. A list of suggestions does not
complete an authorized cleanup request. Keep plan-only requests read-only.
Plan-only requests still permit the read-only inspection needed for a grounded plan.

## Set the target

Measure available bytes on the home volume divided by its total capacity.
Use a 30% reserve unless the user specifies another target. Round the target
up to whole bytes. Report the shortfall per Mac. Exclude external disks,
cloud quotas, and purgeable estimates from the reserve.

For interactive Mac reviews, inspect DaisyDisk before preparing cleanup commands.
Hand a specific project's generated files or agent leftovers to `disk-cleanup`
if installed. Keep worktree and offload decisions here. Count recovery only
after remeasuring local free space. Quarantine on the same disk frees no space.

## Inspect a bounded scope

1. Establish the requested target, such as enough free space for an update.
   Use the user's report and available local evidence; do not demand a screenshot.
2. Measure current available space on the affected volume. Inspect likely large
   targets first, based on the report and actual directories present.
3. Limit each scan to named paths and a finite timeout. Expand only when results
   justify it. Avoid a recursive whole-home or root scan by default.
4. Preserve permission errors, missing volumes, partial scans, and timeouts.
   An unreadable directory is unknown, not empty. Do not hide stderr.

Resolve the helper from this skill's directory, not the current project directory.
Use it for explicitly named targets or repositories:

```bash
python3 '/absolute/skill-directory/scripts/inventory.py' --path '/absolute/candidate' --repo '/absolute/repository'
```

Paths and repositories can repeat. The helper refuses symlink paths, bounds command
runtime with a shared budget, and emits JSON. Filesystem metadata calls may block.
It never deletes, fetches, or assigns
a safe-to-delete verdict. Read its errors and limitations before using results.
Directory sizes are estimates of allocated blocks; they are not promised recovery.
Parent/child overlap, APFS clones, snapshots, and shared blocks prevent summing them.

## Select concrete candidates

Present a short, ranked set of exact paths or app-managed objects. For each, state:

- Measured size, or why its size is unknown.
- What it contains and which evidence supports removal or offloading.
- What must be preserved, restored, or checked before removal.
- The exact action and a useful verification check.

Read [category guidance](references/categories.md) only for relevant categories.
On a whole-Mac review, also check for duplicate installs (runtimes installed
two ways and old versions left by auto-updaters) and AI agent/IDE state
(`Claude/vm_bundles`, `Cursor/snapshots`, `~/.codex`, global package/model
caches; see the category table).
For a folder of projects or suspected duplicate clones, start with the
[checkout offload audit](references/checkout-offload.md).
Read [the worktree process](references/worktrees.md) before any Git or Codex
worktree removal or metadata pruning. Clean Git status alone never proves disuse.

Favor large, well-understood candidates with low recovery cost. Do not invent
gigabyte estimates, time estimates, or age thresholds that imply safe deletion.
Cloud sync is not an independent backup; deletions may propagate to other devices.
Confirm actual recoverability for valuable data before proposing its removal.

## Execute within the user's scope

Carry existing authorization forward. If exact targets are already authorized,
inspect them and proceed without repetitive blanket approval questions. If scope
is unresolved, finish the read-only inspection and present concrete targets for
the user's decision before deleting them. A screenshot alone authorizes inspection.

Check which package manager owns each Mac app before removing it.
For Homebrew casks, inspect the cask's zap targets and prefer
`brew uninstall --cask --zap <cask>` when all targets are in scope.
For apps installed outside Homebrew, preview with `mole uninstall --dry-run`
and prefer `mole uninstall` for the reviewed apps. If either tool would remove
shared files, retained CLIs, or unrelated data, use a narrower uninstall.
Verify app removal and check for leftover helpers, login items, and app data.

Generate commands only for inspected, exact targets. Use quoted paths,
no broad globs, and no force flags that bypass a discovered protection.
Tool-required flags for a documented, reviewed operation are not blanket force approval.
Moving items to Trash is reversible but does not reclaim space until emptied.
Empty only the reviewed items within the user's scope; do not clear unrelated Trash.

After each useful batch, remeasure the same volume and run the relevant functional
check. Stop when the requested target is met. If no target was given, finish the
agreed candidates and report further options without expanding deletion scope.

## Offload archived projects

Check which work is recoverable from GitHub using the checkout audit below.
Git-ignored files can include credentials, private data and unique outputs.
Send only reviewed, non-sensitive exports to the user's private Google Drive.
Verify remote size and checksum before using Remove Download. Deleting a synced
file can delete the remote copy.

Keep working files and recovery copies on the selected external SSD. Verify
the volume UUID, free space and encryption first. Protect private history
and credentials from unencrypted storage. Copy to a new path and compare
relative paths, file hashes, and link targets. Recheck for changes and open
files before retiring a source. Test the original workflow through any new
path. Record the source, destination, recovery steps and measured space change.
If the target cannot be reached within scope, state the remaining shortfall.

## Close with evidence

Report actions actually completed and the measured change in available bytes.
Separate verified recovery from candidate-size estimates and remaining blockers.
Concurrent writes and APFS accounting can affect the observed delta; say so when
it prevents attributing recovery. State relevant checks actually run and any
unverified restoration or application behavior. Do not promise future cleanup.

For macOS storage interpretation, consult [Apple's storage guidance](https://support.apple.com/en-us/102624).
“System Data” is a storage category, not a directory to delete.

## Unattended checks

For unattended checks in the full skills checkout, run
`uv run python -B scripts/pressure.py --path .cache --project dev/example`
with named, home-relative targets. The helper returns JSON and skips directory
scans at or above 30%. Pass `--reserve N` for another percentage.
A scheduler must invoke it. A low reading authorizes
inspection only. Keep partial results visible and avoid repeated scans while low.
