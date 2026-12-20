#!/usr/bin/env python3
"""The graphics library page: numbered templates every video can reuse, library candidates from the audit, and the gap
scan's pitches, each with Approve / Pass / Add a note. Served on this Mac; every click is written straight into the
graphics bank through graphics_bank.py (the bank's only writer), with Sid's note or the button he pressed as his words.
Approving a library candidate also adds it to the library as the next G-number.

This is the local page. Sessions with the Artifact tool can publish the same page later; this one needs no publishing
and its save state is the bank itself.

  python3 tools/motion/library_page.py serve [--port 8767]   # open http://127.0.0.1:8767/
  python3 tools/motion/library_page.py data                   # the JSON the page reads
  python3 tools/motion/library_page.py poster <key>           # one poster still (key: item:<VID>/<item> or tpl:G01)
  python3 tools/motion/library_page.py --self-test

Posters are stills pulled from each piece's latest render, or from the edit it was placed in. They can show Sid on
camera, so they are cached on this Mac only (~/.cache/content-agent/library-posters/), never in git or the bank.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import is_split_mode, resolve_layout

import argparse, hashlib, http.server, json, os, subprocess, sys, tempfile, threading, urllib.parse
from pathlib import Path

ROOT = engine_root()
PLUGIN = ROOT / "studio-plugin"
if PLUGIN.is_dir():
    sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(ROOT))
from tools.review import review_page  # noqa: E402

BANK_PY = ROOT / "tools/motion/explainer/graphics_bank.py"
PAGE = PLUGIN / "skills/make-motion-graphics/assets/library-page.html"
LOCK = threading.Lock()
VIDEO_EXT = (".mp4", ".mov", ".webm", ".m4v")
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")


def _cache_dir() -> Path:
    override = os.environ.get("LIBRARY_POSTER_CACHE")
    if override:
        return Path(override)
    if is_split_mode():
        return resolve_layout().state_dir / "library-posters"
    return Path.home() / ".cache/content-agent/library-posters"


def bank(*args, check=True):
    """Run graphics_bank.py (the bank's only writer) with the caller's environment, so GRAPHICS_BANK_DIR is honoured."""
    r = subprocess.run([sys.executable, str(BANK_PY), *args], capture_output=True, text=True, cwd=ROOT)
    if check and r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else f"exit {r.returncode}")
    return r


def rev(p):
    """A pitch's revision: changes if the pitch is ever re-logged with different words, so an old click never applies."""
    core = {k: p.get(k) for k in ("name", "idea", "reuse", "why_new", "line", "line_at", "from_items")}
    return hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()[:10]


def data():
    tpls = json.loads(bank("library", "--all", "--json").stdout)
    pts = json.loads(bank("pitches", "--json").stdout)
    for t in tpls:
        t["poster"] = f"tpl:{t['template']}"
    by_id = {t["template"]: t for t in tpls}
    for p in pts:
        p["rev"] = rev(p)
        if p.get("kind") == "audit":
            p["posters"] = [f"item:{s}" for s in p["from_items"][:3]]
        else:
            p["posters"] = [f"tpl:{c['template']}" for c in p.get("closest") or [] if c.get("template") in by_id][:3]
    return {"templates": tpls, "pitches": pts}


def _items():
    """Folded bank items by <VID>/<item>, read from the generated catalog when fresh, else from history via the bank."""
    from tools.motion.explainer import graphics_bank as gb  # noqa: E402  (read-only use of its fold)
    if os.environ.get("GRAPHICS_BANK_DIR"):
        gb.BANK = os.environ["GRAPHICS_BANK_DIR"]
    _, its, _ = gb.state()
    return {f"{c['video']}/{c['item']}": c for c in its}, gb


def _abs(p):
    return p if os.path.isabs(p) else str(ROOT / p)


def source_for(key):
    """(file, seconds or None) to pull a poster from: the template's preview, its first piece's latest existing render,
    else the edit the piece was placed in."""
    its, gb = _items()
    if key.startswith("tpl:"):
        t = gb.templates().get(key[4:])
        if not t:
            return None
        if t.get("preview") and os.path.isfile(_abs(t["preview"])):
            return _abs(t["preview"]), None
        keys = t["from_items"]
    elif key.startswith("item:"):
        keys = [key[5:]]
    else:
        return None
    for k in keys:
        c = its.get(k)
        if not c:
            continue
        for v in reversed(c["versions"]):
            r = v.get("render")
            if r and os.path.isfile(_abs(r)) and r.lower().endswith(VIDEO_EXT + IMAGE_EXT):
                return _abs(r), None
        for pl in reversed(c["placements"]):
            m = pl.get("master")
            at = pl["start"] + (pl.get("dur") or 2) * 0.6
            if m and os.path.isfile(_abs(m)):
                return _abs(m), at
            pub = published_master(c)  # the review file it was placed in is gone: the published cut keeps nearly the same times
            if pub:
                return pub, at
    return None


def published_master(c):
    """The video's published master in the item's aspect ratio (exports/master/*--publish-master--<aspect>--rNNN.mp4)."""
    layout = resolve_layout()
    proj = layout.projects_dir / c["video"]
    if not proj.is_dir() and (layout.archive_dir / c["video"]).is_dir():
        proj = layout.archive_dir / c["video"]
    aspect = "9x16" if "9x16" in c.get("tags", []) else "16x9"
    found = sorted(proj.glob(f"exports/master/*--publish-master--{aspect}--r*.mp4"), key=lambda p: ("native" in p.name or "music" in p.name, p.name))
    return str(found[0]) if found else None


def poster(key):
    src = source_for(key)
    if not src:
        return None
    path, at = src
    cache = _cache_dir()
    out = cache / (hashlib.sha256(f"{key}|{path}|{os.path.getmtime(path)}|{at}".encode()).hexdigest()[:16] + ".jpg")
    if out.is_file():
        return out
    cache.mkdir(parents=True, exist_ok=True)
    if path.lower().endswith(VIDEO_EXT):
        if at is None:
            d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
            at = float(d or 2) * 0.7
        cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=640:-2", str(out)]
    else:
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", "scale=640:-2", str(out)]
    return out if subprocess.run(cmd).returncode == 0 and out.is_file() else None


def apply(d):
    """One click from the page. Returns (status code, body)."""
    pts = {p["pitch"]: p for p in json.loads(bank("pitches", "--json").stdout)}
    p = pts.get(d.get("pitch"))
    if not p:
        return 404, {"ok": False, "error": "no such pitch"}
    if d.get("verdict") not in ("approve", "pass", "note"):
        return 400, {"ok": False, "error": "verdict must be approve, pass or note"}
    if d.get("rev") and d["rev"] != rev(p):
        return 409, {"ok": False, "error": "this pitch changed since the page loaded; reload"}
    if p["status"] != "pitched" and d["verdict"] != "note":
        return 409, {"ok": False, "error": f"already {p['status']}"}
    note = (d.get("note") or "").strip()
    said = note or {"approve": "Approve", "pass": "Pass"}.get(d["verdict"], "")
    if not said:
        return 400, {"ok": False, "error": "a note needs text"}
    out = {"ok": True}
    with LOCK:
        try:
            bank("decide", p["pitch"], "--verdict", d["verdict"], "--sid-said", said, "--rev", rev(p))
            if d["verdict"] == "approve" and p.get("kind") == "audit":
                args = ["template", "--name", p["name"], "--use-for", p["reuse"], "--from", ",".join(p["from_items"]),
                        "--from-pitch", p["pitch"], "--sid-said", said]
                for k in ("form", "style"):
                    if p.get(k):
                        args += [f"--{k}", p[k]]
                if p.get("props"):
                    args += ["--props", ",".join(p["props"]) if isinstance(p["props"], list) else p["props"]]
                out["template"] = bank(*args).stdout.split()[0]
            bank("catalog")
        except RuntimeError as e:
            return 500, {"ok": False, "error": str(e)}
    return 200, out


def page_html():
    with tempfile.TemporaryDirectory() as tmp:
        return review_page.build(PAGE, Path(tmp) / "page.html").read_text(encoding="utf-8")


def serve(port):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def send(self, code, body, ctype="application/json"):
            raw = body if isinstance(body, bytes) else (json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if path == "/":
                return self.send(200, page_html(), "text/html; charset=utf-8")
            if path == "/data":
                return self.send(200, data())
            if path.startswith("/poster/"):
                f = poster(urllib.parse.unquote(path[8:]))
                return self.send(200, f.read_bytes(), "image/jpeg") if f else self.send_error(404)
            self.send_error(404)

        def do_POST(self):
            if self.path != "/decide":
                return self.send_error(404)
            try:
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                return self.send(400, {"ok": False, "error": "bad JSON"})
            self.send(*apply(d))

    print(f"Graphics library page: http://127.0.0.1:{port}/  (Ctrl-C to stop)")
    http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


def self_test():
    """Against a temporary bank: candidate approve makes G01, pass is recorded, stale rev and double decisions refused."""
    tmp = tempfile.mkdtemp(prefix="librarypage-selftest-")
    os.environ["GRAPHICS_BANK_DIR"] = os.path.join(tmp, "bank")
    os.environ["LIBRARY_POSTER_CACHE"] = os.path.join(tmp, "posters")
    checks = {}
    bank("add", "VID-2099-01-x", "p1", "--kind", "pop", "--beat", "a key term", "--source", "x")
    bank("add", "VID-2099-01-x", "p2", "--kind", "page", "--beat", "an end screen", "--source", "x")
    cj = os.path.join(tmp, "c.json")
    json.dump([dict(name="Sticky pop", idea="a sticky note with a doodle", reuse="a key term said on camera", from_items=["VID-2099-01-x/p1"], why_new="made 25 times"),
               dict(name="End screen", idea="watch next and subscribe", reuse="the last 20 seconds", from_items=["VID-2099-01-x/p2"], why_new="made once per video")], open(cj, "w"))
    bank("pitch", "library-audit", "--cut", "audit", "--kind", "audit", "--from-json", cj)
    d = data()
    checks["data_has_candidates"] = len(d["pitches"]) == 2 and all(p["rev"] and p["posters"] for p in d["pitches"])
    p1, p2 = d["pitches"]
    checks["stale_rev_refused"] = apply(dict(pitch="P001", verdict="approve", rev="nope"))[0] == 409
    checks["unknown_refused"] = apply(dict(pitch="P999", verdict="approve"))[0] == 404
    checks["empty_note_refused"] = apply(dict(pitch="P001", verdict="note", note=" "))[0] == 400
    code, body = apply(dict(pitch="P001", verdict="approve", note="yes, we use these all the time", rev=p1["rev"]))
    checks["approve_makes_template"] = code == 200 and body.get("template") == "G01"
    checks["double_decision_refused"] = apply(dict(pitch="P001", verdict="pass", rev=p1["rev"]))[0] == 409
    checks["pass_recorded"] = apply(dict(pitch="P002", verdict="pass", rev=p2["rev"]))[0] == 200
    d = data()
    st = {p["pitch"]: p for p in d["pitches"]}
    checks["statuses"] = st["P001"]["status"] == "built (G01)" and st["P002"]["status"] == "passed" and st["P002"]["decisions"][-1]["sid_said"] == "Pass"
    checks["sid_words_kept"] = d["templates"][0]["sid_said"] == "yes, we use these all the time" and d["templates"][0]["use_for"] == "a key term said on camera"
    checks["poster_missing_is_none"] = poster("tpl:G01") is None and poster("bogus") is None
    checks["page_builds"] = "/* @kit */" not in page_html() and not review_page.problems(PAGE.read_text(encoding="utf-8"))
    import shutil
    shutil.rmtree(tmp)
    passed = all(checks.values())
    print(json.dumps({"passed": passed, "checks": checks}))
    return 0 if passed else 1


def main():
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("serve"); s.add_argument("--port", type=int, default=8767)
    sp.add_parser("data")
    s = sp.add_parser("poster"); s.add_argument("key")
    a = ap.parse_args()
    if a.cmd == "serve":
        serve(a.port)
    elif a.cmd == "data":
        print(json.dumps(data(), indent=1, ensure_ascii=False))
    else:
        print(poster(a.key) or "no poster for " + a.key)


if __name__ == "__main__":
    main()
