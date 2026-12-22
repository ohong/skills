# Takeoff scores

Reference: https://v2.video/riley/takeoff-scores
Why it's here: a vertical, voice-led montage cut entirely in Python and FFmpeg, with seventeen versions of feedback you can learn from (see `references/iteration.md`).

## Format
- Aspect and resolution: 9:16, 1080x1920
- Length: about two minutes
- Frame rate: 30 fps, Rec.709, 48 kHz stereo

## Pacing
- A string of short interview and stream clips about AI agents, ordered as an argument that builds.
- Cut on speech: each clip ends on a complete thought, and cutaways land on the key noun.
- Opening hook: the strongest line first ("We are entering…").
- Ending: a scored ending that decays to black, with the music outlasting the last line.

## Picture
- Grade: consistent, neutral-to-warm across mixed sources.
- Framing and movement: crops that follow the speaker or action, smoothed so they never jitter.
- Cutaways: frequent, a second or two each, illustrating what's being said.
- Graphics and charts: one animated exponential curve, drawn per frame, that the camera follows upward.

## Type
- Captions: full runtime, not just speech. Bold sans, white with a dark stroke, lower-middle of the frame, clear of platform UI.

## Sound
- Music: a cinematic score that changes for the second half, chosen by auditioning six styles on the same scenes.
- Ducking: shallow. The music keeps moving under the voices, with deeper dips only where a speaker needs room.
- SFX: logged by ID.
- Loudness target: -14 LUFS.

## Avoid
- A mix that sounds like a ducking ad.
- Shots that linger after their point.
- Music that ends before the picture.
