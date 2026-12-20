#!/usr/bin/env python3
"""Script review page: read the script, select words, and a comment box appears right there.

    script_review.py serve PROJECT [--port 8768]           serve on 127.0.0.1:8768 and open the printed URL
    script_review.py serve PROJECT --phone                 also reachable from a phone on the same Wi-Fi

Local only (127.0.0.1) by default. With --phone it listens on the LAN address too, and every request must carry a
random key (in the printed link, then a cookie), so another device on the network cannot read or write notes; the key
changes each time the server starts. Nothing goes to the internet. The page shows the script (script.md, or the source
script_doc.py link remembered) beat by beat (visual notes quieter, spoken words as text) with every note highlighted
on the words it points at. Select words in a beat and a box pops up at the selection: type, press Enter, it is saved.
A click on a highlight opens that note. Notes go straight into <project>/reviews/script-notes.json through
script_notes.add_note. When an agent has proposed a change (`script_notes.py propose`), the note shows before -> after
with Yes / No buttons; only the creator clicks those, and the click is recorded as accept or decline (with any words
typed). Accepted changes are still applied explicitly with script_doc.py apply. The page refuses a note (409) when
the script changed since it loaded, so a note never lands on words that moved; reload and it re-anchors.
"""
from __future__ import annotations

import argparse
import hmac
import html
import http.server
import json
import secrets
import subprocess  # noqa: F401 - retained for test_migration patch compatibility
import sys
import threading
import urllib.parse
from pathlib import Path

from tools.review import review_page, review_server  # noqa: E402
from tools.review.scripts import script_doc as SD  # noqa: E402
from tools.review.scripts import script_notes as SN  # noqa: E402
from tools.shared.hashing import sha256_file  # noqa: E402
from tools.shared.io import atomic_write_json  # noqa: E402

ASSET = Path(__file__).resolve().parents[1] / "resources" / "script-review.html"
LOCK = threading.Lock()


def page_data(project: Path) -> dict:
    script = SD.script_path(project)
    raw = script.read_text(encoding="utf-8")
    warning = None
    try:
        doc = SD.parse(raw)
        sections = [dict(id=s["id"], heading=s["heading"], visuals=s["visuals"], spoken=s["spoken"]) for s in doc["sections"]]
    except SD.NoSpokenSections:
        doc = SD.parse(raw, require_spoken=False)
        sections = []
        warning = f"No spoken lines found in {script.name} yet — add text under your script headings to start commenting."
    st = SD.lock_state(SD.project_paths(str(project)))
    notes = []
    for n in SN.load(str(project))["notes"]:
        prop = next((h for h in reversed(n["history"]) if h["event"] == "proposed"), None)
        reply = next((h for h in reversed(n["history"]) if h["event"] in ("answered", "done")), None)
        said = SN.note_text(n)
        notes.append(dict(id=n["id"], beat=n["anchor"]["beat"], quote=n["anchor"].get("quote", ""), creator_said=said, sid_said=said, kind=n["kind"],
                          status=n["status"], before=(prop or {}).get("before"), after=(prop or {}).get("after"),
                          reply=(reply or {}).get("text") or (reply or {}).get("how")))
    return dict(project=project.name, title=doc["title"] or project.name, status=st["status"], version=st.get("version"),
                script_sha256=sha256_file(script), kinds=SN.KINDS,
                sections=sections,
                notes=notes,
                warning=warning)


def cmd_serve(a) -> int:
    project = Path(a.project).resolve()
    script = SD.script_path(project)
    if not script.is_file():
        raise SystemExit(f"no {script.name} in {project}")

    key = secrets.token_urlsafe(18) if a.phone else None
    csrf_token = review_server.new_session_token()
    lan_host = review_server.lan_ip() if key else None
    extra_hosts = (lan_host,) if lan_host else ()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def allowed(self) -> bool:
            if not key:
                return True
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("k", [""])[0]
            c = next((x.split("=", 1)[1] for x in self.headers.get("Cookie", "").split("; ") if x.startswith("sr=")), "")
            return hmac.compare_digest(q, key) or hmac.compare_digest(c, key)

        def send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8") -> None:
            self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)

        def do_GET(self):
            err = review_server.check_host(self, extra_hosts=extra_hosts)
            if err:
                return self.send(err[0], err[1].encode())
            path = urllib.parse.urlparse(self.path).path
            if not self.allowed():
                return self.send(403, b"open the link printed by script_review.py (it carries the key)")
            if path == "/":
                page = ASSET.read_text(encoding="utf-8").replace(review_page.MARKER, review_page.KIT.read_text(encoding="utf-8").strip(), 1).replace("__TITLE__", html.escape(project.name))
                body = review_server.inject_csrf_meta(page, csrf_token).encode()
                self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body))); self.send_header("Cache-Control", "no-store")
                if key:
                    self.send_header("Set-Cookie", f"sr={key}; Path=/; HttpOnly; SameSite=Strict")
                self.end_headers(); self.wfile.write(body); return
            if path == "/data":
                try:
                    data = page_data(project)
                except (SystemExit, ValueError):
                    return self.send(403, b"forbidden script path")
                return self.send(200, json.dumps(data, ensure_ascii=False).encode(), "application/json")
            self.send(404, b"not found")

        def do_POST(self):
            path = urllib.parse.urlparse(self.path).path
            if not self.allowed():
                return self.send(403, b"no key")
            err = review_server.check_write_request(self, session_token=csrf_token, extra_hosts=extra_hosts)
            if err:
                return self.send(err[0], err[1].encode())
            body, body_err = review_server.read_json_body(self)
            if body_err:
                return self.send(body_err[0], body_err[1].encode())
            with LOCK:
                try:
                    cur_script = SD.script_path(project)
                except (SystemExit, ValueError):
                    return self.send(403, b"forbidden script path")
                got_sha = body.get("script_sha256")
                if not isinstance(got_sha, str) or not got_sha or got_sha != sha256_file(cur_script):
                    return self.send(409, b"the script changed since this page loaded; reload the page")
                d = SN.load(str(project))
                if path == "/note":
                    said, beat = str(body.get("said", "")).strip(), body.get("beat")
                    sections = {s["id"] for s in page_data(project)["sections"]}
                    if not said or beat not in sections or body.get("kind", "wording") not in SN.KINDS:
                        return self.send(400, b"a note needs words, a beat and a kind")
                    n = SN.add_note(d, str(project), beat, str(body.get("quote", ""))[:500], said, body.get("kind", "wording"),
                                    via=review_server.creator_via("script-review page", project))
                elif path == "/decide":
                    n = next((x for x in d["notes"] if x["id"] == body.get("id")), None)
                    if not n or n["status"] != "proposed" or body.get("decision") not in ("accept", "decline"):
                        return self.send(400, b"only a proposed note can be accepted or declined")
                    words = str(body.get("said", "")).strip() or ("yes" if body["decision"] == "accept" else "no")
                    n["status"] = "accepted" if body["decision"] == "accept" else "declined"
                    SN.event(n, n["status"], review_server.creator_actor(project), creator_said=words, sid_said=words,
                             via=review_server.creator_via("script-review page", project))
                else:
                    return self.send(404, b"not found")
                atomic_write_json(SN.ledger_path(str(project)), d, ensure_ascii=False)
            self.send(200, json.dumps(dict(id=n["id"], status=n["status"])).encode(), "application/json")

    server = http.server.ThreadingHTTPServer(("0.0.0.0" if key else "127.0.0.1", a.port), H)   # listening before the links print
    local_url = review_server.loopback_url(a.port, "/", f"k={key}" if key else "")
    print(f"{local_url}  ({project.name} script review, local)", flush=True)
    if key:
        phone_url = review_server.loopback_url(a.port, "/", f"k={key}", host=lan_host) if lan_host else None
        print(f"phone (same Wi-Fi): {phone_url}" if phone_url else "phone: no LAN address found", flush=True)
    server.serve_forever()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("serve"); p.add_argument("project"); p.add_argument("--port", type=int, default=8768)
    p.add_argument("--phone", action="store_true", help="also listen on the Wi-Fi address, behind a per-start key")
    a = ap.parse_args()
    return cmd_serve(a)


if __name__ == "__main__":
    sys.exit(main())
