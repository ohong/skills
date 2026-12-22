"""Filesystem boundaries shared by report, cleanup, quarantine, and archive."""
import bisect
from contextlib import contextmanager
import fnmatch
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
import unicodedata


class UnsafePath(ValueError):
    pass


def project_root(value):
    path = Path(value).expanduser().absolute()
    actual = path.resolve(strict=True)
    if actual != path or not actual.is_dir():
        raise UnsafePath(f"Use the physical directory path: {actual}")
    return actual


def relative(value):
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or ".." in path.parts or "\x00" in str(path):
        raise UnsafePath(f"Expected a path inside the selected root: {value!r}")
    return path.as_posix()


def git(directory, *args, input=None, allowed=(0,)):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    result = subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-C", str(directory), *args],
        env=env, input=input, capture_output=True, check=False,
    )
    if result.returncode not in allowed:
        raise UnsafePath(f"Cannot verify Git in {directory}: {os.fsdecode(result.stderr).strip()}")
    return result.stdout


def nearest_git(path):
    for directory in (path, *path.parents):
        if os.path.lexists(directory / ".git"):
            return directory
    return None


class GitIndex:
    def __init__(self, root):
        self.root = nearest_git(root)
        raw = git(self.root, "ls-files", "--cached", "-z") if self.root else b""
        self.paths = sorted({git_name(name) for name in os.fsdecode(raw).split("\x00") if name})
        self.exact = set(self.paths)

    def status(self, path):
        if not self.root or not path.is_relative_to(self.root):
            return False, False
        name = git_name(path.relative_to(self.root).as_posix())
        direct = name in self.exact or any(
            parent.as_posix() in self.exact for parent in PurePosixPath(name).parents
        )
        prefix = name + "/"
        index = bisect.bisect_left(self.paths, prefix)
        children = index < len(self.paths) and self.paths[index].startswith(prefix)
        return direct, children


def git_name(name):
    return unicodedata.normalize("NFC", name).casefold()


def keep_rules(root):
    path = root / ".disk-hygiene-keep"
    try:
        info = path.lstat()
    except FileNotFoundError:
        return ()
    if not stat.S_ISREG(info.st_mode):
        raise UnsafePath(f"Keep rules must be a regular file: {path}")
    with read_file(path) as stream:
        lines = stream.read().decode("utf-8").splitlines()
    rules = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("!"):
            raise UnsafePath(f"Keep rules use additive globs only: {line!r}")
        relative(line.lstrip("/").rstrip("/"))
        rules.append(line)
    return tuple(rules)


def kept(rel, rules):
    parts = PurePosixPath(rel).parts
    for pattern in rules:
        anchored = pattern.startswith("/") or "/" in pattern.rstrip("/")
        pattern = pattern.strip("/")
        prefixes = ("/".join(parts[:index]) for index in range(1, len(parts) + 1))
        if anchored:
            patterns = (pattern, pattern[3:]) if pattern.startswith("**/") else (pattern,)
            if any(fnmatch.fnmatchcase(prefix, glob) for prefix in prefixes for glob in patterns):
                return True
        elif any(fnmatch.fnmatchcase(part, pattern) for part in parts):
            return True
    return False


DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


@contextmanager
def directory_fd(path):
    """Open each component from / without following a symbolic link."""
    fd = os.open("/", DIRECTORY_FLAGS)
    try:
        for part in path.parts[1:]:
            child = os.open(part, DIRECTORY_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@contextmanager
def read_file(path):
    with directory_fd(path.parent) as fd:
        file_fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(file_fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise UnsafePath(f"Expected a regular file: {path}")
            yield stream


def file_stamp(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


class Guard:
    def __init__(self, root):
        self.root = project_root(root)

    def verify(self, rel, *, tree=False):
        path = self.root / relative(rel)
        within = path.relative_to(self.root).as_posix()
        if any(part.casefold() == ".git" for part in path.parts) or path.name.casefold() == ".disk-hygiene-keep":
            raise UnsafePath(f"Protected control path: {path}")
        if kept(within, keep_rules(self.root)):
            raise UnsafePath(f"Matches .disk-hygiene-keep: {path}")
        index = GitIndex(path.parent)
        tracked, children = index.status(path)
        if tracked or (tree and children):
            raise UnsafePath(f"Git tracks this path or contents: {path}")
        if index.root and index.root.is_relative_to(self.root) and index.root != self.root:
            raise UnsafePath(f"Nested Git checkout: {index.root}")
        return path

    @contextmanager
    def at(self, rel, *, parents=False, tree=False):
        """Validate a mutation and pin its parent with symlink-safe descriptors."""
        path = self.verify(rel, tree=tree)
        with directory_fd(self.root) as root_fd:
            fd = os.dup(root_fd)
            try:
                cursor = self.root
                for part in path.relative_to(self.root).parts[:-1]:
                    cursor = cursor / part
                    try:
                        child = os.open(part, DIRECTORY_FLAGS, dir_fd=fd)
                    except FileNotFoundError:
                        if not parents:
                            raise
                        self.verify(cursor.relative_to(self.root), tree=True)
                        try:
                            os.mkdir(part, mode=0o700, dir_fd=fd)
                        except FileExistsError:
                            pass
                        child = os.open(part, DIRECTORY_FLAGS, dir_fd=fd)
                    os.close(fd)
                    fd = child
                try:
                    leaf = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    leaf = None
                if leaf is not None and (stat.S_ISLNK(leaf.st_mode) or os.path.ismount(path)):
                    raise UnsafePath(f"Symlink or mount point: {path}")
                yield fd, path.name, leaf
            finally:
                os.close(fd)


def write_new(guard, rel, operation):
    with guard.at(rel, parents=True, tree=True) as (fd, name, leaf):
        if leaf is not None:
            raise FileExistsError(str(guard.root / rel))
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(name, flags, 0o600, dir_fd=fd), "wb") as stream:
            identity = file_stamp(os.fstat(stream.fileno()))[:2]
            try:
                operation(stream)
                stream.flush()
                os.fsync(stream.fileno())
            except BaseException:
                try:
                    current = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    if file_stamp(current)[:2] == identity:
                        os.unlink(name, dir_fd=fd)
                except FileNotFoundError:
                    pass
                raise
