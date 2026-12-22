#!/usr/bin/env python3
"""Core crash-safe library for gdrive-migrate: atomic state, fcntl rate-limit & /tmp budget pools, resumable DriveUploader."""
import argparse
import concurrent.futures
import contextlib
import fcntl
import hashlib
import json
import os
import random
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tarfile
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote
from typing import Callable, Dict, List, Optional, Tuple

SF_DATALESS = 0x40000000  # macOS APFS cloud-evicted placeholder flag
STATE_BASE = Path.home() / ".local" / "state" / "gdrive-migrate"
DEFAULT_MAX_GDRIVE_SLOTS = 6
HEAVY_ARCHIVE_BYTES = 2 * 1024 * 1024 * 1024  # 2 GiB
MAX_HEAVY_ARCHIVES = 2
MIN_TMP_HEADROOM_BYTES = 45 * 1024 * 1024 * 1024  # 45 GiB (capped for smaller disks)

DEFAULT_SKIP_NAMES = {
    ".DS_Store",
    ".localized",
    "Icon\r",
    ".%cb_defense",
}

ID_PATTERNS = [
    re.compile(r"\(ID:\s*([A-Za-z0-9_-]{10,})\)"),
    re.compile(r"\bID:\s*([A-Za-z0-9_-]{10,})"),
]


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def compute_migration_id(source_root: str, label: str = "") -> str:
    canon = os.path.realpath(os.path.expanduser(source_root))
    base = re.sub(r"[^a-zA-Z0-9._-]+", "-", os.path.basename(canon.rstrip("/")) or "root").strip("-").lower()
    digest = hashlib.sha256(f"{canon}|{label}".encode("utf-8")).hexdigest()[:8]
    return f"{base[:32]}-{digest}"


def is_dataless(st: os.stat_result) -> bool:
    return bool(getattr(st, "st_flags", 0) & SF_DATALESS)


def atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.tmp.{os.getpid()}.{threading.get_ident()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def append_jsonl_fsync(path: Path, record: dict, lock: Optional[threading.Lock] = None) -> None:
    record = dict(record)
    record.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    line = json.dumps(record, ensure_ascii=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    ctx = lock if lock is not None else contextlib.nullcontext()
    with ctx:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())


def load_and_sanitize_jsonl(path: Path) -> List[dict]:
    """Read append-only JSONL, truncating any incomplete trailing line left by a power cut."""
    if not path.is_file():
        return []
    records: List[dict] = []
    dirty = False
    raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for idx, line in enumerate(raw_lines):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            if idx == len(raw_lines) - 1:
                dirty = True
            else:
                dirty = True
    if dirty:
        tmp = path.parent / f".{path.name}.repair.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    return records


def file_hash(path: str, algorithm: str = "md5", chunk_size: int = 4 * 1024 * 1024) -> str:
    h = hashlib.new(algorithm)
    with open(path, "rb") as f:
        for buf in iter(lambda: f.read(chunk_size), b""):
            h.update(buf)
    return h.hexdigest()


def file_md5(path: str) -> str:
    return file_hash(path, "md5")


def snapshot_sqlite_ro(src_db: str, dst_db: str) -> None:
    """Snapshot a live SQLite DB with the backup API and check the copy's integrity."""
    os.makedirs(os.path.dirname(dst_db), exist_ok=True)
    src = sqlite3.connect(f"file:{quote(src_db)}?mode=ro", uri=True, timeout=60)
    try:
        dst = sqlite3.connect(dst_db)
        try:
            src.backup(dst)
            result = dst.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            dst.close()
    finally:
        src.close()
    if result != "ok":
        raise RuntimeError(f"integrity_check failed for snapshot of {src_db}: {result}")


class _HashingReader:
    """Stream-computes a digest in a single source read pass while tarfile reads the file."""

    def __init__(self, fobj, algorithm: str = "sha256"):
        self._f = fobj
        self.hasher = hashlib.new(algorithm)
        self.bytes_read = 0

    def read(self, n: int = -1) -> bytes:
        buf = self._f.read(n)
        if buf:
            self.hasher.update(buf)
            self.bytes_read += len(buf)
        return buf


def build_tar(
    root: str,
    rel_paths: List[str],
    dst: str,
    gzip: bool = True,
    compresslevel: int = 1,
    verify_hashes: bool = False,
) -> List[dict]:
    """Archive exactly rel_paths (relative to root) in a single source read pass and verify on local staging.

    Symlinks are stored as links; dataless/.icloud placeholders, sockets, FIFOs and devices raise.
    Use compresslevel=0 for already-compressed media (photos/videos/audio) and compresslevel=1 for docs/code.
    Returns one row per member: path, type, size, and sha256 for regular files.
    """
    rows = []
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open_kwargs = {"format": tarfile.PAX_FORMAT, "dereference": False}
    if gzip:
        open_kwargs["compresslevel"] = compresslevel
    with tarfile.open(dst, "w:gz" if gzip else "w", **open_kwargs) as tar:
        for rel in rel_paths:
            full = os.path.join(root, rel)
            base = os.path.basename(full)
            if base.startswith(".") and base.endswith(".icloud"):
                raise RuntimeError(f"refusing to read iCloud placeholder: {full}")
            st = os.lstat(full)
            if is_dataless(st):
                raise RuntimeError(f"refusing to read cloud-only placeholder: {full}")
            if stat.S_ISLNK(st.st_mode):
                ti = tar.gettarinfo(full, arcname=rel)
                tar.addfile(ti)
                rows.append({"path": rel, "type": "symlink", "target": os.readlink(full)})
            elif stat.S_ISDIR(st.st_mode):
                ti = tar.gettarinfo(full, arcname=rel)
                tar.addfile(ti)
                rows.append({"path": rel, "type": "dir"})
            elif stat.S_ISREG(st.st_mode):
                ti = tar.gettarinfo(full, arcname=rel)
                with open(full, "rb") as raw_f:
                    hr = _HashingReader(raw_f, "sha256")
                    tar.addfile(ti, fileobj=hr)
                if hr.bytes_read != st.st_size:
                    raise RuntimeError(f"{dst}: {rel} changed size while archiving ({hr.bytes_read} != {st.st_size})")
                rows.append({"path": rel, "type": "file", "size": hr.bytes_read, "sha256": hr.hasher.hexdigest()})
            else:
                raise RuntimeError(f"unsupported file type: {full}")
    with tarfile.open(dst) as tar:
        members = {m.name: m for m in tar.getmembers()}
        for row in rows:
            member = members.pop(row["path"], None)
            if member is None:
                raise RuntimeError(f"{dst}: missing member {row['path']}")
            if row["type"] == "file":
                if member.size != row["size"]:
                    raise RuntimeError(f"{dst}: {row['path']} size mismatch ({member.size} != {row['size']})")
                if verify_hashes:
                    digest = hashlib.sha256()
                    with tar.extractfile(member) as f:
                        for buf in iter(lambda: f.read(4 * 1024 * 1024), b""):
                            digest.update(buf)
                    if digest.hexdigest() != row["sha256"]:
                        raise RuntimeError(f"{dst}: {row['path']} changed while it was archived")
        if members:
            raise RuntimeError(f"{dst}: unexpected members {sorted(members)[:5]}")
    return rows


@contextlib.contextmanager
def acquire_gdrive_slot(state_dir: Path, max_slots: int = DEFAULT_MAX_GDRIVE_SLOTS):
    """Cross-process fcntl.flock slot pool capping simultaneous gdrive CLI calls globally."""
    slots_dir = state_dir / "slots"
    slots_dir.mkdir(parents=True, exist_ok=True)
    order = list(range(max_slots))
    while True:
        random.shuffle(order)
        for i in order:
            slot_path = slots_dir / f"slot-{i}.lock"
            fp = open(slot_path, "a+")
            try:
                fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                fp.close()
                continue
            try:
                yield i
            finally:
                try:
                    fcntl.flock(fp.fileno(), fcntl.LOCK_UN)
                finally:
                    fp.close()
            return
        time.sleep(random.uniform(0.15, 0.45))


@contextlib.contextmanager
def reserve_tmp_budget(
    state_dir: Path,
    est_bytes: int,
    label: str,
    tmp_root: str = "/tmp",
    max_heavy: Optional[int] = None,
):
    """Cross-process fcntl.flock /tmp reservation ledger preventing TOCTOU SSD exhaustion."""
    lock_path = state_dir / "tmp_budget.lock"
    ledger_path = state_dir / "tmp_budget.json"
    state_dir.mkdir(parents=True, exist_ok=True)
    res_id = f"{os.getpid()}-{threading.get_ident()}-{time.time_ns()}"
    is_heavy = est_bytes >= HEAVY_ARCHIVE_BYTES

    while True:
        with open(lock_path, "a+") as lfp:
            fcntl.flock(lfp.fileno(), fcntl.LOCK_EX)
            try:
                data = json.loads(ledger_path.read_text()) if ledger_path.is_file() else {"reservations": {}}
            except Exception:
                data = {"reservations": {}}
            reservations = data.get("reservations", {})
            # Prune reservations belonging to dead PIDs (crash recovery)
            alive = {}
            for k, v in reservations.items():
                pid = v.get("pid")
                if pid:
                    try:
                        os.kill(pid, 0)
                        alive[k] = v
                    except OSError:
                        pass
            reservations = alive
            usage = shutil.disk_usage(tmp_root)
            min_headroom = min(MIN_TMP_HEADROOM_BYTES, max(10 * 1024**3, int(usage.total * 0.20)))
            active_bytes = sum(v.get("bytes", 0) for v in reservations.values())
            active_heavy = sum(1 for v in reservations.values() if v.get("heavy"))
            # Scale concurrent heavy archives up to 4 when /tmp has >=100 GiB free so fast uplinks aren't throttled
            effective_max_heavy = max_heavy if max_heavy is not None else (4 if usage.free >= 100 * 1024**3 else MAX_HEAVY_ARCHIVES)
            can_fit = (usage.free - active_bytes - est_bytes) >= min_headroom
            heavy_ok = (not is_heavy) or (active_heavy < effective_max_heavy)
            if can_fit and heavy_ok:
                reservations[res_id] = {
                    "pid": os.getpid(),
                    "bytes": est_bytes,
                    "heavy": is_heavy,
                    "label": label,
                    "ts": time.time(),
                }
                atomic_write_json(ledger_path, {"reservations": reservations})
                break
        time.sleep(random.uniform(2.0, 5.0))

    try:
        yield res_id
    finally:
        with open(lock_path, "a+") as lfp:
            fcntl.flock(lfp.fileno(), fcntl.LOCK_EX)
            try:
                data = json.loads(ledger_path.read_text()) if ledger_path.is_file() else {"reservations": {}}
            except Exception:
                data = {"reservations": {}}
            data.get("reservations", {}).pop(res_id, None)
            atomic_write_json(ledger_path, data)


def parse_drive_id(output: str) -> Optional[str]:
    text = output.strip()
    if not text:
        return None
    if text.startswith("{"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict) and obj.get("id"):
                return str(obj["id"])
        except Exception:
            pass
    for pat in ID_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group(1)
    return None


def run_gdrive_retry(
    args: List[str],
    state_dir: Path,
    max_retries: int = 12,
    timeout: int = 7200,
    max_slots: int = DEFAULT_MAX_GDRIVE_SLOTS,
) -> Tuple[int, str, str]:
    cmd = ["gdrive"] + args
    last_rc, last_out, last_err = 1, "", ""
    for attempt in range(max_retries):
        with acquire_gdrive_slot(state_dir, max_slots=max_slots):
            try:
                proc = subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=timeout,
                )
                last_rc, last_out, last_err = proc.returncode, proc.stdout, proc.stderr
                if proc.returncode == 0:
                    return 0, proc.stdout, proc.stderr
            except subprocess.TimeoutExpired as e:
                last_rc, last_out, last_err = -1, "", f"TimeoutExpired: {e}"
            except Exception as e:
                last_rc, last_out, last_err = -1, "", f"Exception: {e}"

        combined = f"{last_err}\n{last_out}"
        # Fail fast on errors a retry cannot fix
        if any(tok in combined for tok in ("Error 404:", "Error 401:", "violates the current security policy", "storageQuotaExceeded")):
            break
        if any(tok in combined for tok in ("rateLimitExceeded", "RATE_LIMIT_EXCEEDED", "defaultPerMinutePerProject", "Error 429", "userRateLimitExceeded")):
            sleep_s = min(90.0, 15.0 + attempt * 7.5 + random.uniform(1.0, 8.0))
        else:
            sleep_s = min(60.0, (2 ** min(attempt, 5)) + random.uniform(0.5, 2.5))
        time.sleep(sleep_s)
    return last_rc, last_out, last_err


class ResumableDriveUploader:
    def __init__(self, state_dir: Path, max_slots: int = DEFAULT_MAX_GDRIVE_SLOTS):
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.ledger_path = self.state_dir / "ledger.jsonl"
        self.folders_path = self.state_dir / "folders.json"
        self.max_slots = max_slots
        self._log_lock = threading.Lock()
        self._folder_lock = threading.Lock()
        self._children_cache: Dict[str, Dict[str, Tuple[str, str, Optional[int], str]]] = {}
        self._completed: Dict[str, dict] = {}
        for rec in load_and_sanitize_jsonl(self.ledger_path):
            if rec.get("status") in ("uploaded", "adopted_existing"):
                dp = rec.get("drive_path")
                if dp:
                    self._completed[nfc(dp)] = rec

    def _load_children_locked(self, parent_id: str) -> Dict[str, Tuple[str, str, Optional[int], str]]:
        if parent_id in self._children_cache:
            return self._children_cache[parent_id]
        rc, out, _ = run_gdrive_retry(
            ["readonly", "ls", parent_id, "--max", "0", "--json"],
            self.state_dir,
            max_retries=12,
            timeout=180,
            max_slots=self.max_slots,
        )
        mapping: Dict[str, Tuple[str, str, Optional[int], str]] = {}
        if rc == 0 and out.strip():
            try:
                items = json.loads(out)
                if isinstance(items, list):
                    for it in items:
                        name = it.get("name")
                        fid = it.get("id")
                        mime = it.get("mimeType", "")
                        sz = int(it["size"]) if it.get("size") is not None else None
                        if name and fid:
                            mapping[nfc(name)] = (fid, mime, sz, it.get("md5Checksum", ""))
            except Exception:
                pass
        self._children_cache[parent_id] = mapping
        return mapping

    def ensure_folder(self, name: str, parent_id: str) -> str:
        norm = nfc(name)
        with self._folder_lock:
            children = self._load_children_locked(parent_id)
            if norm in children and children[norm][1] == "application/vnd.google-apps.folder":
                return children[norm][0]
            rc, out, err = run_gdrive_retry(
                ["mutate", "mkdir", norm, "--parent", parent_id, "--json"],
                self.state_dir,
                max_retries=12,
                timeout=120,
                max_slots=self.max_slots,
            )
            if rc != 0:
                raise RuntimeError(f"mkdir failed for {norm} under {parent_id}: {err.strip()} {out.strip()}")
            fid = parse_drive_id(out) or parse_drive_id(err)
            if not fid:
                self._children_cache.pop(parent_id, None)
                children = self._load_children_locked(parent_id)
                if norm in children:
                    fid = children[norm][0]
            if not fid:
                raise RuntimeError(f"mkdir succeeded but no ID parsed for {norm}: {out!r}")
            children[norm] = (fid, "application/vnd.google-apps.folder", None, "")
            self._children_cache[fid] = {}
            return fid

    def ensure_path(self, rel_dir: str, root_id: str) -> str:
        if not rel_dir or rel_dir in (".", "/"):
            return root_id
        cur = root_id
        for part in rel_dir.strip("/").split("/"):
            if not part or part == ".":
                continue
            cur = self.ensure_folder(part, cur)
        return cur

    def upload_file(
        self,
        local_path: str,
        parent_id: str,
        drive_path: str,
        kind: str = "raw",
        extra: Optional[dict] = None,
    ) -> dict:
        norm_dp = nfc(drive_path)
        if norm_dp in self._completed:
            return self._completed[norm_dp]

        abs_path = os.path.abspath(local_path)
        name = nfc(os.path.basename(abs_path))

        try:
            st1 = os.lstat(abs_path)
        except OSError as e:
            rec = {"local_path": abs_path, "drive_path": norm_dp, "parent_id": parent_id, "kind": kind, "status": "error", "error": f"lstat: {e}"}
            append_jsonl_fsync(self.ledger_path, rec, self._log_lock)
            return rec

        if stat.S_ISLNK(st1.st_mode):
            rec = {"local_path": abs_path, "drive_path": norm_dp, "parent_id": parent_id, "kind": kind, "status": "skipped_symlink", "target": os.readlink(abs_path)}
            append_jsonl_fsync(self.ledger_path, rec, self._log_lock)
            return rec

        if stat.S_ISSOCK(st1.st_mode) or stat.S_ISFIFO(st1.st_mode):
            rec = {"local_path": abs_path, "drive_path": norm_dp, "parent_id": parent_id, "kind": kind, "status": "skipped_special"}
            append_jsonl_fsync(self.ledger_path, rec, self._log_lock)
            return rec

        if is_dataless(st1):
            rec = {"local_path": abs_path, "drive_path": norm_dp, "parent_id": parent_id, "kind": kind, "size_bytes": st1.st_size, "status": "skipped_dataless"}
            append_jsonl_fsync(self.ledger_path, rec, self._log_lock)
            return rec

        size_bytes = st1.st_size
        # Check Drive before uploading to adopt any file finished right before a power cut
        with self._folder_lock:
            children = self._load_children_locked(parent_id)
            existing = children.get(name)

        md5 = file_md5(abs_path)
        # Adopt a file that finished uploading just before a crash: same size, and same md5 when Drive reports one
        if existing and existing[2] == size_bytes and existing[3] in ("", md5):
            rec = {
                "local_path": abs_path,
                "drive_path": norm_dp,
                "parent_id": parent_id,
                "kind": kind,
                "size_bytes": size_bytes,
                "local_md5": md5,
                "mtime_ns": st1.st_mtime_ns,
                "drive_id": existing[0],
                "status": "adopted_existing",
                "is_zero_byte": size_bytes == 0,
            }
            if extra:
                rec.update(extra)
            append_jsonl_fsync(self.ledger_path, rec, self._log_lock)
            self._completed[norm_dp] = rec
            return rec

        rc, out, err = run_gdrive_retry(
            ["mutate", "upload", abs_path, "--parent", parent_id, "--json"],
            self.state_dir,
            max_retries=12,
            timeout=7200,
            max_slots=self.max_slots,
        )
        if rc != 0:
            rec = {
                "local_path": abs_path,
                "drive_path": norm_dp,
                "parent_id": parent_id,
                "kind": kind,
                "size_bytes": size_bytes,
                "local_md5": md5,
                "drive_id": None,
                "status": "error",
                "error": (err.strip() or out.strip())[:500],
            }
            if extra:
                rec.update(extra)
            append_jsonl_fsync(self.ledger_path, rec, self._log_lock)
            return rec

        fid = parse_drive_id(out) or parse_drive_id(err)
        if not fid:
            with self._folder_lock:
                self._children_cache.pop(parent_id, None)
                refreshed = self._load_children_locked(parent_id)
                if name in refreshed:
                    fid = refreshed[name][0]

        # Post-upload lstat to detect live-file drift
        drift = False
        try:
            st2 = os.lstat(abs_path)
            if st2.st_size != st1.st_size or st2.st_mtime_ns != st1.st_mtime_ns:
                drift = True
        except OSError:
            drift = True

        if fid:
            with self._folder_lock:
                self._children_cache.setdefault(parent_id, {})[name] = (fid, "application/octet-stream", size_bytes, md5)

        rec = {
            "local_path": abs_path,
            "drive_path": norm_dp,
            "parent_id": parent_id,
            "kind": kind,
            "size_bytes": size_bytes,
            "local_md5": md5,
            "mtime_ns": st1.st_mtime_ns,
            "drive_id": fid,
            "status": "uploaded",
            "live_drift": drift,
            "is_zero_byte": size_bytes == 0,
        }
        if extra:
            rec.update(extra)
        append_jsonl_fsync(self.ledger_path, rec, self._log_lock)
        self._completed[norm_dp] = rec
        return rec


def cmd_init_or_status(source: str, label: str, reset_tmp: bool) -> None:
    mid = compute_migration_id(source, label)
    sdir = STATE_BASE / mid
    sdir.mkdir(parents=True, exist_ok=True)
    state_file = sdir / "state.json"
    ledger = load_and_sanitize_jsonl(sdir / "ledger.jsonl")
    if reset_tmp:
        tmp_dir = Path(f"/tmp/gdrive-migrate-{mid}")
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        budget = sdir / "tmp_budget.json"
        if budget.is_file():
            atomic_write_json(budget, {"reservations": {}})
    if state_file.is_file():
        state = json.loads(state_file.read_text())
        resumed = state.get("phase") != "completed"
    else:
        state = {
            "migration_id": mid,
            "source_root": os.path.realpath(os.path.expanduser(source)),
            "label": label,
            "phase": "preflight",
            "drive_root_id": None,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        atomic_write_json(state_file, state)
        resumed = False

    completed = [r for r in ledger if r.get("status") in ("uploaded", "adopted_existing")]
    errors = [r for r in ledger if r.get("status") == "error"]
    print(json.dumps({
        "migration_id": mid,
        "state_dir": str(sdir),
        "resumed": resumed,
        "state": state,
        "ledger_completed_count": len(completed),
        "ledger_completed_bytes": sum(r.get("size_bytes", 0) for r in completed),
        "ledger_error_events": len(errors),
    }, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Initialize or inspect resumable gdrive-migrate state.")
    parser.add_argument("source", help="Source path to migrate")
    parser.add_argument("--label", default="", help="Optional migration label")
    parser.add_argument("--clean-tmp", action="store_true", help="Clean orphaned /tmp staging & stale reservations on resume")
    args = parser.parse_args()
    cmd_init_or_status(args.source, args.label, args.clean_tmp)


if __name__ == "__main__":
    main()
