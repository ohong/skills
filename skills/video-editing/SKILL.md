---
name: video-editing
description: Edit real footage into finished videos with Python, OpenCV, NumPy/SciPy and FFmpeg. Use for story and pacing, launch demos, interviews, montages, match cuts, cutaways, color grading, animated charts, captions, sound design, music mixing and ducking, and sourcing cleared assets with a licence ledger.
---

# Video Editing

Start with the change the viewer should notice, understand or feel. Find the shot or sound that delivers it. Build the setup backward from there. Edit as code so you can change one decision, render both versions and play them back in context. For generated, art-directed films (Remotion, fal, Suno), use `$motion-video`.

## Make the first cut

1. **Set the brief.** Identify the viewer, the promise, the destination, length, crop, subtitle scope and whether this is a private preview or for publication. Follow a named [style card](templates/README.md) or choose a style that fits the footage. For a launch, start with [showing the product at work](templates/product-launch.md).
2. **Watch and listen.** Mark source times for the strongest change, its setup and the reaction. Leave a little footage on both sides of each selection. Keep speech in context. For dialogue, try a sound-only assembly. For a physical action or demo, try it muted. What can you remove without losing the point?
3. **Assemble the whole story with plain cuts.** Keep cause → action → consequence clear. If the next feature could come first, find what makes the viewer want it now. Let familiar steps go by quickly. Let a new expression, result or final figure register before starting another move. A change can happen inside a continuous take.
4. **Compare both sides of each join.** On the way out, where is the eye, what is moving, what can we predict and what do we hear? On the way in, what stays familiar and what changes? Carry a shape, gaze, word, gesture or sound across. Break that continuity deliberately for a surprise. If an edit feels late, align the event we notice with the accent and count back to include its preparation.
5. **Make a sound pass.** Listen without picture. How many actions happened? Let a sound lead into its source or carry one uninterrupted move through several angles. Mute the music and voice to catch duplicate hits. Restore the mix and check the words. Try letting a breath, a radio call or room tone take over from the score.
6. **Test the uncertain cut.** Render a short passage from setup through reaction both ways, changing one thing. [Compare the versions](references/iteration.md#compare-short-exports) with sound at normal speed and the same playback level. Does the viewer lose a cause, a laugh, a sense of distance or time to read? Keep the simpler cut in a tie. Record the winning timecode and why. Then check it in the whole piece.

When the choices conflict, protect what really happened and how the people involved felt. Then favor a clear story over a perfect beat or seamless match. A jump can be harmless. A cut that turns uncertainty into agreement changes the story.

When learning from references, study each example with sound. Mark the cue and predict what would break without it. Try that cut both ways on another short passage before moving on. Keep a useful rule with its exception. Separate what the reference shows, what you tested and what you prefer. Flag missing playback or audio.

## Choose a fix

| Problem area | First comparison |
| --- | --- |
| [Pacing and story](references/cuts.md#pacing-and-story) | Skip the predictable middle of an action. Restore the pause if the next line changes meaning. |
| [Motion and focus](references/cuts.md#motion-and-focus) | Compare a plain cut with one that matches the subject's position, size, direction and speed. |
| [Sound](references/cuts.md#sound) | Move the cue from cut to contact. Try one pass of the sound across all the angles. |
| [Launch and mixed media](references/cuts.md#launch-and-mixed-media) | Compare the opening promise to the visible result. Replay the final words at phone size after motion stops. |

## The stack

| Job | Tool |
| --- | --- |
| Cuts, cutaways, reframing, color grading, animated charts, captions | Python + OpenCV (frames as NumPy arrays), Pillow for text |
| Music mixing, sound design, ducking, crossfades | NumPy + SciPy (`scipy.io.wavfile`, `scipy.signal`) |
| Decoding, loudness, encoding, final export | FFmpeg / ffprobe |
| Background removal for cutouts | rembg (runs locally) |
| Clearing assets | `scripts/assets.py` and its CSV ledger |

Set up a project venv once with `uv`. Reuse installed dependencies. Add `"rembg[cpu]"` only for cutouts, following the project's dependency rules.

```bash
uv venv && uv pip install opencv-python numpy scipy pillow
```

Check `ffmpeg -version` and `ffprobe -version` before starting. Verify font licences and keep the font files in the project's `assets/fonts/` so renders don't depend on system fonts.

## Project layout

Use one command to build. For longer edits, follow the layout from [takeoff-scores](templates/takeoff-scores.md).

```
project/
  edit.py            # the timeline: an ordered list of segments with source, in, out, and notes
  src/
    cutaways.py      # inserts and their timing relative to speech
    framing.py       # crops, reframes, Ken Burns moves
    grade.py         # LUTs and curves
    captions.py      # SRT parsing and burned-in captions
    charts.py        # animated data graphics
    mix.py           # music bed, ducking, SFX, loudness
  assets/
    raw/             # downloads from assets.py, never edited in place
    fonts/
    credits.csv      # the licence ledger
  renders/           # v01.mp4, v02.mp4, ... never overwritten
  CHANGELOG.md       # one entry per render
  build.sh           # renders the current version end to end
```

Keep the timeline as data, such as a list of `Segment(source, t_in, t_out, ...)`. Derive caption timing, cutaway placement and music cue points from it, so cutting a segment moves everything after it and nothing drifts out of sync.

See [pipeline patterns](references/pipeline.md) for the frame loop, grading, cutaways, charts, captions, sound placement and export.

## Review each version

- Render to `renders/vNN.mp4`. Log changes with timecodes. Turn vague feedback into a specific edit and identify the shot or track you chose.
- Watch the encode through with sound. Recheck difficult joins a few frames either side, then at speed. A contact sheet can reveal a jump but cannot tell you if a pause works. State any limits on playback.
- Watch the opening, proof and ending muted at the intended display size. Check that captions arrive with the speaker, faces and controls stay clear and a first-time viewer can read the last line once after the motion settles.
- Verify the delivery spec, duration, stream sync, loudness and true peak on the encoded file. Check the first transient as well as the final word and frame.

[references/iteration.md](references/iteration.md) covers what went wrong and what fixed it over the takeoff-scores versions. Read it before your second render.

## Assets

Use `scripts/assets.py` to find and download media with a recorded licence. It only keeps public domain, CC0 and platform-licensed media by default, logs every file it downloads in `assets/credits.csv`, and never shows key values.

```bash
python3 scripts/assets.py keys                                   # which API keys this machine has
python3 scripts/assets.py sources                                # what each source offers
python3 scripts/assets.py search aic,cleveland,rijksmuseum "harbor at night" --out assets/candidates.jsonl
python3 scripts/assets.py search nasa,archive "rocket launch" --media video --out assets/candidates.jsonl --append
python3 scripts/assets.py get assets/candidates.jsonl --pick 1,4 --dir assets/raw --ledger assets/credits.csv
```

Look at the candidates before you pick them. Keys live in one file per machine (`~/.config/video-editing/keys.env`), so once someone runs `keys --setup` in a terminal, every agent on that machine can use them. If a source needs a missing key, say which key and that the user runs `python3 scripts/assets.py keys --setup` themselves. Never ask for a key in chat.

When a host blocks automated downloads, the script says so and prints the page to fetch from. Ask the user to save the file, then rerun the same `get` to log it. Never work around bot protection.

[references/assets.md](references/assets.md) has the source list, the licence rules, and what to do with music and clips that aren't cleared.

## Delivery

Use the brief's delivery requirements. These defaults suit a social preview.

- 1080x1920 for vertical or 1920x1080 for landscape, at 30 fps or the source rate.
- H.264 (`libx264`, `yuv420p`, CRF 18, `-preset slow`), Rec.709 tags, `-movflags +faststart`.
- AAC 48 kHz stereo at 192 kbps, around -14 LUFS integrated with a true peak at or below -1 dBTP.
- A sidecar `.srt` next to the video when it has speech.
- Credits for any attribution-tier asset, taken from `credits.csv`, in the description or end card.

Before handing over, state what the render contains and what changed since the last version, and flag any asset in it that is private-preview only.
