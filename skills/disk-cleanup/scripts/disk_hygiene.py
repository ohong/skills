#!/usr/bin/env python3
"""Audit a project and apply individually approved disk cleanup."""
import argparse
from datetime import date
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True

from actions import archive_valuable, begin_batch, purge_batches, quarantine_entry, remove_regenerable, restore_batch
from inventory import Inventory, LEFTOVER, REGENERABLE, branch
from report import render, size
from safety import Guard, UnsafePath, file_stamp, project_root, relative, write_new

CLEANABLE = (REGENERABLE, LEFTOVER)


def selection(root, values):
    selected = set()
    for value in values:
        path = Path(value).expanduser()
        if path.is_absolute():
            if not path.is_relative_to(root):
                raise UnsafePath(f"Approved path is outside {root}: {value!r}")
            path = path.relative_to(root)
        selected.add(relative(path))
    return selected


def scan(project, args):
    primary = Inventory(project.root, stale=not args.no_stale)
    inventories = [primary]
    errors = []
    if args.include_agent_dirs:
        home = Path.home()
        roots = [
            home / ".claude", home / ".codex", home / ".cursor",
            home / "Library/Application Support/Claude/vm_bundles",
            home / "Library/Application Support/Cursor/snapshots",
            home / "Library/Caches", home / ".cache",
            home / ".bun", home / ".npm", Path("/tmp").resolve(),
        ]
        for root in roots:
            if not root.exists():
                continue
            try:
                other = project_root(root)
                if any(
                    other.is_relative_to(item.root) or item.root.is_relative_to(other)
                    for item in inventories
                ):
                    errors.append(f"{other}: overlaps a root already scanned.")
                    continue
                inventories.append(Inventory(other, stale=False))
            except (OSError, UnsafePath) as exc:
                errors.append(f"{root}: {exc}")
    document = render(inventories, errors).encode()
    stem = f"audit/disk-hygiene-{date.today().isoformat()}"
    index = 1
    while True:
        filename = f"{stem}{'' if index == 1 else f'-{index}'}.md"
        try:
            write_new(project, filename, lambda stream: stream.write(document))
            print(project.root / filename)
            return 0
        except FileExistsError:
            index += 1


def clean(project, args):
    if args.apply and not (args.classes or args.path):
        raise UnsafePath("--apply requires at least one approved --class or --path")
    approved = selection(project.root, args.path)
    inventory = Inventory(project.root, stale=not args.no_stale)
    if approved - inventory.entries.keys():
        raise UnsafePath(f"Paths absent from inventory: {sorted(approved - inventory.entries.keys())!r}")
    classes = set(args.classes) if args.classes or approved else set(CLEANABLE)
    entries = inventory.candidates(classes=classes, paths=approved)
    for rel in sorted(approved):
        if not any(item.rel == rel or item.rel.startswith(rel + "/") for item in entries):
            print(f"Ineligible {rel!r}: {inventory.entries[rel].blocked or inventory.entries[rel].reason}")
    if not entries:
        print("No eligible paths.")
        return 0

    for item in entries:
        verb = "delete" if item.category == REGENERABLE else "quarantine"
        print(f"{'Approved to' if args.apply else 'Would'} {verb} {item.rel!r} ({size(item.allocated)})")
    if not args.apply:
        return 0

    quarantined = [item for item in entries if item.category == LEFTOVER]
    home, batch = None, None
    if quarantined:
        home = Guard(Path.home())
        batch = begin_batch(project, home, quarantined)
        print(f"Quarantine manifest: {batch}", flush=True)

    free_before = shutil.disk_usage(project.root).free
    freed_bytes = 0
    quarantined_bytes = 0
    failures = 0
    for item in entries:
        try:
            for entry in branch(item):
                if entry.duplicate_of:
                    keeper = inventory.entries[entry.duplicate_of]
                    if file_stamp((project.root / keeper.rel).lstat()) != file_stamp(keeper.stat):
                        raise UnsafePath(f"Newest duplicate changed: {keeper.rel}")
            if item.category == REGENERABLE:
                remove_regenerable(project, item)
                freed_bytes += item.allocated
            else:
                quarantine_entry(project, home, batch, item)
                quarantined_bytes += item.allocated
            print(f"Processed {item.rel!r}")
        except (OSError, UnsafePath) as exc:
            print(f"Skipped {item.rel!r}: {exc}", file=sys.stderr)
            failures += 1
    free_after = shutil.disk_usage(project.root).free
    print(
        f"Summary: freed now {size(freed_bytes)}, quarantined {size(quarantined_bytes)}, "
        f"disk free {size(free_before)} -> {size(free_after)}"
    )
    return bool(failures)


def project_arg(parser):
    parser.add_argument("--root", default=".", help="physical project directory (default: current directory)")


def usage():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("scan", "clean", "restore", "purge", "archive"):
        command = commands.add_parser(name)
        if name != "purge":
            project_arg(command)
        if name != "scan":
            command.add_argument("--apply", action="store_true", help="perform the previewed action")
            command.add_argument("--dry-run", action="store_true", help="preview only (default)")
        if name in {"scan", "clean"}:
            command.add_argument("--no-stale", action="store_true", help="skip the age-only reference heuristic")
        if name == "scan":
            command.add_argument("--include-agent-dirs", action="store_true", help="also read standard agent, cache, and tmp roots")
        if name == "clean":
            command.add_argument("--class", dest="classes", choices=CLEANABLE, action="append", default=[])
            command.add_argument("--path", action="append", default=[], help="approve an exact file or directory subtree")
        if name == "restore":
            command.add_argument("batch", help="YYYY-MM-DD/id from the quarantine manifest")
            command.add_argument("--path", action="append", default=[], help="restore an exact manifest entry")
        if name == "purge":
            command.add_argument("--days", type=int, default=7, help="minimum age in completed days (default: 7)")
        if name == "archive":
            command.add_argument("--path", action="append", required=True, help="valuable file or directory to copy")
            command.add_argument("--output", required=True, help="new .tar.zst path in an existing directory")
    return parser


def main(argv=None):
    parser = usage()
    args = parser.parse_args(argv)
    if getattr(args, "apply", False) and args.dry_run:
        parser.error("choose either --apply or --dry-run")
    try:
        if args.command == "purge":
            if args.days < 0:
                raise UnsafePath("--days must be nonnegative")
            return bool(purge_batches(Guard(Path.home()), args.days, apply=args.apply))
        project = Guard(args.root)
        if args.command == "scan":
            return scan(project, args)
        if args.command == "clean":
            return clean(project, args)
        if args.command == "restore":
            return bool(restore_batch(
                project, Guard(Path.home()), args.batch, selection(project.root, args.path), apply=args.apply
            ))
        archive_valuable(
            project, args.output, Inventory(project.root, stale=False),
            selection(project.root, args.path), apply=args.apply,
        )
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"disk-cleanup: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
