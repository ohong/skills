"""Read-only triage using the two installed storage skills. All inputs are home-relative."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import sys


def under_home(value):
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise argparse.ArgumentTypeError("Expected a named path under home")
    return Path.home() / path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=under_home, action="append", default=[])
    parser.add_argument("--project", type=under_home, action="append", default=[])
    parser.add_argument("--reserve", type=int, default=30, help="Minimum free percentage (default: 30)")
    parser.add_argument("--checkout", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    if not args.path and not args.project:
        parser.error("Specify --path or --project")
    if not 1 <= args.reserve <= 99:
        parser.error("--reserve must be between 1 and 99")
    total, _, free = shutil.disk_usage(Path.home())
    target = (total * args.reserve + 99) // 100
    report = {"total": total, "free": free, "low": free < target, "reserve": args.reserve,
              "shortfall": max(0, target - free), "items": [], "errors": []}
    if not report["low"]:
        print(json.dumps(report))
        return

    checkout = args.checkout.expanduser().resolve(strict=True)
    machine = runpy.run_path(str(checkout / "skills/spring-cleaning/scripts/inventory.py"))
    inventory = machine["Inventory"](timeout=8, budget=45)
    sys.path.insert(0, str(checkout / "skills/disk-cleanup/scripts"))
    from inventory import GENERATED_DIRS
    from safety import UnsafePath, keep_rules, kept, project_root

    paths = dict.fromkeys(args.path, "machine")
    for project in args.project:
        try:
            root = project_root(project)
            rules = keep_rules(root)
            for child in sorted(root.iterdir()):
                if child.name.casefold() in GENERATED_DIRS and not kept(child.name, rules):
                    if child.is_dir() and not child.is_symlink():
                        paths[child] = "project"
        except (OSError, UnsafePath) as exc:
            report["errors"].append({"path": str(project), "reason": str(exc)})

    for path, source in paths.items():
        result = inventory.size(path)
        name = "~/" + str(path.relative_to(Path.home()))
        if result["allocated_bytes"] is not None:
            report["items"].append({"path": name, "source": source, "bytes": result["allocated_bytes"]})
        for key in ("error", "size_error", "size_warning", "volume_error"):
            if key in result:
                report["errors"].append({"path": name, "reason": result[key]})
    report["items"].sort(key=lambda item: -item["bytes"])
    print(json.dumps(report))


if __name__ == "__main__":
    main()
