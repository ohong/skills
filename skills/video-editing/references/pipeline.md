# Pipeline patterns

Working building blocks for each module. Frames are `uint8` BGR arrays shaped `(H, W, 3)`, which is what OpenCV reads and what FFmpeg's `bgr24` expects. Audio is `float32` shaped `(samples, 2)` at 48 kHz, in the range -1 to 1.

## Probe sources

```python
import json, subprocess

def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json",
                          "-show_streams", "-show_format", path],
                         check=True, capture_output=True, text=True).stdout
    info = json.loads(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    num, den = map(int, v["avg_frame_rate"].split("/"))
    return {"w": v["width"], "h": v["height"], "fps": num / den,
            "duration": float(info["format"]["duration"])}
```

Check display rotation, sample aspect ratio, color tags and audio streams too. Verify an upright frame before choosing a crop. If an old transfer looks stretched, check a known round object or compare with a trusted source before overriding the display aspect. FFmpeg normally applies rotation when decoding. Preserve the audio if you make an upright SDR intermediate.

```bash
ffmpeg -i in.mov -map 0:v:0 -map '0:a?' -vf "scale=trunc(iw/2)*2:trunc(ih/2)*2" \
  -c:v libx264 -crf 12 -c:a copy norm.mov
```

## Read frames, write through FFmpeg

Seek to source timestamps with FFmpeg. An average frame rate alone can't locate a gesture in variable-rate footage. Pick one output rate, using `Fraction(30000, 1001)` for 29.97 when appropriate. Count actual frames written and derive sound and caption positions from that count. Summing rounded shot durations can cause drift.

```python
from fractions import Fraction
import numpy as np, subprocess

def read_frames(path, t_in, t_out, w, h, fps=30, *, frames=None):
    """Yield the planned number of center-cropped BGR frames starting at t_in."""
    n = round((t_out - t_in) * fps) if frames is None else frames
    if n < 1:
        raise ValueError("Shot shorter than one frame")
    vf = (f"fps={fps}:start_time=0,scale={w}:{h}:force_original_aspect_ratio=increase:"
          f"reset_sar=1,crop={w}:{h}")
    cmd = ["ffmpeg", "-v", "error", "-ss", str(float(t_in)), "-i", path,
           "-map", "0:v:0", "-vf", vf, "-frames:v", str(n),
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    size = w * h * 3
    seen = 0
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
        while buf := p.stdout.read(size):
            if len(buf) != size:
                raise RuntimeError(f"Partial frame in {path}")
            seen += 1
            yield np.frombuffer(buf, np.uint8).reshape(h, w, 3).copy()
        if p.wait():
            raise RuntimeError(f"Decode failed for {path}")
    if seen != n:
        raise ValueError(f"{path} at {t_in}: expected {n} frames, got {seen}")

class Writer:
    """Pipe frames into FFmpeg. Render video silent, then mux the mix in at export."""
    def __init__(self, path, w, h, fps=30, crf=16):
        self.shape = (h, w, 3)
        self.p = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "bgr24",
             "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
             "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
             "-vf", "scale=out_color_matrix=bt709,format=yuv420p",
             "-colorspace", "bt709", "-color_primaries", "bt709",
             "-color_trc", "bt709", "-color_range", "tv", path], stdin=subprocess.PIPE)
    def write(self, frame):
        if frame.shape != self.shape or frame.dtype != np.uint8:
            raise ValueError("Wrong BGR frame shape or dtype")
        self.p.stdin.write(frame.tobytes())
    def close(self):
        self.p.stdin.close()
        if self.p.wait():
            raise RuntimeError("ffmpeg failed")
```

This path assumes SDR material prepared for Rec.709. Convert HDR or log sources appropriately first. For FFmpeg builds without `reset_sar`, remove that option for square-pixel sources and convert anamorphic footage to square pixels before cropping. Use `decrease` with `pad` in place of `increase` with `crop` when every edge matters.

An input-side `-to` can yield an extra frame when changing rates. Set the output frame count. For a sequence timed to narration or music, pass `frames=round(end_s * fps) - round(start_s * fps)` using absolute timeline marks. The loop below assumes simple consecutive shots, output caption cues and a project-specific `overlay_cutaway` function.

```python
w, h, fps = 1080, 1920, 30
out = Writer("renders/v03_video.mp4", w, h, fps)
count = 0
try:
    for seg in TIMELINE:
        for frame in read_frames(seg.source, seg.t_in, seg.t_out, w, h, fps):
            t = count / fps
            frame = overlay_cutaway(grade(frame, seg.look), t)
            out.write(draw_caption(frame, t, cues))
            count += 1
finally:
    out.close()
```

## Color grading

Build a 256-entry lookup table per channel from curve points and apply it with `cv2.LUT`, which is fast enough for 4K.

```python
import cv2, numpy as np

def curve(points):
    """points: [(in, out), ...] in 0..255, e.g. a gentle S-curve."""
    xs, ys = zip(*points)
    return np.clip(np.interp(np.arange(256), xs, ys), 0, 255).astype(np.uint8)

S_CURVE = curve([(0, 0), (64, 54), (128, 128), (192, 204), (255, 255)])

def grade(frame, look="source"):
    if look == "source":
        return frame
    if look not in ("contrast", "warm"):
        raise ValueError(look)
    b, g, r = cv2.split(frame)
    b, g, r = cv2.LUT(b, S_CURVE), cv2.LUT(g, S_CURVE), cv2.LUT(r, S_CURVE)
    if look == "warm":   # lift reds, pull blues a little
        r = cv2.LUT(r, curve([(0, 6), (255, 255)]))
        b = cv2.LUT(b, curve([(0, 0), (255, 240)]))
    return cv2.merge([b, g, r])

def vignette(frame, strength=0.35):
    h, w = frame.shape[:2]
    k = cv2.getGaussianKernel(w, w * 0.6) @ cv2.getGaussianKernel(h, h * 0.6).T
    mask = (k.T / k.max()) ** strength
    return (frame * mask[..., None]).astype(np.uint8)
```

Match the brightest and darkest clips first and compare adjacent frames with `np.hstack`. Try a quiet background before adding saturation. Check [which color wins the first glance](cuts.md#the-background-wins-the-first-glance).

## Cutaways, crops and Ken Burns

A cutaway replaces or overlays the main picture for a span on the output timeline, while the main audio keeps running underneath.

```python
def ease(x):                               # smoothstep, 0..1
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)

def ken_burns(img, t, dur, w, h, z0=1.0, z1=1.15, pan=(0.0, -0.05)):
    """Slow push on a still. img is larger than w x h; t is seconds into the shot."""
    k = ease(t / dur)
    z = z0 + (z1 - z0) * k
    ih, iw = img.shape[:2]
    scale = max(w / iw, h / ih) * z
    cw, ch = w / scale, h / scale
    cx = iw / 2 + pan[0] * iw * k
    cy = ih / 2 + pan[1] * ih * k
    x0 = int(np.clip(cx - cw / 2, 0, iw - cw)); y0 = int(np.clip(cy - ch / 2, 0, ih - ch))
    crop = img[y0:y0 + int(ch), x0:x0 + int(cw)]
    return cv2.resize(crop, (w, h), interpolation=cv2.INTER_LANCZOS4)

def crossfade(a, b, k):
    return cv2.addWeighted(a, 1 - k, b, k, 0)
```

For a crop that follows the action, track a center point per frame (a face detector or a hand-keyed list of points), smooth it with `scipy.ndimage.gaussian_filter1d(xs, sigma=fps*0.5)`, and crop around the smoothed path. An unsmoothed path looks like camera shake.

Hold a still until the needed detail registers. If the voice refers to a particular row or word, land on it in time to find it. If the speaker changes expression at the end of the line, try returning to the face just before the change.

## Cutouts with rembg

```python
from rembg import remove, new_session
from PIL import Image

session = new_session("isnet-general-use")   # downloads model weights on first use
rgba = remove(Image.open("assets/raw/statue.jpg"), session=session)
rgba.save("assets/cutouts/statue.png")
```

Composite the RGBA over a frame with its alpha:

```python
def over(frame, rgba, x, y):
    h, w = rgba.shape[:2]
    roi = frame[y:y + h, x:x + w].astype(np.float32)
    a = rgba[..., 3:4].astype(np.float32) / 255
    frame[y:y + h, x:x + w] = (rgba[..., :3][..., ::-1] * a + roi * (1 - a)).astype(np.uint8)
    return frame
```

The `[..., ::-1]` converts Pillow's RGB to OpenCV's BGR. Forgetting it turns skies orange.

## Captions

Parse a numbered SRT and cache each caption layer. Use a font with the glyphs you need. Check the rendered line breaks, punctuation and accents at delivery size.

```python
import re
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont

def parse_srt(text):
    ts = r"(\d+):(\d+):(\d+)[,.](\d+)"
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        if not block:
            continue
        lines = block.strip().splitlines()
        m = re.findall(ts, lines[1])
        a, b = [int(h) * 3600 + int(mi) * 60 + int(s) + int(ms) / 1000 for h, mi, s, ms in m]
        cues.append((a, b, " ".join(lines[2:])))
    return cues

FONT = ImageFont.truetype("assets/fonts/Inter-Bold.ttf", 64)

@lru_cache(maxsize=4)
def caption_layer(text, w, h):
    """An RGBA overlay with the caption, wrapped and stroked, in the lower third."""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if d.textlength(trial, font=FONT) > w * 0.82 and line:
            lines.append(line); line = word
        else:
            line = trial
    lines.append(line)
    step = round(FONT.size * 1.2)
    if len(lines) > 2 or any(d.textlength(ln, font=FONT) > w * 0.82 for ln in lines):
        raise ValueError(f"Reflow this cue or adjust the font: {text}")
    y = min(round(h * 0.70), round(h * 0.8) - len(lines) * step - 6)
    for ln in lines:
        x = (w - d.textlength(ln, font=FONT)) / 2
        d.text((x, y), ln, font=FONT, fill="white", stroke_width=6, stroke_fill="black")
        y += step
    return np.array(img)

def draw_caption(frame, t, cues):
    for a, b, text in cues:
        if a <= t < b:
            return over(frame, caption_layer(text, frame.shape[1], frame.shape[0]), 0, 0)
    return frame
```

Start from a transcript with word timings, using Whisper or `$transcribe-youtube` for YouTube sources. Aim for two lines or less and about 42 characters a line. Consult the destination's safe areas. For vertical video, start by keeping the bottom 20% and right 12% clear. Check faces, controls and the spoken reveal. After edits, regenerate the sidecar `.srt` from the output timeline.

## Animated charts

Draw charts per frame with OpenCV or Pillow, driven by eased progress, so they match the edit's frame rate exactly.

```python
def line_chart(w, h, values, k, color=(80, 200, 255)):
    """Draw the first k (0..1) of a line chart that grows left to right."""
    img = np.zeros((h, w, 3), np.uint8)
    pad = 120
    vmax = max(values)
    pts = [(pad + i * (w - 2 * pad) / (len(values) - 1),
            h - pad - v / vmax * (h - 2 * pad)) for i, v in enumerate(values)]
    n = k * (len(pts) - 1)
    i = int(n)
    shown = pts[:i + 1]
    if i < len(pts) - 1:                   # interpolate the leading point
        f = n - i
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        shown.append((x0 + (x1 - x0) * f, y0 + (y1 - y0) * f))
    poly = np.array(shown, np.int32).reshape(-1, 1, 2)
    cv2.polylines(img, [poly], False, color, 8, cv2.LINE_AA)
    cv2.circle(img, tuple(poly[-1, 0]), 14, color, -1, cv2.LINE_AA)
    return img

# in the render loop: k = ease((t - chart_start) / 2.5)
```

Render at 2x and downscale with `INTER_AREA` for smoother lines. Label the axes and the final value in the same font as the captions. An exponential curve reads best when it starts flat and the camera (a slow crop) follows the leading point upward.

## Audio mix

Decode every source to 48 kHz stereo float WAV with FFmpeg, mix in NumPy, then write one WAV for export.

```python
import numpy as np, subprocess
from scipy.io import wavfile
from scipy.signal import lfilter, oaconvolve

SR = 48000

def load(path, t_in=0, t_out=None):
    cmd = ["ffmpeg", "-v", "error", "-ss", str(float(t_in))]
    if t_out is not None:
        cmd += ["-to", str(float(t_out))]
    cmd += ["-i", path, "-map", "0:a:0", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()

def db(x):
    return 10 ** (x / 20)

def place(track, clip, at_s, gain_db=0.0, *, cue_s=0.0):
    """Align cue_s within clip to at_s on the output timeline."""
    cue, target = round(cue_s * SR), round(at_s * SR)
    if not (0 <= cue < len(clip) and 0 <= target < len(track)):
        raise ValueError("Sync point outside clip or timeline")
    src, dst = max(0, cue - target), max(0, target - cue)
    n = min(len(clip) - src, len(track) - dst)
    track[dst:dst + n] += clip[src:src + n] * db(gain_db)

def fade(clip, fade_in=0.0, fade_out=0.0):
    out = clip.copy()
    for data, seconds in ((out, fade_in), (out[::-1], fade_out)):
        n = min(len(out), round(seconds * SR))
        if n > 0:
            data[:n] *= np.linspace(0, 1, n)[:, None]
    return out
```

Allocate each bus as `np.zeros((round(count * SR / fps), 2), np.float32)`. Round absolute positions so fractional rates stay in sync. Preserve any intentional source offset between the microphone and camera. Check for multiple audio streams before choosing `0:a:0`.

### Ducking

For dialogue over music, try a fast attack, slow release and a gentle dip. Compare a 6 to 10 dB dip to a manual level change across the whole line. Listen for the score surging up between words. Noise or room tone can hold the gain down even when nobody is speaking.

```python
def envelope(x, attack=0.010, release=0.350):
    """Follow the louder absolute channel at each sample."""
    a = np.abs(x).max(axis=1)
    ga, gr = np.exp(-1 / (attack * SR)), np.exp(-1 / (release * SR))
    env = np.empty_like(a); e = 0.0
    for i, v in enumerate(a):              # fine for minutes of audio; use numba if slow
        e = ga * e + (1 - ga) * v if v > e else gr * e + (1 - gr) * v
        env[i] = e
    return env

def duck(music, voice, depth_db=-8.0, threshold_db=-35.0, knee_db=10.0):
    env_db = 20 * np.log10(envelope(voice) + 1e-9)
    k = np.clip((env_db - threshold_db) / knee_db, 0, 1)   # 0 = silent, 1 = speaking
    k = lfilter([0.002], [1, -0.998], k)                    # smooth the gain curve
    return music * db(depth_db * k)[:, None]
```

Use the per-section depth from the timeline when one speaker needs more room. In takeoff-scores the fix for "the music is too loud under McKenna" was a deeper dip for that span only, with the voice level unchanged.

### Place an event by ear

Mark the contact, closest approach or other audible event inside the sound. Align it with the corresponding **output** frame. If the sound has 120 ms of buildup and the light first turns on at frame 60, use `place(sfx, click, 60 / fps, cue_s=0.120)`. A leading cue can provoke a look. A confirmation should follow the action. Listen to the effects alone, then with the score and dialogue. Remove any sound that invents another action or buries a word. See [sound comparisons](cuts.md#sound).

For an abrupt music edit, try a short fade first. If it needs space, send only the portion after the last attack to a wet-only stereo impulse response. Leave out the direct impulse and keep the original once. Use a cleared, gain-adjusted response at the same sample rate.

```python
# dry starts at start_s. send_sample is a sample index within dry.
place(music, dry, start_s)
tail = fade(dry[send_sample:], fade_in=0.005)
wet = oaconvolve(tail, room_ir, mode="full", axes=0)
place(music, wet, start_s + send_sample / SR, gain_db=-9)
```

Keep the first attack clear and check the next consonant. `place` trims material beyond either edge, so extend the picture and buses for any decay you want to keep. Listen through the last frame. A resolved phrase, room tone or deliberate silence can each be an ending.

### Write and normalize

```python
mix = voice + duck(music, voice) + sfx
peak = np.abs(mix).max()
if peak > 0.99:
    mix *= 0.99 / peak
wavfile.write("renders/v03_mix.wav", SR, mix.astype(np.float32))
```

For delivery, normalize the chosen mix in two passes. For A/B comparisons, use the same playback gain across both versions so the louder one doesn't get a free advantage. When comparing processing that changes level, match the perceived loudness of the subject first.

```bash
ffmpeg -nostats -i renders/v03_mix.wav -af loudnorm=I=-14:TP=-1:LRA=11:print_format=json -f null - 2>&1 | sed -n '/^{/,/^}/p'
# Substitute input_i, input_tp, input_lra, input_thresh and target_offset in that order.
ffmpeg -i renders/v03_mix.wav -af "loudnorm=I=-14:TP=-1:LRA=11:measured_I=...:measured_TP=...:measured_LRA=...:measured_thresh=...:offset=...:linear=true" -ar 48000 renders/v03_mix_norm.wav
```

Follow the delivery brief. For a social preview, start around -14 LUFS. Leave deliberate silence alone. If the input reads `-inf`, check that you have the intended audio before applying gain.

## Export

Mux the graded, tagged picture with the normalized mix. Let picture length govern the file. `-shortest` alone can cut off the final hold if audio ends first. `apad` fills any shortfall with silence. If a voice or decay should last longer than the picture, extend the picture first. Padding cannot restore a missing word.

```bash
ffmpeg -n -i renders/v03_video.mp4 -i renders/v03_mix_norm.wav \
  -map 0:v:0 -map 1:a:0 -c:v copy -af apad -shortest \
  -c:a aac -b:a 192k -ar 48000 -movflags +faststart renders/v03.mp4
```

For a different delivery preset or CRF, set it in the frame writer. Stream copy keeps that encode intact.

If you normalize directly into AAC and see a late sync jump, check packet timing with `ffprobe -v error -select_streams a:0 -show_packets -show_entries packet=pts_time,duration_time -of csv=p=0 renders/v03.mp4`. For a continuous, already aligned mix, end the filter chain with `aresample=48000,asetpts=N/SR/TB` to timestamp the output by sample count. Preserve deliberate offsets in the mix before doing this. The intermediate WAV above also keeps the samples contiguous.

## Check the render

```bash
ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,nb_frames,start_time,duration,pix_fmt,color_space,sample_rate,channels -of compact renders/v03.mp4
ffmpeg -nostats -i renders/v03.mp4 -vn -af ebur128=peak=true -f null - 2>&1 | grep -A14 Summary
ffmpeg -v error -i renders/v03.mp4 -vf "fps=1/2,scale=360:-1,tile=6x4" renders/v03_contact_%02d.png
```

Check frame count against the edit, listen for sync at the start and end and confirm true peak after AAC encoding. Contact sheets help spot color jumps and misplaced captions. A sample every two seconds can miss an entire shot.

AAC peaks can exceed the mix ceiling. If the file overshoots, inspect the `FTPK` readings in the same `ebur128` output without the final `grep`. For one loud hit, taper just that event in the mix. For many, lower the true peak target in both normalization passes. Encode again from the mix, then measure the new file.

For a suspected jump at output frame 518 (zero-based), compare the three frames before the cut with the first three after it. At 30 fps the join is at 17.267 s. Play a short excerpt with sound at normal speed, then check it muted and in the full edit.

```bash
ffmpeg -v error -i renders/v03.mp4 -vf "select='between(n,515,520)',scale=324:-2,tile=3x2:padding=3" -frames:v 1 renders/v03_cut518.jpg
ffmpeg -v error -ss 15 -i renders/v03.mp4 -t 4 -c:v libx264 -crf 18 -c:a aac renders/v03_join.mp4
```
