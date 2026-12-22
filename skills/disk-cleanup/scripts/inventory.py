"""Inventory, classification, and non-overlapping cleanup candidates."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import hashlib
import os
from pathlib import Path
import re
import stat

from safety import GitIndex, UnsafePath, file_stamp, git, keep_rules, kept, read_file

REGENERABLE = "REGENERABLE"
LEFTOVER = "AGENT_LEFTOVER"
VALUABLE = "VALUABLE"
UNKNOWN = "UNKNOWN"
CLASSES = (REGENERABLE, LEFTOVER, VALUABLE, UNKNOWN)
GENERATED_DIRS = {
    "build", "dist", "target", ".next", "out", "node_modules", ".venv", "venv",
    "__pycache__", "coverage", "htmlcov", "cache", "caches", ".cache",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".turbo", ".parcel-cache",
    "test-results", "playwright-report", "test-artifacts", "test_artifacts",
}
SCRATCH_DIRS = {"tmp", "temp", "scratch", ".tmp", ".scratch"}
DURABLE_DIRS = {
    "audit", "docs", "artifacts", "sessions", "archived_sessions", "transcripts",
    "traces", "final", "deliverables", ".git", ".disk-cleanup",
}
DURABLE_FILE = re.compile(
    r"(?:^|[_. -])(?:transcript|trace|final|report|deliverable)(?:s)?(?:[_. -]|$)", re.I
)
BACKUP_FILE = re.compile(
    r"\.(?:bak|orig|snapshot|dump)(?:\.\w+)*$|\.recovery|\.sql\.gz$|"
    r"[-_. ](?:copy|backup)[-_. \d(]|[-_. ](?:copy|backup)$|"
    r" \(\d+\)(?:\.[^.]+)*$|\.sqlite(?:3)?[-_.](?:copy|backup|bak|\d)", re.I
)
CONTEXT_ROT = re.compile(
    r"(?:^|[_. -])(?:old|stale|dead|experiment\w*|deprecated|obsolete|backup|recovery|copy)"
    r"(?:[_. -]|$)| \(\d+\)", re.I
)
REFERENCE_LIMIT = 2 * 1024 * 1024
LOG_MINIMUM = 50 * 1000**2


@dataclass
class Entry:
    rel: str
    stat: os.stat_result
    category: str
    reason: str
    git: str = "untracked"
    blocked: str = ""
    children: list = field(default_factory=list)
    allocated: int = 0
    duplicate_of: str = ""
    keeper: bool = False

    @property
    def directory(self):
        return stat.S_ISDIR(self.stat.st_mode)

    @property
    def regular(self):
        return stat.S_ISREG(self.stat.st_mode)


def classify(name, directory, inherited, age, size):
    lower = name.casefold()
    if inherited == VALUABLE or lower in DURABLE_DIRS or (
        DURABLE_FILE.search(name) and not (directory and lower in GENERATED_DIRS)
    ):
        return VALUABLE, "durable or agent-history path"
    if lower in {".disk-hygiene-keep", ".gitignore", "agents.md", "claude.md"}:
        return VALUABLE, "project guidance or cleanup rules"
    if (directory and lower in SCRATCH_DIRS) or BACKUP_FILE.search(name):
        return LEFTOVER, "scratch, snapshot, or backup pattern"
    if not directory and re.search(r"\.log(?:\.\d+)?$", lower) and (age or size >= LOG_MINIMUM):
        return LEFTOVER, "old or large log"
    if inherited == LEFTOVER:
        return LEFTOVER, "inside scratch or backup"
    if (directory and lower in GENERATED_DIRS) or inherited == REGENERABLE:
        return REGENERABLE, "known build, test, cache, or dependency output"
    return UNKNOWN, "no cleanup rule matched"


def digest(root, item):
    with read_file(root / item.rel) as stream:
        before = file_stamp(os.fstat(stream.fileno()))
        if before != file_stamp(item.stat):
            raise UnsafePath("file changed since inventory")
        value = hashlib.file_digest(stream, "sha256").hexdigest()
        if before != file_stamp(os.fstat(stream.fileno())):
            raise UnsafePath("file changed while hashing")
        return value


def worktree_metadata(index):
    if not index.root:
        return set(), []
    raw = os.fsdecode(git(index.root, "worktree", "list", "--porcelain", "-z"))
    registered, prunable = set(), []
    for block in raw.split("\x00\x00"):
        tokens = block.split("\x00")
        path = next((Path(token[9:]) for token in tokens if token.startswith("worktree ")), None)
        if path:
            registered.add(path)
            if any(token.startswith("prunable") for token in tokens):
                prunable.append(path)
    return registered, prunable


def dangling_worktree(path, registered):
    marker = path / ".git"
    if path in registered or not marker.is_file() or marker.is_symlink():
        return False
    with read_file(marker) as stream:
        line = os.fsdecode(stream.readline(4096)).rstrip()
    if not line.startswith("gitdir: "):
        return False
    target = path / line.removeprefix("gitdir: ")
    return "worktrees" in target.parts and not target.exists()


def agent_record(path):
    parts = set(path.parts)
    if ".claude" in parts and parts & {"projects", "debug", "file-history"}:
        return True
    if parts & {".claude", ".codex", ".cursor"}:
        return path.suffix == ".jsonl" or bool(parts & {"history.json", "auth.json", "memories", "memories_v2"})
    return False


class Inventory:
    def __init__(self, root, *, stale=True):
        self.root = root
        self.stale = stale
        self.cutoff = (datetime.now().astimezone() - timedelta(days=14)).timestamp()
        self.index = GitIndex(root)
        self.rules = keep_rules(root)
        self.registered, self.prunable = worktree_metadata(self.index)
        self.entries = {}
        self.warnings = []
        self.device = root.stat().st_dev
        self.inodes = set()
        inherited = classify(root.name, True, UNKNOWN, False, 0)[0]
        self.mixed_output = any(
            directory.name.casefold() in GENERATED_DIRS
            and (bool(self.index.paths) if directory == self.index.root else any(self.index.status(directory)))
            for directory in (root, *root.parents)
        )
        self.roots = self.walk(root, inherited, self.index, "")
        self.preserve_artifact_prompts()
        if stale:
            self.find_stale()
        self.find_duplicates()

    def preserve_artifact_prompts(self):
        for entry in self.entries.values():
            path = Path(entry.rel)
            if not entry.regular or "output" not in path.parts or not path.name.endswith("-prompt.md"):
                continue
            stem = entry.rel.removesuffix("-prompt.md")
            if any(stem + ext in self.entries for ext in (".png", ".jpg", ".jpeg", ".webp", ".svg", ".mp4", ".pdf")):
                entry.category, entry.reason = VALUABLE, "prompt provenance beside an output artifact"

    def walk(self, directory, inherited, index, blocked):
        try:
            with os.scandir(directory) as stream:
                children = sorted(stream, key=lambda child: child.name)
        except OSError as exc:
            self.warnings.append(f"{directory}: {exc}")
            if directory != self.root:
                self.entries[directory.relative_to(self.root).as_posix()].blocked = "unreadable directory"
            return []
        result = []
        for child in children:
            path = Path(child.path)
            rel = path.relative_to(self.root).as_posix()
            try:
                info = child.stat(follow_symlinks=False)
            except OSError as exc:
                self.warnings.append(f"{path}: {exc}")
                if directory != self.root:
                    self.entries[directory.relative_to(self.root).as_posix()].blocked = "incomplete directory inventory"
                continue
            directory_entry = stat.S_ISDIR(info.st_mode)
            tracked, contains = index.status(path)
            category, reason = classify(
                child.name, directory_entry, inherited, self.stale and info.st_mtime < self.cutoff, info.st_size
            )
            if agent_record(path):
                category, reason = VALUABLE, "agent history or state"
            entry = Entry(rel, info, category, reason, "tracked" if tracked else "mixed" if contains else "untracked")
            self.entries[rel] = entry
            result.append(entry)
            inode = (info.st_dev, info.st_ino)
            if inode not in self.inodes:
                entry.allocated = info.st_blocks * 512
                self.inodes.add(inode)

            stop = info.st_dev != self.device or (directory_entry and os.path.ismount(path))
            next_index = index
            restriction = blocked
            if stop:
                restriction = "mount point or different filesystem"
            elif stat.S_ISLNK(info.st_mode):
                restriction = "symlink"
            elif not directory_entry and not entry.regular:
                restriction = "special file"
            elif entry.regular and info.st_nlink > 1:
                restriction = "hard-linked file"
            elif directory_entry and child.name != ".git" and os.path.lexists(path / ".git"):
                restriction = "nested Git checkout"
                try:
                    if dangling_worktree(path, self.registered):
                        entry.category, entry.reason = LEFTOVER, "apparent orphaned worktree"
                        restriction = "unreadable worktree index, review with Git"
                    else:
                        next_index = GitIndex(path)
                        entry.git = "checkout"
                except (UnsafePath, OSError) as exc:
                    restriction = "unverifiable nested Git checkout"
                    self.warnings.append(f"{path}: {exc}")
            elif child.name == ".git":
                restriction = "Git metadata"
            elif kept(rel, self.rules):
                restriction = ".disk-hygiene-keep"
            if entry.git == "tracked":
                restriction = restriction or "Git tracked"
            entry.blocked = restriction
            if entry.directory and not stop:
                nested_context = VALUABLE if restriction == "Git metadata" else entry.category
                entry.children = self.walk(path, nested_context, next_index, restriction)
                entry.allocated += sum(item.allocated for item in entry.children)
        return result

    def find_stale(self):
        candidates = [
            item for item in self.entries.values()
            if item.regular and item.category == UNKNOWN and not item.blocked
            and item.stat.st_mtime < self.cutoff and item.stat.st_size > 0
            and not item.stat.st_mode & 0o111
            and not Path(item.rel).name.startswith(".")
        ]
        if not candidates:
            return
        names = {os.fsencode(Path(item.rel).name) for item in candidates}
        pattern = re.compile(b"(?=(" + b"|".join(
            re.escape(name) for name in sorted(names, key=lambda n: (-len(n), n))
        ) + b"))")
        references, text_files = set(), set()
        incomplete = False
        for item in self.entries.values():
            if not item.regular or item.category == REGENERABLE or ".git" in Path(item.rel).parts:
                continue
            if "Git checkout" in item.blocked:
                continue
            try:
                with read_file(self.root / item.rel) as stream:
                    before = file_stamp(os.fstat(stream.fileno()))
                    head = stream.read(8192)
                    if b"\x00" in head:
                        continue
                    if item.stat.st_size > REFERENCE_LIMIT:
                        incomplete = True
                        continue
                    content = head + stream.read(REFERENCE_LIMIT)
                    if before != file_stamp(item.stat) or before != file_stamp(os.fstat(stream.fileno())):
                        incomplete = True
                        continue
                content.decode("utf-8")
            except UnicodeDecodeError:
                continue
            except (OSError, UnsafePath):
                incomplete = True
                continue
            text_files.add(item.rel)
            name = os.fsencode(Path(item.rel).name)
            for match in pattern.finditer(content):
                if match[1] != name:
                    references.add(match[1])
                else:
                    references.add((name, item.rel))
        if incomplete or self.warnings:
            self.warnings.append("Skipped age-only classification because the local text reference search was incomplete.")
            return
        same_name_refs = defaultdict(set)
        for value in references:
            if isinstance(value, tuple):
                same_name_refs[value[0]].add(value[1])
        for item in candidates:
            name = os.fsencode(Path(item.rel).name)
            if item.rel in text_files and name not in references and not (same_name_refs[name] - {item.rel}):
                item.category, item.reason = LEFTOVER, "older than 14 days, no local text reference found"

    def find_duplicates(self):
        sizes = defaultdict(list)
        for item in self.entries.values():
            if (
                item.regular and item.stat.st_size > 0 and item.category != REGENERABLE
                and ".git" not in Path(item.rel).parts
                and "Git checkout" not in item.blocked and "worktree" not in item.blocked
            ):
                sizes[item.stat.st_size].append(item)
        for group in sizes.values():
            if len(group) < 2:
                continue
            hashes = defaultdict(list)
            for item in group:
                try:
                    hashes[digest(self.root, item)].append(item)
                except (OSError, UnsafePath) as exc:
                    item.blocked = item.blocked or "duplicate scan could not read file"
                    self.warnings.append(f"{item.rel}: {exc}")
            for copies in hashes.values():
                if len(copies) < 2 or len({(item.stat.st_dev, item.stat.st_ino) for item in copies}) < 2:
                    continue
                newest, *others = sorted(copies, key=lambda item: (-item.stat.st_mtime_ns, item.rel))
                newest.keeper = True
                for item in others:
                    item.duplicate_of = newest.rel
                    if item.category == UNKNOWN and item.stat.st_mode & 0o111:
                        item.blocked = item.blocked or "executable may depend on its path or name"
                    if item.category != VALUABLE and not item.blocked:
                        item.category, item.reason = LEFTOVER, "duplicate content (SHA-256)"

    def candidates(self, *, classes, paths=()):
        return plan(self.roots, classes, paths, mixed_root=self.mixed_output)


def branch(entry):
    yield entry
    for child in entry.children:
        yield from branch(child)


def plan(roots, classes, paths=(), *, mixed_root=False):
    actions = []

    def inspect(entry, inherited_path, mixed_output=False):
        mixed_output = mixed_output or (
            entry.directory and entry.git == "mixed" and entry.category == REGENERABLE
        )
        selected_path = inherited_path or entry.rel in paths
        eligible = not entry.blocked and not entry.keeper and entry.category in {REGENERABLE, LEFTOVER}
        selected_class = entry.category in classes and not mixed_output
        selected = eligible and (selected_path or selected_class)
        children = [inspect(child, selected_path, mixed_output) for child in entry.children]
        same_action = selected and all(ok and category == entry.category for ok, category, _ in children)
        if same_action:
            return True, entry.category, [entry]
        return False, entry.category, [item for _, _, items in children for item in items]

    for root in roots:
        _, _, items = inspect(root, False, mixed_root)
        actions.extend(items)
    return sorted(actions, key=lambda entry: (-entry.allocated, entry.rel))
