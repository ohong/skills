#!/usr/bin/env python3
"""Link canonical skills globally or into a project. Inspect with --dry-run first."""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory


def migrate_links(parser, alias, root, target, agents, selected, dry_run):
    alias = alias.expanduser()
    alias = alias.parent.resolve() / alias.name
    if not alias.is_symlink() or alias.resolve() != root:
        parser.error('--migrate-from must be a symlink to this checkout')
    plan = []
    for agent in agents:
        for link in sorted((target / f'.{agent}' / 'skills').glob('*')):
            if not link.is_symlink() or (selected and link.name not in selected):
                continue
            old_target = Path(os.path.abspath(link.parent / os.readlink(link)))
            ancestor = next((path for path in old_target.parents
                             if path.name == alias.name and path.parent.resolve() == alias.parent), None)
            if ancestor is None:
                continue
            source = root / old_target.relative_to(ancestor)
            if not (source / 'SKILL.md').is_file() or link.resolve() != source.resolve():
                parser.error(f'Cannot migrate missing or mismatched skill: {link}')
            plan.append((link, source))
    for link, source in plan:
        print(f'RELINK {link} -> {source}')
        if not dry_run:
            with TemporaryDirectory(dir=link.parent) as staging:
                replacement = Path(staging) / 'link'
                replacement.symlink_to(os.path.relpath(source, link.parent), target_is_directory=True)
                replacement.replace(link)
    print(f'{len(plan)} links ' + ('planned' if dry_run else 'migrated'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--include-local', action='store_true', help='Also install ignored catalog.local.json entries')
    parser.add_argument('--target', type=Path, help='Project root; omit for global installation')
    parser.add_argument('--only', help='Comma-separated skill names; omit to install all standalone skills')
    parser.add_argument('--agents', default='agents,claude', help='Comma-separated agents, claude, codex')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--migrate-from', type=Path, metavar='ALIAS',
                        help='Retarget existing links through this checkout alias, including private skills')
    args = parser.parse_args()
    root = args.repo.expanduser().resolve()
    agents = list(dict.fromkeys(args.agents.split(',')))
    if any(agent not in ('agents', 'claude', 'codex') for agent in agents):
        parser.error('--agents accepts agents,claude,codex')
    target = args.target.expanduser().resolve() if args.target else Path.home()
    selected = set(args.only.split(',')) if args.only else None
    if args.migrate_from:
        migrate_links(parser, args.migrate_from, root, target, agents, selected, args.dry_run)
        return
    catalog = json.loads((root / 'catalog.json').read_text())['skills']
    if args.include_local:
        local = root / 'catalog.local.json'
        if local.is_file():
            catalog += json.loads(local.read_text())['skills']
    names = [item['name'] for item in catalog]
    if len(names) != len(set(names)):
        parser.error('Duplicate skill names in catalogs')
    unknown = selected - {item['name'] for item in catalog} if selected else set()
    if unknown:
        parser.error('Unknown skills: ' + ', '.join(sorted(unknown)))
    plan, conflicts = [], []
    for item in catalog:
        if selected is not None and item['name'] not in selected:
            continue
        if item['installation'] == 'plugin':
            print(f"PLUGIN {item['name']}: use its marketplace plugin")
            continue
        source = root / item['path']
        if not (source / 'SKILL.md').is_file():
            parser.error(f'Missing canonical skill: {source}')
        for agent in agents:
            destination = target / f'.{agent}' / 'skills' / item['name']
            blocked_parent = next((parent for parent in destination.parents
                                   if (parent.exists() or parent.is_symlink()) and not parent.is_dir()), None)
            if blocked_parent is not None:
                conflicts.append(str(blocked_parent))
                continue
            if destination.is_symlink() and destination.resolve() == source.resolve():
                continue
            if destination.exists() or destination.is_symlink():
                conflicts.append(str(destination))
            else:
                plan.append((source, destination))
    # Validate every destination before changing any consumer.
    if conflicts:
        parser.error('Existing installations need explicit reconciliation:\n' + '\n'.join(conflicts))
    for source, destination in plan:
        print(f'LINK {destination} -> {source}')
        if not args.dry_run:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.symlink_to(os.path.relpath(source, destination.parent), target_is_directory=True)
    print(f'{len(plan)} links ' + ('planned' if args.dry_run else 'created'))


if __name__ == '__main__':
    main()
