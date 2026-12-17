# Skills

I keep these skills for work I do more than once, from finding a half-remembered X post to turning a voice memo into a draft. Each skill has a `SKILL.md` you can read before installing it. My software engineering skills live in [ostack](https://github.com/ohong/ostack).

## Writing

| Skill | When to use it |
|---|---|
| [draft-tweet](draft-tweet/) | Turn a rough idea into an X post or edit a draft while keeping your voice and facts. |
| [draft-zero](draft-zero/) | Talk through an essay idea and come away with an outline in your own words. |
| [sense-of-style](sense-of-style/) | Shape rough notes into a piece a reader can follow, using Steven Pinker’s *The Sense of Style*. |
| [writing-clearly-and-concisely](writing-clearly-and-concisely/) | Clarify the actors, conditions, and sequence in technical instructions. |
| [writing-with-smart-brevity](writing-with-smart-brevity/) | Write a one-screen leadership update or decision brief. Lead with the ask and keep the caveats that change the decision. |
| [oscar-voice](oscar-voice/) | Write a launch post, README, reply, or essay that sounds like me, with examples from my published writing. |
| [no-ai-slop](no-ai-slop/) | Spot stock phrases in a draft or edit them out while keeping the writer’s voice. |
| [writing-for-agents](writing-for-agents/) | Write instructions an agent can follow and check. Synced from [Matt Pocock’s skills](https://github.com/mattpocock/skills/tree/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/productivity/writing-for-agents). |

## Research and creative work

| Skill | When to use it |
|---|---|
| [save2md](save2md/skills/save2md/) | Keep a local Markdown copy of an article, X thread, or YouTube transcript. |
| [search-x](search-x/skills/search-x/) | Find a post from the few details you remember and verify it on X. |
| [distill-taste](distill-taste/skills/distill-taste/) | Study someone’s public work and turn their recurring judgments into an advisor skill. |
| [name-it](name-it/skills/name-it/) | Develop names for a product or brand and check the candidates. |
| [transcribe-youtube](transcribe-youtube/) | Save a timestamped transcript of a YouTube video. |
| [video-analysis](video-analysis/) | Ask questions about a local video or get a timestamped summary and critique. |
| [demo-video](demo-video/) | Make a narrated product demo from browser screenshots. |
| [motion-video](motion-video/) | Direct a launch film or animated explainer, from shot planning through sound and perceptual review. |
| [create-mascot](create-mascot/skills/create-mascot/) | Design an original mascot and model it as an editable 3D character using headless Blender MCP. |
| [property-walkthrough](property-walkthrough/) | Reconstruct a property in Blender and deliver a playable first-person walkthrough. |

## Everyday work

| Skill | When to use it |
|---|---|
| [post-walk](skills/post-walk/) | Turn a walk memo into a clean transcript, tasks your agent does, and a short list of decisions for you. |
| [quarterly-derisk-exercise](quarterly-derisk-exercise/) | Work through five questions about what could go wrong and what you can do now. |
| [fast-wifi](fast-wifi/skills/fast-wifi/) | Measure a slow Mac network connection and narrow down the cause. |
| [disk-cleanup](skills/disk-cleanup/) | Audit agent leftovers, quarantine approved files, and propose cleanup habits for the project. |
| [spring-cleaning](spring-cleaning/) | Find what takes up space on a Mac, clean up the items you choose, and measure what you recovered. |
| [organise](organise/) | Audit, declutter, deduplicate, reorganize with PARA & Work Clean, rename vague files, and tag any folder or cloud drive for keyword search. |
| [gdrive-migrate](skills/gdrive-migrate/) | Safely migrate local folders, backup volumes, or a full Mac to Google Drive with crash-safe resumable uploads, independent verification, and approved Move to Trash. |

## Install

Clone the repository and preview the links the installer will create.

```sh
git clone https://github.com/ohong/skills.git
cd skills
python3 scripts/link-skills.py --dry-run
```

Run `python3 scripts/link-skills.py` to install. Codex reads the links in `~/.agents/skills`. Claude Code reads them in `~/.claude/skills`. The installer stops if a destination conflicts with an existing skill. Keep the checkout in place; the links point back to it.

To install only selected skills in one project, run this command from the checkout.

```sh
python3 scripts/link-skills.py --target ~/dev/my-project --only save2md,search-x
```

For skills packaged as Claude plugins, you can use the marketplace instead.

```text
/plugin marketplace add ohong/skills
/plugin install save2md@ohong-skills
```

Start a fresh agent session to pick up the installation. For the older Codex-specific directory, use `--agents codex`. If you maintain a local catalog for skills under the Git-ignored `private/` directory, use `--include-local`. See [maintenance notes](MAINTENANCE.md) for the repository’s history.

### Move links off a checkout alias

While the old checkout path still exists as a symlink, preview which installed links use it:

```sh
python3 scripts/link-skills.py --migrate-from ~/dev/agent-skills --agents agents,claude,codex --dry-run
```

Run again without `--dry-run` to retarget those links. This also covers already-installed private skills. Repeat with `--target <project>` for projects with local skill directories. A second preview should report zero links.
