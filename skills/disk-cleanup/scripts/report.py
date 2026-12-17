"""Render the audit and proposed prevention edits."""
from collections import Counter
from datetime import datetime
from difflib import unified_diff
import os
from pathlib import Path
import re

from inventory import CLASSES, CONTEXT_ROT, GENERATED_DIRS, LEFTOVER, REGENERABLE, UNKNOWN
from safety import UnsafePath, git, read_file

GB = 1000**3

GUIDANCE = """## Artifacts and scratch files

- Put disposable work in one Git-ignored directory, `tmp/agent/`.
- Delete test database snapshots when the tests pass.
- Keep at most one backup per file. Keep backups only for an active recovery need.
- Exclude scratch, snapshots, and speculative backups from commits.
- Save durable outputs in `audit/` or `artifacts/` with a date in the filename.
- Preserve session transcripts, traces, and final deliverables.
"""


def shown(value):
    value = str(value).replace("\\", "\\\\").replace("|", "\\|").replace("`", "&#96;")
    return "".join(char if char.isprintable() else f"\\u{ord(char):04x}" for char in value)


def size(byte_count):
    for scale, unit in ((GB, "GB"), (10**6, "MB"), (10**3, "KB")):
        if byte_count >= scale:
            return f"{byte_count / scale:.2f} {unit}"
    return f"{byte_count} B"


def rows(items, inventory, *, note):
    for entry in items:
        modified = datetime.fromtimestamp(entry.stat.st_mtime).astimezone().isoformat(timespec="seconds")
        yield (
            f"| `{shown(inventory.root / entry.rel)}` | {size(entry.allocated)} | "
            f"{modified} | {entry.git} | {entry.category} | {shown(note(entry))} |"
        )


def describe(entry):
    notes = [entry.reason]
    if entry.duplicate_of:
        notes.append(f"duplicate of {entry.duplicate_of}")
    if entry.keeper:
        notes.append("newest duplicate kept")
    if entry.blocked:
        notes.append(f"protected: {entry.blocked}")
    return "; ".join(notes)


def gitignore_diff(inventory):
    path = inventory.root / ".gitignore"
    try:
        with read_file(path) as stream:
            old = stream.read().decode("utf-8")
    except FileNotFoundError:
        old = ""
    except (OSError, UnicodeError, UnsafePath) as exc:
        return f"Could not read .gitignore safely: {shown(exc)}"
    candidates = inventory.candidates(classes={REGENERABLE, LEFTOVER})
    paths = {"tmp/agent/"}
    paths.update(
        entry.rel + "/" for entry in candidates
        if entry.directory and Path(entry.rel).name.lower() in GENERATED_DIRS
        and re.fullmatch(r"[\w./-]+", entry.rel)
    )
    if inventory.index.root:
        # git check-ignore returns 1 for a valid query with no ignored paths.
        try:
            output = git(inventory.root, "check-ignore", "-z", "--stdin", input=b"".join(
                os.fsencode(item) + b"\x00" for item in sorted(paths)
            ), allowed=(0, 1))
            paths -= set(os.fsdecode(output).split("\x00"))
        except (OSError, UnsafePath):
            pass
    patterns = sorted(f"/{item}" for item in paths if f"/{item}" not in old.splitlines())
    if not patterns:
        return "No new .gitignore entries suggested."
    after = old.rstrip("\n") + ("\n\n" if old else "")
    after += "\n".join(["# Disposable agent and build output", *patterns]) + "\n"
    diff = "\n".join(unified_diff(
        old.splitlines(), after.splitlines(), fromfile="a/.gitignore", tofile="b/.gitignore", lineterm=""
    ))
    return f"```diff\n{diff}\n```"


def render(inventories, errors=()):
    project = inventories[0]
    generated = datetime.now().astimezone().isoformat(timespec="seconds")
    lines = [
        "# Disk hygiene audit", "", f"Scanned {generated}.", "",
        f"Project root: `{shown(project.root)}`.", "",
        "Sizes are allocated bytes on disk. Directory rows include descendants. "
        "Cleanup totals count disjoint candidates and exclude protected paths. "
        "Quarantine retains bytes on the same disk until purge.",
        "",
        "Age-only candidates are based on local UTF-8 text references. "
        "Binary, dynamic, and external references can be missed. "
        "Review age-only candidates before approving them.",
    ]
    for inventory in inventories:
        lines.extend([
            "", f"## `{shown(inventory.root)}`", "",
            "External root inventoried for review only." if inventory is not project else "Project inventory.",
            "", "### Top 30 largest directories and files", "",
            "| Path | Size | Last modified | Git | Class | Why |",
            "|---|---:|---|---|---|---|",
        ])
        largest = sorted(inventory.entries.values(), key=lambda entry: (-entry.allocated, entry.rel))[:30]
        lines.extend(rows(largest, inventory, note=describe))
        candidates = inventory.candidates(classes={REGENERABLE, LEFTOVER})
        totals = Counter()
        for item in candidates:
            totals[item.category] += item.allocated
        lines.extend([
            "", "### Reclaimable space by class", "",
            "| Class | GB | Allocated bytes |", "|---|---:|---:|",
        ])
        lines.extend(f"| {category} | {totals[category] / GB:.6f} | {totals[category]:,} |" for category in CLASSES)
        lines.extend(["", "### Top 10 cleanup recommendations", ""])
        if candidates:
            lines.extend(
                f"{index}. `{shown(entry.rel)}` — {size(entry.allocated)}, "
                f"{'delete' if entry.category == REGENERABLE else 'quarantine'} ({shown(entry.reason)})."
                for index, entry in enumerate(candidates[:10], 1)
            )
            lines.extend(["", f"{len(candidates)} eligible paths. Run `clean` for the full dry-run plan."])
        else:
            lines.append("No eligible cleanup paths.")
        lines.extend(["", "### Unclassified items for review", ""])
        unknown = sorted(
            (item for item in inventory.entries.values() if item.category == UNKNOWN and not item.blocked),
            key=lambda entry: (-entry.allocated, entry.rel),
        )
        lines.extend(f"- `{shown(item.rel)}` ({size(item.allocated)})" for item in unknown[:30])
        if not unknown:
            lines.append("No unprotected UNKNOWN paths.")
        elif len(unknown) > 30:
            lines.append(f"Shown: 30 of {len(unknown)} unclassified paths.")
        duplicate_entries = sorted(
            (entry for entry in inventory.entries.values() if entry.duplicate_of),
            key=lambda entry: (-entry.allocated, entry.rel),
        )
        lines.extend(["", "### Content duplicates", ""])
        if not duplicate_entries:
            lines.append("No duplicate regular files with nonempty content.")
        for item in duplicate_entries:
            disposition = item.blocked or ("valuable" if item.category not in {REGENERABLE, LEFTOVER} else "quarantine candidate")
            lines.append(
                f"- `{shown(item.rel)}` → keep newest `{shown(item.duplicate_of)}` ({shown(disposition)})."
            )
        lines.extend(["", "### Context rot candidates", ""])
        context = [
            entry for entry in inventory.entries.values()
            if (not entry.directory and (entry.duplicate_of or CONTEXT_ROT.search(Path(entry.rel).name)
                or entry.reason in {"scratch, snapshot, or backup pattern", "older than 14 days, no local text reference found"}))
            or "worktree" in entry.reason
        ]
        if not context and not inventory.prunable:
            lines.append("No context rot candidates found.")
        for item in sorted(context, key=lambda entry: (-entry.allocated, entry.rel))[:100]:
            lines.append(f"- `{shown(item.rel)}` — {shown(describe(item))}.")
        if len(context) > 100:
            lines.append(f"Shown: 100 of {len(context)} candidates.")
        for path in inventory.prunable:
            lines.append(f"- `{shown(path)}` — Git reports prunable worktree metadata. Review with Git.")
        if inventory.warnings:
            lines.extend(["", "### Inventory limits", ""])
            lines.extend(f"- {shown(warning)}" for warning in inventory.warnings)

    lines.extend(["", "## Prevention proposals", "", "### Proposed .gitignore diff", "", gitignore_diff(project),
                  "", "### Proposed AGENTS.md or CLAUDE.md section", "", "```markdown", GUIDANCE.rstrip(), "```"])
    if errors:
        lines.extend(["", "## Skipped optional roots", ""])
        lines.extend(f"- {shown(error)}" for error in errors)
    return "\n".join(lines) + "\n"
