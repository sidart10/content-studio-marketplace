#!/usr/bin/env python3
"""Video editor: watch one version of an editorial Short beat by beat, note a beat or a sound cue, see what changed.

    beat_review.py serve PROJECT vNN [--port 8768]    serve on 127.0.0.1:8768 and open the printed local URL
    beat_review.py artifact-build PROJECT vNN [--urls FILE]   the claude.ai home: the built page, small copies of the
                                                      cut (and the round before) to upload, and the cut's document
    beat_review.py pull-notes PROJECT vNN --notes FILE        move notes left on claude.ai into the notes ledger

Two homes, one page (like Crate). On claude.ai the page is the artifact "Video Editor" (references/beat-review-artifact.md
has its link and the publish and refresh steps): it reads one document per cut from the artifact database, plays an
uploaded 540x960 copy of the cut, and saves notes to the database, from where pull-notes records them.

The page (tools/review/resources/beat-review.html, on the review page kit) shows the review render beside its beats (b01…: time,
spoken words, "changed last round"), with tabs for Notes, Checks, Rounds and Sound. Its data comes from
tools.review.cuts.beat_review_data, which only reads. A note is saved through notes_ledger.add_note
into <project>/edit/notes-ledger.json with the beat's scene id (and the cue, for a sound note), so the fix can
re-render just that beat. Everything stays local: the server binds 127.0.0.1, serves this version's review render and
the round before it (for before/after), and sound files only from the sound library. It refuses a note (409) when the
render changed on disk after the page loaded. A version the ledger does not know yet is registered on start
(plan: scenes.json, render: the review mp4).
"""
from __future__ import annotations

import argparse
import http.server
import json
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

from tools.review import review_page, review_server as RS  # noqa: E402
from tools.review.cuts import beat_review_data as BD  # noqa: E402
from tools.review.cuts import notes_ledger as NL  # noqa: E402

ASSET = Path(__file__).resolve().parents[1] / "resources" / "beat-review.html"
LOCK = threading.Lock()
SOUNDS: Path | None = None
STATE: Path | None = None
AUDIO = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".ogg": "audio/ogg"}


def _sounds_dir() -> Path | None:
    if SOUNDS is not None:
        return SOUNDS
    root = BD._workspace_root()
    for cand in (root / "banks/sound-library", root / "workspace/4-Resources/sound-library", root / "4-Resources/sound-library"):
        if cand.is_dir():
            return cand
    return None


def _sound_catalog() -> Path | None:
    root = BD._workspace_root()
    for cand in (root / "banks/sound-bank/catalog.json", root / "workspace/4-Resources/sound-bank/catalog.json", root / "4-Resources/sound-bank/catalog.json"):
        if cand.is_file():
            return cand
    return None


def _state_dir(project: Path | None = None) -> Path:
    if STATE is not None:
        return STATE
    return BD._workspace_root(project) / ".state/beat-review"


def page_html(title: str, csrf_token: str | None = None) -> str:
    html = ASSET.read_text(encoding="utf-8").replace(review_page.MARKER, review_page.KIT.read_text(encoding="utf-8").strip(), 1)
    html = html.replace("__TITLE__", title)
    return RS.inject_csrf_meta(html, csrf_token)


def sound_file(sound: str) -> Path | None:
    """A cue's file: sfx/<kind>/<name>.<ext>, inside the sound library only."""
    sounds_root = _sounds_dir()
    if sounds_root is None or not sound:
        return None
    sfx_root = (sounds_root / "sfx").resolve()
    try:
        base = RS.resolve_contained(sfx_root, sound)
    except ValueError:
        return None
    if base == sfx_root:
        return None
    for ext in AUDIO:
        cand = base.with_name(base.name + ext)
        try:
            resolved = RS.resolve_contained(sfx_root, cand)
        except ValueError:
            continue
        if resolved.is_file():
            return resolved
    return None


def alternatives(sound: str) -> list[dict]:
    """Other sounds of the same kind (the cue's folder), cleared ones first, for auditioning. Reads only."""
    sounds_root = _sounds_dir()
    if sounds_root is None or not sound:
        return []
    sfx_root = (sounds_root / "sfx").resolve()
    try:
        base = RS.resolve_contained(sfx_root, sound)
        folder = RS.resolve_contained(sfx_root, base.parent)
    except ValueError:
        return []
    if folder == sfx_root or not folder.is_dir():
        return []
    rights = {}
    cat = _sound_catalog()
    if cat and cat.is_file():
        try:
            raw = json.loads(cat.read_text(encoding="utf-8"))
            rows = raw.values() if isinstance(raw, dict) and "sounds" not in raw else (raw.get("sounds", raw) if isinstance(raw, dict) else raw)
            rows = rows.values() if isinstance(rows, dict) else rows
            rights = {Path(r["file"]).stem: r.get("rights") for r in rows if isinstance(r, dict) and r.get("file")}
        except (ValueError, KeyError, TypeError, AttributeError):
            rights = {}
    out = []
    for f in sorted(folder.iterdir()):
        if f.suffix.lower() not in AUDIO:
            continue
        try:
            resolved = RS.resolve_contained(sfx_root, f)
        except ValueError:
            continue
        if resolved.is_file():
            out.append(dict(sound=f"{folder.name}/{f.stem}", name=f.stem, rights=rights.get(f.stem) or "unknown"))
    out.sort(key=lambda r: (r["rights"] != "cleared", r["name"]))
    return out[:60]


def ensure_registered(project: Path, v: str, render: Path | None) -> None:
    d = NL.load(str(project))
    if v in d["versions"] or not render:
        return
    proj = Path(project).resolve()
    try:
        safe_render = RS.resolve_contained(proj, render)
    except ValueError:
        return
    if not safe_render.is_file():
        return
    root = BD._workspace_root(proj)

    def rel(p: Path) -> str:
        if proj in p.parents:
            return str(p.relative_to(proj))
        if root in p.parents:
            return str(p.relative_to(root))
        return str(p)

    d["versions"][v] = dict(plan=rel(BD.sources(proj)["scenes"]), render=rel(safe_render))
    NL.save(str(proj), d)


def doc_id(project: Path, v: str) -> str:
    return f"{project.name}--{v}"


def proxy(src: Path, out: Path) -> Path:
    """A small copy for the artifact (its files cap at 15 MB): 540 wide, a keyframe every second so seeking is quick."""
    if out.is_file() and out.stat().st_mtime >= src.stat().st_mtime:
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", "scale=540:-2", "-c:v", "libx264", "-crf", "27",
                        "-preset", "slow", "-g", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(out)],
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"ffmpeg failed making {out.name}: {r.stderr[-600:]}")
    if out.stat().st_size > 15 * 1024 * 1024:
        # Long cuts (a 3-4 minute documentary Short, 2026-11-17) overshoot at crf 27: re-encode at a bitrate sized to
        # the cut's length so the copy lands near 14 MB.
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                                   capture_output=True, text=True).stdout.strip() or 0)
        if dur > 0:
            vk = max(200, int(14 * 1024 * 8 / dur) - 96 - 16)
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", "scale=540:-2", "-c:v", "libx264",
                                "-b:v", f"{vk}k", "-maxrate", f"{int(vk * 1.3)}k", "-bufsize", f"{vk * 2}k", "-preset", "slow",
                                "-g", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(out)],
                               capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f"ffmpeg failed making {out.name}: {r.stderr[-600:]}")
    if out.stat().st_size > 15 * 1024 * 1024:
        raise SystemExit(f"{out.name} is {out.stat().st_size >> 20} MB, over the artifact's 15 MB file cap: lower the size or quality in proxy()")
    return out


def cmd_artifact_build(a) -> int:
    project = Path(a.project).resolve()
    v = f"v{BD.vnum(a.v):02d}"
    data = BD.data(project, v)
    render = BD.find_render(project, v) or BD.find_render(project, v, allow_unversioned=True)
    if not render:
        raise SystemExit(f"{v}: no review render to show")
    state = _state_dir(project)
    out = state / doc_id(project, v)
    files = {"video": proxy(render, out / f"{doc_id(project, v)}.mp4")}
    if data.get("prev_version"):
        files["prev"] = proxy(BD.find_render(project, data["prev_version"]), out / f"{project.name}--{data['prev_version']}.mp4")
    sounds = {}
    for c in data["cues"]:  # the asset store takes no .mp3: each cue sound goes up as a small .webm
        f = sound_file(c["sound"])
        if f and c["sound"] not in sounds:
            w = state / "sounds" / (c["sound"].replace("/", "--") + ".webm")
            if not w.is_file():
                w.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-vn", "-c:a", "libopus", "-b:a", "96k", str(w)], check=True)
            sounds[c["sound"]] = w
    urls = json.loads(Path(a.urls).read_text(encoding="utf-8")) if a.urls else {}
    doc = {k: x for k, x in data.items() if k not in ("render_stamp", "registered")}
    doc.update({k: x for k, x in dict(title=a.title, order=a.order).items() if x is not None})
    doc.update(updated=time.strftime("%Y-%m-%d %H:%M"), video_url=urls.get(files["video"].name),
               prev_video_url=urls.get(files["prev"].name) if "prev" in files else None,
               sound_urls={s: urls[w.name] for s, w in sounds.items() if w.name in urls})
    (out / "doc.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    page = BD._workspace_root(project) / ".state/review-pages/beat-review.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    src = ASSET.read_text(encoding="utf-8").replace("<title>Video editor · __TITLE__</title>", "<title>Video Editor</title>").replace("__TITLE__", "")
    tmp = out / "page-src.html"
    tmp.write_text(src, encoding="utf-8")
    review_page.build(tmp, page)
    tmp.unlink()
    need = [str(f) for f in list(files.values()) + list(sounds.values()) if f.name not in urls]
    print(json.dumps(dict(page=str(page), doc_id=doc_id(project, v), doc=str(out / "doc.json"), doc_kb=(out / "doc.json").stat().st_size >> 10,
                          upload=need, sizes_mb={f.name: round(f.stat().st_size / 1e6, 1) for f in files.values()}), indent=1))
    return 0


def cmd_pull_notes(a) -> int:
    """Record the notes left on claude.ai. FILE is a JSON list of the "notes" documents ({id, data} or flat rows
    with their document id as "doc"); a note already recorded (same document id) is skipped. Prints the document ids
    now in the ledger, to delete from the artifact database."""
    project = Path(a.project).resolve()
    v = f"v{BD.vnum(a.v):02d}"
    rows = json.loads(Path(a.notes).read_text(encoding="utf-8"))
    rows = rows.get("docs", rows.get("documents", rows)) if isinstance(rows, dict) else rows
    led = NL.load(str(project))
    if v not in led["versions"]:
        ensure_registered(project, v, BD.find_render(project, v) or BD.find_render(project, v, allow_unversioned=True))
        led = NL.load(str(project))
    have = {n.get("artifact_doc") for n in led["notes"]}
    done, added = [], []
    via = RS.creator_via("beat-review artifact", project)
    for r in rows:
        d = r.get("data", r)
        did = r.get("id") or r.get("doc_id") or r.get("doc")
        if d.get("review") != doc_id(project, v):
            continue
        if did not in have:
            n = NL.add_note(led, v, NL.fmt(float(d["t"])), str(d["said"]), d.get("kind", "picture"), via=via,
                            beat=d.get("beat"), cue=d.get("cue"))
            n["artifact_doc"] = did
            added.append(n["id"])
        done.append(did)
    NL.save(str(project), led)
    print(json.dumps(dict(added=added, recorded_docs=done), indent=1))
    return 0


def cmd_serve(a) -> int:
    """Serve one or more cuts. The first is PROJECT vNN; --also PROJECT:vNN adds more, shown in the page's picker.
    Every endpoint takes ?cut=<project>--vNN (default: the first)."""
    cuts = {}
    for proj, ver in [(a.project, a.v)] + [tuple(x.rsplit(":", 1)) for x in (getattr(a, "also", None) or [])]:
        project = Path(proj).resolve()
        v = f"v{BD.vnum(ver):02d}"
        render = BD.find_render(project, v) or BD.find_render(project, v, allow_unversioned=True)
        if render is not None:
            try:
                render = RS.resolve_contained(project, render)
            except ValueError:
                render = None
        ensure_registered(project, v, render)
        first = BD.data(project, v)
        prev = BD.find_render(project, first["prev_version"]) if first.get("prev_version") else None
        if prev is not None:
            try:
                prev = RS.resolve_contained(project, prev)
            except ValueError:
                prev = None
        cuts[doc_id(project, v)] = dict(project=project, v=v, render=render, prev=prev)
    default = next(iter(cuts))
    csrf_token = RS.new_session_token()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def cut(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return cuts.get(q.get("cut", [default])[0]) or cuts[default]

        def do_GET(self):
            err = RS.check_host(self)
            if err:
                return RS.send_bytes(self, err[0], err[1].encode())
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            c = self.cut()
            if u.path == "/":
                return RS.send_bytes(self, 200, page_html(f"{c['project'].name} · {c['v']}", csrf_token=csrf_token).encode(), "text/html; charset=utf-8")
            if u.path == "/cuts":
                return RS.send_bytes(self, 200, json.dumps([dict(id=k, project=x["project"].name, version=x["v"]) for k, x in cuts.items()]).encode(), "application/json")
            if u.path == "/data":
                return RS.send_bytes(self, 200, json.dumps(BD.data(c["project"], c["v"]), ensure_ascii=False).encode(), "application/json")
            if u.path == "/video" and c["render"]:
                try:
                    safe_render = RS.resolve_contained(c["project"], c["render"])
                except ValueError:
                    return RS.send_bytes(self, 403, b"forbidden render path")
                if safe_render.is_file():
                    return RS.send_file(self, safe_render)
                return RS.send_bytes(self, 404, b"not found")
            if u.path == "/video-prev" and c["prev"]:
                try:
                    safe_prev = RS.resolve_contained(c["project"], c["prev"])
                except ValueError:
                    return RS.send_bytes(self, 403, b"forbidden render path")
                if safe_prev.is_file():
                    return RS.send_file(self, safe_prev)
                return RS.send_bytes(self, 404, b"not found")
            if u.path == "/sound":
                f = sound_file(q.get("s", [""])[0])
                return RS.send_file(self, f, AUDIO[f.suffix.lower()]) if f else RS.send_bytes(self, 404, b"no such sound")
            if u.path == "/alternatives":
                return RS.send_bytes(self, 200, json.dumps(alternatives(q.get("s", [""])[0])).encode(), "application/json")
            RS.send_bytes(self, 404, b"not found")

        def do_POST(self):
            err = RS.check_write_request(self, session_token=csrf_token)
            if err:
                return RS.send_bytes(self, err[0], err[1].encode())
            if urllib.parse.urlparse(self.path).path != "/note":
                return RS.send_bytes(self, 404, b"not found")
            c = self.cut()
            project, v, render = c["project"], c["v"], c["render"]
            body, body_err = RS.read_json_body(self)
            if body_err:
                return RS.send_bytes(self, body_err[0], body_err[1].encode())
            said, kind = str(body.get("said", "")).strip(), body.get("kind", "picture")
            if not said or kind not in BD.KINDS or not isinstance(body.get("t"), (int, float)):
                return RS.send_bytes(self, 400, b"a note needs words, a kind and a time")
            if render:
                current_stamp = RS.stamp(render)
                got_stamp = body.get("render_stamp")
                if not current_stamp or not isinstance(got_stamp, str) or not got_stamp or current_stamp != got_stamp:
                    return RS.send_bytes(self, 409, b"the render changed on disk since this page loaded; reload the page")
            with LOCK:
                led = NL.load(str(project))
                if v not in led["versions"]:
                    return RS.send_bytes(self, 409, f"{v} is not in the notes ledger and has no review render to register".encode())
                t_end = body.get("t_end")
                n = NL.add_note(led, v, NL.fmt(float(body["t"])), said, kind,
                                NL.fmt(float(t_end)) if isinstance(t_end, (int, float)) and t_end > body["t"] + 0.05 else None,
                                via=RS.creator_via("beat-review", project), beat=body.get("beat") or None, cue=body.get("cue") or None)
                NL.save(str(project), led)
            RS.send_bytes(self, 200, json.dumps(dict(id=n["id"], at=n["at"], beat=n.get("beat"))).encode(), "application/json")

    for k, x in cuts.items():
        url = RS.loopback_url(a.port, "/", f"cut={urllib.parse.quote(k)}")
        print(f"{url}  ({x['project'].name} {x['v']}, render: {x['render'].name if x['render'] else 'none found'})", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("serve"); p.add_argument("project"); p.add_argument("v"); p.add_argument("--port", type=int, default=8768)
    p.add_argument("--also", action="append", metavar="PROJECT:vNN", help="another cut for the page's picker (repeatable)")
    p = sub.add_parser("artifact-build"); p.add_argument("project"); p.add_argument("v"); p.add_argument("--urls")
    p.add_argument("--title", help="name shown in the cut picker, e.g. a series slot"); p.add_argument("--order", type=int, help="picker position (series order); cuts without one come after, newest first")
    p = sub.add_parser("pull-notes"); p.add_argument("project"); p.add_argument("v"); p.add_argument("--notes", required=True)
    a = ap.parse_args()
    return {"serve": cmd_serve, "artifact-build": cmd_artifact_build, "pull-notes": cmd_pull_notes}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
