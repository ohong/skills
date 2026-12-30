# Sound and resource decisions

Read when selecting music/SFX, planning voiceover, or considering an external resource. Oscar permits suitable free sound effects, including the [Pixabay app collection](https://pixabay.com/sound-effects/search/app/). Use the spending scope and cap authorized for this project. Spend only on an identifiable, material improvement to the final output.

## Build the soundtrack with the edit

Choose the emotional character and energy curve before buying or generating anything. Audition a small shortlist against the actual rough cut. A distinctive understated track can be more effective than a generic promotional bed. Prefer instrumental music for the default short films; use voiceover when it carries meaning the images and short copy cannot carry elegantly, or when requested.

Design a small family of effects: a restrained tap/click for intention, a short transition texture for a motivated move, a confirmation/reveal for the payoff, and deliberate quiet where the image should breathe. Not every pointer movement needs a sound. Match onset and transient to the visible event, not simply the beginning of its shot. Mark cue times in the storyboard. Let picture and music shape one another without mechanically cutting on every beat.

Edit each duration to its own musical phrase and resolved ending. Do not cut a 30s waveform at 10s and call it a teaser mix. Fade or shape tails within the delivery duration; use short fades to prevent edit clicks. Control harsh high-frequency UI effects, leave headroom, and duck music when there is speech. Check speakers/mono and headphones when listening tools are available.

For ordinary web delivery, roughly -16 to -14 LUFS integrated and a true-peak ceiling near -1 dBTP can be useful starting targets, not mandatory platform specifications or an artistic score. Measure the actual exported mix and judge it by ear. Short/SFX-led pieces can measure oddly. Do not normalize silence or judge a film solely by integrated loudness. Record any missing listening pass honestly.

When this environment cannot hear the track, use [the perceptual-review guide](perceptual-review.md) to prepare an optional review of picture and sound together. Its adapter previews locally by default and requires authorization before sending media or spending money. Keep human listening, model opinion, and numerical analysis distinct. A generated or synthesized soundtrack is a candidate until someone or a capable model has heard it against the edit.

## Generated music with Suno

If the user authorizes Suno, write the music brief from the edit, not from the genre: tempo that matches the cutting rhythm, where the energy rises and resolves, and which beats must stay quiet under narration. Always request an instrumental for narrated films, since lyrics fight the voice.

```sh
uv run scripts/suno.py --prompt "sparse felt piano and low strings, 84 bpm, slow build from 0:20, resolves softly at the end, no drums until the last third" --instrumental --out music/bed --execute --spend-log "$ledger" --cap-usd "$cap" --est-usd "$estimate"
```

Suno returns two candidates per request; audition both against the animatic and keep the one that leaves room for the voice. Generated tracks rarely end exactly where the film does, so cut to a phrase boundary and shape the tail with a fade, or generate at the target length and extend if needed. Record the Suno clip ID and plan terms in `assets.md`. If the key is missing, use a cleared track.

Duck music under speech with a sidechain rather than a flat volume cut, so it breathes back up between sentences:

```sh
ffmpeg -i music.wav -i vo.wav -filter_complex "[0][1]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[bed];[bed][1]amix=inputs=2:normalize=0" mix.wav
```

## Source and rights ledger

Prefer the user's cleared library or an appropriate free/licensed resource. Pixabay's [license summary](https://pixabay.com/service/license-summary/) describes free use and adaptation with conditions; inspect the current asset page and applicable terms when selecting an asset. Do not assume that every searchable/downloadable sound has the same rights or that “royalty-free” means public domain. Prefer neutral UI sounds over recognizable notification sounds belonging to another product.

In `assets.md`, record title/creator, source page, local filename, retrieval date, license or receipt, attribution requirements, allowed use, and the shots using it. Record any Content ID notices encountered for music. Keep references as study material; do not rip their soundtracks into a new commercial video. Use direct authorized downloads or available asset tools; do not invent a Pixabay API or bypass an access block.

## Generation budget

For approved Fal, narration and Suno jobs, set `ledger` to one shared absolute path to `spend.jsonl` and `cap` to the approved USD total. Use one submission host if workers cannot share a file lock. Supply a conservative per-job `--est-usd` for Suno or an unpriced endpoint. Narration reserves per beat.

The cap limits estimates. Check provider rates and reconcile unknown charges before continuing. Interrupted jobs keep their reservations. Video review uses a [separate ledger](perceptual-review.md).

For a new provider or purchase, show the improvement, files sent, current price, total including retries and the free fallback. Continue unpaid work while approval is pending.
