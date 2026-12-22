#!/usr/bin/env python3
"""Independent verifier: reconciles Google Drive against plan.json and ledger.jsonl."""
import argparse
import concurrent.futures
import json
import os
import sys
from pathlib import Path
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gdrive_migrate_lib import (  # noqa: E402
    DEFAULT_MAX_GDRIVE_SLOTS,
    atomic_write_json,
    load_and_sanitize_jsonl,
    nfc,
    run_gdrive_retry,
)


def walk_drive_tree(folder_id: str, prefix: str, state_dir: Path) -> dict:
    files = []
    folders = 0
    dups = []
    queue = [(folder_id, prefix)]
    while queue:
        fid, cur_path = queue.pop(0)
        rc, out, err = run_gdrive_retry(
            ["readonly", "ls", fid, "--max", "0", "--json"],
            state_dir,
            max_retries=12,
            timeout=180,
            max_slots=DEFAULT_MAX_GDRIVE_SLOTS,
        )
        if rc != 0:
            raise RuntimeError(f"ls failed for {fid} ({cur_path}): {err.strip()}")
        items = json.loads(out) if out.strip() else []
        seen = set()
        for it in items:
            name = nfc(it.get("name", ""))
            iid = it.get("id", "")
            mime = it.get("mimeType", "")
            if name in seen:
                dups.append(f"{cur_path}/{name}")
            seen.add(name)
            if mime == "application/vnd.google-apps.folder":
                folders += 1
                queue.append((iid, f"{cur_path}/{name}" if cur_path else name))
            else:
                sz = int(it["size"]) if it.get("size") is not None else 0
                files.append({
                    "id": iid,
                    "name": name,
                    "path": f"{cur_path}/{name}" if cur_path else name,
                    "mime_type": mime,
                    "size": sz,
                    "md5": it.get("md5Checksum", ""),
                    "trashed": bool(it.get("trashed", False)),
                })
    return {"folder_id": folder_id, "prefix": prefix, "folders": folders, "files": files, "duplicate_names": dups}


def verify(state_dir: Path, require_remote_md5: bool = False) -> dict:
    state = json.loads((state_dir / "state.json").read_text())
    plan_path = state_dir / "plan.json"
    plan = json.loads(plan_path.read_text()) if plan_path.is_file() else {}
    root_id = state.get("drive_root_id")
    if not root_id:
        raise RuntimeError("state.json has no drive_root_id")

    ledger = load_and_sanitize_jsonl(state_dir / "ledger.jsonl")
    by_path: Dict[str, dict] = {}
    for rec in ledger:
        dp = nfc(rec.get("drive_path", ""))
        if not dp:
            continue
        if rec.get("status") in ("uploaded", "adopted_existing"):
            by_path[dp] = rec
        elif rec.get("status") == "error" and dp not in by_path:
            by_path[dp] = rec

    unresolved_errors = [r for r in by_path.values() if r.get("status") == "error"]
    uploaded = [r for r in by_path.values() if r.get("status") in ("uploaded", "adopted_existing")]
    live_drifts = [r for r in uploaded if r.get("live_drift")]

    # List top-level children of Drive root and walk them in parallel (<=3 threads, slot-capped globally)
    rc, out, err = run_gdrive_retry(["readonly", "ls", root_id, "--max", "0", "--json"], state_dir)
    if rc != 0:
        raise RuntimeError(f"Failed listing Drive root {root_id}: {err}")
    top_items = json.loads(out) if out.strip() else []
    drive_files: List[dict] = []
    duplicate_names: List[str] = []
    top_folders = [it for it in top_items if it.get("mimeType") == "application/vnd.google-apps.folder"]
    top_names = [nfc(it.get("name", "")) for it in top_items]
    duplicate_names.extend(sorted({n for n in top_names if top_names.count(n) > 1}))
    for it in top_items:
        if it.get("mimeType") != "application/vnd.google-apps.folder":
            drive_files.append({
                "id": it["id"],
                "name": nfc(it["name"]),
                "path": nfc(it["name"]),
                "mime_type": it.get("mimeType", ""),
                "size": int(it["size"]) if it.get("size") is not None else 0,
                "md5": it.get("md5Checksum", ""),
                "trashed": bool(it.get("trashed", False)),
            })

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(walk_drive_tree, it["id"], nfc(it["name"]), state_dir) for it in top_folders]
        for fut in concurrent.futures.as_completed(futs):
            res = fut.result()
            drive_files.extend(res["files"])
            duplicate_names.extend(res["duplicate_names"])

    drive_by_id = {f["id"]: f for f in drive_files}
    drive_by_path = {f["path"]: f for f in drive_files}

    # gdrive readonly ls --json omits the "trashed" field; query --trashed explicitly
    trashed_ids = set()
    rc_t, out_t, _ = run_gdrive_retry(["readonly", "ls", "--trashed", "--max", "0", "--json"], state_dir)
    if rc_t == 0 and out_t.strip():
        try:
            for tit in json.loads(out_t):
                if tit.get("id"):
                    trashed_ids.add(tit["id"])
        except Exception:
            pass

    missing_drive_ids = []
    size_mismatches = []
    md5_mismatches = []
    md5_unverified = []
    trashed_items = []
    google_converted = []

    # Verify every uploaded ledger item against live Drive state
    for r in uploaded:
        did = r.get("drive_id")
        df = drive_by_id.get(did) if did else drive_by_path.get(nfc(r["drive_path"]))
        if not df:
            missing_drive_ids.append(r)
            continue
        if df["trashed"] or df["id"] in trashed_ids:
            trashed_items.append(df)
        if df.get("mime_type", "").startswith("application/vnd.google-apps."):
            google_converted.append(df)
        if df["size"] != r.get("size_bytes"):
            size_mismatches.append({"drive_path": r["drive_path"], "local_bytes": r.get("size_bytes"), "drive_bytes": df["size"]})
        if not df.get("md5") or not r.get("local_md5"):
            md5_unverified.append(r["drive_path"])
        elif df["md5"] != r["local_md5"]:
            md5_mismatches.append({"drive_path": r["drive_path"], "local_md5": r["local_md5"], "drive_md5": df["md5"]})

    # Reconcile against the approved plan, which the uploader did not write
    missing_from_plan = []
    expected_items = plan.get("expected_items", [])
    for exp in expected_items:
        ep = nfc(exp["drive_path"])
        if ep not in drive_by_path:
            missing_from_plan.append(exp)
        else:
            df = drive_by_path[ep]
            if exp.get("size_bytes") is not None and df["size"] != exp["size_bytes"]:
                size_mismatches.append({"drive_path": ep, "expected_bytes": exp["size_bytes"], "drive_bytes": df["size"]})

    mid = state["migration_id"]
    tmp_leftovers = list(Path(f"/tmp/gdrive-migrate-{mid}").rglob("*")) if Path(f"/tmp/gdrive-migrate-{mid}").exists() else []

    all_passed = (
        len(unresolved_errors) == 0
        and len(missing_drive_ids) == 0
        and len(missing_from_plan) == 0
        and len(size_mismatches) == 0
        and len(md5_mismatches) == 0
        and (not require_remote_md5 or len(md5_unverified) == 0)
        and len(expected_items) > 0
        and len(trashed_items) == 0
        and len(google_converted) == 0
        and len(duplicate_names) == 0
        and len(live_drifts) == 0
        and len(tmp_leftovers) == 0
    )

    result = {
        "migration_id": mid,
        "drive_root_id": root_id,
        "all_passed": all_passed,
        "drive_file_count": len(drive_files),
        "drive_total_bytes": sum(f["size"] for f in drive_files),
        "ledger_uploaded_count": len(uploaded),
        "ledger_uploaded_bytes": sum(r.get("size_bytes", 0) for r in uploaded),
        "unresolved_errors": unresolved_errors,
        "missing_drive_ids": missing_drive_ids,
        "missing_from_plan": missing_from_plan,
        "size_mismatches": size_mismatches,
        "md5_mismatches": md5_mismatches,
        "md5_unverified": md5_unverified,
        "plan_items_checked": len(expected_items),
        "trashed_items": trashed_items,
        "google_converted": google_converted,
        "duplicate_names": duplicate_names,
        "live_drifts": live_drifts,
        "tmp_leftovers": [str(p) for p in tmp_leftovers],
    }
    atomic_write_json(state_dir / "verification.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description="Independent verification for gdrive-migrate.")
    parser.add_argument("state_dir", type=Path, help="Path to ~/.local/state/gdrive-migrate/<migration_id>")
    parser.add_argument(
        "--require-remote-md5",
        action="store_true",
        help="Fail if gdrive CLI omits md5Checksum in readonly ls/info JSON (off by default for standard verification)",
    )
    args = parser.parse_args()
    res = verify(args.state_dir.expanduser().resolve(), require_remote_md5=args.require_remote_md5)
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["all_passed"] else 1)


if __name__ == "__main__":
    main()
