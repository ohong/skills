# Iterating with the user

Lessons from [takeoff-scores](https://v2.video/riley/takeoff-scores), a 1080x1920 montage about the rise of AI agents, cut in Python and FFmpeg over seventeen published versions. Each version had a prompt from the user and a changelog from the agent. Most of the improvement came from how feedback was handled, not from better effects.

## What changed across versions

| Versions | Feedback | What fixed it |
| --- | --- | --- |
| V1 | The first score was "too much like a ducking ad". | A music bake-off instead of more tweaks to one track. (A shallow, slow-release duck avoids the sound in the first place; see pipeline.md.) |
| up to V7 | The user couldn't describe the sound they wanted. | Six music styles (A–F), and in V7 all six cut against the same two scenes, labelled, in one comparison render. The user picked from what they heard. |
| V12 | The user hated the second-half song. Subtitles only covered speech. | The song was replaced, and subtitles extended to the full runtime, which should have been decided at the start. |
| V13 | The ending was weak and the music ran out before the picture did. | A new opening hook, more cutaways, and a scored ending that decays to black. |
| V15 | "I left some comments." | A vague note like this is where the agent has to read each comment and restate it as a specific, timestamped change before editing. |
| V17 | Cut the 10.6 s Codex segment, lower the volume under one speaker, swap a clip. | The cut was clean because the timeline was data. The agent lowered the wrong track at first; the user meant the music, so the fix was a smaller music dip under that speaker with the voice untouched. |

## Rules that came out of it

- **Decide scope at the start.** Aspect ratio, length, subtitle coverage, and whether the result is a private preview or will be published. Changing subtitle scope at V12 meant redoing caption work.
- **Audition options on identical material.** When the user can't name what they want (music, grade, type), render two to six options over the same scene, labelled on screen, in one file. Don't send six full renders.
- **Restate vague feedback before acting.** Turn "the ending is bad" or "I left comments" into a numbered list of timestamped changes, and say which reading you took when a note could mean two things.
- **Ask which track.** "Lower the volume" can mean the voice, the music, or the SFX. Ask, or name the track you changed in the changelog so a wrong guess costs one version, not three.
- **Keep the timeline as data.** Cuts, inserts and swaps then move captions, cutaways and music cues with them, and sync survives every edit.
- **Write a timestamped changelog for each render.** For example: `00:41 cut the Codex segment (10.6 s); 01:12 music -4 dB under McKenna, voice unchanged`. It lets the user review only what changed.
- **Cover the ending with music.** The picture should end inside the music's final phrase or decay, never after it.
- **Open with a hook.** The strongest line or image goes in the first two seconds. Takeoff-scores improved most when it opened on "We are entering…".
- **Hold shots for the right time.** Long enough to read what's in them, and cut before they linger. "Show me for too long" is a common note; check every shot over four seconds.
- **Watch it before sending.** Make a contact sheet, check loudness, and play the transitions. The user should be judging taste, not finding black frames.
- **Keep preview-only assets separate.** Placeholder music and uncleared clips are fine for showing an idea, but name them in every handoff and replace them before anything is published.

## Changelog format

```markdown
## v07 — 2026-12-16
Render: renders/v07.mp4 (1:58, 1080x1920, -14.1 LUFS)
Asked: "try a few music options for the intro"
Changes:
- 00:00–00:22 six labelled music auditions (A–F) over the same intro scene
- 00:22 picture locked; no other changes
Preview-only assets: tracks B, D and F (not cleared)
Open questions: which style for the second half?
```
