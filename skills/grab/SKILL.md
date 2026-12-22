---
name: grab
description: Download photos or videos from links, including tweets and X posts, to Downloads.
---

# Grab

Run once per URL from this skill's directory (Python 3, yt-dlp, FFmpeg).

```sh
python3 scripts/grab.py 'URL'
```

Saves to `~/Downloads` (all X attachments by default). Add `--kind photo` or `--kind video` if requested, and `-o 'folder'` for another destination.

Names use lowercase hyphenated words from the caption or title. For vague or opaque names, use `--name 'short descriptive subject'` based on the request or visible content. Avoid IDs.

Link the printed absolute paths. Report any errors. If a page fails, try the requested media's direct URL from the browser once. Never substitute a thumbnail for a video.
