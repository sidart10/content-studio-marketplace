"""Reference picker page: a grid of numbered references (image or looping clip), each with Love / Maybe / No and a
note, saved to the artifact database so Claude reads Sid's picks (pages-show-real-save-state: "Saved" only after the
write returns, local backup, copy fallback). Built on the review page kit. Used whenever Sid picks from references
(Story looks, covers, cards) instead of naming numbers in chat.

    python3 -m tools.review.ref_picker build <refs.json> --out <page.html>
    # publish with capabilities {"db": {}, "user": {}}; read picks with ArtifactData list collection "picks"

refs.json: {"title", "lede", "set": "<id, keys the picks>", "refs": [{"n", "title", "by", "family", "what", "link",
"media": "<path relative to refs.json: .mp4/.gif/.jpg/.png>"}]}. Media is inlined as data URIs (keep the set under
~10 MB: loop clips at ~520 px wide, h264).
"""
from __future__ import annotations

import base64
import html
import json
import mimetypes
import sys
from pathlib import Path

from tools.review import review_page

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
/* @kit */
.grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(min(100%, 300px), 1fr)); gap:18px }
.ref { border:1px solid var(--line); border-radius:var(--r-card); background:var(--field); padding:12px; display:grid; gap:10px; align-content:start }
.ref.love { border-color:var(--accent) } .ref.no { opacity:.55 }
.media { width:100%; aspect-ratio:9/16; object-fit:contain; background:var(--ink); border-radius:8px }
.num { font:600 13px var(--f-mono); color:var(--quiet) }
.ref h3 { margin:0; font:600 16px/1.25 var(--f-title) }
.small { font-size:13px; color:var(--quiet); line-height:1.4 }
.row { display:flex; gap:8px; flex-wrap:wrap }
textarea { width:100%; min-height:56px; font:14px var(--f-body); border:1px solid var(--line); border-radius:var(--r-ctl); padding:8px 10px; background:var(--field); color:var(--ink) }
.state { font-size:12.5px; color:var(--quiet) } .state.ok { color:var(--accent) }
</style></head>
<body><main class="page">
<header class="kit-head"><div class="eyebrow">Pick references</div><h1>__TITLE__</h1><p class="lede">__LEDE__</p>
<p class="meta" id="tally"></p></header>
<section class="grid" id="grid"></section>
<section class="panel"><h2>Anything else</h2><textarea id="overall" placeholder="What you want overall, or what's missing"></textarea>
<div class="row"><span class="state" id="overall-state"></span></div>
<details><summary class="small">Copy everything (if saving fails)</summary><textarea id="dump" readonly></textarea></details></section>
</main>
<script>
const SET = __SET__, REFS = __REFS__, KEY = "refpicker:" + SET;
let picks = {}; try { picks = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) {}
let db = null; const timers = {};
const $ = s => document.querySelector(s);
function esc(t){ const d=document.createElement("div"); d.textContent=t||""; return d.innerHTML; }
function backup(){ try { localStorage.setItem(KEY, JSON.stringify(picks)); } catch (e) {} dump(); }
function dump(){
  const lines = REFS.filter(r => picks[r.n] && (picks[r.n].verdict || picks[r.n].note)).map(r => `${r.n} ${r.title}: ${picks[r.n].verdict || "-"}${picks[r.n].note ? " / " + picks[r.n].note : ""}`);
  if (picks.overall && picks.overall.note) lines.push("Overall: " + picks.overall.note);
  $("#dump").value = lines.join("\\n");
  const c = {love:0, maybe:0, no:0}; Object.values(picks).forEach(p => { if (c[p.verdict] !== undefined) c[p.verdict]++; });
  const saved = Object.values(picks).filter(p => p.saved).length, total = Object.values(picks).filter(p => p.verdict || p.note).length;
  $("#tally").textContent = `${c.love} love · ${c.maybe} maybe · ${c.no} no · ${saved} of ${total} saved` + (db ? "" : " (saving off: copy below)");
}
function setState(n, text, ok){ const el = document.getElementById("st-" + n); if (el) { el.textContent = text; el.className = "state" + (ok ? " ok" : ""); } }
async function save(n){
  const p = picks[n]; p.saved = false; backup();
  if (!db) { setState(n, "Not saved here: copy at the bottom", false); return; }
  setState(n, "Saving...", false);
  for (let i = 0; i < 3; i++) {
    try { await db.collection("picks").doc(SET + "--" + n).set({set: SET, n: String(n), verdict: p.verdict || "", note: p.note || "", updated_at: new Date().toISOString()});
          p.saved = true; backup(); setState(n, "Saved", true); return; }
    catch (e) { await new Promise(r => setTimeout(r, 800 * (i + 1))); }
  }
  setState(n, "Not saved: copy at the bottom", false);
}
function card(r){
  const p = picks[r.n] || {}; const isVid = /^data:video/.test(r.src);
  const media = isVid ? `<video class="media" src="${r.src}" autoplay muted loop playsinline></video>` : `<img class="media" src="${r.src}" alt="">`;
  const el = document.createElement("article"); el.className = "ref " + (p.verdict || ""); el.id = "ref-" + r.n;
  el.innerHTML = `${media}<div class="num">#${r.n} · ${esc(r.family)}</div><h3>${esc(r.title)}</h3>
    <div class="small">${esc(r.what)}</div><div class="small">by ${esc(r.by)}${r.link ? ` · <a href="${r.link}" target="_blank" rel="noopener">source</a>` : ""}</div>
    <div class="row">${["love","maybe","no"].map(v => `<button type="button" class="btn ${v==="love"?"good":v==="maybe"?"warn":"bad"}" aria-pressed="${p.verdict===v}" data-v="${v}">${v==="love"?"Love":v==="maybe"?"Maybe":"No"}</button>`).join("")}</div>
    <textarea placeholder="Notes: what you like, what to change">${esc(p.note)}</textarea><span class="state" id="st-${r.n}">${p.saved ? "Saved" : ""}</span>`;
  el.querySelectorAll("button").forEach(b => b.onclick = () => {
    picks[r.n] = picks[r.n] || {}; picks[r.n].verdict = picks[r.n].verdict === b.dataset.v ? "" : b.dataset.v;
    el.className = "ref " + picks[r.n].verdict; el.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x.dataset.v === picks[r.n].verdict))); save(r.n); });
  el.querySelector("textarea").oninput = e => { picks[r.n] = picks[r.n] || {}; picks[r.n].note = e.target.value; backup();
    clearTimeout(timers[r.n]); timers[r.n] = setTimeout(() => save(r.n), 900); };
  return el;
}
REFS.forEach(r => $("#grid").appendChild(card(r)));
$("#overall").value = (picks.overall && picks.overall.note) || "";
$("#overall").oninput = e => { picks.overall = {note: e.target.value}; backup(); clearTimeout(timers.o); timers.o = setTimeout(() => save("overall"), 900); };
dump();
(async () => {
  try { db = window.claude && window.claude.use ? await window.claude.use("db") : null; } catch (e) { db = null; }
  if (!db) { dump(); return; }
  try { const snap = await db.collection("picks").get();
        (snap.docs || snap).forEach(d => { const x = d.data ? d.data() : d; if (x.set !== SET) return;
          picks[x.n] = Object.assign(picks[x.n] || {}, {verdict: x.verdict, note: x.note, saved: true}); });
        document.querySelectorAll(".ref").forEach(el => el.remove()); REFS.forEach(r => $("#grid").appendChild(card(r)));
        $("#overall").value = (picks.overall && picks.overall.note) || ""; } catch (e) {}
  dump();
})();
</script></body></html>
"""


def data_uri(p: Path) -> str:
    mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


def build(spec_path: Path, out: Path) -> dict:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    refs = []
    for r in spec["refs"]:
        refs.append({k: r.get(k, "") for k in ("n", "title", "by", "family", "what", "link")} | {"src": data_uri(spec_path.parent / r["media"])})
    page = (PAGE.replace("__TITLE__", html.escape(spec["title"])).replace("__LEDE__", html.escape(spec.get("lede", "")))
            .replace("__SET__", json.dumps(spec["set"])).replace("__REFS__", json.dumps(refs)))
    src = out.with_suffix(".src.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    src.write_text(page, encoding="utf-8")
    review_page.build(src, out)
    src.unlink()
    return {"ok": True, "out": str(out), "refs": len(refs), "size_kb": out.stat().st_size // 1024}


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "build" and sys.argv[3] == "--out":
        print(json.dumps(build(Path(sys.argv[2]), Path(sys.argv[4]))))
    else:
        print(__doc__)
        sys.exit(1)
