#!/usr/bin/env python3
"""Cut player: watch one version of an edit with its timeline, mark a moment or a stretch, and leave a note.

    cut_player.py serve PROJECT vNN [--port 8767] [--render FILE]   serve on 127.0.0.1:8767 and open the printed URL
    cut_player.py data PROJECT vNN                                  print the timeline JSON the page draws
    cut_player.py doc-md PROJECT vNN                                markdown table of cut notes
    cut_player.py artifact PROJECT vNN --out FILE.html              the player as one self-contained page (timeline
                                                                    built in, video picked locally, notes copied back)

Everything stays local: the server binds 127.0.0.1 only and serves the project's own review render (with HTTP Range,
so seeking works) and nothing outside the project folder. Notes go straight into the project notes ledger
(<project>/edit/notes-ledger.json) through tools.review.cuts.notes_ledger.add_note. The page draws, under the video:
  Cut    the edit plan's segments (source clip and in/out), when an edit plan exists
  Words  the cut's word timings (edit/verification/cut-qa-vNN/words.json or edit/transcripts/cut/*vNN*words.json)
  Layers graphics and captions from the plan's layers/captions, when the plan has them
  Notes  every note in the ledger, earlier versions' notes mapped to this version through source time
A version not yet registered in the ledger is auto-registered on start from its edit plan and mix, or from any
discovered render MP4 (exports/review/*vNN*.mp4, exports/master/*.mp4, or --render). The server refuses a note (409)
when the render changed on disk after the page loaded. Pure stdlib.
"""
from __future__ import annotations

import argparse
import glob
import http.server
import json
import os
import sys
import threading
import urllib.parse
from pathlib import Path

from tools.review import review_page, review_server  # noqa: E402
from tools.review.cuts import notes_ledger as NL  # noqa: E402

ASSET = Path(__file__).resolve().parents[1] / "resources" / "cut-player.html"


def page_html(title: str, csrf_token: str | None = None) -> str:
    """The player page with the review page kit (tools/review/resources/kit.css) inlined at its /* @kit */ marker."""
    html = ASSET.read_text(encoding="utf-8").replace(review_page.MARKER, review_page.KIT.read_text(encoding="utf-8").strip(), 1)
    html = html.replace("__TITLE__", title)
    return review_server.inject_csrf_meta(html, csrf_token)


LOCK = threading.Lock()
KINDS = ["speech", "picture", "graphics", "audio", "grade", "other"]


def _contained(project: Path, candidate: str | Path | None) -> Path | None:
    if not candidate:
        return None
    try:
        return review_server.resolve_contained(project, candidate)
    except ValueError:
        return None


def find_render(project: Path, v: str, ledger: dict) -> Path | None:
    proj = Path(project).resolve()
    reg = (ledger["versions"].get(v) or {}).get("render")
    if reg:
        resolved = _contained(proj, reg)
        if resolved is None:
            return None
        if resolved.is_file():
            return resolved
    cands = [proj / f"edit/full/rough-cut-{v}.mp4"]
    cands += [Path(p) for p in sorted(glob.glob(str(proj / f"exports/review/*{v}*.mp4")))]
    cands += [Path(p) for p in sorted(glob.glob(str(proj / f"edit/full/*{v}*.mp4")))]
    cands += [Path(p) for p in sorted(glob.glob(str(proj / f"exports/master/*{v}*.mp4")))]
    cands += [Path(p) for p in sorted(glob.glob(str(proj / "exports/master/*.mp4")))]
    for c in cands:
        resolved = _contained(proj, c)
        if resolved is not None and resolved.is_file():
            return resolved
    return None


def ensure_registered(project: Path, v: str, render: Path | None) -> str | None:
    """Register vNN from conventional files or a discovered render MP4; return a message when it cannot be."""
    proj = Path(project).resolve()
    d = NL.load(str(proj))
    safe_render = _contained(proj, render) if render else None
    rel_render = str(safe_render.relative_to(proj)) if safe_render and safe_render.is_file() else None
    if v in d["versions"]:
        if rel_render and not d["versions"][v].get("render"):
            d["versions"][v]["render"] = rel_render
            NL.save(str(proj), d)
        return None
    plan = _contained(proj, f"edit/full/qa-plan-{v}.json")
    mix = _contained(proj, f"edit/full/qa-{v}-mix.wav")
    if plan and plan.is_file() and mix and mix.is_file():
        d["versions"][v] = {
            k: x
            for k, x in dict(
                plan=str(plan.relative_to(proj)),
                dialogue=str(mix.relative_to(proj)),
                render=rel_render,
            ).items()
            if x
        }
        NL.save(str(proj), d)
        return None
    if rel_render:
        entry = {"render": rel_render}
        if plan and plan.is_file():
            entry["plan"] = str(plan.relative_to(proj))
        if mix and mix.is_file():
            entry["dialogue"] = str(mix.relative_to(proj))
        d["versions"][v] = entry
        NL.save(str(proj), d)
        return None
    return (
        f"{v} is not registered in the notes ledger and no render MP4 was found "
        f"(exports/review/*{v}*.mp4, exports/master/*.mp4, or --render)."
    )


def load_words(project: Path, v: str) -> list[dict]:
    proj = Path(project).resolve()
    cands = [proj / f"edit/verification/cut-qa-{v}/words.json"] + [Path(p) for p in sorted(glob.glob(str(proj / f"edit/transcripts/cut/*{v}*words.json")))]
    path = next((r for c in cands if (r := _contained(proj, c)) is not None and r.is_file()), None)
    if not path:
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    out = []
    if isinstance(raw, dict) and "transcription" in raw:                # whisper.cpp -oj, one word per entry (-ml 1)
        for w in raw["transcription"]:
            text = w.get("text", "").strip()
            if text:
                out.append(dict(t0=w["offsets"]["from"] / 1000, t1=w["offsets"]["to"] / 1000, w=text))
    elif isinstance(raw, dict) and "lines" in raw:                       # narration timing map
        for line in raw["lines"]:
            ws = line.get("words", [])
            for i, w in enumerate(ws):
                t0 = line.get("start_s", 0) + w["t_s"]
                t1 = line.get("start_s", 0) + ws[i + 1]["t_s"] if i + 1 < len(ws) else line.get("end_s", t0 + 0.3)
                out.append(dict(t0=t0, t1=t1, w=w["w"]))
    return out


def layer_items(plan: dict) -> list[dict]:
    items = []
    for key in ("layers", "captions"):
        for x in plan.get(key) or []:
            if not isinstance(x, dict):
                continue
            t0 = next((x[k] for k in ("timeline_in_s", "start_s", "t0", "in_s", "start") if isinstance(x.get(k), (int, float))), None)
            t1 = next((x[k] for k in ("timeline_out_s", "end_s", "t1", "out_s", "end") if isinstance(x.get(k), (int, float))), None)
            if t0 is None:
                continue
            if t1 is None and isinstance(x.get("duration_s"), (int, float)):
                t1 = t0 + x["duration_s"]
            label = next((str(x[k]) for k in ("label", "text", "asset_id", "kind", "type", "id") if x.get(k)), key)
            items.append(dict(lane=key, t0=t0, t1=t1 if t1 is not None else t0 + 2, label=label[:80]))
    return items


def timeline(project: Path, v: str, render: Path | None) -> dict:
    proj = Path(project).resolve()
    d = NL.load(str(proj))
    V = d["versions"].get(v) or {}
    plan_path = _contained(proj, V["plan"]) if V.get("plan") else _contained(proj, f"edit/full/qa-plan-{v}.json")
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path is not None and plan_path.is_file() else {}
    segs = NL.segments(str(plan_path)) if plan_path is not None and plan.get("segments") else []
    notes = []
    for n in d["notes"]:
        said = NL.note_text(n)
        row = dict(id=n["id"], version=n["version"], at=n["at"], kind=n["kind"], creator_said=said, sid_said=said, status=n["status"],
                   t=n["t"], t_end=n.get("t_end"), mapped=False)
        if n["version"] != v and segs and n["version"] in d["versions"] and d["versions"][n["version"]].get("plan"):
            try:
                old_plan = _contained(proj, d["versions"][n["version"]]["plan"])
                if old_plan is None or not old_plan.is_file():
                    raise ValueError("plan_outside_root")
                old = NL.segments(str(old_plan))
                m = NL.from_source(NL.to_source(n["t"], old), segs)
                row.update(t=m[0] if m else None, removed=bool(m and m[1]), mapped=True)
                if n.get("t_end") and m:
                    e = NL.from_source(NL.to_source(n["t_end"], old), segs)
                    row["t_end"] = e[0] if e else None
            except (OSError, KeyError, ValueError):
                row.update(t=None, mapped=True)
        notes.append(row)
    duration = segs[-1]["t1"] if segs else None
    safe_render = _contained(proj, render) if render else None
    if safe_render is not None and not safe_render.is_file():
        safe_render = None
    return dict(project=proj.name, version=v, render=str(safe_render.relative_to(proj)) if safe_render else None,
                render_stamp=review_server.stamp(safe_render), duration=duration,
                segments=[dict(t0=s["t0"], t1=s["t1"], source=s["source"], a=s["a"], b=s["b"], id=s["id"]) for s in segs],
                words=load_words(proj, v), layers=layer_items(plan), notes=notes, kinds=KINDS,
                watches=[w for w in d["watches"] if w["version"] == v])


def cmd_data(a) -> int:
    project = Path(a.project).resolve()
    d = NL.load(str(project))
    print(json.dumps(timeline(project, a.v, find_render(project, a.v, d)), indent=1, ensure_ascii=False))
    return 0


def cmd_doc_md(a) -> int:
    project = Path(a.project).resolve()
    data = timeline(project, a.v, find_render(project, a.v, NL.load(str(project))))
    d = NL.load(str(project))
    by_id = {n["id"]: n for n in d["notes"]}
    lines = [f"# Cut notes · {project.name} {a.v}", "",
             f"Every note on this cut, from the cut player or chat; the notes ledger is the record. {len(data['notes'])} note(s).", "",
             "| Note | Version · time | Note | Kind | Status | Fix |", "| --- | --- | --- | --- | --- | --- |"]
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    for n in data["notes"]:
        full = by_id[n["id"]]
        span = full["at"] + (f"–{full['at_end']}" if full.get("at_end") else "")
        here = "" if n["version"] == a.v else (f" → {a.v} {NL.fmt(n['t'])}" if n.get("t") is not None else f" → not in {a.v}")
        fix = next((h.get("how") for h in reversed(full["history"]) if h.get("event") == "fixed"), "") or ""
        check = next((h for h in reversed(full["history"]) if h.get("event") in ("verify", "accept")), None)
        if check:
            fix += f" ({check.get('result', 'checked by look')} in {check.get('version')})"
        lines.append(f"| {n['id']} | {full['version']} {span}{here} | {esc(NL.note_text(full))} | {full['kind']} | {full['status']} | {esc(fix)} |")
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def cmd_artifact(a) -> int:
    """One self-contained HTML page: the player with this version's timeline and notes built in. No server, no video
    inside (artifacts cap at 16 MiB and can't read local disk): pick the cut on your device and it plays locally."""
    project = Path(a.project).resolve()
    d = NL.load(str(project))
    data = timeline(project, a.v, find_render(project, a.v, d))
    data["warning"] = None
    html = page_html(f"{project.name} · {a.v}")
    embed = "<script>window.__EMBED__ = " + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ";</script>\n<script>"
    html = html.replace("<script>", embed, 1)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(html, encoding="utf-8")
    print(f"wrote {a.out} ({len(html.encode()) // 1024} KiB): publish it as an artifact")
    return 0


def cmd_serve(a) -> int:
    project = Path(a.project).resolve()
    d = NL.load(str(project))
    if a.render:
        raw_render = Path(a.render)
        render = _contained(project, raw_render.resolve() if raw_render.is_absolute() else raw_render.resolve())
        if render is None and not raw_render.is_absolute():
            render = _contained(project, raw_render)
        if render is None:
            raise SystemExit("the render must be inside the project folder")
    else:
        render = find_render(project, a.v, d)
    warn = ensure_registered(project, a.v, render)
    csrf_token = review_server.new_session_token()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8") -> None:
            self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)

        def do_GET(self):
            err = review_server.check_host(self)
            if err:
                return self.send(err[0], err[1].encode())
            path = urllib.parse.urlparse(self.path).path
            if path == "/":
                html = page_html(f"{project.name} · {a.v}", csrf_token=csrf_token)
                return self.send(200, html.encode(), "text/html; charset=utf-8")
            if path == "/data":
                data = timeline(project, a.v, render)
                data["warning"] = ensure_registered(project, a.v, render) if warn else None
                return self.send(200, json.dumps(data, ensure_ascii=False).encode(), "application/json")
            if path == "/video" and render:
                return self.video()
            self.send(404, b"not found")

        def video(self):
            safe_render = _contained(project, render)
            if safe_render is None or not safe_render.is_file():
                return self.send(404, b"not found")
            review_server.send_file(self, safe_render)

        def do_POST(self):
            err = review_server.check_write_request(self, session_token=csrf_token)
            if err:
                return self.send(err[0], err[1].encode())
            if urllib.parse.urlparse(self.path).path != "/note":
                return self.send(404, b"not found")
            body, body_err = review_server.read_json_body(self)
            if body_err:
                return self.send(body_err[0], body_err[1].encode())
            said, kind = str(body.get("said", "")).strip(), body.get("kind", "speech")
            if not said or kind not in KINDS or not isinstance(body.get("t"), (int, float)):
                return self.send(400, b"a note needs words, a kind and a time")
            if render:
                current_stamp = review_server.stamp(render)
                got_stamp = body.get("render_stamp")
                if not current_stamp or not isinstance(got_stamp, str) or not got_stamp or current_stamp != got_stamp:
                    return self.send(409, b"the render changed on disk since this page loaded; reload the page")
            with LOCK:
                led = NL.load(str(project))
                if a.v not in led["versions"]:
                    return self.send(409, (ensure_registered(project, a.v, render) or "version not registered").encode())
                t_end = body.get("t_end")
                n = NL.add_note(led, a.v, NL.fmt(float(body["t"])), said, kind,
                                NL.fmt(float(t_end)) if isinstance(t_end, (int, float)) and t_end > body["t"] + 0.05 else None,
                                via=review_server.creator_via("cut-player", project))
                NL.save(str(project), led)
            self.send(200, json.dumps(dict(id=n["id"], at=n["at"], at_end=n.get("at_end"))).encode(), "application/json")

    if warn:
        print("note:", warn)
    print(f"{review_server.loopback_url(a.port)}  ({project.name} {a.v}, render: {render.relative_to(project) if render else 'none found'})", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("serve"); p.add_argument("project"); p.add_argument("v"); p.add_argument("--port", type=int, default=8767); p.add_argument("--render")
    for name in ("data", "doc-md"):
        p = sub.add_parser(name); p.add_argument("project"); p.add_argument("v")
    p = sub.add_parser("artifact"); p.add_argument("project"); p.add_argument("v"); p.add_argument("--out", required=True)
    a = ap.parse_args()
    return {"serve": cmd_serve, "data": cmd_data, "doc-md": cmd_doc_md, "artifact": cmd_artifact}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
