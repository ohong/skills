#!/usr/bin/env python3
"""Fast pruned read-only inventory scanner with SF_DATALESS guard, TCC probe, context-aware dev pruning, and git audit."""
import argparse
import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Set

SF_DATALESS = 0x40000000

ALWAYS_SKIP_DIRS = {
    ".Trash",
    ".Trashes",
    ".TemporaryItems",
    ".Spotlight-V100",
    ".fseventsd",
    ".DocumentRevisions-V100",
    "Caches",
    "Code Cache",
    "GPUCache",
    "Service Worker",
    "CachedData",
    "CachedExtensionVSIXs",
    "blob_storage",
    ".%cb_defense",
}

ALWAYS_SKIP_FILES = {".DS_Store", ".localized", "Icon\r"}

FAST_PROFILE_SKIP_HOME_DIRS = {
    "Library",
    "Applications",
    ".Trash",
    ".cursor",
    ".vscode",
    ".windsurf",
    ".lmstudio",
    ".claude",
    ".antigravity",
    ".gemini",
    ".t3",
    ".ollama",
    ".npm",
    ".nvm",
    ".pnpm-store",
    ".yarn",
    ".bun",
    ".cargo",
    ".rustup",
    ".elan",
    ".gradle",
    ".m2",
    ".cocoapods",
    ".pyenv",
    ".rbenv",
    ".rvm",
    ".conda",
    ".cache",
    ".docker",
    ".agents",
    "mac_migration",
}

FAST_PROFILE_SKIP_BUNDLES = {
    "Photos Library.photoslibrary",
    "Standup Comedy",
}

MANIFEST_FILES = {
    "package.json",
    "Cargo.toml",
    "pyproject.toml",
    "requirements.txt",
    "setup.py",
    "pom.xml",
    "build.gradle",
    "pubspec.yaml",
    "Podfile",
    "Makefile",
    "CMakeLists.txt",
    "go.mod",
    "Gemfile",
    ".git",
}

CONTEXT_DEV_PRUNE_DIRS = {
    "node_modules",
    ".venv",
    "venv",
    "env",
    "VenvDjango",
    "__pycache__",
    "build",
    "dist",
    "target",
    ".next",
    ".nuxt",
    ".dart_tool",
    "Pods",
    "DerivedData",
    ".tox",
    ".pytest_cache",
    ".mypy_cache",
    ".parcel-cache",
    "bower_components",
}

SENSITIVE_DIR_NAMES = {".ssh", ".gnupg", ".gnupg_pre_2.1", ".aws", ".kube", "Keychains", "exodus.wallet", "1Password", "Ledger Live"}
SENSITIVE_FILE_PATTERNS = (
    ".netrc",
    "id_rsa",
    "id_ed25519",
    ".env",
    "1Password Emergency Kit",
    "Passport",
    ".binarycookies",
    "Login Data",
    "Web Data",
    ".zsh_history",
    ".bash_history",
)


def is_icloud_placeholder(name: str) -> bool:
    return name.startswith(".") and name.endswith(".icloud")


def is_sensitive_path(epath: str, name: str) -> bool:
    if any(pat in name for pat in SENSITIVE_FILE_PATTERNS):
        return True
    if name.endswith((".pem", ".p12", ".pfx", ".kdbx")):
        return True
    if name.endswith(".key"):
        # Distinguish Apple Keynote (.key = ZIP archive or directory bundle) from private crypto keys
        try:
            st = os.lstat(epath)
            if stat.S_ISDIR(st.st_mode):
                return False
            with open(epath, "rb") as f:
                head = f.read(64)
            if head.startswith(b"PK\x03\x04"):
                return False
            return (b"PRIVATE KEY" in head) or (b"-----BEGIN" in head)
        except OSError:
            return True
    if epath.endswith("/.config/op/config"):
        return True
    return False


def inspect_time_machine_root(tm_path: str) -> List[dict]:
    """Metadata-only summary of Backups.backupdb machines/snapshots without walking HFS+ hard links."""
    machines = []
    try:
        entries = sorted(os.scandir(tm_path), key=lambda e: e.name)
    except OSError as e:
        return [{"path": tm_path, "error": str(e)}]
    for entry in entries:
        if entry.name.startswith(".") or not entry.is_dir(follow_symlinks=False):
            continue
        snaps, in_progress, latest_target = [], [], None
        try:
            for sub in sorted(os.scandir(entry.path), key=lambda e: e.name):
                if sub.name == "Latest" and sub.is_symlink():
                    try:
                        latest_target = os.readlink(sub.path)
                    except OSError:
                        pass
                elif sub.name.endswith(".inProgress"):
                    in_progress.append(sub.name)
                elif not sub.name.startswith(".") and sub.is_dir(follow_symlinks=False):
                    snaps.append(sub.name)
        except OSError as e:
            machines.append({"machine": entry.name, "path": entry.path, "error": str(e)})
            continue
        machines.append({
            "machine": entry.name,
            "path": entry.path,
            "snapshot_count": len(snaps),
            "oldest": snaps[0] if snaps else None,
            "latest": latest_target or (snaps[-1] if snaps else None),
            "in_progress": in_progress,
        })
    return machines


def check_tcc(home: Path) -> Dict[str, str]:
    results = {}
    for rel in ("Library/Messages", "Library/Mail", "Library/Safari", "Library/Containers"):
        p = home / rel
        if not p.exists():
            results[rel] = "absent"
            continue
        try:
            os.listdir(p)
            results[rel] = "ok"
        except PermissionError:
            results[rel] = "EPERM_NEEDS_FULL_DISK_ACCESS"
        except OSError as e:
            results[rel] = f"error:{e.errno}"
    return results


def audit_git_repo(repo_dir: str) -> dict:
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    base = ["git", "-C", repo_dir, "-c", "safe.directory=*", "--no-optional-locks"]

    def run(args: List[str]) -> str:
        p = subprocess.run(base + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, timeout=30)
        return p.stdout.strip() if p.returncode == 0 else ""

    remotes = run(["remote", "-v"])
    status = run(["status", "--porcelain"])
    ignored = run(["status", "--ignored", "--porcelain"])
    stashes = run(["stash", "list"])
    branches = run(["for-each-ref", "--format=%(refname:short) %(upstream:short) %(upstream:track)", "refs/heads"])
    ignored_interesting = [
        l[3:] for l in ignored.splitlines()
        if l.startswith("!! ") and any(tok in l.lower() for tok in (".env", ".sqlite", ".db", "secret", "key", ".csv", ".parquet", ".pt", ".onnx"))
    ]
    return {
        "path": repo_dir,
        "has_remote": bool(remotes),
        "remotes": list(dict.fromkeys(line.split()[1] for line in remotes.splitlines() if len(line.split()) >= 2)),
        "dirty_count": len([l for l in status.splitlines() if l.strip()]),
        "stash_count": len([l for l in stashes.splitlines() if l.strip()]),
        "branches": [b for b in branches.splitlines() if b.strip()],
        "interesting_ignored": ignored_interesting[:25],
    }


def scan_tree(root: str, active_exclude: Set[str], fast_profile: bool = False) -> dict:
    root = os.path.realpath(os.path.expanduser(root))
    is_home_root = root == os.path.realpath(str(Path.home()))
    summary = {
        "root": root,
        "fast_profile": fast_profile,
        "total_files": 0,
        "total_bytes": 0,
        "total_disk_bytes": 0,
        "upload_est_bytes": 0,
        "dataless_files": 0,
        "dataless_bytes": 0,
        "symlinks": 0,
        "pruned_dev_dirs": 0,
        "skipped_fast_profile": [],
        "errors": [],
        "sensitive_flags": [],
        "git_repos": [],
        "time_machine_backups": [],
        "top_level": {},
        "large_files": [],
    }

    def scan_dir(path: str, top_key: str, in_project: bool) -> None:
        if path in active_exclude:
            return
        try:
            entries = list(os.scandir(path))
        except OSError as e:
            summary["errors"].append({"path": path, "error": str(e)})
            return

        names = {e.name for e in entries}
        here_is_project = in_project or bool(names & MANIFEST_FILES)
        if ".git" in names:
            summary["git_repos"].append(audit_git_repo(path))

        bucket = summary["top_level"].setdefault(
            top_key, {"files": 0, "bytes": 0, "disk_bytes": 0, "upload_est_bytes": 0, "dataless": 0, "dirs": 0}
        )
        for entry in entries:
            name = entry.name
            epath = entry.path
            if epath in active_exclude:
                continue
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError as e:
                summary["errors"].append({"path": epath, "error": str(e)})
                continue

            if stat.S_ISLNK(st.st_mode):
                summary["symlinks"] += 1
                continue
            if stat.S_ISSOCK(st.st_mode) or stat.S_ISFIFO(st.st_mode):
                continue

            if stat.S_ISDIR(st.st_mode):
                if name in ALWAYS_SKIP_DIRS:
                    continue
                if fast_profile and name in FAST_PROFILE_SKIP_BUNDLES:
                    summary["skipped_fast_profile"].append(epath)
                    continue
                if name in SENSITIVE_DIR_NAMES:
                    summary["sensitive_flags"].append(epath)
                    if fast_profile:
                        continue
                if here_is_project and name in CONTEXT_DEV_PRUNE_DIRS:
                    summary["pruned_dev_dirs"] += 1
                    continue
                if name == ".git":
                    continue  # Audited above; do not inflate normal file counts
                bucket["dirs"] += 1
                scan_dir(epath, top_key, here_is_project)
            else:
                if name in ALWAYS_SKIP_FILES or name.startswith("~$"):
                    continue
                if is_sensitive_path(epath, name):
                    summary["sensitive_flags"].append(epath)
                    if fast_profile:
                        continue
                if (getattr(st, "st_flags", 0) & SF_DATALESS) or is_icloud_placeholder(name):
                    summary["dataless_files"] += 1
                    summary["dataless_bytes"] += st.st_size
                    bucket["dataless"] += 1
                    continue
                disk_b = getattr(st, "st_blocks", 0) * 512
                est_b = min(st.st_size, disk_b) if disk_b > 0 else st.st_size
                summary["total_files"] += 1
                summary["total_bytes"] += st.st_size
                summary["total_disk_bytes"] += disk_b
                summary["upload_est_bytes"] += est_b
                bucket["files"] += 1
                bucket["bytes"] += st.st_size
                bucket["disk_bytes"] += disk_b
                bucket["upload_est_bytes"] += est_b
                if est_b >= 100 * 1024 * 1024:
                    summary["large_files"].append({"path": epath, "bytes": st.st_size, "disk_bytes": disk_b})

    try:
        top_entries = sorted(os.scandir(root), key=lambda e: e.name)
    except PermissionError as e:
        hint = "EPERM_NEEDS_REMOVABLE_VOLUMES_OR_FULL_DISK_ACCESS" if root.startswith("/Volumes/") else "EPERM_NEEDS_FULL_DISK_ACCESS"
        summary["errors"].append({"path": root, "error": f"{hint}: {e}"})
        return summary
    except OSError as e:
        summary["errors"].append({"path": root, "error": str(e)})
        return summary

    root_names = {e.name for e in top_entries}
    root_is_project = bool(root_names & MANIFEST_FILES)
    if ".git" in root_names:
        summary["git_repos"].append(audit_git_repo(root))

    for entry in top_entries:
        name = entry.name
        if entry.path in active_exclude:
            continue
        try:
            st = entry.stat(follow_symlinks=False)
        except OSError as e:
            summary["errors"].append({"path": entry.path, "error": str(e)})
            continue
        if stat.S_ISLNK(st.st_mode):
            summary["symlinks"] += 1
            continue
        if stat.S_ISDIR(st.st_mode):
            if name in ALWAYS_SKIP_DIRS or name == ".git":
                continue
            if name == "Backups.backupdb":
                summary["time_machine_backups"].extend(inspect_time_machine_root(entry.path))
                continue
            if fast_profile and is_home_root and (name in FAST_PROFILE_SKIP_HOME_DIRS or (name.startswith(".") and name not in (".config",))):
                summary["skipped_fast_profile"].append(entry.path)
                continue
            if fast_profile and name in FAST_PROFILE_SKIP_BUNDLES:
                summary["skipped_fast_profile"].append(entry.path)
                continue
            if root_is_project and name in CONTEXT_DEV_PRUNE_DIRS:
                summary["pruned_dev_dirs"] += 1
                continue
            if name in SENSITIVE_DIR_NAMES:
                summary["sensitive_flags"].append(entry.path)
                if fast_profile:
                    continue
            scan_dir(entry.path, name, root_is_project)
        else:
            if name in ALWAYS_SKIP_FILES or name.startswith("~$"):
                continue
            if is_sensitive_path(entry.path, name):
                summary["sensitive_flags"].append(entry.path)
                if fast_profile:
                    continue
            bucket = summary["top_level"].setdefault(
                "(root_files)", {"files": 0, "bytes": 0, "disk_bytes": 0, "upload_est_bytes": 0, "dataless": 0, "dirs": 0}
            )
            if (getattr(st, "st_flags", 0) & SF_DATALESS) or is_icloud_placeholder(name):
                summary["dataless_files"] += 1
                summary["dataless_bytes"] += st.st_size
                bucket["dataless"] += 1
                continue
            disk_b = getattr(st, "st_blocks", 0) * 512
            est_b = min(st.st_size, disk_b) if disk_b > 0 else st.st_size
            summary["total_files"] += 1
            summary["total_bytes"] += st.st_size
            summary["total_disk_bytes"] += disk_b
            summary["upload_est_bytes"] += est_b
            bucket["files"] += 1
            bucket["bytes"] += st.st_size
            bucket["disk_bytes"] += disk_b
            bucket["upload_est_bytes"] += est_b
            if est_b >= 100 * 1024 * 1024:
                summary["large_files"].append({"path": entry.path, "bytes": st.st_size, "disk_bytes": disk_b})

    summary["large_files"].sort(key=lambda x: x["bytes"], reverse=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description="Fast read-only pruned source inventory for gdrive-migrate.")
    parser.add_argument("source", help="Directory or volume to scan")
    parser.add_argument("--out", help="Write JSON output to file")
    parser.add_argument("--tcc-probe", action="store_true", help="Probe macOS Full Disk Access on ~/Library")
    parser.add_argument("--fast-profile", action="store_true", help="Apply saved default skips (Library/app data, Trash, Photos Library, sensitive files)")
    parser.add_argument("--exclude", action="append", default=[], help="Absolute path(s) to exclude")
    args = parser.parse_args()

    excludes = {os.path.realpath(os.path.expanduser(p)) for p in args.exclude}
    excludes.add(os.path.realpath(str(Path.home() / ".local" / "state" / "gdrive-migrate")))
    report = scan_tree(args.source, excludes, fast_profile=args.fast_profile)
    if args.tcc_probe:
        report["tcc_probe"] = check_tcc(Path.home())

    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
