---
name: video-editing
description: Edit real footage into finished videos with Python, OpenCV, NumPy/SciPy and FFmpeg, no Remotion. Use for cutting montages, cutaways, color grading, animated charts, captions, music mixing and ducking, and sourcing cleared public-domain or stock assets with a licence ledger.
---

# Video Editing

You edit video as code. The timeline is data, every visual is a frame function, the mix is an array, and FFmpeg does the final encode. That makes every version reproducible, every cut keeps sync, and every change the user asks for is a diff you can describe. For generated, art-directed films (Remotion, fal, Suno), use `$motion-video` instead.

## The stack

| Job | Tool |
| --- | --- |
| Cuts, cutaways, reframing, color grading, animated charts, captions | Python + OpenCV (frames as NumPy arrays), Pillow for text |
| Music mixing, sound design, ducking, crossfades | NumPy + SciPy (`scipy.io.wavfile`, `scipy.signal`) |
| Decoding, loudness, encoding, final export | FFmpeg / ffprobe |
| Background removal for cutouts | rembg (runs locally) |
| Clearing assets | `scripts/assets.py` and its CSV ledger |

Set up a project venv once with `uv`. Installing packages into the project's own venv is fine; ask before adding them to a repository someone else maintains.

```bash
uv venv && uv pip install opencv-python numpy scipy pillow "rembg[cpu]"
```

Check `ffmpeg -version` and `ffprobe -version` before starting. For fonts, use a licence you can ship (Google Fonts are OFL) and keep the `.ttf` files in the project's `assets/fonts/`, so renders don't depend on system fonts.

## Project layout

One module per concern, one command to build. This is the layout that held up across seventeen versions in [the takeoff-scores project](templates/takeoff-scores.md):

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

[references/pipeline.md](references/pipeline.md) has working patterns for each module: the OpenCV frame loop piped into FFmpeg, grading, cutaways, charts, captions, the audio mix, and the export settings.

## Working loop

1. **Agree on the brief.** Before cutting, settle the aspect ratio, length, audience, the subtitle scope (speech only or the full runtime), and whether this is a private preview or something to publish. Publishing changes which assets you may use.
2. **Pick a style.** Read the cards in [templates/](templates/). If the user names one, follow its pacing, type, color and sound rules. If none fit, ask for a reference, or write down the style you are choosing.
3. **Rough cut first.** Get the order and length right with plain cuts and a temporary music bed before grading, charts or captions.
4. **Render a numbered version every time.** Write `renders/vNN.mp4` and add a timestamped changelog entry, then watch it yourself before handing it over (sample frames with ffmpeg and look at them, and check loudness).
5. **Act on feedback precisely.** Restate vague notes as specific, timestamped changes before making them. When a note could mean two tracks or two shots, ask, or say which one you chose.
6. **Export** to the delivery spec, then verify it with ffprobe.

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

Unless the brief says otherwise:

- Vertical social: 1080x1920, 30 fps. Landscape: 1920x1080, 30 fps (or the source frame rate).
- H.264 (`libx264`, `yuv420p`, CRF 18, `-preset slow`), Rec.709 tags, `-movflags +faststart`.
- AAC 48 kHz stereo at 192 kbps, loudness normalized to -14 LUFS integrated with a true peak of -1 dBTP.
- A sidecar `.srt` next to the video when it has speech.
- Credits for any attribution-tier asset, taken from `credits.csv`, in the description or end card.

Before handing over, state what the render contains and what changed since the last version, and flag any asset in it that is private-preview only.
