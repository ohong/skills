# Sourcing assets

Every file in a published edit needs a licence you can point to. `scripts/assets.py` searches the sources below, keeps only media whose licence it can read and clear, and writes one ledger row per downloaded file. It uses only the Python standard library.

## Licence rules

| Tier | Licences | Use |
| --- | --- | --- |
| `open` | CC0, Public Domain Mark, "no known copyright restrictions" | Anything, no credit needed (credit the museum anyway when it's easy). |
| `platform` | Pexels License, Pixabay Content License, NASA media guidelines | Free to use in edits, but don't resell the file as-is or imply endorsement. NASA forbids using its logo or implying NASA endorses you. |
| `attribution` | CC BY, CC BY-SA | Only with `--allow-attribution`. Credit the creator, title, licence and link from the ledger. BY-SA asks you to share the edit under the same licence, so avoid it in commercial work. |
| rejected | NC, ND, "rights reserved", "in copyright", missing licence | Never kept. |

The museum's CC0 or public-domain tag is the proof, not the date. Works made before 1900 are almost always out of copyright, but a photograph of one can still carry rights, so skip any pre-1900 work that isn't tagged open. If a record has no licence, treat it as all rights reserved.

## Sources

| Source | Key | Media | Notes |
| --- | --- | --- | --- |
| `aic` | none | image | Art Institute of Chicago, `is_public_domain` filter. Search works, but the image host currently answers automated downloads with a Cloudflare challenge, so ask the user to save picks by hand. |
| `cleveland` | none | image | Cleveland Museum of Art, `cc0=1`. Reliable, large files. |
| `rijksmuseum` | none | image | The new Linked Art API at data.rijksmuseum.nl needs no key; the old keyed API returns 410 Gone. Slower, because each hit is resolved separately. |
| `met` | none | image | The Met Open Access (`isPublicDomain`). Answering 410 to automated clients as of December 2026. Try it, and move on if it fails. |
| `loc` | none | image | Library of Congress, rights marked "no known restrictions" only. Answering 403 as of December 2026. Its documented limit is 20 requests a minute, with a one-hour block for going over. |
| `smithsonian` | `DATA_GOV_API_KEY` | image | Smithsonian Open Access, `CC0` only. |
| `commons` | none | image, video, audio | Wikimedia Commons, licence read from each file's metadata. Mostly CC BY and BY-SA, so use `--allow-attribution` for video. |
| `openverse` | none | image, audio | Searches Flickr, museums, Freesound and others. Anonymous use is rate-limited. |
| `nasa` | none | image, video, audio | NASA Image and Video Library. Original-quality files, often hundreds of MB. |
| `archive` | none | video, audio, image | Internet Archive, only items with a licence URL (Prelinger and other PD films). |
| `pexels` | `PEXELS_API_KEY` | video, image | Modern stock footage, picks the best 1080p+ MP4. |
| `pixabay` | `PIXABAY_API_KEY` | video, image | Stock footage and images. |
| `freesound` | `FREESOUND_API_KEY` | audio | Sound effects, CC0 only. Downloads the high-quality MP3 preview, because originals need OAuth. |
| `europeana` | `EUROPEANA_API_KEY` | image, video, audio | European collections, `reusability=open`. |
| `jamendo` | `JAMENDO_CLIENT_ID` | audio | Music tracks; NC and ND tracks are dropped, so what's left needs credit. |

Run `python3 scripts/assets.py sources` for the live list with key status.

## Keys, once per machine

All keys are free. They live in `~/.config/video-editing/keys.env` (mode 600), or the file named by `VIDEO_EDITING_KEYS`. An environment variable with the same name wins over the file. Any agent on the machine reads the file, so keys are set up once.

The user runs the setup in their own terminal. It prompts for each key without echoing it, checks it against the live API, and saves it:

```bash
python3 scripts/assets.py keys --setup
```

Agents run `python3 scripts/assets.py keys` (add `--verify` to test each one against its API), which shows which keys are present and never prints their values. Don't read the keys file, ask for a key in chat, or put one on a command line.

Where to get each key:

- `DATA_GOV_API_KEY`: https://api.data.gov/signup/ (instant, by email)
- `PEXELS_API_KEY`: https://www.pexels.com/api/new/
- `PIXABAY_API_KEY`: https://pixabay.com/api/docs/ (shown once you're signed in)
- `FREESOUND_API_KEY`: https://freesound.org/apiv2/apply/
- `EUROPEANA_API_KEY`: https://pro.europeana.eu/pages/get-api
- `JAMENDO_CLIENT_ID`: https://devportal.jamendo.com/

## Workflow

1. Search several sources into one candidates file, adding `--append` after the first.
2. Look at the thumbnails or open the `page_url` of the best ones before picking. Check the resolution is enough for the frame (a 1080x1920 Ken Burns push needs at least 1600 px on the short side).
3. `get` the picks. Files go in `assets/raw/` and rows in `assets/credits.csv`, with the file, source, ID, title, creator, date, licence, tier, licence URL, whether credit is required, the page and media URLs, and the date retrieved.
4. Build the end card or description credits from rows where `credit_required` is true.

When a download is refused with a 403 or a bot challenge, the script prints the page to fetch from and the file name to save it as. Ask the user to save it there, then rerun the same `get` command to log it. Never spoof a browser, solve a challenge, or scrape around a block.

## Music and clips you can't clear

Sometimes the right song or a clip from a broadcast isn't licensable. You can use it in a private preview to show the user the idea, as the takeoff-scores project did with "private listening copies". Then:

- Log it in the ledger with tier `preview-only` and the reason, by hand.
- Name every preview-only asset when you hand over a render.
- Before anything is published, replace each one with a cleared asset, or have the user confirm they hold the licence (for example an Epidemic Sound or Artlist subscription, logged with the track ID).

For YouTube or social clips the user owns or has permission to use, `yt-dlp` downloads them. Log the permission in the ledger like any other licence.
