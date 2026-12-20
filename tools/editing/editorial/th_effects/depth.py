"""Depth effects: the presenter cut-out is used as a layer of its own, so a graphic sits behind him, around him, or
he breaks out of it. From the 2026-10-19 tenfoldmarc study (creator-studies/2026-10-tenfoldmarc/effects-catalogue.md),
rebuilt for Sid's tight close-ups and the editorial kit.

  frame-break   the take shrinks into a rounded card over a blurred copy of itself; his head rises out over the
                card's top edge (the card's rim sits under the cut-out), then it grows back
  green-screen  the room goes dark ink, the take shrinks to the bottom of the frame and a clip (or still) plays in a
                card above his head: him reacting under a launch demo or a post
  orbit         Sid's own covers circle his head like a crown; the far ones pass behind his hair
  cover         a magazine cover: a masthead behind his head, a hairline frame, kickers, and a cover line when there
                is room under the chin
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

import math

from ._common import IN, OUT, esc, t
from ._head import choke, face_hole, face_in, head_oval, punch_before, side_strips, to_screen, wraps
from .compare import LOGOS, tile_uri

KINDS = ("frame-break", "green-screen", "orbit", "cover")
RESTAGE = ("frame-break", "green-screen")  # auto punch-ins skip these lines
BEHIND = ("orbit", "cover")
NEEDS_CUT = ("frame-break",)
BACKDROP = ("frame-break",)
OWN_LABEL = ("frame-break", "green-screen", "orbit", "cover")

IMG = (".png", ".jpg", ".jpeg", ".webp")
P3, IO = '"power3.out"', '"power3.inOut"'

CSS = """
.th-fb-rim { position: absolute; box-sizing: border-box; border: 14px solid #f3eee5; box-shadow: 0 40px 70px -20px rgba(0,0,0,.55); }  /* a phone's cream bezel; the shadow falls below it only */
.th-gs-fill { position: absolute; inset: 0; background: radial-gradient(ellipse 120% 80% at 50% 30%, #2b2824 0%, #161412 62%, #0e0d0c 100%); }
.th-gs-card { position: absolute; overflow: hidden; border-radius: 30px; box-shadow: 0 26px 60px rgba(0,0,0,.5); }
.th-gs-card img { width: 100%; height: 100%; object-fit: cover; }
.th-gs-tag { position: absolute; display: flex; align-items: center; gap: 10px; height: 46px; padding: 0 18px; box-sizing: border-box; border-radius: 999px; background: rgba(250,250,248,.95); color: var(--ink); font-weight: 700; font-size: 24px; white-space: nowrap; }
.th-gs-tag i { width: 11px; height: 11px; border-radius: 50%; background: var(--accent); }
.th-orbit-card { position: absolute; left: 0; top: 0; }
.th-orbit-card .in { width: 100%; height: 100%; box-sizing: border-box; border: 4px solid #fff; border-radius: 14px; overflow: hidden; background: #fff; box-shadow: 0 12px 28px rgba(25,23,20,.22); }
.th-orbit-card img { width: 100%; height: 100%; object-fit: cover; border-radius: 10px; }
.th-orbit-card.logo .in { border: none; border-radius: 30px; background: transparent; box-shadow: 0 14px 30px rgba(25,23,20,.28); }
.th-orbit-card.logo img { border-radius: 30px; object-fit: contain; }
.th-cover-frame { position: absolute; left: 44px; top: 44px; right: 44px; bottom: 44px; box-sizing: border-box; border: 2px solid currentColor; opacity: .55; }
.th-cover-mast { position: absolute; left: 0; right: 0; margin: 0 auto; width: fit-content; white-space: nowrap; font-weight: 900; letter-spacing: 0.01em; line-height: .86; }
.th-cover-mast .m { display: inline-block; overflow: hidden; vertical-align: top; }
.th-cover-mast .lt { display: inline-block; }
.th-cover-kick { position: absolute; font-weight: 700; font-size: 21px; letter-spacing: 0.2em; line-height: 1.35; text-transform: uppercase; }
.th-cover-line { position: absolute; left: 96px; width: 888px; text-align: center; }
.th-cover-line small { display: block; font-weight: 700; font-size: 20px; letter-spacing: 0.22em; text-transform: uppercase; opacity: .8; }
.th-cover-line b { display: block; margin-top: 10px; font-weight: 800; font-size: 54px; letter-spacing: -0.03em; line-height: 1.02; }
"""

_COVERS = ["assets/covers/s01-not-learning.png", "assets/covers/s02-rereads-everything.png",
           "assets/covers/s03-long-chats.png", "assets/covers/s05-four-places.png",
           "assets/covers/merged-changes.png"]

EXAMPLE = {
    "frame-break": {"kind": "frame-break"},
    "green-screen": {"kind": "green-screen", "src": "assets/take.mp4", "tag": "Official demo"},
    "orbit": {"kind": "orbit", "covers": _COVERS},
    "cover": {"kind": "cover", "text": "STUDIO", "kickers": ["The AI issue", "No editor needed"],
              "kicker": "How it was made", "line": "Claude edited this reel"},
}


def _src(c):
    return c if isinstance(c, str) else c["src"]


def _media(ctx, src):
    ctx.build.media.append(src)
    return esc(src)


def render(ctx, e):
    return {"frame-break": _frame_break, "green-screen": _green, "orbit": _orbit, "cover": _cover}[e["kind"]](ctx, e)


def _restage(ctx, e, s, ty, dur_in=0.45):
    """Move the take and cut-out to scale s (plus a y shift) on the cue, and back before the exit. Returns when the
    take starts growing back."""
    at, out = ctx.at, ctx.out
    punch = punch_before(ctx)
    w = wraps(ctx)
    back = max(at + 0.9, out - 0.95)  # a slow, soft return; 0.45 s read as "very snappy, rough" (Sid, 2026-10-19)
    ctx.js(f'tl.to("{w}", {{ scale: {s * punch:.3f}, y: {ty:.0f}, duration: {dur_in}, ease: {OUT} }}, {t(at)});')
    ctx.js(f'tl.to("{w}", {{ scale: {punch}, y: 0, duration: 0.9, ease: "sine.inOut" }}, {t(back)});')
    return back


def _card_path(top, r, face, head_top):
    """clip-path: a rounded rect from `top` to the take's bottom, unioned with the head oval (take pixels), so where
    the matte drops skin the take's own face shows instead of the backdrop. The same commands at every size, so
    GSAP tweens it number by number."""
    cx, cy, rx, ry = head_oval(face, head_top)
    rect = (f"M0,{top + r:.1f} A{r:.1f},{r:.1f} 0 0 1 {r:.1f},{top:.1f} L{1080 - r:.1f},{top:.1f} "
            f"A{r:.1f},{r:.1f} 0 0 1 1080,{top + r:.1f} L1080,{1920 - r:.1f} A{r:.1f},{r:.1f} 0 0 1 {1080 - r:.1f},1920 "
            f"L{r:.1f},1920 A{r:.1f},{r:.1f} 0 0 1 0,{1920 - r:.1f} Z")
    # clockwise like the rect: with the nonzero rule an anticlockwise oval would cut a hole where the two overlap
    oval = (f"M{cx - rx:.1f},{cy:.1f} A{rx:.1f},{ry:.1f} 0 1 1 {cx + rx:.1f},{cy:.1f} "
            f"A{rx:.1f},{ry:.1f} 0 1 1 {cx - rx:.1f},{cy:.1f} Z")
    return f"path('{rect} {oval}')"


def _frame_break(ctx, e):
    """Sid steps out of a phone: the take shrinks into a phone-shaped card (rounded, cream bezel) on ink, cut at his
    chin, and the cut-out is not clipped, so his whole head rises out over the bezel. Repaired from Sid's notes on
    claude-edits v2 and the sampler (2026-10-19), not dropped: "my hair is not being cropped properly", "me being in a
    square but just my head popping off just doesn't look cool", the return "very snappy". So: a phone, not a square;
    the whole head out, not half a face (on a close-up the old break line ran across the eyes); the cut-out solid
    (clean_matte.py --head) and its hair edge choked 2 px against a clean ink background instead of the blurred take;
    a 0.9 s soft return. The bezel sits in the behind layer, under the cut-out, so his head and hair cross it."""
    eid, at = ctx.eid, ctx.at
    s = float(e.get("scale", 0.56))
    fx, fy, fw, fh = face_in(ctx)
    top, chin = ctx.top, fy + fh
    cut_y = top + float(e.get("break", 1.06)) * (chin - top)  # take y of the card's top edge: just under the chin
    radius, bezel = float(e.get("radius", 64)), float(e.get("bezel", 14))
    x0, y_top = to_screen(0, cut_y, s)
    x1, y_bot = to_screen(1080, 1920, s)
    base, sid = f"#{ctx.sid}-base", ctx.sid
    back = _restage(ctx, e, s, 0)
    rim = (f'<div id="{eid}">{choke(ctx, at + 0.3, back)}<div class="th-fb-rim" id="{eid}-rim" style="left:{x0 - bezel:.0f}px;top:{y_top - bezel:.0f}px;'
           f'width:{x1 - x0 + 2 * bezel:.0f}px;height:{y_bot - y_top + 2 * bezel:.0f}px;border-radius:{radius + bezel:.0f}px;border-width:{bezel:.0f}px"></div></div>')
    # ink behind the card, not the blurred take: the blur put a dark aura of hair behind the real head
    ctx.js(f'tl.set("#{sid}-bv", {{ opacity: 0 }}, {t(at)}); tl.set("#{sid}-bd", {{ filter: "none", background: '
           f'"radial-gradient(ellipse 85% 55% at 50% 40%, #2a2622 0%, #141210 62%, #0d0c0b 100%)" }}, {t(at)});')
    face = [fx, fy, fw, fh]
    start, card = _card_path(0, 0, face, top), _card_path(cut_y, radius / s, face, top)
    ctx.js(f'tl.fromTo("{base}", {{ clipPath: "{start}" }}, {{ clipPath: "{card}", duration: 0.45, ease: {OUT}, immediateRender: false }}, {t(at)});')
    ctx.js(f'tl.to("{base}", {{ clipPath: "{start}", duration: 0.9, ease: "sine.inOut" }}, {t(back)});')
    ctx.js(f'tl.set("{base}", {{ clearProps: "clipPath" }}, {t(back + 0.92)});')
    ctx.hide(f"#{eid}-rim")
    ctx.js(f'tl.fromTo("#{eid}-rim", {{ opacity: 0, scale: 1.03 }}, {{ opacity: 1, scale: 1, duration: 0.3, ease: {P3}, immediateRender: false }}, {t(at + 0.3)});')
    ctx.js(f'tl.to("#{eid}-rim", {{ opacity: 0, duration: 0.3, ease: "sine.inOut" }}, {t(back)});')
    ctx.place({"effect": ctx.i, "kind": "frame-break", "card": [round(x0), round(y_top), round(x1 - x0), round(y_bot - y_top)], "scale": s})
    return [("behind", rim)]


def _green(ctx, e):
    """Sid reacting under a clip or a still: he sits small in a phone at the bottom of the frame on ink
    (frames.phone_parts: a synced copy of the take, no matte), and the clip plays in a card above him; captions step
    out while he is small. Sid on sampler v03 (N012: "this stuff is not properly made"; N009: "put me in a phone and
    then have this thing happening above it"); the first version cut him out over a dark fill, and the matte showed
    through his cheek and left grey bands going in and out."""
    from .frames import phone_parts
    eid, at, out = ctx.eid, ctx.at, ctx.out
    s1 = float(e.get("scale", 0.42))
    ph_h = 1920 * s1
    cy = 1590 - ph_h / 2
    parts, hold_end = phone_parts(ctx, {**e, "bg": e.get("bg", "ink")}, s1, cy, bar=False, kind="green-screen")
    room = (cy - ph_h / 2) - 40 - ctx.safe_top
    card_top = ctx.safe_top + 4
    card_h = max(240, min(int(e.get("height", room)), 760))
    card_w = round(card_h * 9 / 16)
    if e.get("shape", "tall") == "wide":  # a 16:9 clip or thumbnail: as wide as the safe box allows, centred in the space
        card_w = min(888, round(card_h * 16 / 9))
        card_h, card_top = round(card_w * 9 / 16), card_top + (card_h - round(card_w * 9 / 16)) // 2
    left = 540 - card_w / 2
    src = e["src"]
    box = f"left:{left:.0f}px;top:{card_top}px;width:{card_w}px;height:{card_h}px;border-radius:30px;box-shadow:0 26px 60px rgba(0,0,0,.5)"
    card_sel = f"#{eid}-card"
    extra = []
    if str(src).lower().endswith(IMG):
        card = f'<div class="th-gs-card" id="{eid}-card" style="{box}"><img src="{_media(ctx, src)}" alt="" /></div>'
    else:
        card = ""
        extra.append(("video", {"id": f"{eid}-card", "src": src, "at": at, "dur": max(0.5, out - at), "style": box, "level": "front"}))
    tag = ""
    if e.get("tag"):
        tw = 66 + 14 * len(e["tag"])
        tag = (f'<div class="th-gs-tag" id="{eid}-tag" style="left:{540 - tw / 2:.0f}px;width:{tw}px;top:{card_top + card_h - 23}px">'
               f'<i></i>{esc(e["tag"])}</div>')
    ctx.js(f'tl.to("#capwrap", {{ opacity: 0, duration: 0.2, ease: {IN} }}, {t(at)});')  # captions step out while he is small
    ctx.js(f'tl.to("#capwrap", {{ opacity: 1, duration: 0.25, ease: "sine.inOut" }}, {t(hold_end + 0.7)});')
    ctx.hide(card_sel)
    ctx.js(f'tl.fromTo("{card_sel}", {{ opacity: 0, y: -40, scale: 0.94 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.42, ease: {OUT}, immediateRender: false }}, {t(at + 0.25)});')
    ctx.js(f'tl.to("{card_sel}", {{ opacity: 0, duration: 0.3, ease: "sine.inOut" }}, {t(hold_end - 0.1)});')
    if tag:
        ctx.enter(f"#{eid}-tag", at + 0.5, "y: 16", 0.3)
        ctx.js(f'tl.to("#{eid}-tag", {{ opacity: 0, duration: 0.2, ease: "sine.inOut" }}, {t(hold_end - 0.1)});')
    ctx.place({"effect": ctx.i, "kind": "green-screen", "card": [round(left), card_top, card_w, card_h]})
    return parts + [("front", f'<div id="{eid}-f">{card}{tag}</div>')] + extra


def _orbit(ctx, e):
    """A ring of covers around the crown of his head, in perspective: near cards (lower, full size) cross over the
    hair in front of him, far cards (higher, smaller) pass behind it. Every card exists twice, once in each layer,
    moved by the same keyframes; the front copy shows only while the card is near."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    # covers (Sid's own, 9:16) or logos (app tiles from the logo kit, square): "ChatGPT, Claude, Grok, all of these"
    logos = e.get("logos")
    covers = [tile_uri(x) for x in logos] if logos else e["covers"]
    fx, fy, fw, fh = face_in(ctx)
    cx = fx + fw / 2
    w, h = (140, 140) if logos else (150, 267)
    rx = float(e.get("rx", min(420, cx - 96 - w / 2, 984 - w / 2 - cx)))
    ry = float(e.get("ry", 110))
    # near cards come down over the hair but stop above the brow line (never on the face)
    cy = float(e.get("y", min(ctx.top + 40, fy - 10 - ry - h / 2)))
    turns = float(e.get("turns", 0.45))
    hold = max(0.6, out - at)
    steps = max(8, int(hold * 12))
    n = len(covers)
    back_parts, front_parts = [], []
    for j, c in enumerate(covers):
        img = f'<img src="{c}" alt="" />' if logos else f'<img src="{_media(ctx, _src(c))}" alt="" />'
        for layer, bucket in (("b", back_parts), ("f", front_parts)):
            bucket.append(f'<div class="th-orbit-card{" logo" if logos else ""}" id="{eid}{layer}{j}" style="width:{w}px;height:{h}px">'
                          f'<div class="in" id="{eid}{layer}{j}i">{img}</div></div>')
        frames = []
        for k in range(steps + 1):
            th = 2 * math.pi * (j / n + turns * k / steps) + float(e.get("phase", 0.35))
            near = math.cos(th)  # 1 nearest the camera, -1 farthest
            sc = 0.8 + 0.2 * near  # 0.6 far, 1.0 near
            x, y = cx + rx * math.sin(th) - w / 2, cy + ry * near - h / 2
            frames.append({"x": round(x), "y": round(y), "scale": round(sc, 3), "rotation": round(5 * math.sin(th), 2),
                           "zIndex": int(100 + 50 * near), "near": near})
        dt = hold / steps
        for layer in ("b", "f"):
            sel = f"#{eid}{layer}{j}"
            f0 = frames[0]
            ctx.js(f'tl.set("{sel}", {{ x: {f0["x"]}, y: {f0["y"]}, scale: {f0["scale"]}, rotation: {f0["rotation"]}, zIndex: {f0["zIndex"]} }}, 0);')
            kf = ", ".join(
                f'{{ x: {f["x"]}, y: {f["y"]}, scale: {f["scale"]}, rotation: {f["rotation"]}, zIndex: {f["zIndex"]}'
                + (f', opacity: {1 if f["near"] > 0 else 0}' if layer == "f" else "") + f', duration: {dt:.3f}, ease: "none" }}'
                for f in frames[1:])
            ctx.js(f'tl.to("{sel}", {{ keyframes: [{kf}] }}, {t(at)});')
            if layer == "f":
                ctx.js(f'tl.set("{sel}", {{ opacity: {1 if f0["near"] > 0 else 0} }}, 0);')
            ctx.hide(f"{sel}i")
            ctx.js(f'tl.fromTo("{sel}i", {{ opacity: 0, scale: 0.3 }}, {{ opacity: 1, scale: 1, duration: 0.36, ease: {OUT}, immediateRender: false }}, {t(at + j * 0.06)});')
    if out < ctx.end - 0.01:
        ctx.js(f'tl.to("#{eid}-f", {{ opacity: 0, duration: 0.2, ease: {IN} }}, {t(out - 0.2)});')
    ctx.place({"effect": ctx.i, "kind": "orbit", "center": [round(cx), round(cy)], "rx": round(rx), "ry": round(ry), "covers": n})
    return [("behind", f'<div id="{eid}">{"".join(back_parts)}</div>'), ("front", f'<div id="{eid}-f">{"".join(front_parts)}</div>')]


def _cover(ctx, e):
    """A masthead behind the head (letters rise out of a mask), a hairline frame round the page (behind, so he crosses
    it), small kickers under the masthead's two ends, and a cover line under the chin when there is room for one."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    word = str(e["text"]).upper()
    tone = e.get("tone", "dark")
    ink = "var(--ink)" if tone == "dark" else "var(--paper)"
    size = int(e.get("size", min(230, 888 / (0.74 * max(1, len(word))))))
    wy = int(e.get("y", ctx.top - int(size * 0.52)))  # the hair covers the letters' foot (the cover look)
    behind = wy >= ctx.safe_top - 12 or "y" in e
    if not behind:  # no headroom on this line: the masthead sits over the hair, in front
        size, wy = min(size, 150), ctx.safe_top
    letters = "".join(f'<span class="m"><span class="lt" data-layout-allow-occlusion>{esc(ch)}</span></span>' for ch in word)
    mast_w = 0.74 * size * len(word)
    mast = (f'<div class="th-cover-mast" id="{eid}-mast" style="top:{wy}px;font-size:{size}px;color:{ink}">{letters}</div>')
    frame = f'<div class="th-cover-frame" id="{eid}-frame" style="color:{ink}"></div>' if e.get("frame", True) else ""
    ks = e.get("kickers") or []
    kick = ""
    ky = wy - 40  # the cover's top line, above the masthead
    if len(ks) == 2:
        x0 = 540 - mast_w / 2
        kick = (f'<div class="th-cover-kick" id="{eid}-k0" style="left:{max(96, x0):.0f}px;top:{ky}px;color:{ink}">{esc(ks[0])}</div>'
                f'<div class="th-cover-kick" id="{eid}-k1" style="right:{max(96, x0):.0f}px;top:{ky}px;text-align:right;color:{ink}">{esc(ks[1])}</div>')
    fx, fy, fw, fh = face_in(ctx)
    line = ""
    line_y = fy + fh + 40
    if e.get("line") and line_y + 120 <= 1500:  # only under the chin; on a close-up there is no room, so it is left out
        line = (f'<div class="th-cover-line" id="{eid}-line" style="top:{line_y:.0f}px;color:#fff;text-shadow:0 2px 12px rgba(0,0,0,.45)">'
                f'<small>{esc(e.get("kicker", ""))}</small><b>{esc(e["line"])}</b></div>')
    ctx.hide(f"#{eid}-mast .lt")
    ctx.js(f'tl.fromTo("#{eid}-mast .lt", {{ yPercent: 105 }}, {{ yPercent: 0, duration: 0.5, ease: {OUT}, stagger: 0.035, immediateRender: false }}, {t(float(e.get("word_at", at)))});')
    ctx.js(f'tl.set("#{eid}-mast .lt", {{ opacity: 1 }}, {t(float(e.get("word_at", at)))});')
    if frame:
        ctx.hide(f"#{eid}-frame")
        ctx.js(f'tl.fromTo("#{eid}-frame", {{ opacity: 0, scale: 1.03 }}, {{ opacity: 0.55, scale: 1, duration: 0.4, ease: {P3}, immediateRender: false }}, {t(at)});')
    if kick:
        ctx.enter(f"#{eid}-k0, #{eid}-k1", at + 0.4, "y: 10", 0.3)
    if line:
        ctx.enter(f"#{eid}-line", at + 0.6, "y: 24", 0.35)
    if out - at > 2.5:
        ctx.js(f'tl.to("#{eid}-mast", {{ scale: 1.04, duration: {t(out - at - 0.6)}, ease: "none" }}, {t(at + 0.6)});')
    front_bits = kick + line
    parts = [("behind" if behind else "front", f'<div id="{eid}">{frame}{mast}</div>')]
    if front_bits:
        parts.append(("front", f'<div id="{eid}-f">{front_bits}</div>'))
        if out < ctx.end - 0.01:
            ctx.js(f'tl.to("#{eid}-f", {{ y: -60, opacity: 0, duration: 0.2, ease: {IN} }}, {t(out - 0.2)});')
    ctx.place({"effect": ctx.i, "kind": "cover", "placed": "behind" if behind else "front", "y": wy, "size": size,
               "cover_line": bool(line)})
    return parts


def lint(e, i):
    k, errs = e["kind"], []
    if e.get("label"):
        errs.append(f"effect {i} ({k}) takes no label line")
    if k == "frame-break":
        if not 0.48 <= float(e.get("scale", 0.56)) <= 0.7:
            errs.append(f"effect {i} frame-break scale must be 0.48 to 0.7")
        if not 0.6 <= float(e.get("break", 1.06)) <= 1.2:
            errs.append(f"effect {i} frame-break break must be 0.6 to 1.2 (where the card starts, hairline 0 to chin 1; "
                        f"under 0.6 the edge crosses his eyes, the look Sid called 'my head popping off')")
        if "out" in e and float(e["out"]) - float(e["at"]) < 2.2:
            errs.append(f"effect {i} frame-break needs 2.2 s or more (shrink, hold, a 0.9 s soft return)")
    if k == "green-screen":
        if not e.get("src"):
            errs.append(f"effect {i} green-screen needs src (a clip or still for the card)")
        if not 0.36 <= float(e.get("scale", 0.42)) <= 0.5:
            errs.append(f"effect {i} green-screen scale (the phone) must be 0.36 to 0.5")
        if e.get("shape", "tall") not in ("tall", "wide"):
            errs.append(f"effect {i} green-screen shape is tall (9:16) or wide (16:9)")
        if len(str(e.get("tag", ""))) > 24:
            errs.append(f"effect {i} green-screen tag is over 24 characters")
        if "out" in e and float(e["out"]) - float(e["at"]) < 2.4:
            errs.append(f"effect {i} green-screen needs 2.4 s or more (into the phone, the card, a 0.9 s soft return)")
    if k == "orbit":
        cv = e.get("covers", [])
        lg = e.get("logos") or []
        if lg:
            if not 3 <= len(lg) <= 6:
                errs.append(f"effect {i} orbit takes 3 to 6 logos")
            errs += [f"effect {i} orbit logo {x!r} is not in the logo kit (workspace/4-Resources/third-party-logos)"
                     for x in lg if not (LOGOS / str(x) / f"{x}-tile.png").exists()]
            cv = []
        elif not 3 <= len(cv) <= 6:
            errs.append(f"effect {i} orbit takes 3 to 6 covers (or 3 to 6 logos)")
        for c in cv:
            if not str(_src(c) if isinstance(c, (str, dict)) else "").lower().endswith(IMG):
                errs.append(f"effect {i} orbit cover {c!r} is not an image path")
        if float(e.get("turns", 0.45)) > 1.0:
            errs.append(f"effect {i} orbit turns over 1.0 spin too fast to read the covers")
    if k == "cover":
        w = str(e.get("text", ""))
        if not w or " " in w.strip() or len(w) > 8:
            errs.append(f"effect {i} cover masthead takes one word of 1 to 8 letters")
        if len(e.get("kickers") or []) not in (0, 2):
            errs.append(f"effect {i} cover kickers come in a pair (left, right)")
        if any(len(str(x)) > 18 for x in e.get("kickers") or []):
            errs.append(f"effect {i} cover kicker over 18 characters")
        if len(str(e.get("line", ""))) > 34:
            errs.append(f"effect {i} cover line is over 34 characters")
        if e.get("tone", "dark") not in ("dark", "light"):
            errs.append(f"effect {i} cover tone is dark (ink, for light rooms) or light (paper, for dark rooms)")
    return errs
