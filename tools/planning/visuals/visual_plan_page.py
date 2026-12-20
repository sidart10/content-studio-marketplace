#!/usr/bin/env python3
"""A review page of a video's visual plan, on the review page kit.

Reads the manifest's `scenes` (one per beat: purpose, visual_type, on_screen, sources, script_span) and the project's
visual-plan.md (its title, description and `next: {do, why}` frontmatter, "The idea", the devices table, "What has to happen before production" and
"Open questions"), and writes a page source with `/* @kit */`. Build and publish it as the kit README says:

    python3 -m tools.planning.visuals.visual_plan_page <VID project> --out <source.html>
    python3 -m tools.review.review_page check <source.html>
    python3 -m tools.review.review_page build <source.html> --out .state/review-pages/<VID>-visual-plan.html
"""
from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402

reexec_in_workspace_venv("yaml")
import yaml  # noqa: E402

ACTS = {"a1": "Act 1 · You ask", "a2": "Act 2 · It gets context", "a3": "Act 3 · The first big unlock",
        "a4": "Act 4 · Claude Code", "a5": "Act 5 · OpenClaw", "a6": "Act 6 · Its own computer"}


def inline(text: str) -> str:
    t = html.escape(text)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"`([^`]+)`", r"<span class=\"code\">\1</span>", t)


def section(md: str, title: str) -> str:
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", md, flags=re.M | re.S)
    return m.group(1).strip() if m else ""


def blocks(text: str) -> str:
    """Paragraphs, bullet lists and numbered lists; continuation lines join their item."""
    out, items, kind = [], [], None

    def flush():
        nonlocal items, kind
        if items:
            tag = "ol" if kind == "ol" else "ul"
            out.append(f"<{tag} class=\"plan-list\">" + "".join(f"<li>{inline(i)}</li>" for i in items) + f"</{tag}>")
        items, kind = [], None

    para = []
    for line in text.splitlines() + [""]:
        s = line.strip()
        m = re.match(r"^(?:- |\d+\. )(.*)$", s)
        if m:
            if para:
                out.append(f"<p>{inline(' '.join(para))}</p>")
                para = []
            k = "ol" if re.match(r"^\d+\. ", s) else "ul"
            if kind and k != kind:
                flush()
            kind = k
            items.append(m.group(1))
        elif s and items and line.startswith("   "):
            items[-1] += " " + s
        elif s and not s.startswith("|"):
            flush()
            para.append(s)
        else:
            flush()
            if para:
                out.append(f"<p>{inline(' '.join(para))}</p>")
                para = []
    flush()
    return "\n".join(out)


def devices(md: str) -> list:
    rows = []
    for line in section(md, "The devices").splitlines():
        m = re.match(r"^\| `([A-Z-]+)` \((\d+) beats\) \| (.*?) \| (.*?) \| (.*?) \|$", line)
        if m:
            rows.append(m.groups())
    return rows


def page(project: Path) -> str:
    man = yaml.safe_load((project / "content-manifest.yaml").read_text())
    md = (project / "visual-plan.md").read_text()
    fm = re.search(r"^---\n(.*?)\n---", md, flags=re.S)
    meta = yaml.safe_load(fm.group(1)) if fm else {}
    scenes = man.get("scenes") or []
    title = man.get("working_title") or project.name
    devs = devices(md)
    dev_html = "".join(
        f"<div class=\"dev\"><div class=\"dev-head\"><span class=\"tag accent\">{html.escape(c)}</span>"
        f"<span class=\"meta num\">{n} beats</span></div><b>{inline(w)}</b><p class=\"meta\">{inline(who)}</p>"
        f"<p class=\"meta\">{inline(st)}</p></div>" for c, n, w, who, st in devs)
    acts, beat_html = [], []
    for s in scenes:
        act = s["id"][:2] if s["id"][:2] in ACTS else "cr"
        if act not in acts:
            acts.append(act)
        first = re.split(r"(?<=[.?!:])\s", s.get("script_span", ""), maxsplit=1)[0]
        tags = "".join(f"<span class=\"tag\">{html.escape(d.strip())}</span>" for d in s.get("visual_type", "").split("+"))
        q = s.get("purpose", "")
        talk = q == "Sid on camera"
        beat_html.append(
            f"<article class=\"item beat{' talk' if talk else ''}\" data-act=\"{act}\">"
            f"<div class=\"beat-head\"><span class=\"caps\">{html.escape(s['id'])}</span><div class=\"tags\">{tags}</div></div>"
            f"<blockquote class=\"quote\">{html.escape(first)}</blockquote>"
            + ("" if talk else f"<p class=\"q\">{html.escape(q)}</p>")
            + f"<p class=\"sub\">{html.escape(s.get('on_screen', ''))}</p>"
            + (f"<p class=\"src\">{html.escape(s['sources'])}</p>" if s.get("sources") else "")
            + "</article>")
    buttons = "<button type=\"button\" aria-pressed=\"true\" data-act=\"all\">All " \
              f"<span class=\"count num\">{len(scenes)}</span></button>" + "".join(
        f"<button type=\"button\" aria-pressed=\"false\" data-act=\"{a}\">{html.escape(ACTS.get(a, 'Credits'))} "
        f"<span class=\"count num\">{sum(1 for s in scenes if (s['id'][:2] if s['id'][:2] in ACTS else 'cr') == a)}</span>"
        "</button>" for a in acts)
    before = blocks(section(md, "What has to happen before production"))
    questions = blocks(section(md, "Open questions"))
    idea = blocks(section(md, "The idea: one map, the whole video"))
    nxt = meta.get("next") or {}
    next_box = (f"<section class=\"signal\"><span class=\"caps\">Next</span><b>{inline(str(nxt.get('do', '')))}</b>"
                f"<span class=\"meta\">{inline(str(nxt.get('why', '')))}</span></section>") if nxt else ""
    return f"""<title>{html.escape(title)} visual plan</title>
<meta name="claude:viewport-fit-sides" content="cover">
<style>
/* @kit */
/* Layout: a reading header, the idea, the devices as a grid, then the beats filtered by act. Kit tokens only. */
.plan p {{ margin: 0 }}
.plan-list {{ margin: 0; padding-left: 20px; display: grid; gap: 8px; color: var(--ink); line-height: 1.55; max-width: 72ch }}
.plan-list li::marker {{ color: var(--quiet) }}
.code {{ font-size: .92em; color: var(--quiet) }}
.devs {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 10px }}
.dev {{ border: 1px solid var(--line); padding: 12px; display: grid; gap: 6px; align-content: start; min-width: 0 }}
.dev-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px }}
.beats {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 10px }}
.beat {{ align-content: start }}
.beat .q {{ font: 700 var(--t-md)/1.3 var(--f-title); color: var(--ink) }}
.beat .src {{ font-size: var(--t-xs); color: var(--quiet); line-height: 1.45; border-top: 1px solid var(--line); padding-top: 8px }}
.beat.talk {{ background: transparent }}
.beat-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 6px 10px; align-items: center }}
.beat .quote {{ font-size: var(--t-base) }}
@media (max-width: 420px) {{ .beats, .devs {{ grid-template-columns: 1fr }} }}
</style>
<main class="page plan">
  <header class="kit-head">
    <span class="caps">{html.escape(project.name)} · visual plan · draft</span>
    <h1>{html.escape(title)}</h1>
    <p class="lede">{html.escape(meta.get('description', ''))}</p>
    <p class="meta">{len(scenes)} beats, each starting at an exact line of the locked script. Nothing here is approved yet.</p>
  </header>
  {next_box}
  <section class="stack"><h2>The idea</h2>{idea}</section>
  <section class="stack"><h2>The devices</h2><div class="devs">{dev_html}</div></section>
  <section class="stack"><h2>Beat by beat</h2>
    <div class="toolbar" role="toolbar" aria-label="Filter beats by act">{buttons}</div>
    <div class="beats" id="beats">{''.join(beat_html)}</div>
  </section>
  <section class="stack divider"><h2>Before production</h2>{before}</section>
  <section class="stack divider"><h2>Open questions</h2>{questions}</section>
</main>
<script>
(() => {{
  const btns = [...document.querySelectorAll('.toolbar button')];
  const beats = [...document.querySelectorAll('#beats .beat')];
  const show = (act) => {{
    btns.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.act === act)));
    beats.forEach(el => {{ el.hidden = !(act === 'all' || el.dataset.act === act); }});
    try {{ localStorage.setItem('vp-act', act); }} catch (e) {{}}
  }};
  btns.forEach(b => b.addEventListener('click', () => show(b.dataset.act)));
  let saved = 'all';
  try {{ saved = localStorage.getItem('vp-act') || 'all'; }} catch (e) {{}}
  if (btns.some(b => b.dataset.act === saved)) show(saved);
}})();
</script>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(Path(a.project)), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
