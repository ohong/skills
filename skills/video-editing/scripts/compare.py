"""Play short, matching exports in order, with a letter below each picture."""
import argparse
import json
import os
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def inspect(path):
    fields = ("stream=codec_type,width,height,avg_frame_rate,sample_aspect_ratio,"
              "color_transfer,start_time,duration:stream_side_data=rotation:"
              "frame=media_type,best_effort_timestamp_time")
    data = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-threads", "1", "-show_entries", fields, "-of", "json", path]))
    videos = [s for s in data["streams"] if s["codec_type"] == "video"]
    audio = [s for s in data["streams"] if s["codec_type"] == "audio"]
    if len(videos) != 1 or len(audio) > 1:
        raise ValueError(f"{path} needs one picture and at most one mixed audio track")
    v = videos[0]
    w, h = v["width"], v["height"]
    if (w % 2 or h % 2 or v.get("sample_aspect_ratio", "1:1") not in ("1:1", "N/A")
            or any(s.get("rotation") for s in v.get("side_data_list", []))
            or v.get("color_transfer") in ("smpte2084", "arib-std-b67")):
        raise ValueError(f"{path} needs an upright, square-pixel SDR export with even dimensions")
    if v["avg_frame_rate"] == "0/0":
        raise ValueError(f"Missing frame rate in {path}")
    fps = Fraction(v["avg_frame_rate"])
    times = [float(f["best_effort_timestamp_time"]) for f in data["frames"] if f["media_type"] == "video"]
    if not times or fps <= 0 or any(abs(t - i / fps) > .001 for i, t in enumerate(times)):
        raise ValueError(f"{path} needs constant frame rate starting at zero")
    if audio and (abs(float(audio[0].get("start_time", 0))) > .001
                  or float(audio[0].get("duration", 0)) > len(times) / fps + .025):
        raise ValueError(f"Check the audio offset or extend the picture for the tail in {path}")
    return (w, h, fps), len(times), bool(audio)


def compare(clips, output, work):
    sources = [inspect(path) for path in clips]
    w, h, fps = sources[0][0]
    if any(shape != (w, h, fps) for shape, _, _ in sources):
        raise ValueError("Render the excerpts at the same dimensions and frame rate")
    height = 2 * max(16, round(min(w, h) / 17))
    font = ImageFont.load_default(size=round(height * .7))
    cmd = ["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-filter_complex_threads", "1"]
    graph, pairs, starts = [], [], []
    count = 0
    for i, (path, (_, frames, sound)) in enumerate(zip(clips, sources)):
        letter = chr(ord("A") + i)
        starts.append(f"{letter}  {float(count / fps):.3f} s  {path.name}")
        strip = Image.new("RGB", (w, height), "#171819")
        ImageDraw.Draw(strip).text((w // 2, height // 2), letter, "white", font, anchor="mm")
        label = work / f"{letter}.png"
        strip.save(label)
        cmd += ["-threads", "1", "-i", path, "-framerate", str(fps), "-i", label]
        gap = round(fps * .4) if i < len(clips) - 1 else 0
        samples = round((count + frames + gap) * 48000 / fps) - round(count * 48000 / fps)
        count += frames + gap
        graph.append(f"[{2*i+1}:v]format=yuv420p,tpad=stop_mode=clone:stop={frames-1}[bar{i}]")
        graph.append(f"[{2*i}:v]setsar=1,format=yuv420p[pic{i}]")
        graph.append(f"[pic{i}][bar{i}]vstack=shortest=1,tpad=stop={gap}[v{i}]")
        src = f"[{2*i}:a]aresample=48000,aformat=channel_layouts=stereo" if sound else "anullsrc=r=48000:cl=stereo"
        graph.append(f"{src},apad,atrim=end_sample={samples},asetpts=N/SR/TB[a{i}]")
        pairs.append(f"[v{i}][a{i}]")
    # Framesync can give the first padded frame the timestamp of the last picture.
    graph.append("".join(pairs) + f"concat=n={len(clips)}:v=1:a=1[pictures][mix]")
    graph.append(f"[pictures]settb={1/fps},setpts=N[v]")
    graph.append("[mix]asetpts=N/SR/TB[a]")
    result = work / "comparison.mp4"
    subprocess.run(cmd + ["-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]",
                          "-r", str(fps), "-c:v", "libx264", "-threads", "2", "-crf", "16",
                          "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", result], check=True)
    if inspect(result) != ((w, h + height, fps), count, True):
        raise ValueError("Unexpected frame count or format in the comparison")
    os.link(result, output)
    print("\n".join(starts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clips", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not 2 <= len(args.clips) <= 6 or args.out.suffix.lower() != ".mp4":
        parser.error("Provide two to six short cuts and an .mp4 output")
    if args.out.exists():
        parser.error(f"Choose a new output name. {args.out} exists")
    try:
        with tempfile.TemporaryDirectory(dir=args.out.parent) as work:
            compare([p.resolve(strict=True) for p in args.clips], args.out, Path(work))
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
