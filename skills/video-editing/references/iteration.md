# Iterating with the user

## Compare short exports

Choose a question you can answer in one viewing. For a pause before a reveal, try the original, half the wait and a straight cut. Keep the press and its sound together. Start each excerpt at the same point in the setup and end after the same reaction.

Run [compare.py](../scripts/compare.py) from the edit project with `SKILL_DIR` set to the folder containing this skill's `SKILL.md`. Pass two to six short, upright, square-pixel SDR exports at the same even dimensions and constant frame rate.

```bash
uv run python "$SKILL_DIR/scripts/compare.py" renders/original.mp4 renders/half.mp4 renders/cut.mp4 --out renders/pause.mp4
```

Each version plays at its own length with a letter below the image. The tool prints start times, leaves about 0.4 seconds of black between versions and adds silence where audio is absent. It retains the relative mix levels. Match the subject's loudness before export when judging a processing change. Use the original files for fine color, compression and true peak checks.

Watch before checking which file each letter represents. Could you read the status and still feel the next beat? If the result is close, reverse the order. Note the winner, the trade-off and what would make you choose differently. Separate your judgment from any feedback from viewers.

## What changed across versions

Lessons from [takeoff-scores](https://v2.video/riley/takeoff-scores), a 1080x1920 montage about the rise of AI agents, cut in Python and FFmpeg over seventeen published versions. Each version had a prompt from the user and a changelog from the agent. The most useful changes came from interpreting feedback and comparing alternatives on the same footage.

| Versions | Feedback | What fixed it |
| --- | --- | --- |
| V1 | The first score was "too much like a ducking ad". | Compare other tracks. If the gain is pumping, try [gentler ducking](pipeline.md#ducking). |
| up to V7 | The user couldn't describe the sound they wanted. | Six music styles (A–F), and in V7 all six cut against the same two scenes, labelled, in one comparison render. The user picked from what they heard. |
| V12 | The user hated the second-half song. Subtitles only covered speech. | The song was replaced, and subtitles extended to the full runtime, which should have been decided at the start. |
| V13 | The ending was weak and the music ran out before the picture did. | A new opening hook, more cutaways, and a scored ending that decays to black. |
| V15 | "I left some comments." | A vague note like this is where the agent has to read each comment and restate it as a specific, timestamped change before editing. |
| V17 | Cut the 10.6 s Codex segment, lower the volume under one speaker, swap a clip. | The timeline kept edits in sync. The agent lowered the wrong track at first. The fix was to lower the music under that speaker while leaving the voice untouched. |

## Rules that came out of it

- **Decide scope at the start.** Aspect ratio, length, subtitle coverage, and whether the result is a private preview or will be published. Changing subtitle scope at V12 meant redoing caption work.
- **Compare one choice at a time.** Name what might break. Watch once at speed before stepping through frames. Keep the simpler version in a tie.
- **Translate a reference.** Identify the job the edit does on each side of the cut. Try it on the project's footage. Save a short note on the cue, what the change fixed, and when to skip it. A successful imitation can still make the story worse.
- **Restate vague feedback before acting.** Turn "the ending is bad" or "I left comments" into a numbered list of timestamped changes, and say which reading you took when a note could mean two things.
- **Name the track.** "Lower the volume" can mean the voice, the music or the effects. Use context and record which one you adjusted. Ask if it is still unclear.
- **Keep the timeline as data.** Cuts, inserts and swaps then move captions, cutaways and music cues with them, and sync survives every edit.
- **Write a timestamped changelog for each render.** A note like `01:12 music -4 dB under McKenna, voice unchanged` lets the user review only what changed.
- **Finish the thought.** Try the final image against the cue's natural decay, location sound and quiet. Can you still hear the last word and read the last line after movement stops? Check the muxed file.
- **Make the first frame count.** Try the telling line or image early. Takeoff-scores improved when it opened on "We are entering…". If recognition needs context, give it a setup. Check the first crop at feed size.
- **Test the hold.** Trim to the earliest plausible exit. Restore just enough for the decision, reaction or text to register. Keep a long take that changes meaning while you watch it.
- **Watch it before sending.** Play the whole export with sound. Check the picture muted and the mix without picture. Step through suspect frames, then replay them at speed. Report how you reviewed it, including playback limits.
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
