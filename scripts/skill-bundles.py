#!/usr/bin/env python3
"""Check downloadable skill bundles against their canonical files. Use --write to rebuild."""
import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]


def members(source, archive, prefix):
    return {
        prefix + path.relative_to(source).as_posix(): path
        for path in sorted(source.rglob("*"))
        if path.is_file() and path != archive and path.name != ".DS_Store"
        and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }


def matches(archive, files):
    try:
        with ZipFile(archive) as bundle:
            names = [entry.filename for entry in bundle.infolist() if not entry.is_dir()]
            return sorted(names) == sorted(files) and all(
                bundle.read(name) == path.read_bytes() for name, path in files.items()
            )
    except BadZipFile:
        return False


def rebuild(archive, files):
    with NamedTemporaryFile(dir=archive.parent, delete=False) as temp:
        target = Path(temp.name)
    try:
        with ZipFile(target, "w") as bundle:
            for name, path in files.items():
                entry = ZipInfo(name)
                entry.create_system = 3
                entry.external_attr = (path.stat().st_mode & 0xFFFF) << 16
                bundle.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED)
        target.chmod(archive.stat().st_mode)
        target.replace(archive)
    finally:
        target.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    skills = json.loads((ROOT / "catalog.json").read_text())["skills"]
    sources = {item["name"]: ROOT / item["path"] for item in skills}
    stale = []
    for archive in sorted(ROOT.glob("*/*.skill")):
        name = archive.stem
        prefix = "" if name == "post-walk" else name + "/"
        files = members(sources[name], archive, prefix)
        if not matches(archive, files):
            if args.write:
                rebuild(archive, files)
            if not args.write or not matches(archive, files):
                stale.append(name)
    if stale:
        raise SystemExit("Bundles differ from source: " + ", ".join(stale))


if __name__ == "__main__":
    main()
