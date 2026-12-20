#!/usr/bin/env python3
"""Render a chart explainer spec (explainer.json) as a one-page explainer and/or a carousel, in the serious post look
Editorial explainer look (<brand>/DESIGN.md, "Posts and one-pagers"): calm, one accent, real charts, sources shown.
The words and numbers come only from the spec; colours only from a palette file in
studio-plugin/references/post-styles/explainer/ (gold = B, the default; mono = A; light = a white-page trial for the quadrant trend). Local Chrome, exact text, no cost.

  R=tools.writing.posts.render_explainer
  python3 -m $R <explainer.json> --out <dir> [--as onepager|carousel|both] [--palette gold|mono] [--pdf <name>]
  python3 -m $R --self-test

explainer.json:
  {"kick": "How AI agents actually work", "title": "Same model.\\nTwice the score.", "dek": "One line of context.",
   "modules": [<module>, ...],              # in order; the one-pager stacks them, the carousel gives each its own slide
   "takeaway": {"line": "The model sets the ceiling.", "accent": "The harness decides how much of it you get."},
   "sources": ["Princeton HAL", "LangChain"], "byline": "Creator Name", "keyword"?: "HARNESS", "where"?: "...",
   "alt"?: {"onepager": "...", "carousel": ["one per slide"]}}

  Every module has "type" and may have "label" (small caps line above it, used on the one-pager), "title" and "note"
  (the carousel slide's headline and its one line under the chart), "source" (shown under it) and "onepager": false or
  "carousel": false to keep it to one form.
    bars   {"rows": [{"name", "value", "display"?, "highlight"?}], "max"?, "unit"?}   horizontal bars, label above each
    line   {"points": [{"x", "y"}], "unit"?, "from_zero"?: true}                      one line, first and last labelled
    pairs  {"items": [{"who", "before", "after", "what"?}]}                            before -> after numbers, 1-3
    stat   {"value", "line"}                                                          one big number
    steps  {"items": [{"name", "note"?}], "highlight"?: index}                         a left-to-right system diagram, 2-4
  Drawn visuals (from the c2 prototype Sid liked, redrawn calm):
    orbit   {"center": "Sonnet 4.5", "items": [{"name", "note"?, "on"?, "parts": ["search", ...]}]}  the model with what surrounds it
    grid    {"before": 17, "after": 1, "before_label"?, "after_label"?}               N squares become M
    minis   {"items": [{"kind": "line2"|"bars2"|"grid", "title", "sub"?, ...}]}       a row of small charts (2-4)
    ceiling {"line"?, "before_label"?, "after_label"?, "before"?, "after"?}           concept: a ceiling and two bars under it
    row     {"items": [<module>, <module>], "widths"?: [0.4, 0.6]}                    side by side on the one-pager, stacked in a carousel
  "takeaway" may carry "visual": <module> (drawn beside the line on the one-pager, under it on the carousel close).
  A 2x2 scatter (the quadrant-chart posts: two real measures, a sourced value for each line):
    quadrant {"points": [{"label", "x", "y", "icon"?: "🩺", "image"?: "<logo or face file>", "highlight"?}],
              "x": {"min", "max", "cross", "scale"?: "linear"|"log", "ticks"?: [v | [v, "label"]], "low"?: "← less",
                    "high"?: "more →", "cross_label"?: "median of 785 jobs: 0.14"},
              "y": {... same, "low": "↓ Lower pay", "high": "↑ Higher pay"},
              "corners"?: {"tl", "tr", "bl", "br"}, "wash"?: "right"|"left", "height"?, "sizes"?: {"label", "icon", ...},
              "labels"?: "under", "axis_weight"?: 500, "label_weight"?: 400, "icons"?: "mono"|"split"}
      Build quadrant specs from a researched items.csv with tools.writing.posts.quadrant_build (make-quadrant-chart skill).
      "labels": "under" (the quadrant posts' rule since 2026-11-30): every label centred directly under its own icon, never
      moved and nothing nudged; choose the items so the blocks have air (drop an item rather than move a label). Place by
      rank (percentiles, cross 50, a domain symmetric about 50) so the four quadrants are equal.
      The icon is the mark (Apple Color Emoji, rendered by headless Chrome on macOS; Noto Color Emoji elsewhere) with a
      small label under it, else beside or above (no leader lines); without icons the marks are dots. Faint dot grid,
      thin axes with arrowheads crossing at a stated value (a median, never the page middle), small arrow labels at the
      axis ends, tiny corner captions outside the plot, a soft accent wash toward "wash". Icons that would sit on top
      of each other are nudged apart a few px (render.json "nudged" lists them). The fit check fails a label with no
      free spot, overlapping words or icons, a word over an icon, or chart text under the floor (15px at 1080 wide,
      21px on a ~2048 page).
  A measured leaderboard (ranked rows with one big number each, Paweł Huryn's "subscription vs API" post):
    leaderboard {"rows": [{"name", "value", "display"?, "chip"?: "$20/mo", "note"?, "image"?: "<logo file>", "low"?, "high"?,
                           "highlight"?}], "max"?, "unit"?, "axis"?: "small line above the bars", "left"?: 0.34}
      Rows keep the given order (rank them first); low/high draw a range whisker over the bar. Use with "layout": "chart".
  Bad / Better / Best (Ruben Hassid's prompting-guide post): use with "layout": "chart".
    ladder {"steps": [{"label": "Bad prompt", "text": "...", "why"?: "one line", "picker"?: "Fable 5.2 · Medium",
                       "tone"?: "--faint"|"--sub"|"--accent"}], "size"?: 21, "max_size"?: 30}
      **phrase** highlights what changed, [placeholder] is dimmed, blank line = new paragraph. The last step is gold.
  Numbered tile grid (Neo Kim's "40 ways to scale a system"): use with "layout": "chart", often with "big": "40".
    tiles {"items": [{"term": "1-3 words", "gloss": "2-5 plain words", "highlight"?}], "cols"?: 8, "term"?: 17, "num"?: 44,
           "gloss"?: 15, "gap"?: 10}   (a newline in a gloss breaks the line; "line_icons": [logo per line] puts a logo before each line, which a
      tile of several names needs: a key in the dek alone left Sid asking what he was looking at, 2026-12-02)
      Numbered in order, a checkerboard of two quiet fills, highlight tiles gold. A tile whose words don't fit fails the check.
  "layout": "chart" (one-pager): one chart fills the page, as the quadrant posts do: small title top-left, "handle"
  top-right, a one-line dek, the chart, one small grey source line (all "sources" joined). No kick or takeaway.
  "big": "40" sets a big number left of the title (tile grids); "title_size": 27 and "side": 84 override the title type
  and the side margin (px at 1080 wide).
  "page": [2048, 1700] sets its size (the quadrant posts run ~1.2:1 and big, so people can zoom); type scales with it.

Writes <out>/onepager/onepager.png and/or <out>/carousel/png/slide-NN.png (+ PDF, contact sheet) and render.json with
fit problems. Exit 1 when anything overflows its page: cut words or a module, never shrink the type.
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.packaging.social.social_kit import find_chrome  # noqa: E402
from tools.shared.paths import plugin_root  # noqa: E402
from tools.shared.workspace_layout import creator_profile  # noqa: E402


def default_byline() -> str:
    profile = creator_profile()
    return str(profile.get("byline") or profile.get("brand_name") or profile.get("name") or "")


def default_handle() -> str:
    profile = creator_profile()
    if profile["mode"] == "split":
        return str(profile.get("handle") or profile.get("brand_name") or "")
    return default_byline()

def _palettes_dir() -> Path:
    bundled = Path(__file__).resolve().parents[1] / "resources/post-styles/explainer"
    if bundled.is_dir():
        return bundled
    return plugin_root() / "references/post-styles/explainer"


def __getattr__(name: str):
    if name == "PALETTES":
        return _palettes_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


W, H = 1080, 1350
CW = 912                     # content width: 1080 minus 84px margins
FONTS = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@500;600;700'
         '&family=Inter:wght@400;500;600&display=swap">')

CSS = """
*{box-sizing:border-box} body{margin:0;background:var(--bg)}
.page{width:1080px;height:1350px;overflow:hidden;background:var(--bg);color:var(--ink);font-family:Inter,system-ui,sans-serif;
  padding:84px 84px 56px;display:flex;flex-direction:column;page-break-after:always;break-after:page}
svg text{font-family:Inter,sans-serif}
.kick{font-weight:500;font-size:18px;letter-spacing:.18em;text-transform:uppercase;color:var(--sub)}
h1{font-family:"Inter Tight",sans-serif;font-weight:600;font-size:84px;line-height:1.0;letter-spacing:-.03em;margin:22px 0}
.carousel h1{font-size:104px;margin:28px 0 30px}
h2{font-family:"Inter Tight",sans-serif;font-weight:600;font-size:62px;line-height:1.05;letter-spacing:-.025em;margin:22px 0 48px}
.dek{font-size:27px;line-height:1.45;color:var(--sub);margin:0;max-width:860px}
.carousel .dek{font-size:32px}
.dek b{color:var(--ink);font-weight:600}
.lab{font-weight:500;font-size:17px;letter-spacing:.14em;text-transform:uppercase;color:var(--faint);margin:60px 0 22px}
.note{font-size:30px;line-height:1.4;color:var(--sub);margin:44px 0 0;max-width:880px}
.src{font-size:16px;color:var(--faint);margin-top:14px} .big .src{font-size:21px;margin-top:22px}
.pairs{display:grid;gap:48px}
.pair .who{font-size:22px;color:var(--sub)}
.pair .nums{font-family:"Inter Tight",sans-serif;font-weight:600;font-size:60px;letter-spacing:-.03em;margin-top:6px;display:flex;align-items:baseline;gap:16px;white-space:nowrap}
.pair .b,.pair .arr{color:var(--faint)} .pair .arr{font-size:36px} .pair .a{color:var(--accent)}
.pair .what{font-size:21px;color:var(--sub);margin-top:4px;line-height:1.35}
.big .pairs{grid-template-columns:1fr!important;gap:56px} .big .pair .who{font-size:28px} .big .pair .nums{font-size:110px;gap:26px}
.big .pair .arr{font-size:60px} .big .pair .what{font-size:28px}
.stat .v{font-family:"Inter Tight",sans-serif;font-weight:600;font-size:150px;letter-spacing:-.04em;line-height:1;color:var(--accent)}
.big .stat .v{font-size:220px}
.stat .l{font-size:27px;color:var(--sub);margin-top:14px;line-height:1.4} .big .stat .l{font-size:34px}
.steps{display:flex;align-items:stretch;gap:0}
.step{flex:1;border:1px solid var(--rule);padding:22px 20px}
.step.on{border-color:var(--accent)}
.step .n{font-family:"Inter Tight",sans-serif;font-weight:600;font-size:26px;letter-spacing:-.01em}
.step.on .n{color:var(--accent)}
.step .t{font-size:19px;color:var(--sub);margin-top:8px;line-height:1.35}
.big .step{padding:30px 22px} .big .step .n{font-size:38px} .big .step .t{font-size:27px}
.arrow{align-self:center;color:var(--faint);font-size:28px;padding:0 10px}
.vsteps{display:flex;flex-direction:column;gap:0}
.vsteps .step{padding:26px 30px} .vsteps .arrow{align-self:flex-start;padding:6px 0 6px 34px;font-size:30px}
.take{margin-top:auto;font-family:"Inter Tight",sans-serif;font-weight:600;font-size:44px;line-height:1.15;letter-spacing:-.02em;border-top:1px solid var(--rule);padding-top:40px}
.take span{color:var(--accent)}
.close .take{margin-top:0;border:0;padding:0;font-size:76px;line-height:1.08}
.close .mid{margin:auto 0;display:flex;flex-direction:column;gap:56px}
.close .srcs{font-size:24px;color:var(--sub);line-height:1.6;border-top:1px solid var(--rule);padding-top:32px}
.close .srcs b{color:var(--faint);font-weight:500;font-size:17px;letter-spacing:.14em;text-transform:uppercase;display:block;margin-bottom:8px}
.kw{font-size:30px;color:var(--ink)} .kw span{color:var(--accent);font-weight:600}
.body{flex:1;display:flex;flex-direction:column;min-height:0}
.cover .body{justify-content:center}
.slide .mod{margin-top:auto;margin-bottom:auto}
.foot{margin-top:40px;display:flex;justify-content:space-between;align-items:baseline;font-size:17px;color:var(--faint)}
.foot b{color:var(--ink);font-weight:600;font-size:20px;white-space:nowrap}
.foot span{text-align:right;max-width:78%;line-height:1.4}
.orbits{display:grid;gap:24px}
.minis{display:grid;gap:36px} .mini .mt{font-family:"Inter Tight",sans-serif;font-weight:600;font-size:22px}
.mini .ms{font-size:16px;color:var(--faint);margin:4px 0 14px} .big .mini .mt{font-size:30px} .big .mini .ms{font-size:21px}
.rowc{display:flex;gap:48px;align-items:center} .stackc{display:flex;flex-direction:column;gap:56px}
.rlab{font-weight:500;font-size:15px;letter-spacing:.14em;text-transform:uppercase;color:var(--faint);margin-bottom:14px}
.take.withvis{display:grid;grid-template-columns:1.4fr 1fr;gap:40px;align-items:end;font-size:38px;padding-top:16px}
.big .orbits{max-width:560px;margin:0 auto;width:100%}
.tall{padding:96px 84px 64px}
.tall .lab{margin:0 0 26px;padding-top:44px;border-top:1px solid var(--rule)}
.tall .dek{margin-bottom:44px}
.tall .mini .mt{font-size:25px} .tall .mini .ms{font-size:18px;margin-bottom:20px}
.tall .minis{gap:44px}
.tall .rlab{font-size:16px}
.tall .take.withvis{margin-top:auto;padding-top:44px;font-size:42px}
.tall .rowc{padding-bottom:20px} .mini svg{max-width:250px} .tall .minis{padding-bottom:6px} .tall .foot{margin-top:44px}
.close .take.withvis{grid-template-columns:1fr;font-size:70px;gap:64px;padding:0;align-items:start}
.take .tv{font-family:Inter,sans-serif;font-weight:400;letter-spacing:0}
.ladder{display:flex;flex-direction:column;justify-content:flex-start;flex:none}
.lstep{flex:none}
.lhead{display:flex;align-items:center;gap:14px;margin-bottom:12px}
.ldot{width:12px;height:12px;border-radius:50%;flex:none}
.llab{font-family:"Inter Tight",sans-serif;font-weight:600;letter-spacing:-.02em;line-height:1}
.lwhy{color:var(--sub);margin-left:auto;text-align:right}
.lbox{border:1px solid var(--rule);border-radius:22px;padding:20px 26px 14px;background:color-mix(in srgb,var(--ink) 4%,var(--bg));line-height:1.42;color:var(--ink)}
.lbox.lbest{border-color:color-mix(in srgb,var(--accent) 55%,var(--bg))}
.lbox p{margin:0 0 .55em}
.lhl{background:color-mix(in srgb,var(--accent) 26%,transparent);color:var(--ink);border-radius:4px;padding:0 3px}
.lph{color:var(--sub)}
.lbar{display:flex;align-items:center;justify-content:space-between;margin-top:4px}
.lpick{color:var(--faint)}
.lsend{margin-left:auto;width:34px;height:34px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:var(--bg);font-weight:700;font-size:19px}
.tiles{flex:1;min-height:0;display:grid}
.tile{display:grid;grid-template-rows:1fr auto 1fr;justify-items:center;text-align:center;border-radius:12px;border:1px solid var(--rule);overflow:hidden;min-width:0}
.tile.ta{background:color-mix(in srgb,var(--ink) 9%,var(--bg))}
.tile.tb{background:color-mix(in srgb,var(--ink) 3%,var(--bg))}
.tile.ton{background:color-mix(in srgb,var(--accent) 12%,var(--bg));border-color:color-mix(in srgb,var(--accent) 60%,var(--bg))}
.tterm{align-self:start;text-wrap:balance;font-family:"Inter Tight",sans-serif;font-weight:600;line-height:1.1;letter-spacing:-.01em;color:var(--ink)}
.tnum{align-self:center;padding:.12em 0;font-family:"Inter Tight",sans-serif;font-weight:600;line-height:1;letter-spacing:-.03em;color:var(--ink)}
.ton .tnum{color:var(--accent)}
.tlines{display:flex;flex-direction:column;align-items:flex-start;gap:.16em}
.tline{display:flex;align-items:center;gap:.45em;white-space:nowrap}
.tline img{object-fit:contain;flex:none}
.tgloss{align-self:end;text-wrap:balance;line-height:1.2;color:var(--sub)}
.chartpage .cbig{font-family:"Inter Tight",sans-serif;font-weight:700;line-height:.82;letter-spacing:-.05em;color:var(--accent)}
.chartpage{padding:72px 84px 52px}
.chartpage .chead{display:flex;justify-content:space-between;align-items:flex-start;gap:32px}
.chartpage h1{font-size:60px;margin:0;line-height:1.02}
.chartpage .handle{font-size:19px;color:var(--sub);padding-top:12px;white-space:nowrap}
.chartpage .dek{font-size:22px;line-height:1.4;margin:16px 0 0;max-width:912px}
.chartpage .cbody{flex:1;display:flex;flex-direction:column;justify-content:flex-end;min-height:0}
.chartpage .csrc{font-size:15px;line-height:1.45;color:var(--faint);margin-top:18px}
.qlead{stroke:var(--faint)}
"""

FIT_JS = """<script>
document.fonts.ready.then(function(){
  document.querySelectorAll('.page').forEach(function(p){
    var over = p.scrollHeight > p.clientHeight + 1 || p.scrollWidth > p.clientWidth + 1;
    p.querySelectorAll('.nums,.step,.pair').forEach(function(e){ if (e.scrollWidth > e.clientWidth + 1) over = true; });
    // nothing that reads may cross the page's side margins (svg text can overflow its box unseen)
    var pr = p.getBoundingClientRect(), mg = parseFloat(getComputedStyle(p).paddingLeft) || 84;
    p.querySelectorAll('svg text,.nums,h1,h2,p').forEach(function(e){
      var r = e.getBoundingClientRect(); if (r.width && (r.right > pr.right - mg + 2 || r.left < pr.left + mg - 2)) over = true; });
    // a quadrant: every label placed, no two words or icons overlapping, no word over an icon, no chart text under the floor
    var why = [];
    p.querySelectorAll('.tile').forEach(function(e){ if (e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1) why.push('tile overflows: ' + e.dataset.term);
      e.querySelectorAll('.tterm,.tgloss').forEach(function(w){ if (w.scrollWidth > w.clientWidth + 1) why.push('word too wide: ' + e.dataset.term); }); });
    p.querySelectorAll('svg.quad').forEach(function(s){
      var un = [].map.call(s.querySelectorAll('.qlab[data-unplaced]'), function(t){ return t.textContent; });
      if (un.length) why.push('no free spot for: ' + un.join(', '));
      var words = [].map.call(s.querySelectorAll('.qlab,.qob'), function(t){ return {t: t.textContent, r: t.getBoundingClientRect()}; });
      var sr = s.getBoundingClientRect();
      var marks = [].map.call(s.querySelectorAll('.qmark'), function(c){ var x = +c.dataset.cx + sr.left, y = +c.dataset.cy + sr.top, h = +c.dataset.h;
        return {t: c.dataset.label, r: {left: x - h, right: x + h, top: y - h, bottom: y + h}}; });
      function hit(a, b){ return a.left < b.right - .5 && a.right > b.left + .5 && a.top < b.bottom - .5 && a.bottom > b.top + .5; }
      for (var i = 0; i < words.length; i++){
        for (var j = i + 1; j < words.length; j++) if (hit(words[i].r, words[j].r)) why.push('overlap: ' + words[i].t + ' / ' + words[j].t);
        marks.forEach(function(d){ if (hit(words[i].r, d.r)) why.push(words[i].t + ' covers ' + d.t); });
      }
      for (var a = 0; a < marks.length; a++) for (var b = a + 1; b < marks.length; b++)
        if (hit(marks[a].r, marks[b].r)) why.push('icons overlap: ' + marks[a].t + ' / ' + marks[b].t);
      var floor = +s.dataset.minfont || 15;
      s.querySelectorAll('text').forEach(function(t){ if (parseFloat(getComputedStyle(t).fontSize) < floor) why.push('under ' + floor + 'px: ' + t.textContent); });
    });
    if (why.length){ over = true; p.dataset.why = why.slice(0, 12).join('; ').replace(/"/g, "'"); }
    if (over) p.dataset.overflow = '1';
  });
  document.body.dataset.fitted = '1';
});
</script>"""


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=False).replace("\n", "<br>")


def num(v) -> str:
    return f"{v:g}" if isinstance(v, (int, float)) else str(v)


# ---- modules -------------------------------------------------------------------------------------------------------

def bars(m: dict, big: bool) -> str:
    rows = m["rows"]
    top = m.get("max") or max(r["value"] for r in rows)
    lab, bh, gap, vf = (34, 92, 48, 68) if big else (24, 44, 30, 38)
    cw = m.get("_w") or CW
    span = cw - (150 if big else 120)
    y, parts = 0, []
    for r in rows:
        on = r.get("highlight")
        w = max(2, round(span * r["value"] / top))
        y += lab
        parts.append(f'<text x="0" y="{y}" font-size="{lab}" font-weight="{600 if on else 400}" style="fill:var({"--ink" if on else "--sub"})">{esc(r["name"])}</text>')
        y += 14
        parts.append(f'<rect x="0" y="{y}" width="{w}" height="{bh}" style="fill:var({"--accent" if on else "--before"})"/>')
        shown = r.get("display") or (num(r["value"]) + (m.get("unit") or ""))
        parts.append(f'<text x="{w + 18}" y="{y + bh - (bh - vf * .72) / 2:.0f}" font-family="Inter Tight" font-size="{vf}" font-weight="600" '
                     f'style="fill:var({"--accent" if on else "--ink"})">{esc(shown)}</text>')
        y += bh + gap
    if m.get("max"):                      # "out of 50": show the scale end so the bar lengths mean something
        x = span
        parts.insert(0, f'<line x1="{x}" y1="0" x2="{x}" y2="{y - gap}" style="stroke:var(--rule)" stroke-dasharray="3 5"/>')
        parts.append(f'<text x="{x}" y="{y - gap + 30}" text-anchor="middle" font-size="{18 if big else 16}" style="fill:var(--faint)">{esc(num(m["max"]))}</text>')
        y += 10
    h = y - gap + (34 if m.get("max") else 6)
    return f'<svg width="{cw}" height="{h}" viewBox="0 0 {cw} {h}">{"".join(parts)}</svg>'


def end_label(x1: float, y1: float, size: int, text: str) -> str:
    """The line's last value: right of the dot when it fits inside the chart width, else above it, right-aligned."""
    if x1 + 18 + len(text) * size * 0.6 <= CW:
        return f'<text x="{x1 + 18}" y="{y1 + 12}" font-family="Inter Tight" font-weight="600" font-size="{size}" style="fill:var(--accent)">{text}</text>'
    return (f'<text x="{x1 + 6}" y="{y1 - 22}" text-anchor="end" font-family="Inter Tight" font-weight="600" font-size="{size}" '
            f'style="fill:var(--accent)">{text}</text>')


def line(m: dict, big: bool) -> str:
    pts = m["points"]
    ys = [p["y"] for p in pts]
    lo = 0 if m.get("from_zero", True) else min(ys)
    hi = max(ys)
    hgt, fs = (420, 26) if big else (260, 20)
    padl, padr, padt, padb = 0, 150, 40, 44
    iw, ih = CW - padl - padr, hgt - padt - padb
    def xy(i, v):
        x = padl + (iw * i / max(1, len(pts) - 1))
        yv = padt + ih - (ih * (v - lo) / ((hi - lo) or 1))
        return x, yv
    coords = [xy(i, p["y"]) for i, p in enumerate(pts)]
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    unit = m.get("unit") or ""
    (x0, y0), (x1, y1) = coords[0], coords[-1]
    out = [f'<line x1="{padl}" y1="{padt + ih}" x2="{padl + iw}" y2="{padt + ih}" style="stroke:var(--rule)"/>',
           f'<polyline points="{poly}" fill="none" stroke-width="{4 if big else 3}" stroke-linejoin="round" style="stroke:var(--accent)"/>',
           f'<circle cx="{x0}" cy="{y0}" r="{7 if big else 5}" style="fill:var(--faint)"/>',
           f'<circle cx="{x1}" cy="{y1}" r="{8 if big else 6}" style="fill:var(--accent)"/>',
           f'<text x="{x0 + 14}" y="{y0 - 16}" font-family="Inter Tight" font-weight="600" font-size="{fs + 10}" style="fill:var(--sub)">{esc(num(pts[0]["y"]) + unit)}</text>',
           end_label(x1, y1, fs + 22, esc(num(pts[-1]["y"]) + unit))]
    every = len(pts) <= 6
    for i, p in enumerate(pts):
        if every or i in (0, len(pts) - 1):
            x, _ = coords[i]
            anchor = "start" if i == 0 else "end" if i == len(pts) - 1 else "middle"
            out.append(f'<text x="{x}" y="{hgt - 8}" text-anchor="{anchor}" font-size="{fs - 2}" style="fill:var(--faint)">{esc(p["x"])}</text>')
    return f'<svg width="{CW}" height="{hgt}" viewBox="0 0 {CW} {hgt}">{"".join(out)}</svg>'


def pairs(m: dict, big: bool) -> str:
    items = m["items"]
    cells = "".join(f'<div class="pair"><div class="who">{esc(i["who"])}</div><div class="nums"><span class="b">{esc(i["before"])}</span>'
                    f'<span class="arr">→</span><span class="a">{esc(i["after"])}</span></div>'
                    + (f'<div class="what">{esc(i["what"])}</div>' if i.get("what") else "") + "</div>" for i in items)
    return f'<div class="pairs" style="grid-template-columns:repeat({len(items)},minmax(0,1fr))">{cells}</div>'


def stat(m: dict, big: bool) -> str:
    return f'<div class="stat"><div class="v">{esc(m["value"])}</div><div class="l">{esc(m.get("line", ""))}</div></div>'


def steps(m: dict, big: bool) -> str:
    items, hl = m["items"], m.get("highlight")
    boxes = [f'<div class="step{" on" if i == hl else ""}"><div class="n">{esc(s["name"])}</div>'
             + (f'<div class="t">{esc(s["note"])}</div>' if s.get("note") else "") + "</div>" for i, s in enumerate(items)]
    if big and len(items) > 3:            # a carousel slide has height to spare: stack them so the notes stay large
        return '<div class="vsteps">' + '<div class="arrow">↓</div>'.join(boxes) + "</div>"
    return '<div class="steps">' + '<div class="arrow">→</div>'.join(boxes) + "</div>"


# ---- drawn visuals (the c2 prototype's diagrams, redrawn calm: plain labels, hairlines, one accent) ------------------

def orbit(m: dict, big: bool) -> str:
    """The model in the middle, what surrounds it on a ring. One panel per item, side by side: a bare model (dashed
    ring, no parts) against a harnessed one shows what the harness adds."""
    import math as _m
    panels = []
    for it in m["items"]:
        on, parts = it.get("on"), it.get("parts") or []
        cx, cy, r = 160, 128, 84
        ring = (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke-width="{2 if on else 1.5}" '
                + ('style="stroke:var(--accent)"/>' if on else 'stroke-dasharray="4 7" style="stroke:var(--faint)"/>'))
        g = [ring, f'<circle cx="{cx}" cy="{cy}" r="50" style="fill:var(--ink)"/>',
             f'<text x="{cx}" y="{cy + 7}" text-anchor="middle" font-family="Inter Tight" font-weight="600" font-size="16" style="fill:var(--bg)">{esc(m.get("center", "model"))}</text>']
        for k, name in enumerate(parts):
            a = -_m.pi / 2 + 2 * _m.pi * k / len(parts)
            x, y = cx + r * _m.cos(a), cy + r * _m.sin(a)
            lx, ly = cx + (r + 16) * _m.cos(a), cy + (r + 16) * _m.sin(a) + 8
            anchor = "middle" if abs(_m.cos(a)) < .3 else ("start" if _m.cos(a) > 0 else "end")
            if abs(_m.cos(a)) < .3:
                ly += 10 if _m.sin(a) > 0 else -4
            g.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" style="fill:var(--accent)"/>')
            g.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="22" font-weight="500" style="fill:var(--ink)">{esc(name)}</text>')
        g.append(f'<text x="{cx}" y="282" text-anchor="middle" font-family="Inter Tight" font-weight="600" font-size="24" style="fill:var({"--accent" if on else "--sub"})">{esc(it.get("name", ""))}</text>')
        if it.get("note"):
            g.append(f'<text x="{cx}" y="306" text-anchor="middle" font-size="18" style="fill:var(--faint)">{esc(it["note"])}</text>')
        panels.append(f'<svg viewBox="0 0 320 314" style="width:100%;height:auto;overflow:visible">{"".join(g)}</svg>')
    return f'<div class="orbits" style="grid-template-columns:repeat({len(panels)},1fr)">{"".join(panels)}</div>'


def _squares(n: int, color: str, per: int, size: int, gap: int, x0: int = 0, y0: int = 0) -> tuple[str, int, int]:
    out = [f'<rect x="{x0 + (i % per) * (size + gap)}" y="{y0 + (i // per) * (size + gap)}" width="{size}" height="{size}" style="fill:var({color})"/>' for i in range(n)]
    cols = min(n, per); rows = -(-n // per)
    return "".join(out), cols * (size + gap) - gap, rows * (size + gap) - gap


def grid(m: dict, big: bool) -> str:
    """N squares become M squares: 17 tools cut to 1, 10 steps to 3. Counts you can see."""
    size, gap = (40, 10) if big else (26, 8)
    a, aw, ah = _squares(m["before"], "--before", m.get("per_row", 6), size, gap)
    bx = aw + (90 if big else 64)
    b, bw, bh = _squares(m["after"], "--accent", m.get("per_row", 6), size, gap, bx, 0)
    fs = 26 if big else 19
    h = max(ah, bh) + fs + 22
    w = bx + max(bw, 260)
    arrow = f'<text x="{aw + (45 if big else 32)}" y="{max(ah, bh) / 2 + 10}" text-anchor="middle" font-size="{fs + 6}" style="fill:var(--faint)">→</text>'
    labs = (f'<text x="0" y="{h - 4}" font-size="{fs}" style="fill:var(--sub)">{esc(m.get("before_label", m["before"]))}</text>'
            f'<text x="{bx}" y="{h - 4}" font-size="{fs}" font-weight="600" style="fill:var(--accent)">{esc(m.get("after_label", m["after"]))}</text>')
    return f'<svg viewBox="0 0 {w} {h}" style="width:{"100%" if big else "auto"};max-width:100%;height:auto">{a}{arrow}{b}{labs}</svg>'


def ceiling(m: dict, big: bool) -> str:
    """A dashed ceiling (what the model can do) and two bars under it: how much of it each harness reaches."""
    W_, H_ = 420, 200
    top = 40
    lo, hi = m.get("before", .45), m.get("after", .93)
    bw = 130
    base = H_ - 40
    def bar(x, frac, color):
        h = (base - top) * frac
        return f'<rect x="{x}" y="{base - h:.0f}" width="{bw}" height="{h:.0f}" style="fill:var({color})"/>'
    g = [f'<line x1="0" y1="{top}" x2="{W_}" y2="{top}" stroke-dasharray="7 6" stroke-width="2" style="stroke:var(--ink)"/>',
         f'<text x="0" y="{top - 14}" font-size="17" style="fill:var(--sub)">{esc(m.get("line", "what the model can do"))}</text>',
         bar(40, lo, "--before"), bar(250, hi, "--accent"),
         f'<line x1="0" y1="{base}" x2="{W_}" y2="{base}" style="stroke:var(--rule)"/>',
         f'<text x="{40 + bw / 2}" y="{base + 30}" text-anchor="middle" font-size="18" style="fill:var(--sub)">{esc(m.get("before_label", "loose harness"))}</text>',
         f'<text x="{250 + bw / 2}" y="{base + 30}" text-anchor="middle" font-size="18" font-weight="600" style="fill:var(--accent)">{esc(m.get("after_label", "tuned harness"))}</text>']
    return f'<svg viewBox="0 0 {W_} {H_}" style="width:100%;height:auto">{"".join(g)}</svg>'


def _mini(it: dict) -> str:
    """One small chart in a minis row: line2 (two points), bars2 (before/after columns) or grid (squares)."""
    W_, H_ = 220, 150
    k = it["kind"]
    g = []
    if k == "line2":
        (a, b), (la, lb) = it["values"], it.get("labels", ["", ""])
        lo, hi = it.get("range", [min(a, b) * .9, max(a, b) * 1.05])
        y = lambda v: 20 + (H_ - 60) * (1 - (v - lo) / (hi - lo))
        g += [f'<line x1="24" y1="{y(a):.0f}" x2="{W_ - 40}" y2="{y(b):.0f}" stroke-width="3" style="stroke:var(--accent)"/>',
              f'<circle cx="24" cy="{y(a):.0f}" r="6" style="fill:var(--faint)"/>', f'<circle cx="{W_ - 40}" cy="{y(b):.0f}" r="7" style="fill:var(--accent)"/>',
              f'<text x="24" y="{y(a) + 34:.0f}" text-anchor="middle" font-family="Inter Tight" font-weight="600" font-size="27" style="fill:var(--sub)">{esc(num(a))}</text>',
              f'<text x="{W_ - 40}" y="{y(b) - 16:.0f}" text-anchor="middle" font-family="Inter Tight" font-weight="600" font-size="31" style="fill:var(--accent)">{esc(num(b))}</text>',
              f'<text x="24" y="{H_ - 4}" text-anchor="middle" font-size="19" style="fill:var(--faint)">{esc(la)}</text>',
              f'<text x="{W_ - 40}" y="{H_ - 4}" text-anchor="middle" font-size="19" font-weight="600" style="fill:var(--accent)">{esc(lb)}</text>']
    elif k == "bars2":
        a, b = it["values"]; shown = it.get("display", [num(a), num(b)])
        top = max(a, b); base = H_ - 28; full = base - 40
        for x, v, txt, col in ((30, a, shown[0], "--before"), (126, b, shown[1], "--accent")):
            h = full * v / top
            g += [f'<rect x="{x}" y="{base - h:.0f}" width="64" height="{h:.0f}" style="fill:var({col})"/>',
                  f'<text x="{x + 32}" y="{base - h - 10:.0f}" text-anchor="middle" font-family="Inter Tight" font-weight="600" font-size="{24 if col == "--accent" else 22}" style="fill:var({"--accent" if col == "--accent" else "--sub"})">{esc(txt)}</text>']
        g += [f'<line x1="10" y1="{base}" x2="{W_ - 10}" y2="{base}" style="stroke:var(--rule)"/>',
              f'<text x="62" y="{H_ - 4}" text-anchor="middle" font-size="19" style="fill:var(--faint)">before</text>',
              f'<text x="158" y="{H_ - 4}" text-anchor="middle" font-size="19" font-weight="600" style="fill:var(--accent)">after</text>']
    elif k == "grid":
        a, aw, ah = _squares(it["before"], "--before", 5, 20, 6, 4, 30)
        b, _, _ = _squares(it["after"], "--accent", 5, 20, 6, aw + 44, 30 + ah / 2 - 10)
        g += [a, b, f'<text x="{aw + 22}" y="{30 + ah / 2 + 8}" text-anchor="middle" font-size="25" style="fill:var(--faint)">→</text>',
              f'<text x="4" y="{H_ - 4}" font-size="19" style="fill:var(--faint)">{esc(it.get("before_label", ""))}</text>',
              f'<text x="{aw + 44}" y="{H_ - 4}" font-size="19" font-weight="600" style="fill:var(--accent)">{esc(it.get("after_label", ""))}</text>']
    else:
        raise SystemExit(f"unknown mini kind {k!r}; have line2, bars2, grid")
    head = f'<div class="mt">{esc(it.get("title", ""))}</div>' + (f'<div class="ms">{esc(it["sub"])}</div>' if it.get("sub") else "")
    return f'<div class="mini">{head}<svg viewBox="0 0 {W_} {H_}" style="width:100%;height:auto;overflow:visible">{"".join(g)}</svg></div>'


def minis(m: dict, big: bool) -> str:
    items = m["items"]
    cols = 2 if big and len(items) > 2 else len(items)
    return f'<div class="minis" style="grid-template-columns:repeat({cols},1fr)">{"".join(_mini(i) for i in items)}</div>'


def row(m: dict, big: bool) -> str:
    """Two or three modules side by side (a diagram beside its chart). In a carousel they stack."""
    items = m["items"]
    fr = m.get("widths") or [1 / len(items)] * len(items)
    gap = 48
    cells = []
    for it, f in zip(items, fr):
        w = round((CW - gap * (len(items) - 1)) * f)
        inner = module({**it, "_w": w}, False) if not big else module(it, True)
        lab = f'<div class="rlab">{esc(it["label"])}</div>' if it.get("label") and not big else ""
        cells.append(f'<div class="cell" style="width:{w}px">{lab}{inner}</div>' if not big else f'<div class="cell">{inner}</div>')
    return f'<div class="{"rowc" if not big else "stackc"}">{"".join(cells)}</div>'


# ---- quadrant: a 2x2 scatter (pay vs AI use, cost vs status) --------------------------------------------------------

QUAD_JS = """<script>
if (!window.__quad) { window.__quad = 1;
(function(){
  function hit(a, b){ return a.l < b.r && a.r > b.l && a.t < b.b && a.b > b.t; }
  function place(svg){
    var P = JSON.parse(svg.dataset.plot), G = P.gap;
    var marks = [].map.call(svg.querySelectorAll('.qmark'), function(e){ var b = e.getBBox(), c = +e.dataset.cx, y = +e.dataset.cy, h = +e.dataset.h;
      return {x: c, y: y, l: c - h, r: c + h, t: y - h, b: y + h}; });
    var obs = [].map.call(svg.querySelectorAll('.qob'), function(e){ var b = e.getBBox(); return {l: b.x - 6, t: b.y - 4, r: b.x + b.width + 6, b: b.y + b.height + 4}; });
    obs.push({l: P.ax - 3, t: P.y0, r: P.ax + 3, b: P.y1}, {l: P.x0, t: P.ay - 3, r: P.x1, b: P.ay + 3});
    var items = [].map.call(svg.querySelectorAll('.qlab:not([data-fixed])'), function(g){ var b = g.getBBox(), i = +g.dataset.i;
      return {g: g, i: i, w: b.width, h: b.height, bx: b.x, by: b.y, m: marks[i]}; });
    items.forEach(function(a){ a.n = items.filter(function(o){ return Math.abs(o.m.x - a.m.x) < 4 * a.w / 3 && Math.abs(o.m.y - a.m.y) < 4 * a.h; }).length; });
    items.sort(function(a, b){ return b.n - a.n || a.i - b.i; });
    var labs = [];
    items.forEach(function(it){
      var m = it.m, w = it.w, h = it.h, c = [];
      // under the mark first (the reference look), then beside it, then above; small slides along each side; no leaders
      [0, -1, 1, -2, 2, -3, 3, -4, 4].forEach(function(k, ki){
        c.push({l: m.x - w / 2 + k * G * 1.5, t: m.b + G * .4, cost: ki * 2});
        c.push({l: m.r + G * .6, t: m.y - h / 2 + k * G, cost: 3 + ki * 2});
        c.push({l: m.l - G * .6 - w, t: m.y - h / 2 + k * G, cost: 3 + ki * 2});
        c.push({l: m.x - w / 2 + k * G * 1.5, t: m.t - G * .4 - h, cost: 5 + ki * 2});
        c.push({l: m.x - w / 2 + k * G * 1.5, t: m.b + G * 1.2, cost: 8 + ki * 2});
      });
      c.sort(function(a, b){ return a.cost - b.cost; });
      var best = null;
      for (var k = 0; k < c.length && !best; k++){
        var box = {l: c[k].l, t: c[k].t, r: c[k].l + w, b: c[k].t + h};
        if (box.l < P.x0 + 2 || box.r > P.x1 - 2 || box.t < P.y0 + 2 || box.b > P.y1 - 2) continue;
        // a label stays in its mark's quadrant, so nobody reads it as belonging to the other side of a line
        if ((m.x < P.ax ? box.r > P.ax : box.l < P.ax) || (m.y < P.ay ? box.b > P.ay : box.t < P.ay)) continue;
        if (obs.some(function(o){ return hit(box, o); }) || labs.some(function(o){ return hit(box, o); })) continue;
        if (marks.some(function(o){ return hit(box, o); })) continue;
        best = box;
      }
      if (!best){ it.g.dataset.unplaced = '1'; return; }
      it.g.setAttribute('transform', 'translate(' + (best.l - it.bx).toFixed(1) + ',' + (best.t - it.by).toFixed(1) + ')');
      labs.push({l: best.l - 3, t: best.t - 2, r: best.r + 3, b: best.b + 2});
    });
    svg.dataset.placed = '1';
  }
  document.fonts.ready.then(function(){ document.querySelectorAll('svg.quad').forEach(place); });
})(); }
</script>"""

# sizes at a 1080-wide page and at a ~2048-wide chart page (the quadrant posts are shared big so people can zoom)
QUAD_SIZES = {"small": {"label": 17, "icon": 30, "tick": 15, "corner": 15, "axis": 19, "dot": 5, "min_font": 15},
              "large": {"label": 23, "icon": 50, "tick": 21, "corner": 22, "axis": 32, "dot": 8, "min_font": 21}}


def _scale(ax: dict, lo: float, hi: float):
    a, b = ax["min"], ax["max"]
    if ax.get("scale") == "log":
        f = lambda v: (math.log(v) - math.log(a)) / (math.log(b) - math.log(a))
    else:
        f = lambda v: (v - a) / (b - a)
    return lambda v: lo + (hi - lo) * f(v)


def _ticks(ax: dict) -> list[tuple[float, str]]:
    return [(t[0], str(t[1])) if isinstance(t, (list, tuple)) else (t, num(t)) for t in ax.get("ticks") or []]


def _lines(text: str, width: int) -> list[str]:
    """One line, or two split at the space nearest the middle when the label is long (Marketing / manager)."""
    if len(text) <= width or " " not in text:
        return [text]
    mid = len(text) / 2
    cut = min((i for i, ch in enumerate(text) if ch == " "), key=lambda i: abs(i - mid))
    return [text[:cut], text[cut + 1:]]


def _spread(pos: list[list[float]], size: float, cx: float, cy: float) -> list[float]:
    """Nudge icons that would sit on top of each other just far enough apart to see both, never across a line.
    Returns how far each moved, in px (render.json reports it; the data is unchanged)."""
    start = [p[:] for p in pos]
    for _ in range(80):
        moved = False
        for i in range(len(pos)):
            for j in range(i + 1, len(pos)):
                dx, dy = pos[j][0] - pos[i][0], pos[j][1] - pos[i][1]
                ox, oy = size - abs(dx), size - abs(dy)
                if ox > 0 and oy > 0:
                    moved = True
                    if ox <= oy:                 # push along the axis with less overlap
                        s = (1 if dx >= 0 else -1) * (ox / 2 + .5)
                        pos[i][0] -= s; pos[j][0] += s
                    else:
                        s = (1 if dy >= 0 else -1) * (oy / 2 + .5)
                        pos[i][1] -= s; pos[j][1] += s
        for p, s0 in zip(pos, start):            # stay on the data's side of both lines
            p[0] = max(cx + size / 2 + 2, p[0]) if s0[0] > cx else min(cx - size / 2 - 2, p[0])
            p[1] = max(cy + size / 2 + 2, p[1]) if s0[1] > cy else min(cy - size / 2 - 2, p[1])
        if not moved:
            break
    return [math.hypot(p[0] - s[0], p[1] - s[1]) for p, s in zip(pos, start)]


def _data_uri(path: str) -> str:
    """Embed a point's image file so the page renders without file access (logos are small)."""
    import base64
    f = Path(path).expanduser()
    if not f.is_file():
        raise SystemExit(f"quadrant image not found: {path}")
    mime = {".svg": "image/svg+xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(f.suffix.lower(), "image/png")
    return f"data:{mime};base64,{base64.b64encode(f.read_bytes()).decode()}"


def _icon_filter(m: dict, x: float, cx: float) -> str:
    """"icons": "mono" greys every icon (the house look: black-and-white pictures, one accent); "split" also tints the
    icons on the wash side in the accent gold, so the side the chart is about reads at a glance."""
    mode = m.get("icons")
    if mode not in ("mono", "split"):
        return ""
    gold = mode == "split" and ((x > cx) == (m.get("wash", "right") == "right"))
    f = "grayscale(1) sepia(.9) saturate(1.6) hue-rotate(-8deg) brightness(.95)" if gold else "grayscale(1) brightness(1.05) contrast(.9)"
    return f' style="filter:{f}"'


def quadrant(m: dict, big: bool) -> str:
    """A 2x2 scatter in the look of the quadrant posts: each item is its icon (an emoji, the mark itself) with a small
    label under it, on a faint dot grid, thin axes crossing at a stated value (a median, never the page middle), a small
    arrow label at each axis end, tiny corner captions outside the plot and an optional soft wash toward one side.
    Labels are placed in the browser with the real font (under the icon, else beside or above it; no leader lines); a
    label with no free spot, overlapping words, a word over an icon or chart text under the size floor fails the fit check."""
    xa, ya = m["x"], m["y"]
    w = m.get("_w") or CW
    z = {**QUAD_SIZES["large" if (m.get("_k") or 1) > 1.5 else "small"], **(m.get("sizes") or {})}
    h = m.get("height") or (760 if big else 860)
    fs, ts, cs, es = z["label"], z["tick"], z["corner"], z["axis"]
    row = round(es * 1.5)                                     # the label rows above and below the plot
    x0, x1, y0, y1 = 0, w, row + 10, h - row - 6
    sx, sy = _scale(xa, x0 + z["icon"] / 2, x1 - z["icon"] / 2), _scale(ya, y1 - z["icon"] / 2, y0 + z["icon"] / 2)
    cx, cy = sx(xa["cross"]), sy(ya["cross"])
    g, defs = [], []
    # the faint dot grid and the wash toward the side the chart is about
    gap = round(z["label"] * .75)
    defs.append(f'<pattern id="qgrid" width="{gap}" height="{gap}" patternUnits="userSpaceOnUse"><circle cx="{gap / 2}" cy="{gap / 2}" r="{1.1 if gap < 16 else 1.4}" style="fill:var(--rule)"/></pattern>')
    g.append(f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="url(#qgrid)"/>')
    wash = m.get("wash")
    if wash in ("right", "left"):
        a, b = (cx, x1) if wash == "right" else (cx, x0)
        defs.append(f'<linearGradient id="qwash" gradientUnits="userSpaceOnUse" x1="{a:.0f}" y1="0" x2="{b:.0f}" y2="0">'
                    f'<stop offset="0" style="stop-color:var(--accent);stop-opacity:0"/><stop offset="1" style="stop-color:var(--accent);stop-opacity:{m.get("wash_strength", .13)}"/></linearGradient>')
        g.append(f'<rect x="{min(a, b):.0f}" y="{y0}" width="{abs(b - a):.0f}" height="{y1 - y0}" fill="url(#qwash)"/>')
    sw, ah = (1.5, 7) if fs < 20 else (2, 10)                # thin axes with an open arrowhead at each end
    g += [f'<line x1="{cx:.1f}" y1="{y0}" x2="{cx:.1f}" y2="{y1}" stroke-width="{sw}" style="stroke:var(--sub)"/>',
          f'<line x1="{x0}" y1="{cy:.1f}" x2="{x1}" y2="{cy:.1f}" stroke-width="{sw}" style="stroke:var(--sub)"/>']
    for pts_ in ((cx - ah * .7, y0 + ah, cx, y0, cx + ah * .7, y0 + ah), (cx - ah * .7, y1 - ah, cx, y1, cx + ah * .7, y1 - ah),
                 (x0 + ah, cy - ah * .7, x0, cy, x0 + ah, cy + ah * .7), (x1 - ah, cy - ah * .7, x1, cy, x1 - ah, cy + ah * .7)):
        g.append(f'<polyline points="{" ".join(f"{v:.1f}" for v in pts_)}" fill="none" stroke-width="{sw}" stroke-linejoin="round" style="stroke:var(--sub)"/>')
    ends = f'font-size="{es}" font-weight="{m.get("axis_weight", 600)}"'
    under = m.get("labels") == "under"                      # strict: every label centred under its own icon, never moved
    if ya.get("high"):
        g.append(f'<text class="qob" x="{cx:.1f}" y="{y0 - 12}" text-anchor="middle" {ends} style="fill:var(--ink)">{esc(ya["high"])}</text>')
    if ya.get("low"):
        g.append(f'<text class="qob" x="{cx:.1f}" y="{y1 + es + 6}" text-anchor="middle" {ends} style="fill:var(--ink)">{esc(ya["low"])}</text>')
    corners = m.get("corners") or {}
    for k, (x, y, anchor) in {"tl": (x0, y0 - 14, "start"), "tr": (x1, y0 - 14, "end"),
                              "bl": (x0, y1 + es + 4, "start"), "br": (x1, y1 + es + 4, "end")}.items():
        if corners.get(k):
            g.append(f'<text class="qob" x="{x}" y="{y}" text-anchor="{anchor}" font-size="{cs}" style="fill:var(--faint)">{esc(corners[k])}</text>')
    # the marks: an icon at the data point (nudged apart only where two would sit on top of each other)
    pts = m["points"]
    for p in pts:
        if not (xa["min"] <= p["x"] <= xa["max"] and ya["min"] <= p["y"] <= ya["max"]):
            raise SystemExit(f"quadrant point {p.get('label')!r} ({p['x']}, {p['y']}) is outside the axis domain; widen min/max")
    pos = [[sx(p["x"]), sy(p["y"])] for p in pts]
    isz = z["icon"] if any(p.get("icon") or p.get("image") for p in pts) else z["dot"] * 2 + 4
    moved = [0.0] * len(pos) if under else _spread(pos, isz * .9 + 3, cx, cy)
    marks, labs = [], []
    for i, (p, (x, y), mv) in enumerate(zip(pts, pos, moved)):
        on, hh = p.get("highlight"), isz / 2 * .9
        meta = f'data-i="{i}" data-cx="{x:.1f}" data-cy="{y:.1f}" data-h="{hh:.1f}" data-moved="{mv:.0f}" data-label="{html.escape(p["label"])}"'
        if p.get("icon"):
            marks.append(f'<text class="qmark" {meta} x="{x:.1f}" y="{y:.1f}" text-anchor="middle" dominant-baseline="central" font-size="{isz}" '
                         f'font-family="Apple Color Emoji,Noto Color Emoji,sans-serif"{_icon_filter(m, x, cx)}>{esc(p["icon"])}</text>')
        elif p.get("image"):                                 # a logo or face file (white-on-dark logo-kit PNG, or an SVG)
            marks.append(f'<image class="qmark" {meta} href="{_data_uri(p["image"])}" x="{x - isz / 2:.1f}" y="{y - isz / 2:.1f}" '
                         f'width="{isz}" height="{isz}" preserveAspectRatio="xMidYMid meet"{_icon_filter(m, x, cx)}/>')
        else:
            marks.append(f'<circle class="qmark" {meta} cx="{x:.1f}" cy="{y:.1f}" r="{z["dot"]}" style="fill:var(--accent)"/>')
        lines = _lines(p["label"], m.get("wrap", 14))
        t = "".join(f'<text x="0" y="{k * fs * 1.12:.1f}" text-anchor="middle">{esc(s)}</text>' for k, s in enumerate(lines))
        fixed = f' data-fixed="1" transform="translate({x:.1f},{y + isz / 2 + fs * .45 + fs * .8:.1f})"' if under else ""
        labs.append(f'<g class="qlab" data-i="{i}"{fixed} font-size="{fs}" font-weight="{600 if on else m.get("label_weight", 450)}" style="fill:var({"--accent" if on else "--sub"})">{t}</g>')
    # the x axis end labels sit on the line at each end, above it unless a mark is there (then below, or slid inward)
    def spot(text: str, left_end: bool) -> tuple[float, float]:
        if under:                                            # fixed at the line's ends; the chart's items keep clear of them
            return (x0 if left_end else x1), cy - 14
        wid = len(text) * es * 0.58
        for y, top, bot in ((cy - 12, cy - es - 10, cy - 2), (cy + es + 10, cy + 2, cy + es + 16)):
            for shift in range(0, 600, 8):
                lo = x0 + shift if left_end else x1 - shift - wid
                if (left_end and lo + wid > cx - 8) or (not left_end and lo < cx + 8):
                    continue
                ht, hb = y - es * .78 - 4, y + es * .22 + 4        # the label's own box, then the icons' boxes (as the fit check sees them)
                if not any(lo - isz * .45 - 6 <= x <= lo + wid + isz * .45 + 6 and ht - isz * .45 <= yy <= hb + isz * .45 for x, yy in pos):
                    return (lo if left_end else lo + wid), y
        return (x0 if left_end else x1), cy - 12
    placed = []
    if xa.get("low"):
        x, y = spot(xa["low"], True)
        placed.append((x - 4, y - es, x + len(xa["low"]) * es * .58 + 4, y + 6))
        g.append(f'<text class="qob" x="{x:.1f}" y="{y:.1f}" {ends} style="fill:var(--sub)">{esc(xa["low"])}</text>')
    if xa.get("high"):
        x, y = spot(xa["high"], False)
        placed.append((x - len(xa["high"]) * es * .58 - 4, y - es, x + 4, y + 6))
        g.append(f'<text class="qob" x="{x:.1f}" y="{y:.1f}" text-anchor="end" {ends} style="fill:var(--accent)">{esc(xa["high"])}</text>')
    if ya.get("cross_label"):
        hy = spot(xa["high"], False)[1] if xa.get("high") else cy - 12
        y = cy + ts + 10 if hy < cy else cy - 12
        g.append(f'<text class="qob" x="{x1:.1f}" y="{y:.1f}" text-anchor="end" font-size="{ts}" style="fill:var(--faint)">{esc(ya["cross_label"])}</text>')
    if xa.get("cross_label"):
        g.append(f'<text class="qob" x="{cx + 10:.1f}" y="{y1 - 10}" font-size="{ts}" style="fill:var(--faint)">{esc(xa["cross_label"])}</text>')
    # tick values sit along the axes, small and grey; a tick that would touch an icon or an axis word is left out
    taken = [(x - isz / 2, y - isz / 2, x + isz / 2, y + isz / 2) for x, y in pos] + placed
    def free(l, t, r, b):
        return not any(l < R and r > L and t < B and b > T for L, T, R, B in taken)
    for v, lab in _ticks(ya):
        y = sy(v); wd = len(lab) * ts * .6
        if abs(y - cy) > ts * 1.6 and y0 + ts < y < y1 - ts and free(cx - 14 - wd, y - ts * .7, cx, y + ts * .5):
            g.append(f'<line x1="{cx - 6:.1f}" y1="{y:.1f}" x2="{cx:.1f}" y2="{y:.1f}" style="stroke:var(--sub)"/>')
            g.append(f'<text class="qob" x="{cx - 12:.1f}" y="{y + ts * .35:.1f}" text-anchor="end" font-size="{ts}" style="fill:var(--faint)">{esc(lab)}</text>')
    for v, lab in _ticks(xa):
        x = sx(v); wd = len(lab) * ts * .6
        if abs(x - cx) > ts * 2.5 and x0 + ts < x < x1 - ts and free(x - wd / 2 - 4, cy + 2, x + wd / 2 + 4, cy + 12 + ts):
            g.append(f'<line x1="{x:.1f}" y1="{cy:.1f}" x2="{x:.1f}" y2="{cy + 6:.1f}" style="stroke:var(--sub)"/>')
            g.append(f'<text class="qob" x="{x:.1f}" y="{cy + 8 + ts:.1f}" text-anchor="middle" font-size="{ts}" style="fill:var(--faint)">{esc(lab)}</text>')
    plot = html.escape(json.dumps({"x0": x0, "x1": x1, "y0": y0, "y1": y1, "ax": round(cx, 1), "ay": round(cy, 1), "gap": round(fs * .5)}))
    return (f'<svg class="quad" data-plot="{plot}" data-minfont="{z["min_font"]}" width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="flex:none">'
            f'<defs>{"".join(defs)}</defs>{"".join(g)}{"".join(marks)}{"".join(labs)}</svg>{QUAD_JS}')


def leaderboard(m: dict, big: bool) -> str:
    """A measured leaderboard (Paweł Huryn's "subscription vs API" post, 7.4x): ranked rows, each a logo, a name with a
    small chip (a price or a version), a bar, an optional range whisker (low-high) and one big number on the right, with
    a one-line footnote under the name. Fills the chart page's height; rows keep the order given (rank them first)."""
    rows = m["rows"]
    w, k = m.get("_w") or CW, m.get("_k") or 1
    h = int(m.get("height") or 120 * len(rows) * k)
    head = round(30 * k) if m.get("axis") else 0
    rh = (h - head) / len(rows)
    nf, cf, ff = round(min(rh * .2, 30 * k)), round(min(rh * .13, 17 * k)), round(min(rh * .13, 16 * k))
    vf = round(min(rh * .36, 56 * k))
    logo = round(min(rh * .4, 56 * k)) if any(r.get("image") for r in rows) else 0
    lx = logo + (round(16 * k) if logo else 0)
    left = round(w * (m.get("left") or .34))
    vw = round(vf * .62 * max(len(str(r.get("display") or num(r["value"]))) for r in rows)) + round(20 * k)
    bx0, bx1 = left, w - vw - round(24 * k)
    top = m.get("max") or max(max(r["value"], r.get("high") or 0) for r in rows)
    X = lambda v: bx0 + (bx1 - bx0) * max(0.0, v) / top
    bh = max(6, round(rh * .16))
    g = []
    if m.get("axis"):
        g.append(f'<text x="{bx0}" y="{round(18 * k)}" font-size="{max(15, round(14 * k))}" style="fill:var(--faint)">{esc(m["axis"])}</text>')
    for i, r in enumerate(rows):
        on = r.get("highlight")
        y0 = head + i * rh
        cy = y0 + rh / 2
        if i:
            g.append(f'<line x1="0" y1="{y0:.1f}" x2="{w}" y2="{y0:.1f}" style="stroke:var(--rule)" stroke-width="1"/>')
        if r.get("image"):
            g.append(f'<image href="{_data_uri(r["image"])}" x="0" y="{cy - logo / 2:.1f}" width="{logo}" height="{logo}" preserveAspectRatio="xMidYMid meet"/>')
        ny = cy - (ff * .7 if r.get("note") else -nf * .35)
        g.append(f'<text x="{lx}" y="{ny:.1f}" font-size="{nf}" font-weight="{600 if on else 500}" style="fill:var(--ink)">{esc(r["name"])}'
                 + (f'<tspan dx="{round(10 * k)}" font-size="{cf}" font-weight="400" style="fill:var(--sub)">{esc(r["chip"])}</tspan>' if r.get("chip") else "")
                 + '</text>')
        if r.get("note"):
            g.append(f'<text x="{lx}" y="{ny + ff * 1.55:.1f}" font-size="{ff}" style="fill:var(--faint)">{esc(r["note"])}</text>')
        g.append(f'<rect x="{bx0}" y="{cy - bh / 2:.1f}" width="{max(3, X(r["value"]) - bx0):.1f}" height="{bh}" style="fill:var({"--accent" if on else "--before"})"/>')
        if r.get("low") is not None and r.get("high") is not None:
            a, b, t = X(r["low"]), X(r["high"]), bh * .9
            g.append(f'<g style="stroke:var(--sub)" stroke-width="{max(2, round(2 * k))}"><line x1="{a:.1f}" y1="{cy:.1f}" x2="{b:.1f}" y2="{cy:.1f}"/>'
                     f'<line x1="{a:.1f}" y1="{cy - t:.1f}" x2="{a:.1f}" y2="{cy + t:.1f}"/><line x1="{b:.1f}" y1="{cy - t:.1f}" x2="{b:.1f}" y2="{cy + t:.1f}"/></g>')
        shown = r.get("display") or (num(r["value"]) + (m.get("unit") or ""))
        g.append(f'<text x="{w}" y="{cy + vf * .36:.1f}" text-anchor="end" font-family="Inter Tight" font-size="{vf}" font-weight="600" '
                 f'style="fill:var({"--accent" if on else "--ink"})">{esc(shown)}</text>')
    return f'<svg class="lboard" width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="flex:none">{"".join(g)}</svg>'


def _ladder_text(text: str) -> str:
    """Prompt text for ladder boxes: **phrase** is highlighted (what changed), [placeholder] is dimmed, blank lines split
    paragraphs, single newlines break lines."""
    out = []
    for para in str(text).split("\n\n"):
        t = esc(para)
        t = re.sub(r"\*\*(.+?)\*\*", r'<mark class="lhl">\1</mark>', t)
        t = re.sub(r"(\[[^\]]+\])", r'<span class="lph">\1</span>', t)
        out.append(f'<p>{t.replace(chr(10), "<br>")}</p>')
    return "".join(out)


def ladder(m: dict, big: bool) -> str:
    """Bad / Better / Best (Ruben Hassid's prompting-guide post, 24x on X): three stacked chat-input boxes, each with a
    label, an optional one-line "why" beside it, the prompt (**highlight** what changed, [placeholders] dimmed) and an
    optional model-picker line ("Fable 5.2 · Medium") under the box. The last step is the copyable template, in the
    accent. Fills the chart page's height; long prompts overflow and fail the fit check (cut words, never the type)."""
    k = m.get("_k") or 1
    fs = round((m.get("size") or 21) * k)
    lf, wf, pf = round(30 * k), max(15, round(16 * k)), max(15, round(15 * k))
    tones = ["--faint", "--sub", "--accent"]
    parts = []
    for i, st in enumerate(m["steps"]):
        tone = st.get("tone") or tones[min(i, 2) if len(m["steps"]) == 3 else (2 if i == len(m["steps"]) - 1 else 1)]
        last = tone == "--accent"
        head = (f'<div class="lhead"><span class="ldot" style="background:var({tone})"></span>'
                f'<span class="llab" style="font-size:{lf}px;color:var({"--accent" if last else "--ink"})">{esc(st["label"])}</span>'
                + (f'<span class="lwhy" style="font-size:{wf}px">{esc(st["why"])}</span>' if st.get("why") else "") + "</div>")
        foot = (f'<div class="lpick" style="font-size:{pf}px">{esc(st["picker"])}</div>' if st.get("picker") else "")
        send = f'<span class="lsend" style="background:var({"--accent" if last else "--before"})">↑</span>'
        parts.append(f'<div class="lstep">{head}<div class="lbox{" lbest" if last else ""}" style="font-size:{fs}px">'
                     f'{_ladder_text(st["text"])}<div class="lbar">{foot}{send}</div></div></div>')
    # height 0 until the script measures the room the page body really has (the chart page's estimate runs long)
    return (f'<div class="ladder" data-max="{round((m.get("max_size") or 30) * k)}" data-pad="{round(22 * k)}" style="height:0;gap:{round(22 * k)}px">'
            f'{"".join(parts)}</div>{LADDER_JS}')


# After the web fonts load (the title's height changes with them), grow the prompt type (one size for every box) until the steps fill the page or hit max_size; spare room widens the gaps (up to 2.4x), the rest centres the steps.
LADDER_JS = """<script>(document.fonts?document.fonts.ready:Promise.resolve()).then(function(){document.querySelectorAll('.ladder:not([data-done])').forEach(function(L){L.dataset.done=1;
var P=L.parentElement;if(P&&P.clientHeight){L.style.height=(P.clientHeight-parseFloat(L.dataset.pad||0))+'px'}
var bs=L.querySelectorAll('.lbox'),f=parseFloat(bs[0].style.fontSize),mx=+L.dataset.max;
if(L.scrollHeight>L.clientHeight+1){var pg=L.closest('.page');if(pg)pg.dataset.overflow='1'}
function set(v){bs.forEach(function(b){b.style.fontSize=v+'px'})}
while(f<mx){set(f+1);if(L.scrollHeight>L.clientHeight+1){set(f);break}f++}
var st=L.children,n=0,used=0;for(var i=0;i<st.length;i++){if(st[i].classList.contains('lstep')){n++;used+=st[i].offsetHeight}}
var g=parseFloat(L.style.gap),spare=L.clientHeight-used-g*(n-1);if(n>1&&spare>0){L.style.gap=Math.min(g*2.4,g+spare/(n-1))+'px'}
L.style.justifyContent='center'})});</script>"""


def tiles(m: dict, big: bool) -> str:
    """Numbered tile grid (Neo Kim's "40 ways to scale a system", 4.9x his median, bookmarks 15.2x): every item is a tile
    with its term on top, its number big in the middle and a short plain gloss under it, numbered in the given order.
    A checkerboard of two quiet fills gives the rhythm; "highlight" tiles get the gold number and border. Fills the chart
    page's body; a tile whose words don't fit is a fit problem (cut words or raise cols, never shrink the type)."""
    k = m.get("_k") or 1
    items = m["items"]
    n = len(items)
    cols = int(m.get("cols") or (8 if n >= 36 else 6 if n >= 24 else 4 if n >= 12 else 3))
    rows = math.ceil(n / cols)
    tf, nf, gf = round((m.get("term") or 17) * k), round((m.get("num") or 44) * k), max(15, round((m.get("gloss") or 15) * k))
    gap = round((m.get("gap") or 10) * k)
    icons = [_data_uri(p) for p in m.get("line_icons") or []]   # one logo per gloss line, so every line says whose name it is
    cells = []
    for i, it in enumerate(items):
        tone = "ton" if it.get("highlight") else ("ta" if (i // cols + i % cols) % 2 == 0 else "tb")
        cells.append(f'<div class="tile {tone}" data-term="{esc(it["term"])}" style="padding:{round(12 * k)}px {round(8 * k)}px">'
                     f'<div class="tterm" style="font-size:{tf}px">{esc(it["term"])}</div>'
                     f'<div class="tnum" style="font-size:{nf}px">{i + 1}</div>'
                     + (f'<div class="tgloss tlines" style="font-size:{gf}px">' + "".join(
                         f'<div class="tline"><img src="{icons[j]}" style="width:{round(gf * 1.15)}px;height:{round(gf * 1.15)}px">'
                         f'<span>{esc(ln)}</span></div>' for j, ln in enumerate(str(it.get("gloss", "")).split(chr(10)))) + '</div>'
                      if icons else f'<div class="tgloss" style="font-size:{gf}px">{esc(it.get("gloss", "")).replace(chr(10), "<br>")}</div>')
                     + '</div>')
    return (f'<div class="tiles" style="grid-template-columns:repeat({cols},minmax(0,1fr));grid-template-rows:repeat({rows},minmax(0,1fr));'
            f'gap:{gap}px">{"".join(cells)}</div>')


MODULES = {"bars": bars, "line": line, "pairs": pairs, "stat": stat, "steps": steps,
           "orbit": orbit, "grid": grid, "ceiling": ceiling, "minis": minis, "row": row, "quadrant": quadrant, "leaderboard": leaderboard, "ladder": ladder, "tiles": tiles}


def module(m: dict, big: bool) -> str:
    if m.get("type") not in MODULES:
        raise SystemExit(f"unknown module type {m.get('type')!r}; have {', '.join(MODULES)}")
    inner = MODULES[m["type"]](m, big)
    return inner + (f'<div class="src">Source: {esc(m["source"])}</div>' if m.get("source") else "")


# ---- pages ---------------------------------------------------------------------------------------------------------

def take(spec: dict) -> str:
    t = spec.get("takeaway") or {}
    if not t:
        return ""
    words = esc(t.get("line", "")) + (f'<br><span>{esc(t["accent"])}</span>' if t.get("accent") else "")
    if t.get("visual"):
        return f'<div class="take withvis"><div class="tw">{words}</div><div class="tv">{module(t["visual"], False)}</div></div>'
    return f'<div class="take">{words}</div>'


def foot(spec: dict, right: str) -> str:
    return f'<div class="foot"><b>{esc(spec.get("byline") or default_byline())}</b><span>{right}</span></div>'


def onepager_height(spec: dict) -> int:
    """"square" (default) is 1080x1350, 4:5: the charts-only page Sid picked as cleanest (2026-11-29). "tall" is 1080x1620
    (2:3) and only for a page that genuinely needs the room; drawn visuals made pages harder to read, not better.
    A "layout": "chart" page may set its own "page": [width, height] (the quadrant posts run 2048 wide so people can zoom)."""
    if spec.get("layout") == "chart" and spec.get("page"):
        return int(spec["page"][1])
    return {"tall": 1620, "square": H}.get(spec.get("onepager_size", "square"), H)


def onepager_width(spec: dict) -> int:
    return int(spec["page"][0]) if spec.get("layout") == "chart" and spec.get("page") else W


def chartpage(spec: dict, mods: list[dict]) -> str:
    """"layout": "chart": one chart fills the page, as the quadrant posts do: a small title top-left, the handle small
    top-right, a one-line dek, the chart, and one small grey source line at the foot. No kick, no takeaway: the question
    and the hook go in the post text. Sizes scale with the page width; the chart takes whatever height is left."""
    pw, ph = onepager_width(spec), onepager_height(spec)
    k = pw / W
    side, top, bot = round(spec["side"] * k) if spec.get("side") else max(84, round(60 * k)), round(48 * k), round(36 * k)
    tf, hf, df, sf = round((spec.get("title_size") or 27) * k), max(15, round(13 * k)), max(17, round(14 * k)), max(15, round(10.5 * k))
    cw = pw - 2 * side
    t_lines = len(str(spec["title"]).split("\n"))
    d_lines = max(1, math.ceil(len(spec.get("dek", "")) * df * .5 / cw)) if spec.get("dek") else 0
    srcs = " · ".join(spec.get("sources") or [])
    s_lines = math.ceil((len(srcs) + 8) * sf * .5 / cw) if srcs else 0
    used = top + bot + t_lines * tf * 1.08 + (d_lines * df * 1.4 + round(10 * k) if d_lines else 0) + round(16 * k) \
        + (s_lines * sf * 1.45 + round(12 * k) if s_lines else 0)
    chart_h = int(ph - used + 12)          # measured: the estimate above runs a little long at 2048; never let flex shrink the svg
    body = "".join(module({**m, "_w": cw, "_k": k, "height": m.get("height") or chart_h}, False) for m in mods)
    return (f'<div class="page onepager chartpage" style="width:{pw}px;height:{ph}px;padding:{top}px {side}px {bot}px">'
            f'<div class="chead">'
            + (f'<div class="cbig" style="font-size:{round(t_lines * tf * 1.08 * 1.3)}px">{esc(spec["big"])}</div>' if spec.get("big") else "")
            + f'<h1 style="font-size:{tf}px;line-height:1.08;letter-spacing:-.02em{";flex:1" if spec.get("big") else ""}">{esc(spec["title"])}</h1>'
            f'<div class="handle" style="font-size:{hf}px;padding-top:{round(4 * k)}px">{esc(spec.get("handle") or spec.get("byline") or default_handle())}</div></div>'
            + (f'<p class="dek" style="font-size:{df}px;margin-top:{round(10 * k)}px;max-width:none">{esc(spec["dek"])}</p>' if spec.get("dek") else "")
            + f'<div class="cbody" style="margin-top:{round(16 * k)}px">{body}</div>'
            + (f'<div class="csrc" style="font-size:{sf}px;margin-top:{round(12 * k)}px">Source: {esc(srcs)}</div>' if srcs else "") + "</div>")


def onepager(spec: dict) -> str:
    mods = [m for m in spec.get("modules", []) if m.get("onepager", True)]
    if spec.get("layout") == "chart":
        return chartpage(spec, mods)
    body = "".join((f'<div class="lab">{esc(m["label"])}</div>' if m.get("label") else '<div style="height:56px"></div>') + module(m, False) for m in mods)
    srcs = " · ".join(spec.get("sources") or [])
    ph = onepager_height(spec)
    return (f'<div class="page onepager{" tall" if ph > H else ""}" style="height:{ph}px"><div class="kick">{esc(spec.get("kick", ""))}</div><h1>{esc(spec["title"])}</h1>'
            + (f'<p class="dek">{esc(spec["dek"])}</p>' if spec.get("dek") else "") + body + take(spec)
            + foot(spec, f"Sources: {esc(srcs)}" if srcs else "") + "</div>")


def carousel(spec: dict) -> list[str]:
    mods = [m for m in spec.get("modules", []) if m.get("carousel", True)]
    n = 1 + len(mods) + 1
    out = [f'<div class="page carousel cover"><div class="kick">{esc(spec.get("kick", ""))}</div><div class="body"><h1>{esc(spec["title"])}</h1>'
           + (f'<p class="dek">{esc(spec["dek"])}</p>' if spec.get("dek") else "") + "</div>" + foot(spec, f"1 / {n} &nbsp;→") + "</div>"]
    for i, m in enumerate(mods, 2):
        out.append(f'<div class="page carousel slide big"><div class="kick">{esc(m.get("label") or spec.get("kick", ""))}</div>'
                   + (f'<h2>{esc(m["title"])}</h2>' if m.get("title") else "")
                   + f'<div class="body"><div class="mod">{module(m, True)}'
                   + (f'<p class="note">{esc(m["note"])}</p>' if m.get("note") else "") + "</div></div>" + foot(spec, f"{i} / {n}") + "</div>")
    srcs = "".join(f"<div>{esc(s)}</div>" for s in spec.get("sources") or [])
    kw = (f'<div class="kw">Comment <span>{esc(spec["keyword"])}</span>' + (f' {esc(spec["where"])}' if spec.get("where") else "") + "</div>"
          if spec.get("keyword") else (f'<div class="kw">{esc(spec["where"])}</div>' if spec.get("where") else ""))
    out.append(f'<div class="page carousel close"><div class="kick">{esc(spec.get("kick", ""))}</div><div class="mid">{take(spec)}{kw}</div>'
               + (f'<div class="srcs"><b>Sources</b>{srcs}</div>' if srcs else "") + foot(spec, f"{n} / {n}") + "</div>")
    return out


# ---- rendering -----------------------------------------------------------------------------------------------------

class Render:
    def __init__(self, palette: str):
        palettes = _palettes_dir()
        f = palettes / f"{palette}.json"
        if not f.is_file():
            sys.exit(f"no palette {palette!r} in {palettes} (have: {', '.join(p.stem for p in sorted(palettes.glob('*.json')))})")
        p = json.loads(f.read_text(encoding="utf-8"))
        tokens = ";".join(f"--{k}:{p[k]}" for k in ("bg", "ink", "sub", "faint", "rule", "before", "accent"))
        self.palette = palette
        self.head = (f'<!doctype html><html><head><meta charset="utf-8">{FONTS}<style>:root{{{tokens}}}{CSS}'
                     f'@page{{size:{W}px {H}px;margin:0}}</style></head><body>')
        self.chrome = find_chrome()

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([self.chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                               "--virtual-time-budget=6000", *args], capture_output=True, text=True)

    def fit(self, pages: list[str], work: Path) -> list[dict]:
        h = work / "fit-check.html"
        h.write_text(self.head + "".join(pages) + FIT_JS + "</body></html>", encoding="utf-8")
        dom = self._run("--dump-dom", h.as_uri()).stdout
        tags = re.findall(r'<div class="page [^"]*"[^>]*>', dom)
        base = "text runs past the page or its side margins (or a number outgrows its column); cut words, stack the module or shorten the label"
        out = []
        for i, t in enumerate(tags, 1):
            if 'data-overflow="1"' in t:
                why = re.search(r'data-why="([^"]*)"', t)
                out.append({"page": i, "problem": html.unescape(why.group(1)) if why else base})
        if "data-fitted" not in dom:
            out.append({"page": 0, "problem": "fit check did not run (font or Chrome problem)"})
        return out

    def shoot(self, pages: list[str], out: Path, prefix: str, pdf: str | None, ph: int = H, pw: int = W) -> list[Path]:
        src, png = out / "source", out / "png"
        src.mkdir(parents=True, exist_ok=True); png.mkdir(parents=True, exist_ok=True)
        for old in png.glob(f"{prefix}-*.png"):
            old.unlink()
        files = []
        for i, body in enumerate(pages, 1):
            h, p = src / f"{prefix}-{i:02d}.html", png / f"{prefix}-{i:02d}.png"
            h.write_text(self.head + body + "</body></html>", encoding="utf-8")
            raw = p.with_name(p.stem + ".raw.png")       # shoot taller and crop: some headless builds give a short viewport
            self._run("--force-device-scale-factor=1", f"--window-size={pw},{ph + 200}", f"--screenshot={raw}", h.as_uri())
            if not raw.is_file():
                raise SystemExit(f"render failed: {p}")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-vf", f"crop={pw}:{ph}:0:0", str(p)], check=True)
            raw.unlink(); files.append(p)
        if pdf:
            allh = src / "all.html"
            allh.write_text(self.head + "".join(pages) + "</body></html>", encoding="utf-8")
            self._run("--no-pdf-header-footer", f"--print-to-pdf={out / (pdf + '.pdf')}", allh.as_uri())
        if len(files) > 1:
            cols = min(4, len(files)); rows = math.ceil(len(files) / cols)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(png / f"{prefix}-%02d.png"), "-vf",
                            f"scale=432:540,tile={cols}x{rows}:padding=8:color=0x333333", "-frames:v", "1", str(out / "contact-sheet.png")], check=True)
        return files

    def render(self, spec: dict, out: Path, form: str, pdf: str | None) -> dict:
        info: dict = {"palette": self.palette, "warnings": [], "fit_problems": []}
        mods = spec.get("modules") or []
        one = [m for m in mods if m.get("onepager", True)]
        if form in ("onepager", "both") and len(one) > 3:
            info["warnings"].append(f"one-pager has {len(one)} modules; Sid's rule is one hero chart, at most one comparison row and one takeaway")
        if form in ("carousel", "both") and 2 + len([m for m in mods if m.get("carousel", True)]) > 10:
            raise SystemExit("carousel would pass 10 slides (our posting limit); drop modules or mark some \"carousel\": false")
        for f, build in (("onepager", lambda: [onepager(spec)]), ("carousel", lambda: carousel(spec))):
            if form not in (f, "both"):
                continue
            pages, d = build(), out / f
            (d / "source").mkdir(parents=True, exist_ok=True)
            problems = [{**p, "form": f} for p in self.fit(pages, d / "source")]
            files = self.shoot(pages, d, "onepager" if f == "onepager" else "slide", pdf if f == "carousel" else None,
                               onepager_height(spec) if f == "onepager" else H, onepager_width(spec) if f == "onepager" else W)
            info["nudged"] = [{"label": html.unescape(l), "px": int(n)} for page in pages
                              for n, l in re.findall(r'data-moved="(\d+)" data-label="([^"]*)"', page) if int(n) > 0]
            info["fit_problems"] += problems
            info[f] = {"files": [{"path": str(p.relative_to(out)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files],
                       "pdf": f"{f}/{pdf}.pdf" if f == "carousel" and pdf and (d / f"{pdf}.pdf").is_file() else None,
                       "alt": (spec.get("alt") or {}).get(f)}
        out.mkdir(parents=True, exist_ok=True)
        (out / "render.json").write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
        return info


FIXTURE = {
    "kick": "Fixture", "title": "Same model.\nTwice the score.", "dek": "A fixture for the self-test.",
    "modules": [
        {"type": "bars", "label": "Tasks solved of 50", "title": "One model, two harnesses", "rows": [{"name": "General", "value": 17}, {"name": "Built for code", "value": 34, "highlight": True}], "max": 50, "source": "x"},
        {"type": "pairs", "label": "Two more", "title": "Pairs", "items": [{"who": "A", "before": "52.8%", "after": "66.5%"}, {"who": "B", "before": "275s", "after": "77s"}]},
        {"type": "line", "onepager": False, "title": "A line", "points": [{"x": "2022", "y": 3}, {"x": "2023", "y": 9}, {"x": "2024", "y": 30}], "unit": "%"},
        {"type": "steps", "onepager": False, "title": "Steps", "items": [{"name": "One", "note": "a"}, {"name": "Two"}, {"name": "Three"}, {"name": "Four"}], "highlight": 1},
        {"type": "stat", "onepager": False, "title": "Stat", "value": "4x", "line": "the cost"}],
    "takeaway": {"line": "The model sets the ceiling.", "accent": "The harness decides how much of it you get."},
    "sources": ["s1", "s2"]}


QUAD_FIXTURE = {
    "layout": "chart", "title": "Which jobs\nfit where?", "dek": "A fixture for the self-test.", "handle": "@handle", "sources": ["s1", "s2"],
    "modules": [{"type": "quadrant", "height": 900,
                 "x": {"min": 0, "max": .5, "cross": .14, "ticks": [0, .1, .2, .3, .4, .5], "low": "← Less", "high": "More →", "cross_label": "median .14"},
                 "y": {"min": 30000, "max": 260000, "scale": "log", "cross": 50980, "ticks": [[40000, "$40k"], [100000, "$100k"]],
                       "low": "↓ Lower pay", "high": "↑ Higher pay", "cross_label": "median $50,980"},
                 "corners": {"tl": "a", "tr": "b", "bl": "c", "br": "d"},
                 "points": [{"label": "Software developers", "x": .278, "y": 135980}, {"label": "Pharmacists", "x": .278, "y": 140910},
                            {"label": "Roofers", "x": .009, "y": 55440}, {"label": "Cashiers", "x": .298, "y": 32880},
                            {"label": "Housekeepers", "x": .008, "y": 35510}, {"label": "Translators", "x": .492, "y": 60170, "highlight": True}]}]}


TILE_FIXTURE = {
    "layout": "chart", "big": "40", "title": "Ways to\nscale a system", "title_size": 46, "side": 40, "dek": "A fixture for the self-test.",
    "handle": "@handle", "sources": ["s1"],
    "modules": [{"type": "tiles", "items": [{"term": f"Term {i}", "gloss": "a short plain gloss", "highlight": i == 7} for i in range(40)]}]}


def self_test() -> int:
    try:
        r = Render("gold")
    except SystemExit as exc:
        print(json.dumps({"passed": True, "skipped": str(exc)}))
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        info = r.render(FIXTURE, Path(tmp) / "a", "both", "fx")
        crowded = {**FIXTURE, "modules": [{**m, "onepager": True} for m in FIXTURE["modules"]] * 2}
        bad = r.render(crowded, Path(tmp) / "b", "onepager", None)
        quad = r.render(QUAD_FIXTURE, Path(tmp) / "q", "onepager", None)
        piled = {**QUAD_FIXTURE, "modules": [{**QUAD_FIXTURE["modules"][0],
                 "points": [{"label": f"Label number {i}", "x": .3, "y": 80000} for i in range(12)]}]}
        jam = r.render(piled, Path(tmp) / "j", "onepager", None)
        tile = r.render(TILE_FIXTURE, Path(tmp) / "t", "onepager", None)
        wordy = {**TILE_FIXTURE, "modules": [{"type": "tiles", "items": [{"term": "Term", "gloss": "a gloss far too long to ever fit inside one small tile of this grid at all, however the words happen to wrap, line after line after line"}] * 40}]}
        spill = r.render(wordy, Path(tmp) / "w", "onepager", None)
        ok = (not info["fit_problems"] and len(info["carousel"]["files"]) == 7 and info["carousel"]["pdf"]
              and len(info["onepager"]["files"]) == 1 and bad["fit_problems"] and bad["warnings"]
              and not quad["fit_problems"] and jam["fit_problems"] and not tile["fit_problems"] and spill["fit_problems"])
        print(json.dumps({"passed": bool(ok), "fit": info["fit_problems"], "crowded_caught": bad["fit_problems"][:1],
                          "quadrant_fit": quad["fit_problems"], "quadrant_pileup_caught": jam["fit_problems"][:1],
                          "tiles_fit": tile["fit_problems"], "tiles_spill_caught": spill["fit_problems"][:1]}))
    return 0 if ok else 1


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec"); ap.add_argument("--out", required=True)
    ap.add_argument("--as", dest="form", choices=["onepager", "carousel", "both"], default="both")
    ap.add_argument("--palette", default=None, help="gold (B, default), mono (A) or light (trial)"); ap.add_argument("--pdf")
    a = ap.parse_args()
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    info = Render(a.palette or spec.get("palette") or "gold").render(spec, Path(a.out).resolve(), a.form, a.pdf)
    print(json.dumps({"ok": not info["fit_problems"], **info}, ensure_ascii=False, indent=1))
    return 1 if info["fit_problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
