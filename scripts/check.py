#!/usr/bin/env python3
"""Check that skills/, catalog.json, the README index, and the marketplace agree. Run before committing."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r'\]\(([^)\s]+)\)')


def frontmatter(path):
    text = path.read_text()
    if not text.startswith('---\n') or '\n---' not in text[4:]:
        return None
    fields, key = {}, None
    for line in text[4:text.index('\n---', 4)].splitlines():
        match = re.match(r'([a-z-]+):\s*(.*)', line)
        if match:
            key, value = match.groups()
            fields[key] = value.strip().strip('"\'')
        elif key and line.startswith(' '):
            fields[key] = (fields[key].lstrip('>|-') + ' ' + line.strip()).strip()
    return fields


def ignored(paths):
    if not paths:
        return set()
    result = subprocess.run(['git', 'check-ignore', '--stdin'], cwd=ROOT, input='\n'.join(paths),
                            capture_output=True, text=True)
    if result.returncode not in (0, 1):
        sys.exit(result.stderr)
    return set(result.stdout.splitlines())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--owns', metavar='NAME', help='Require this public skill to belong to ohong/skills')
    parser.add_argument('--peer-catalog', type=Path, help='Check for conflicts with ohong/ostack/catalog.json')
    args = parser.parse_args()
    errors = []
    dirs = sorted(path.parent.name for path in (ROOT / 'skills').glob('*/SKILL.md'))
    for name in dirs:
        fields = frontmatter(ROOT / 'skills' / name / 'SKILL.md')
        if fields is None:
            errors.append(f'skills/{name}/SKILL.md: missing frontmatter')
        elif fields.get('name') != name:
            errors.append(f'skills/{name}/SKILL.md: name is {fields.get("name")!r}, expected {name!r}')
        elif not fields.get('description'):
            errors.append(f'skills/{name}/SKILL.md: missing description')
    stray = [p.name for p in (ROOT / 'skills').iterdir() if p.is_dir() and not (p / 'SKILL.md').is_file()]
    errors += [f'skills/{name}/: no SKILL.md' for name in stray]

    source = json.loads((ROOT / 'catalog.json').read_text())
    if source['repository'] != 'ohong/skills':
        errors.append('Expected ohong/skills in catalog.json')
    catalog = source['skills']
    names = [item['name'] for item in catalog]
    if args.peer_catalog:
        try:
            peer = json.loads(args.peer_catalog.read_text())
            if peer['repository'] != 'ohong/ostack':
                errors.append('Expected the ohong/ostack catalog')
            overlap = set(names).intersection(item['name'] for item in peer['skills'])
            if overlap:
                errors.append('Also registered in ohong/ostack: ' + ', '.join(sorted(overlap)))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f'Cannot check the ohong/ostack catalog: {exc}')
    if args.owns is not None and args.owns not in names:
        errors.append(f'{args.owns!r} is absent from ohong/skills. Check ohong/ostack before editing.')
    errors += [f'catalog.json: {item["name"]} path should be skills/{item["name"]}'
               for item in catalog if item['path'] != f'skills/{item["name"]}']
    if sorted(names) != dirs:
        errors.append(f'catalog.json vs skills/: missing {sorted(set(dirs) - set(names))}, '
                      f'extra {sorted(set(names) - set(dirs))}')

    readme = (ROOT / 'README.md').read_text()
    indexed = re.findall(r'\]\(skills/([^/]+)/SKILL\.md\)', readme)
    for name in sorted(set(dirs) - set(indexed)):
        errors.append(f'README.md: {name} is missing from the index')
    for name in sorted(set(indexed) - set(dirs)):
        errors.append(f'README.md: indexes unknown skill {name}')
    errors += [f'README.md: {name} is indexed twice' for name in sorted({n for n in indexed if indexed.count(n) > 1})]

    marketplace = json.loads((ROOT / '.claude-plugin' / 'marketplace.json').read_text())['plugins']
    for plugin in marketplace:
        if plugin['name'] == 'skills':  # the all-skills plugin: no list, so skills/ is scanned
            if 'skills' in plugin or 'version' in plugin:
                errors.append('marketplace.json: the skills plugin must not set skills or version')
        elif plugin.get('skills') != [f'./skills/{plugin["name"]}'] or plugin['name'] not in dirs:
            errors.append(f'marketplace.json: {plugin["name"]} should list ./skills/{plugin["name"]}')

    tracked = subprocess.check_output(['git', 'ls-files', 'private'], cwd=ROOT, text=True)
    if tracked.strip():
        errors.append('private/ has tracked files; it must stay local:\n' + tracked)

    docs = [ROOT / 'README.md', *(ROOT / 'skills').glob('*/**/*.md')]
    targets = {}
    for doc in docs:
        prose = re.sub(r'```.*?```|`[^`\n]*`', '', doc.read_text(), flags=re.S)
        for link in LINK.findall(prose):
            link = link.split('#')[0]
            if link and not re.match(r'[a-z]+:', link) and not link.startswith('/'):
                target = (doc.parent / link).resolve()
                if not target.exists():
                    targets[str(target.relative_to(ROOT)) if target.is_relative_to(ROOT) else str(target)] = doc
    for target in sorted(set(targets) - ignored(list(targets))):
        errors.append(f'{targets[target].relative_to(ROOT)}: broken link to {target}')

    if errors:
        sys.exit('\n'.join(errors))
    print(f'{len(dirs)} skills consistent', flush=True)
    subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'skills/motion-video/scripts/tests'],
                   cwd=ROOT, check=True)


if __name__ == '__main__':
    main()
