# Skills

I keep these skills for work I do more than once, from finding a half-remembered X post to turning a voice memo into a draft. They work with Claude Code, Codex, and any agent that reads `SKILL.md` files. Each skill lives in `skills/<name>/`; read its `SKILL.md` before installing it. My software engineering skills live in [ostack](https://github.com/ohong/ostack).

## Which repository owns a skill?

Look up the exact name in [this catalog](catalog.json) and [ohong/ostack](https://github.com/ohong/ostack/blob/main/catalog.json). Use the matching catalog’s `repository` and the entry’s `path` for edits, branches and pull requests. For example, `motion-video` and its review adapters belong here. `explainer-video` belongs in `ohong/ostack`. [Check ownership before editing](#maintaining).

## Install

Reuse your existing source checkout after verifying its origin. If you need a first checkout, run `git clone https://github.com/ohong/skills.git ~/dev/skills`. From the checkout, preview the links and install.

```sh
python3 scripts/link-skills.py --dry-run
python3 scripts/link-skills.py
```

The installer links every skill into `~/.agents/skills` (Codex) and `~/.claude/skills` (Claude Code). It stops if a destination already holds a different skill. Keep the checkout in place, because the links point back to it. Start a fresh agent session to pick up new skills.

To install selected skills into one project:

```sh
python3 scripts/link-skills.py --target ~/dev/my-project --only save2md,search-x
```

Some skills are also Claude Code plugins: `distill-taste`, `fast-wifi`, `grab`, `name-it`, `post-walk`, `save2md`, and `search-x`.

```text
/plugin marketplace add ohong/skills
/plugin install save2md@ohong-skills
```

To get every skill at once, including in Claude cloud sessions, add `ohong/skills` as a marketplace at claude.ai/customize/plugins with **Sync automatically** on, and install `skills`. In Claude Code:

```text
/plugin marketplace add ohong/skills
/plugin install skills@ohong-skills
```

For claude.ai, upload the matching zip from [`bundles/`](bundles/).

## Skills

### Writing

| Skill | What it does | Use when |
|---|---|---|
| [draft-tweet](skills/draft-tweet/SKILL.md) | Turns a rough idea into an X post, quote, or reply in your own voice | You have a thought or draft to post on X |
| [draft-zero](skills/draft-zero/SKILL.md) | Interviews you in rounds until there's a rough outline and sentences worth keeping | You're starting an essay or facing a blank page |
| [oscar-voice](skills/oscar-voice/SKILL.md) | Writes in my voice, using examples from my published writing | A launch post, README, reply, or essay should sound like me |
| [sense-of-style](skills/sense-of-style/SKILL.md) | Shapes notes into a piece a reader can follow, using Pinker's *The Sense of Style* | Rough prose needs structure, transitions, or a better reveal |
| [writing-clearly-and-concisely](skills/writing-clearly-and-concisely/SKILL.md) | Clarifies actors, conditions, sequence, and terms without changing the mechanism | Editing technical instructions or procedures |
| [writing-with-smart-brevity](skills/writing-with-smart-brevity/SKILL.md) | Leads with the decision, ranks the evidence, closes with the ask | Writing a one-screen update or decision brief |
| [no-ai-slop](skills/no-ai-slop/SKILL.md) | Flags stock phrases, or removes them while keeping the writer's voice | A draft sounds canned or machine-written |
| [writing-for-agents](skills/writing-for-agents/SKILL.md) | Writes instructions an agent can follow and check. Synced from [Matt Pocock's skills](https://github.com/mattpocock/skills/tree/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/productivity/writing-for-agents) | Creating a skill or editing `AGENTS.md` or `CLAUDE.md` |

### Research

| Skill | What it does | Use when |
|---|---|---|
| [grab](skills/grab/SKILL.md) | Downloads photos and videos to Downloads | You have a media link, X post, or video page |
| [save2md](skills/save2md/SKILL.md) | Saves an article, X thread, or YouTube transcript as local Markdown | You want an offline copy of a URL, including paywalled articles |
| [search-x](skills/search-x/SKILL.md) | Finds a post from fuzzy clues and verifies it on X | You remember a post but not its wording or author |
| [transcribe-youtube](skills/transcribe-youtube/SKILL.md) | Saves a timestamped transcript through usetranscribe.io | You need a YouTube transcript or want to ask about a video |
| [video-analysis](skills/video-analysis/SKILL.md) | Summarizes, critiques, or searches a local video with Gemini | You have a video file to inspect |
| [distill-taste](skills/distill-taste/SKILL.md) | Researches someone's public work and turns their judgments into an `ask-<person>` advisor skill | You want feedback from a specific public figure's perspective |

### Creative

| Skill | What it does | Use when |
|---|---|---|
| [name-it](skills/name-it/SKILL.md) | Runs a structured naming process, from exploration to validation | Naming a product, company, or brand |
| [demo-video](skills/demo-video/SKILL.md) | Builds a narrated MP4 from browser screenshots, text-to-speech, and ffmpeg | You need a quick product walkthrough video |
| [motion-video](skills/motion-video/SKILL.md) | Directs a film through motion, sound, and review with a shared generation budget | Making a launch film or animated explainer |
| [video-editing](skills/video-editing/SKILL.md) | Cuts real footage for story, rhythm and sound with Python and FFmpeg, using cleared assets | You want a finished edit or need to fix the pacing, transitions or mix in a rough cut |
| [create-mascot](skills/create-mascot/SKILL.md) | Designs an original mascot and models it as an editable 3D character in headless Blender | A project needs a mascot |
| [property-walkthrough](skills/property-walkthrough/SKILL.md) | Reconstructs a property in Blender from plans and photos as a first-person walkthrough | You want a virtual tour of a space |

### Mac and files

| Skill | What it does | Use when |
|---|---|---|
| [spring-cleaning](skills/spring-cleaning/SKILL.md) | Finds what fills a Mac, cleans the items you choose, and measures what you recovered | The Mac is low on disk space |
| [disk-cleanup](skills/disk-cleanup/SKILL.md) | Audits project caches and Docker/OrbStack resources, deletes approved caches and exact approved Docker targets, and trashes scratch | A project has caches or dumps, or its containers, images, or volumes need a read-only audit |
| [organise](skills/organise/SKILL.md) | Declutters, deduplicates, renames, and tags a folder or cloud drive using PARA and Work Clean | A folder, drive, Desktop, or Downloads is a mess |
| [gdrive-migrate](skills/gdrive-migrate/SKILL.md) | Copies a folder, a backup volume, or a whole Mac to Google Drive, verifies the copy, then offers to trash the originals | You're moving local files to Google Drive before deleting or erasing them |
| [fast-wifi](skills/fast-wifi/SKILL.md) | Measures a slow connection and narrows down the cause | Wi-Fi or internet feels slow on a Mac |

### Routines

| Skill | What it does | Use when |
|---|---|---|
| [billing-audit](skills/billing-audit/SKILL.md) | Traces Vercel and Supabase charges to each project and ranks ways to cut the bill | You want to know what your hobby projects cost and where you can save |
| [commit-normalize](skills/commit-normalize/SKILL.md) | Rewrites informal commit messages as Conventional Commits | You're committing or cleaning up messy commit messages |
| [post-walk](skills/post-walk/SKILL.md) | Turns a voice memo into a clean transcript, tasks your agent does, and a short list of decisions for you | You're back from a walk with a memo |
| [quarterly-derisk-exercise](skills/quarterly-derisk-exercise/SKILL.md) | Works through five questions about what could go wrong and what to do now | Once a quarter |

## Layout

```text
skills/<name>/      SKILL.md plus any scripts/, references/, assets/
bundles/            claude.ai zips, generated from skills/
catalog.json        what the installer links
.claude-plugin/     Claude Code marketplace entries
scripts/            installer, consistency check, bundle builder, disk-pressure check
docs/               decisions, papercuts, and historical audits
resources/retired/  support files from retired skills
private/            git-ignored personal and staging skills, listed in catalog.local.json
```

## Maintaining

Before editing and again before opening a PR, match `git remote get-url origin` and the PR destination to the catalog owner. Edit the source checkout. Treat installed links, generated bundles and old migration notes as consumers or history. Run this check from the intended checkout with a current copy of the other catalog. Substitute the skill name and peer path.

```sh
python3 scripts/check.py --owns motion-video --peer-catalog ~/dev/ostack/catalog.json
```

The check rejects missing names, a mislabeled catalog and names registered in both. If you lack a local peer, inspect the linked catalog before proceeding. Stop on conflicting claims. Coordinate transfers across both repositories and verify links before retiring the old source.

To add, rename, or remove a skill, change `skills/<name>/`, `catalog.json`, and the table above together. If the skill has a plugin entry or a bundle, update `.claude-plugin/marketplace.json` too, and rebuild bundles with `uv run python scripts/skill-bundles.py --write`. Before committing, run both checks:

```sh
python3 scripts/check.py           # frontmatter, catalog, README index, marketplace, links, private/, offline budget tests
uv run python scripts/skill-bundles.py
```

New or unfinished skills start in `private/<name>/` with an entry in `catalog.local.json`, and install with `python3 scripts/link-skills.py --include-local`. Nothing under `private/` reaches GitHub. To publish one, move it to `skills/<name>/`, add it to `catalog.json` and the index, and remove it from `catalog.local.json`.

For a new name absent from both catalogs, general writing, research, media, productivity and Mac maintenance go here. Reusable software engineering and product development workflows go in [ostack](https://github.com/ohong/ostack). Project-specific skills stay in their project. Third-party skills keep their original source and license.

When skills move, retarget installed links instead of reinstalling:

```sh
python3 scripts/link-skills.py --relink --agents agents,claude,codex --dry-run
```

Run again without `--dry-run` to apply. Add `--include-local` for private skills and `--migrate-from ~/dev/agent-skills` to also catch links through an old checkout alias. Repeat with `--target <project>` for project installs.
