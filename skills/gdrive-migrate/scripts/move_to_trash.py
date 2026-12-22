#!/usr/bin/env python3
"""Move-to-Trash helper: refuses unverified migrations, defaults to --dry-run, never uses rm -rf."""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Set

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gdrive_migrate_lib import (  # noqa: E402
    append_jsonl_fsync,
    atomic_write_json,
    load_and_sanitize_jsonl,
)


def move_single_to_trash(src: Path) -> str:
    """Move a local file or folder to OS Trash reversibly (preserves macOS Put Back when possible)."""
    abs_src = str(src)
    if platform.system() == "Darwin":
        escaped = abs_src.replace("\\", "\\\\").replace('"', '\\"')
        script = f'tell application "Finder" to delete (POSIX file "{escaped}" as alias)'
        proc = subprocess.run(["osascript", "-e", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
        if proc.returncode == 0 and not src.exists():
            return "~/.Trash (via Finder)"
        if os.stat(abs_src).st_dev != os.stat(str(Path.home())).st_dev:
            raise RuntimeError(
                f"Refusing cross-device move of {abs_src} into ~/.Trash (would copy external volume onto internal disk). "
                "Use Disk Utility -> Erase to wipe an external volume cleanly."
            )
        trash_dir = Path.home() / ".Trash"
        trash_dir.mkdir(parents=True, exist_ok=True)
        dest = trash_dir / src.name
        if dest.exists() or dest.is_symlink():
            dest = trash_dir / f"{src.stem}-{int(time.time())}{src.suffix}"
        shutil.move(abs_src, str(dest))
        return str(dest)

    # FreeDesktop Trash spec (Linux)
    trash_files = Path.home() / ".local" / "share" / "Trash" / "files"
    trash_files.mkdir(parents=True, exist_ok=True)
    dest = trash_files / src.name
    if dest.exists() or dest.is_symlink():
        dest = trash_files / f"{src.stem}-{int(time.time())}{src.suffix}"
    shutil.move(abs_src, str(dest))
    return str(dest)


def collect_verified_paths(state_dir: Path) -> Set[str]:
    ledger = load_and_sanitize_jsonl(state_dir / "ledger.jsonl")
    verified: Set[str] = set()
    for r in ledger:
        if r.get("status") in ("uploaded", "adopted_existing"):
            lp = r.get("local_path")
            if lp and not lp.startswith("/tmp/"):
                verified.add(os.path.realpath(lp))
            for sp in r.get("source_paths", []):
                verified.add(os.path.realpath(sp))
    plan_file = state_dir / "plan.json"
    if plan_file.is_file():
        plan = json.loads(plan_file.read_text())
        for tp in plan.get("trashable_verified_paths", []):
            verified.add(os.path.realpath(tp))
    return verified


def main():
    parser = argparse.ArgumentParser(description="Safely move verified migrated local files to OS Trash.")
    parser.add_argument("state_dir", type=Path, help="Path to ~/.local/state/gdrive-migrate/<migration_id>")
    parser.add_argument("--path", action="append", default=[], help="Specific verified local path(s) to move to Trash")
    parser.add_argument("--execute", action="store_true", help="Actually move files to Trash (default is --dry-run)")
    args = parser.parse_args()

    sdir = args.state_dir.expanduser().resolve()
    ver_file = sdir / "verification.json"
    if not ver_file.is_file():
        raise SystemExit("REFUSED: verification.json not found. Run verify_migration.py first.")
    ver = json.loads(ver_file.read_text())
    if not ver.get("all_passed"):
        raise SystemExit("REFUSED: Verification did not pass (all_passed != true). Resolve issues first.")

    verified_set = collect_verified_paths(sdir)
    requested: List[Path] = [Path(os.path.realpath(os.path.expanduser(p))) for p in args.path]
    if not requested:
        plan_file = sdir / "plan.json"
        if plan_file.is_file():
            requested = [Path(os.path.realpath(p)) for p in json.loads(plan_file.read_text()).get("trashable_verified_paths", [])]
    if not requested:
        raise SystemExit("No paths specified and no trashable_verified_paths in plan.json.")

    unverified = [str(p) for p in requested if str(p) not in verified_set]
    if unverified:
        raise SystemExit("REFUSED: The following paths are NOT in the verified set:\n" + "\n".join(unverified))

    trash_log = sdir / "trash_log.jsonl"
    moved = []
    skipped_absent = []
    for p in requested:
        if not p.exists() and not p.is_symlink():
            skipped_absent.append(str(p))
            continue
        if not args.execute:
            print(f"[DRY-RUN] TRASH: {p}")
            continue
        dest = move_single_to_trash(p)
        rec = {"src": str(p), "trash_dest": dest, "status": "trashed"}
        append_jsonl_fsync(trash_log, rec)
        moved.append(rec)
        print(f"TRASHED: {p} -> {dest}")

    if args.execute:
        state_file = sdir / "state.json"
        if state_file.is_file():
            state = json.loads(state_file.read_text())
            state["phase"] = "completed"
            state["completed_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            atomic_write_json(state_file, state)
        print(f"\nMoved {len(moved)} verified path(s) to Trash ({len(skipped_absent)} already absent).")
    else:
        print(f"\nDry run complete: {len(requested) - len(skipped_absent)} path(s) verified and eligible. Re-run with --execute after user confirmation.")


if __name__ == "__main__":
    main()
