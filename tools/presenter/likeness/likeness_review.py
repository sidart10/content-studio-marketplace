#!/usr/bin/env python3
"""Blind likeness review for Sid's presenter images.

Usage:
  likeness_review.py add --method "<how it was made>" [--real] <image paths...>
  likeness_review.py serve [--port 8765] [--only-unlabeled]
  likeness_review.py summary
  likeness_review.py chat-verdict <image path or key> --label yes|close|no --sid-said "his exact words"
      record a verdict Sid gave in chat (never a guess on his behalf)

Ledger: workspace/4-Resources/thumbnail-studio/likeness/ledger.json
Images are referenced by absolute path + sha256; they are never copied into Git.
Real photos are mixed in blind as controls; the page never shows which items are real.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import repo_root

import argparse, hashlib, json, os, random, sys, datetime, http.server, urllib.parse, mimetypes, threading, fcntl
from pathlib import Path

LOCK = threading.Lock()

ROOT = str(repo_root())
# THUMB_STUDIO points at another studio root, as in studio_lib (eval fixtures); never set it in production
STUDIO = os.path.realpath(os.environ.get("THUMB_STUDIO") or os.path.join(ROOT, "workspace/4-Resources/thumbnail-studio"))
LEDGER = os.path.join(STUDIO, "likeness/ledger.json")

from tools.shared.hashing import sha256_file as sha  # noqa: E402


def load():
    if os.path.exists(LEDGER):
        return json.load(open(LEDGER))
    return {"schema": 1, "items": {}}

def save(d):
    """Atomic write under a file lock, shared with thumbnail_studio.py sync."""
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    with open(LEDGER + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        tmp = LEDGER + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, LEDGER)

def cmd_add(a):
    d = load(); n = 0
    for p in a.paths:
        p = os.path.abspath(os.path.expanduser(p))
        if not os.path.isfile(p):
            continue
        k = sha(p)[:16]
        if k in d["items"]:
            continue
        d["items"][k] = {"path": p, "kind": "real" if a.real else "generated", "method": a.method,
                         "added": datetime.date.today().isoformat(), "label": None, "flattering": None, "note": ""}
        n += 1
    save(d); print(f"added {n}; total {len(d['items'])}")

def cmd_summary(a):
    d = load(); from collections import Counter
    c = Counter((v["kind"], v["label"]) for v in d["items"].values())
    for k, v in sorted(c.items(), key=str): print(k, v)
    by = {}
    for v in d["items"].values():
        if v["kind"] == "generated" and v["label"]:
            by.setdefault(v["method"], Counter())[v["label"]] += 1
    for m, c in by.items(): print(m, dict(c))
    real_miss = [v["path"] for v in d["items"].values() if v["kind"] == "real" and v["label"] == "no"]
    if real_miss: print("WARNING real photos marked 'not me':", *real_miss, sep="\n  ")

PAGE = """<!doctype html><html><head><meta charset=utf-8><title>Does this look like Sid?</title><style>
body{margin:0;font-family:-apple-system,Inter,sans-serif;background:#F3EDE2;color:#191714}
header{position:sticky;top:0;background:#24211D;color:#F3EDE2;padding:14px 24px;z-index:2;display:flex;gap:20px;align-items:center}
header b{font-size:20px}#prog{margin-left:auto;font-weight:700}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px;padding:20px}
.c{background:#fff;border-radius:12px;overflow:hidden;border:3px solid transparent}
.c.yes{border-color:#2f7d32}.c.close{border-color:#d49a1c}.c.no{border-color:#b3261e;opacity:.55}
.c img{width:100%;height:300px;object-fit:cover;object-position:50% 25%;display:block;cursor:zoom-in}
.b{display:flex;gap:6px;padding:10px;flex-wrap:wrap}.b button{flex:1;padding:10px 6px;border:1px solid #ccc;border-radius:8px;background:#fafafa;font-weight:700;cursor:pointer;font-size:14px}
.b button.on{color:#fff}.b .y.on{background:#2f7d32}.b .cl.on{background:#d49a1c}.b .n.on{background:#b3261e}.b .f.on{background:#8D3925}
.c input{width:calc(100% - 20px);margin:0 10px 10px;padding:6px;border:1px solid #ddd;border-radius:6px}
#zoom{position:fixed;inset:0;background:rgba(0,0,0,.9);display:none;align-items:center;justify-content:center;z-index:5}#zoom img{max-width:95vw;max-height:95vh}
</style></head><body><header><b>Does this look like you?</b><span>Click Looks like me / Close / Not me. Star = flattering. Click a photo to zoom. Saves automatically.</span><span id=prog></span></header>
<div class=grid id=g></div><div id=zoom onclick="this.style.display='none'"><img id=zi></div>
<script>
const items=__ITEMS__;let done=0;
function upd(){document.getElementById('prog').textContent=items.filter(i=>i.label).length+' / '+items.length+' rated'}
function send(i){fetch('/label',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:i.id,label:i.label,flattering:i.flattering,note:i.note})});upd()}
const g=document.getElementById('g');
items.forEach(i=>{const c=document.createElement('div');c.className='c '+(i.label||'');
c.innerHTML=`<img loading=lazy src="/img/${i.id}"><div class=b><button class=y>Looks like me</button><button class=cl>Close</button><button class=n>Not me</button><button class=f>&#9733;</button></div><input placeholder="note (optional): what's off?" value="${i.note||''}">`;
const [y,cl,n,f]=c.querySelectorAll('button');const set=()=>{c.className='c '+(i.label||'');y.classList.toggle('on',i.label=='yes');cl.classList.toggle('on',i.label=='close');n.classList.toggle('on',i.label=='no');f.classList.toggle('on',!!i.flattering)};
y.onclick=()=>{i.label='yes';set();send(i)};cl.onclick=()=>{i.label='close';set();send(i)};n.onclick=()=>{i.label='no';set();send(i)};f.onclick=()=>{i.flattering=!i.flattering;set();send(i)};
c.querySelector('input').onchange=e=>{i.note=e.target.value;send(i)};c.querySelector('img').onclick=()=>{zi.src='/img/'+i.id;zoom.style.display='flex'};set();g.appendChild(c)});upd();
</script></body></html>"""

def cmd_serve(a):
    d = load()
    ids = [k for k, v in d["items"].items() if not (a.only_unlabeled and v["label"])]
    # a file that isn't on this Mac (e.g. only on the SSD backup) would show as a broken image; leave it out and say so
    missing = [k for k in ids if not os.path.exists(d["items"][k]["path"])]
    ids = [k for k in ids if k not in missing]
    random.Random(7).shuffle(ids)
    items = [{"id": k, "label": d["items"][k]["label"], "flattering": d["items"][k]["flattering"], "note": d["items"][k]["note"]} for k in ids]
    page = PAGE.replace("__ITEMS__", json.dumps(items)).encode()
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *x): pass
        def do_GET(self):
            if self.path == "/":
                self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(page); return
            if self.path.startswith("/img/"):
                k = self.path[5:]; it = load()["items"].get(k)
                if not it or not os.path.exists(it["path"]): self.send_error(404); return
                self.send_response(200); self.send_header("Content-Type", mimetypes.guess_type(it["path"])[0] or "image/jpeg")
                self.send_header("Cache-Control", "max-age=3600"); self.end_headers(); self.wfile.write(open(it["path"], "rb").read()); return
            self.send_error(404)
        def do_POST(self):
            if self.path != "/label": self.send_error(404); return
            b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            with LOCK:  # one rating at a time, so two quick clicks can't drop either
                d2 = load(); it = d2["items"].get(b["id"])
                if it:
                    it.update(label=b.get("label"), flattering=bool(b.get("flattering")), note=b.get("note") or "", labeled=datetime.datetime.now().isoformat(timespec="seconds"))
                    save(d2)
            self.send_response(204); self.end_headers()
    s = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), H)
    if missing:
        print(f"skipped {len(missing)} items whose files are not on this Mac (restore them, e.g. from the SSD, to rate them)", flush=True)
    print(f"review at http://127.0.0.1:{a.port}/  ({len(items)} items)", flush=True); s.serve_forever()

def cmd_chat_verdict(a):
    d = load(); items = d["items"]
    k = a.item if a.item in items else next((k for k, i in items.items() if i["path"] == os.path.abspath(os.path.expanduser(a.item))), None)
    if not k:
        sys.exit("not in the ledger; run add first")
    items[k].update(label=a.label, note=f'chat: "{a.sid_said}"' + (f" | earlier: {items[k]['note']}" if items[k].get("note") else ""),
                    labeled=datetime.datetime.now().isoformat(timespec="seconds"), source="chat")
    save(d); print(k, a.label)

ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
x = sp.add_parser("add"); x.add_argument("--method", required=True); x.add_argument("--real", action="store_true"); x.add_argument("paths", nargs="+"); x.set_defaults(f=cmd_add)
x = sp.add_parser("serve"); x.add_argument("--port", type=int, default=8765); x.add_argument("--only-unlabeled", action="store_true"); x.set_defaults(f=cmd_serve)
x = sp.add_parser("summary"); x.set_defaults(f=cmd_summary)
x = sp.add_parser("chat-verdict"); x.add_argument("item"); x.add_argument("--label", required=True, choices=["yes", "close", "no"]); x.add_argument("--sid-said", required=True); x.set_defaults(f=cmd_chat_verdict)
a = ap.parse_args(); a.f(a)
