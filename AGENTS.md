# Agent notes

Public skills live in `skills/<name>/SKILL.md`; the README's Skills tables are the index. `private/` is git-ignored and holds personal and staging skills, listed in `catalog.local.json`. Never copy anything from `private/` into a tracked path, and keep absolute personal paths and media out of tracked files.

A skill change touches `skills/<name>/`, `catalog.json`, and the README index together, plus `.claude-plugin/marketplace.json` and `bundles/<name>.skill` when the skill has them. Before committing, run:

```sh
python3 scripts/check.py
uv run python scripts/skill-bundles.py    # add --write to rebuild bundles
```

After moving or renaming skills, retarget installed links with `python3 scripts/link-skills.py --relink --agents agents,claude,codex` (see the README).
