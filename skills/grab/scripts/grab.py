"""Download public media into temporary storage, then publish verified files."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from html import unescape
from html.parser import HTMLParser
from urllib.error import URLError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import Request, urlopen


def run(*args, cwd=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True)


def slug(text):
    text = re.sub(r"https?://\S+|@\w+", " ", unescape(text).lower())
    text = re.sub(r"^\s*(?:turns out |you can |check out )+", "", text)
    words = re.findall(r"[^\W_]+", text.replace("’", "").replace("'", ""))
    keep = []
    for word in words:
        if re.search(r"\d{5,}", word) or len(word) > 24:
            continue
        if len(keep) == 10 or len("-".join(keep + [word])) > 72:
            break
        keep.append(word)
    while keep and keep[-1] in {"a", "an", "the", "and", "with", "in", "of", "to", "for"}:
        keep.pop()
    return "-".join(keep)


def publish(path, folder, name, kind):
    # Use the bytes, never a server-supplied extension or HTML error page.
    mime = run("file", "-b", "--mime-type", path).stdout.strip()
    actual, _, ext = mime.partition("/")
    actual = {"image": "photo", "video": "video"}.get(actual)
    if not actual or (kind and actual != kind):
        raise ValueError(f"Expected {kind or 'media'}, received {mime}")
    probe = run("ffprobe", "-v", "error", "-protocol_whitelist", "file",
                "-select_streams", "v:0", "-show_entries", "stream=width,height",
                "-of", "csv=p=0", path)
    if probe.returncode or not re.fullmatch(r"[1-9]\d*,[1-9]\d*", probe.stdout.strip()):
        raise ValueError("Invalid or unreadable media")
    ext = {"jpeg": "jpg", "quicktime": "mov", "x-matroska": "mkv",
           "x-msvideo": "avi", "x-m4v": "m4v"}.get(ext, ext)
    stem = slug(name) or actual
    for number in range(1, 10001):
        suffix = f"-{number}" if number > 1 else ""
        dest = folder / f"{stem}{suffix}.{ext}"
        try:
            os.link(path, dest)
        except FileExistsError:
            continue
        print(dest, flush=True)
        return
    raise ValueError("Too many files with this name")


def fetch(url, tmp, name, kind):
    if urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("Expected an HTTP or HTTPS link")
    with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as response:
        if response.headers.get_content_type() in ("text/html", "application/xhtml+xml"):
            return response.read(2_000_000).decode("utf-8", "replace"), response.url
        with tempfile.NamedTemporaryFile(dir=tmp, delete=False) as out:
            shutil.copyfileobj(response, out)
    publish(Path(out.name), tmp.parent, name, kind)


def ytdlp(url, tmp, *options):
    return run("yt-dlp", "--ignore-config", "--no-playlist", "--no-progress",
               "--abort-on-unavailable-fragments", "--socket-timeout", "25",
               *options, "--", url, cwd=tmp)


def x_media(url, tmp, post, index, kind, title):
    # yt-dlp filters photos out of its normal output. Read the original post
    # response from its temporary page dumps, excluding quotes and avatars.
    result = ytdlp(url, tmp, "--skip-download", "--write-pages")
    for dump in tmp.glob("*.dump"):
        if dump.stat().st_size > 5_000_000:
            continue
        try:
            data = json.loads(dump.read_bytes())
        except (ValueError, UnicodeError):
            continue
        if not isinstance(data, dict):
            continue
        tweet = ((data.get("data") or {}).get("tweetResult") or {}).get("result") or {}
        tweet = tweet.get("tweet", tweet)
        if tweet.get("rest_id") == post:
            caption = tweet.get("legacy", {}).get("full_text", "")
            items = tweet.get("legacy", {}).get("extended_entities", {}).get("media", [])
        elif data.get("id_str") == post:
            caption = data.get("text", "")
            items = data.get("mediaDetails", [])
        else:
            continue
        saved = 0
        for i, item in enumerate(items, 1):
            media = "photo" if item["type"] == "photo" else "video"
            if (index and i != int(index)) or (kind and kind != media):
                continue
            if media == "photo":
                src = item["media_url_https"] + ":orig"
            else:
                variants = item["video_info"]["variants"]
                mp4 = [v for v in variants if v["content_type"] == "video/mp4"]
                if not mp4:
                    if len(items) == 1:
                        return False
                    raise ValueError(f"No MP4 for attachment {i}")
                src = max(mp4, key=lambda v: v.get("bitrate", 0))["url"]
            name = title or item.get("ext_alt_text") or caption or "x-" + media
            if fetch(src, tmp, name, media):
                raise ValueError("X returned a page instead of media")
            saved += 1
        if saved:
            return True
        if items:
            raise ValueError("No matching attachment on this post")
    if kind == "photo":
        raise ValueError((result.stderr.strip() or "No X photos found").splitlines()[-1])
    return False


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = None
        self.photos = []
        self.video = False
        self.images = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        key = attrs.get("property") or attrs.get("name") or ""
        if key in ("og:title", "twitter:title"):
            self.title = attrs.get("content")
        if tag == "img" and attrs.get("src"):
            self.images.append(attrs["src"])
        if tag == "video" or key.startswith("og:video"):
            self.video = True
        if tag == "meta" and key in ("og:image", "twitter:image") and attrs.get("content"):
            self.photos.append(attrs["content"])


def grab(url, tmp, kind, title):
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise ValueError("Expected an HTTP or HTTPS URL")
    name = title or Path(unquote(parts.path)).stem or parts.hostname
    parser = None
    post = re.search(r"/status(?:es)?/(\d+)(?:/(?:photo|video)/(\d+))?", parts.path)
    if post and re.fullmatch(r"(?:(?:www|mobile)\.)?(?:x|twitter)\.com", parts.hostname):
        if x_media(url, tmp, *post.groups(), kind, title):
            return
    elif not parts.path.lower().endswith((".m3u8", ".mpd")):
        try:
            page = fetch(url, tmp, name, kind)
        except URLError:
            if kind == "photo":
                raise
        else:
            if not page:
                return
            html, base = page
            parser = Page()
            parser.feed(html)
            name = title or parser.title or name
            if not parser.photos and len(parser.images) == 1:
                parser.photos = parser.images
            if kind == "photo":
                if not parser.photos or fetch(urljoin(base, parser.photos[0]), tmp, name, "photo"):
                    raise ValueError("No downloadable page image")
                return
    if kind == "photo":
        raise ValueError("No photo found")
    result = ytdlp(url, tmp, "--print", "after_move:filepath", "--no-simulate",
                    "-o", "%(title).80B [%(id)s].%(ext)s")
    if (parser and parser.photos and not parser.video and not kind
            and not result.stdout and "Unsupported URL" in result.stderr):
        if not fetch(urljoin(base, parser.photos[0]), tmp, name, "photo"):
            return
    for line in result.stdout.splitlines():
        path = Path(line).resolve()
        if path.parent != tmp:
            raise ValueError("Unexpected download path")
        publish(path, tmp.parent, title or path.stem.rsplit(" [", 1)[0], "video")
    if result.returncode or not result.stdout.strip():
        raise ValueError((result.stderr.strip() or "No video found").splitlines()[-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--name", help="Descriptive title without extension")
    parser.add_argument("--kind", choices=("photo", "video"))
    parser.add_argument("-o", type=Path, default=Path.home() / "Downloads")
    args = parser.parse_args()
    try:
        folder = args.o.expanduser().resolve()
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as work:
            grab(args.url, Path(work), args.kind, args.name)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"grab: {error}")
