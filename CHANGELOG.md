# Changelog

## 2026-12-17

- Moved every skill into `skills/<name>/` and every claude.ai bundle into `bundles/`. Marketplace plugins now point at `skills/` directly instead of per-plugin wrapper folders. The disk-cleanup helpers moved from `skills/disk-hygiene/scripts` to `skills/disk-cleanup/scripts`.
- Added `link-skills.py --relink` to retarget installed links after skills move. It replaces the alias-only `--migrate-from` mode, which now modifies `--relink`.
- Rebuilt the README index as grouped tables and moved audits and history into `docs/`.
- Added the `video-editing` skill for editing real footage with Python, OpenCV, and FFmpeg.
- Added `scripts/check.py`, which checks that skill frontmatter, `catalog.json`, the README index, marketplace paths, and relative links agree, and that nothing under `private/` is tracked. Added `AGENTS.md`.
- Removed personal absolute paths from the motion-video reference library and study files. `private/` is now documented as the staging area for unfinished skills.

## 2026-12-11

- Rewrote `post-walk` as a tool-agnostic workflow: transcribe with Gemini's `gemini-transcribe-1`, clean the transcript, then sort it into agent tasks, a desk list of decisions, and notes. Removed the fal.ai Wizper helper.

## 2026-08-03

- Added the `transcribe-youtube` skill for cache-first YouTube transcription through usetranscribe.io.
