#!/usr/bin/env python3
"""Find and download openly licensed images, footage, music, and sound effects, logging every file's licence.

    python3 scripts/assets.py keys                 # which keys this machine has (never prints values)
    python3 scripts/assets.py keys --setup         # one-time, interactive: paste and verify free keys
    python3 scripts/assets.py sources              # every source, its media, licence tier, key
    python3 scripts/assets.py search aic "harbor at night" --n 10 --out assets/candidates.jsonl
    python3 scripts/assets.py get assets/candidates.jsonl --pick 1,4 --dir assets/raw --ledger assets/credits.csv

Licence tiers: open (public domain, CC0), attribution (CC BY, CC BY-SA: credit required),
platform (Pexels, Pixabay, NASA: free reuse under the platform's own terms). Anything else, including
NC, ND, "rights reserved", or a missing licence, is rejected at search time and never downloaded.
`search` keeps open and platform results by default; add --allow-attribution to keep CC BY and CC BY-SA.

Keys live in one file per machine, ~/.config/video-editing/keys.env (override with VIDEO_EDITING_KEYS),
mode 0600. Environment variables of the same name take precedence. Standard library only.
"""
from __future__ import annotations

import argparse
import csv
import getpass
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

UA = "video-editing-skill/1.0 (+https://github.com/ohong/skills)"
KEYS_FILE = Path(os.environ.get("VIDEO_EDITING_KEYS", Path.home() / ".config" / "video-editing" / "keys.env"))

KEYS = {
    "DATA_GOV_API_KEY": ("Smithsonian Open Access (and other api.data.gov services)", "https://api.data.gov/signup/"),
    "PEXELS_API_KEY": ("Pexels stock video and photos", "https://www.pexels.com/api/new/"),
    "PIXABAY_API_KEY": ("Pixabay stock video and images", "https://pixabay.com/api/docs/ (log in, the key is on that page)"),
    "FREESOUND_API_KEY": ("Freesound sound effects (CC0 filter)", "https://freesound.org/apiv2/apply/"),
    "EUROPEANA_API_KEY": ("Europeana: European museums, archives, and film", "https://pro.europeana.eu/pages/get-api"),
    "JAMENDO_CLIENT_ID": ("Jamendo music (CC BY and CC BY-SA tracks only)", "https://devportal.jamendo.com/"),
}

ALLOW_ATTRIBUTION = False  # set by `search --allow-attribution`; sources that can filter server-side read it

LEDGER_FIELDS = ["file", "source", "id", "title", "creator", "date", "media", "license", "tier",
                 "license_url", "credit_required", "page_url", "media_url", "retrieved"]


class SourceError(RuntimeError):
    pass


# ---------- keys ----------

def read_keys_file() -> dict[str, str]:
    if not KEYS_FILE.is_file():
        return {}
    out = {}
    for line in KEYS_FILE.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip().removeprefix("export ").strip()] = v.strip().strip("'\"")
    return out


def key(name: str) -> str:
    value = os.environ.get(name) or read_keys_file().get(name)
    if not value:
        label, url = KEYS[name]
        raise SourceError(f"{name} is not set ({label}). Ask the user to run, once on this machine: "
                          f"python3 {Path(__file__).resolve()} keys --setup   (free key: {url})")
    return value


def write_keys_file(values: dict[str, str]) -> None:
    KEYS_FILE.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(KEYS_FILE.parent, 0o700)
    body = "# video-editing skill API keys. Written by assets.py keys --setup.\n"
    body += "".join(f"{k}={v}\n" for k, v in sorted(values.items()) if v)
    fd, tmp = tempfile.mkstemp(dir=KEYS_FILE.parent)
    with os.fdopen(fd, "w") as fh:
        fh.write(body)
    os.chmod(tmp, 0o600)
    os.replace(tmp, KEYS_FILE)


def verify_key(name: str, value: str) -> str | None:
    """Return None if the key works, else a short reason. Makes one tiny live request."""
    probes = {
        "DATA_GOV_API_KEY": lambda v: http_json(f"https://api.si.edu/openaccess/api/v1.0/search?q=moon&rows=1&api_key={v}"),
        "PEXELS_API_KEY": lambda v: http_json("https://api.pexels.com/v1/search?query=sky&per_page=1", {"Authorization": v}),
        "PIXABAY_API_KEY": lambda v: http_json(f"https://pixabay.com/api/?key={v}&q=sky&per_page=3"),
        "FREESOUND_API_KEY": lambda v: http_json(f"https://freesound.org/apiv2/search/text/?query=door&page_size=1&token={v}"),
        "EUROPEANA_API_KEY": lambda v: http_json(f"https://api.europeana.eu/record/v2/search.json?query=sea&rows=1&wskey={v}"),
        "JAMENDO_CLIENT_ID": lambda v: _jamendo_probe(v),
    }
    try:
        probes[name](urllib.parse.quote(value, safe=""))
        return None
    except SourceError as exc:
        return str(exc)[:160]


def _jamendo_probe(v):
    data = http_json(f"https://api.jamendo.com/v3.0/tracks/?client_id={v}&format=json&limit=1")
    if data.get("headers", {}).get("status") != "success":
        raise SourceError(data.get("headers", {}).get("error_message", "rejected"))


def cmd_keys(args) -> int:
    stored = read_keys_file()
    if args.setup:
        if not sys.stdin.isatty():
            print("Run --setup yourself in a terminal: it reads keys with hidden input.", file=sys.stderr)
            return 2
        print(f"Keys are saved to {KEYS_FILE} (mode 0600). Press Enter to skip or keep an existing key.\n")
        for name, (label, url) in KEYS.items():
            have = "saved" if stored.get(name) else ("in environment" if os.environ.get(name) else "missing")
            print(f"{name}: {label}\n  get one free at {url}\n  currently {have}")
            value = getpass.getpass("  paste key (hidden): ").strip()
            if not value:
                continue
            problem = verify_key(name, value)
            if problem:
                print(f"  not saved, the key failed a test request: {problem}")
                continue
            stored[name] = value
            write_keys_file(stored)
            print("  verified and saved")
        print()
    for name, (label, _url) in KEYS.items():
        where = "env" if os.environ.get(name) else ("file" if stored.get(name) else "-")
        state = "missing"
        if where != "-":
            state = "set"
            if args.verify:
                problem = verify_key(name, os.environ.get(name) or stored[name])
                state = "ok" if not problem else f"FAILED ({problem})"
        print(f"{name:20} {where:5} {state:10} {label}")
    print(f"\nNo key needed: {', '.join(n for n, s in SOURCES.items() if not s['key'])}")
    return 0


# ---------- http ----------

def http_json(url: str, headers: dict | None = None, retries: int = 2):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=40) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 502, 503) and attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            redacted = re.sub(r"(api_key|key|token|wskey|client_id)=[^&]+", r"\1=REDACTED", url)
            raise SourceError(f"HTTP {exc.code} from {redacted}") from None
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt < retries:
                time.sleep(2)
                continue
            raise SourceError(f"network error: {exc}") from None


def q(s: str) -> str:
    return urllib.parse.quote(s)


def rec(source, id, title, creator, date_, media, license, tier, license_url, page_url, media_url, **extra):
    return {"source": source, "id": str(id), "title": (title or "").strip(), "creator": (creator or "").strip(),
            "date": str(date_ or ""), "media": media, "license": license, "tier": tier,
            "license_url": license_url or "", "credit_required": tier == "attribution",
            "page_url": page_url or "", "media_url": media_url or "", **extra}


def classify(text: str) -> str | None:
    """Map free-form licence text or URL to a tier. None means reject."""
    t = (text or "").lower()
    if not t or "rights reserved" in t or "in copyright" in t or "inc/" in t:
        return None
    if re.search(r"\bnc\b|-nc|noncommercial|non-commercial|\bnd\b|-nd|noderiv", t):
        return None
    if "cc0" in t or "publicdomain" in t or "public domain" in t or "pdm" in t or "no known copyright" in t or t.startswith("pd-"):
        return "open"
    if re.search(r"cc[ -]?by(-sa)?\b|creativecommons\.org/licenses/by(-sa)?/", t):
        return "attribution"
    return None


# ---------- sources ----------
# Each returns a list of records. Rejected records are dropped by the caller via the tier field.

def s_aic(query, n, media):
    fields = "id,title,artist_display,date_display,image_id,is_public_domain"
    url = (f"https://api.artic.edu/api/v1/artworks/search?q={q(query)}&limit={n}&fields={fields}"
           f"&query[term][is_public_domain]=true")
    data = http_json(url, {"AIC-User-Agent": UA})
    iiif = data.get("config", {}).get("iiif_url", "https://www.artic.edu/iiif/2")
    return [rec("aic", a["id"], a["title"], a.get("artist_display"), a.get("date_display"), "image",
                "CC0", "open" if a.get("is_public_domain") else None,
                "https://creativecommons.org/publicdomain/zero/1.0/",
                f"https://www.artic.edu/artworks/{a['id']}", f"{iiif}/{a['image_id']}/full/1686,/0/default.jpg")
            for a in data.get("data", []) if a.get("image_id")]


def s_met(query, n, media):
    ids = http_json(f"https://collectionapi.metmuseum.org/public/collection/v1/search?hasImages=true&q={q(query)}")
    out = []
    for oid in (ids.get("objectIDs") or [])[: n * 3]:
        if len(out) >= n:
            break
        try:
            o = http_json(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}")
        except SourceError:
            continue
        if o.get("isPublicDomain") and o.get("primaryImage"):
            out.append(rec("met", oid, o.get("title"), o.get("artistDisplayName"), o.get("objectDate"), "image",
                           "CC0 (Met Open Access)", "open", "https://creativecommons.org/publicdomain/zero/1.0/",
                           o.get("objectURL"), o["primaryImage"]))
    return out


def s_cleveland(query, n, media):
    data = http_json(f"https://openaccess-api.clevelandart.org/api/artworks/?q={q(query)}&cc0=1&has_image=1&limit={n}")
    out = []
    for a in data.get("data", []):
        imgs = a.get("images") or {}
        img = (imgs.get("print") or imgs.get("web") or {}).get("url")
        creator = "; ".join(c.get("description", "") for c in a.get("creators") or [])
        out.append(rec("cleveland", a["id"], a.get("title"), creator, a.get("creation_date"), "image",
                       a.get("share_license_status", ""), "open" if a.get("share_license_status") == "CC0" else None,
                       "https://creativecommons.org/publicdomain/zero/1.0/", a.get("url"), img))
    return [r for r in out if r["media_url"]]


def s_smithsonian(query, n, media):
    k = key("DATA_GOV_API_KEY")
    url = (f"https://api.si.edu/openaccess/api/v1.0/search?q={q(query + ' AND online_media_type:Images')}"
           f"&rows={n * 2}&api_key={q(k)}")
    out = []
    for row in http_json(url).get("response", {}).get("rows", []):
        dnr = row.get("content", {}).get("descriptiveNonRepeating", {})
        access = dnr.get("metadata_usage", {}).get("access", "")
        mediae = (dnr.get("online_media") or {}).get("media") or []
        img = next((m for m in mediae if m.get("type") == "Images"), None)
        if not img or access != "CC0":
            continue
        free = row.get("content", {}).get("freetext", {})
        creator = "; ".join(x.get("content", "") for x in free.get("name", [])[:2])
        when = "; ".join(x.get("content", "") for x in free.get("date", [])[:1])
        out.append(rec("smithsonian", row.get("id"), row.get("title"), creator, when, "image", "CC0", "open",
                       "https://creativecommons.org/publicdomain/zero/1.0/",
                       dnr.get("record_link") or dnr.get("guid"), img.get("content")))
    return out[:n]


def s_rijksmuseum(query, n, media):
    hits = http_json(f"https://data.rijksmuseum.nl/search/collection?description={q(query)}&imageAvailable=true")
    items = hits.get("orderedItems", [])
    if not items:
        hits = http_json(f"https://data.rijksmuseum.nl/search/collection?title={q(query)}&imageAvailable=true")
        items = hits.get("orderedItems", [])
    out = []
    for it in items[:n]:
        try:
            o = http_json(it["id"], {"Accept": "application/ld+json"})
        except SourceError:
            continue
        names = [i for i in o.get("identified_by", []) if i.get("type") == "Name"]
        title = next((x["content"] for x in names if any(l.get("_label") == "English" for l in x.get("language", []))), None)
        title = title or (names[0]["content"] if names else "")
        creator = ""
        for part in (o.get("produced_by") or {}).get("part", []):
            for who in part.get("carried_out_by", []):
                en = [x["@value"] for x in who.get("notation", []) if x.get("@language") == "en"]
                creator = creator or (en[0] if en else "")
        img, lic = "", ""
        for subj in o.get("subject_of", []):
            for dobj in subj.get("digitally_carried_by", []):
                for ap in dobj.get("access_point", []):
                    img = img or ap.get("id", "")
                for ref in dobj.get("referred_to_by", []):
                    lic = lic or ref.get("_label", "")
        if img:
            out.append(rec("rijksmuseum", it["id"].rsplit("/", 1)[-1], title, creator, "", "image", lic or "unknown",
                           classify(lic), "https://creativecommons.org/publicdomain/zero/1.0/", it["id"], img))
    return out


def s_commons(query, n, media):
    filt = {"image": " filetype:bitmap", "video": " filetype:video", "audio": " filetype:audio"}.get(media, "")
    url = ("https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6"
           f"&gsrlimit={n}&gsrsearch={q(query + filt)}&prop=imageinfo&iiprop=url|extmetadata|mime&iiurlwidth=2400")
    data = http_json(url)
    for _ in range(3):  # Commons answers HTTP 200 with an error body when search is overloaded
        if "error" not in data:
            break
        time.sleep(3)
        data = http_json(url)
    if "error" in data:
        raise SourceError(f"Commons: {data['error'].get('info', data['error'])}")
    pages = (data.get("query") or {}).get("pages", {})
    out = []
    for p in sorted(pages.values(), key=lambda p: p.get("index", 0)):
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        val = lambda k: re.sub(r"<[^>]+>", "", (meta.get(k) or {}).get("value", ""))
        lic = val("LicenseShortName")
        mime = ii.get("mime", "")
        kind = "video" if mime.startswith("video") else "audio" if mime.startswith("audio") else "image"
        # Full-resolution original for video and audio; for images the 2400px rendition is plenty and smaller.
        media_url = ii.get("thumburl") if kind == "image" and ii.get("thumburl") else ii.get("url")
        out.append(rec("commons", p.get("pageid"), p.get("title", "").removeprefix("File:"), val("Artist"),
                       val("DateTimeOriginal"), kind, lic, classify(lic + " " + val("LicenseUrl")),
                       val("LicenseUrl"), ii.get("descriptionurl"), media_url))
    return out


def s_loc(query, n, media):
    data = http_json(f"https://www.loc.gov/photos/?q={q(query)}&fo=json&c={n * 2}&fa=online-format:image")
    out = []
    for r in data.get("results", []):
        rights = " ".join(r.get("rights_advisory") or r.get("item", {}).get("rights_advisory") or [])
        imgs = r.get("image_url") or []
        if not imgs or "no known restrictions" not in rights.lower():
            continue
        # image_url is ordered small to large; the last entry is the largest JPEG.
        out.append(rec("loc", r.get("id"), r.get("title"), "; ".join(r.get("contributor") or [])[:120], r.get("date"),
                       "image", rights.strip()[:120], "open", "https://www.loc.gov/legal/", r.get("url") or r.get("id"),
                       imgs[-1].split("#")[0]))
    return out[:n]


def s_nasa(query, n, media):
    mt = media if media in ("image", "video", "audio") else "image,video"
    data = http_json(f"https://images-api.nasa.gov/search?q={q(query)}&media_type={mt}&page_size={n}")
    out = []
    for it in data.get("collection", {}).get("items", [])[:n]:
        d = (it.get("data") or [{}])[0]
        out.append(rec("nasa", d.get("nasa_id"), d.get("title"), d.get("photographer") or d.get("center"),
                       (d.get("date_created") or "")[:10], d.get("media_type"),
                       "NASA media guidelines (generally not copyrighted)", "platform",
                       "https://www.nasa.gov/nasa-brand-center/images-and-media/",
                       f"https://images.nasa.gov/details/{d.get('nasa_id')}", it.get("href"),
                       note="Check the description for third-party credits; NASA logos and identifiable people need care."))
    return out


def s_archive(query, n, media):
    mt = {"video": "movies", "audio": "audio", "image": "image"}.get(media, "movies")
    # Only items that declare a licence URL; classify() then drops NC, ND, and anything unrecognised.
    qs = f"({query}) AND mediatype:{mt} AND licenseurl:[* TO *]"
    url = ("https://archive.org/advancedsearch.php?output=json&fl[]=identifier&fl[]=title&fl[]=creator&fl[]=date"
           f"&fl[]=licenseurl&rows={n}&q={q(qs)}")
    out = []
    for d in http_json(url).get("response", {}).get("docs", []):
        creator = d.get("creator")
        creator = "; ".join(creator) if isinstance(creator, list) else creator
        out.append(rec("archive", d["identifier"], d.get("title"), creator, d.get("date", "")[:10], media or "video",
                       d.get("licenseurl", ""), classify(d.get("licenseurl", "")), d.get("licenseurl"),
                       f"https://archive.org/details/{d['identifier']}", f"archive:{d['identifier']}"))
    return out


def s_openverse(query, n, media):
    kind = "audio" if media == "audio" else "images"
    data = http_json(f"https://api.openverse.org/v1/{kind}/?q={q(query)}&page_size={n}"
                     f"&license={'cc0,pdm,by,by-sa' if ALLOW_ATTRIBUTION else 'cc0,pdm'}")
    return [rec("openverse", r["id"], r.get("title"), r.get("creator"), "", "audio" if kind == "audio" else "image",
                f"{r.get('license', '').upper()} {r.get('license_version') or ''}".strip(),
                classify(r.get("license_url", "") + " " + r.get("license", "")), r.get("license_url"),
                r.get("foreign_landing_url"), r.get("url"), provider=r.get("source", ""))
            for r in data.get("results", [])]


def s_pexels(query, n, media):
    h = {"Authorization": key("PEXELS_API_KEY")}
    if media == "image":
        data = http_json(f"https://api.pexels.com/v1/search?query={q(query)}&per_page={n}", h)
        return [rec("pexels", p["id"], p.get("alt"), p.get("photographer"), "", "image", "Pexels License", "platform",
                    "https://www.pexels.com/license/", p.get("url"), p["src"]["original"]) for p in data.get("photos", [])]
    data = http_json(f"https://api.pexels.com/videos/search?query={q(query)}&per_page={n}", h)
    out = []
    for v in data.get("videos", []):
        files = sorted((f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("height")),
                       key=lambda f: f["height"] * f["width"])
        best = next((f for f in files if min(f["width"], f["height"]) >= 1080), files[-1] if files else None)
        if best:
            out.append(rec("pexels", v["id"], v.get("url", "").rstrip("/").rsplit("/", 1)[-1], (v.get("user") or {}).get("name"),
                           "", "video", "Pexels License", "platform", "https://www.pexels.com/license/", v.get("url"),
                           best["link"], width=v.get("width"), height=v.get("height"), duration=v.get("duration")))
    return out


def s_pixabay(query, n, media):
    k = q(key("PIXABAY_API_KEY"))
    n = max(3, min(n, 200))
    if media == "image":
        data = http_json(f"https://pixabay.com/api/?key={k}&q={q(query)}&per_page={n}&image_type=photo&safesearch=true")
        return [rec("pixabay", h["id"], h.get("tags"), h.get("user"), "", "image", "Pixabay Content License", "platform",
                    "https://pixabay.com/service/license-summary/", h.get("pageURL"), h.get("largeImageURL"))
                for h in data.get("hits", [])]
    data = http_json(f"https://pixabay.com/api/videos/?key={k}&q={q(query)}&per_page={n}&safesearch=true")
    out = []
    for h in data.get("hits", []):
        vids = h.get("videos", {})
        best = next((vids[s] for s in ("large", "medium", "small") if vids.get(s, {}).get("url")), None)
        if best:
            out.append(rec("pixabay", h["id"], h.get("tags"), h.get("user"), "", "video", "Pixabay Content License",
                           "platform", "https://pixabay.com/service/license-summary/", h.get("pageURL"), best["url"],
                           width=best.get("width"), height=best.get("height"), duration=h.get("duration")))
    return out


def s_freesound(query, n, media):
    k = q(key("FREESOUND_API_KEY"))
    fields = "id,name,username,license,url,previews,duration"
    cc0 = q('license:"Creative Commons 0"')
    url = (f"https://freesound.org/apiv2/search/text/?query={q(query)}&page_size={n}&fields={fields}"
           f"&filter={cc0}&token={k}")
    return [rec("freesound", s["id"], s.get("name"), s.get("username"), "", "audio", "CC0", classify(s.get("license", "")),
                s.get("license"), s.get("url"), s.get("previews", {}).get("preview-hq-mp3"), duration=s.get("duration"),
                note="HQ preview MP3 (~128 kbps); the original file needs Freesound OAuth.")
            for s in http_json(url).get("results", [])]


def s_europeana(query, n, media):
    k = q(key("EUROPEANA_API_KEY"))
    typ = {"video": "VIDEO", "audio": "SOUND"}.get(media, "IMAGE")
    url = (f"https://api.europeana.eu/record/v2/search.json?wskey={k}&query={q(query)}&rows={n}"
           f"&reusability=open&media=true&qf=TYPE:{typ}")
    out = []
    for it in http_json(url).get("items", []):
        lic = (it.get("rights") or [""])[0]
        out.append(rec("europeana", it.get("id"), (it.get("title") or [""])[0], (it.get("dcCreator") or [""])[0],
                       (it.get("year") or [""])[0], typ.lower().replace("sound", "audio"), lic, classify(lic), lic,
                       it.get("guid"), (it.get("edmIsShownBy") or [""])[0], provider=(it.get("dataProvider") or [""])[0]))
    return [r for r in out if r["media_url"]]


def s_jamendo(query, n, media):
    k = q(key("JAMENDO_CLIENT_ID"))
    url = (f"https://api.jamendo.com/v3.0/tracks/?client_id={k}&format=json&limit={n * 3}&search={q(query)}"
           f"&audioformat=mp32&include=licenses+musicinfo")
    out = []
    for t in http_json(url).get("results", []):
        lic = t.get("license_ccurl", "")
        if not t.get("audiodownload_allowed", True):
            continue
        out.append(rec("jamendo", t["id"], t.get("name"), t.get("artist_name"), t.get("releasedate"), "audio", lic,
                       classify(lic), lic, t.get("shareurl"), t.get("audiodownload") or t.get("audio"),
                       duration=t.get("duration")))
    return out


SOURCES = {
    "aic": {"fn": s_aic, "key": None, "media": "image", "tier": "open", "about": "Art Institute of Chicago, public-domain filter (image host may challenge bots)"},
    "met": {"fn": s_met, "key": None, "media": "image", "tier": "open", "about": "The Met Open Access (isPublicDomain)"},
    "cleveland": {"fn": s_cleveland, "key": None, "media": "image", "tier": "open", "about": "Cleveland Museum of Art, cc0=1"},
    "rijksmuseum": {"fn": s_rijksmuseum, "key": None, "media": "image", "tier": "open", "about": "Rijksmuseum Linked Art search (no key since the 2025 API change)"},
    "smithsonian": {"fn": s_smithsonian, "key": "DATA_GOV_API_KEY", "media": "image", "tier": "open", "about": "Smithsonian Open Access, CC0 only"},
    "loc": {"fn": s_loc, "key": None, "media": "image", "tier": "open", "about": "Library of Congress photos marked 'No known restrictions'"},
    "commons": {"fn": s_commons, "key": None, "media": "image|video|audio", "tier": "open|attribution", "about": "Wikimedia Commons"},
    "openverse": {"fn": s_openverse, "key": None, "media": "image|audio", "tier": "open|attribution", "about": "Openverse: CC search across Flickr, museums, Freesound and more"},
    "nasa": {"fn": s_nasa, "key": None, "media": "image|video|audio", "tier": "platform", "about": "NASA Image and Video Library"},
    "archive": {"fn": s_archive, "key": None, "media": "video|audio|image", "tier": "open|attribution", "about": "Internet Archive (Prelinger and other PD/CC film)"},
    "pexels": {"fn": s_pexels, "key": "PEXELS_API_KEY", "media": "video|image", "tier": "platform", "about": "Pexels stock footage and photos"},
    "pixabay": {"fn": s_pixabay, "key": "PIXABAY_API_KEY", "media": "video|image", "tier": "platform", "about": "Pixabay stock footage and images"},
    "freesound": {"fn": s_freesound, "key": "FREESOUND_API_KEY", "media": "audio", "tier": "open", "about": "Freesound sound effects, CC0 only"},
    "europeana": {"fn": s_europeana, "key": "EUROPEANA_API_KEY", "media": "image|video|audio", "tier": "open|attribution", "about": "Europeana aggregated European collections"},
    "jamendo": {"fn": s_jamendo, "key": "JAMENDO_CLIENT_ID", "media": "audio", "tier": "attribution", "about": "Jamendo music; NC/ND tracks are dropped"},
}


def cmd_sources(args) -> int:
    for name, s in SOURCES.items():
        print(f"{name:12} {s['media']:18} {s['tier']:18} {s['key'] or 'no key':18} {s['about']}")
    return 0


def cmd_search(args) -> int:
    global ALLOW_ATTRIBUTION
    ALLOW_ATTRIBUTION = args.allow_attribution
    allowed = {"open", "platform"} | ({"attribution"} if args.allow_attribution else set())
    names = list(SOURCES) if args.source == "all" else args.source.split(",")
    unknown = [s for s in names if s not in SOURCES]
    if unknown:
        print(f"Unknown source(s): {', '.join(unknown)}. Run: assets.py sources", file=sys.stderr)
        return 2
    kept, rejected, failures = [], 0, []
    for name in names:
        s = SOURCES[name]
        if args.media and args.media not in s["media"].split("|"):
            continue
        if args.source == "all" and s["key"] and not (os.environ.get(s["key"]) or read_keys_file().get(s["key"])):
            continue
        try:
            results = s["fn"](args.query, args.n, args.media)
        except SourceError as exc:
            failures.append(f"{name}: {exc}")
            continue
        for r in results:
            if r["tier"] in allowed and r["media_url"]:
                kept.append(r)
            else:
                rejected += 1
    offset = 0
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        if args.append and Path(args.out).exists():
            offset = sum(1 for l in Path(args.out).read_text().splitlines() if l.strip())
        with open(args.out, "a" if args.append else "w") as fh:
            for r in kept:
                fh.write(json.dumps(r) + "\n")
    for i, r in enumerate(kept, offset + 1):
        size = f" {r['width']}x{r['height']}" if r.get("width") else ""
        dur = f" {r['duration']}s" if r.get("duration") else ""
        print(f"{i:3}. [{r['source']}:{r['id']}] {r['title'][:70]} | {r['creator'][:40]} | {r['license']} ({r['tier']}){size}{dur}")
        print(f"     {r['page_url']}")
    print(f"\n{len(kept)} kept, {rejected} rejected for licence or missing media" + (f", saved to {args.out}" if args.out else ""))
    for f in failures:
        print(f"FAILED {f}", file=sys.stderr)
    return 1 if failures and not kept else 0


def resolve_media_url(r: dict) -> str:
    url = r["media_url"]
    if r["source"] == "nasa" and url.endswith("collection.json"):
        files = http_json(url)
        pref = (["~orig.mp4", "~large.mp4", "~medium.mp4"] if r["media"] == "video"
                else ["~orig.mp3", "~128k.mp3"] if r["media"] == "audio" else ["~orig.jpg", "~large.jpg", "~orig.png"])
        for suffix in pref:
            hit = next((f for f in files if f.endswith(suffix)), None)
            if hit:
                return hit.replace("http://", "https://").replace(" ", "%20")
        raise SourceError(f"no usable file in {url}")
    if url.startswith("archive:"):
        ident = url.split(":", 1)[1]
        meta = http_json(f"https://archive.org/metadata/{q(ident)}")
        exts = {"video": (".mp4",), "audio": (".mp3", ".flac", ".ogg"), "image": (".jpg", ".png")}[r["media"]]
        files = [f for f in meta.get("files", []) if f.get("name", "").lower().endswith(exts)]
        if not files:
            raise SourceError(f"no {r['media']} file in archive item {ident}")
        best = max(files, key=lambda f: int(f.get("size") or 0))
        return f"https://archive.org/download/{q(ident)}/{q(best['name'])}"
    return url


def download(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as fh:
        while chunk := resp.read(1 << 20):
            fh.write(chunk)
    tmp.replace(dest)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50] or "asset"


def cmd_get(args) -> int:
    records = [json.loads(l) for l in Path(args.candidates).read_text().splitlines() if l.strip()]
    picks = [int(p) for p in args.pick.split(",")] if args.pick != "all" else list(range(1, len(records) + 1))
    out_dir = Path(args.dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger = Path(args.ledger)
    new_ledger = not ledger.exists()
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ok = 0
    with open(ledger, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=LEDGER_FIELDS, extrasaction="ignore")
        if new_ledger:
            w.writeheader()
        for p in picks:
            if not 1 <= p <= len(records):
                print(f"skip {p}: no such candidate", file=sys.stderr)
                continue
            r = records[p - 1]
            if r.get("tier") not in ("open", "platform", "attribution"):
                print(f"skip {p}: licence not cleared ({r.get('license')})", file=sys.stderr)
                continue
            try:
                url = resolve_media_url(r)
                ext = Path(urllib.parse.urlparse(url).path).suffix.lower() or {"video": ".mp4", "audio": ".mp3"}.get(r["media"], ".jpg")
                dest = out_dir / f"{r['source']}-{slug(str(r['id']))}-{slug(r['title'])}{ext[:6]}"
                if not dest.exists():
                    download(url, dest)
            except urllib.error.HTTPError as exc:
                print(f"FAILED {p} [{r['source']}:{r['id']}]: {exc}", file=sys.stderr)
                if exc.code == 403 or exc.headers.get("cf-mitigated"):
                    # Bot protection: never work around it. A person can fetch it and rerun.
                    print(f"  the host blocks automated downloads. Ask the user to save it from {r['page_url']}\n"
                          f"  as {dest}, then rerun this command: existing files are logged without downloading.", file=sys.stderr)
                continue
            except (SourceError, urllib.error.URLError, TimeoutError, OSError) as exc:
                print(f"FAILED {p} [{r['source']}:{r['id']}]: {exc}", file=sys.stderr)
                continue
            w.writerow({**r, "file": str(dest), "media_url": url, "retrieved": date.today().isoformat()})
            ok += 1
            print(f"{dest}  ({r['license']}, {r['tier']})")
    print(f"\n{ok}/{len(picks)} downloaded, logged in {ledger}")
    return 0 if ok == len(picks) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("keys", help="show key status; --setup to add keys")
    k.add_argument("--setup", action="store_true", help="interactive, hidden input; run in a terminal")
    k.add_argument("--verify", action="store_true", help="make one test request per key")
    sub.add_parser("sources", help="list sources")
    s = sub.add_parser("search", help="search one source, a comma list, or all")
    s.add_argument("source")
    s.add_argument("query")
    s.add_argument("--n", type=int, default=10)
    s.add_argument("--media", choices=["image", "video", "audio"])
    s.add_argument("--allow-attribution", action="store_true", help="also keep CC BY and CC BY-SA (credit required)")
    s.add_argument("--out", help="write kept candidates as JSONL")
    s.add_argument("--append", action="store_true", help="append to --out instead of overwriting")
    g = sub.add_parser("get", help="download picked candidates and log them")
    g.add_argument("candidates")
    g.add_argument("--pick", required=True, help="1-based numbers from the search listing, comma-separated, or 'all'")
    g.add_argument("--dir", default="assets/raw")
    g.add_argument("--ledger", default="assets/credits.csv")
    args = ap.parse_args()
    return {"keys": cmd_keys, "sources": cmd_sources, "search": cmd_search, "get": cmd_get}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
