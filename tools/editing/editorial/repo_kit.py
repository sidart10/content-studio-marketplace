#!/usr/bin/env python3
"""Series graphics kit for "Open Source You Should Know" (series id trending-repos, issue #70): the shared scenes every
repo episode fills from data, in look A (editorial-v1-9x16 paper, ink, brand blue, Inter), cued on the episode's
narration words.

Generalised from the approved pilot. An episode writes one JSON file; nothing here is per-episode code. Kit doc
and example episodes live under the active brand's editorial-v1-9x16 style kit (`kits/open-source-you-should-know/kit.md`).

Kit scenes (the `kit` field of a scene):
  repo-card   owner / name header, the name big, the one-line, pills (licence, free, open source), up to 4 platform
              or host cards with real logos
  stats       star counter that rides a dated growth line (or a plain counter), up to 2 chips
  terminal    install and run lines typed into a terminal window, output lines, a note chip
  flow        the laptop-boundary stage: nodes inside "Your computer", services outside it, links that carry a
              packet on their word (dashed when optional); the series' recurring device
  quotes      one or two real quote cards (avatar or platform mark, name, handle, date, quote, a phrase marked on
              its word, a metric) with the sources on screen
  close       comment box typing the keyword on the spoken word, DM card with the github.com link, follow card;
              top stage only (y 0-860), the twin goes under it
  The cover is not drawn here: `cover` prints the design-video-thumbnail route the pilot's approved cover used.

Cues: a number (seconds on the narration timeline) or "LINE:word[#nth][+/-offset]", e.g. "4:free", "6:notes#1",
"8:private-0.08", read from the episode's timing.json (lines[].words[] {w, t_s}; LINE counts from 1; words compare
lower-case with outer punctuation stripped). Scene times are local: each scene subtracts its own start.

    python3 -m tools.editing.editorial.repo_kit build  <episode.json> [--out DIR] [--only id,id]
    python3 -m tools.editing.editorial.repo_kit check  <episode.json> [--out DIR]          # layout probe, every 0.2 s
    python3 -m tools.editing.editorial.repo_kit stills <episode.json> [--out DIR]          # styleframes from the page
    python3 -m tools.editing.editorial.repo_kit render <episode.json> [--out DIR] [--quality draft|looks|delivery]
                                                       [--twin close=<clip.mp4>[@<trim s>]]
    python3 -m tools.editing.editorial.repo_kit sheet  <episode.json> [--out DIR]          # per-scene and kit sheets
    python3 -m tools.editing.editorial.repo_kit scenes <episode.json> [--out DIR]          # scenes.json entries
    python3 -m tools.editing.editorial.repo_kit card   <episode.json> <scene-id>           # critic-facing spec card
    python3 -m tools.editing.editorial.repo_kit critic-prep <episode.json> <scene-id> --against <render.mp4>
                                                       [--against-id ID] [--against-from S --against-to S]
    python3 -m tools.editing.editorial.repo_kit cover  <episode.json>                      # the cover route, dry run
    python3 -m tools.editing.editorial.repo_kit --self-test

DIR defaults to <episode dir>/kit. Renders are free and local (HyperFrames through render_picture's render lock).
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import html
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout

KIT_VERSION = 1
VENDOR = engine_root() / "tools/editing/editorial/assets/kit/vendor"
MONO = engine_root() / "tools/motion/runtime/fonts/JetBrainsMono-Variable.ttf"


def _logos() -> Path:
    return resolve_layout().banks_dir / "third-party-logos"


def __getattr__(name: str):
    if name == "ROOT":
        return engine_root()
    if name == "LOGOS":
        return _logos()
    raise AttributeError(name)
KIT_DOC = "styles/editorial-v1-9x16/kits/open-source-you-should-know/kit.md"
PILOT = ""
KINDS = ("repo-card", "stats", "terminal", "flow", "quotes", "close")
STAGE_H = 860  # hook and close render the top stage only; the twin sits under it (pilot gen_scenes.with_twin)

# ------------------------------------------------------------------ look A (the pilot's make_custom.py CSS, extended)
CSS = """
@font-face { font-family: Inter; src: url("assets/Inter-Variable.ttf"); font-weight: 100 900; font-display: block; }
@font-face { font-family: Mono; src: url("assets/JetBrainsMono-Variable.ttf"); font-weight: 100 800; font-display: block; }
* { margin:0; padding:0; box-sizing:border-box; }
:root { --paper:#FAFAF8; --ink:#191714; --sub:#6F685E; --acc:#5B8CFF; --accd:#2F5FE0; --accsoft:rgba(91,140,255,.16); --line:#E4E1DA; --card:#fff; }
html, body { width:1080px; height:1920px; overflow:hidden; background:var(--paper); }
#root { position:relative; width:1080px; height:1920px; overflow:hidden; background:var(--paper); font-family:Inter, sans-serif; color:var(--ink); letter-spacing:-0.02em; }
#cam { position:absolute; left:0; top:0; width:1080px; height:1920px; transform-origin:540px 760px; }
.abs { position:absolute; }
.o0 { opacity:0; }
.card { position:absolute; background:var(--card); border:3px solid var(--line); border-radius:28px; box-shadow:0 10px 30px rgba(25,23,20,.06); }
.lap { position:absolute; border:6px solid var(--ink); border-radius:26px; background:#fff; }
.lapbase { position:absolute; height:22px; border:6px solid var(--ink); border-top:none; border-radius:0 0 22px 22px; }
.label { position:absolute; font-weight:800; font-size:40px; text-align:center; white-space:nowrap; }
.src { position:absolute; left:0; right:0; text-align:center; font-weight:600; font-size:28px; color:var(--sub); white-space:nowrap; }
.title { position:absolute; left:0; right:0; text-align:center; font-weight:800; font-size:76px; letter-spacing:-0.035em; line-height:1.02; white-space:nowrap; }
.sub { position:absolute; left:0; right:0; text-align:center; font-weight:500; font-size:32px; color:var(--sub); white-space:nowrap; }
.pill { position:absolute; font-weight:700; font-size:30px; padding:12px 22px; border-radius:999px; background:var(--ink); color:#fff; white-space:nowrap; }
.prow { position:absolute; left:0; right:0; display:flex; justify-content:center; gap:20px; }
.prow .pl { font-weight:700; font-size:36px; padding:14px 28px; border-radius:999px; white-space:nowrap; }
.pl.accent { background:var(--acc); color:#fff; } .pl.ink { background:var(--ink); color:#fff; }
.pl.outline { background:#fff; color:var(--ink); border:3px solid var(--line); }
.logo { border-radius:22px; background-size:cover; background-position:center; flex:none; }
.tx { }
"""

JS_HEAD = ("window.__timelines = window.__timelines || {};const tl = gsap.timeline({ paused: true });"
           "const OUT='expo.out', IO='power3.inOut';"
           "function rise(e,t,d){if(t<0.5){gsap.set(e,{opacity:1});return;}tl.fromTo(e,{opacity:0,y:60,filter:'blur(10px)'},{opacity:1,y:0,filter:'blur(0px)',duration:d||0.45,ease:OUT,immediateRender:false},t);}"
           "function pop(e,t,d){if(t<0.5){gsap.set(e,{opacity:1});return;}tl.fromTo(e,{opacity:0,scale:0.8},{opacity:1,scale:1,duration:d||0.35,ease:OUT,immediateRender:false},t);}"
           "function stamp(e,t){if(t<0.5){gsap.set(e,{opacity:1});return;}tl.fromTo(e,{opacity:0,scale:1.5},{opacity:1,scale:1,duration:0.18,ease:OUT,immediateRender:false},t);}"
           "function fade(e,t,d,o){tl.to(e,{opacity:(o===undefined?0:o),duration:d||0.3,ease:'power3.out'},t);}")

GH_MARK = ('<svg width="{s}" height="{s}" viewBox="0 0 16 16"><path fill="#191714" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 '
           '5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52'
           '-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82'
           '-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1'
           '.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46'
           '.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>')
GLYPHS = {  # drawn marks for a node with no logo in the kit (ink outline, look A); never a stand-in for a real logo
    "globe": '<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#191714" stroke-width="4"><circle cx="32" cy="32" r="26"/><ellipse cx="32" cy="32" rx="11" ry="26"/><line x1="6" y1="32" x2="58" y2="32"/><path d="M11 18h42M11 46h42"/></svg>',
    "doc": '<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#191714" stroke-width="4" stroke-linejoin="round"><path d="M14 6h26l12 12v40H14z"/><path d="M40 6v12h12"/><path d="M22 32h22M22 41h22M22 50h14" stroke="#5B8CFF"/></svg>',
    "engine": '<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#191714" stroke-width="4" stroke-linejoin="round"><rect x="8" y="12" width="48" height="40" rx="8"/><path d="M18 26l8 6-8 6M30 40h14" stroke="#5B8CFF"/></svg>',
    "chart": '<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#191714" stroke-width="4" stroke-linecap="round"><path d="M8 56h48"/><path d="M14 46l12-12 9 7 17-19" stroke="#5B8CFF"/></svg>',
    "chat": '<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#191714" stroke-width="4" stroke-linejoin="round"><path d="M8 12h48v32H28l-12 10V44H8z"/><path d="M18 24h28M18 33h18" stroke="#5B8CFF"/></svg>',
    "key": '<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#191714" stroke-width="4" stroke-linecap="round"><circle cx="22" cy="32" r="12"/><path d="M34 32h24M50 32v10M42 32v7"/></svg>',
}


class KitError(Exception):
    pass


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def mark(s: str) -> str:
    """*word* -> accent em, the builder's convention."""
    return re.sub(r"\*([^*]+)\*", r'<em style="font-style:normal;color:var(--accd)">\1</em>', esc(s))


def plain(s: str) -> str:
    return str(s).replace("*", "")


def r3(x: float) -> float:
    return round(float(x), 3)


# ------------------------------------------------------------------ text measuring (PIL when present, else a ratio)
_FONTS: dict = {}


def text_w(text: str, size: float, weight: int = 800, tracking_em: float = -0.02, mono: bool = False) -> float:
    if mono:
        return 0.6 * size * len(text)  # JetBrains Mono: every advance is 600/1000 em
    try:
        from PIL import ImageFont
        key = (round(size), weight)
        if key not in _FONTS:
            f = ImageFont.truetype(str(VENDOR / "Inter-Variable.ttf"), round(size))
            f.set_variation_by_axes([32 if size >= 32 else max(14, size), weight])
            _FONTS[key] = f
        w = _FONTS[key].getlength(text)
    except Exception:  # noqa: BLE001 - no Pillow: a conservative width ratio for Inter
        w = len(text) * size * (0.62 if weight >= 700 else 0.56)
    return w + tracking_em * size * len(text)


def fit_size(text: str, max_w: float, start: float, floor: float, weight: int = 800, tracking_em: float = -0.02,
             mono: bool = False) -> float:
    s = start
    while s > floor and text_w(text, s, weight, tracking_em, mono) > max_w:
        s -= 1
    if text_w(text, s, weight, tracking_em, mono) > max_w:
        raise KitError(f"text too long to fit {max_w:.0f}px even at {floor}px: {text!r}")
    return s


def wrap_lines(text: str, size: float, max_w: float, weight: int = 600) -> list[str]:
    words, lines, cur = plain(text).split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if cur and text_w(trial, size, weight, -0.01) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------------ cues
WORD_STRIP = ".,?!:;\"'()[]“”‘’…"
CUE_RE = re.compile(r"^(\d+):(.+?)(?:#(\d+))?([+-]\d+(?:\.\d+)?)?$")


def norm_word(w: str) -> str:
    return w.strip().strip(WORD_STRIP).lower()


class Cues:
    def __init__(self, timing: dict):
        self.words = [(i, norm_word(w["w"]), float(w["t_s"])) for i, line in enumerate(timing["lines"], 1)
                      for w in line["words"]]
        self.lines = timing["lines"]

    def at(self, cue) -> float:
        if cue is None:
            raise KitError("missing cue")
        if isinstance(cue, (int, float)):
            return float(cue)
        if isinstance(cue, dict):
            line, word, nth, off = int(cue["line"]), str(cue["word"]), int(cue.get("nth", 0)), float(cue.get("off", 0))
        else:
            m = CUE_RE.match(str(cue).strip())
            if not m:
                raise KitError(f"cue {cue!r}: use seconds or LINE:word[#nth][+/-offset], e.g. \"4:free\" or \"8:private-0.08\"")
            line, word, nth, off = int(m.group(1)), m.group(2), int(m.group(3) or 0), float(m.group(4) or 0)
        hits = [t for (l, w, t) in self.words if l == line and w == norm_word(word)]
        if len(hits) <= nth:
            near = [w for (l, w, _) in self.words if l == line]
            raise KitError(f"cue {cue!r}: line {line} has {len(hits)} '{norm_word(word)}' (words: {' '.join(near[:40])})")
        return hits[nth] + off

    def line_span(self, n: int) -> tuple[float, float]:
        ln = self.lines[n - 1]
        return float(ln["start_s"]), float(ln.get("end_s", ln["start_s"] + ln.get("dur_s", 0)))


# ------------------------------------------------------------------ assets
class Assets:
    def __init__(self, scene_dir: Path, base: Path):
        self.dir, self.base = scene_dir / "assets", base
        self.dir.mkdir(parents=True, exist_ok=True)

    def logo(self, ref: str) -> str:
        """A logo-kit slug (its -tile.png) or a path relative to the episode file. Returns the page-relative src."""
        p = Path(ref)
        src = (_logos() / ref / f"{ref}-tile.png") if "/" not in ref and not p.suffix else (self.base / p)
        if not src.is_file():
            raise KitError(f"logo {ref!r}: no file at {src} (a slug in workspace/4-Resources/third-party-logos, or a path)")
        name = re.sub(r"[^a-z0-9.-]", "-", src.name.lower())
        shutil.copy2(src, self.dir / name)
        return f"assets/{name}"


def glyph(name: str, size: int) -> str:
    if name not in GLYPHS:
        raise KitError(f"glyph {name!r}: one of {', '.join(GLYPHS)}")
    return GLYPHS[name].replace("{s}", str(size))


def mark_html(node: dict, assets: Assets, size: int, radius: int = 22) -> str:
    if node.get("logo"):
        return (f'<div class="logo" style="width:{size}px;height:{size}px;border-radius:{radius}px;'
                f'background-image:url({assets.logo(node["logo"])})"></div>')
    if node.get("glyph"):
        return f'<div style="width:{size}px;height:{size}px;flex:none">{glyph(node["glyph"], size)}</div>'
    return ""


# ------------------------------------------------------------------ page
def page(scene_dir: Path, dur: float, body: str, js: str, css: str = "", mono: bool = False, push: float = 1.06) -> None:
    head = ('<!doctype html><html lang="en" data-resolution="portrait"><head><meta charset="UTF-8"/>'
            '<meta name="viewport" content="width=1080, height=1920"/><script src="assets/gsap.min.js"></script>'
            f'<style>{CSS}{css}</style></head><body>')
    root = (f'<div id="root" data-composition-id="main" data-start="0" data-duration="{dur:.3f}" data-width="1080" data-height="1920">'
            f'<div id="cam" class="clip" data-start="0" data-duration="{dur:.3f}" data-track-index="0">{body}</div></div>')
    script = (f"<script>{JS_HEAD}tl.fromTo('#cam',{{scale:{push}}},{{scale:1,duration:{dur:.3f},ease:'power1.out'}},0);"
              + js + "window.__timelines['main']=tl;tl.seek(0);</script></body></html>")
    (scene_dir / "assets").mkdir(parents=True, exist_ok=True)
    from tools.motion.runtime.gsap_resolver import resolve_gsap_script
    _gsap_path, _ = resolve_gsap_script(search_roots=[scene_dir, engine_root()])
    if _gsap_path is not None:
        shutil.copy2(_gsap_path, scene_dir / "assets" / "gsap.min.js")
    shutil.copy2(VENDOR / "Inter-Variable.ttf", scene_dir / "assets" / "Inter-Variable.ttf")
    if mono:
        shutil.copy2(MONO, scene_dir / "assets" / MONO.name)
    (scene_dir / "index.html").write_text(head + root + script)


class Scene:
    """One kit scene: its data, its local clock and the strings it puts on screen (for the card and the probe)."""

    def __init__(self, ep: "Episode", data: dict):
        self.ep, self.d = ep, data
        self.id = data["id"]
        self.kind = data["kit"]
        if self.kind not in KINDS:
            raise KitError(f"scene {self.id}: kit {self.kind!r} is not one of {', '.join(KINDS)}")
        self.s0, self.s1 = ep.cues.at(data["start"]), ep.cues.at(data["end"])
        if self.s1 - self.s0 < 1.0:
            raise KitError(f"scene {self.id}: {self.s1 - self.s0:.2f} s is too short")
        self.dur = r3(self.s1 - self.s0)
        self.copy: list[str] = []
        self.beats: list[dict] = []

    def T(self, cue, default=None) -> float:
        """Local time of a cue, kept inside the scene."""
        if cue is None:
            if default is None:
                raise KitError(f"scene {self.id}: missing cue")
            return default
        t = self.ep.cues.at(cue) - self.s0
        if t < -0.05 or t > self.dur + 0.05:
            raise KitError(f"scene {self.id}: cue {cue!r} at {t + self.s0:.2f} s is outside the scene "
                           f"({self.s0:.2f}-{self.s1:.2f} s)")
        return r3(min(max(t, 0.0), self.dur - 0.05))

    def beat(self, cue, what: str) -> None:
        if cue is not None:
            self.beats.append({"at": self.T(cue), "cue": cue if isinstance(cue, str) else f"{cue:.2f} s", "shows": what})

    def say(self, *strings) -> None:
        self.copy += [plain(s) for s in strings if s]


# ------------------------------------------------------------------ scene builders: (body, js, css, mono)
def b_repo_card(sc: Scene, assets: Assets):
    d, repo = sc.d, sc.ep.repo
    owner, name = d.get("owner", repo["owner"]), d.get("repo", repo["name"])
    display = d.get("name", repo.get("display", name))
    line = d.get("line", repo.get("one_line", ""))
    pills = d.get("pills", [])[:4]
    plats = d.get("platforms", [])[:4]
    name_at = sc.T(d.get("name_at"), 0.0)
    if name_at < 1.2:  # named in the first breath: the card opens full, the camera push carries the first second
        name_at = 0.0
    line_at = sc.T(d.get("line_at"), name_at)
    # vertical rhythm, top to bottom, sized from the data (kept above the source line at 1320)
    y = 300
    head_size = fit_size(f"{owner} / {name}", 760, 34, 24, 600, -0.01)
    body = (f'<div class="card" id="rc" style="left:90px;top:{y}px;width:900px;height:0px"></div>'
            f'<div class="abs" id="own" style="left:0;right:0;top:{y + 40}px;display:flex;justify-content:center;align-items:center;gap:16px">'
            f'{GH_MARK.replace("{s}", "46")}<span class="tx" style="font-weight:600;font-size:{head_size}px;color:var(--sub);white-space:nowrap">'
            f'{esc(owner)} / <b style="color:var(--ink);font-weight:800">{esc(name)}</b></span></div>')
    y += 40 + 46 + 44
    nsize = fit_size(display, 820, 150, 84, 800, -0.05)
    body += (f'<div class="abs o0 tx" id="nm" style="left:0;right:0;top:{y}px;text-align:center;font-weight:800;'
             f'font-size:{nsize:.0f}px;letter-spacing:-0.05em;line-height:1;white-space:nowrap">{esc(display)}</div>')
    y += round(nsize * 1.0) + 34
    if line:
        lsz = 38
        lines = wrap_lines(line, lsz, 820, 600)
        if len(lines) > 2:
            lsz, lines = 34, wrap_lines(line, 34, 820, 600)
        if len(lines) > 2:
            raise KitError(f"scene {sc.id}: the one-line runs to {len(lines)} lines; shorten it to two")
        body += (f'<div class="abs o0" id="ln" style="left:0;right:0;top:{y}px;text-align:center;font-weight:600;font-size:{lsz}px;'
                 f'line-height:1.3;color:var(--sub)">' + "".join(f'<div class="tx" style="white-space:nowrap">{esc(l_)}</div>' for l_ in lines)
                 + '</div>')
        y += round(lsz * 1.3 * len(lines)) + 40
    if pills:
        row_w = sum(text_w(plain(p["text"]), 36, 700) + 56 for p in pills) + 20 * (len(pills) - 1)
        if row_w > 860:
            raise KitError(f"scene {sc.id}: pills need {row_w:.0f}px of 860; use fewer or shorter ones")
        body += f'<div class="prow" style="top:{y}px">' + "".join(
            f'<div class="pl tx o0 {p.get("tone", "accent")}" id="p{k}">{esc(plain(p["text"]))}</div>' for k, p in enumerate(pills)) + '</div>'
        y += 36 + 28 + 6 + 44
    card_h = y - 300
    js = f"tl.set('#rc',{{height:{card_h}}},0);gsap.set('#rc',{{height:{card_h}}});"
    sc.say(f"{owner} / {name}", display, line, *[p["text"] for p in pills])
    js += f"rise('#nm',{name_at},0.5);"
    sc.beat(d.get("name_at"), f"the name {display} rises in the card")
    if line:
        js += f"rise('#ln',{line_at});"
    for k, p in enumerate(pills):
        js += f"stamp('#p{k}',{sc.T(p.get('at'), line_at + 0.3 + 0.25 * k)});"
        sc.beat(p.get("at"), f"pill {plain(p['text'])}")
    if plats:
        y += 50
        if d.get("platforms_label"):
            body += f'<div class="sub tx o0" id="plab" style="top:{y}px;font-weight:600">{esc(d["platforms_label"])}</div>'
            sc.say(d["platforms_label"])
            js += f"rise('#plab',{sc.T(plats[0].get('at'), line_at + 1) - 0.15});"
            y += 60
        n = len(plats)
        gap = 25 if n <= 3 else 20
        w = (900 - gap * (n - 1)) // n if n > 2 else 270
        x0 = 540 - (n * w + gap * (n - 1)) / 2
        nm_size = min(fit_size(p["name"], w - 30, 34, 24, 800) for p in plats)  # one size across the row
        for k, p in enumerate(plats):
            body += (f'<div class="card o0" id="pf{k}" style="left:{x0 + k * (w + gap):.0f}px;top:{y}px;width:{w}px;height:250px;'
                     f'display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px">'
                     f'{mark_html(p, assets, 124, 28)}<b class="tx" style="font-size:{nm_size:.0f}px;white-space:nowrap">{esc(p["name"])}</b></div>')
            js += f"rise('#pf{k}',{sc.T(p.get('at'), line_at + 1 + 0.3 * k)});"
            sc.say(p["name"])
            sc.beat(p.get("at"), f"card {p['name']}")
        y += 250
    if y > 1280:
        raise KitError(f"scene {sc.id}: the card runs to y {y}; trim pills, the one-line or platforms")
    if d.get("source"):
        body += f'<div class="src tx o0" id="src" style="top:1320px;font-size:{fit_size(d["source"], 840, 28, 20, 600):.0f}px">{esc(d["source"])}</div>'
        js += "fade('#src',0.2,0.4,1);"
        sc.say(d["source"])
    return body, js, "", False


def _ease_p2io(t: float) -> float:
    return 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2


def _inv_ease(p: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _ease_p2io(mid) < p else (lo, mid)
    return (lo + hi) / 2


def _clearance(left: float, top: float, w: float, h: float, X: list, Y: list) -> float:
    """Distance from a tag box to the nearest point of the polyline (sampled every 6 px); 0 when it touches."""
    best = 1e9
    for (ax, ay), (bx, by) in zip(zip(X, Y), zip(X[1:], Y[1:])):
        n = max(1, int(math.hypot(bx - ax, by - ay) / 6))
        for i in range(n + 1):
            px, py = ax + (bx - ax) * i / n, ay + (by - ay) * i / n
            dx = max(left - px, 0, px - (left + w))
            dy = max(top - py, 0, py - (top + h))
            best = min(best, math.hypot(dx, dy))
    if left < 100 or left + w > 980:
        best -= 30
    return best


def _days(iso: str) -> int:
    y, m, d = map(int, iso.split("-"))
    import datetime as _dt
    return (_dt.date(y, m, d) - _dt.date(2000, 1, 1)).days


def b_stats(sc: Scene, assets: Assets):
    d = sc.d
    c = d["counter"]
    a, b = float(c.get("from", 0)), float(c["to"])
    if b < a:
        raise KitError(f"scene {sc.id}: counters only go up here ({a} -> {b})")
    pre, suf = c.get("prefix", ""), c.get("suffix", "")
    count_at = sc.T(c.get("at"), 0.3)
    dur = float(sc.T(c["until"]) - count_at) if c.get("until") else float(c.get("dur", 1.8))
    if count_at + dur > sc.dur - 0.4:
        dur = max(0.8, sc.dur - 0.4 - count_at)
    body, js = "", ""
    title = d.get("title")
    if title:
        body += f'<div class="title tx" id="ti" style="top:230px">{mark(title)}</div>'
        sc.say(title)
    if d.get("sub"):
        body += f'<div class="sub tx" id="su" style="top:322px">{esc(d["sub"])}</div>'
        sc.say(d["sub"])
    fmt = lambda v: f"{pre}{int(round(v)):,}{suf}"  # noqa: E731
    nsize = fit_size(fmt(b), 860, 200, 120, 800, -0.05)
    body += (f'<div class="abs tx" id="num" style="left:0;right:0;top:420px;text-align:center;font-weight:800;font-size:{nsize:.0f}px;'
             f'letter-spacing:-0.05em;line-height:1;font-variant-numeric:tabular-nums;white-space:nowrap">{esc(fmt(a))}</div>')
    if c.get("label"):
        body += f'<div class="sub tx o0" id="nl" style="top:{420 + nsize + 24:.0f}px;font-size:44px;font-weight:600">{esc(c["label"])}</div>'
        js += f"rise('#nl',{sc.T(c.get('label_at'), 0.0)});"
        sc.say(c["label"])
    sc.say(fmt(b))
    sc.beat(c.get("at"), f"the number counts {fmt(a)} to {fmt(b)}")
    series = d.get("series") or []
    undated = [ch for ch in d.get("chips", [])[:2] if not ch.get("date")]
    x0, x1, yt = 130, 950, 750
    yb = 1130 if undated else 1220  # the chart takes the room the chips leave
    if series:
        pts = sorted(series, key=lambda p: p["date"])
        vals = [float(p["value"]) for p in pts]
        if any(v2 < v1 for v1, v2 in zip(vals, vals[1:])):
            raise KitError(f"scene {sc.id}: the series must not fall over time (stars only accumulate)")
        if abs(vals[-1] - b) > 1e-6 or abs(vals[0] - a) > 1e-6:
            raise KitError(f"scene {sc.id}: the series must start at the counter's from ({a}) and end at its to ({b})")
        dd = [_days(p["date"]) for p in pts]
        X = [x0 + (x1 - x0) * (q - dd[0]) / max(1, dd[-1] - dd[0]) for q in dd]
        vmax = max(vals) or 1
        Y = [yb - (yb - yt) * v / vmax for v in vals]
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(X, Y))
        area = f"{X[0]:.1f},{yb} " + poly + f" {X[-1]:.1f},{yb}"
        body += (f'<svg class="abs" id="ch" style="left:0;top:0" width="1080" height="1920" viewBox="0 0 1080 1920">'
                 f'<defs><clipPath id="clp"><rect id="clr" x="{x0 - 8}" y="{yt - 40}" width="0" height="{yb - yt + 48}"/></clipPath></defs>'
                 f'<line x1="{x0}" y1="{yb}" x2="{x1}" y2="{yb}" stroke="#E4E1DA" stroke-width="4"/>'
                 f'<g clip-path="url(#clp)"><polygon points="{area}" fill="rgba(91,140,255,.14)"/>'
                 f'<polyline points="{poly}" fill="none" stroke="#191714" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"/></g>'
                 f'<circle id="dot" cx="{X[0]:.1f}" cy="{Y[0]:.1f}" r="13" fill="#5B8CFF" stroke="#fff" stroke-width="3"/></svg>')
        for k, (lab, xx) in enumerate(((pts[0].get("label") or pts[0]["date"], X[0]), (pts[-1].get("label") or pts[-1]["date"], X[-1]))):
            al = "left" if k == 0 else "right"
            pos = f"left:{xx - 6:.0f}px" if k == 0 else f"right:{1080 - xx - 6:.0f}px"
            body += f'<div class="abs tx" style="{pos};top:{yb + 18}px;font-weight:600;font-size:28px;color:var(--sub);text-align:{al};white-space:nowrap">{esc(lab)}</div>'
            sc.say(lab)
        # every dated point is a dot that lands as the tip passes it (the line between two points is only a join);
        # a point with a note also gets its tag
        for k, p in enumerate(pts[1:-1], 1):
            prog = (X[k] - x0) / (x1 - x0)
            t_hit = r3(count_at + dur * _inv_ease(prog))
            body += (f'<svg class="abs o0" id="pd{k}" style="left:{X[k] - 10:.1f}px;top:{Y[k] - 10:.1f}px" width="20" height="20">'
                     f'<circle cx="10" cy="10" r="7" fill="#191714"/></svg>')
            js += f"pop('#pd{k}',{t_hit},0.25);"
            if not p.get("note"):
                continue
            tw, th = text_w(p["note"], 26, 700) + 32, 46
            cands = [(X[k] - tw / 2, Y[k] - 74), (X[k] - tw - 18, Y[k] - 64), (X[k] + 18, Y[k] + 18),
                     (X[k] - tw - 18, Y[k] - 20), (X[k] + 18, Y[k] - 70), (X[k] - tw / 2, Y[k] + 24)]
            left, top = max(cands, key=lambda c: _clearance(c[0], c[1], tw, th, X, Y))  # off the line, not on it
            left = min(max(left, 100), 980 - tw)
            body += (f'<div class="abs tx o0" id="ms{k}" style="left:{left:.0f}px;top:{top:.0f}px;font-weight:700;font-size:26px;'
                     f'padding:6px 16px;border-radius:12px;background:#fff;border:2px solid var(--line);white-space:nowrap">{esc(p["note"])}</div>')
            js += f"pop('#ms{k}',{t_hit},0.3);"
            sc.say(p["note"])
        jx, jy, jv = json.dumps([round(x, 1) for x in X]), json.dumps([round(y, 1) for y in Y]), json.dumps(vals)
        js += (f"(()=>{{const X={jx},Y={jy},V={jv},el=document.getElementById('num'),r=document.getElementById('clr'),"
               f"dot=document.getElementById('dot'),o={{p:0}};"
               f"const at=(p)=>{{const x={x0}+p*({x1}-{x0});let i=0;while(i<X.length-2&&x>X[i+1])i++;"
               f"const f=Math.min(1,Math.max(0,(x-X[i])/((X[i+1]-X[i])||1)));return [x,Y[i]+f*(Y[i+1]-Y[i]),V[i]+f*(V[i+1]-V[i])];}};"
               f"const draw=()=>{{const q=at(o.p);r.setAttribute('width',(q[0]-{x0 - 8}).toFixed(1));dot.setAttribute('cx',q[0].toFixed(1));"
               f"dot.setAttribute('cy',q[1].toFixed(1));el.textContent={json.dumps(pre)}+Math.round(q[2]).toLocaleString('en-US')+{json.dumps(suf)};}};"
               f"tl.to(o,{{p:1,duration:{dur:.3f},ease:'power2.inOut',onUpdate:draw}},{count_at});}})();")
    else:
        js += (f"(()=>{{const o={{v:{a}}},el=document.getElementById('num');tl.to(o,{{v:{b},duration:{dur:.3f},ease:'power3.inOut',"
               f"onUpdate:()=>{{el.textContent={json.dumps(pre)}+Math.round(o.v).toLocaleString('en-US')+{json.dumps(suf)};}}}},{count_at});}})();")
    js += f"tl.to('#num',{{color:'#2F5FE0',duration:0.3}},{r3(count_at + dur - 0.2)});"
    chips = d.get("chips", [])[:2]
    pinned = [ch for ch in chips if ch.get("date")]
    chips = [ch for ch in chips if not ch.get("date")]
    for k, ch in enumerate(pinned):  # a dated claim sits on its date on the curve, with a tick down to the line
        if not series:
            raise KitError(f"scene {sc.id}: a chip with a date needs the series")
        px = x0 + (x1 - x0) * (_days(ch["date"]) - dd[0]) / max(1, dd[-1] - dd[0])
        i = max(0, min(len(X) - 2, next((j for j in range(len(X) - 1) if X[j + 1] >= px), len(X) - 2)))
        py = Y[i] + (Y[i + 1] - Y[i]) * (px - X[i]) / max(1e-6, X[i + 1] - X[i])
        tw = text_w(plain(ch["text"]), 32, 700) + 48
        left = min(max(px - tw / 2, 100), 980 - tw)
        top = py - 150
        body += (f'<div class="abs o0" id="pc{k}"><div class="abs" style="left:{px - 2:.0f}px;top:{top + 60:.0f}px;width:4px;height:{py - top - 60 - 12:.0f}px;background:#191714"></div>'
                 f'<svg class="abs" style="left:{px - 14:.0f}px;top:{py - 14:.0f}px" width="28" height="28"><circle cx="14" cy="14" r="10" fill="#fff" stroke="#5B8CFF" stroke-width="5"/></svg>'
                 f'<div class="pill tx" style="left:{left:.0f}px;top:{top:.0f}px;font-size:32px;padding:10px 24px">{mark(ch["text"])}</div></div>')
        t_tip = count_at + dur * _inv_ease((px - x0) / (x1 - x0))  # never before the line reaches that date
        js += f"stamp('#pc{k}',{r3(max(sc.T(ch.get('at'), count_at + 0.5), t_tip + 0.05))});"
        sc.say(ch["text"])
        sc.beat(ch.get("at"), f"pinned on {ch['date']}: {plain(ch['text'])}")
    if chips:
        cy = (yb + 84) if series else (420 + nsize + 140)
        for k, ch in enumerate(chips):
            body += (f'<div class="pill tx o0" id="ch{k}" style="left:50%;top:{cy + k * 96:.0f}px;transform:translateX(-50%);'
                     f'font-size:40px;padding:14px 28px">{mark(ch["text"])}</div>')
            js += (f"tl.fromTo('#ch{k}',{{opacity:0,y:30,scale:0.9}},{{opacity:1,y:0,scale:1,duration:0.35,ease:OUT,"
                   f"immediateRender:false}},{sc.T(ch.get('at'), count_at + dur + 0.2 * k)});")
            sc.say(ch["text"])
            sc.beat(ch.get("at"), f"chip {plain(ch['text'])}")
        if cy + (len(chips) - 1) * 96 + 70 > 1300:
            raise KitError(f"scene {sc.id}: chips run into the caption band")
    return body, js, "", False


def b_terminal(sc: Scene, assets: Assets):
    """One or two windows: consecutive lines with the same `window` share one. A dark terminal by default; a line
    with "theme": "light" and a "logo" opens a light app window (the agent you type into), so install -> use is two
    compositions, not one line added to the last."""
    d = sc.d
    lines = d["lines"]
    if not 1 <= len(lines) <= 6:
        raise KitError(f"scene {sc.id}: 1 to 6 terminal lines")
    groups: list[dict] = []
    for ln in lines:
        w = ln.get("window", d.get("window_title", "Terminal"))
        if not groups or groups[-1]["title"] != w:
            groups.append({"title": w, "theme": ln.get("theme", "dark"), "logo": ln.get("logo"), "lines": []})
        groups[-1]["lines"].append(ln)
    if len(groups) > 2:
        raise KitError(f"scene {sc.id}: at most two windows")
    body, js = "", ""
    top = 400
    if d.get("title"):
        body += f'<div class="title tx" id="ti" style="top:230px">{mark(d["title"])}</div>'
        sc.say(d["title"])
    else:
        top = 300
    inner_w = 900 - 2 * 48
    longest = max(len((ln.get("prompt", "$") + " " if "cmd" in ln else "") + (ln.get("cmd") or ln.get("out") or "")) for ln in lines)
    fs = min(40, math.floor(inner_w / (0.6 * longest)))
    if fs < 24:
        raise KitError(f"scene {sc.id}: a terminal line of {longest} characters would need {fs}px type; split it")
    lh = round(fs * 1.9)
    min_h = 340 if len(groups) > 1 else 460  # the window is the hero: tall enough to read as a screen, not a strip
    pads = [max(56, (min_h - 84 - lh * len(g["lines"])) // 2) for g in groups]
    heights = [84 + 2 * pd + lh * len(g["lines"]) for g, pd in zip(groups, pads)]
    notes = d.get("notes", [])[:2]
    gap = 56
    total = sum(heights) + gap * (len(groups) - 1) + (len(notes) * 96 + 40 if notes else 0)
    room_bottom = 1290
    if top + total > room_bottom:
        raise KitError(f"scene {sc.id}: the windows and notes need {total}px from y {top}; use fewer lines or notes")
    y = round(top + (room_bottom - top - total) / 2) if len(groups) > 1 else top + 30
    t_prev, k = 0.25, 0
    for gi, (g, h) in enumerate(zip(groups, heights)):
        dark = g["theme"] != "light"
        bg, bar, ink, prm = ("#191714", "#24211D", "#FAFAF8", "#7FA6FF") if dark else ("#fff", "#F3F1EC", "#191714", "#2F5FE0")
        border = "" if dark else "border:3px solid var(--line);"
        head = (mark_html({"logo": g["logo"]}, assets, 46, 12) if g.get("logo") else
                "".join(f'<span style="width:18px;height:18px;border-radius:50%;background:{"#4A453E" if dark else "#DAD6CE"};display:inline-block"></span>' for _ in range(3)))
        first_at = sc.T(g["lines"][0].get("at"), t_prev + 0.4)
        body += (f'<div class="abs{" o0" if gi else ""}" id="win{gi}" style="left:90px;top:{y}px;width:900px;height:{h}px;background:{bg};border-radius:28px;{border}'
                 f'box-shadow:0 18px 40px rgba(25,23,20,{".18" if dark else ".08"});overflow:hidden">'
                 f'<div style="height:84px;background:{bar};display:flex;align-items:center;gap:12px;padding:0 30px">{head}'
                 f'<span class="tx" style="margin-left:14px;font-weight:700;font-size:30px;color:{"#A59D90" if dark else "#6F685E"}">{esc(g["title"])}</span></div>')
        sc.say(g["title"])
        if gi:
            js += f"rise('#win{gi}',{r3(max(0.0, first_at - 0.45))});"
            js += f"tl.to('#win{gi - 1}',{{opacity:0.85,scale:0.97,duration:0.35,ease:'power3.out'}},{r3(max(0.0, first_at - 0.45))});"
        for j, ln in enumerate(g["lines"]):
            ly = 84 + pads[gi] + j * lh
            at = sc.T(ln.get("at"), t_prev + 0.4)
            if "cmd" in ln:
                prompt, cmd = ln.get("prompt", "$"), ln["cmd"]
                n = len(cmd)
                tdur = float(ln.get("type_dur", min(1.6, max(0.5, 0.045 * n))))
                shown = j == 0
                body += (f'<div class="abs" id="l{k}" style="left:48px;top:{ly}px;font-family:Mono;font-size:{fs}px;font-weight:500;'
                         f'line-height:{lh}px;white-space:nowrap;color:{ink};letter-spacing:0;display:flex;{"" if shown else "opacity:0;"}">'
                         f'<span style="color:{prm};font-weight:700">{esc(prompt)}&nbsp;</span>'
                         f'<span id="ty{k}" class="tx" style="display:inline-block;overflow:hidden;width:0ch;white-space:pre">{esc(cmd)}</span>'
                         f'<span id="ca{k}" style="display:inline-block;width:0.58em;height:1.1em;margin-top:{(lh - fs * 1.1) / 2:.0f}px;background:{prm};opacity:0"></span></div>')
                if not shown:
                    js += f"tl.to('#l{k}',{{opacity:1,duration:0.01}},{max(0.0, at - 0.25)});"
                cstart = 0 if (gi == 0 and j == 0) else max(0.0, at - 0.25)
                js += f"tl.to('#ca{k}',{{opacity:1,duration:0.01}},{cstart});"
                js += f"tl.to('#ty{k}',{{width:'{n}ch',duration:{tdur:.3f},ease:'steps({n})'}},{at});"
                if k + 1 < len(lines):
                    nxt = sc.T(lines[k + 1].get("at"), at + tdur + 0.6)
                else:
                    nxt = sc.dur
                blink_end = max(at + tdur + 0.1, nxt - 0.3)
                reps = int((blink_end - (at + tdur)) / 0.5)
                if reps > 0:
                    js += f"tl.to('#ca{k}',{{opacity:0,duration:0.01,repeat:{reps},yoyo:true,repeatDelay:0.24}},{r3(at + tdur + 0.1)});"
                js += f"tl.to('#ca{k}',{{opacity:0,duration:0.01}},{r3(blink_end)});"
                sc.say(cmd)
                sc.beat(ln.get("at"), f"types `{cmd}` in {g['title']}")
                t_prev = at + tdur
            else:
                body += (f'<div class="abs o0 tx" id="l{k}" style="left:48px;top:{ly}px;font-family:Mono;font-size:{fs}px;line-height:{lh}px;'
                         f'white-space:nowrap;color:{("#9ED39A" if dark else "#2E7D4F") if ln.get("ok") else ("#B9B2A6" if dark else "#6F685E")};letter-spacing:0">{esc(ln["out"])}</div>')
                js += f"tl.fromTo('#l{k}',{{opacity:0,y:12}},{{opacity:1,y:0,duration:0.3,ease:OUT,immediateRender:false}},{at});"
                sc.say(ln["out"])
                sc.beat(ln.get("at"), f"output `{ln['out']}`")
                t_prev = at
            k += 1
        body += '</div>'
        y += h + gap
    y += 40 - gap
    for kk, note in enumerate(notes):
        body += (f'<div class="pill tx o0" id="nt{kk}" style="left:50%;top:{y:.0f}px;transform:translateX(-50%);font-size:38px;padding:14px 30px;'
                 f'background:#fff;color:var(--ink);border:3px solid var(--line)">{mark(note["text"])}</div>')
        js += (f"tl.fromTo('#nt{kk}',{{opacity:0,y:30}},{{opacity:1,y:0,duration:0.35,ease:OUT,immediateRender:false}},"
               f"{sc.T(note.get('at'), t_prev + 0.3)});")
        sc.say(note["text"])
        sc.beat(note.get("at"), f"note {plain(note['text'])}")
        y += 96
    if d.get("source"):
        body += f'<div class="src tx o0" id="src" style="top:1320px;font-size:{fit_size(d["source"], 840, 28, 20, 600):.0f}px">{esc(d["source"])}</div>'
        js += "fade('#src',0.2,0.4,1);"
        sc.say(d["source"])
    return body, js, "", True


def b_quotes(sc: Scene, assets: Assets):
    d = sc.d
    cards = d["cards"]
    if not 1 <= len(cards) <= 2:
        raise KitError(f"scene {sc.id}: one or two quote cards")
    body, js = "", ""
    y = 300
    if d.get("title"):
        body += f'<div class="title tx" id="ti" style="top:230px">{mark(d["title"])}</div>'
        sc.say(d["title"])
        y = 380
    gap = 36
    for fs in range(62 if len(cards) == 1 else 56, 39, -2):  # the biggest quote type that fits (pack rows: 54-62 px)
        heights = []
        for c in cards:
            n = len(wrap_lines("“" + c["text"] + "”", fs, 712 - 16, 600))
            heights.append(40 + 96 + 30 + round(fs * 1.3 * n) + (30 + 34 if c.get("metric") else 0) + 44)
        total = sum(heights) + gap * (len(cards) - 1)
        if y + total <= 1290:
            break
    if y + total > 1290:
        raise KitError(f"scene {sc.id}: the quote cards need {total}px from y {y}; shorten the quotes")
    y = max(y, round(y + (1290 - y - total) / 2))  # centre the stack in the room above the source line
    t_prev = 0.2
    for k, (c, h) in enumerate(zip(cards, heights)):
        at = sc.T(c.get("at"), t_prev)
        av = (f'<div class="logo" style="width:96px;height:96px;border-radius:50%;background-image:url({assets.logo(c["avatar"])})"></div>'
              if c.get("avatar") else mark_html({"logo": c.get("platform")}, assets, 96, 24))
        plat = f'<div style="margin-left:auto">{mark_html({"logo": c["platform"]}, assets, 60, 16)}</div>' if c.get("platform") and c.get("avatar") else ""
        text = esc(c["text"])
        if c.get("mark"):
            if c["mark"] not in c["text"]:
                raise KitError(f"scene {sc.id}: mark {c['mark']!r} is not in the quote")
            text = text.replace(esc(c["mark"]), f'<span class="hl" id="hl{k}">{esc(c["mark"])}</span>', 1)
        meta = " · ".join(x for x in (c.get("handle"), c.get("date")) if x)
        body += (f'<div class="card o0" id="q{k}" style="left:140px;top:{y}px;width:800px;height:{h}px;padding:40px 44px">'
                 f'<div style="display:flex;align-items:center;gap:24px">{av}<div><div class="tx" style="font-weight:800;font-size:40px;white-space:nowrap">{esc(c["name"])}</div>'
                 f'<div class="tx" style="font-weight:600;font-size:30px;color:var(--sub);margin-top:2px;white-space:nowrap">{esc(meta)}</div></div>{plat}</div>'
                 f'<div class="tx qt" style="margin-top:30px;font-weight:600;font-size:{fs}px;line-height:1.3;letter-spacing:-0.015em">“{text}”</div>'
                 + (f'<div class="tx" style="margin-top:30px;font-weight:{700 if c.get("metric_at") else 600};font-size:{34 if c.get("metric_at") else 30}px;color:var(--sub);white-space:nowrap">{f'<span class="hl" id="mt{k}">{esc(c["metric"])}</span>' if c.get("metric_at") else esc(c["metric"])}</div>' if c.get("metric") else "")
                 + '</div>')
        js += f"rise('#q{k}',{at});"
        if c.get("mark"):
            m_at = sc.T(c.get("mark_at"), at + 0.8)
            js += f"tl.to('#hl{k}',{{backgroundSize:'100% 100%',duration:0.45,ease:'power2.out'}},{m_at});"
            # the camera finds the marked line: a page-zoom move onto this card, back out before the next card
            cyc = y + h / 2
            js += (f"tl.set('#zm',{{transformOrigin:'540px {cyc:.0f}px'}},{r3(max(0.0, m_at - 0.36))});"
                   f"tl.to('#zm',{{scale:{float(d.get('zoom', 1.2))},duration:0.65,ease:'power3.inOut'}},{r3(max(0.0, m_at - 0.35))});")
            if k + 1 < len(cards):
                nxt = sc.T(cards[k + 1].get("at"), at + 2)
                js += f"tl.to('#zm',{{scale:1,duration:0.4,ease:'power3.inOut'}},{r3(max(m_at + 0.4, nxt - 0.45))});"
            sc.beat(c.get("mark_at"), f"marks “{c['mark']}”")
        if c.get("metric") and c.get("metric_at"):   # the line under the quote is marked when it is said
            t_m = sc.T(c["metric_at"], at + 1.6)
            js += f"tl.to('#mt{k}',{{backgroundSize:'100% 100%',color:'#191714',duration:0.45,ease:'power2.out'}},{t_m});"
            sc.beat(c["metric_at"], f"marks “{c['metric']}”")
        if k and d.get("dim_earlier", True):
            js += f"tl.to('#q{k - 1}',{{opacity:0.55,duration:0.3}},{at});"
        sc.say(c["name"], meta, c["text"], c.get("metric"))
        sc.beat(c.get("at"), f"quote card {c['name']}")
        y += h + gap
        t_prev = at + 1.2
    srcs = d.get("source") or " · ".join(c["source"] for c in cards if c.get("source"))
    src_html = ""
    if srcs:
        size = fit_size(srcs, 840, 28, 20, 600)
        src_html = f'<div class="src tx" id="src" style="top:1320px;font-size:{size:.0f}px">{esc(srcs)}</div>'
        sc.say(srcs)
    body = f'<div id="zm" class="abs" style="left:0;top:0;width:1080px;height:1920px">{body}</div>' + (src_html if srcs else "")  # the source stays put
    css = (".hl{background-image:linear-gradient(rgba(91,140,255,.28),rgba(91,140,255,.28));background-repeat:no-repeat;"
           "background-size:0% 100%;border-radius:6px;padding:0 4px;-webkit-box-decoration-break:clone;box-decoration-break:clone;}")
    return body, js, css, False


def _layout_flow(d: dict) -> tuple[dict, dict]:
    """Node centres and boxes: services outside in a row above the stage, nodes inside the laptop."""
    ins, outs = d.get("inside", []), d.get("outside", [])
    if not 1 <= len(ins) <= 4 or len(outs) > 6:
        raise KitError("flow: 1 to 4 nodes inside, up to 6 outside")
    pos = {}
    n = len(outs)
    if n:
        step = min(180, 900 // n)
        for k, o in enumerate(outs):
            cx = 540 + (k - (n - 1) / 2) * step
            pos[o["id"]] = {"cx": cx, "cy": 350, "w": min(132, step - 30), "h": min(132, step - 30), "side": "out"}
    m = len(ins)
    grid = {1: [(540, 850)], 2: [(330, 850), (750, 850)], 3: [(250, 850), (540, 850), (830, 850)],
            4: [(330, 760), (750, 760), (330, 990), (750, 990)]}[m]
    w = {1: 420, 2: 330, 3: 250, 4: 320}[m]
    h = {1: 260, 2: 250, 3: 240, 4: 200}[m]
    for (cx, cy), node in zip(grid, ins):
        if node.get("pos"):
            cx, cy = node["pos"]
        pos[node["id"]] = {"cx": cx, "cy": cy, "w": w, "h": h, "side": "in"}
    return pos, {o["id"]: o for o in ins + outs}


def _anchor(a: dict, b: dict, spread: float = 0) -> tuple[float, float]:
    """Where a link leaves box a towards box b: its top or bottom when b sits above or below, else its side."""
    if abs(b["cy"] - a["cy"]) > (a["h"] + b["h"]) / 2:
        y = a["cy"] - a["h"] / 2 if b["cy"] < a["cy"] else a["cy"] + a["h"] / 2
        return a["cx"] + spread, y
    x = a["cx"] + a["w"] / 2 if b["cx"] > a["cx"] else a["cx"] - a["w"] / 2
    return x, a["cy"] + spread * 0.4


def b_flow(sc: Scene, assets: Assets):
    d = sc.d
    pos, nodes = _layout_flow(d)
    body, js = "", ""
    stage_top, stage_h = 560, 664
    body += (f'<div class="lap" id="lap" style="left:110px;top:{stage_top}px;width:860px;height:{stage_h}px;'
             f'box-shadow:0 0 0 14px rgba(91,140,255,.18) inset"></div>'
             f'<div class="lapbase" style="left:60px;top:{stage_top + stage_h}px;width:960px"></div>'
             f'<div class="label" style="left:0;right:0;top:{stage_top + stage_h + 38}px;font-size:36px"><span class="tx">'
             f'{esc(d.get("stage_label", "Your computer"))}</span></div>')
    sc.say(d.get("stage_label", "Your computer"))
    if d.get("out_label") and d.get("outside"):
        body += f'<div class="sub tx o0" id="olab" style="top:206px;font-weight:600">{esc(d["out_label"])}</div>'
        sc.say(d["out_label"])
    first_out = None
    links = d.get("links", [])
    first_link: dict = {}  # a node is on screen before any line reaches it
    for L in links:
        tos = L["to"] if isinstance(L["to"], list) else [L["to"]]
        frs = L["from"] if isinstance(L["from"], list) else [L["from"]]
        for x in tos + frs:
            if x not in pos:
                raise KitError(f"scene {sc.id}: link names node {x!r}, which is not inside or outside")
            first_link[x] = min(first_link.get(x, 1e9), sc.T(L.get("at")))
        if any(pos[x]["side"] == "out" for x in tos + frs):
            first_out = sc.T(L.get("at")) if first_out is None else min(first_out, sc.T(L.get("at")))
    nodes_html = ""
    for nid, node in nodes.items():
        p = pos[nid]
        if p["side"] == "out":
            at = (sc.T(node["at"]) if node.get("at") is not None
                  else max(0.0, min(first_link.get(nid, 1e9), first_out or 0.6) - 0.3))
            nm = fit_size(node["label"], p["w"] + 36, 34, 20, 700)
            inner = mark_html(node, assets, int(p["w"]), 24) or (
                f'<div style="width:{p["w"]}px;height:{p["h"]}px;border-radius:24px;background:#fff;border:3px solid var(--line);'
                f'display:flex;align-items:center;justify-content:center">{glyph(node.get("glyph", "globe"), int(p["w"] * 0.56))}</div>')
            nodes_html += (f'<div class="abs o0" id="n-{nid}" style="left:{p["cx"] - p["w"] / 2:.0f}px;top:{p["cy"] - p["h"] / 2:.0f}px;width:{p["w"]}px;height:{p["h"]}px">'
                     f'{inner}<div class="tx" style="position:absolute;left:50%;top:-{nm + 18:.0f}px;transform:translateX(-50%);font-weight:700;'
                     f'font-size:{nm:.0f}px;white-space:nowrap">{esc(node["label"])}</div></div>')
            js += f"pop('#n-{nid}',{at});"
            sc.say(node["label"])
            sc.beat(node.get("at"), f"service {node['label']} appears outside the computer")
        else:
            at = min(sc.T(node.get("at"), 0.2), max(0.0, first_link.get(nid, 1e9) - 0.3))
            lab = fit_size(node["label"], p["w"] - 36, 42, 22, 800)
            sub = f'<div class="tx" style="font-weight:600;font-size:28px;color:var(--sub);white-space:nowrap;margin-top:4px">{esc(node["sub"])}</div>' if node.get("sub") else ""
            nodes_html += (f'<div class="card o0 node" id="n-{nid}" style="left:{p["cx"] - p["w"] / 2:.0f}px;top:{p["cy"] - p["h"] / 2:.0f}px;width:{p["w"]}px;height:{p["h"]}px;'
                     f'display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;text-align:center">'
                     f'{mark_html(node, assets, 96, 22)}<div><div class="tx" style="font-weight:800;font-size:{lab:.0f}px;white-space:nowrap">{esc(node["label"])}</div>{sub}</div></div>')
            js += f"rise('#n-{nid}',{at});"
            sc.say(node["label"], node.get("sub"))
            sc.beat(node.get("at"), f"{node['label']} lands inside the computer")
    if d.get("out_label") and d.get("outside"):
        js += f"rise('#olab',{max(0.05, (first_out or 0.6) - 0.5)});"
    # links: every one is drawn on its word and carries a packet along it (system-diagram grammar: nothing static).
    # Between two nodes inside, the link runs on a lane under the cards, so the packet travels clear of their titles;
    # the way back takes the next lane down. A fan to services draws each branch when that service is named.
    svg = ['<svg class="abs" style="left:0;top:0" width="1080" height="1920" viewBox="0 0 1080 1920"><defs>']
    marks, lines_svg, packets = [], [], ""
    li = 0
    lanes_used: dict = {}
    pulse_end: dict = {}
    lane0 = max(p_["cy"] + p_["h"] / 2 for p_ in pos.values() if p_["side"] == "in") + 40
    for L in links:
        at = sc.T(L.get("at"))
        frs = L["from"] if isinstance(L["from"], list) else [L["from"]]
        tos = L["to"] if isinstance(L["to"], list) else [L["to"]]
        pairs = [(f, t) for f in frs for t in tos]
        arrivals: dict = {}
        out = any(pos[x]["side"] == "out" for x in frs + tos)
        dashed = L.get("optional", False)
        col = "#5B8CFF" if out else "#191714"
        for k, (f, t) in enumerate(pairs):
            a_, b_ = pos[f], pos[t]
            sp = (k - (len(pairs) - 1) / 2) * 26 if len(pairs) > 1 else 0
            if a_["side"] == b_["side"] == "in" and abs(a_["cy"] - b_["cy"]) < 10:
                key = frozenset((f, t))
                lane = lanes_used.get(key, -1) + 1
                lanes_used[key] = lane
                ly = lane0 + lane * 36
                dx = 30 if b_["cx"] > a_["cx"] else -30
                pts = [(a_["cx"] + dx, a_["cy"] + a_["h"] / 2), (a_["cx"] + dx, ly), (b_["cx"] - dx, ly), (b_["cx"] - dx, b_["cy"] + a_["h"] / 2)]
            else:
                pts = [_anchor(a_, b_, sp if len(frs) == 1 else 0), _anchor(b_, a_, sp if len(tos) == 1 else 0)]
            (xe, ye), (xp, yp) = pts[-1], pts[-2]
            seg = max(1.0, math.hypot(xe - xp, ye - yp))
            pts_b = pts[:-1] + [(xe - (xe - xp) * 18 / seg, ye - (ye - yp) * 18 / seg)]  # the line stops under the arrowhead
            lens = [math.hypot(x2 - x1, y2 - y1) for (x1, y1), (x2, y2) in zip(pts_b, pts_b[1:])]
            ln = sum(lens)
            d_ = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts_b)
            marks.append(f'<mask id="m{li}" maskUnits="userSpaceOnUse" x="0" y="0" width="1080" height="1920"><path id="mp{li}" d="{d_}" '
                         f'stroke="#fff" stroke-width="16" fill="none" stroke-linejoin="round" stroke-dasharray="{ln:.1f}" stroke-dashoffset="{ln:.1f}"/></mask>')
            dash = ' stroke-dasharray="14 12"' if dashed else ""
            ang = math.atan2(ye - yp, xe - xp)
            hx = [(xe, ye), (xe - 22 * math.cos(ang - 0.5), ye - 22 * math.sin(ang - 0.5)), (xe - 22 * math.cos(ang + 0.5), ye - 22 * math.sin(ang + 0.5))]
            lines_svg.append(f'<g mask="url(#m{li})"><path d="{d_}" stroke="{col}" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"{dash}/></g>'
                             f'<polygon class="o0" id="ah{li}" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in hx)}" fill="{col}"/>')
            t0 = r3(at + 0.06 * k)
            if len(pairs) > 1 and b_["side"] == "out" and nodes[t].get("at") is not None:
                t0 = r3(max(t0, sc.T(nodes[t]["at"]) + 0.05))  # the branch to a service lands when it is named
            draw = 0.35 if len(pts) == 2 else 0.5
            js += f"tl.to('#mp{li}',{{strokeDashoffset:0,duration:{draw},ease:'power2.out'}},{t0});tl.to('#ah{li}',{{opacity:1,duration:0.05}},{r3(t0 + draw - 0.05)});"
            item = L.get("item")
            if item:
                bg = "background:var(--acc);color:#fff" if out else "background:#fff;color:var(--ink);border:3px solid var(--acc)"
                lead_pk = k == (len(pairs) - 1) // 2  # one packet of a fan carries the word; the others are beads
                x1, y1 = pts_b[0]
                if lead_pk:
                    pw = text_w(item, 30, 700) + 36
                    packets += (f'<div class="abs o0 tx" id="pk{li}" style="left:{x1 - pw / 2:.0f}px;top:{y1 - 27:.0f}px;font-weight:700;font-size:30px;'
                                f'padding:6px 18px;border-radius:999px;white-space:nowrap;z-index:2;{bg}">{esc(item)}</div>')
                else:
                    packets += (f'<div class="abs o0" id="pk{li}" style="left:{x1 - 14:.0f}px;top:{y1 - 14:.0f}px;width:28px;height:28px;'
                                f'border-radius:50%;{bg};border:4px solid #fff"></div>')
                td = float(L.get("travel", 0.75 if len(pts) == 2 else 1.0))
                # eased travel along the route, sampled in Python: 12 even time steps, each a linear keyframe
                frames = []
                for st in range(1, 13):
                    dist = _ease_p2io(st / 12) * ln
                    acc, kx, ky = 0.0, *pts_b[-1]
                    for (ax, ay), (bx, by), sl in zip(pts_b, pts_b[1:], lens):
                        if acc + sl >= dist:
                            u = (dist - acc) / max(sl, 1e-6)
                            kx, ky = ax + (bx - ax) * u, ay + (by - ay) * u
                            break
                        acc += sl
                    frames.append(f"{{x:{kx - x1:.1f},y:{ky - y1:.1f},duration:{td / 12:.4f},ease:'none'}}")
                start = r3(t0 + 0.15)
                js += (f"tl.fromTo('#pk{li}',{{opacity:0,x:0,y:0}},{{opacity:1,duration:0.12,immediateRender:false}},{start});"
                       f"tl.to('#pk{li}',{{keyframes:[{','.join(frames)}]}},{start});"
                       f"tl.to('#pk{li}',{{opacity:0,duration:0.15}},{r3(start + td - 0.05)});")
                if lead_pk:
                    sc.say(item)
                arrive = r3(start + td)
            else:
                arrive = r3(t0 + draw)
            arrivals[t] = max(arrivals.get(t, 0.0), arrive)  # one pulse per target, when the last packet lands
            if L.get("label") and k == 0:
                mx, my = (pts_b[0][0] + pts_b[-1][0]) / 2, (pts_b[0][1] + pts_b[-1][1]) / 2
                lw = text_w(L["label"], 24, 700) + 28
                packets += (f'<div class="abs o0 tx" id="lb{li}" style="left:{min(max(mx + 18, 100), 980 - lw):.0f}px;top:{my - 20:.0f}px;font-weight:700;font-size:24px;'
                            f'padding:4px 12px;border-radius:10px;background:var(--paper);color:var(--sub);white-space:nowrap">{esc(L["label"])}</div>')
                js += f"fade('#lb{li}',{r3(t0 + 0.25)},0.3,1);"
                sc.say(L["label"])
            li += 1
        for t, arrive in arrivals.items():
            tgt = f"#n-{t}" if pos[t]["side"] == "in" else f"#n-{t} > div:first-child"
            if arrive < pulse_end.get(t, -1.0):
                continue
            js += (f"tl.to('{tgt}',{{borderColor:'#5B8CFF',duration:0.2}},{arrive});"
                   f"tl.to('{tgt}',{{scale:1.05,duration:0.16,yoyo:true,repeat:1,ease:'power2.out'}},{arrive});")
            pulse_end[t] = arrive + 0.33
        what = f"{', '.join(frs)} -> {', '.join(tos)}" + (f" carrying '{L['item']}'" if L.get("item") else "")
        sc.beat(L.get("at"), ("crosses the boundary: " if out else "inside: ") + what)
        if out and L.get("glow", True):
            js += f"tl.to('#lap',{{boxShadow:'0 0 0 22px rgba(91,140,255,.34) inset',duration:0.3,yoyo:true,repeat:1}},{at});"
    svg.append("".join(marks) + "</defs>" + "".join(lines_svg) + "</svg>")
    body += "".join(svg) + nodes_html + packets  # stage, then the lines, the nodes over their line ends, packets on top
    if d.get("badge") and d["badge"].get("rank"):
        # "ranks them": the items fly out of the ranking node in arrival order, then swap into rank order and get
        # their numbers; the badge names what just happened. rank = the service ids in their final order (up to 4).
        bd = d["badge"]
        order = bd["rank"][:4]
        src_node = pos[bd.get("node") or next(n for n, p_ in pos.items() if p_["side"] == "in" and n in str(links))]
        t_r = sc.T(bd.get("at"))
        n_ = len(order)
        tile, gap_ = 68, 26
        slots = [540 + (i - (n_ - 1) / 2) * (tile + gap_) for i in range(n_)]
        shuffled = order[1:] + order[:1]  # arrival order: deterministic, never already sorted
        ty = stage_top + stage_h - 128
        for i, nid in enumerate(order):
            x_end = slots[i]
            x_start = slots[shuffled.index(nid)]
            body += (f'<div class="abs o0" id="rk{i}" style="left:{x_end - tile / 2:.0f}px;top:{ty:.0f}px;width:{tile}px;height:{tile}px;'
                     f'border-radius:20px;background:#fff;border:3px solid var(--line);display:flex;align-items:center;justify-content:center">'
                     f'{mark_html(nodes[nid], assets, 48, 12) or glyph(nodes[nid].get("glyph", "globe"), 42)}'
                     f'<div class="o0 tx" id="rn{i}" style="position:absolute;left:-14px;top:-14px;width:36px;height:36px;border-radius:50%;'
                     f'background:var(--acc);color:#fff;font-weight:800;font-size:22px;display:flex;align-items:center;justify-content:center">{i + 1}</div></div>')
            js += (f"tl.fromTo('#rk{i}',{{opacity:0,x:{src_node['cx'] - x_end:.0f},y:{src_node['cy'] - ty - tile / 2:.0f},scale:0.4}},"
                   f"{{opacity:1,x:{x_start - x_end:.0f},y:0,scale:1,duration:0.45,ease:OUT,immediateRender:false}},{r3(t_r + 0.06 * i)});"
                   f"tl.to('#rk{i}',{{x:0,duration:0.6,ease:'power3.inOut'}},{r3(t_r + 0.75)});"
                   f"tl.fromTo('#rn{i}',{{opacity:0,scale:0.5}},{{opacity:1,scale:1,duration:0.25,ease:OUT,immediateRender:false}},{r3(t_r + 1.4 + 0.08 * i)});")
            sc.say(str(i + 1))
        body += (f'<div class="tx o0" id="badge" style="position:absolute;left:0;right:0;top:{ty + tile + 8:.0f}px;text-align:center;'
                 f'font-weight:800;font-size:26px;color:var(--accd);white-space:nowrap">{mark(bd["text"])}</div>')
        js += f"rise('#badge',{r3(t_r + 1.5)});"
        sc.say(bd["text"])
        sc.beat(bd.get("at"), f"the items leave {bd.get('node', 'the node')} and sort into rank order: {plain(bd['text'])}")
    elif d.get("badge"):
        bd = d["badge"]
        body += (f'<div class="pill tx o0" id="badge" style="left:50%;top:{stage_top + stage_h - 112}px;transform:translateX(-50%);'
                 f'background:var(--acc);font-size:36px;padding:14px 28px">{mark(bd["text"])}</div>')
        js += f"pop('#badge',{sc.T(bd.get('at'))});"
        sc.say(bd["text"])
        sc.beat(bd.get("at"), f"badge {plain(bd['text'])}")
    if d.get("source"):
        size = fit_size(d["source"], 840, 28, 20, 600)
        body += f'<div class="src tx o0" id="src" style="top:1338px;font-size:{min(size, 24):.0f}px">{esc(d["source"])}</div>'
        js += "fade('#src',0.15,0.4,1);"
        sc.say(d["source"])
    return body, js, "", False


def b_close(sc: Scene, assets: Assets):
    d, repo = sc.d, sc.ep.repo
    kw = d["keyword"].upper()
    if not re.fullmatch(r"[A-Z]{3,}", kw):
        raise KitError(f"scene {sc.id}: the keyword is a common word of three or more letters (series hub): {kw!r}")
    link = d.get("link", f"github.com/{repo['owner']}/{repo['name']}")
    if not link.startswith("github.com/"):
        raise KitError(f"scene {sc.id}: the DM link is the repo's own github.com URL (DM template rule)")
    gh = assets.logo("github")
    lead = d.get("lead")
    body, js = "", ""
    box_at = sc.T(d.get("box_at"), 0.0)
    if lead:
        body += (f'<div id="lapg"><div class="lap" id="lap" style="left:340px;top:150px;width:400px;height:240px">'
                 f'<div class="o0" id="nd" style="position:absolute;left:110px;top:26px;width:170px;padding:12px;background:#fff;border:3px solid var(--line);border-radius:16px">'
                 f'<b class="tx" style="display:block;font-size:22px;font-weight:800;margin-bottom:8px">{esc(lead.get("doc", "Notes"))}</b>'
                 + "".join(f'<i style="display:block;height:9px;border-radius:5px;background:#E4E1DA;margin:8px 0;width:{w}%"></i>' for w in (100, 70, 85))
                 + '</div></div><div class="lapbase" style="left:305px;top:390px;width:470px"></div>'
                 f'<div class="label o0 tx" id="stay" style="left:0;right:0;top:450px;font-size:40px">{esc(lead["text"])}</div></div>')
        la = sc.T(lead.get("at"), 0.2)
        js += (f"tl.fromTo('#nd',{{opacity:0,y:-200,scale:0.6}},{{opacity:1,y:0,scale:1,duration:0.5,ease:OUT,immediateRender:false}},{la});"
               f"tl.to('#lap',{{boxShadow:'0 0 0 12px rgba(91,140,255,.35)',duration:0.3}},{sc.T(lead.get('stay_at'), la + 0.4)});"
               f"rise('#stay',{sc.T(lead.get('stay_at'), la + 0.4)});"
               f"tl.to('#lapg',{{opacity:0,y:-80,duration:0.3,ease:'power3.in'}},{r3(box_at - 0.1)});")
        sc.say(lead["text"], lead.get("doc", "Notes"))
        sc.beat(lead.get("at"), f"lead: {lead['text']}")
    letters = "".join(f'<span id="k{i}" style="display:none">{esc(ch)}</span>' for i, ch in enumerate(kw))
    ksize = fit_size(kw, 800 - 56 - 170 - 40, 80, 48, 800, 0.08)  # the keyword is the hero of the close
    body += '<div id="stack" class="abs" style="left:0;top:0;width:1080px;height:1920px">'
    body += (f'<div class="card{" o0" if lead else ""}" id="cbox" style="left:140px;top:140px;width:800px;height:160px;display:flex;align-items:center;padding:0 32px;gap:24px;z-index:2">'
             f'<span class="tx" style="font-weight:600;font-size:34px;color:var(--sub)">Comment</span>'
             f'<span id="typed" class="tx" style="font-weight:800;font-size:{ksize:.0f}px;letter-spacing:0.08em;white-space:nowrap">{letters}</span>'
             f'<span id="caret" style="width:5px;height:{ksize:.0f}px;background:var(--acc);margin-left:-16px"></span></div>')
    if lead:
        js += f"rise('#cbox',{r3(box_at + 0.05)});"
    else:  # alone on the stage, the comment box is the hero: big in the middle, then it settles up for the DM
        settle = r3(max(sc.T(d.get("keyword_at")) + 0.45, sc.T(d.get("dm_at")) - 0.85))
        js += (f"gsap.set('#cbox',{{y:200,scale:1.12}});"
               f"tl.to('#cbox',{{y:0,scale:1,duration:0.6,ease:'power3.inOut'}},{settle});")
    kw_t = sc.T(d.get("keyword_at"))
    t0, t1 = r3(kw_t + float(d.get("type_lead", -0.08))), r3(kw_t + float(d.get("type_dur", 0.28)))
    for i in range(len(kw)):
        js += f"tl.set('#k{i}',{{display:'inline'}},{r3(t0 + i * (t1 - t0) / max(1, len(kw) - 1))});"
    js += f"tl.to('#cbox',{{borderColor:'#5B8CFF',boxShadow:'0 0 0 10px rgba(91,140,255,.25)',duration:0.25}},{t1});"
    js += f"tl.to('#caret',{{opacity:0,duration:0.01,repeat:{max(1, int(sc.dur / 0.5))},yoyo:true,repeatDelay:0.25}},{r3(max(0.0, box_at))});"
    sc.say("Comment", kw)
    sc.beat(d.get("keyword_at"), f"{kw} types into the comment box on the spoken word")
    lsize = fit_size(link, 800 - 56 - 64 - 18 - 10, 38, 26, 800)
    body += (f'<div class="card o0" id="dm" style="left:140px;top:336px;width:800px;padding:24px 28px;border-color:var(--acc);z-index:1">'
             f'<div class="tx" style="font-weight:700;font-size:28px;color:var(--sub);margin-bottom:14px">{esc(d.get("dm_label", "Your DMs"))}</div>'
             f'<div style="display:flex;align-items:center;gap:18px"><div class="logo" style="width:64px;height:64px;border-radius:16px;background-image:url({gh})"></div>'
             f'<b class="tx" style="font-size:{lsize:.0f}px;white-space:nowrap">{esc(link)}</b></div></div>')
    dm_at = sc.T(d.get("dm_at"))
    # the DM slides down out from under the comment box: the comment is what sends the link
    # (opaque from the start: it is hidden behind the comment box until it slides out, so the slide itself is the send)
    js += (f"gsap.set('#dm',{{y:-196,opacity:0}});tl.set('#dm',{{opacity:1}},{r3(dm_at - 0.16)});"
           f"tl.fromTo('#dm',{{y:-196,scale:0.97}},{{y:0,scale:1,duration:0.55,ease:'power3.out',immediateRender:false}},{r3(dm_at - 0.15)});"
           f"tl.to('#dm',{{boxShadow:'0 0 0 10px rgba(91,140,255,.25)',duration:0.3}},{sc.T(d.get('dm_glow_at'), dm_at + 0.6)});")
    sc.say(d.get("dm_label", "Your DMs"), link)
    sc.beat(d.get("dm_at"), "the DM card with the github.com link lands")
    ftxt = d.get("follow_text", "for more open-source repos")
    body += (f'<div class="card o0" id="fol" style="left:140px;top:552px;width:800px;height:130px;display:flex;align-items:center;gap:24px;padding:0 28px">'
             f'<div id="folbtn" class="tx" style="font-weight:800;font-size:38px;color:#fff;background:var(--acc);border-radius:999px;padding:14px 34px;white-space:nowrap">+ Follow</div>'
             f'<b class="tx" style="font-size:{fit_size(ftxt, 440, 34, 24, 800):.0f}px;line-height:1.2;white-space:nowrap">{esc(ftxt)}</b></div>')
    fa = sc.T(d.get("follow_at"))
    js += (f"tl.fromTo('#fol',{{opacity:0,y:60,scale:0.9}},{{opacity:1,y:0,scale:1,duration:0.45,ease:OUT,immediateRender:false}},{r3(fa - 0.1)});"
           f"tl.to('#folbtn',{{scale:0.94,duration:0.1,ease:'power2.in'}},{r3(fa + 0.45)});"
           f"tl.to('#folbtn',{{scale:1,duration:0.25,ease:'power3.out'}},{r3(fa + 0.55)});"
           f"tl.to('#folbtn',{{scale:1.08,duration:0.18,yoyo:true,repeat:1}},{sc.T(d.get('follow_pulse_at'), fa + 0.8)});")
    body += '</div>'
    # the end never sits: the stack keeps drifting up and the Follow button pulses once more before the cut
    hold0 = r3(fa + 0.4)
    if sc.dur - hold0 > 0.8:
        js += f"tl.to('#stack',{{y:-26,duration:{r3(sc.dur - hold0)},ease:'sine.inOut'}},{hold0});"
        if sc.dur - (fa + 1.6) > 1.0:
            js += f"tl.to('#folbtn',{{scale:1.08,duration:0.18,yoyo:true,repeat:1}},{r3(sc.dur - 0.9)});"
    sc.say("+ Follow", ftxt)
    sc.beat(d.get("follow_at"), "the follow card lands")
    return body, js, "", False


BUILDERS = {"repo-card": b_repo_card, "stats": b_stats, "terminal": b_terminal, "flow": b_flow, "quotes": b_quotes,
            "close": b_close}


# ------------------------------------------------------------------ episode
class Episode:
    def __init__(self, path: Path, out: Path | None = None):
        self.path = path.resolve()
        self.base = self.path.parent
        self.cfg = json.loads(self.path.read_text())
        if self.cfg.get("series") != "trending-repos":
            raise KitError("episode file: series must be \"trending-repos\"")
        self.repo = self.cfg["repo"]
        for k in ("owner", "name"):
            if not self.repo.get(k):
                raise KitError(f"episode file: repo.{k} is required")
        tpath = (self.base / self.cfg["timing"]).resolve()
        self.timing = json.loads(tpath.read_text())
        self.cues = Cues(self.timing)
        self.out = (out or (self.base / self.cfg.get("out", "kit"))).resolve()
        ids = [s["id"] for s in self.cfg["scenes"]]
        if len(set(ids)) != len(ids):
            raise KitError("episode file: scene ids must be unique")
        self.scenes = [Scene(self, s) for s in self.cfg["scenes"]]

    def pick(self, only: str | None):
        if not only:
            return self.scenes
        want = set(only.split(","))
        miss = want - {s.id for s in self.scenes}
        if miss:
            raise KitError(f"--only: no scene {', '.join(sorted(miss))}")
        return [s for s in self.scenes if s.id in want]


def build(ep: Episode, only: str | None = None) -> list[dict]:
    made = []
    for sc in ep.pick(only):
        sd = ep.out / sc.id
        if sd.exists():
            shutil.rmtree(sd)
        assets = Assets(sd, ep.base)
        body, js, css, mono = BUILDERS[sc.kind](sc, assets)
        page(sd, sc.dur, body, js, css, mono, float(sc.d.get("push", 1.04 if sc.kind == "flow" else 1.06)))
        meta = {"kit_version": KIT_VERSION, "id": sc.id, "kit": sc.kind, "start": r3(sc.s0), "end": r3(sc.s1), "dur": sc.dur,
                "stage_only": sc.kind == "close", "copy": [c for c in sc.copy if c], "beats": sc.beats}
        (sd / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
        made.append(meta)
        print(f"built {sc.id} ({sc.kind}, {sc.dur:.2f} s) -> {sd / 'index.html'}")
    (ep.out / "kit-manifest.json").write_text(json.dumps({"episode": str(ep.path), "kit_version": KIT_VERSION,
                                                          "scenes": made}, indent=1, ensure_ascii=False))
    return made


# ------------------------------------------------------------------ layout probe (headless Chrome, every 0.2 s)
PROBE_JS = r"""
const puppeteer = require('puppeteer-core');
const cfg = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
(async () => {
  const browser = await puppeteer.launch({ executablePath: cfg.chrome, headless: 'new', args: ['--allow-file-access-from-files', '--hide-scrollbars'] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1080, height: 1920, deviceScaleFactor: 1 });
  await page.goto('file://' + cfg.index, { waitUntil: 'load' });
  await page.waitForFunction(() => !!(window.__timelines && window.__timelines.main), { timeout: 15000, polling: 200 });
  await page.evaluate(() => document.fonts.ready);
  const out = [];
  for (const t of cfg.times) {
    out.push(await page.evaluate((t) => {
      window.__timelines.main.seek(t, false);
      const vis = (el) => { let o = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) { const cs = getComputedStyle(e);
        if (cs.display === 'none' || cs.visibility === 'hidden') return 0; o *= parseFloat(cs.opacity); } return o; };
      const blocks = [];
      document.querySelectorAll('.tx').forEach((el, i) => {
        const o = vis(el); if (o < 0.6) return;
        const r = document.createRange(); r.selectNodeContents(el); const b = r.getBoundingClientRect();
        if (b.width < 1 || b.height < 1) return;
        const spill = el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflow !== 'hidden';
        blocks.push({ i, id: el.id || null, text: el.textContent.trim().slice(0, 40), x: b.left, y: b.top, w: b.width, h: b.height, spill });
      });
      return { t, blocks };
    }, t));
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch(e => { console.error(e); process.exit(2); });
"""


def _chrome() -> str:
    from tools.editing.editorial.check_layout import CHROME
    return CHROME


def _puppeteer() -> str:
    from tools.editing.editorial.check_layout import puppeteer_dir
    return puppeteer_dir()


def probe(ep: Episode, only: str | None = None) -> dict:
    report, errors = {"scenes": {}}, 0
    for sc in ep.pick(only):
        sd = ep.out / sc.id
        if not (sd / "index.html").is_file():
            raise KitError(f"{sc.id}: not built; run build first")
        meta = json.loads((sd / "meta.json").read_text())
        times = [round(k * 0.2, 2) for k in range(int(sc.dur / 0.2) + 1)]
        with tempfile.TemporaryDirectory() as tmp:
            js, conf = Path(tmp) / "probe.js", Path(tmp) / "cfg.json"
            js.write_text(PROBE_JS)
            conf.write_text(json.dumps({"chrome": _chrome(), "index": str(sd / "index.html"), "times": times}))
            r = subprocess.run(["node", str(js), str(conf)], capture_output=True, text=True,
                               env={**os.environ, "NODE_PATH": _puppeteer()})
        if r.returncode:
            raise KitError(f"{sc.id}: probe failed: {r.stderr[-600:]}")
        frames = json.loads(r.stdout.strip().splitlines()[-1])
        floor = STAGE_H - 20 if meta.get("stage_only") else 1400
        issues: dict = {}

        def add(code, msg, t, sev="error"):
            k = (code, msg.split("' at ")[0].split("' reaches")[0])
            if k not in issues:
                issues[k] = {"code": code, "severity": sev, "what": msg, "from": t, "to": t, "n": 0}
            issues[k]["to"], issues[k]["n"] = t, issues[k]["n"] + 1

        for fr in frames:
            bl = fr["blocks"]
            for b in bl:
                if b["x"] < 40 or b["x"] + b["w"] > 1040 or b["y"] < 0:
                    add("clipped", f"'{b['text']}' at x {b['x']:.0f}-{b['x'] + b['w']:.0f}", fr["t"])
                elif b["x"] < 90 or b["x"] + b["w"] > 990:
                    add("outside_box", f"'{b['text']}' at x {b['x']:.0f}-{b['x'] + b['w']:.0f}", fr["t"], "warn")
                if b["y"] + b["h"] > floor:
                    add("caption_band", f"'{b['text']}' reaches y {b['y'] + b['h']:.0f} (limit {floor})", fr["t"])
                if b["spill"]:
                    add("spills", f"'{b['text']}' is wider than its box", fr["t"])
            for i in range(len(bl)):
                for j in range(i + 1, len(bl)):
                    a_, b_ = bl[i], bl[j]
                    ox = min(a_["x"] + a_["w"], b_["x"] + b_["w"]) - max(a_["x"], b_["x"])
                    oy = min(a_["y"] + a_["h"], b_["y"] + b_["h"]) - max(a_["y"], b_["y"])
                    if ox > 2 and oy > 2:
                        add("overlap", f"'{a_['text']}' over '{b_['text']}'", fr["t"])
        # an issue counts once it holds for two samples in a row (a transition seam does not fail), as check_layout
        found = [v for v in issues.values() if v["n"] >= 2 or v["code"] == "clipped"]
        nerr = sum(1 for v in found if v["severity"] == "error")
        errors += nerr
        report["scenes"][sc.id] = {"errors": nerr, "issues": found, "samples": len(frames)}
        print(f"check {sc.id}: {'PASS' if not nerr else 'FAIL'} ({nerr} errors, {len(found) - nerr} warnings, {len(frames)} samples)")
        for v in found:
            print(f"   {v['severity']:5} {v['code']:12} {v['from']:.1f}-{v['to']:.1f} s  {v['what']}")
    report["passed"] = errors == 0
    (ep.out / "checks").mkdir(parents=True, exist_ok=True)
    (ep.out / "checks" / "layout.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    return report


SHOT_JS = r"""
const puppeteer = require('puppeteer-core');
const cfg = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
(async () => {
  const browser = await puppeteer.launch({ executablePath: cfg.chrome, headless: 'new', args: ['--allow-file-access-from-files', '--hide-scrollbars'] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1080, height: 1920, deviceScaleFactor: 1 });
  await page.goto('file://' + cfg.index, { waitUntil: 'load' });
  await page.waitForFunction(() => !!(window.__timelines && window.__timelines.main), { timeout: 15000, polling: 200 });
  await page.evaluate(() => document.fonts.ready);
  for (const s of cfg.shots) {
    await page.evaluate((t) => { window.__timelines.main.seek(t, false); }, s.t);
    await page.screenshot({ path: s.path });
  }
  await browser.close();
})().catch(e => { console.error(e); process.exit(2); });
"""


def stills(ep: Episode, only: str | None = None) -> list[Path]:
    """Styleframe stills straight from the built page (no render): the opening, every beat's landing and the end,
    then a sheet per scene and the kit sheet. Seconds, not minutes, so a look can be judged before rendering."""
    made, rows = [], []
    for sc in ep.pick(only):
        meta = json.loads((ep.out / sc.id / "meta.json").read_text())
        fdir = ep.out / "stills" / sc.id
        if fdir.exists():
            shutil.rmtree(fdir)
        fdir.mkdir(parents=True)
        shots = [{"t": t, "path": str(fdir / f"{t:05.2f}.png")} for t in sheet_times(meta)]
        with tempfile.TemporaryDirectory() as tmp:
            js, conf = Path(tmp) / "shot.js", Path(tmp) / "cfg.json"
            js.write_text(SHOT_JS)
            conf.write_text(json.dumps({"chrome": _chrome(), "index": str(ep.out / sc.id / "index.html"), "shots": shots}))
            r = subprocess.run(["node", str(js), str(conf)], capture_output=True, text=True, env={**os.environ, "NODE_PATH": _puppeteer()})
        if r.returncode:
            raise KitError(f"{sc.id}: stills failed: {r.stderr[-600:]}")
        tiles = [(Path(s["path"]), f"{s['t']:.2f} s") for s in shots]
        dst = ep.out / "stills" / f"{sc.id}.png"
        contact(tiles, dst, title=f"{sc.id} ({sc.kind}, {meta['dur']:.2f} s) - stills from the page")
        made.append(dst)
        rows.append(dst)
        print("stills", dst)
    return made


# ------------------------------------------------------------------ render, twin, sheets
def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def with_twin(stage: Path, twin: Path, trim: float, dst: Path, dur: float) -> None:
    """The pilot's composite: the stage on top (0-860), the twin cropped to 1080x1060 below it (gen_scenes.with_twin)."""
    lead = f"tpad=start_mode=clone:start_duration={-trim:.3f}," if trim < 0 else ""
    trim = max(trim, 0.0)
    fc = (f"[1:v]trim=start={trim:.3f},setpts=PTS-STARTPTS,{lead}scale=-2:1060,crop=1080:1060:402:0,fps=30,"
          f"tpad=stop_mode=clone:stop_duration=2[t];[0:v]fps=30[s];[s][t]overlay=0:{STAGE_H}:shortest=0,trim=duration={dur:.3f}[v]")
    _ffmpeg("-i", stage, "-i", twin, "-filter_complex", fc, "-map", "[v]", "-an", "-c:v", "libx264", "-crf", "16",
            "-pix_fmt", "yuv420p", "-g", "30", "-keyint_min", "30", dst)


def render(ep: Episode, only: str | None, quality: str | None, twins: dict) -> None:
    rd, fd = ep.out / "renders", ep.out / "footage"
    rd.mkdir(parents=True, exist_ok=True)
    fd.mkdir(parents=True, exist_ok=True)
    for sc in ep.pick(only):
        raw = rd / f"{sc.id}.mp4"
        cmd = [sys.executable, "-m", "tools.editing.editorial.render_picture", str(ep.out / sc.id), "--out", str(raw)]
        if quality:
            cmd += ["--quality", quality]
        subprocess.run(cmd, cwd=engine_root(), check=True)
        dst = fd / f"{sc.id}.mp4"
        if sc.id in twins:
            clip, trim = twins[sc.id]
            with_twin(raw, clip, trim, dst, sc.dur)
        else:  # dense keyframes, muted, exact length: ready to place as footage (compose-editorial-short step 4)
            _ffmpeg("-i", raw, "-t", f"{sc.dur:.3f}", "-an", "-r", "30", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                    "-g", "30", "-keyint_min", "30", dst)
        print(f"rendered {sc.id} -> {dst}")


def sheet_times(meta: dict) -> list[float]:
    dur, ts = meta["dur"], [0.0]
    for b in sorted(meta["beats"], key=lambda b: b["at"]):
        t = round(min(dur - 0.1, b["at"] + 0.6), 2)
        if all(abs(t - x) > 0.35 for x in ts):
            ts.append(t)
    end = round(dur - 0.1, 2)
    if all(abs(end - x) > 0.35 for x in ts):
        ts.append(end)
    if len(ts) > 8:  # keep the opening, the landing and an even spread between
        mid = ts[1:-1]
        ts = [ts[0]] + [mid[round(i * (len(mid) - 1) / 5)] for i in range(6)] + [ts[-1]]
    return sorted(set(ts))


def frame_at(video: Path, t: float, dst: Path) -> None:
    _ffmpeg("-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", dst)


def contact(tiles: list[tuple[Path, str]], dst: Path, tw: int = 270, cols: int | None = None, title: str | None = None) -> None:
    from PIL import Image, ImageDraw, ImageFont
    ims = [(Image.open(p).convert("RGB"), lab) for p, lab in tiles]
    th = round(tw * ims[0][0].height / ims[0][0].width)
    cols = cols or len(ims)
    rows = -(-len(ims) // cols)
    top = 44 if title else 0
    sheet = Image.new("RGB", (cols * (tw + 8) + 8, top + rows * (th + 40) + 8), (24, 24, 24))
    dr = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype(str(VENDOR / "Inter-Variable.ttf"), 20)
    except Exception:  # noqa: BLE001
        font = None
    if title:
        dr.text((10, 12), title, fill=(235, 235, 235), font=font)
    for i, (im, lab) in enumerate(ims):
        x, y = 8 + (i % cols) * (tw + 8), top + 8 + (i // cols) * (th + 40)
        sheet.paste(im.resize((tw, th)), (x, y))
        dr.text((x, y + th + 8), lab, fill=(220, 220, 220), font=font)
    dst.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dst)


def sheets(ep: Episode, only: str | None = None) -> list[Path]:
    made, rows = [], []
    for sc in ep.pick(only):
        meta = json.loads((ep.out / sc.id / "meta.json").read_text())
        video = ep.out / "footage" / f"{sc.id}.mp4"
        if not video.is_file():
            raise KitError(f"{sc.id}: no render; run render first")
        fdir = ep.out / "sheets" / sc.id
        fdir.mkdir(parents=True, exist_ok=True)
        tiles = []
        for t in sheet_times(meta):
            p = fdir / f"{t:05.2f}.png"
            frame_at(video, t, p)
            tiles.append((p, f"{t:.2f} s"))
        dst = ep.out / "sheets" / f"{sc.id}.png"
        contact(tiles, dst, title=f"{sc.id} ({sc.kind}, {meta['dur']:.2f} s)")
        made.append(dst)
        rows.append((sc.id, tiles))
    if rows:
        from PIL import Image
        parts = [Image.open(ep.out / "sheets" / f"{sid}.png") for sid, _ in rows]
        w = max(p.width for p in parts)
        kit = Image.new("RGB", (w, sum(p.height for p in parts)), (24, 24, 24))
        y = 0
        for p in parts:
            kit.paste(p, (0, y))
            y += p.height
        dst = ep.out / "sheets" / "kit-sheet.png"
        kit.save(dst)
        made.append(dst)
    for m in made:
        print("sheet", m)
    return made


# ------------------------------------------------------------------ hand-off: scenes.json entries, critic card, cover
OWN = ("Series kit scene (tools/editing/editorial/repo_kit.py, kit {kind}) in look A; its sources are on screen as a "
       "source line.")


def scene_entries(ep: Episode, prefix: str) -> list[dict]:
    out = []
    for sc in ep.scenes:
        out.append({"id": sc.id, "job": "presenter" if sc.kind == "close" else "show", "form": "footage",
                    "start": r3(sc.s0), "end": r3(sc.s1), "clips": [{"src": f"{prefix}{sc.id}.mp4", "dur": sc.dur}],
                    "push": 1.0, "exit": False, "own_graphic": OWN.format(kind=sc.kind),
                    "plan_beat": sc.d.get("plan_beat", "")})
    return out


VIEWER_JOB = {
    "repo-card": "Know what the repo is, who made it, what it costs and where it runs, at a glance.",
    "stats": "Feel how fast it grew, with the real number landing and its source on screen.",
    "terminal": "See that getting it is one command and how you use it.",
    "flow": "See what stays on your computer and what goes out to the internet, step by step.",
    "quotes": "Hear from real people who used it, with who said it and where.",
    "close": "Know exactly how to get the link: comment the word, the link comes by DM, then follow.",
}


def card(ep: Episode, sc: Scene) -> dict:
    meta = json.loads((ep.out / sc.id / "meta.json").read_text())
    return {
        "spec_id": f"repo-kit-{sc.kind}-{ep.cfg.get('episode', 'episode')}",
        "form": f"repo-kit-{sc.kind}", "variant": "look-a",
        "request": ("Sid, series hub (2026-11-23): one series kit built once at full quality, reused every episode with "
                    "one or two custom mechanism graphics. Look A, paper (\"lets go with A\"); the laptop-boundary "
                    "mechanism stage is the recurring device. After the Yogurt cut: real material first, drawn props "
                    "only where nothing real exists, and then filled, big and specific; motion from the first second."),
        "viewer_job": VIEWER_JOB[sc.kind],
        "style": {"pack": "editorial-v1-9x16"},
        "placement": {"kind": "full-frame", "sits_over": "paper",
                      "note": "top stage only (y 0-860); the twin sits under it" if sc.kind == "close" else ""},
        "canvas": {"w": 1080, "h": 1920, "fps": 30, "duration_s": meta["dur"]},
        "copy": meta["copy"],
        "beats": meta["beats"],
        "inputs": [{"role": "source", "text": sc.d.get("source", "")}] + [{"role": "fact", "text": f} for f in sc.d.get("facts", [])],
    }


def critic_prep(ep: Episode, sc: Scene, against: Path, against_id: str, a_from: float | None, a_to: float | None) -> Path:
    """A manual L5 run folder (make-motion-graphics "Manual runs"): A/B sheets at the same share of each side's
    length, frames named by time, flattened previews, a blind card and a sealed key, the order drawn at random."""
    cand = ep.out / "footage" / f"{sc.id}.mp4"
    if not cand.is_file():
        raise KitError(f"{sc.id}: render it first")
    meta = json.loads((ep.out / sc.id / "meta.json").read_text())
    root = ep.out / "critic" / sc.id
    run_id = next(f"r{n}" for n in range(1, 1000) if not (root / f"r{n}").exists())
    run = root / run_id
    run.mkdir(parents=True)
    cdur = meta["dur"]
    a_from = a_from or 0.0
    if a_to is None:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(against)],
                           capture_output=True, text=True, check=True)
        a_to = float(r.stdout.strip())
    adur = a_to - a_from
    ts = sheet_times(meta)
    sides = [{"id": f"kit-{sc.kind}@{ep.cfg.get('episode', 'episode')}", "role": "candidate", "kind": "candidate",
              "video": cand, "t0": 0.0, "dur": cdur},
             {"id": against_id, "role": "comparator", "kind": "bank-approved", "video": against, "t0": a_from, "dur": adur}]
    random.SystemRandom().shuffle(sides)
    key, moments = {}, [{"t": t, "name": "opening" if i == 0 else ("landing" if i == len(ts) - 1 else f"beat {i}")}
                                 for i, t in enumerate(ts)]
    for L, side in zip("AB", sides):
        (run / L).mkdir()
        tiles = []
        for t in ts:
            st = side["t0"] + min(side["dur"] - 0.05, t / cdur * side["dur"])
            p = run / L / f"{t:.2f}.png"
            frame_at(side["video"], st, p)
            tiles.append((p, f"{t:.2f} s" + ("" if side["role"] == "candidate" else "")))
        contact(tiles, run / f"{L}.png", tw=480, cols=min(4, len(tiles)))
        _ffmpeg("-ss", f"{side['t0']:.3f}", "-i", side["video"], "-t", f"{side['dur']:.3f}", "-an", "-c:v", "libx264", "-crf", "20",
                "-pix_fmt", "yuv420p", run / f"{L}.mp4")
        key[L] = {"id": side["id"], "role": side["role"], "kind": side["kind"],
                  "times_scaled": side["role"] != "candidate", "source": str(side["video"])}
    (run / "moments.json").write_text(json.dumps(moments))
    blind = card(ep, sc)
    blind["comparison_note"] = ("Each side is sampled at the same share of its own length (the sides differ in length "
                                "and subject); tile labels are the candidate's times. The comparator is the closest "
                                "approved pilot scene of the same job, so it shows a different repo.")
    (run / "spec.blind.json").write_text(json.dumps(blind, indent=1, ensure_ascii=False))
    (run / "key.json").write_text(json.dumps(key, indent=1))
    spec = root / "spec.json"
    spec.write_text(json.dumps(card(ep, sc), indent=1, ensure_ascii=False))
    print(json.dumps({"run": str(run), "spec": str(spec), "moments": ts, "critic_log": str(root / "critic.jsonl")}, indent=1))
    return run


COVER = """Cover for {episode} ({owner}/{name}): not drawn by the kit. Use the design-video-thumbnail workflow:
draft a styled native 9:16 cover, then rebuild on a ledger-approved photo of the presenter if you want a face on it
(or choose a faceless concept). Paid generation needs the creator's explicit OK on cost per episode unless a standing
budget covers the series. Brief, headline and colours below come from the episode file's "cover" block.

  1. Concept: read the design-video-thumbnail skill; offer 2-3 cover ideas in words, at least one faceless.
  2. Draft (dry run first; add --yes only after approving cost):
     .venv/bin/python -m tools.thumbnails.generation.make_presenter_edit styled \\
       --name {slug}-cover --style {style} --aspect-ratio 9:16 \\
       --brief "{brief}" \\
       --text "{headline}" --colours "{colours}" \\
       --identity <ledger-approved presenter image>{refs}
  3. Keep the presenter's face: rebuild the picked draft on the approved base image{likeness_note}:
     .venv/bin/python -m tools.thumbnails.generation.make_presenter_edit rebuild \\
       <ledger-approved presenter image> --design <picked draft.png> --name {slug}-cover-final --model gpt25 --n 2{refs}
  4. Check and pick through review-video-thumbnails; write publish/cover/generation-receipt.json.
"""


def cover(ep: Episode) -> str:
    c = ep.cfg.get("cover", {})
    refs = "".join(f" \\\n       --ref <logos-dir>/{r}/{r}-tile.png" for r in c.get("logos", []))
    likeness = c.get("likeness_id") or ""
    likeness_note = f" (base likeness id {likeness})" if likeness else ""
    return COVER.format(episode=ep.cfg.get("episode", "?"), owner=ep.repo["owner"], name=ep.repo["name"],
                        slug=re.sub(r"[^a-z0-9]+", "-", ep.repo["name"].lower()).strip("-"),
                        style=c.get("style", "colour-pair"), brief=c.get("brief", "<one sentence: presenter and the hero object>"),
                        headline=c.get("headline", "<3-5 WORD HEADLINE>"), colours=c.get("colours", "<deep cool field>,<warm pop>"),
                        likeness_note=likeness_note, refs=refs)


# ------------------------------------------------------------------ self-test
def self_test() -> None:
    timing = {"lines": [
        {"start_s": 0.0, "end_s": 6.0, "words": [{"w": w, "t_s": 0.3 + 0.4 * i} for i, w in enumerate(
            "It's called demo-repo. It's free, open source, and runs in Claude Code and Codex.".split())]},
        {"start_s": 6.2, "end_s": 12.0, "words": [{"w": w, "t_s": 6.3 + 0.4 * i} for i, w in enumerate(
            "It has 1,200 stars. Install it, run it, and it asks the web from your laptop.".split())]},
        {"start_s": 12.2, "end_s": 20.0, "words": [{"w": w, "t_s": 12.3 + 0.4 * i} for i, w in enumerate(
            "Want the link? Just comment the word DEMO, and I'll send it straight to your DMs. And follow for more.".split())]}]}
    c = Cues(timing)
    assert abs(c.at("1:free") - (0.3 + 0.4 * 4)) < 1e-9, c.at("1:free")
    assert abs(c.at("1:open+0.1") - (0.3 + 0.4 * 5 + 0.1)) < 1e-9
    assert abs(c.at("1:it's#1") - (0.3 + 0.4 * 3)) < 1e-9
    assert abs(c.at("1:demo-repo") - 1.1) < 1e-9
    for bad in ("1:nothing", "9:free", "x"):
        try:
            c.at(bad)
            raise AssertionError(bad)
        except (KitError, IndexError):
            pass
    assert sheet_times({"dur": 5.0, "beats": [{"at": 1.0}, {"at": 1.1}, {"at": 3.0}]}) == [0.0, 1.6, 3.6, 4.9]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "timing.json").write_text(json.dumps(timing))
        ep_cfg = {"series": "trending-repos", "episode": "SELFTEST", "timing": "timing.json",
                  "repo": {"owner": "acme", "name": "demo-repo", "display": "demo", "one_line": "A small demo for the kit test."},
                  "scenes": [
                      {"id": "card", "kit": "repo-card", "start": 0.0, "end": "2:it", "name_at": "1:demo-repo",
                       "pills": [{"text": "Free", "at": "1:free"}, {"text": "Open source", "at": "1:open"}],
                       "platforms": [{"logo": "claudecode", "name": "Claude Code", "at": "1:claude"},
                                     {"logo": "codex", "name": "Codex", "at": "1:codex"}], "source": "github.com/acme/demo-repo"},
                      {"id": "stars", "kit": "stats", "start": "2:it", "end": "2:install", "title": "GitHub",
                       "counter": {"from": 0, "to": 1200, "at": "2:has", "label": "stars"},
                       "series": [{"date": "2026-01-01", "value": 0}, {"date": "2026-06-01", "value": 500, "note": "trending"},
                                  {"date": "2026-11-01", "value": 1200}]},
                      {"id": "term", "kit": "terminal", "start": "2:install", "end": "2:asks", "title": "Install",
                       "lines": [{"cmd": "npx skills add acme/demo-repo", "at": "2:install"}, {"out": "done", "ok": True, "at": "2:run"}]},
                      {"id": "flow", "kit": "flow", "start": "2:asks", "end": 12.2,
                       "inside": [{"id": "a", "label": "Agent", "glyph": "chat", "at": "2:asks"}],
                       "outside": [{"id": "w", "label": "Web", "glyph": "globe"}],
                       "links": [{"from": "a", "to": "w", "item": "query", "at": "2:web"}]},
                      {"id": "close", "kit": "close", "start": 12.2, "end": 20.0, "keyword": "demo", "keyword_at": "3:demo",
                       "dm_at": "3:send", "follow_at": "3:follow"}]}
        (tmp / "ep.json").write_text(json.dumps(ep_cfg))
        ep = Episode(tmp / "ep.json")
        made = build(ep)
        assert [m["id"] for m in made] == ["card", "stars", "term", "flow", "close"]
        html_ = (ep.out / "close" / "index.html").read_text()
        assert "github.com/acme/demo-repo" in html_ and 'id="k3"' in html_
        assert "Claude Code" in json.loads((ep.out / "card" / "meta.json").read_text())["copy"]
        assert len(scene_entries(ep, "assets/")) == 5
        bad = dict(ep_cfg, scenes=[dict(ep_cfg["scenes"][4], keyword="x1")])
        (tmp / "bad.json").write_text(json.dumps(bad))
        try:
            build(Episode(tmp / "bad.json", tmp / "badout"))
            raise AssertionError("bad keyword accepted")
        except KitError:
            pass
        assert "make_presenter_edit styled" in cover(ep)
    print("repo_kit self-test: ok")


def main(argv=None) -> int:
    from tools.shared.venv import reexec_in_workspace_venv
    reexec_in_workspace_venv("PIL")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    for name in ("build", "check", "stills", "render", "sheet", "scenes", "cover"):
        s = sp.add_parser(name)
        s.add_argument("episode", type=Path)
        s.add_argument("--out", type=Path)
        s.add_argument("--only")
        if name == "render":
            s.add_argument("--quality", choices=["draft", "looks", "delivery"])
            s.add_argument("--twin", action="append", default=[], help="SCENE=clip.mp4[@trim seconds into the clip]")
        if name == "scenes":
            s.add_argument("--prefix", default="assets/", help="path of the footage files from the Short's build folder")
    for name in ("card", "critic-prep"):
        s = sp.add_parser(name)
        s.add_argument("episode", type=Path)
        s.add_argument("scene")
        s.add_argument("--out", type=Path)
        if name == "critic-prep":
            s.add_argument("--against", type=Path, required=True)
            s.add_argument("--against-id", default=None)
            s.add_argument("--against-from", type=float)
            s.add_argument("--against-to", type=float)
    a = ap.parse_args(argv)
    if a.self_test:
        self_test()
        return 0
    if not a.cmd:
        ap.print_help()
        return 2
    try:
        ep = Episode(a.episode, a.out)
        if a.cmd == "build":
            build(ep, a.only)
        elif a.cmd == "check":
            return 0 if probe(ep, a.only)["passed"] else 1
        elif a.cmd == "render":
            twins = {}
            for spec_ in a.twin:
                sid, _, rest = spec_.partition("=")
                clip, _, trim = rest.partition("@")
                twins[sid] = (Path(clip).resolve(), float(trim or 0))
            render(ep, a.only, a.quality, twins)
        elif a.cmd == "sheet":
            sheets(ep, a.only)
        elif a.cmd == "stills":
            stills(ep, a.only)
        elif a.cmd == "scenes":
            print(json.dumps(scene_entries(ep, a.prefix), indent=1, ensure_ascii=False))
        elif a.cmd == "cover":
            print(cover(ep))
        elif a.cmd in ("card", "critic-prep"):
            sc = next((s for s in ep.scenes if s.id == a.scene), None)
            if not sc:
                raise KitError(f"no scene {a.scene}")
            if a.cmd == "card":
                print(json.dumps(card(ep, sc), indent=1, ensure_ascii=False))
            else:
                critic_prep(ep, sc, a.against.resolve(), a.against_id or f"pilot:{a.against.stem}", a.against_from, a.against_to)
    except KitError as e:
        print(f"repo_kit: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
