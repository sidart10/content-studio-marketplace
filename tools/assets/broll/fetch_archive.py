#!/usr/bin/env python3
"""Find and download archive images (Wikimedia Commons, Library of Congress, NASA) with their licence recorded.

Free public APIs, no keys, no logins. Every result carries title, creator, date, source page, licence and a rights
status; every download writes a JSON sidecar next to the file (`<file>.json`) with the same record, the access date,
the file's sha256 and the broll-manifest usage basis it maps to.

  F=tools/assets/broll/fetch_archive.py
  python3 $F search "telephone switchboard operator 1950s" --source commons|loc|nasa [--limit 10] [--media image|video] [--json]
  python3 $F get commons:File:Some_photo.jpg --out DIR
  python3 $F get https://www.loc.gov/item/2017878594/ --out DIR [--full]        # --full: LoC master TIFF
  python3 $F get nasa:GRC-1968-C-00447 --out DIR
  python3 $F get <id> --out DIR --sid-ok "Sid's exact words"                    # BY-SA or unclear rights only
  python3 $F --self-test                                                       # offline, saved sample responses

Rights status (the `status` field):
  ok              public domain, CC0, PD mark, "no known restrictions" (LoC/Flickr Commons wording), NASA's own media
  ok_attribution  CC BY (any version): usable, with the attribution line on screen or in the description
  needs_sid_ok    CC BY-SA, GFDL or other share-alike/copyleft: share-alike would bind the video, so Sid decides
  unclear         rights not evaluated, mixed sources, a non-NASA credit on a NASA item, no licence field: Sid decides
  rejected        NC, ND, fair use or non-free: never downloaded, not even with --sid-ok
`get` downloads ok and ok_attribution items; needs_sid_ok and unclear need --sid-ok with Sid's words (recorded in the
sidecar). Register the file in the episode's broll manifest afterwards with the printed `broll_manifest.py add` line.
NASA items also carry NASA's media guidelines: no implied endorsement, and the NASA insignia and logos are not free
to use.

Search is the archive's own full-text search, so search in the archive's words; a query with no hits on one source
(NASA has nothing for most pre-space-age subjects) is a normal answer, not an error.

Portions adapted from Moh4696/cinematic-skill (skills/cinematic-film/scripts/fetch_commons.py, commit bf43556),
MIT License.
Copyright (c) 2026 exploraX
Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so, subject to the following conditions:
The above copyright notice and this permission notice shall be included in all copies or substantial portions of
the Software.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
Changes: restated the Commons API call, metadata reader and retry loop; CC BY-SA moved from "free" to needs_sid_ok,
NC/ND refused outright; added the Library of Congress JSON API and NASA Image and Video Library; per-file JSON
sidecars instead of photos.json/credits.md; offline self-test.
"""
import argparse
import datetime
import hashlib
import html
import json
import os
import re
import shlex
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

VERSION = "fetch_archive/1"
UA = "ContentStudio-fetch_archive/1.0 (+https://github.com/sidart10/content-studio-marketplace; archive research, low volume)"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
LOC_BASE = "https://www.loc.gov"
NASA_API = "https://images-api.nasa.gov"
SOURCES = ("commons", "loc", "nasa")
SOURCE_NAMES = {"commons": "Wikimedia Commons", "loc": "Library of Congress", "nasa": "NASA Image and Video Library"}
DOWNLOADABLE = ("ok", "ok_attribution")
NEEDS_SID = ("needs_sid_ok", "unclear")


# ---------------------------------------------------------------- network

def http_get(url, *, as_json=True, timeout=60):
    """GET with the studio user agent; retries 429/503 with backoff (Wikimedia asks for both)."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json" if as_json else "*/*"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
            return json.loads(body) if as_json else body
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 3:
                time.sleep(3 * (attempt + 1))
                continue
            raise


def https(url):
    return "https://" + url[len("http://"):] if url and url.startswith("http://") else url


# ---------------------------------------------------------------- text helpers

def clean(v):
    """HTML to plain text: drop hidden spans/divs (Commons hides QuickStatements and duplicate names in them)."""
    if isinstance(v, list):
        v = "; ".join(str(x) for x in v if x)
    v = str(v or "")
    v = re.sub(r'<(\w+)[^>]*style="display:\s*none;?"[^>]*>.*?</\1>', "", v, flags=re.S | re.I)
    v = re.sub(r"<[^>]+>", " ", v)
    return re.sub(r"\s+", " ", html.unescape(v)).strip()


def first(*vals):
    for v in vals:
        if isinstance(v, list):
            v = next((x for x in v if x), "")
        if v:
            return clean(v)
    return ""


# ---------------------------------------------------------------- licence rules

def classify(text, code=""):
    """(status, reason) for a licence label or rights statement. Order matters: NC/ND beat SA beat BY."""
    raw = f"{code} {text}".lower()
    tokens = set(re.split(r"[^a-z0-9]+", raw))
    if not raw.strip():
        return "unclear", "no licence or rights field"
    if (tokens & {"nc", "nd"} or "noncommercial" in raw or "non-commercial" in raw or "noderiv" in raw
            or "no derivative" in raw or "fair use" in raw or "non-free" in raw or "all rights reserved" in raw):
        return "rejected", "non-commercial, no-derivatives or non-free: never used"
    if "sa" in tokens or "sharealike" in raw or "share alike" in raw or "share-alike" in raw:
        return "needs_sid_ok", "share-alike: the video would inherit the licence"
    if "gfdl" in tokens or "free art" in raw or "copyleft" in raw:
        return "needs_sid_ok", "copyleft licence: Sid decides"
    if "not evaluated" in raw or "may be restricted" in raw or "restricted" in tokens or "permission" in tokens:
        return "unclear", "rights not cleared by the archive"
    if (tokens & {"pd", "cc0"} or "public domain" in raw or re.search(r"\bpd-", raw)
            or "no known copyright restrictions" in raw or "no known restrictions" in raw or raw.strip() == "no restrictions"):
        return "ok", "public domain or no known restrictions"
    if "by" in tokens and ("cc" in tokens or "creative commons" in raw) or "attribution" in tokens:
        return "ok_attribution", "CC BY: credit required"
    return "unclear", "licence not recognised"


def usage_basis(status):
    """broll_manifest.py usage basis for a status."""
    return "open-license" if status in DOWNLOADABLE else "unclear"


def credit_line(rec):
    who = rec["creator"] or "Unknown author"
    src = SOURCE_NAMES[rec["source"]]
    if rec["status"] == "ok_attribution":
        lic = rec["licence"] + (f" ({rec['licence_url']})" if rec.get("licence_url") else "")
        return f'"{rec["title"]}" by {who}, {lic}, via {src}'
    return f"{who} / {src} ({rec['licence']})"


def finish(rec):
    rec["status"], rec["status_reason"] = classify(rec["licence"], rec.pop("_code", ""))
    if rec.pop("_force_unclear", None):
        rec["status"], rec["status_reason"] = "unclear", rec.pop("_unclear_reason")
    rec["attribution_required"] = rec["status"] == "ok_attribution"
    rec["credit_line"] = credit_line(rec)
    rec["usage_basis"] = usage_basis(rec["status"])
    return rec


def record(source, id_, **kw):
    base = {"source": source, "id": f"{source}:{id_}", "title": "", "creator": "", "date": "", "source_url": "",
            "file_url": "", "mime": "", "width": None, "height": None, "licence": "", "licence_url": "", "notes": ""}
    base.update(kw)
    return base


# ---------------------------------------------------------------- Wikimedia Commons

COMMONS_IIPROP = dict(prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=3200)


def commons_record(page):
    ii = (page.get("imageinfo") or [{}])[0]
    md = ii.get("extmetadata") or {}
    g = lambda k: clean((md.get(k) or {}).get("value", ""))
    mime = ii.get("mime") or ""
    # TIFF, SVG and anything wider than 3200 px come down as Commons' JPEG/PNG render, like the original script did
    use_thumb = ii.get("thumburl") and (("tiff" in mime) or ("svg" in mime) or (ii.get("width") or 0) > 3200)
    r = record("commons", page.get("title", ""),
               title=first(g("ObjectName"), (page.get("title") or "").removeprefix("File:").rsplit(".", 1)[0]),
               creator=first(g("Artist"), g("Credit")), date=first(g("DateTimeOriginal"), g("DateTime"))[:60],
               source_url=ii.get("descriptionurl", ""), file_url=(ii.get("thumburl") if use_thumb else ii.get("url")) or "",
               mime=mime, width=ii.get("thumbwidth") if use_thumb else ii.get("width"),
               height=ii.get("thumbheight") if use_thumb else ii.get("height"),
               licence=first(g("LicenseShortName"), g("UsageTerms")), licence_url=g("LicenseUrl"),
               notes=g("ImageDescription")[:200], _code=g("License"))
    r["file_url"] = re.sub(r"[?&]utm_[^#]*$", "", r["file_url"])
    return finish(r)


def commons_search(query, limit, media):
    q = query + (" filetype:video" if media == "video" else " filetype:bitmap|drawing")
    d = http_get(COMMONS_API + "?" + urllib.parse.urlencode(dict(action="query", format="json", formatversion="2",
                 generator="search", gsrsearch=q, gsrnamespace=6, gsrlimit=limit, **COMMONS_IIPROP)))
    return commons_parse(d)


def commons_parse(d):
    pages = sorted((d.get("query") or {}).get("pages", []), key=lambda p: p.get("index", 0))
    return [commons_record(p) for p in pages]


def commons_get(title):
    title = title if title.startswith("File:") else "File:" + title
    d = http_get(COMMONS_API + "?" + urllib.parse.urlencode(dict(action="query", format="json", formatversion="2",
                 titles=title, **COMMONS_IIPROP)))
    pages = (d.get("query") or {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        raise SystemExit(f"{title} not found on Commons")
    return commons_record(pages[0])


# ---------------------------------------------------------------- Library of Congress

def loc_id(url_or_id):
    m = re.search(r"loc\.gov/(?:pictures/)?(?:collection/[^/]+/)?(item|resource)/([^/?#]+)", url_or_id)
    return f"{m.group(1)}/{m.group(2)}" if m else ("item/" + url_or_id.strip("/") if "/" not in url_or_id else url_or_id)


def loc_record(res, item_json=None):
    """One LoC search result (or item JSON's `item`) as a record; files come from the item JSON when given."""
    it = res.get("item") if isinstance(res.get("item"), dict) else {}
    rights = first(it.get("rights_advisory"), res.get("rights_advisory"), it.get("rights_information"),
                   res.get("rights_information"), res.get("rights"))
    lid = loc_id(res.get("id") or res.get("url") or it.get("id", ""))
    r = record("loc", lid.split("/", 1)[1] if lid.startswith("item/") else lid,
               title=first(res.get("title"), it.get("title")),
               creator=first(it.get("contributor_names"), res.get("contributor_names"), res.get("contributor"),
                             it.get("contributors")).rstrip(" ,"),
               date=first(res.get("date"), it.get("date"), it.get("created_published_date"), it.get("created_published")),
               source_url=https(res.get("url") or res.get("id") or ""), licence=rights,
               notes=first(res.get("description"), it.get("summary"))[:200])
    thumbs = res.get("image_url") or []
    r["file_url"] = thumbs[-1].split("#")[0] if thumbs else ""
    if res.get("access_restricted") or it.get("access_restricted"):
        r["_force_unclear"], r["_unclear_reason"] = True, "access restricted: no online copy to use"
    if item_json is not None:
        best = loc_best_file(item_json)
        if best:
            r.update(file_url=best["url"], mime=best.get("mimetype", ""), width=best.get("width") or None,
                     height=best.get("height") or None)
    return finish(r)


def loc_best_file(item_json, full=False):
    """Largest JPEG of the first resource (or its master TIFF with full=True)."""
    files = []
    for res in item_json.get("resources") or []:
        for group in res.get("files") or []:
            files += [f for f in (group if isinstance(group, list) else [group]) if isinstance(f, dict) and f.get("url")]
        if files:
            break
    if full:
        tif = [f for f in files if "tif" in (f.get("mimetype") or "")]
        if tif:
            return max(tif, key=lambda f: f.get("size") or 0)
    jpg = [f for f in files if "jp" in (f.get("mimetype") or "")]
    return max(jpg, key=lambda f: (f.get("width") or 0, f.get("size") or 0)) if jpg else None


def loc_search(query, limit, media):
    path = "/film-and-videos/" if media == "video" else "/photos/"
    d = http_get(LOC_BASE + path + "?" + urllib.parse.urlencode(dict(q=query, fo="json", c=limit, at="results,pagination")))
    return loc_parse(d)


def loc_parse(d):
    return [loc_record(r) for r in d.get("results") or [] if isinstance(r, dict)]


def loc_get(lid, full=False):
    d = http_get(f"{LOC_BASE}/{lid}/?fo=json")
    item = d.get("item") or {}
    res = dict(item, url=item.get("link") or f"{LOC_BASE}/{lid}/", id=f"{LOC_BASE}/{lid}/")
    r = loc_record(res, d)
    best = loc_best_file(d, full=full)
    if best:
        r.update(file_url=best["url"], mime=best.get("mimetype", ""), width=best.get("width") or None,
                 height=best.get("height") or None)
    return r


# ---------------------------------------------------------------- NASA Image and Video Library

# A credit to someone other than NASA. Names of staff photographers (often contractors) are normal on NASA items and
# pass; an organisation in the credit fields, a copyright sign, or a "credit:"/"courtesy" line that names no NASA does not.
NON_NASA = re.compile(r"©|\bcopyright\b|courtesy|\besa\b|\bjaxa\b|roscosmos|getty|associated press|\bap photo|reuters"
                      r"|spacex|boeing|lockheed|northrop|blue origin|\bcsa\b|\bdlr\b|picasa", re.I)
CREDIT_LINE = re.compile(r"(?:photo\s+)?(?:credit|courtesy)s?\s*:?\s*([^.;\n]{0,80})|©[^.;\n]{0,60}|\bcopyright\b[^.;\n]{0,60}", re.I)


def non_nasa_credit(d, desc):
    fields = " ".join(str(d.get(k) or "") for k in ("photographer", "secondary_creator"))
    if NON_NASA.search(fields):
        return fields.strip()
    for m in CREDIT_LINE.finditer(desc):
        said = m.group(0)
        if "nasa" not in said.lower() or "courtesy" in said.lower() or "©" in said or "copyright" in said.lower():
            return said.strip()
    return ""


def nasa_record(item):
    d = (item.get("data") or [{}])[0]
    desc = clean(d.get("description") or d.get("description_508") or "")
    r = record("nasa", d.get("nasa_id", ""), title=clean(d.get("title")),
               creator=first(d.get("photographer"), d.get("secondary_creator"), f"NASA {d.get('center') or ''}".strip()),
               date=(d.get("date_created") or "")[:10], source_url=f"https://images.nasa.gov/details/{d.get('nasa_id', '')}",
               mime=d.get("media_type", ""), licence="Public domain (NASA media, not copyrighted in the US)",
               licence_url="https://www.nasa.gov/nasa-brand-center/images-and-media/",
               notes=("NASA media guidelines: no implied endorsement; NASA insignia and logos are not free to use. "
                      + desc[:160]))
    links = [l for l in item.get("links") or [] if l.get("render") == "image"]
    if links:
        best = max(links, key=lambda l: l.get("width") or 0)
        r.update(file_url=https(best["href"]), width=best.get("width"), height=best.get("height"))
    other = non_nasa_credit(d, desc)
    if other:
        r["_force_unclear"] = True
        r["_unclear_reason"] = f"credit names someone other than NASA ({other[:60]}); may not be public domain"
    return finish(r)


def nasa_search(query, limit, media):
    d = http_get(NASA_API + "/search?" + urllib.parse.urlencode(dict(q=query, media_type=media, page_size=max(limit, 1))))
    return nasa_parse(d)[:limit]


def nasa_parse(d):
    return [nasa_record(i) for i in (d.get("collection") or {}).get("items") or []]


def nasa_orig(asset_json):
    hrefs = [https(i.get("href", "")) for i in (asset_json.get("collection") or {}).get("items") or []]
    media = [h for h in hrefs if not h.endswith(".json") and not h.endswith(".srt") and not h.endswith(".vtt")]
    for tag in ("~orig.", "~large.", "~medium."):
        hit = [h for h in media if tag in h]
        if hit:
            return hit[0]
    return media[0] if media else ""


def nasa_get(nasa_id):
    hits = nasa_parse(http_get(NASA_API + "/search?" + urllib.parse.urlencode(dict(nasa_id=nasa_id))))
    if not hits:
        raise SystemExit(f"{nasa_id} not found in the NASA library")
    r = hits[0]
    orig = nasa_orig(http_get(f"{NASA_API}/asset/{urllib.parse.quote(nasa_id)}"))
    if orig:
        r.update(file_url=orig, width=None, height=None)
    return r


# ---------------------------------------------------------------- ids

def parse_ref(ref):
    """'commons:File:x.jpg' | 'loc:<id>' | 'nasa:<id>' | a page URL on one of the three sites -> (source, key)."""
    ref = ref.strip()
    m = re.match(r"^(commons|loc|nasa):(.+)$", ref)
    if m:
        src, key = m.groups()
        return (src, loc_id(key)) if src == "loc" else (src, key)
    u = urllib.parse.urlparse(ref)
    host, path = (u.netloc or "").lower(), urllib.parse.unquote(u.path)
    if "wikimedia.org" in host or "wikipedia.org" in host:
        m = re.search(r"(File:[^/?#]+)", path) or re.search(r"(File:[^&#]+)", urllib.parse.unquote(u.query))
        if m:
            return "commons", m.group(1).replace("_", " ")
    if host.endswith("loc.gov"):
        return "loc", loc_id(ref)
    if "nasa.gov" in host:
        m = re.search(r"/details/([^/?#]+)", path) or re.search(r"/image/([^/?#]+)/", path) or re.search(r"/video/([^/?#]+)/", path)
        if m:
            return "nasa", m.group(1).removeprefix("details-")
    raise SystemExit(f"can't tell the archive from {ref!r}; use commons:File:..., loc:<id>, nasa:<id> or the item page URL")


# ---------------------------------------------------------------- commands

def show(recs, as_json=False):
    if as_json:
        print(json.dumps(recs, indent=1, ensure_ascii=False))
        return
    if not recs:
        print("no results (search in the archive's own words, fewer words, or another source)")
    tag = {"ok": "PD   ", "ok_attribution": "CC BY", "needs_sid_ok": "SID? ", "unclear": "?    ", "rejected": "NO   "}
    for r in recs:
        size = f"{r['width']}x{r['height']}" if r.get("width") else ""
        print(f"[{tag[r['status']]}] {r['id']}\n        {r['title'][:90]}\n        {r['creator'][:50]} | {r['date'][:20]} | "
              f"{r['licence'][:70]} {size}\n        {r['status']}: {r['status_reason']}  {r['source_url']}")


def cmd_search(a):
    fn = {"commons": commons_search, "loc": loc_search, "nasa": nasa_search}[a.source]
    show(fn(a.query, a.limit, a.media), a.json)


def resolve(ref, full=False):
    src, key = parse_ref(ref)
    if src == "commons":
        return commons_get(key)
    if src == "loc":
        return loc_get(key, full=full)
    return nasa_get(key)


def safe_name(rec):
    key = rec["id"].split(":", 1)[1].removeprefix("File:").removeprefix("item/")
    key = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", key)
    ext = Path(urllib.parse.urlparse(rec["file_url"]).path).suffix.lower() or ".jpg"
    ext = {".jpeg": ".jpg", ".tiff": ".tif"}.get(ext, ext)
    return f"{rec['source']}_{re.sub(r'[^A-Za-z0-9]+', '_', key).strip('_')[:60]}{ext}"


def gate(rec, sid_ok):
    """None when the record may be downloaded, else the refusal message."""
    if rec["status"] == "rejected":
        return f"REFUSED: {rec['licence']!r} is {rec['status_reason']} ({rec['source_url']})"
    if rec["status"] in NEEDS_SID and not (sid_ok or "").strip():
        return (f"HELD: {rec['status']} ({rec['status_reason']}; licence {rec['licence']!r}). Ask Sid, then rerun with "
                f"--sid-ok \"<his exact words>\". {rec['source_url']}")
    if not rec["file_url"]:
        return f"no downloadable file for {rec['id']} ({rec['source_url']})"
    return None


def write_download(rec, out_dir, body, sid_ok=None):
    out_dir = Path(out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / safe_name(rec)
    side = dst.with_name(dst.name + ".json")
    if dst.exists() or side.exists():
        raise SystemExit(f"{dst} already exists; captures are never overwritten (pick another --out)")
    fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".part-")
    with os.fdopen(fd, "wb") as f:
        f.write(body)
    os.chmod(tmp, 0o644)
    os.replace(tmp, dst)
    meta = dict(rec, schema=VERSION, file=dst.name, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                accessed=datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                sid_ok=(sid_ok or None), archive=SOURCE_NAMES[rec["source"]])
    side.write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")
    return dst, side, meta


def cmd_get(a):
    rec = resolve(a.ref, full=a.full)
    why = gate(rec, a.sid_ok)
    if why:
        raise SystemExit(why)
    body = http_get(rec["file_url"], as_json=False, timeout=180)
    dst, side, meta = write_download(rec, a.out, body, a.sid_ok)
    print(f"{dst}\n{side}\n[{meta['status']}] {meta['licence']}  {meta['credit_line']}")
    q = shlex.quote
    print("register: python3 -m tools.assets.broll.broll_manifest add <episode-dir> "
          f"{q(str(dst))} --kind other --source-url {q(meta['source_url'])} --publisher {q(meta['archive'])} --third-party "
          f"--usage-basis {meta['usage_basis']} --attribution {q(meta['credit_line'][:160])}")


# ---------------------------------------------------------------- self-test (offline)

# Trimmed real responses saved 2026-11-14: only the fields this script reads, values as the APIs returned them (long
# descriptions cut). Commons and LoC search for "telephone switchboard operator 1950s" / "telephone operators
# switchboard", LoC item 2017651466, NASA searches "telephone operator" and "SpaceX Dragon courtesy", NASA asset list.
SAMPLE_COMMONS = {"query": {"pages": [
    {"title": "File:Joseph Popson, switchboard opertator in underground central telephone exchange of mine. Buckeye Coal Company... - NARA - 540269.tif",
     "index": 5, "imageinfo": [{"width": 3000, "height": 2407, "mime": "image/tiff",
     "thumburl": "https://thumb.wikimedia.org/wikipedia/commons/thumb/7/79/Joseph_Popson%2C_switchboard_opertator_in_underground_central_telephone_exchange_of_mine._Buckeye_Coal_Company..._-_NARA_-_540269.tif/lossy-page1-1920px-Joseph_Popson%2C_switchboard_opertator_in_underground_central_telephone_exchange_of_mine._Buckeye_Coal_Company..._-_NARA_-_540269.tif.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail",
     "thumbwidth": 3200, "thumbheight": 2567,
     "url": "https://upload.wikimedia.org/wikipedia/commons/7/79/Joseph_Popson%2C_switchboard_opertator_in_underground_central_telephone_exchange_of_mine._Buckeye_Coal_Company..._-_NARA_-_540269.tif?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original",
     "descriptionurl": "https://commons.wikimedia.org/wiki/File:Joseph_Popson,_switchboard_opertator_in_underground_central_telephone_exchange_of_mine._Buckeye_Coal_Company..._-_NARA_-_540269.tif",
     "extmetadata": {"ObjectName": {"value": "<div class=\"fn\">\n<i>Joseph Popson, switchboard opertator in underground central telephone exchange of mine. Buckeye Coal Company, Nemacolin Mine, Nemacolin, Greene County, Pennsylvania.</i></div>"},
                     "License": {"value": "pd"}, "LicenseShortName": {"value": "Public domain"}, "UsageTerms": {"value": "Public domain"},
                     "Artist": {"value": "<bdi><a href=\"https://en.wikipedia.org/wiki/en:Russell_Lee_(photographer)\" class=\"extiw\" title=\"w:en:Russell Lee (photographer)\">Russell Lee</a></bdi>"},
                     "DateTimeOriginal": {"value": "13 June 1946<div style=\"display: none;\">date QS:P571,+1946-06-13T00:00:00Z/11</div>"}}}]},
    {"title": "File:Karjaa Telephone 1958 (JOKAVN4A1I42-2).tif", "index": 1, "imageinfo": [{"width": 4568, "height": 4528, "mime": "image/tiff",
     "thumburl": "https://thumb.wikimedia.org/wikipedia/commons/thumb/5/5b/Karjaa_Telephone_1958_%28JOKAVN4A1I42-2%29.tif/lossy-page1-3840px-Karjaa_Telephone_1958_%28JOKAVN4A1I42-2%29.tif.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail",
     "thumbwidth": 3200, "thumbheight": 3172,
     "url": "https://upload.wikimedia.org/wikipedia/commons/5/5b/Karjaa_Telephone_1958_%28JOKAVN4A1I42-2%29.tif?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original",
     "descriptionurl": "https://commons.wikimedia.org/wiki/File:Karjaa_Telephone_1958_(JOKAVN4A1I42-2).tif",
     "extmetadata": {"ObjectName": {"value": "Karjaa Telephone"}, "License": {"value": "cc-by-4.0"}, "LicenseShortName": {"value": "CC BY 4.0"},
                     "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0"},
                     "Artist": {"value": "<bdi><a href=\"https://www.wikidata.org/wiki/Q124668991\" class=\"extiw\" title=\"d:Q124668991\"><span title=\"photographer\">Bror Brandt</span></a></bdi>"},
                     "DateTimeOriginal": {"value": "julkaisuaika 06.09.1958, julkaisuaika 1958"}}}]},
    {"title": "File:Switchboard 3 TMW.agr.jpg", "index": 2, "imageinfo": [{"width": 3024, "height": 4032, "mime": "image/jpeg",
     "url": "https://upload.wikimedia.org/wikipedia/commons/c/c1/Switchboard_3_TMW.agr.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original",
     "descriptionurl": "https://commons.wikimedia.org/wiki/File:Switchboard_3_TMW.agr.jpg",
     "extmetadata": {"License": {"value": "cc-by-sa-4.0"}, "LicenseShortName": {"value": "CC BY-SA 4.0"},
                     "Artist": {"value": "<a href=\"//commons.wikimedia.org/wiki/User:ArnoldReinhold\" title=\"User:ArnoldReinhold\">ArnoldReinhold</a>"}}}]},
    {"title": "File:Women working at a switchboard at the U.S. Capitol, Washington, D.C. (LOC).jpg", "index": 3,
     "imageinfo": [{"width": 1024, "height": 684, "mime": "image/jpeg",
     "url": "https://upload.wikimedia.org/wikipedia/commons/x/xx/Women_working_at_a_switchboard_at_the_U.S._Capitol%2C_Washington%2C_D.C._%28LOC%29.jpg",
     "descriptionurl": "https://commons.wikimedia.org/wiki/File:Women_working_at_a_switchboard_at_the_U.S._Capitol,_Washington,_D.C._(LOC).jpg",
     "extmetadata": {"License": {"value": ""}, "LicenseShortName": {"value": "No restrictions"},
                     "UsageTerms": {"value": "No known copyright restrictions"}, "Artist": {"value": "The Library of Congress"},
                     "DateTimeOriginal": {"value": "1959"}}}]}]}}
SAMPLE_LOC_SEARCH = {"pagination": {"total": 1}, "results": [
    {"id": "http://www.loc.gov/item/2026161771/", "url": "https://www.loc.gov/item/2026161771/", "access_restricted": True,
     "title": "If a man answers, don't hang up! It's just Santa, joining our entire staff to wish you the care-free-est holiday ever!",
     "date": "1958", "contributor": ["the telephone answering service co"],
     "image_url": ["https://tile.loc.gov/storage-services/service/pnp/ppmscd/05800/05887_150px.jpg#h=63&w=150"],
     "item": {"contributor_names": ["The Telephone Answering Service Co., copyright claimant "],
              "rights_advisory": "Rights status not evaluated. For general information see: \"Copyright and Other Restrictions...,\" https://hdl.loc.gov/loc.pnp/res.195.copr"}},
    {"id": "http://www.loc.gov/item/mt0391/", "url": "https://www.loc.gov/item/mt0391/", "access_restricted": False,
     "title": "Washington Water Power Clark Fork River Noxon Rapids Hydroelectric Development, Powerhouse, South bank of Clark Fork River at Noxon Rapids, Noxon, Sanders County, MT",
     "contributor": ["historic american engineering record"],
     "image_url": ["https://tile.loc.gov/storage-services/service/pnp/habshaer/mt/mt0300/mt0391/photos/345536p_150px.jpg#h=150&w=123"],
     "item": {"rights_advisory": "No known restrictions on images made by the U.S. Government; images     copied from other sources may be restricted.    https://www.loc.gov/rr/print/res/114_habs.html",
              "created_published": ["Documentation compiled after 1968"]}},
    {"id": "http://www.loc.gov/item/2017651466/", "url": "https://www.loc.gov/item/2017651466/", "access_restricted": False,
     "title": "Long distance telephone switchboard / [published by] Sears, Roebuck & Co., Chicago, Ill.", "date": "1900-01-01",
     "contributor": ["sears, roebuck and company"],
     "image_url": ["https://tile.loc.gov/storage-services/service/pnp/stereo/1s00000/1s08000/1s08700/1s08725_150px.jpg#h=150&w=150"],
     "item": {"rights_advisory": "No known restrictions on publication.", "contributor_names": ["Sears, Roebuck and Company, publisher"]}}]}
SAMPLE_LOC_ITEM = {"item": {"title": "Long distance telephone switchboard / [published by] Sears, Roebuck & Co., Chicago, Ill.",
                            "date": "1900-01-01", "link": "https://www.loc.gov/pictures/item/2017651466/",
                            "rights_advisory": "No known restrictions on publication.",
                            "contributor_names": ["Sears, Roebuck and Company, publisher"], "created_published_date": "[between 1900 and 1910]"},
                   "resources": [{"files": [[
                       {"mimetype": "image/tiff", "size": 53166864, "width": 0, "url": "https://tile.loc.gov/storage-services/master/pnp/stereo/1s00000/1s08000/1s08700/1s08725u.tif"},
                       {"mimetype": "image/jpeg", "size": 78672, "width": 150, "url": "https://tile.loc.gov/storage-services/service/pnp/stereo/1s00000/1s08000/1s08700/1s08725_150px.jpg"},
                       {"mimetype": "image/jpeg", "size": 113666, "width": 640, "url": "https://tile.loc.gov/storage-services/service/pnp/stereo/1s00000/1s08000/1s08700/1s08725r.jpg"},
                       {"mimetype": "image/jpeg", "size": 370832, "width": 1024, "url": "https://tile.loc.gov/storage-services/service/pnp/stereo/1s00000/1s08000/1s08700/1s08725v.jpg"}]]}]}
SAMPLE_NASA_SEARCH = {"collection": {"metadata": {"total_hits": 8}, "items": [
    {"href": "https://images-assets.nasa.gov/image/GRC-1968-C-00447/collection.json",
     "data": [{"center": "GRC", "date_created": "1968-02-23T00:00:00Z", "media_type": "image", "nasa_id": "GRC-1968-C-00447",
               "title": "Administrative Services Staff with New Teleticketing Machine",
               "description": "Peggy Heintz, left, receives an airline ticket from supervisor Judy Kuebeler in the Administrative Services Building at the National Aeronautics and Space Administration (NASA) Lewis Research Center. They served as telephone operators and set up communications with other centers."}],
     "links": [{"href": "https://images-assets.nasa.gov/image/GRC-1968-C-00447/GRC-1968-C-00447~medium.jpg", "rel": "alternate", "render": "image", "width": 1280, "height": 960},
               {"href": "https://images-assets.nasa.gov/image/GRC-1968-C-00447/GRC-1968-C-00447~small.jpg", "rel": "alternate", "render": "image", "width": 640, "height": 480}]},
    {"href": "https://images-assets.nasa.gov/image/KSC-2010-5802/collection.json",
     "data": [{"center": "KSC", "date_created": "2010-12-08T00:00:00Z", "media_type": "image", "nasa_id": "KSC-2010-5802", "title": "KSC-2010-5802",
               "description": "CAPE CANAVERAL, Fla. -- The Dragon capsule that launched from Launch Complex-40 at Cape Canaveral Air Force Station aboard a SpaceX Falcon 9 rocket is recovered in the Pacific Ocean. Photo credit: Courtesy SpaceX"}],
     "links": [{"href": "https://images-assets.nasa.gov/image/KSC-2010-5802/KSC-2010-5802~orig.jpg", "render": "image", "width": 720, "height": 480}]}]}}
SAMPLE_NASA_ASSET = {"collection": {"items": [
    {"href": "http://images-assets.nasa.gov/image/GRC-1968-C-00447/GRC-1968-C-00447~orig.jpg"},
    {"href": "http://images-assets.nasa.gov/image/GRC-1968-C-00447/GRC-1968-C-00447~medium.jpg"},
    {"href": "http://images-assets.nasa.gov/image/GRC-1968-C-00447/GRC-1968-C-00447~small.jpg"},
    {"href": "http://images-assets.nasa.gov/image/GRC-1968-C-00447/GRC-1968-C-00447~thumb.jpg"},
    {"href": "http://images-assets.nasa.gov/image/GRC-1968-C-00447/metadata.json"}]}}

def self_test():
    ok = True

    def check(name, cond, detail=""):
        nonlocal ok
        ok &= bool(cond)
        print(f"{'PASS' if cond else 'FAIL'} {name}" + (f"  ({detail})" if detail and not cond else ""))

    cases = [("Public domain", "pd", "ok"), ("CC0", "cc0", "ok"), ("CC BY 4.0", "cc-by-4.0", "ok_attribution"),
             ("CC BY 2.0", "", "ok_attribution"), ("CC BY-SA 4.0", "cc-by-sa-4.0", "needs_sid_ok"),
             ("Creative Commons Attribution-ShareAlike 3.0", "", "needs_sid_ok"), ("CC BY-NC 2.0", "", "rejected"),
             ("CC BY-NC-SA 4.0", "", "rejected"), ("CC BY-ND 4.0", "", "rejected"), ("Attribution-NonCommercial", "", "rejected"),
             ("GFDL", "", "needs_sid_ok"), ("Fair use", "", "rejected"), ("", "", "unclear"),
             ("No known restrictions on publication.", "", "ok"), ("Rights status not evaluated.", "", "unclear"),
             ("No known restrictions on images made by the U.S. Government; images copied from other sources may be restricted.", "", "unclear"),
             ("No restrictions", "", "ok"), ("PD-USGov", "", "ok"), ("Some proprietary licence", "", "unclear")]
    for text, code, want in cases:
        got = classify(text, code)[0]
        check(f"classify {text or '<empty>'!r} -> {want}", got == want, got)

    c = commons_parse(SAMPLE_COMMONS)
    check("commons order by index", [r["id"].split(":", 2)[2][:6] for r in c] == ["Karjaa", "Switch", "Women ", "Joseph"])
    by = {r["id"].split(":", 2)[2][:6]: r for r in c}
    j = by["Joseph"]
    check("commons PD fields", j["status"] == "ok" and j["creator"] == "Russell Lee" and j["date"] == "13 June 1946"
          and j["title"].startswith("Joseph Popson"), json.dumps({k: j[k] for k in ("status", "creator", "date")}))
    check("commons TIFF uses JPEG render, utm stripped", j["file_url"].endswith(".tif.jpg") and "utm_" not in j["file_url"], j["file_url"])
    k = by["Karjaa"]
    check("commons CC BY needs attribution", k["status"] == "ok_attribution" and k["attribution_required"]
          and "CC BY 4.0" in k["credit_line"] and "Bror Brandt" in k["credit_line"] and k["creator"] == "Bror Brandt", k["credit_line"])
    check("commons BY-SA flagged", by["Switch"]["status"] == "needs_sid_ok" and by["Switch"]["usage_basis"] == "unclear")
    check("commons no-known-restrictions ok", by["Women "]["status"] == "ok")

    l = loc_parse(SAMPLE_LOC_SEARCH)
    check("loc ids", [r["id"] for r in l] == ["loc:2026161771", "loc:mt0391", "loc:2017651466"], [r["id"] for r in l])
    check("loc not-evaluated + restricted -> unclear", l[0]["status"] == "unclear" and "access restricted" in l[0]["status_reason"])
    check("loc mixed-source advisory -> unclear", l[1]["status"] == "unclear")
    check("loc no known restrictions -> ok", l[2]["status"] == "ok" and l[2]["creator"] == "Sears, Roebuck and Company, publisher" and l[2]["date"] == "1900-01-01")
    check("loc thumb has no fragment", "#" not in l[0]["file_url"])
    check("loc best jpeg", loc_best_file(SAMPLE_LOC_ITEM)["url"].endswith("1s08725v.jpg"))
    check("loc --full takes the tif", loc_best_file(SAMPLE_LOC_ITEM, full=True)["url"].endswith(".tif"))
    li = loc_record(dict(SAMPLE_LOC_ITEM["item"], id="https://www.loc.gov/item/2017651466/", url="https://www.loc.gov/item/2017651466/"), SAMPLE_LOC_ITEM)
    check("loc item record", li["status"] == "ok" and li["file_url"].endswith("1s08725v.jpg") and li["width"] == 1024)

    n = nasa_parse(SAMPLE_NASA_SEARCH)
    check("nasa PD record", n[0]["status"] == "ok" and n[0]["date"] == "1968-02-23" and n[0]["creator"] == "NASA GRC"
          and n[0]["width"] == 1280 and "endorsement" in n[0]["notes"])
    check("nasa partner credit -> unclear", n[1]["status"] == "unclear" and "SpaceX" in n[1]["status_reason"], n[1]["status_reason"])
    check("nasa orig, https", nasa_orig(SAMPLE_NASA_ASSET) == "https://images-assets.nasa.gov/image/GRC-1968-C-00447/GRC-1968-C-00447~orig.jpg")

    refs = [("commons:File:Foo bar.jpg", ("commons", "File:Foo bar.jpg")),
            ("https://commons.wikimedia.org/wiki/File:Switchboard_3_TMW.agr.jpg", ("commons", "File:Switchboard 3 TMW.agr.jpg")),
            ("loc:2017878594", ("loc", "item/2017878594")), ("https://www.loc.gov/item/2017878594/", ("loc", "item/2017878594")),
            ("https://www.loc.gov/pictures/item/2017878594/", ("loc", "item/2017878594")),
            ("https://www.loc.gov/resource/fsa.8d12345/", ("loc", "resource/fsa.8d12345")),
            ("nasa:GRC-1968-C-00447", ("nasa", "GRC-1968-C-00447")),
            ("https://images.nasa.gov/details/GRC-1968-C-00447", ("nasa", "GRC-1968-C-00447"))]
    for ref, want in refs:
        got = parse_ref(ref)
        check(f"parse_ref {ref}", got == want, got)

    check("gate refuses rejected even with sid-ok", gate(dict(c[0], status="rejected"), "yes") is not None)
    check("gate holds BY-SA without sid-ok", (gate(by["Switch"], None) or "").startswith("HELD"))
    check("gate passes BY-SA with sid-ok", gate(by["Switch"], "Sid: fine, credit them") is None)
    check("gate passes PD", gate(j, None) is None)
    with tempfile.TemporaryDirectory() as td:
        dst, side, meta = write_download(n[0], td, b"\xff\xd8fakejpeg", None)
        m = json.loads(side.read_text())
        check("sidecar next to file", side.name == dst.name + ".json" and dst.read_bytes() == b"\xff\xd8fakejpeg")
        check("sidecar fields", all(m.get(f) for f in ("title", "creator", "date", "source_url", "licence", "status",
                                                        "credit_line", "sha256", "accessed", "usage_basis"))
              and m["usage_basis"] == "open-license" and m["schema"] == VERSION)
        try:
            write_download(n[0], td, b"x", None)
            check("no overwrite", False)
        except SystemExit:
            check("no overwrite", True)
        check("no temp files left", not [p for p in Path(td).iterdir() if p.name.startswith(".part-")])
    print("self-test", "passed" if ok else "FAILED")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\nPortions")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="offline checks on saved sample responses")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("search", help="search one archive (no download)")
    s.add_argument("query")
    s.add_argument("--source", choices=SOURCES, required=True)
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--media", choices=("image", "video"), default="image")
    s.add_argument("--json", action="store_true")
    g = sub.add_parser("get", help="download one item with its JSON sidecar")
    g.add_argument("ref", help="commons:File:..., loc:<id>, nasa:<id>, or the item's page URL")
    g.add_argument("--out", required=True, help="folder for the file and its sidecar")
    g.add_argument("--full", action="store_true", help="LoC: the master TIFF instead of the largest JPEG")
    g.add_argument("--sid-ok", help="Sid's exact words approving a needs_sid_ok or unclear item")
    a = ap.parse_args()
    if a.self_test:
        sys.exit(self_test())
    if a.cmd == "search":
        cmd_search(a)
    elif a.cmd == "get":
        cmd_get(a)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
