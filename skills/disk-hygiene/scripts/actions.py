"""Approved mutations. Dry runs never call these mutation functions."""
import ctypes
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tarfile
from uuid import uuid4

from inventory import VALUABLE, branch
from safety import Guard, UnsafePath, directory_fd, file_stamp, keep_rules, kept, read_file, relative, write_new

QUARANTINE = PurePosixPath(".disk-cleanup/quarantine")


def inspect_tree(parent_fd, name, device):
    """Return relative fingerprints for a tree using anchored file descriptors."""
    info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    if info.st_dev != device or stat.S_ISLNK(info.st_mode):
        raise UnsafePath(f"Mount point or symlink in {name!r}")
    records = {"": file_stamp(info)}
    if stat.S_ISDIR(info.st_mode):
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
        try:
            with os.scandir(fd) as listing:
                children = sorted(child.name for child in listing)
            for child in children:
                if child.casefold() in {".git", ".disk-hygiene-keep"}:
                    raise UnsafePath(f"Protected control path: {child!r}")
                for rel, fingerprint in inspect_tree(fd, child, device).items():
                    records[f"{child}/{rel}" if rel else child] = fingerprint
        finally:
            os.close(fd)
    elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise UnsafePath(f"Special or hard-linked file: {name!r}")
    return records


def records_for(entry):
    return {
        (item.rel.removeprefix(entry.rel + "/") if item.rel != entry.rel else ""): file_stamp(item.stat)
        for item in branch(entry)
    }


def validate_tree(guard, rel, fd, name, expected, *, moved=False):
    actual = inspect_tree(fd, name, os.fstat(fd).st_dev)
    rules = keep_rules(guard.root)
    for descendant in actual:
        within = f"{rel}/{descendant}" if descendant else str(rel)
        if kept(within, rules):
            raise UnsafePath(f"Matches .disk-hygiene-keep: {within}")
    # Rename can change ctime without replacing or modifying the payload.
    if moved:
        actual = {key: list(stamp[:-1]) for key, stamp in actual.items()}
    if actual != expected:
        raise UnsafePath(f"Contents changed since review: {rel}")
    return actual


def delete_tree(fd, name, records):
    children = {}
    for rel in records:
        if rel:
            parent, _, child = rel.rpartition("/")
            children.setdefault(parent, []).append(child)

    def delete(parent_fd, leaf, rel):
        expected = records[rel]
        observed = file_stamp(os.stat(leaf, dir_fd=parent_fd, follow_symlinks=False))
        if observed != expected:
            raise UnsafePath(f"Path changed before deletion: {rel or name}")
        if stat.S_ISDIR(expected[2]):
            child_fd = os.open(leaf, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
            try:
                if file_stamp(os.fstat(child_fd)) != expected:
                    raise UnsafePath(f"Directory changed before deletion: {rel or name}")
                for child in children.get(rel, ()):
                    delete(child_fd, child, f"{rel}/{child}" if rel else child)
                observed = file_stamp(os.stat(leaf, dir_fd=parent_fd, follow_symlinks=False))
                if observed[:3] != expected[:3]:
                    raise UnsafePath(f"Directory was replaced: {rel or name}")
                os.rmdir(leaf, dir_fd=parent_fd)
            finally:
                os.close(child_fd)
        else:
            os.unlink(leaf, dir_fd=parent_fd)

    delete(fd, name, "")


def rename_no_replace(src_fd, src_name, dst_fd, dst_name):
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        system_call, flag = "renameatx_np", 4  # RENAME_EXCL
    else:
        system_call, flag = "renameat2", 1  # RENAME_NOREPLACE
    try:
        rename = getattr(libc, system_call)
    except AttributeError as exc:
        raise UnsafePath("Atomic no-replace rename is unavailable") from exc
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    if rename(src_fd, os.fsencode(src_name), dst_fd, os.fsencode(dst_name), flag):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), dst_name)


def remove_regenerable(guard, entry):
    with guard.at(entry.rel, tree=True) as (fd, name, leaf):
        if leaf is None:
            raise UnsafePath(f"Path disappeared: {entry.rel}")
        records = validate_tree(guard, entry.rel, fd, name, records_for(entry))
        delete_tree(fd, name, records)


def move_path(source, src, destination, dst, expected, *, moved=False):
    with source.at(src, tree=True) as (src_fd, src_name, leaf):
        if leaf is None:
            raise UnsafePath(f"Source disappeared: {src}")
        validate_tree(source, src, src_fd, src_name, expected, moved=moved)
        with destination.at(dst, parents=True, tree=True) as (dst_fd, dst_name, existing):
            if existing is not None:
                raise UnsafePath(f"Destination exists: {destination.root / dst}")
            if leaf.st_dev != os.fstat(dst_fd).st_dev:
                raise UnsafePath("Quarantine uses atomic moves and must be on the same filesystem")
            rename_no_replace(src_fd, src_name, dst_fd, dst_name)


def begin_batch(project, home, entries):
    now = datetime.now().astimezone()
    batch = f"{now.date()}/{uuid4().hex}"
    document = {
        "version": 1,
        "root": str(project.root),
        "created": now.isoformat(),
        "items": [{
            "path": entry.rel,
            "class": entry.category,
            "reason": entry.reason,
            "allocated_bytes": entry.allocated,
            "records": {name: list(stamp[:-1]) for name, stamp in records_for(entry).items()},
        } for entry in entries],
    }
    write_new(
        home, QUARANTINE / batch / "manifest.json",
        lambda stream: stream.write((json.dumps(document, indent=2) + "\n").encode()),
    )
    return batch


def quarantine_entry(project, home, batch, entry):
    payload = QUARANTINE / batch / "files" / entry.rel
    move_path(project, entry.rel, home, payload, records_for(entry))


def batch_ref(value):
    matched = re.fullmatch(r"(\d{4}-\d{2}-\d{2})/[0-9a-f]{32}", value)
    if not matched:
        raise UnsafePath("Pass a quarantine batch ID in YYYY-MM-DD/id form")
    date.fromisoformat(matched[1])
    return QUARANTINE / value


def load_batch(home, batch):
    base = batch_ref(batch)
    with read_file(home.root / base / "manifest.json") as stream:
        manifest = json.load(stream)
    created = datetime.fromisoformat(manifest["created"])
    if manifest["version"] != 1 or created.tzinfo is None or created.date().isoformat() != str(batch).split("/")[0]:
        raise UnsafePath(f"Invalid manifest for {batch}")
    paths = set()
    for item in manifest["items"]:
        rel = relative(item["path"])
        if rel != item["path"] or rel in paths or "" not in item["records"]:
            raise UnsafePath(f"Invalid manifest entry in {batch}")
        paths.add(rel)
        for descendant in item["records"]:
            if descendant and relative(descendant) != descendant:
                raise UnsafePath(f"Invalid payload path in {batch}")
    if any(str(parent) in paths for path in paths for parent in PurePosixPath(path).parents):
        raise UnsafePath(f"Overlapping manifest entries in {batch}")
    return base, manifest, created


def restore_batch(project, home, batch, selected, *, apply):
    base, manifest, _ = load_batch(home, batch)
    if str(project.root) != manifest["root"]:
        raise UnsafePath(f"Run restore with the manifest's project root: {manifest['root']}")
    failures = 0
    paths = {item["path"] for item in manifest["items"]}
    if selected - paths:
        raise UnsafePath(f"No exact manifest entry for {sorted(selected - paths)!r}")
    for item in manifest["items"]:
        rel = item["path"]
        if selected and rel not in selected:
            continue
        payload = base / "files" / rel
        try:
            if not os.path.lexists(home.root / payload):
                print(f"No quarantined copy at {rel!r} (already restored or never moved)")
                continue
            if not apply:
                print(f"Would restore {rel!r} to {project.root}")
                continue
            move_path(home, payload, project, rel, item["records"], moved=True)
            print(f"Restored {rel!r}")
        except (OSError, UnsafePath) as exc:
            print(f"Skipped {rel!r}: {exc}")
            failures += 1
    return failures


def verify_purge(home, base, manifest, fd, name):
    actual = inspect_tree(fd, name, os.fstat(fd).st_dev)
    allowed = {"", "manifest.json", "files"}
    for item in manifest["items"]:
        payload = PurePosixPath("files") / item["path"]
        allowed.update(str(parent) for parent in payload.parents)
        if str(payload) not in actual:
            continue
        expected = {
            str(payload / descendant): stamp for descendant, stamp in item["records"].items()
        }
        found = {
            rel: list(stamp[:-1]) for rel, stamp in actual.items()
            if rel == str(payload) or rel.startswith(str(payload) + "/")
        }
        if expected != found:
            raise UnsafePath(f"Quarantined payload changed: {payload}")
        allowed.update(expected)
    if set(actual) - allowed:
        raise UnsafePath(f"Unrecognized files in quarantine batch: {base}")
    rules = keep_rules(home.root)
    if any(kept(str(base / child), rules) for child in actual):
        raise UnsafePath(f"Batch contains paths matched by .disk-hygiene-keep: {base}")
    return actual


def purge_batches(home, days, *, apply):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    directory = home.root / QUARANTINE
    if not directory.exists():
        print("No quarantine batches.")
        return 0
    failures = 0
    with directory_fd(directory) as fd, os.scandir(fd) as listing:
        date_dirs = sorted(directory / entry.name for entry in listing if entry.is_dir(follow_symlinks=False))
    for date_dir in date_dirs:
        if date_dir.is_symlink() or not date_dir.is_dir() or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_dir.name):
            continue
        for batch_dir in sorted(date_dir.iterdir()):
            if batch_dir.is_symlink() or not batch_dir.is_dir() or not re.fullmatch(r"[0-9a-f]{32}", batch_dir.name):
                continue
            batch = f"{date_dir.name}/{batch_dir.name}"
            try:
                base, manifest, created = load_batch(home, batch)
                if created >= cutoff:
                    continue
                with home.at(base, tree=True) as (fd, name, leaf):
                    if leaf is None:
                        raise UnsafePath("Batch disappeared")
                    records = verify_purge(home, base, manifest, fd, name)
                    if apply:
                        delete_tree(fd, name, records)
                print(f"{'Purged' if apply else 'Would purge'} {batch}")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                print(f"Skipped {batch}: {exc}")
                failures += 1
    return failures


def archive_valuable(project, output, inventory, selected, *, apply):
    output = Path(output).expanduser().absolute()
    if not str(output).endswith(".tar.zst"):
        raise UnsafePath("Archive destination must end in .tar.zst")
    dest = Guard(output.parent)
    paths = set()
    for rel in selected:
        item = inventory.entries.get(rel)
        if not item or item.category != VALUABLE:
            raise UnsafePath(f"Archive only accepts VALUABLE paths: {rel}")
        paths.update(
            entry.rel for entry in branch(item)
            if entry.category == VALUABLE and entry.regular
            and not set(Path(entry.rel).parts) & {".git", ".disk-cleanup"}
        )
    if not paths:
        raise UnsafePath("No regular valuable files selected")
    for rel in sorted(paths):
        print(f"{'Archiving' if apply else 'Would archive'} {rel!r}")
    if not apply:
        return
    if "zst" not in tarfile.TarFile.OPEN_METH:
        raise UnsafePath("tar.zst needs Python 3.14+ with the standard-library zstd module")

    def write_archive(stream):
        with tarfile.open(fileobj=stream, mode="w|zst") as tar:
            for rel in sorted(paths):
                with read_file(project.root / rel) as source:
                    info = os.fstat(source.fileno())
                    if file_stamp(info) != file_stamp(inventory.entries[rel].stat):
                        raise UnsafePath(f"Source changed since inventory: {rel}")
                    header = tarfile.TarInfo(rel)
                    header.size, header.mtime = info.st_size, info.st_mtime
                    header.mode = stat.S_IMODE(info.st_mode) & 0o777
                    tar.addfile(header, source)
                    if file_stamp(os.fstat(source.fileno())) != file_stamp(info):
                        raise UnsafePath(f"Source changed while archiving: {rel}")

    write_new(dest, output.name, write_archive)
