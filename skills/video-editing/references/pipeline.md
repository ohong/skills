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

Phone footage often carries a rotation tag. OpenCV ignores it, so normalize those clips first: `ffmpeg -i in.mov -vf "scale=trunc(iw/2)*2:trunc(ih/2)*2" -c:v libx264 -crf 12 -an norm.mp4` (FFmpeg applies the rotation on re-encode).

## Read frames, write through FFmpeg

Seek with FFmpeg instead of `cv2.VideoCapture.set`, because FFmpeg is frame-accurate and handles every codec.

```python
import numpy as np, subprocess

def read_frames(path, t_in, t_out, w, h, fps=30):
    """Yield BGR frames from [t_in, t_out), scaled and padded to w x h."""
    vf = (f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,"
          f"crop={w}:{h}")
    cmd = ["ffmpeg", "-v", "error", "-ss", str(t_in), "-to", str(t_out), "-i", path,
           "-vf", vf, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size = w * h * 3
    while (buf := p.stdout.read(size)) and len(buf) == size:
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 3).copy()
    p.wait()

class Writer:
    """Pipe frames into FFmpeg. Render video silent, then mux the mix in at export."""
    def __init__(self, path, w, h, fps=30, crf=16):
        self.p = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
             "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
             "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
             "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)
    def write(self, frame):
        self.p.stdin.write(frame.tobytes())
    def close(self):
        self.p.stdin.close()
        if self.p.wait():
            raise RuntimeError("ffmpeg failed")
```

The render loop walks the timeline and calls one frame function per segment:

```python
w, h, fps = 1080, 1920, 30
out = Writer("renders/v03_video.mp4", w, h, fps)
for seg in TIMELINE:
    for i, frame in enumerate(read_frames(seg.source, seg.t_in, seg.t_out, w, h, fps)):
        t = seg.start + i / fps            # time on the output timeline
        frame = grade(frame, seg.look)
        frame = overlay_cutaway(frame, t)
        frame = draw_caption(frame, t)
        out.write(frame)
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

def grade(frame, look="warm"):
    b, g, r = cv2.split(frame)
    b, g, r = cv2.LUT(b, S_CURVE), cv2.LUT(g, S_CURVE), cv2.LUT(r, S_CURVE)
    if look == "warm":   # lift reds, pull blues a little
        r = cv2.LUT(r, curve([(0, 6), (255, 255)]))
        b = cv2.LUT(b, curve([(0, 0), (255, 240)]))
    out = cv2.merge([b, g, r])
    hsv = cv2.cvtColor(out, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 1] *= 1.08                    # saturation
    return cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR)

def vignette(frame, strength=0.35):
    h, w = frame.shape[:2]
    k = cv2.getGaussianKernel(w, w * 0.6) @ cv2.getGaussianKernel(h, h * 0.6).T
    mask = (k.T / k.max()) ** strength
    return (frame * mask[..., None]).astype(np.uint8)
```

Match mixed sources to one look before styling them: grade the brightest and darkest clips first, and compare frames side by side with `np.hstack`.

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

Hold a still for at least 1.5 s and a clip for at least as long as it takes to read what's in it. A cutaway that lingers past its point reads as filler, so end it on the next beat of the speech.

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

Parse an SRT, then draw with Pillow, which handles real fonts, kerning and emoji. Draw once per caption change, not once per frame.

```python
import re
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont

def parse_srt(text):
    ts = r"(\d+):(\d+):(\d+)[,.](\d+)"
    cues = []
    for block in text.strip().split("\n\n"):
        lines = block.strip().splitlines()
        m = re.findall(ts, lines[1])
        a, b = [int(h) * 3600 + int(mi) * 60 + int(s) + int(ms) / 1000 for h, mi, s, ms in m]
        cues.append((a, b, " ".join(lines[2:])))
    return cues

FONT = ImageFont.truetype("assets/fonts/Inter-Bold.ttf", 64)

@lru_cache(maxsize=64)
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
    y = int(h * 0.70)
    for ln in lines:
        x = (w - d.textlength(ln, font=FONT)) / 2
        d.text((x, y), ln, font=FONT, fill="white", stroke_width=6, stroke_fill="black")
        y += int(FONT.size * 1.2)
    return np.array(img)

def draw_caption(frame, t, cues):
    for a, b, text in cues:
        if a <= t < b:
            return over(frame, caption_layer(text, frame.shape[1], frame.shape[0]), 0, 0)
    return frame
```

Get the SRT from a transcript with word timings (Whisper, or the `$transcribe-youtube` skill for YouTube sources). Keep cues to two lines and about 42 characters a line, and keep them clear of the platform's UI: on vertical video, nothing important in the bottom 20% or the right 12%. When you cut the timeline, regenerate the SRT from it rather than editing timestamps by hand. Write the same cues out as the sidecar `.srt`.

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
from scipy.signal import lfilter

SR = 48000

def load(path, t_in=0, t_out=None):
    cmd = ["ffmpeg", "-v", "error", "-ss", str(t_in)] + (["-to", str(t_out)] if t_out else []) + \
          ["-i", path, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()

def db(x):
    return 10 ** (x / 20)

def place(track, clip, at_s, gain_db=0.0):
    i = int(at_s * SR)
    end = min(len(track), i + len(clip))
    track[i:end] += clip[:end - i] * db(gain_db)

def fade(clip, fade_in=0.0, fade_out=0.0):
    out = clip.copy()
    if fade_in:  n = int(fade_in * SR);  out[:n] *= np.linspace(0, 1, n)[:, None]
    if fade_out: n = int(fade_out * SR); out[-n:] *= np.linspace(1, 0, n)[:, None]
    return out
```

### Ducking

Duck the music under the voice with an envelope follower on the voice track: fast attack, slow release, and a gentle depth. A dip of 6 to 10 dB keeps the music present. Ducking it to near silence every time someone speaks is the sound behind the first takeoff-scores note, "too much like a ducking ad".

```python
def envelope(x, attack=0.010, release=0.350):
    """Peak follower on mono |x|, in linear amplitude."""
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

### SFX and the ending

Layer whooshes and hits slightly before the cut they belong to (the transient lands on the cut; for a whoosh, the peak lands about 2 frames early). Keep SFX 6 to 12 dB under the voice. Make sure the music covers the ending: end on a resolved phrase or a hit with a natural decay, and let the picture go to black inside that decay rather than cutting the audio at the last frame.

### Write and normalize

```python
mix = voice + duck(music, voice) + sfx
peak = np.abs(mix).max()
if peak > 0.99:
    mix *= 0.99 / peak
wavfile.write("renders/v03_mix.wav", SR, mix.astype(np.float32))
```

Normalize loudness in two passes so it's accurate (the one-pass `loudnorm` filter is dynamic and audibly pumps):

```bash
ffmpeg -i renders/v03_mix.wav -af loudnorm=I=-14:TP=-1:LRA=11:print_format=json -f null - 2>&1 | tail -12
# then feed the measured values back in:
ffmpeg -i renders/v03_mix.wav -af "loudnorm=I=-14:TP=-1:LRA=11:measured_I=...:measured_TP=...:measured_LRA=...:measured_thresh=...:offset=...:linear=true" -ar 48000 renders/v03_mix_norm.wav
```

Use -14 LUFS for social platforms and YouTube, and -16 LUFS for podcasts and the web.

## Export

Mux the silent picture with the normalized mix and tag the color space so players don't shift the colors:

```bash
ffmpeg -y -i renders/v03_video.mp4 -i renders/v03_mix_norm.wav \
  -map 0:v -map 1:a -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
  -c:a aac -b:a 192k -ar 48000 -movflags +faststart -shortest renders/v03.mp4
```

If the picture was written at CRF 16 above, this re-encode costs little. To skip it, write the final encode straight from the frame loop with these flags and mux with `-c:v copy`.

## Check the render

```bash
ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,pix_fmt,sample_rate,channels -of compact renders/v03.mp4
ffmpeg -i renders/v03.mp4 -af ebur128=peak=true -f null - 2>&1 | grep -A8 Summary
ffmpeg -v error -i renders/v03.mp4 -vf "fps=1/2,scale=360:-1,tile=6x4" -frames:v 1 renders/v03_contact.png
```

Look at the contact sheet before sending the render. It catches black frames, unsynced cutaways, captions in the wrong place and grading jumps faster than watching.
