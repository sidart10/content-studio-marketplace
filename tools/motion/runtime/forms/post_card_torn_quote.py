"""Torn quote (post-card / torn-quote): someone's exact words on a torn card over the map. The camera zooms and pans
in to it, the card is uncovered through ink drips, the quote types on letter by letter, then a slow push holds it.
Johnny Harris effect B (study 2026-10-johnny-harris, motion/02-torn-quote-bar/recipe.json; the recipe is from hand
measures and not yet `ready`), in the documentary style's night atlas look. His dark red card becomes a near-black
card with a torn dark-paper edge (no brown or red in Sid's brand); the quote marks carry the blue.

form_params:
  quote:  "we built muse from scratch, but it is definitely heavily inspired as a product by openclaw."
          the person's exact words (data truth gate); keep the source's own casing
  credit: "Nat Friedman, Meta"        who said it
  where:  "on X · Sep 21, 2026"       where and when (optional)
  around: [{"logo": "openclaw", "name": "OpenClaw", "xy": [420, 760]}]   badges already on the map, dimmed, that the
                                      zoom leaves behind (the scene opens on the map, not on an empty ground)
  chars_per_s: 16                     typing rate (his 205 px/s was measured at his frame-0 scale; this is set by the
                                      quote's length so it finishes before the push)
  strip:  {"year": ..., "number": ..., "title": ...}   the chapter strip (optional)
From the recipe: zoom 1 to 1.414 with a pan, power2.out, 0.06-3.84 s; ink drips 0.38-2.0 s; each letter flicks on
and brightens for 1.4 s on power1.out; the push from 1.414 to 1.455 on power1.in from 3.84 s (his starts 3.48 s, under the zoom's tail) to the end.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))


import html

from tools.motion.runtime import documentary as doc

CARD_W = 780
FOCUS = (1216, 622)  # the card's centre in graphic space; his pan (-759, -340) at 1.414 lands it on the frame centre


def from_spec(spec, params, ctx):
    L = doc.look()
    W, H = spec["canvas"]["w"], spec["canvas"]["h"]
    T = ctx["seconds"]
    quote, credit = params.get("quote", ""), params.get("credit", "")
    if not (quote and credit):
        raise ValueError("torn-quote needs form_params.quote (exact words) and credit (who said it)")
    rate = float(params.get("chars_per_s", 16))
    letters = "".join(f'<span class="q" id="q{i}">{html.escape(c) if c != " " else " "}</span>' for i, c in enumerate(quote))
    where = params.get("where", "")
    cx, cy = FOCUS
    clip_svg, plan = doc.drip_clip("qink", CARD_W + 40, 520, n=26, seed=9)
    card = (f'<div id="qcard" style="left:{cx - CARD_W / 2 - 20:.0f}px;top:{cy - 230:.0f}px"><div id="qrim"><div id="qface">'
            f'<div class="qt" data-role="quote"><span class="mk">“</span>{letters}<span class="mk" id="qend">”</span></div>'
            f'<div class="qc" data-role="credit">{html.escape(credit)}{(" · " + html.escape(where)) if where else ""}</div>'
            '</div></div></div>')
    terr, terr_css = doc.hatch([(cx - 360, cy - 80, 520, 300, -4), (cx + 520, cy + 260, 360, 220, 7), (360, 300, 300, 200, 3)],
                               L["ink"])
    s = params.get("strip") or {}
    strip = doc.strip_html(s.get("year", ""), s.get("number", ""), s.get("title", ""))
    around, assets, around_css = doc.around(ctx["root"], params.get("around"))
    body = (f'{clip_svg}<div id="ground"></div><div id="vignette"></div><div id="cam">{doc.ground(W + 900, H + 600)}{terr}{around}'
            f'{card}</div>{strip}')
    tx, ty = W / 2 - 1.4143 * cx, H / 2 - 1.4143 * cy
    t_type = 0.6
    js = [
        'gsap.set("#cam", {x: 0, y: 0, scale: 1, transformOrigin: "0px 0px"});'
        f'tl.to("#cam", {{x: {tx:.1f}, y: {ty:.1f}, scale: 1.4143, ease: "power2.out", duration: 3.78}}, 0.063);'
        f'tl.to("#cam", {{scale: 1.4551, x: {W / 2 - 1.4551 * cx:.1f}, y: {H / 2 - 1.4551 * cy:.1f}, ease: "power1.in", '
        f'duration: {max(T - 3.843, 0.5):.3f}}}, 3.843);',
        doc.drip_js(plan, 0.38, 2.0, ease="power1.out"),
        'gsap.set(".q", {opacity: 0});gsap.set("#qend", {opacity: 0});',
    ]
    for i in range(len(quote)):
        t = t_type + i / rate
        js.append(f'tl.set("#q{i}", {{opacity: 0.42}}, {t:.3f});tl.to("#q{i}", {{opacity: 1, ease: "power1.out", duration: 1.4}}, {t:.3f});')
    js.append(f'tl.set("#qend", {{opacity: 1}}, {t_type + len(quote) / rate:.3f});')
    if strip:
        js.append('gsap.set("#strip", {xPercent: -50, left: "50%"});')
    css = doc.base_css(L, W, H) + doc.badge_css(L, 44) + around_css + terr_css + f"""
.strip {{ transform: none; }}
#qcard {{ position: absolute; width: {CARD_W + 40}px; clip-path: url(#qink); }}
#qrim {{ padding: 10px; background: #3A3F4B; clip-path: {doc.TORN}; transform: rotate(1.4deg);
  filter: drop-shadow(0 22px 40px rgba(0,0,0,.55)); }}
#qface {{ background: #1A1C23; padding: 52px 58px 46px; clip-path: {doc.TORN}; }}
.qt {{ color: #F3F2EE; font: 400 46px/1.32 "Source Serif 4"; }}
.mk {{ color: {doc.ACCENT}; }}
.qc {{ margin-top: 30px; color: #A3A7B1; font: 500 24px/1 "Inter"; letter-spacing: .02em; }}
"""
    return body, "".join(js), css, doc.FONTS, assets
