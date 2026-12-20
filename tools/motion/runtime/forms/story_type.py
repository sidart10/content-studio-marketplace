"""Story type recipes: two kinetic-type looks for 1080x1920 Instagram Stories, with motion taken from measured references.

    page_a(lines, key, seconds, ...) -> (body, script, css, fonts, assets)   "type on black" (IGSxM, ref 11)
    page_b(blocks, seconds, ...)     -> (body, script, css, fonts, assets)   "AI kinetic type" (Gemini ref 9, Sana ref 6)

Built 2026-10-21 for Sid's picks on the designed-references page. Every timing below cites the measurement in
workspace/4-Resources/research/creator-studies/2026-10-instagram-stories/motion/findings.md (glyph_motion.py, local,
$0). Where the reference could not settle a value (an ease at 10 fps), the choice is marked `unproven`.

Look A, pose to pose (IGSxM measured):
  hold 1.4 s, transition ~1.0-1.2 s, period 2.45 s; each letter moves t10->t90 ~0.2 s (2 GIF frames at 10 fps);
  lines move in turn, t50 spread ~0.7 s across the block, top->bottom then bottom->top (beat 2 reversed);
  letters of one line move almost together; travel ~0.5 cap; a word's letter heights follow an arch up to +0.5 cap;
  no overshoot. Ease: unknown at 10 fps (pooled BIC gap 0.7); sine.inOut used, unproven.
Look B, assemble (Gemini measured):
  letters start scattered at 1.0-1.6x size, drifting; each flies to its slot along one axis (horizontal or vertical)
  with a colour trail visible ~4 frames (0.13 s) growing to ~2 cap heights; landings ~0.07 s apart in random order.
  Echoes: copies split off below the line one every ~0.075 s (5 in 0.37 s), then the stack spreads, the pitch growing
  downward and over time, lower rows slightly larger. Lines (Sana ref 6): whole lines appear one at a time, a
  one-frame fade, 0.25-0.4 s apart.
Brand (DESIGN.md): black-led, one accent blue #5B8CFF, bold friendly sans (Plus Jakarta Sans is not vendored, so Inter),
centred, text inside the Story safe area (y 250-1580, 75 px sides). Deterministic: every frame a function of time.
"""

from __future__ import annotations

import html
import math

W, H = 1080, 1920
SAFE_TOP, SAFE_BOTTOM, SIDE = 250, 1580, 75
INK, BG, BLUE, GREY = "#F4F4F2", "#0A0A0C", "#5B8CFF", "#8A8A92"
FONT = "Inter"

# measured (findings.md); seconds
A_HOLD0, A_PERIOD, A_LINE_SPREAD, A_LETTER_DUR, A_IN_LINE = 1.2, 2.45, 0.6, 0.34, 0.015  # spread 0.7 measured 0.83 in v3
B_FLIGHT, B_GAP, B_ECHO_GAP, B_LINE_GAP = 0.13, 0.06, 0.075, 0.33  # gap: 13 letters over 0.76 s (v1 0.07 measured 1.23 s)


def width(text: str, px: int, weight: int = 800) -> float:
    """Advance width in the vendored Inter at this weight (Pillow), else a 0.62 em per glyph estimate."""
    try:
        from PIL import ImageFont
        from ..versions import FONTS, FONT_FILES
        f = ImageFont.truetype(str(FONTS / FONT_FILES[FONT]), px)
        try:
            vals = []
            for ax in f.get_variation_axes():
                nm = ax.get("name", "")
                nm = (nm.decode() if isinstance(nm, bytes) else str(nm)).lower()
                vals.append(weight if nm.startswith("weight") else ax["default"])
            f.set_variation_by_axes(vals)
        except Exception:
            pass
        return f.getlength(text)
    except Exception:
        return 0.62 * px * len(text)


def fit_px(lines, max_w=W - 2 * SIDE - 40, start=150, track=-0.02):
    px = start
    while px > 40 and max(width(l, px) + track * px * len(l) for l in lines) > max_w:
        px -= 2
    return px


def _h(*a) -> float:
    """Deterministic pseudo-random in [0, 1) from integers."""
    x = math.sin(sum((i + 1) * 12.9898 * (k + 1.37) for k, i in enumerate(a))) * 43758.5453
    return x - math.floor(x)


def _spans(text, cls, idp):
    out = []
    for i, ch in enumerate(text):
        c = "&nbsp;" if ch == " " else html.escape(ch)
        out.append(f'<span class="{cls}" id="{idp}{i}">{c}</span>')
    return "".join(out)


def _key_mask(line: str, key: str | None):
    """Per character: in the key phrase or not (the key can span lines; matched per line by words)."""
    m = [False] * len(line)
    if not key:
        return m
    kw = {w.strip(".,'’").lower() for w in key.split()}
    pos = 0
    for w in line.split(" "):
        if w.strip(".,'’").lower() in kw:
            for k in range(pos, pos + len(w)):
                m[k] = True
        pos += len(w) + 1
    return m


# ---------------------------------------------------------------- Look A: type on black, pose to pose

A_AMP = 1.4  # rebuild v2 measured travel at 0.70x his; v3 scales every baseline move up


def _pose(k, j, i, n, nl, cap):
    dy, sy, r, sk = _pose0(k, j, i, n, nl, cap)
    return dy * A_AMP, sy, r, sk


def _pose0(k, j, i, n, nl, cap):
    """Pose k for letter i of n in line j of nl: (dy px, scaleY, rotation deg, skewX deg). Amplitudes sized so the
    measured per-letter travel matches IGSxM (median 0.54 cap, |dy| 0.49 cap; rebuild v1 was 0.41x his)."""
    u = (i + 0.5) / max(1, n)
    arch = math.sin(math.pi * u)
    mid = (nl - 1) / 2
    if k % 3 == 0:  # varied heights, baseline wander (IGSxM pose 1)
        return (0.2 * cap * math.sin(i * 1.3 + j * 2.1), 1 + 0.2 * math.sin(i * 0.9 + j * 1.7), 0.0, 0.0)
    if k % 3 == 1:  # lines open apart; alternate lines arch up, the others swell in the middle (+0.5 cap)
        base = (j - mid) * 0.45 * cap
        if j % 2 == 0:
            return (base - 0.6 * cap * arch, 1.0, -18 * math.cos(math.pi * u), 0.0)
        return (base + 0.25 * cap, 1 + 0.5 * arch, 0.0, -12.0 if j % 4 == 1 else 0.0)
    # the whole block lifts, letters ride one shared wave (adjacent lines never converge: v4 alternated lines and
    # they collided)
    return (-0.45 * cap + 0.2 * cap * math.sin(i * 0.8), 1 + 0.15 * math.cos(i * 1.1), 0.0, 0.0)


def page_a(lines, key=None, seconds=6.0, top=None, px=None, bg=True, extra_body="", extra_css="", extra_script="",
           block_top=None):
    lines = [l.upper() for l in lines]
    px = px or fit_px(lines, start=132)
    lh = round(px * 1.32)  # 1.2 let poses 0 and 2 touch lines (sheet, 2026-10-21)
    cap = px * 0.73
    nl = len(lines)
    block_h = lh * nl
    y0 = block_top if block_top is not None else (top if top is not None else SAFE_TOP + (SAFE_BOTTOM - SAFE_TOP - block_h) / 2)
    body = ['<div id="bg"></div>' if bg else "", '<div id="blk">']
    for j, l in enumerate(lines):
        km = _key_mask(l, key)
        spans = "".join(
            f'<span class="ch{" k" if km[i] else ""}" id="a{j}_{i}">{"&nbsp;" if c == " " else html.escape(c)}</span>'
            for i, c in enumerate(l))
        body.append(f'<div class="ln" style="top:{y0 + j * lh:.0f}px">{spans}</div>')
    body.append("</div>")
    css = f"""
#bg {{ position: absolute; inset: 0; background: {BG}; }}
#blk {{ position: absolute; inset: 0; transform-origin: 50% 45%; }}
.ln {{ position: absolute; left: 0; right: 0; height: {lh}px; text-align: center; white-space: nowrap;
  font: 800 {px}px/{lh}px "{FONT}"; letter-spacing: -0.02em; color: {INK}; }}
.ch {{ display: inline-block; transform-origin: 50% 80%; }}
.k {{ color: {BLUE}; }}
{extra_css}"""
    sc = []
    n_tr = 0
    t = A_HOLD0
    while t + A_LINE_SPREAD + A_LETTER_DUR < seconds - 0.6:
        n_tr += 1
        t += A_PERIOD
    for j, l in enumerate(lines):
        n = len(l)
        for i in range(n):
            if l[i] == " ":
                continue
            dy, sy, r, sk = _pose(0, j, i, n, nl, cap)
            sc.append(f'gsap.set("#a{j}_{i}",{{y:{dy:.1f},scaleY:{sy:.3f},rotation:{r:.1f},skewX:{sk:.1f}}});')
    for k in range(1, n_tr + 1):
        tk = A_HOLD0 + (k - 1) * A_PERIOD
        down = k % 2 == 1
        for j, l in enumerate(lines):
            jj = j if down else nl - 1 - j
            tl0 = tk + (A_LINE_SPREAD * jj / max(1, nl - 1))
            n = len(l)
            for i in range(n):
                if l[i] == " ":
                    continue
                dy, sy, r, sk = _pose(k, j, i, n, nl, cap)
                ts = tl0 + A_IN_LINE * i
                sc.append(f'tl.to("#a{j}_{i}",{{y:{dy:.1f},scaleY:{sy:.3f},rotation:{r:.1f},skewX:{sk:.1f},'
                          f'duration:{A_LETTER_DUR},ease:"sine.inOut"}},{ts:.3f});')
    sc.append('tl.fromTo("#blk",{scale:1},{scale:1.015,duration:T,ease:"none"},0);')  # the hold breathes (taste)
    sc.append(extra_script)
    return "".join(body) + extra_body, "".join(sc), css, (FONT,), {}


# ---------------------------------------------------------------- Look B: AI kinetic type

def page_b(blocks, seconds=6.0, bg=True, extra_body="", extra_css="", extra_script="", block_top=None):
    """blocks: list of dicts in reading order:
         {"kind": "assemble", "lines": [...], "key": "..", "px": 96, "at": 0.4}   letters fly in (Gemini)
         {"kind": "lines", "lines": [...], "px": 46, "at": 0.1, "color": GREY}     whole lines reveal (Sana)
         {"kind": "echo", "line": "..", "px": 80, "at": 2.6, "n": 5}              echoes stack below (Gemini)
    Laid out centred top to bottom in the safe area with 0.5 line gaps between blocks."""
    rows = []  # (block index, line text, px)
    for bi, b in enumerate(blocks):
        for l in (b.get("lines") or [b.get("line")]):
            rows.append((bi, l, b["px"]))
    gaps = 0.55
    total = 0.0
    prev = None
    for bi, l, px in rows:
        if prev is not None and prev != bi:
            total += gaps * px
        total += px * 1.18
        prev = bi
    echo_room = sum(b["px"] * 1.0 * b.get("n", 5) for b in blocks if b["kind"] == "echo")
    y = block_top if block_top is not None else SAFE_TOP + max(0, (SAFE_BOTTOM - SAFE_TOP - total - echo_room) / 2)
    body, css, sc = ['<div id="bg"></div>' if bg else ""], [], []
    css.append(f"""
#bg {{ position: absolute; inset: 0; background: {BG}; }}
.row {{ position: absolute; left: 0; right: 0; text-align: center; white-space: nowrap; font-family: "{FONT}";
  letter-spacing: -0.015em; color: {INK}; }}
.lt {{ display: inline-block; position: relative; }}
.k {{ color: {BLUE}; }}
.tr {{ position: absolute; border-radius: 999px; opacity: 0; pointer-events: none; }}
{extra_css}""")
    prev, li = None, 0
    letter_no = 0
    geoms = {}
    for bi, b in enumerate(blocks):
        lines = b.get("lines") or [b.get("line")]
        px = b["px"]
        if prev is not None:
            y += gaps * px
        prev = bi
        if b["kind"] == "lines":
            for m, l in enumerate(lines):
                rid = f"r{li}"
                col = b.get("color", INK)
                km = _key_mask(l, b.get("key"))
                txt = "".join((f'<span class="k">{html.escape(c)}</span>' if km[i] else html.escape(c)) for i, c in enumerate(l))
                body.append(f'<div class="row" id="{rid}" style="top:{y:.0f}px;font-weight:600;font-size:{px}px;'
                            f'line-height:{px * 1.18:.0f}px;color:{col}">{txt}</div>')
                t = b["at"] + m * b.get("gap", B_LINE_GAP)
                sc.append(f'gsap.set("#{rid}",{{opacity:0}});'
                          f'tl.to("#{rid}",{{opacity:1,duration:0.034,ease:"none"}},{t:.3f});')
                y += px * 1.18
                li += 1
        elif b["kind"] == "assemble":
            cap = px * 0.73
            order = []
            for m, l in enumerate(lines):
                km = _key_mask(l, b.get("key"))
                rid = f"r{li}"
                spans = []
                for i, c in enumerate(l):
                    if c == " ":
                        spans.append("&nbsp;")
                        continue
                    lid = f"b{li}_{i}"
                    spans.append(f'<span class="lt{" k" if km[i] else ""}" id="{lid}">{html.escape(c)}'
                                 f'<span class="tr" id="t_{lid}" style="@@{lid}@@"></span></span>')
                    lx = W / 2 - width(l, px) / 2 + width(l[:i], px) + width(c, px) / 2
                    order.append((lid, letter_no, km[i], lx, y + px * 0.6))
                    letter_no += 1
                body.append(f'<div class="row" id="{rid}" style="top:{y:.0f}px;font-weight:800;font-size:{px}px;'
                            f'line-height:{px * 1.18:.0f}px">{"".join(spans)}</div>')
                y += px * 1.18
                li += 1
            # random landing order, measured gap; each letter a scatter offset along one axis
            ranked = sorted(order, key=lambda o: _h(o[1], 7))
            t0 = b["at"]
            for rank, (lid, no, isk, lx, ly) in enumerate(ranked):
                land = t0 + rank * B_GAP + B_FLIGHT
                horiz = _h(no, 3) < 0.35  # 14 of 21 measured flights are vertical
                dist = (2.5 + 4.5 * _h(no, 5)) * cap * (1 if _h(no, 11) < 0.5 else -1)
                lo_x, hi_x = SIDE + 0.8 * px, W - SIDE - 0.8 * px      # the letter (up to 1.6x) stays in the
                lo_y, hi_y = SAFE_TOP + px, SAFE_BOTTOM - px            # Story safe area while scattered
                if horiz:  # flip toward the room, then shorten
                    if not lo_x <= lx + dist <= hi_x:
                        dist = -dist
                    dist = max(lo_x - lx, min(hi_x - lx, dist))
                else:
                    if not lo_y <= ly + dist * 0.8 <= hi_y:
                        dist = -dist
                    dist = max((lo_y - ly) / 0.8, min((hi_y - ly) / 0.8, dist))
                sx, sy = (dist, 0.0) if horiz else (0.0, dist * 0.8)
                s0 = 1.0 + 0.6 * _h(no, 13)
                drift = 0.25 * cap
                dx_d, dy_d = drift * (_h(no, 17) - 0.5), drift * (_h(no, 19) - 0.5)
                tid = f"t_{lid}"
                tcol = BLUE
                # trail: a soft bar on the side the letter comes from, growing to ~2 cap during the flight
                if horiz:
                    side = "right" if dist > 0 else "left"
                    grad = f"linear-gradient(to {'left' if side == 'right' else 'right'}, transparent, {tcol})"
                    geom = f"top:30%;height:40%;{side}:-4%;width:0px;background:{grad}"
                    grow = {"width": f"{1.8 * cap:.0f}px"}
                else:
                    side = "bottom" if dist > 0 else "top"
                    grad = f"linear-gradient(to {'top' if side == 'bottom' else 'bottom'}, transparent, {tcol})"
                    geom = f"left:25%;width:50%;{side}:-4%;height:0px;background:{grad}"
                    grow = {"height": f"{1.8 * cap:.0f}px"}
                geoms[lid] = geom
                gk, gv = next(iter(grow.items()))
                sc.append(f'gsap.set("#{lid}",{{x:{sx:.1f},y:{sy:.1f},scale:{s0:.3f}}});')
                sc.append(f'tl.to("#{lid}",{{x:{sx + dx_d:.1f},y:{sy + dy_d:.1f},duration:{max(0.05, land - B_FLIGHT):.3f},'
                          f'ease:"none"}},0);')
                sc.append(f'tl.to("#{lid}",{{x:0,y:0,scale:1,duration:{B_FLIGHT},ease:"power2.in"}},{land - B_FLIGHT:.3f});')
                sc.append(f'tl.set("#{tid}",{{opacity:0.9}},{land - B_FLIGHT:.3f});'
                          f'tl.to("#{tid}",{{{gk}:"{gv}",duration:{B_FLIGHT},ease:"power2.in"}},{land - B_FLIGHT:.3f});'
                          f'tl.to("#{tid}",{{opacity:0,duration:0.06,ease:"none"}},{land:.3f});')
        elif b["kind"] == "echo":
            l = lines[0]
            n = b.get("n", 5)
            km = _key_mask(l, b.get("key"))
            txt = "".join((f'<span class="k">{html.escape(c)}</span>' if km[i] else html.escape(c)) for i, c in enumerate(l))
            base_y = y
            body.append(f'<div class="row" id="e{bi}_0" style="top:{y:.0f}px;font-weight:800;font-size:{px}px;'
                        f'line-height:{px * 1.18:.0f}px">{txt}</div>')
            t0 = b["at"]
            for e in range(1, n + 1):
                eid = f"e{bi}_{e}"
                # blue fading to a paler blue down the stack (brand: one accent)
                a = 0.95 - 0.13 * (e - 1)
                col = f"rgba(91,140,255,{a:.2f})"
                body.append(f'<div class="row" id="{eid}" style="top:{base_y:.0f}px;font-weight:800;font-size:{px}px;'
                            f'line-height:{px * 1.18:.0f}px;color:{col}">{html.escape(l)}</div>')
                # split off: grow from 0.35x at the parent row to full size one pitch below
                pitch1 = px * 1.15 * e
                ts = t0 + (e - 1) * B_ECHO_GAP
                sc.append(f'gsap.set("#{eid}",{{opacity:0,scale:0.35,y:{px * 0.3:.0f}}});')
                sc.append(f'tl.to("#{eid}",{{opacity:1,duration:0.05,ease:"none"}},{ts:.3f});')
                sc.append(f'tl.to("#{eid}",{{scale:{1 + 0.02 * e:.3f},y:{pitch1:.0f},duration:0.12,ease:"power2.out"}},{ts:.3f});')
                # then the stack spreads, pitch growing downward and with time (accelerating)
                spread = px * 0.18 * e * (e + 1) / 2
                sc.append(f'tl.to("#{eid}",{{y:{pitch1 + spread:.0f},scale:{1 + 0.035 * e:.3f},duration:0.6,ease:"power1.out"}},'
                          f'{t0 + n * B_ECHO_GAP + 0.05:.3f});')  # spreading starts as the stack completes (his 0.54->0.64 s)
            y += px * 1.18 + px * 1.15 * n
    sc.append(extra_script)
    out = "".join(body)
    for lid, g in geoms.items():
        out = out.replace(f"@@{lid}@@", g)
    return out + extra_body, "".join(sc), "".join(css), (FONT,), {}


# ---------------------------------------------------------------- shared pieces for today's Story

def post_card(post: dict, top: int, reveal_at: float | None = None, gap: float = B_LINE_GAP):
    """A LinkedIn-style post card (no logo, no photo: an initials disc) as (body, css, script). With reveal_at, the
    card body paragraphs appear one at a time (Sana line reveal); otherwise the card is there from frame 0."""
    paras = [p for p in post["body"].split("\n") if p.strip()]
    ps = "".join(f'<p id="pc{i}">{html.escape(p)}</p>' for i, p in enumerate(paras))
    body = (f'<div id="card" style="top:{top}px"><div class="hd"><div class="disc">SD</div><div><div class="nm">'
            f'{html.escape(post["name"])}</div><div class="hn">{html.escape(post["handle"])}</div></div></div>{ps}</div>')
    css = f"""
#card {{ position: absolute; left: 50%; width: 860px; margin-left: -430px; background: #15151A; border: 2px solid #26262E;
  border-radius: 32px; padding: 40px 46px 30px; font-family: "{FONT}"; color: {INK}; }}
#card .hd {{ display: flex; align-items: center; gap: 22px; margin-bottom: 26px; }}
#card .disc {{ width: 76px; height: 76px; border-radius: 50%; background: {BLUE}; color: #0A0A0C; font: 800 30px/76px "{FONT}";
  text-align: center; }}
#card .nm {{ font: 800 34px/1.1 "{FONT}"; }}
#card .hn {{ font: 500 26px/1.3 "{FONT}"; color: {GREY}; }}
#card p {{ font: 500 31px/1.38 "{FONT}"; margin: 0 0 18px; color: #D9D9DE; }}"""
    script = ""
    if reveal_at is not None:
        script = "".join(f'gsap.set("#pc{i}",{{opacity:0}});tl.to("#pc{i}",{{opacity:1,duration:0.034,ease:"none"}},'
                         f'{reveal_at + i * gap:.3f});' for i in range(len(paras)))
    return body, css, script


def guide_box(top: int, h: int = 380, label: str = "question box goes here"):
    body = f'<div id="guide" style="top:{top}px;height:{h}px"><span>{html.escape(label)}</span></div>'
    css = f"""
#guide {{ position: absolute; left: 50%; width: 820px; margin-left: -410px; border: 3px dashed #3A3A44; border-radius: 36px;
  display: flex; align-items: center; justify-content: center; }}
#guide span {{ font: 500 30px/1 "{FONT}"; color: #5C5C66; letter-spacing: .02em; }}"""
    return body, css
