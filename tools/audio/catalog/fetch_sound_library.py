#!/usr/bin/env python3
"""Download licensed music and sound effects into the sound library and register every file in the sound bank.

Sources (licence checked 2026-10-17; see workspace/4-Resources/sound-bank/sources.md):
  mixkit-music  Mixkit Stock Music Free License: free, commercial and YouTube use, no credit. Pages list tracks as
                JSON-LD MusicRecording entries (title, artist, duration, mp3 URL, licence URL).
  mixkit-sfx    Mixkit Sound Effects Free License: free, no credit. Full-quality WAV at
                assets.mixkit.co/active_storage/sfx/<id>/<id>.wav; titles from the category page.
  opentracks    OpenTracks (formerly DOVA-SYNDROME) audio licence: free incl. commercial use, credit not required, not
                for political or religious content or where the music is the main content; composers may add terms, so
                each composer's terms are saved to licenses/opentracks-composers.json and flagged words are printed.
                Downloads go through the site's own download form, one at a time with a pause.
  maou          魔王魂 (Maou Damashii, maou.audio/rule/): free incl. commercial, no reporting; credit "音楽：魔王魂" in the
                video or description; never used to train AI, never redistributed or registered with JASRAC or stores.
                `song` pulls each vocal J-rock/J-pop song plus its instrumental.
  freesound     Freesound.org, CC0 only (public domain dedication: any use, no credit). API search with the token in
                FREESOUND_API_KEY (1Password "AI Agents"; run through tools/workspace/with-secrets.sh), most-downloaded first,
                20 s or shorter; fetches the high-quality MP3 preview (originals need the OAuth2 authorize step).
                Arguments are "<search words>:<sfx kind>", e.g. "bruh:meme-reactions" "dog bark:dog".
  incompetech   Kevin MacLeod, Creative Commons BY 4.0: free with the credit line stored on every sound.
  commons       Wikimedia Commons recordings whose file page says Public domain, CC0 or CC BY (any version; CC BY keeps
                a credit line). Share-alike, non-commercial and other licences are skipped. Arguments are
                "<search words>:<style>" (style: classical, opera, jazz, comedy, pets, suspense); the best match per
                search is fetched (--limit for more), the original is converted to 320 kbps MP3. Old-recording jazz
                (pre-1926) is public domain in the US only.
                Catalogue: incompetech.com/music/royalty-free/pieces.json (title, feel, genre, bpm, file name).

Files land in workspace/4-Resources/sound-library/<type>/<category>/<title-slug>--<sound-id>.<ext> (audio is
gitignored). <type>/<category> comes from references/sound-taxonomy.json, which maps every source's own categories onto
one taxonomy; add a category there before using it. Files without a licence from their owner end in --unverified.
The licence each source states is saved once in sound-library/licenses/<source>.json. Re-running skips files already
in the bank, so a pull can be extended category by category. `organize` moves any file not at its canonical path
and logs a relocate event in the sound bank.

  F=tools/audio/catalog/fetch_sound_library.py
  python3 $F mixkit-music hip-hop trap lo-fi-beats --limit 8
  python3 $F mixkit-sfx whoosh impact laugh --limit 10
  python3 $F incompetech --feel Humorous --feel Epic --limit 6
  python3 $F opentracks game fantasy comedy --limit 5      # anime and game-style BGM
  tools/workspace/with-secrets.sh python3 $F freesound "bruh:meme-reactions" "dog bark:dog" --limit 6
  python3 $F commons "Mozart Requiem Lacrimosa:classical" "Original Dixieland Jass Band 1917:jazz"
  python3 $F --dry-run mixkit-sfx whoosh            # list what would be fetched
  python3 $F organize [--dry-run]                    # move every bank file to its canonical path
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout

import argparse, datetime as dt, http.cookiejar, urllib.error, json, os, re, sys, time, urllib.parse, urllib.request
from html import unescape

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"


def _root() -> str:
    layout = resolve_layout()
    return str(layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root)


def _library() -> str:
    return str(resolve_layout().banks_dir / "sound-library")


def _taxonomy() -> dict:
    tax_path = engine_root() / "studio-plugin/skills/edit-vertical-short/references/sound-taxonomy.json"
    return json.load(open(tax_path, encoding="utf-8"))


def __getattr__(name: str):
    if name == "ROOT":
        return _root()
    if name == "LIBRARY":
        return _library()
    if name == "TAXONOMY":
        return _taxonomy()
    raise AttributeError(name)


def place(source, source_category):
    """<type>/<category> for a source's own category, from the taxonomy (falls back to the source's first type)."""
    tax = _taxonomy()
    if source == "freesound" and source_category in tax["types"]["sfx"]:
        return f"sfx/{source_category}"
    if source == "freesound" and source_category in tax["types"]["music"]:
        return f"music/{source_category}"
    m = tax["map"].get(source, {})
    if source_category in m:
        return m[source_category]
    raise SystemExit(f"no taxonomy mapping for {source}/{source_category}: add it to references/sound-taxonomy.json")


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:60]


def canonical(source, source_category, sound_id, title, ext, unverified=False):
    slug = slugify(title)
    name = sound_id if (slug and slug in sound_id) or not slug else f"{slug}--{sound_id}"
    return os.path.join(_library(), place(source, source_category), name + ("--unverified" if unverified else "") + "." + ext)


LICENSES = {
    "mixkit-music": dict(name="Mixkit Stock Music Free License", url="https://mixkit.co/license/#musicFree", credit=None,
                         terms="Free for commercial and personal projects, including YouTube; attribution appreciated, not required. "
                               "Not for CDs, DVDs, video games or TV and radio broadcast (per Mixkit FAQ and licence summary)."),
    "mixkit-sfx": dict(name="Mixkit Sound Effects Free License", url="https://mixkit.co/license/#sfxFree", credit=None,
                       terms="Free for commercial and personal projects; no attribution required."),
    "opentracks": dict(name="OpenTracks (DOVA-SYNDROME) audio licence + composer terms", url="https://opentracks.com/help/articles/license/", credit=None,
                       terms="Free incl. commercial and broadcast use; no fee, no credit required. Not for political, religious or "
                             "law-breaking content, and not where the audio is the main content. Composers may add conditions "
                             "(saved per composer in opentracks-composers.json)."),
    "maou": dict(name="魔王魂 music rules", url="https://maou.audio/rule/", credit="音楽：魔王魂",
                 terms="Free for personal and commercial use, no reporting. Credit 音楽：魔王魂 (or MaouDamashii) in the video or "
                       "description. Never train generative AI on it; no redistribution of single tracks, no direct file links, "
                       "no JASRAC/store registration, no streaming release, no NFTs."),
    "freesound": dict(name="Creative Commons 0 (Freesound)", url="https://creativecommons.org/publicdomain/zero/1.0/", credit=None,
                      terms="CC0 public domain dedication: any use incl. commercial, no credit. Only CC0 sounds are fetched; "
                            "Freesound API terms apply to the API itself."),
    "incompetech": dict(name="Creative Commons Attribution 4.0", url="https://creativecommons.org/licenses/by/4.0/",
                        credit='"{title}" Kevin MacLeod (incompetech.com) Licensed under Creative Commons: By Attribution 4.0 License '
                               "http://creativecommons.org/licenses/by/4.0/",
                        terms="Free for any use, including commercial, with the credit line in the description or credits."),
    "commons": dict(name="Public domain or open licence (Wikimedia Commons)", url="https://commons.wikimedia.org", credit=None,
                    terms="Each file's Commons page states its licence (stored per sound as license and license_url). Only Public "
                          "domain, CC0 and CC BY files are fetched; CC BY files carry a credit line. Old recordings marked public "
                          "domain because of their age (before 1926) are public domain in the US. Converted to 320 kbps MP3."),
}


def bank():
    from tools.audio.catalog import sound_bank

    return sound_bank


def get(url, binary=False, referer=None):
    headers = {"User-Agent": UA}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    return data if binary else data.decode("utf-8", "ignore")


def iso_seconds(d):
    m = re.match(r"PT(?:(\d+)M)?(?:(\d+)S)?", d or "")
    return (int(m.group(1) or 0) * 60 + int(m.group(2) or 0)) if m else None


def mixkit_music(category):
    html = get(f"https://mixkit.co/free-stock-music/{category}/")
    out, seen = [], set()
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for node in data.get("@graph", [data]):
            if node.get("@type") != "ItemList":
                continue
            for it in node.get("itemListElement", []):
                url = it.get("url") or ""
                m = re.search(r"/music/(\d+)/\d+\.mp3$", url)
                if m and m.group(1) not in seen:
                    seen.add(m.group(1))
                    out.append(dict(id=f"mixkit-music-{m.group(1)}", title=it.get("name"), artist=it.get("byArtist"), url=url,
                                    genre=it.get("genre"), ext="mp3", license_url=it.get("license") or LICENSES["mixkit-music"]["url"]))
    return out


def mixkit_sfx(category):
    html = get(f"https://mixkit.co/free-sound-effects/{category}/")
    out = []
    for item_id, title in re.findall(r'data-audio-player-item-id-value="(\d+)".*?<h2 class="item-grid-card__title">\s*(.*?)\s*</h2>', html, re.S):
        out.append(dict(id=f"mixkit-sfx-{item_id}", title=unescape(title), artist="Mixkit", ext="wav", genre=category,
                        url=f"https://assets.mixkit.co/active_storage/sfx/{item_id}/{item_id}.wav", license_url=LICENSES["mixkit-sfx"]["url"]))
    return out


def incompetech(feels, limit, titles=None):
    pieces = json.loads(get("https://incompetech.com/music/royalty-free/pieces.json"))
    out = []
    for feel in feels:
        match = [p for p in pieces if feel.lower() in [f.strip().lower() for f in (p.get("feel") or "").split(",")]]
        if titles:
            want = {t.lower() for t in titles}
            match = [p for p in pieces if p["title"].lower() in want]
            missing = want - {p["title"].lower() for p in match}
            if missing:
                print("not in the Incompetech catalogue:", ", ".join(sorted(missing)), file=sys.stderr)
        match.sort(key=lambda p: p.get("uploaded") or "", reverse=True)
        for p in match[:limit]:
            out.append(dict(id="incompetech-" + re.sub(r"[^a-z0-9]+", "-", p["title"].lower()).strip("-"), title=p["title"], artist="Kevin MacLeod",
                            ext="mp3", genre=feel.lower(), mood=p.get("feel"), note=p.get("description"),
                            url="https://incompetech.com/music/royalty-free/mp3-royaltyfree/" + urllib.parse.quote(p["filename"]),
                            license_url=LICENSES["incompetech"]["url"]))
    return out


OT = "https://opentracks.com"
OT_FLAGS = ["収益", "商用", "クレジット", "表記", "連絡", "報告", "禁止", "不可", "有料"]
_jar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))


def ot_get(url, data=None, referer=None):
    headers = {"User-Agent": UA}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, data=data, headers=headers)
    with _opener.open(req, timeout=60) as r:
        return r.read(), r.headers.get("Content-Type", "")


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", "", html, flags=re.S)))


def opentracks(category, limit):
    html = ot_get(f"{OT}/bgm/category/{category}/")[0].decode("utf-8", "ignore")
    ids = list(dict.fromkeys(re.findall(r'href="/bgm/detail/(\d+)"', html)))[:limit]
    terms_path = os.path.join(_library(), "licenses", "opentracks-composers.json")
    terms = json.load(open(terms_path)) if os.path.exists(terms_path) else {}
    out = []
    for i in ids:
        page = ot_get(f"{OT}/bgm/detail/{i}")[0].decode("utf-8", "ignore")
        title = (re.search(r"『(.*?)』", page) or re.search(r"<title>(.*?)</title>", page)).group(1)
        title_en = ot_english_title(i)
        cid = (re.search(r'href="/creator/detail/(\d+)"', page) or [None, None])[1]
        if cid and cid not in terms:
            cp = text(ot_get(f"{OT}/creator/detail/{cid}")[0].decode("utf-8", "ignore"))
            name = (re.search(r"(\S+)さんの音楽素材一覧", cp) or [None, None])[1]
            seg = cp[cp.find("この作曲者の素材利用条件"):cp.find("この作曲者へコンタクト")] if "この作曲者の素材利用条件" in cp else ""
            terms[cid] = dict(name=name, url=f"{OT}/creator/detail/{cid}#terms-of-use", terms=seg.strip(),
                              flags=[w for w in OT_FLAGS if w in seg], retrieved=dt.date.today().isoformat())
            os.makedirs(os.path.dirname(terms_path), exist_ok=True)
            json.dump(terms, open(terms_path, "w"), indent=1, ensure_ascii=False)
            time.sleep(1)
        composer = (terms.get(cid) or {}).get("name")
        out.append(dict(id=f"opentracks-{i}", title=title, title_en=title_en, artist=composer, ext="mp3", genre=category, composer_id=cid,
                        composer_flags=(terms.get(cid) or {}).get("flags"), url=f"{OT}/bgm/detail/{i}/download",
                        license_url=(terms.get(cid) or {}).get("url") or LICENSES["opentracks"]["url"]))
        time.sleep(1)
    return out


def ot_english_title(track_id):
    try:
        page = ot_get(f"{OT}/en/bgm/detail/{track_id}")[0].decode("utf-8", "ignore")
        m = re.search(r"[\[“\"『「](.+?)[\]”\"』」]", re.search(r"<title>(.*?)</title>", page, re.S).group(1))
        return unescape(m.group(1)) if m else None
    except Exception:  # noqa: BLE001 - the Japanese title still names the file's sound id
        return None


def organize(dry_run=False):
    """Move every bank file to its canonical path (taxonomy + naming) and log a relocate event."""
    sb = bank()
    moved = 0
    for s in sb.state()[1]:
        f = s.get("file")
        if not f:
            continue
        parts = f.split("/")
        rel = parts[parts.index("sound-library") + 1:]
        if rel[0] == "cleared":
            source, cat = rel[1], rel[2]
        elif rel[0] == "unverified":
            source, cat = "meme-pack", rel[2] if len(rel) > 3 else "tracks"
        else:
            continue  # already canonical
        title = s["title"]
        if source == "opentracks" and not slugify(title):
            title = ot_english_title(s["sound"].rsplit("-", 1)[-1]) or title
            time.sleep(0.5)
        dest = canonical(source, cat, s["sound"], title, f.rsplit(".", 1)[-1], unverified=s["rights"] == "unverified")
        if dry_run:
            print(f"{f} -> {os.path.relpath(dest, _root())}")
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        os.rename(os.path.join(_root(), f), dest)
        sb.append(dict(event="relocate", sound=s["sound"], file=os.path.relpath(dest, _root()), sha256=s["sha256"]))
        sb.append(dict(event="annotate", sound=s["sound"], tags=[place(source, cat).split("/")[1]], source="sound-taxonomy.json"))
        moved += 1
    for d in ("cleared", "unverified"):
        root = os.path.join(_library(), d)
        for dirpath, _, files in sorted(os.walk(root), reverse=True):
            for fn in files:
                if fn == "index.md":
                    os.remove(os.path.join(dirpath, fn))
            if not dry_run and os.path.isdir(dirpath) and not os.listdir(dirpath):
                os.rmdir(dirpath)
    print(f"organize: {moved} files moved" + (" (dry run)" if dry_run else ""))


def maou(category, limit):
    links, page = [], 1
    while len(links) < limit and page < 10:
        url = f"https://maou.audio/category/{category}/" + (f"page/{page}/" if page > 1 else "")
        try:
            html = get(url)
        except Exception:  # noqa: BLE001 - past the last page
            break
        new = [l for l in dict.fromkeys(re.findall(r'href="https://maou\.audio/(\d+_[a-z0-9_]+)/"', html)) if l not in links and not l.endswith("_jp")]
        if not new:
            break
        links += new
        page += 1
        time.sleep(1)
    out = []
    for slug in links[:limit]:
        html = get(f"https://maou.audio/{slug}/")
        m = re.search(r'property="og:title" content="([^"|]+)', html) or re.search(r"<title[^>]*>\s*([^<|]+)", html)
        title = unescape(m.group(1)).strip() if m else slug.split("_", 1)[-1].replace("_", " ")
        files = set(re.findall(r'https://maou\.audio/sound/[a-z]+/maou_[a-z0-9_]+\.mp3', html))
        for f in sorted(files):
            base = f.rsplit("/", 1)[-1][:-4]
            if "short" in base:
                continue
            inst = "_inst_" in base
            out.append(dict(id="maou-" + slugify(slug) + ("-inst" if inst else ""), title=title + (" (instrumental)" if inst else ""), artist="魔王魂",
                            ext="mp3", genre=category, url=f, referer=f"https://maou.audio/{slug}/", license_url=LICENSES["maou"]["url"]))
        time.sleep(1)
    return out


def freesound(query, limit, music=False):
    key = os.environ.get("FREESOUND_API_KEY")
    if not key:
        raise SystemExit("FREESOUND_API_KEY is not set: configure it with `cs connect freesound` or in your workspace `.env`")
    q = urllib.parse.urlencode({"query": query, "filter": 'license:"Creative Commons 0" duration:' + ("[20 TO 300]" if music else "[0 TO 20]"), "sort": "downloads_desc",
                                "fields": "id,name,username,license,duration,previews,tags,url", "page_size": limit, "token": key})
    data = json.loads(get("https://freesound.org/apiv2/search/text/?" + q))
    out = []
    for r in data.get("results", []):
        if "publicdomain/zero" not in (r.get("license") or ""):
            continue
        out.append(dict(id=f"freesound-{r['id']}", title=r["name"].rsplit(".", 1)[0] if r["name"].lower().endswith((".wav", ".mp3", ".aif", ".aiff", ".ogg", ".flac", ".m4a")) else r["name"],
                        artist=r.get("username"), ext="mp3", genre=query, url=r["previews"]["preview-hq-mp3"], license_url=r.get("url") or r["license"],
                        note=f"{query} (Freesound, CC0, HQ preview)"))
    time.sleep(1)
    return out


COMMONS_API = "https://commons.wikimedia.org/w/api.php"
COMMONS_OK = re.compile(r"^(public domain|pdm?\b|cc0|cc by(?!-)( \d(\.\d)?)?( [a-z]{2})?$)", re.I)
# The file's own categories decide: "Public domain" on Commons often means only in Europe (PD EU Audio: 50-70 years),
# while a 1950s recording stays protected in the US until about 2048 and labels claim it through Content ID.
# Keep only what is free in the US too: expired US records (before 1926), US government bands, Musopen, CC0, CC BY,
# and recordings their own performer or uploader released into the public domain (PD-self, PD-user, PD-author).
COMMONS_US_SAFE = re.compile(r"^(PD US record expired|PD US expired|PD US Coast Guard|PD US (Army|Navy|Marine Corps|Marines|Air Force|"
                             r"Government|Military|Marine Band)|PD USGov|PD-USGov|Musopen|CC-Zero|CC-BY-[\d.]+(-[a-z]{2})?|PD-self|PD-user|PD-author)$", re.I)
COMMONS_SKIP = re.compile(r"midi|\.mid$|computer generated|transcri|synthes|reduction|closing bars|leitmotiv|excerpt|sample", re.I)


def _wm_ua() -> str:
    env_ua = os.environ.get("SOUND_LIBRARY_USER_AGENT")
    if env_ua:
        return env_ua
    from tools.shared.workspace_layout import creator_profile

    who = str(creator_profile().get("name") or "creator")
    return f"content-studio-sound-library/1.0 ({who})"


def wm_get(params):
    """Commons API call with an identifying user agent; waits and retries on 429 (Wikimedia's rate limit)."""
    url = f"{COMMONS_API}?{urllib.parse.urlencode(params)}"
    for wait in (0, 5, 15, 45):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": _wm_ua()}), timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
    raise SystemExit("Wikimedia kept answering 429 (rate limit); try again in a few minutes")


def commons(query, style, limit):
    """Best Commons recordings for a search: an allowed licence, real audio (not MIDI), 60 s to 15 min, under 150 MB.
    Ranked by how many search words the title contains, then public domain or CC0 over CC BY, then bytes per second."""
    pages = wm_get({"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 30,
                    "gsrsearch": query + " filetype:audio", "prop": "imageinfo|categories", "cllimit": "max",
                    "iiprop": "url|size|mime|extmetadata|metadata"}).get("query", {}).get("pages", {}).values()
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2]
    picks = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = re.sub("<[^>]+>", "", (meta.get("LicenseShortName") or {}).get("value", "")).strip()
        title = p["title"][5:]
        length = float(next((m["value"] for m in ii.get("metadata") or [] if m["name"] == "length"), 0) or 0)
        size = ii.get("size", 0)
        if not COMMONS_OK.match(lic) or "midi" in (ii.get("mime") or "") or COMMONS_SKIP.search(title):
            continue
        if size > 150e6 or size < 300e3 or (length and not 60 <= length <= 900):
            continue
        hit = sum(w in title.lower() for w in words)
        pd = 1 if re.match(r"public domain|pdm?\b|cc0", lic, re.I) else 0  # PDM = Public Domain Mark (Musopen uploads)
        cats = [x["title"][9:] for x in p.get("categories", [])]
        picks.append(((hit, pd, size / max(length, 1)), dict(title=title, ii=ii, lic=lic, meta=meta, length=length, cats=cats)))
    picks.sort(key=lambda x: x[0], reverse=True)
    out, safe = [], []
    for _, c in picks:
        if len(safe) >= limit:
            break
        cats = c["cats"]
        if any(re.match(r"CC-BY-SA", x, re.I) for x in cats) or not any(COMMONS_US_SAFE.match(x) for x in cats):
            continue
        c["why"] = next(x for x in cats if COMMONS_US_SAFE.match(x))
        safe.append(c)
    for c in safe:
        meta, ii = c["meta"], c["ii"]
        artist = re.sub("<[^>]+>", "", (meta.get("Artist") or {}).get("value", "")).strip()[:120] or None
        name = re.sub(r"\.(ogg|oga|flac|wav|mp3|opus|webm)$", "", c["title"], flags=re.I).replace("_", " ")
        sid = "commons-" + slugify(name)[:50]
        credit = None
        if not re.match(r"public domain|pd\b|cc0", c["lic"], re.I):
            credit = f'"{name}" by {artist or "unknown"}, {c["lic"]}, via Wikimedia Commons ({ii["descriptionurl"]})'
        out.append(dict(id=sid, title=name, artist=artist, ext="mp3", genre=style, mood=style, url=ii["url"],
                        license_url=ii["descriptionurl"], license_name=f'{c["lic"]} (Wikimedia Commons)', credit=credit,
                        note=f"{style} bed: {query} (Wikimedia Commons, {c['lic']}; US-safe: {c['why']})", transcode=True))
    time.sleep(1)
    return out


def to_mp3(data: bytes, name: str) -> bytes:
    import subprocess, tempfile
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in" + os.path.splitext(name)[1])
        open(src, "wb").write(data)
        dst = os.path.join(tmp, "out.mp3")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-vn", "-c:a", "libmp3lame", "-b:a", "320k", "-ar", "44100", dst],
                       check=True)
        return open(dst, "rb").read()


def download(source, it):
    if source == "commons":
        for wait in (0, 10, 30):
            time.sleep(wait)
            try:
                with urllib.request.urlopen(urllib.request.Request(it["url"], headers={"User-Agent": WM_UA}), timeout=300) as r:
                    data = r.read()
                break
            except urllib.error.HTTPError as e:
                if e.code != 429 or wait == 30:
                    raise
        time.sleep(2)
        return to_mp3(data, it["url"])
    if source == "opentracks":
        page, _ = ot_get(it["url"])
        token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', page).group(1).decode()
        data, ctype = ot_get(it["url"], data=urllib.parse.urlencode({"csrfmiddlewaretoken": token, "track": "1"}).encode(), referer=it["url"])
        if "audio" not in ctype and not data[:3] == b"ID3" and data[:2] != b"\xff\xfb":
            raise RuntimeError(f"not audio ({ctype})")
        time.sleep(2)
        return data
    try:
        data = get(it["url"], binary=True, referer=it.get("referer"))
        if it.get("referer"):
            time.sleep(1)
        return data
    except Exception:  # noqa: BLE001 - some Mixkit effects exist only as mp3; the download page names the real file
        if source != "mixkit-sfx":
            raise
        sid = it["id"].rsplit("-", 1)[-1]
        page = get(f"https://mixkit.co/free-sound-effects/download/{sid}/")
        real = re.search(rf"https://assets\.mixkit\.co/active_storage/sfx/{sid}/{sid}\.(?:wav|mp3)", page)
        if not real:
            raise
        it["url"] = real.group(0)
        return get(it["url"], binary=True)


def save_license(source):
    lib = _library()
    os.makedirs(os.path.join(lib, "licenses"), exist_ok=True)
    path = os.path.join(lib, "licenses", f"{source}.json")
    if not os.path.exists(path):
        json.dump(dict(source=source, retrieved=dt.date.today().isoformat(), **LICENSES[source]), open(path, "w"), indent=1)


def fetch(source, items, category, dry_run=False):
    category = category.replace("tag/", "").replace("/", "-")
    sb = bank()
    have = {s["sound"] for s in sb.state()[1]}
    lic = LICENSES[source]
    rows, got = [], 0
    for it in items:
        if it["id"] in have:
            continue
        dest = canonical(source, category, it["id"], it.get("title_en") or it["title"], it["ext"])
        if dry_run:
            print(f"would fetch {it['id']}: {it['title']} [{it.get('license_name', lic['name'])}] -> {os.path.relpath(dest, _root())}")
            continue
        if not os.path.isfile(dest):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            try:
                data = download(source, it)
                if it["url"].endswith(".mp3") and dest.endswith(".wav"):
                    dest = dest[:-4] + ".mp3"
            except Exception as e:  # noqa: BLE001 - report and keep going
                print(f"FAILED {it['id']} {it['url']}: {e}", file=sys.stderr)
                continue
            if len(data) < 1000:
                print(f"FAILED {it['id']}: {len(data)} bytes", file=sys.stderr)
                continue
            open(dest, "wb").write(data)
            time.sleep(0.3)
        got += 1
        kind = "meme" if source == "mixkit-sfx" or (source == "freesound" and place(source, category).startswith("sfx/")) else "evergreen"
        rows.append(dict(id=it["id"], title=it["title"], artist=it.get("artist"), kind=kind, rights="cleared", tags=[place(source, category).split("/")[1]],
                         mood=it.get("mood") or category.replace("-", " "), use=it.get("note") or (f"{it.get('genre')} sound effect" if source == "mixkit-sfx" else f"{it.get('genre')} bed"),
                         source=it["url"], file=os.path.relpath(dest, _root()), license=it.get("license_name") or lic["name"],
                         license_url=it.get("license_url") or lic["url"],
                         credit=it.get("credit") or (lic["credit"].format(title=it["title"]) if lic["credit"] else None)))
        if it.get("composer_flags"):
            print(f"check composer terms for {it['id']} ({it.get('artist')}): {', '.join(it['composer_flags'])}")
        have.add(it["id"])
    if rows:
        save_license(source)
        manifest = os.path.join(_library(), "manifests", f"{source}--{category}--{dt.date.today().isoformat()}.json")
        os.makedirs(os.path.dirname(manifest), exist_ok=True)
        json.dump(rows, open(manifest, "w"), indent=1, ensure_ascii=False)
        sb.c_import(argparse.Namespace(manifest=manifest))
    print(f"{source}/{category}: {got} new files" + (" (dry run)" if dry_run else ""))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("source", choices=list(LICENSES) + ["organize"])
    p.add_argument("categories", nargs="*", help="Mixkit genre or category slugs (from the site's URLs)")
    p.add_argument("--feel", action="append", default=[], help="Incompetech feel, e.g. Humorous, Epic, Suspenseful")
    p.add_argument("--limit", type=int, default=8, help="files per category or feel")
    p.add_argument("--title", action="append", help="Incompetech: fetch these exact titles (with --into <feel or category>)")
    p.add_argument("--into", default="humorous", help="Incompetech --title: the taxonomy-mapped feel to file them under")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    if a.source == "organize":
        return organize(a.dry_run)
    if a.source == "opentracks":
        for cat in a.categories:
            fetch("opentracks", opentracks(cat, a.limit), cat, a.dry_run)
        return
    if a.source == "freesound":
        for pair in a.categories:
            query, _, kind = pair.rpartition(":")
            tax = _taxonomy()
            is_music = kind in tax["types"]["music"]
            if not query or not (is_music or kind in tax["types"]["sfx"]):
                raise SystemExit(f'freesound arguments are "<search words>:<sfx kind or music style>"; got {pair!r}')
            fetch("freesound", freesound(query, a.limit, music=is_music), kind, a.dry_run)
        return
    if a.source == "commons":
        for pair in a.categories:
            query, _, style = pair.rpartition(":")
            tax = _taxonomy()
            if not query or style not in tax["map"]["commons"]:
                raise SystemExit(f'commons arguments are "<search words>:<style>" with a style in {sorted(tax["map"]["commons"])}; got {pair!r}')
            fetch("commons", commons(query, style, a.limit if a.limit != 8 else 1), style, a.dry_run)
        return
    if a.source == "maou":
        for cat in a.categories:
            fetch("maou", maou(cat, a.limit), cat, a.dry_run)
        return
    if a.source == "incompetech" and a.title:
        return fetch("incompetech", incompetech([a.into], 999, a.title), a.into, a.dry_run)
    if a.source == "incompetech":
        for feel in a.feel:
            fetch("incompetech", incompetech([feel], a.limit), feel.lower(), a.dry_run)
        return
    for cat in a.categories:
        try:
            items = (mixkit_music if a.source == "mixkit-music" else mixkit_sfx)(cat)
        except Exception as e:  # noqa: BLE001
            print(f"FAILED to list {a.source}/{cat}: {e}", file=sys.stderr)
            continue
        fetch(a.source, items[: a.limit], cat, a.dry_run)


if __name__ == "__main__":
    main()
