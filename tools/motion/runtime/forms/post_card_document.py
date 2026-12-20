"""Document highlight (post-card / document): a real page inks onto the map as a torn paper card, the camera pans to
centre it, its maker's badge rides alongside, then the key words light up. Johnny Harris effect D, measured 47 of 47
(study 2026-10-johnny-harris, motion/05-doc-highlight/recipe.json), in the documentary style's night atlas look.

form_params:
  meta:   "ANTHROPIC · NOV 25, 2024"                 small caps line on the card
  title:  "Introducing the Model Context Protocol"   the page's own title, word for word
  body:   "... (MCP), [[a new standard ...]], ..."   the page's own words; [[double brackets]] mark the highlight
  source: "anthropic.com/news/model-context-protocol · Nov 25, 2024"   the source line, bottom right
  rider:  {"logo": "anthropic", "name": "Anthropic"}  the maker's badge that slides in beside the card (optional)
  strip:  {"year": "NOV 2024", "number": "03", "title": "The first big unlock"}   the chapter strip (optional)
  around: [{"logo": "claude", "name": "Claude", "xy": [x, y]}]   badges already on the map (graphic space, before the pan)
Times (seconds from the graphic's start) are the recipe's: ink power2.out 0.25-2.38 s; camera pan power1.out
0.56-5.23 s; rider sine.out 0.48-5.59 s; glow power1.inOut 1.19-3.25 s; highlight expo.out 1.98-5.61 s; the glow
dims to 0.76 of its rise after 5.6 s. Every word on the card must be the real page's (data truth gate).
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))


import html

from tools.motion.runtime import documentary as doc

CARD_W, PAD = 860, 58
PAN = 560  # px the camera travels to bring the card to the centre (his 1,022 px at a wider framing)


def from_spec(spec, params, ctx):
    L = doc.look()
    W, H = spec["canvas"]["w"], spec["canvas"]["h"]
    T = ctx["seconds"]
    title, body_txt = params.get("title", ""), params.get("body", "")
    if not (title and body_txt and params.get("source")):
        raise ValueError("document needs form_params.title, body and source (the real page's words and where from)")
    # the card's final place is the frame centre; it starts PAN px to the right and the camera brings it in
    cx0 = W / 2 + PAN - CARD_W / 2
    terr, terr_css = doc.hatch([(cx0 + 200, 520, 420, 300, -6), (cx0 - 520, 640, 300, 220, 4), (cx0 + 900, 300, 260, 180, 8)],
                               L["ink"])
    clip_svg, plan = doc.drip_clip("ink", CARD_W, 760)
    around, around_assets, around_css = doc.around(ctx["root"], params.get("around"))
    card = (f'<div id="card" data-layout-allow-overflow style="left:{cx0:.0f}px;top:200px"><div id="card-in" data-layout-allow-overflow><div class="meta" data-role="sub">'
            f'{html.escape(params.get("meta", ""))}</div><div class="title" data-role="title">{html.escape(title)}</div>'
            f'<p data-role="body">{doc.mark_html(body_txt)}</p></div></div>')
    rider, assets = "", dict(around_assets)
    r = params.get("rider") or {}
    if r.get("logo"):
        f, src = doc.logo_asset(ctx["root"], r["logo"], "white", r.get("logo_file"))
        assets[f] = src
        rider = f'<div id="rider">{doc.badge_html("rider", 0, 0, 66, f, r.get("name", ""), r.get("sub", ""))}</div>'
    s = params.get("strip") or {}
    strip = doc.strip_html(s.get("year", ""), s.get("number", ""), s.get("title", ""))
    body = (f'{clip_svg}<div id="ground"></div><div id="vignette"></div><div id="cam">{doc.ground(W, H, pad=PAN + 240)}{terr}{around}{card}</div>'
            f'{rider}{strip}<div class="source" data-role="credit">{html.escape(params["source"])}</div>')
    rx0, rx1, ry0, ry1 = W / 2 - CARD_W / 2 - 330, W / 2 - CARD_W / 2 - 110, 420, 390
    script = (
        'gsap.set("#cam", {x: 0, y: 0, scale: 1, transformOrigin: "960px 540px"});'
        f'tl.to("#cam", {{x: -{PAN}, ease: "power1.out", duration: 4.67}}, 0.563);'
        f'tl.to("#cam", {{scale: 1.03, ease: "none", duration: {T:.2f}}}, 0);'
        + doc.drip_js(plan, 0.25, 2.38)
        + 'gsap.set("#card-in > *", {opacity: 0}); tl.to("#card-in > *", {opacity: 1, ease: "power1.out", duration: 0.7}, 0.9);'
        + (f'gsap.set("#rider", {{x: {rx0:.0f}, y: {ry0:.0f}, opacity: 0}});'
           'tl.set("#rider", {opacity: 1}, 0);'
           f'tl.to("#rider", {{x: {rx1:.0f}, ease: "sine.out", duration: 5.11}}, 0.48);'
           f'tl.to("#rider", {{y: {ry1:.0f}, ease: "sine.out", duration: 3.65}}, 0.48);' if rider else "")
        + 'gsap.set(".hl", {"--hl": 0, "--glow": 0});'
        'tl.to(".hl", {"--glow": 1, ease: "power1.inOut", duration: 2.06}, 1.19);'
        'tl.to(".hl", {"--hl": 1, ease: "expo.out", duration: 3.63}, 1.98);'
        f'tl.to(".hl", {{"--glow": 0.76, ease: "power1.out", duration: {max(T - 5.6, 0.3):.2f}}}, 5.6);'
        + ('gsap.set("#strip", {xPercent: -50, left: "50%"});' if strip else ""))
    css = doc.base_css(L, W, H) + doc.badge_css(L, 66) + around_css + terr_css + f"""
.strip {{ transform: none; }}
#card {{ position: absolute; width: {CARD_W}px; clip-path: url(#ink); }}
#card-in {{ padding: 54px {PAD + 2}px 60px; background: {L['card']}; color: {doc.CARD_INK}; transform: rotate(-1.2deg);
  box-shadow: 0 26px 60px rgba(0,0,0,.45); clip-path: {doc.TORN}; }}
#card .meta {{ font: 600 22px/1 "Inter"; letter-spacing: 2.2px; color: {doc.CARD_SUB}; margin-bottom: 22px; }}
#card .title {{ font: italic 400 52px/1.1 "Source Serif 4 Italic"; margin-bottom: 28px; }}
#card p {{ font: 400 34px/1.42 "Source Serif 4"; }}
.hl {{ --hl: 0; --glow: 0; color: inherit; border-radius: 3px; padding: 0 4px;
  background: rgba(91,140,255, calc(var(--hl) * 0.30));
  box-shadow: 0 0 calc(var(--glow) * 24px) rgba(91,140,255, calc(var(--glow) * 0.6));
  -webkit-box-decoration-break: clone; box-decoration-break: clone; }}
#rider {{ position: absolute; left: 0; top: 0; }}
"""
    return body, script, css, doc.FONTS, assets
