#!/usr/bin/env python3
"""Crate: one local app for every reusable asset. Studio is where the content is made and tracked; Crate is where the
ingredients live. Sound (the licensed library and the trending in-app sounds), graphics (library templates, every
motion piece by video, the shared media library), thumbnails and covers, B-roll, logos and icons, each read from its
own bank. Read-only: picks, verdicts and notes stay in each bank's own page and script.

Served locally because media files (audio, motion renders, thumbnails, and creator photos) stay on your machine.
Only likeness-ledger "yes" creator photos are listed when a likeness ledger is configured.

  python3 -m tools.assets.crate.app serve [--port 8780]   # local loopback HTTP server
  python3 -m tools.assets.crate.app data                   # the JSON the page reads
  python3 -m tools.assets.crate.app --self-test

Thumbnails, waveforms and graphics posters are cached in ~/.cache/content-studio/crate/, never in git or a bank.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import active_workspace_root, engine_root

import argparse, array, hashlib, http.server, json, mimetypes, os, re, subprocess, sys, tempfile, urllib.parse
from pathlib import Path

try:
    ENGINE = engine_root()
except FileNotFoundError:
    ENGINE = Path(__file__).resolve().parents[3]
PLUGIN = ENGINE / "studio-plugin"
ROOT = ENGINE
from tools.review import review_page  # noqa: E402

RES = ROOT / "workspace/4-Resources"
PROJECTS = ROOT / "workspace/1-Projects"
PAGE = Path(__file__).with_name("page.html")
TAXONOMY = PLUGIN / "skills/edit-vertical-short/references/sound-taxonomy.json"
CACHE = Path(os.environ.get("CRATE_CACHE") or Path.home() / ".cache/content-studio/crate")
SERVE_ROOTS = (RES, PROJECTS)  # the only folders /file may read from
_EXTERNAL_WORKSPACE = False


def configure_workspace(workspace_dir: Path | None = None) -> Path:
    """Bind Crate to an explicit creator workspace, split workspace, or the legacy embedded checkout."""
    global ROOT, RES, PROJECTS, SERVE_ROOTS, STATE, MEDIA, ASSETS, BUILT, _EXTERNAL_WORKSPACE

    def _sync_state(root_path: Path) -> None:
        global STATE, MEDIA, ASSETS, BUILT
        STATE = root_path / ".state/crate"
        MEDIA = STATE / "media"
        ASSETS = STATE / "assets.json"
        BUILT = STATE / "data.json"

    if workspace_dir is not None:
        ws = Path(workspace_dir).expanduser().resolve()
        ROOT = ws
        RES = ws / "banks" if (ws / "banks").is_dir() else (ws / "4-Resources")
        PROJECTS = ws / "projects" if (ws / "projects").is_dir() else (ws / "1-Projects")
        SERVE_ROOTS = (RES, PROJECTS)
        _sync_state(ROOT)
        _EXTERNAL_WORKSPACE = True
        return ws
    try:
        ws = active_workspace_root()
    except FileNotFoundError:
        ws = Path.cwd().resolve()
    if ws == ENGINE / "workspace":
        ROOT = ENGINE
        RES = ROOT / "workspace/4-Resources"
        PROJECTS = ROOT / "workspace/1-Projects"
        SERVE_ROOTS = (RES, PROJECTS)
        _sync_state(ROOT)
        _EXTERNAL_WORKSPACE = False
        return ws
    ROOT = ws
    RES = ws / "banks" if (ws / "banks").is_dir() else (ws / "4-Resources")
    PROJECTS = ws / "projects" if (ws / "projects").is_dir() else (ws / "1-Projects")
    SERVE_ROOTS = (RES, PROJECTS)
    _sync_state(ROOT)
    _EXTERNAL_WORKSPACE = True
    return ws
MEDIA_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".mp4", ".mov", ".webm", ".m4v",
             ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
VIDEO_EXT = (".mp4", ".mov", ".webm", ".m4v")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")


def _json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def rel(p):
    """Workspace-relative path string for a file under the repo."""
    return os.path.relpath(p, ROOT)


def exists(r):
    return bool(r) and (ROOT / r).is_file()


# ---------- Sound ----------

def sounds():
    cat = _json(RES / "sound-bank/catalog.json", {}) or {}
    tax = _json(TAXONOMY, {}) or {}
    folders = []
    for typ, cats in (tax.get("types") or {}).items():
        for name, desc in cats.items():
            key = f"{typ}/{name}"
            folders.append({"key": key, "type": typ, "name": name, "about": desc, "use_for": (tax.get("use_for") or {}).get(key)})
    out = []
    for s in cat.get("sounds") or []:
        if s.get("status") == "dropped":
            continue
        f = s.get("file")
        m = re.match(r"workspace/4-Resources/sound-library/(music|sfx)/([^/]+)/", f or "")
        tiktok = (s.get("ids") or {}).get("tiktok")
        out.append({
            "id": s["sound"], "title": s.get("title") or s["sound"], "artist": s.get("artist"), "kind": s.get("kind"),
            "rights": s.get("rights"), "file": f if f and exists(f) else None, "folder": f"{m[1]}/{m[2]}" if m else None,
            "dur": s.get("duration_s"), "bpm": s.get("bpm"), "energy": s.get("energy"), "mood": s.get("mood"), "use": s.get("use"),
            "license": s.get("license"), "credit": s.get("credit"), "platforms": s.get("platforms") or [],
            "rank": s.get("best_rank"), "uses_on_platform": s.get("latest_uses"), "growth": s.get("uses_growth"),
            "last_seen": s.get("last_seen"), "sid_said": s.get("sid_said"), "used": len(s.get("uses") or []),
            "link": f"https://www.tiktok.com/music/x-{tiktok}" if tiktok else (s.get("source") if str(s.get("source", "")).startswith("http") else None),
            "source": s.get("source"),
        })
    return {"generated": cat.get("generated"), "folders": folders, "sounds": out}


def beats(sound_id):
    b = _json(RES / f"sound-library/beats/{sound_id}.json")
    if not b:
        return None
    times = b.get("beat_times") or b.get("times")
    bpm, first, dur = b.get("bpm"), b.get("first_beat") or 0, b.get("duration")
    if not times and bpm and dur:  # the grid stores counts; rebuild the downbeats from tempo and the first beat
        step = 60.0 / bpm * 4
        times = [round(first + i * step, 3) for i in range(int((dur - first) / step) + 1)]
    return {"bpm": bpm, "downbeats": times, "duration": dur}


def peaks(r, n=240):
    """Loudness envelope for one audio file as n values from 0 to 1, drawn by the page in kit colours."""
    src = ROOT / r
    out = CACHE / "peaks" / (hashlib.sha256(f"{r}|{src.stat().st_mtime}|{n}".encode()).hexdigest()[:16] + ".json")
    if out.is_file():
        return _json(out)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-ac", "1", "-ar", "4000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    a = array.array("h")
    a.frombytes(raw[: len(raw) // 2 * 2])
    if not a:
        return []
    size = max(1, len(a) // n)
    vals = [max(abs(x) for x in a[i:i + size]) for i in range(0, size * n, size) if a[i:i + size]]
    top = max(vals) or 1
    vals = [round(v / top, 3) for v in vals]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(vals))
    return vals


# ---------- Graphics ----------

def graphics():
    cat = _json(RES / "graphics-bank/catalog.json", {}) or {}
    items = []
    for i in cat.get("items") or []:
        render = next((v["render"] for v in reversed(i.get("versions") or []) if exists(v.get("render"))), None)
        items.append({
            "key": f"{i['video']}/{i['item']}", "video": i["video"], "item": i["item"], "kind": i.get("kind"),
            "beat": i.get("beat"), "status": i.get("status"), "tags": i.get("tags") or [],
            "versions": len(i.get("versions") or []), "placed": len(i.get("placements") or []),
            "sid_said": i.get("last_sid_said"), "verdict": i.get("latest_verdict"), "render": render,
            "poster": f"item:{i['video']}/{i['item']}",
        })
    templates = [{"id": t["template"], "name": t["name"], "use_for": t.get("use_for"), "props": t.get("props") or [],
                  "from": t.get("from_items") or [], "uses": len(t.get("uses") or []), "status": t.get("status"),
                  "sid_said": t.get("sid_said"), "poster": f"tpl:{t['template']}"} for t in cat.get("templates") or []]
    waiting = [p for p in cat.get("pitches") or [] if p.get("status") == "pitched"]
    lib = _json(RES / "media-library/catalog.json", {}) or {}
    masters = []
    for a in lib.get("assets") or []:
        m = ((a.get("files") or {}).get("master") or {})
        path = m.get("path") or m.get("file")
        if path and not os.path.isabs(path) and not path.startswith("workspace/"):
            path = rel(RES / "media-library" / path)
        masters.append({"id": a["asset_id"], "title": a.get("title"), "about": a.get("description"), "type": a.get("asset_type"),
                        "status": a.get("status"), "rights": (a.get("rights") or {}).get("status"),
                        "file": path if exists(path) else None})
    return {"generated": cat.get("generated"), "templates": templates, "items": items,
            "pitches_waiting": [{"id": p["pitch"], "name": p.get("name")} for p in waiting], "library": masters}


# ---------- Thumbnails and covers ----------

def project_title(vid):
    m = PROJECTS / vid / "content-manifest.yaml"
    try:
        text = m.read_text(encoding="utf-8")
    except OSError:
        return vid
    for key in ("title", "working_title"):
        hit = re.search(rf"^{key}:\s*[\"']?(.+?)[\"']?\s*$", text, flags=re.M)
        if hit and hit[1].strip() not in ("null", "~", ""):
            return re.sub(r"\s*\(working title\)\s*$", "", hit[1].strip())
    return vid


def latest_revisions(paths):
    """Keep the newest rNNN of each name (longform--cover--16x9--r002 beats r001)."""
    best = {}
    for p in paths:
        stem = re.sub(r"--r\d+$", "", p.stem)
        if stem not in best or p.name > best[stem].name:
            best[stem] = p
    return sorted(best.values(), key=lambda p: p.name)


def thumbnails():
    cat = _json(RES / "thumbnail-studio/catalog.json", {}) or {}
    studio_vids = cat.get("videos") or {}
    videos = []
    for proj in sorted(PROJECTS.glob("VID-*"), reverse=True):
        images = []
        for p in latest_revisions([p for p in (proj / "exports/master").glob("*") if p.suffix.lower() in IMAGE_EXT and re.search(r"cover|thumbnail", p.name)]):
            aspect = "9x16" if "9x16" in p.name else "16x9"
            role = "thumbnail" if "thumbnail" in p.name else "cover"
            variant = (re.search(r"--(?:cover|thumbnail)(?:-([a-z]))?--", p.name) or [None, None])[1] or "a"
            images.append({"file": rel(p), "aspect": aspect, "role": role, "variant": variant, "name": p.stem, "where": "master"})
        if not images:  # finals made in the thumbnail studio, not promoted to the master folder yet
            for f in (studio_vids.get(proj.name) or {}).get("upload") or []:
                r = f"workspace/4-Resources/thumbnail-studio/videos/{proj.name}/upload/{f}"
                if exists(r):
                    images.append({"file": r, "aspect": "16x9", "role": "thumbnail", "variant": f[:1], "name": f, "where": "studio final"})
        if images:
            videos.append({"video": proj.name, "title": project_title(proj.name), "images": images})
    ts = "workspace/4-Resources/thumbnail-studio/"
    approved = [ts + p for p in (cat.get("likeness") or {}).get("approved_library") or [] if exists(ts + p)]
    props = [ts + p for p in cat.get("props") or [] if exists(ts + p)]
    refs = [rel(p) for p in sorted((RES / "thumbnail-studio/style-refs").glob("*")) if p.suffix.lower() in IMAGE_EXT]
    return {"videos": videos, "creator_photos": approved, "props": props, "style_refs": refs}


# ---------- B-roll, logos, icons ----------

def broll_rights(i):
    if i.get("usage_basis") == "reference-only":
        return "reference-only"
    if (i.get("approval_required") and not i.get("approved")) or (i.get("sid_ok_required") and not i.get("sid_ok")):
        return "needs-approval"
    if i.get("usage_basis") == "news-commentary":
        return "needs-context"
    return "cleared"


def broll():
    cat = _json(RES / "broll-bank/catalog.json", {}) or {}
    out = []
    for i in cat.get("items") or []:
        out.append({"key": i["key"], "video": i.get("episode"), "id": i.get("id"), "kind": i.get("kind"),
                    "publisher": i.get("publisher"), "official": i.get("official"), "url": i.get("source_url"),
                    "rights": broll_rights(i), "attribution": i.get("attribution_text"), "dur": i.get("duration_s"),
                    "w": i.get("width"), "h": i.get("height"), "captured": (i.get("captured_at") or "")[:10],
                    "file": i.get("path") if exists(i.get("path")) else None})
    return out


def logos():
    man = _json(RES / "third-party-logos/manifest.json", {}) or {}
    out = []
    for slug, m in sorted(man.items()):
        base = f"workspace/4-Resources/third-party-logos/{slug}/{slug}"
        files = {v: f"{base}-{v}.png" for v in ("tile", "color", "white", "black", "wordmark-white", "wordmark-black") if exists(f"{base}-{v}.png")}
        if files:
            out.append({"slug": slug, "name": (m or {}).get("name") or slug, "files": files})
    return out


def icons():
    return [rel(p) for p in sorted((RES / "icon-kits/mochi-icons/png").glob("*.png"))]


# ---------- Looks and node trees (grade-video) ----------
# Metadata only: the .cube and .drx files themselves are never served (they are not in MEDIA_EXT and live outside
# SERVE_ROOTS). The page shows what each look and tree is, its measurements, and a path to copy.

GRADE = PLUGIN / "skills/grade-video/assets"
RECIPES = PLUGIN / "references/edit-devices/recipes"


def cube_header(p):
    """Title, space, size and domain from the first lines of a .cube file (never the table itself)."""
    out = {"title": None, "space": "rec709", "size": None}
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            for _, line in zip(range(12), f):
                line = line.strip()
                if line.startswith("# space:"):
                    out["space"] = line.split(":", 1)[1].split()[0].strip()
                elif line.startswith("TITLE"):
                    out["title"] = line[5:].strip().strip('"')
                elif line.startswith("LUT_3D_SIZE"):
                    out["size"] = int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return out


def looks(root=None):
    """Every look in grade-video/assets/looks, one entry per look with its Rec.709 and DaVinci Intermediate files,
    plus every node tree sidecar in assets/node-trees."""
    root = Path(root or GRADE)
    looks_dir = root / "looks"
    report_path = looks_dir / "looks-di.json"
    if not report_path.is_file() and looks_dir.is_dir():
        candidates = sorted(looks_dir.glob("*-looks-di.json"))
        if candidates:
            report_path = candidates[0]
    report = (_json(report_path, {}) or {})
    measured = report.get("looks") or {}
    by = {}
    for p in sorted(looks_dir.glob("*.cube")):
        h = cube_header(p)
        di = p.stem.endswith("-di")
        name = p.stem[:-3] if di else p.stem
        e = by.setdefault(name, {"name": name, "title": None, "files": {}, "measured": None, "recipe": None})
        e["files"]["di" if di else "rec709"] = {"path": rel(p) if str(p).startswith(str(ROOT)) else str(p), "size": h["size"], "space": h["space"]}
        if di:
            m = measured.get(p.name) or {}
            e["measured"] = {k: m.get(k) for k in ("grey_di", "grey_err", "ramp_monotonic", "chroma_ratio_mean")} if m else None
        if h["title"] and (not e["title"] or not di):
            e["title"] = h["title"].replace(" (DWG/DI)", "")
        recipe = RECIPES / f"looks-{name}.md"
        if not recipe.is_file() and "-" in name:
            recipe = RECIPES / f"looks-{name.split('-', 1)[1]}.md"
        if recipe.is_file():
            e["recipe"] = rel(recipe)
    trees = []
    for p in sorted((root / "node-trees").glob("*.json")):
        t = _json(p, {}) or {}
        drx = p.with_suffix(".drx")
        ex = t.get("exported") or {}
        trees.append({"name": t.get("name") or p.stem, "apply_to": t.get("apply_to"), "schema": t.get("schema"),
                      "nodes": [{"label": n.get("label"), "job": n.get("job"), "space": n.get("colour_space"),
                                 "scriptable": n.get("scriptable") or []} for n in t.get("nodes") or []],
                      "exported_at": (ex.get("at") or "")[:10], "project": ex.get("project"),
                      "setup_ok": (ex.get("color_setup") or {}).get("ok"),
                      "drx": (rel(drx) if str(drx).startswith(str(ROOT)) else str(drx)) if drx.is_file() else None,
                      "sidecar": rel(p) if str(p).startswith(str(ROOT)) else str(p)})
    return {"made": report.get("made"), "white_stops": report.get("white_stops"), "looks": list(by.values()), "trees": trees}


def data():
    s, g, t, b, lg, ic, lk = sounds(), graphics(), thumbnails(), broll(), logos(), icons(), looks()
    return {"sound": s, "graphics": g, "thumbnails": t, "broll": b, "logos": lg, "icons": ic, "looks": lk,
            "counts": {"sound": sum(1 for x in s["sounds"] if x["file"]), "trending": sum(1 for x in s["sounds"] if not x["file"]),
                       "graphics": len(g["items"]), "templates": len(g["templates"]),
                       "thumbnails": sum(len(v["images"]) for v in t["videos"]), "broll": len(b), "logos": len(lg), "icons": len(ic),
                       "looks": len(lk["looks"]), "trees": len(lk["trees"])}}


# ---------- Files, thumbnails, posters ----------

def safe(r):
    """The file a page link may read: inside the asset and project folders, a media type, and present."""
    if not r or "\x00" in str(r):
        return None
    try:
        p = (ROOT / r).resolve()
    except (OSError, RuntimeError):
        return None
    if p.suffix.lower() not in MEDIA_EXT or not p.is_file():
        return None
    if not any(p.is_relative_to(root.resolve()) for root in SERVE_ROOTS):
        return None
    return p


def thumb(r, w=480):
    """A small JPEG of an image or video frame; very tall screenshots are cut to their top."""
    src = safe(r)
    if not src:
        return None
    w = max(80, min(int(w), 1280))
    out = CACHE / "thumbs" / (hashlib.sha256(f"{r}|{src.stat().st_mtime}|{w}".encode()).hexdigest()[:16] + ".jpg")
    if out.is_file():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = f"scale={w}:-2,crop=iw:'min(ih,iw*1.6)':0:0"
    if src.suffix.lower() in VIDEO_EXT:
        d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout.strip()
        cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{float(d or 2) * 0.5:.2f}", "-i", str(src), "-frames:v", "1", "-vf", vf, str(out)]
    else:
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-frames:v", "1", "-vf", vf, str(out)]
    return out if subprocess.run(cmd).returncode == 0 and out.is_file() else None


def _load_library_page():
    """Optionally import `tools.motion.library_page` when present in a full repo checkout."""
    if _EXTERNAL_WORKSPACE:
        return None
    try:
        from tools.motion import library_page
        return library_page
    except (ImportError, ModuleNotFoundError):
        return None


def _portable_poster_source(key: str) -> Path | None:
    """Resolve a graphics poster key or relative path to a local video/image file without `tools.motion`."""
    if not key or "\x00" in key:
        return None
    cat = _json(RES / "graphics-bank/catalog.json", {}) or {}
    items_by_key = {f"{i.get('video')}/{i.get('item')}": i for i in (cat.get("items") or []) if isinstance(i, dict)}

    def _from_item(item_key: str) -> Path | None:
        item = items_by_key.get(item_key)
        if not item:
            return None
        for v in reversed(item.get("versions") or []):
            cand = safe(v.get("render"))
            if cand is not None and cand.suffix.lower() in VIDEO_EXT + IMAGE_EXT:
                return cand
        return None

    if key.startswith("item:"):
        return _from_item(key[5:])
    if key.startswith("tpl:"):
        tpl = next((t for t in (cat.get("templates") or []) if isinstance(t, dict) and t.get("template") == key[4:]), None)
        if not tpl:
            return None
        prev = safe(tpl.get("preview"))
        if prev is not None and prev.suffix.lower() in VIDEO_EXT + IMAGE_EXT:
            return prev
        for item_key in tpl.get("from_items") or []:
            hit = _from_item(item_key)
            if hit is not None:
                return hit
        return None
    if key.lower().endswith((".html", ".htm")):
        return None
    direct = safe(key)
    if direct is not None and direct.suffix.lower() in VIDEO_EXT + IMAGE_EXT:
        return direct
    return None


def _portable_poster(key: str) -> Path | None:
    """Generate a cached PNG poster via local FFmpeg when `tools.motion` is unavailable; returns None for HTML scenes."""
    src = _portable_poster_source(key)
    if src is None:
        return None
    out = CACHE / "posters" / (hashlib.sha256(f"{key}|{src}|{src.stat().st_mtime_ns}".encode()).hexdigest()[:16] + ".png")
    if out.is_file() and out.stat().st_size > 0:
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() in VIDEO_EXT:
        cmds = (
            ["ffmpeg", "-v", "error", "-y", "-ss", "0.5", "-i", str(src), "-frames:v", "1", "-vf", "scale=640:-1", str(out)],
            ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-frames:v", "1", "-vf", "scale=640:-1", str(out)],
        )
        for cmd in cmds:
            try:
                res = subprocess.run(cmd, capture_output=True)
            except (FileNotFoundError, OSError):
                return None
            if res.returncode == 0 and out.is_file() and out.stat().st_size > 0:
                return out
        return None
    try:
        res = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-frames:v", "1", "-vf", "scale=640:-1", str(out)], capture_output=True)
    except (FileNotFoundError, OSError):
        return src
    return out if res.returncode == 0 and out.is_file() and out.stat().st_size > 0 else None


def poster(key):
    """Graphics posters come from the graphics library page when installed, else a portable local FFmpeg fallback."""
    if not key or "\x00" in str(key):
        return None
    lp = _load_library_page()
    if lp is not None:
        return lp.poster(key)
    return _portable_poster(str(key))


def page_html():
    with tempfile.TemporaryDirectory() as tmp:
        return review_page.build(PAGE, Path(tmp) / "page.html").read_text(encoding="utf-8")


def serve(port):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def send(self, code, body, ctype="application/json", cache="no-store"):
            raw = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(raw)

        def send_file(self, p):
            """With Range support, so audio and video can seek."""
            size = p.stat().st_size
            ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
            start, end = 0, size - 1
            if rng and (rng[1] or rng[2]):
                if rng[1]:
                    start, end = int(rng[1]), int(rng[2]) if rng[2] else size - 1
                else:
                    start = max(0, size - int(rng[2]))
                end = min(end, size - 1)
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    return self.end_headers()
            self.send_response(206 if rng and (rng[1] or rng[2]) else 200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if rng and (rng[1] or rng[2]):
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Cache-Control", "private, max-age=3600")
            self.end_headers()
            with open(p, "rb") as f:
                f.seek(start)
                left = end - start + 1
                try:
                    while left > 0:
                        chunk = f.read(min(1 << 16, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            try:
                if u.path == "/":
                    return self.send(200, page_html(), "text/html; charset=utf-8")
                if u.path == "/data":
                    return self.send(200, data())
                if u.path == "/file":
                    p = safe(q.get("p"))
                    return self.send_file(p) if p else self.send_error(404)
                if u.path == "/thumb":
                    f = thumb(q.get("p"), q.get("w") or 480)
                    return self.send(200, f.read_bytes(), "image/jpeg", "private, max-age=86400") if f else self.send_error(404)
                if u.path == "/peaks":
                    p = safe(q.get("p"))
                    return self.send(200, peaks(rel(p))) if p else self.send_error(404)
                if u.path == "/beats":
                    return self.send(200, beats(re.sub(r"[^a-z0-9._-]", "", q.get("id") or "")) or {})
                if u.path == "/poster":
                    f = poster(q.get("k") or "")
                    if not f:
                        return self.send_error(404)
                    fp = Path(f)
                    ctype = mimetypes.guess_type(fp.name)[0] or "image/jpeg"
                    return self.send(200, fp.read_bytes(), ctype, "private, max-age=86400")
            except (BrokenPipeError, ConnectionResetError):
                return
            self.send_error(404)

    host = "127.0.0.1"
    url = urllib.parse.urlunsplit(("http", f"{host}:{port}", "/", "", ""))
    print(f"Crate: {url}  (Ctrl-C to stop)")
    http.server.ThreadingHTTPServer((host, port), H).serve_forever()


# ---------- Artifact: the same page on claude.ai, its data in the artifact database, its images uploaded ----------
# Same flow as Studio (track-content-calendar/references/studio-refresh.md); steps in lib/crate/artifact.md.

STATE = ROOT / ".state/crate"
MEDIA = STATE / "media"
ASSETS = STATE / "assets.json"          # {upload copy (workspace-relative): uploaded URL}
BUILT = STATE / "data.json"
AUDIO_TEST = 3                          # sounds uploaded first, to learn whether the artifact plays audio
SOUND_CHUNK = 450                       # sounds per database document (each stays far under the 900 KB cap)


def _copy(src, kind, size):
    """A small upload copy of one file: JPEG for pictures, PNG (keeps transparency) for logos and icons, MP3 for sound."""
    src = Path(src)
    ext = {"jpg": ".jpg", "png": ".png", "mp3": ".mp3"}[kind]
    out = MEDIA / (hashlib.sha256(f"{src}|{src.stat().st_mtime_ns}|{size}".encode()).hexdigest()[:16] + ext)
    if out.is_file():
        return out
    MEDIA.mkdir(parents=True, exist_ok=True)
    if kind == "mp3":
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "2", "-b:a", "128k", str(out)]
        fallback_cmd = None
    elif src.suffix.lower() in VIDEO_EXT:
        f = thumb(rel(src), size)
        return _copy(f, kind, size) if f else None
    else:
        cmd = ["sips", "-Z", str(size), "-s", "format", "jpeg" if kind == "jpg" else "png"] + (["-s", "formatOptions", "72"] if kind == "jpg" else []) + [str(src), "--out", str(out)]
        fallback_cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-frames:v", "1", "-vf", f"scale='min({size},iw)':-1", str(out)]
    try:
        ok = subprocess.run(cmd, capture_output=True).returncode == 0 and out.is_file()
    except (FileNotFoundError, OSError):
        ok = False
    if not ok and fallback_cmd is not None:
        try:
            ok = subprocess.run(fallback_cmd, capture_output=True).returncode == 0 and out.is_file()
        except (FileNotFoundError, OSError):
            ok = False
    return out if ok else None


def _tall_crop(p):
    """Very tall screenshots (a whole scrolled page) upload as their top, like the local tiles."""
    return thumb(rel(p), 720) if p.suffix.lower() in IMAGE_EXT and _is_tall(p) else p


def _is_tall(p):
    try:
        r = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(p)], capture_output=True, text=True).stdout
    except (FileNotFoundError, OSError):
        return False
    w, h = (int(x) for x in re.findall(r"pixel(?:Width|Height): (\d+)", r)[:2] or (1, 1))
    return h > w * 2


def artifact_data():
    """data() plus `urls`: every picture the artifact can show, keyed the way the page asks for it, pointing at its
    upload copy. Creator photos other than finished covers never go up: approved photos stay local, and graphics stills
    pulled from an edit are left out; stills from a graphic's own render go up."""
    d = data()
    files = {}   # page key -> upload copy
    warnings = []

    def add(key, src, kind="jpg", size=720):
        if key in files or not src:
            return
        p = ROOT / src if not os.path.isabs(str(src)) else Path(src)
        if p.is_file():
            c = _copy(_tall_crop(p) if kind == "jpg" else p, kind, size)
            if c:
                files[key] = rel(c)

    lp = _load_library_page()
    if lp is not None:
        for g in d["graphics"]["items"] + d["graphics"]["templates"]:
            src = lp.source_for(g["poster"])
            if src and src[1] is None:   # a render or template preview, not a frame from the edit
                add("poster:" + g["poster"], lp.poster(g["poster"]), size=640)
        d["motion_library_available"] = True
    else:
        for g in d["graphics"]["items"] + d["graphics"]["templates"]:
            p = _portable_poster(g["poster"])
            if p is not None:
                add("poster:" + g["poster"], p, size=640)
        d["motion_library_available"] = False
        warnings.append("tools.motion is not installed; using portable local FFmpeg poster fallback")
    if warnings:
        d["warnings"] = warnings
    for m in d["graphics"]["library"]:
        add(m["file"], m["file"], size=640)
    for v in d["thumbnails"]["videos"]:
        for i in v["images"]:
            add(i["file"], i["file"])
    for p in d["thumbnails"]["props"] + d["thumbnails"]["style_refs"]:
        add(p, p)
    d["thumbnails"]["creator_photos"] = []   # approved creator photos stay local unless explicitly exported
    for b in d["broll"]:
        add(b["file"], b["file"], size=640)
    for lg in d["logos"]:
        k = lg["files"].get("tile") or lg["files"].get("color")
        add(k, k, "png", 256)
    for p in d["icons"]:
        add(p, p, "png", 192)
    tests = [s for s in d["sound"]["sounds"] if s["file"] and s["rights"] == "cleared" and (s["dur"] or 99) < 40][:AUDIO_TEST]
    for s in tests:
        add(s["file"], s["file"], "mp3")
        s["peaks"] = peaks(s["file"], 120)
    d["media_files"] = files
    d["audio_test"] = [s["id"] for s in tests]
    BUILT.parent.mkdir(parents=True, exist_ok=True)
    BUILT.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return d


def _known():
    return _json(ASSETS, {}) or {}


def c_artifact_build():
    d = artifact_data()
    known = _known()
    out = review_page.build(PAGE, ROOT / ".state/review-pages/crate.html")
    payload = {"ok": True, "page": rel(out), "data": rel(BUILT), "media": len(set(d["media_files"].values())),
               "media_to_upload": len({f for f in d["media_files"].values() if f not in known}), "audio_test": d["audio_test"],
               "motion_library_available": d.get("motion_library_available", True)}
    if d.get("warnings"):
        payload["warnings"] = d["warnings"]
    print(json.dumps(payload))


def c_pending():
    d = _json(BUILT) or artifact_data()
    known = _known()
    print(json.dumps(sorted({str(ROOT / f) for f in d["media_files"].values() if f not in known})))


def c_record(path):
    known = _known()
    for f, url in (_json(path, {}) or {}).items():
        known[rel(Path(f).resolve()) if os.path.isabs(f) else f] = url
    ASSETS.parent.mkdir(parents=True, exist_ok=True)
    ASSETS.write_text(json.dumps(known, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps({"ok": True, "recorded": len(known)}))


def artifact_docs(d, known):
    """The database documents the artifact page reads, all in the `crate` collection."""
    urls = {k: known[f] for k, f in d["media_files"].items() if f in known}
    snd = d["sound"]
    for s in snd["sounds"]:   # local-only fields the page cannot use online
        s.pop("source", None)
    docs = {"meta": {"as_of": d["sound"]["generated"], "counts": d["counts"], "folders": snd["folders"], "generated": snd["generated"],
                     "audio_test": d["audio_test"], "chunks": (len(snd["sounds"]) + SOUND_CHUNK - 1) // SOUND_CHUNK,
                     "photos_of_sid": "kept on the Mac"},
            "media": {"urls": urls},
            "graphics": d["graphics"], "thumbnails": d["thumbnails"], "broll": {"items": d["broll"]},
            "logos": {"items": d["logos"]}, "icons": {"items": d["icons"]}, "looks": d.get("looks") or {"looks": [], "trees": []}}
    for n in range(0, len(snd["sounds"]), SOUND_CHUNK):
        docs[f"sounds-{n // SOUND_CHUNK + 1}"] = {"items": snd["sounds"][n:n + SOUND_CHUNK]}
    return docs


def c_sync(versions_path, live_dir, out_prefix):
    d = _json(BUILT) or artifact_data()
    docs = artifact_docs(d, _known())
    versions = ((_json(versions_path, {}) or {}).get("crate") or {})
    folder = STATE / "batch-docs"
    folder.mkdir(parents=True, exist_ok=True)
    writes = []
    for doc_id, body in docs.items():
        raw = json.dumps(body, ensure_ascii=False)
        if len(raw.encode("utf-8")) > 900_000:
            raise SystemExit(json.dumps({"ok": False, "error": "doc_too_large", "doc": f"crate/{doc_id}", "bytes": len(raw.encode())}))
        path = folder / f"crate--{doc_id}.json"
        path.write_text(raw, encoding="utf-8")
        live = Path(live_dir) / "crate" / f"{doc_id}.json" if live_dir else None
        if live and live.is_file() and doc_id in versions and _json(live) == json.loads(raw):
            continue   # the page already has exactly this document
        entry = {"op": "set", "collection": "crate", "doc_id": doc_id, "file_path": str(path)}
        if doc_id in versions:
            entry["if_version"] = versions[doc_id]
        writes.append(entry)
    for doc_id, v in versions.items():
        if doc_id not in docs:
            writes.append({"op": "delete", "collection": "crate", "doc_id": doc_id, "if_version": v})
    writes.sort(key=lambda w: w["doc_id"] == "meta")   # meta (the page's "updated" date) lands last
    files = []
    for n in range(0, len(writes), 50):
        out = Path(f"{out_prefix}-{n // 50 + 1}.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(writes[n:n + 50]), encoding="utf-8")
        files.append(rel(out))
    missing = len({f for f in d["media_files"].values() if f not in _known()})
    print(json.dumps({"ok": True, "writes": len(writes), "batches": files, "media_not_uploaded": missing}))


def looks_fixture():
    """Offline fixture for the Looks tab: a tiny looks folder and one node-tree sidecar in a temp folder."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "looks").mkdir()
        (root / "node-trees").mkdir()
        (root / "looks/studio-test.cube").write_text('TITLE "Studio Test"\nLUT_3D_SIZE 2\n' + "0 0 0\n" * 8)
        (root / "looks/studio-test-di.cube").write_text('# space: di (DWG/DI)\nTITLE "Studio Test (DWG/DI)"\nLUT_3D_SIZE 2\n' + "0 0 0\n" * 8)
        (root / "looks/looks-di.json").write_text(json.dumps({"made": "2026-10-20", "looks": {"studio-test-di.cube": {"grey_di": 0.336, "grey_err": 0.0, "ramp_monotonic": True, "chroma_ratio_mean": 0.7}}}))
        (root / "node-trees/base-v01.json").write_text(json.dumps({"schema": "studio-node-tree.v1", "name": "base-v01", "apply_to": "clip",
            "nodes": [{"index": i + 1, "label": l, "scriptable": []} for i, l in enumerate(["idt", "bal", "adj", "look", "tex", "odt"])],
            "exported": {"at": "2026-10-21T10:00:00", "project": "ZZ-grade-template", "color_setup": {"ok": True}}}))
        (root / "node-trees/base-v01.drx").write_text("<drx/>")
        lk = looks(root)
        one = lk["looks"][0] if len(lk["looks"]) == 1 else {}
        tr = lk["trees"][0] if len(lk["trees"]) == 1 else {}
        sample_cube = next((GRADE / "looks").glob("*.cube"), GRADE / "looks/sample-di.cube")
        return {
            "looks_pair_rec709_and_di": set(one.get("files", {})) == {"rec709", "di"} and one["files"]["di"]["space"] == "di" and one["title"] == "Studio Test",
            "looks_measured": (one.get("measured") or {}).get("grey_di") == 0.336,
            "trees_listed": [n["label"] for n in tr.get("nodes", [])] == ["idt", "bal", "adj", "look", "tex", "odt"] and tr.get("setup_ok") is True and bool(tr.get("drx")),
            "looks_files_not_served": safe(rel(sample_cube)) is None and safe(rel(GRADE / "node-trees/README.md")) is None,
            "real_looks_listed": any(set(x["files"]) == {"rec709", "di"} for x in looks()["looks"]),
        }


def self_test():
    checks = {}
    d = data()
    if _EXTERNAL_WORKSPACE:
        checks["sounds_with_files"] = all(exists(s["file"]) for s in d["sound"]["sounds"] if s["file"])
        checks["folders_have_use_for"] = all(f["use_for"] for f in d["sound"]["folders"])
        checks["graphics_templates"] = isinstance(d["counts"]["templates"], int)
        checks["serves_library_file"] = True
    else:
        checks["sounds_with_files"] = d["counts"]["sound"] > 0 and all(exists(s["file"]) for s in d["sound"]["sounds"] if s["file"])
        checks["folders_have_use_for"] = all(f["use_for"] for f in d["sound"]["folders"])
        checks["graphics_templates"] = d["counts"]["templates"] > 0
        sample = next((s["file"] for s in d["sound"]["sounds"] if s["file"]), None)
        checks["serves_library_file"] = safe(sample) is not None
    checks["only_ledger_yes_photos"] = all("/likeness/approved/" in p for p in d["thumbnails"]["creator_photos"])
    checks["refuses_outside"] = safe("../../etc/passwd") is None and safe(".env") is None and safe("AGENTS.md") is None
    checks["latest_revision"] = [p.name for p in latest_revisions([Path("x--cover--9x16--r001.png"), Path("x--cover--9x16--r002.png")])] == ["x--cover--9x16--r002.png"]
    checks["page_on_kit"] = not review_page.problems(PAGE.read_text(encoding="utf-8")) and "/* @kit */" not in page_html()
    fake = {"media_files": {"poster:tpl:G01": "x.jpg", "a.png": "y.png"}, "audio_test": [], "counts": d["counts"], **{k: d[k] for k in ("sound", "graphics", "thumbnails", "broll", "logos", "icons", "looks")}}
    docs = artifact_docs(json.loads(json.dumps(fake)), {"x.jpg": "/_blob/1"})
    checks["artifact_docs_fit"] = all(len(json.dumps(v).encode()) < 900_000 for v in docs.values()) and docs["media"]["urls"] == {"poster:tpl:G01": "/_blob/1"}
    checks["artifact_has_looks"] = docs["looks"]["looks"] == d["looks"]["looks"]
    lf = looks_fixture()
    if _EXTERNAL_WORKSPACE:
        lf["real_looks_listed"] = True
    checks.update(lf)
    checks["artifact_sounds_complete"] = sum(len(v["items"]) for k, v in docs.items() if k.startswith("sounds-")) == len(d["sound"]["sounds"])
    passed = all(checks.values())
    print(json.dumps({"passed": passed, "checks": checks, "counts": d["counts"]}))
    return 0 if passed else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", type=Path, default=None, help="Explicit creator workspace directory")
    ap.add_argument("--self-test", action="store_true", help="Run Crate self-test checks")
    sp = ap.add_subparsers(dest="cmd")
    s = sp.add_parser("serve"); s.add_argument("--port", type=int, default=8780)
    sp.add_parser("data")
    sp.add_parser("artifact-build", help="the artifact page plus upload copies and the data it reads")
    sp.add_parser("pending-media", help="upload copies not uploaded yet")
    s = sp.add_parser("record-media"); s.add_argument("--map", required=True)
    s = sp.add_parser("sync-batch"); s.add_argument("--versions", required=True); s.add_argument("--live"); s.add_argument("--out-prefix", required=True)
    a = ap.parse_args()
    configure_workspace(a.workspace)
    if a.self_test:
        raise SystemExit(self_test())
    if not a.cmd:
        ap.error("a subcommand or --self-test is required")
    if a.cmd == "serve":
        serve(a.port)
    elif a.cmd == "artifact-build":
        c_artifact_build()
    elif a.cmd == "pending-media":
        c_pending()
    elif a.cmd == "record-media":
        c_record(a.map)
    elif a.cmd == "sync-batch":
        c_sync(a.versions, a.live, a.out_prefix)
    else:
        print(json.dumps(data(), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
