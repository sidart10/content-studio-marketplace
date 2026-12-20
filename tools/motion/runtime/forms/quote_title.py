"""Title-card recipe, quote variants: a person's own words as the title, never a fact on a card.

    page(concept, quote, attribution, image=None, seconds=5.0) -> (body, script, css, fonts, assets) for project.make()

Concepts (Phase-0 board, 2026-10-18; Sid chose "quote Dad's line" for "3,000 miles later!"):
  print    the moment as a white-bordered print on paper, the quote set under it in Source Serif italic, word by word
  road     a landscape clip/still full frame, quote lower-left in Newsreader, a soft bottom shade (no halos)
  counter  ink odometer on paper: digits roll to the number with no overshoot, then the rest of the quote; quote
           marks and attribution make it read as his words
Rules: muted, no white halos/strokes, type within the pack's limits (vlog pack: titles <= 12 % of frame height),
tabular figures, numbers never overshoot, final hold breathes (slow push), full frame at 0 s.
Initial states are set with gsap.set, never CSS transforms or opacity on tweened elements (HyperFrames lint
gsap_css_transform_conflict; motion-system review 2026-10-18). word_times / cue_s: the quote's words land on the
speaker's own word timings (seconds from the card's start) instead of an even stagger.
Known open item: counter's frame 0 is a lone "“0" on paper (frame0-empty) until the concept is picked.
"""

from __future__ import annotations

import html
import re

INK, PAPER = "#2B2620", "#ECE5D8"


def _width(text: str, font: str, px: int, weight: int = 400) -> float:
    """Advance width of text in the vendored font (Pillow), else a 0.55 em per glyph estimate."""
    try:
        from PIL import ImageFont
        from ..versions import FONTS, FONT_FILES
        f = ImageFont.truetype(str(FONTS / FONT_FILES[font]), px)
        try:
            vals = []
            for ax in f.get_variation_axes():
                nm = ax.get("name", "")
                nm = (nm.decode() if isinstance(nm, bytes) else str(nm)).lower()
                vals.append(weight if nm.startswith("weight") else
                            max(ax["minimum"], min(ax["maximum"], px)) if nm.startswith("optical") else ax["default"])
            f.set_variation_by_axes(vals)
        except Exception:
            pass
        return f.getlength(text)
    except Exception:
        return 0.55 * px * len(text)


def page(concept: str, quote: str, attribution: str, image: str | None = None, seconds: float = 5.0,
         cue_s: float | None = None, word_times: list[float] | None = None):
    q = html.escape(quote)
    att = html.escape(attribution)
    assets = {"bg.png": image} if image else {}
    fonts = ("Newsreader", "Source Serif 4 Italic", "Inter")
    if concept == "print":
        css = f"""
#paper {{ position: absolute; inset: 0; background: {PAPER}; }}
.print {{ position: absolute; left: 50%; top: 44%; width: 820px; height: 615px; margin: -307px 0 0 -410px;
  background: #fbfaf6; padding: 18px; box-shadow: 0 18px 40px rgba(40,30,20,.25), 0 2px 6px rgba(40,30,20,.18);
  transform: rotate(-1.2deg); }}
.print img {{ width: 784px; height: 579px; object-fit: cover; display: block; }}
.q {{ position: absolute; left: 0; right: 0; top: 820px; text-align: center; color: {INK};
  font: italic 500 64px/1.1 "Source Serif 4 Italic"; }}
.q span {{ display: inline-block; margin: 0 .12em; }}
.att {{ position: absolute; left: 0; right: 0; top: 915px; text-align: center; color: {INK}; opacity: 0;
  font: 500 24px/1 "Inter"; letter-spacing: .22em; text-transform: uppercase; }}"""
        ws = q.split()
        times = word_times or [(cue_s if cue_s is not None else 0.7) + 0.32 * i for i in range(len(ws))]
        words = "".join(f'<span id="w{i}">{w}</span>' for i, w in enumerate(ws))
        body = (f'<div id="paper"></div><div class="print" id="pr"><img src="assets/bg.png"/></div>'
                f'<div class="q" data-role="title">{words}</div><div class="att" data-role="sub">— {att}</div>')
        script = ('gsap.set(".q span", {opacity: 0, y: 8});'
                  'tl.fromTo("#pr", {scale: 1.0}, {scale: 1.035, duration: T, ease: "sine.inOut"}, 0);'
                  + "".join(f'tl.to("#w{i}", {{opacity: 1, y: 0, duration: 0.45, ease: "power2.out"}}, {t:.3f});'
                            for i, t in enumerate(times))
                  + f'tl.to(".att", {{opacity: .8, duration: 0.6, ease: "power2.out"}}, {max(times[-1] + 0.7, 2.4):.3f});')
    elif concept == "road":
        css = f"""
#bg {{ position: absolute; inset: -2%; background: url("assets/bg.png") center / cover no-repeat; }}
#shade {{ position: absolute; inset: 0; background: linear-gradient(180deg, transparent 52%, rgba(20,16,12,.55) 100%); }}
.q {{ position: absolute; left: 120px; bottom: 150px; color: #F4EEE3; font: 450 88px/1.02 "Newsreader";
  letter-spacing: -.01em; }}
.att {{ position: absolute; left: 124px; bottom: 102px; color: #F4EEE3; opacity: 0;
  font: 500 24px/1 "Inter"; letter-spacing: .22em; text-transform: uppercase; }}"""
        body = (f'<div id="bg"></div><div id="shade"></div><div class="q" data-role="title">&ldquo;{q}&rdquo;</div>'
                f'<div class="att" data-role="sub">— {att}</div>')
        q_at = cue_s if cue_s is not None else (word_times[0] if word_times else 0.6)
        script = ('tl.fromTo("#bg", {scale: 1.0, x: 0}, {scale: 1.05, x: -30, duration: T, ease: "sine.inOut"}, 0);'
                  f'tl.fromTo(".q", {{opacity: 0, y: 12}}, {{opacity: 1, y: 0, duration: 0.8, ease: "power2.out"}}, {q_at:.3f});'
                  f'tl.to(".att", {{opacity: .85, duration: 0.6, ease: "power2.out"}}, {q_at + 0.9:.3f});')
    elif concept == "counter":
        m = re.match(r"\s*([\d,]+)\s*(.*)", quote)
        num, rest = (m.group(1), m.group(2)) if m else ("0", quote)
        n = int(num.replace(",", ""))
        numw = _width(f"{n:,}", "Newsreader", 150) * 0.99 + 4   # reserve the final width: the row never slides
        css = f"""
#paper {{ position: absolute; inset: 0; background: {PAPER}; }}
.row {{ position: absolute; left: 0; right: 0; top: 400px; text-align: center; color: {INK}; white-space: nowrap; }}
.num {{ font: 400 150px/1 "Newsreader"; font-variant-numeric: tabular-nums lining-nums; letter-spacing: -.01em;
  display: inline-block; text-align: right; min-width: {numw:.0f}px; }}
.rest {{ font: italic 500 72px/1 "Source Serif 4 Italic"; opacity: 0; margin-left: .25em; }}
.qm {{ font: 400 150px/1 "Newsreader"; opacity: .55; }}
.rule {{ position: absolute; left: 50%; top: 600px; width: 520px; height: 2px; margin-left: -260px; background: {INK};
  opacity: .5; transform-origin: 0 50%; }}
.att {{ position: absolute; left: 0; right: 0; top: 640px; text-align: center; color: {INK}; opacity: 0;
  font: 500 24px/1 "Inter"; letter-spacing: .22em; text-transform: uppercase; }}"""
        body = (f'<div id="paper"></div><div class="row" data-role="title"><span class="qm">&ldquo;</span>'
                f'<span class="num" id="n">0</span><span class="rest">{html.escape(rest)}</span>'
                f'<span class="qm" id="close">&rdquo;</span></div><div class="rule"></div><div class="att" data-role="sub">— {att}</div>')
        # initial states with gsap.set, outside the timeline: a CSS scaleX(0) fights GSAP's transform (HyperFrames
        # lint gsap_css_transform_conflict) and a tl.set at 0 does not render at frame 0 (gsap_timeline_set_initial_hide)
        script = (f'const o = {{v: 0}}; const el = document.getElementById("n");'
                  'gsap.set(".rule", {scaleX: 0}); gsap.set("#close", {opacity: 0});'
                  f'tl.to(o, {{v: {n}, duration: 2.0, ease: "power3.out", onUpdate: () => {{'
                  f'el.textContent = Math.min({n}, Math.round(o.v)).toLocaleString("en-US"); }}}}, 0.3);'
                  'tl.to(".rest", {opacity: 1, duration: 0.6, ease: "power2.out"}, 2.2);'
                  'tl.to("#close", {opacity: .55, duration: 0.6, ease: "power2.out"}, 2.2);'
                  'tl.to(".rule", {scaleX: 1, duration: 1.0, ease: "power2.inOut"}, 2.5);'
                  'tl.to(".att", {opacity: .8, duration: 0.6, ease: "power2.out"}, 3.0);'
                  'tl.fromTo(".row", {scale: 1.0}, {scale: 1.02, duration: T, ease: "sine.inOut"}, 0);')
    else:
        raise ValueError(concept)
    return body, script, css, fonts, assets


def caption(quote: str, attribution: str, word_times: list[float] | None = None, top: int = 900,
            attribution_at: float | None = None, color: str = INK, size: int = 60, dash: bool = True):
    """Transparent overlay: the quote typed under a print that Resolve places (the moving clip stays live and graded).

    word_times: seconds from the overlay's start at which each word lands, taken from the speaker's own word timings
    so the type keeps pace with the voice; default is an even 0.32 s stagger from 0.4 s. No halo, no stroke: the
    paper plate behind it is the contrast. dash=False drops the leading dash when the line names no speaker (a dash
    before a place and date reads as a missing name: cut review v10n). Returns the same tuple as page()."""
    words = quote.split()
    times = word_times or [0.4 + 0.32 * i for i in range(len(words))]
    if len(times) != len(words):
        raise ValueError(f"{len(words)} words, {len(times)} word times")
    att_t = attribution_at if attribution_at is not None else times[-1] + 0.7
    css = f"""
.q {{ position: absolute; left: 0; right: 0; top: {top}px; text-align: center; color: {color};
  font: italic 500 {size}px/1.1 "Source Serif 4 Italic"; }}
.q span {{ display: inline-block; margin: 0 .12em; }}
.att {{ position: absolute; left: 0; right: 0; top: {top + int(size * 1.45)}px; text-align: center; color: {color};
  opacity: 0; font: 500 24px/1 "Inter"; letter-spacing: .2em; text-transform: uppercase; }}"""
    spans = "".join(f'<span id="w{i}">{html.escape(w)}</span>' for i, w in enumerate(words))
    body = f'<div class="q" data-role="title">{spans}</div>' + (
        f'<div class="att" data-role="sub">{"— " if dash else ""}{html.escape(attribution)}</div>' if attribution else "")
    script = 'gsap.set(".q span", {opacity: 0, y: 8});' + "".join(
        f'tl.to("#w{i}", {{opacity: 1, y: 0, duration: 0.35, ease: "power2.out"}}, {t:.3f});' for i, t in enumerate(times))
    if attribution:
        script += f'tl.to(".att", {{opacity: .75, duration: 0.6, ease: "power2.out"}}, {att_t:.3f});'
    script += 'tl.to(".q, .att", {opacity: 0, duration: 0.5, ease: "power1.in"}, T - 0.55);'
    return body, script, css, ("Source Serif 4 Italic", "Inter"), {}
