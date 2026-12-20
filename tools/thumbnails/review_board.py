#!/usr/bin/env python3
"""Sid's thumbnail options board: every concept's latest render, side by side.

Usage:
  review_board.py serve VID [--port 8766]   open http://127.0.0.1:8766/
  review_board.py status VID                print options, checks and Sid's decisions

The board shows every version on this Mac (renders only on the SSD are listed, not shown) at full size, at phone size (168x94) and as a
YouTube feed card with its paired title, plus every check result. Sid clicks
Pick / Maybe / Revise / Reject and can leave a note; each click appends a
`decision` event to history.jsonl. Only Sid clicks these buttons. The agent
never records a decision for him; verdicts he gives in chat are recorded with
`--sid-said` on `thumbnail_studio.py final` instead.

The server reads history at every page load, so new renders appear on refresh.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import argparse
import html
import http.server
import json
import os
import sys
import urllib.parse

from tools.shared.workspace_layout import creator_profile  # noqa: E402
from tools.thumbnails import studio_lib as L  # noqa: E402

import yaml  # noqa: E402

import threading  # noqa: E402

LOCK = threading.Lock()
COLORS = {"pass": "#2e7d32", "warn": "#b26a00", "fail": "#c62828"}
DECISIONS = ["pick", "maybe", "revise", "reject"]


def options(video):
    """Every version of every concept whose render is on this Mac, newest first within a concept,
    so Sid can pick any version, not only the latest. Renders whose file is missing (e.g. only on
    the SSD backup) are left out and counted in missing_renders()."""
    decs = L.decisions(video)
    by_render = {}
    for ev in L.render_events(video):
        by_render[ev["render"]] = ev  # a reused path keeps its latest event
    out = []
    for render, ev in by_render.items():
        if not os.path.exists(os.path.join(L.STUDIO, render)):
            continue
        concept = ev["concept"]
        spec_path = os.path.join(L.STUDIO, ev["spec"]) if not os.path.isabs(ev["spec"]) else ev["spec"]
        spec = yaml.safe_load(open(spec_path)) if os.path.exists(spec_path) else {}
        chk_path = os.path.join(L.STUDIO, os.path.splitext(render)[0] + ".checks.json")
        checks = json.load(open(chk_path)) if os.path.exists(chk_path) else {"overall": "?", "results": []}
        versions = [e["render"] for e in L.events(video, "render") if e["concept"] == concept]
        out.append({"concept": concept, "render": render, "spec": spec, "checks": checks, "title": ev.get("title", ""),
                    "decision": decs.get(render), "versions": versions, "n": versions.index(render) + 1 if render in versions else 0})
    return sorted(out, key=lambda o: (o["spec"].get("slot") or "Z", o["concept"], -o["n"]))


def missing_renders(video):
    """Concepts whose latest render file is not on this Mac."""
    return sorted(c for c, ev in L.latest_renders(video).items() if not os.path.exists(os.path.join(L.STUDIO, ev["render"])))


def page(video):
    creator_label = str(creator_profile().get("name") or "Creator")
    opts = options(video)
    usable = {o["concept"] for o in opts if o["checks"]["overall"] != "fail"}
    gone = missing_renders(video)
    cards = []
    for o in opts:
        s, d = o["spec"], o["decision"]
        rows = "".join(f'<li style="color:{COLORS.get(r["status"], "#333")}"><b>{r["status"].upper()}</b> {html.escape(r["check"])}: '
                       f'{html.escape(r["message"])}</li>' for r in o["checks"]["results"])
        btns = "".join(f'<button class="{k}{" on" if d and d["decision"] == k else ""}" onclick="decide(this,\'{html.escape(o["render"])}\',\'{k}\')">{k.title()}</button>' for k in DECISIONS)
        older = " · ".join(f'<a href="/file/{html.escape(v)}" target=_blank>v{i + 1}</a>' for i, v in enumerate(o["versions"]))
        src = "/file/" + urllib.parse.quote(o["render"])
        title = html.escape(o["title"] or "(no title yet)")
        cards.append(f"""
<section>
  <h2>{html.escape(s.get('slot', '') or '')} {html.escape(o['concept'])} v{o['n']} <small>{html.escape(s.get('template', ''))}</small></h2>
  <p class=idea>{html.escape(s.get('idea', ''))}</p>
  <div class=row>
    <img class=big src="{src}">
    <div class=side>
      <div class=feed><img src="{src}" class=phone><div><b>{title}</b><br><span>{html.escape(creator_label)} · phone-size preview</span></div></div>
      <ul class=checks>{rows}</ul>
      <p class=overall style="color:{COLORS.get(o['checks']['overall'], '#333')}">Checks: {o['checks']['overall'].upper()}</p>
      <div class=btns>{btns}</div>
      <textarea placeholder="Note for this option (optional)" data-render="{html.escape(o['render'])}" onchange="saveNote(this)">{html.escape((d or {}).get('note', ''))}</textarea>
      <p class=saved></p>
      <p class=meta>Versions: {older}{' · Sid: <b>' + d['decision'] + '</b>' if d else ''}</p>
    </div>
  </div>
</section>""")
    warn = "" if len(usable) >= 3 else f'<p class=banner>Only {len(usable)} usable idea(s). Test &amp; Compare needs 3 different ideas.</p>'
    if gone:
        warn += f'<p class=banner>Not on this Mac (restore from the SSD to see them): {html.escape(", ".join(gone))}</p>'
    return f"""<!doctype html><html><head><meta charset=utf-8><title>Thumbnail options · {html.escape(video)}</title><style>
body{{font-family:-apple-system,Inter,sans-serif;background:#f4f2ee;margin:0;padding:24px 32px;color:#111}}
h1{{margin:0 0 4px}} .sub{{color:#666;margin:0 0 20px}} section{{background:#fff;border-radius:14px;padding:18px 22px;margin:0 0 22px;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
h2{{margin:0}} h2 small{{color:#888;font-weight:500;font-size:14px}} .idea{{color:#444;margin:4px 0 12px}}
.row{{display:flex;gap:22px;align-items:flex-start}} .big{{width:640px;height:360px;border-radius:10px}} .side{{flex:1;min-width:320px}}
.feed{{display:flex;gap:10px;align-items:center;margin-bottom:10px}} .phone{{width:168px;height:94px;border-radius:6px}} .feed span{{color:#777;font-size:12px}}
.checks{{padding-left:18px;margin:6px 0;font-size:13px;line-height:1.45}} .overall{{font-weight:700;margin:6px 0}}
.btns button{{font-size:15px;padding:8px 16px;margin:0 6px 8px 0;border-radius:8px;border:1px solid #ccc;background:#fff;cursor:pointer}}
.btns .pick.on{{background:#2e7d32;color:#fff}} .btns .maybe.on{{background:#f9a825}} .btns .revise.on{{background:#1565c0;color:#fff}} .btns .reject.on{{background:#c62828;color:#fff}}
textarea{{width:100%;height:54px;border-radius:8px;border:1px solid #ccc;padding:6px;font:inherit}} .meta{{color:#777;font-size:12px}}

.saved{{color:#2e7d32;font-size:12px;margin:2px 0}} .banner{{background:#fff3cd;padding:10px 14px;border-radius:8px}}
</style></head><body>
<h1>Thumbnail options</h1><p class=sub>{html.escape(video)} · {len(opts)} option(s). Click a button to record your call; add a note if you want a change.</p>
{warn}{''.join(cards) or '<p>No renders yet.</p>'}
<script>
async function decide(btn, render, decision) {{
  const note = btn.closest('.side').querySelector('textarea').value;
  const r = await fetch('/decide', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body: JSON.stringify({{render, decision, note}})}});
  if (r.ok) {{ btn.parentElement.querySelectorAll('button').forEach(b => b.classList.remove('on')); btn.classList.add('on'); }}
  else alert('Not saved: ' + await r.text());
  return r.ok;
}}
// a note typed after clicking a button is saved with that button's call
async function saveNote(ta) {{
  const on = ta.closest('.side').querySelector('.btns button.on');
  const msg = ta.closest('.side').querySelector('.saved');
  if (!on) {{ msg.textContent = 'Click Pick / Maybe / Revise / Reject to save this note.'; return; }}
  msg.textContent = (await decide(on, ta.dataset.render, on.classList[0])) ? 'Note saved.' : 'Note not saved.';
}}
</script></body></html>"""


def cmd_serve(a):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def do_GET(self):
            if self.path.startswith("/file/"):
                p = os.path.realpath(os.path.join(L.STUDIO, urllib.parse.unquote(self.path[6:])))
                if not p.startswith(os.path.realpath(L.STUDIO)) or not os.path.exists(p):
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.end_headers()
                self.wfile.write(open(p, "rb").read())
                return
            body = page(a.video).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path != "/decide":
                self.send_error(404)
                return
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            ev = L.render_event(a.video, d.get("render"))
            if d.get("decision") not in DECISIONS or not ev:
                self.send_error(400, "unknown render or decision")
                return
            png = os.path.join(L.STUDIO, ev["render"])
            if not os.path.exists(png) or L.sha(png) != ev["sha256"]:
                self.send_error(409, "this render changed on disk since it was made; re-render it")
                return
            with LOCK:
                L.log_event("decision", video=a.video, render=d["render"], sha256=ev["sha256"], decision=d["decision"],
                            note=d.get("note", ""), source=f"review-page ({creator_profile().get('name') or 'creator'})")
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

    print(f"http://127.0.0.1:{a.port}/")
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()


def cmd_status(a):
    opts = options(a.video)
    for o in opts:
        d = o["decision"]
        print(f"{o['spec'].get('slot', '-') or '-':2} {o['concept']:28} checks {o['checks']['overall']:5} "
              f"Sid: {(d or {}).get('decision', 'not reviewed'):12} {o['render']}")
        for r in o["checks"]["results"]:
            if r["status"] != "pass":
                print(f"      {r['status']}: {r['check']}: {r['message']}")
    usable = {o["concept"] for o in opts if o["checks"]["overall"] != "fail"}
    gone = missing_renders(a.video)
    if gone:
        print("not on this Mac (restore from the SSD):", ", ".join(gone))
    print(f"{len(usable)} usable idea(s)" + ("" if len(usable) >= 3 else "  << need 3 different ideas for Test & Compare"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    x = sp.add_parser("serve")
    x.add_argument("video")
    x.add_argument("--port", type=int, default=8766)
    x.set_defaults(f=cmd_serve)
    x = sp.add_parser("status")
    x.add_argument("video")
    x.set_defaults(f=cmd_status)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
