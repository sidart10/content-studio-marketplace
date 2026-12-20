"""App-screen effects in the headroom: timeline (a dark editing timeline with a running playhead), jiggle-delete (an
iPhone edit-mode tray whose apps wiggle and are removed one by one until one is left), comment-ask (a comment bar
types a keyword, posts it and gets a reply; with drop the keyword first falls in as giant letters).

All three are one centred block that fits the headroom band (at most 272 px tall), so a lean-in line (no headroom)
puts it over the hair at ctx.safe_top, never lower. Each kind draws its own label: the timeline's header title and the
tray's title; the comment bar takes none (the keyword is the message)."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from tools.shared.workspace_layout import resolve_layout

import base64
import random
import re
from pathlib import Path

from ._common import IN, OUT, esc, js_json, t
from ._head import chest_y

KINDS = ("timeline", "jiggle-delete", "comment-ask")
OWN_LABEL = KINDS

def _logos() -> Path:
    return resolve_layout().banks_dir / "third-party-logos"


def __getattr__(name: str):
    if name == "LOGOS":
        return _logos()
    raise AttributeError(name)
MONO = 'ui-monospace, "SF Mono", Menlo, monospace'

CSS = f"""
.th-timeline {{ position: absolute; left: 96px; width: 888px; height: 240px; box-sizing: border-box; padding: 16px 22px 0; border-radius: 26px; background: var(--ink); box-shadow: 0 18px 40px rgba(25,23,20,.28), inset 0 0 0 2px rgba(250,250,248,.10); overflow: hidden; }}
.th-timeline .tlh {{ position: relative; height: 40px; }}
.th-timeline .tlt {{ position: absolute; left: 0; top: 4px; font-weight: 700; font-size: 25px; letter-spacing: -0.01em; color: #FAFAF8; white-space: nowrap; }}
.th-timeline .tlc {{ position: absolute; left: 0; right: 0; top: 4px; text-align: center; font-family: {MONO}; font-weight: 600; font-size: 25px; color: var(--accent); }}
.th-timeline .tlr {{ position: absolute; right: 0; top: 12px; display: flex; gap: 8px; }}
.th-timeline .tlr i {{ width: 14px; height: 14px; border-radius: 50%; background: rgba(250,250,248,.22); }}
.th-timeline .ruler {{ position: relative; height: 26px; margin-left: 50px; border-bottom: 1px solid rgba(250,250,248,.16); }}
.th-timeline .ruler span {{ position: absolute; top: 2px; font-family: {MONO}; font-size: 15px; color: rgba(250,250,248,.5); }}
.th-timeline .ruler b {{ position: absolute; bottom: 0; width: 1px; height: 7px; background: rgba(250,250,248,.28); }}
.th-timeline .lane {{ position: relative; height: 38px; margin-top: 9px; }}
.th-timeline .lane em {{ position: absolute; left: 0; top: 9px; font-family: {MONO}; font-style: normal; font-size: 16px; color: rgba(250,250,248,.5); }}
.th-timeline .blk {{ position: absolute; top: 0; height: 38px; box-sizing: border-box; padding: 0 12px; border-radius: 7px; display: flex; align-items: center; overflow: hidden; transform-origin: 0 50%; font-weight: 700; font-size: 18px; white-space: nowrap; }}
.th-timeline .blk.v2 {{ background: var(--accent); color: var(--ink); }}
.th-timeline .blk.v1 {{ background: repeating-linear-gradient(90deg, rgba(250,250,248,.30) 0 34px, rgba(250,250,248,.16) 34px 37px); }}
.th-timeline .blk.a1 {{ background: rgba(250,250,248,.08); padding: 0; }}
.th-timeline .blk svg {{ display: block; }}
.th-timeline .cutl {{ position: absolute; width: 3px; border-radius: 2px; background: #FAFAF8; }}
.th-timeline .ph {{ position: absolute; width: 3px; background: var(--accent); }}
.th-timeline .ph::before {{ content: ""; position: absolute; left: -8px; top: -2px; width: 19px; height: 16px; border-radius: 4px 4px 9px 9px; background: var(--accent); }}
.th-tray {{ position: absolute; height: 258px; box-sizing: border-box; border-radius: 34px; background: rgba(250,250,248,.97); box-shadow: 0 18px 40px rgba(25,23,20,.18); }}
.th-tray .trh {{ position: absolute; left: 30px; right: 30px; top: 22px; height: 34px; }}
.th-tray .trt {{ position: absolute; left: 0; top: 4px; font-family: {MONO}; font-weight: 600; font-size: 20px; letter-spacing: 0.16em; color: color-mix(in srgb, var(--accent) 75%, #000); white-space: nowrap; }}
.th-tray .trn {{ position: absolute; right: 0; top: 2px; font-family: {MONO}; font-weight: 600; font-size: 20px; color: var(--graphite); white-space: nowrap; }}
.th-tray .trn.dn {{ color: color-mix(in srgb, var(--accent) 75%, #000); }}
.th-tray .slot {{ position: absolute; top: 76px; width: 160px; height: 170px; }}
.th-tray .ji {{ position: absolute; left: 16px; top: 0; width: 128px; height: 128px; transform-origin: 50% 60%; }}
.th-tray .ico {{ position: absolute; inset: 0; border-radius: 30px; background: #fff; box-shadow: 0 6px 16px rgba(25,23,20,.14), inset 0 0 0 1px rgba(25,23,20,.06); display: flex; align-items: center; justify-content: center; }}
.th-tray .ico img {{ width: 78px; height: 78px; }}
.th-tray .ico.lg img {{ width: 128px; height: 128px; border-radius: 30px; }}
.th-tray .mn {{ position: absolute; left: -12px; top: -12px; width: 38px; height: 38px; border-radius: 50%; background: var(--ink); box-shadow: 0 2px 6px rgba(25,23,20,.3); }}
.th-tray .mn::after {{ content: ""; position: absolute; left: 10px; top: 17px; width: 18px; height: 4px; border-radius: 2px; background: #fff; }}
.th-tray .nm {{ position: absolute; left: 0; right: 0; top: 138px; text-align: center; font-weight: 600; font-size: 24px; color: var(--ink); white-space: nowrap; }}
.th-cmt {{ position: absolute; left: 0; top: 0; width: 1080px; }}
.th-cmt .cbar {{ position: absolute; left: 160px; width: 760px; height: 96px; box-sizing: border-box; display: flex; align-items: center; gap: 18px; padding: 0 26px 0 20px; border-radius: 48px; background: #fff; box-shadow: 0 16px 36px rgba(25,23,20,.18); }}
.th-cmt .av {{ flex: none; display: flex; align-items: center; justify-content: center; width: 56px; height: 56px; border-radius: 50%; background: var(--accent); color: #fff; font-weight: 800; font-size: 28px; }}
.th-cmt .av.ink {{ background: var(--ink); }}
.th-cmt .fld {{ position: relative; flex: 1; height: 72px; }}
.th-cmt .meta {{ position: absolute; left: 0; top: 4px; font-weight: 600; font-size: 21px; color: var(--graphite); white-space: nowrap; }}
.th-cmt .fph {{ position: absolute; left: 0; top: 18px; font-weight: 500; font-size: 32px; color: #9a948b; white-space: nowrap; }}
.th-cmt .ftx {{ position: absolute; left: 0; top: 18px; font-weight: 800; font-size: 34px; letter-spacing: 0.02em; color: var(--ink); white-space: nowrap; }}
.th-cmt .ftx .ch {{ display: none; }}
.th-cmt .caret {{ display: inline-block; width: 3px; height: 36px; margin-left: 2px; vertical-align: -6px; background: var(--accent); }}
.th-cmt .post {{ position: relative; flex: none; width: 84px; height: 56px; font-weight: 700; font-size: 30px; text-align: right; line-height: 56px; }}
.th-cmt .post .p0, .th-cmt .post .p1 {{ position: absolute; right: 0; top: 0; }}
.th-cmt .post .p0 {{ color: #8a847b; }}  /* the waiting Post: dim but readable (#c9c3b8 was 1.75:1) */
.th-cmt .post .p1 {{ color: color-mix(in srgb, var(--accent) 80%, #000); }}
.th-cmt .post svg {{ position: absolute; right: 4px; top: 8px; width: 40px; height: 40px; }}
.th-cmt .rbub {{ position: absolute; left: 230px; height: 86px; box-sizing: border-box; display: flex; align-items: center; gap: 16px; padding: 0 30px 0 16px; border-radius: 43px; background: #fff; box-shadow: 0 12px 28px rgba(25,23,20,.16); white-space: nowrap; }}
.th-cmt .rbub .av {{ width: 50px; height: 50px; font-size: 24px; }}
.th-cmt .rbub .rx {{ position: relative; height: 66px; min-width: 300px; }}
.th-cmt .rbub .rx .meta {{ top: 2px; }}
.th-cmt .rbub .rx .msg {{ position: absolute; left: 0; top: 26px; font-weight: 700; font-size: 30px; color: var(--ink); }}
.th-cmt .rbub .rx .msg .ch {{ display: none; }}
.th-cmt .big {{ position: absolute; font-weight: 900; line-height: 1; letter-spacing: -0.02em; color: var(--ink); text-align: center; text-shadow: 0 10px 30px rgba(25,23,20,.25); -webkit-text-stroke: 8px var(--paper); paint-order: stroke fill; }}
"""

EXAMPLE = {
    "timeline": {"kind": "timeline", "label": "Timeline", "clips": ["hook", "proof", "demo", "ask"], "cuts": [3.0]},
    "jiggle-delete": {"kind": "jiggle-delete", "apps": [{"app": "capcut"}, {"app": "runway"}, {"app": "figma"}, {"app": "claude"}]},
    "comment-ask": {"kind": "comment-ask", "text": "MEMORY", "drop": True, "reply": "On its way to your DMs"},
}

TL_H, TRAY_H, CMT_H = 240, 258, 272


def _y(ctx, e, h, chest=False):
    # chest kinds (timeline, jiggle-delete) sit over the chest like the reference's UI when it fits ("zone": "auto",
    # the default; "head" forces the headroom); otherwise the block's bottom clears the head band, never above the safe box
    if "y" in e:
        return int(e["y"])
    if chest and e.get("zone", "auto") != "head":
        cy = chest_y(ctx, h)
        if cy is not None:
            return cy
    return int(max(ctx.safe_top, ctx.band - h - 10))


def _drift(ctx, sel, last):
    # no static hold over 3 s: a block that holds a while after its last move breathes slowly
    if ctx.out - last > 2.5:
        ctx.js(f'tl.to("{sel}", {{ scale: 1.03, duration: {t(ctx.out - last - 0.3)}, ease: "none" }}, {t(last + 0.1)});')


# ---- timeline ----------------------------------------------------------------------------------------------------
def _tc(sec, fps=30):
    f = int(round(sec * fps))
    return f"{f // (3600 * fps):02d}:{f // (60 * fps) % 60:02d}:{f // fps % 60:02d}:{f % fps:02d}"


def _wave(seed, w, h=38):
    rng = random.Random(seed)
    bars, x = [], 3
    while x < w - 3:
        a = 0.25 + 0.75 * abs(rng.gauss(0, 0.45)) if rng.random() > 0.08 else 0.06
        bh = max(2, min(h - 8, a * (h - 8)))
        bars.append(f'<rect x="{x}" y="{(h - bh) / 2:.1f}" width="3" height="{bh:.1f}" rx="1.5"/>')
        x += 5
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="rgba(250,250,248,.62)">{"".join(bars)}</svg>'


def _timeline(ctx, e):
    eid, at, out = ctx.eid, ctx.at, ctx.out
    y = _y(ctx, e, TL_H, chest=True)
    lane_w = 888 - 44 - 50  # panel padding, track-name column
    span = float(e.get("span", 20))  # seconds the ruler shows
    tc0 = float(e.get("timecode", 0))
    clips = e.get("clips") or ["intro", "cut", "b-roll", "end"]
    tracks = int(e.get("tracks", 3))
    gap = 6
    # V2: one named block per clip, widths a little uneven like a real edit
    rng = random.Random("|".join(clips))
    ws = [0.8 + 0.4 * rng.random() for _ in clips]
    unit = (lane_w - gap * (len(clips) - 1)) / sum(ws)
    v2, x = "", 0.0
    for j, (c, w) in enumerate(zip(clips, ws)):
        v2 += f'<div class="blk v2" id="{eid}b{j}" style="left:{x:.0f}px;width:{w * unit:.0f}px">{esc(c)}</div>'
        x += w * unit + gap
    # V1: footage split at the same seams, a beat later (J-cuts read as an edit, not a grid)
    seams = [0.0]
    for w in ws:
        seams.append(seams[-1] + w * unit + gap)
    v1 = "".join(f'<div class="blk v1" id="{eid}v{j}" style="left:{seams[j] + (24 if j else 0):.0f}px;width:{seams[j + 1] - seams[j] - gap - (24 if j else 0) + (24 if j + 1 < len(clips) else 0):.0f}px"></div>'
                 for j in range(len(clips)))
    a1 = f'<div class="blk a1" id="{eid}a" style="left:0;width:{lane_w}px">{_wave(eid + "".join(clips), lane_w)}</div>'
    lanes = [("V1", v2), ("A1", a1)] if tracks == 2 else [("V2", v2), ("V1", v1), ("A1", a1)]
    lanes_h = "".join(f'<div class="lane"><em>{nm}</em><div style="position:absolute;left:50px;top:0;width:{lane_w}px;height:38px">{body}</div></div>'
                      for nm, body in lanes)
    ticks = "".join(f'<span style="left:{k * lane_w / 4 + (4 if k == 0 else -38 if k == 4 else -18):.0f}px">{int((tc0 + k * span / 4) // 60)}:{int((tc0 + k * span / 4) % 60):02d}</span>'
                    f'<b style="left:{k * lane_w / 4:.0f}px"></b>' for k in range(5))
    top_l = 16 + 40 + 26  # where the lanes start inside the panel
    lanes_bot = top_l + len(lanes) * 47
    ph = f'<div class="ph" id="{eid}-ph" data-layout-allow-occlusion style="left:{22 + 50:.0f}px;top:{16 + 40 + 4}px;height:{lanes_bot - 16 - 40 - 4}px"></div>'
    # razor cuts: a white seam drops through the video and audio lanes where the playhead is on the cue
    play0, play1 = at + 0.45, max(at + 1.2, out - 0.15)
    cuts = ""
    for k, c in enumerate(e.get("cuts", [])):
        frac = min(1.0, max(0.0, (float(c) - play0) / (play1 - play0)))
        cuts += f'<div class="cutl" id="{eid}x{k}" style="left:{22 + 50 + frac * lane_w - 1:.0f}px;top:{top_l + 47 * (len(lanes) - 2) + 9}px;height:{47 * 2 - 9}px"></div>'
    label = e.get("label", "Timeline")
    html = (f'<div id="{eid}"><div class="th-timeline" id="{eid}-p" style="top:{y}px">'
            f'<div class="tlh"><div class="tlt">{esc(label)}</div><div class="tlc" id="{eid}-tc">{_tc(tc0)}</div><div class="tlr"><i></i><i></i><i></i></div></div>'
            f'<div class="ruler">{ticks}</div>{lanes_h}{cuts}{ph}</div></div>')
    # sweeps in from the left, then the clips lay down track by track
    ctx.enter(f"#{eid}-p", at, "x: -1000", 0.42)
    blocks = [f"#{eid}b{j}" for j in range(len(clips))] + [f"#{eid}v{j}" for j in range(len(clips))] + [f"#{eid}a"]
    if tracks == 2:
        blocks = [f"#{eid}b{j}" for j in range(len(clips))] + [f"#{eid}a"]
    ctx.hide(", ".join(blocks))
    ctx.js(f'tl.fromTo({js_json(blocks)}, {{ opacity: 0, scaleX: 0 }}, {{ opacity: 1, scaleX: 1, duration: 0.3, ease: "power3.out", stagger: 0.035, immediateRender: false }}, {t(at + 0.18)});')
    ctx.hide(f"#{eid}-ph")
    ctx.js(f'tl.set("#{eid}-ph", {{ opacity: 1 }}, {t(play0)});')
    ctx.js(f'tl.fromTo("#{eid}-ph", {{ x: 0 }}, {{ x: {lane_w}, duration: {t(play1 - play0)}, ease: "none", immediateRender: false }}, {t(play0)});')
    # the timecode runs with the playhead (15 updates a second)
    steps = int((play1 - play0) * 15)
    for k in range(steps + 1):
        ctx.js(f'tl.set("#{eid}-tc", {{ textContent: "{_tc(tc0 + span * k / max(1, steps))}" }}, {t(play0 + (play1 - play0) * k / max(1, steps))});')
    for k, c in enumerate(e.get("cuts", [])):
        ctx.hide(f"#{eid}x{k}")
        ctx.js(f'tl.fromTo("#{eid}x{k}", {{ opacity: 0, scaleY: 0 }}, {{ opacity: 1, scaleY: 1, duration: 0.18, ease: "power3.out", immediateRender: false }}, {t(c)});')
    return [("front", html)]


# ---- jiggle-delete -----------------------------------------------------------------------------------------------
def _brands():
    out = {}
    tsv = _logos() / "brands.tsv"
    if tsv.exists():
        for line in tsv.read_text().splitlines():
            if line and not line.startswith("#"):
                p = line.split("\t")
                if len(p) >= 4:
                    out[p[0]] = (p[1].split(" / ")[0].strip(), p[3].strip())
    return out


def _logo_uri(slug, hexc):
    d = _logos() / slug
    src = d / "color.svg" if (d / "color.svg").exists() else d / "mono.svg"
    svg = src.read_text()
    if src.name == "mono.svg":
        tint = "#191714" if hexc.lower() in ("000000", "191919", "") else f"#{hexc}"
        svg = svg.replace("currentColor", tint)
    svg = re.sub(r'\s(width|height)="1em"', "", svg, count=2)
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _slots(n, slot=160, gap=12, width=None):
    width = width or n * slot + (n - 1) * gap + 60
    x0 = (width - (n * slot + (n - 1) * gap)) / 2
    return [x0 + j * (slot + gap) for j in range(n)]


def _jiggle(ctx, e):
    eid, at, out = ctx.eid, ctx.at, ctx.out
    brands = _brands()
    apps = e["apps"]
    n = len(apps)
    keep = e.get("keep", n - 1)
    if isinstance(keep, str):
        keep = next(j for j, a in enumerate(apps) if a.get("app") == keep or a.get("name") == keep)
    width = n * 160 + (n - 1) * 12 + 60
    x_tray = 540 - width / 2
    y = _y(ctx, e, TRAY_H, chest=True)
    pos = _slots(n)
    slots = ""
    for j, a in enumerate(apps):
        if a.get("logo"):  # a picture path relative to the build folder (an app the logo kit lacks)
            ctx.build.media.append(a["logo"])
            img, full = f'<img src="{esc(a["logo"])}" alt="" />', True
        else:
            nm, hexc = brands.get(a["app"], (a["app"], "000000"))
            img, full = f'<img src="{_logo_uri(a["app"], hexc)}" alt="" />', False
        name = a.get("name") or brands.get(a.get("app"), (a.get("app", ""),))[0]
        slots += (f'<div class="slot" id="{eid}s{j}" style="left:{pos[j]:.0f}px"><div class="ji" id="{eid}j{j}">'
                  f'<div class="ico{" lg" if full else ""}">{img}</div><div class="mn" id="{eid}m{j}"></div></div>'
                  f'<div class="nm">{esc(name)}</div></div>')
    title = e.get("label", "EDIT MODE")
    html = (f'<div id="{eid}"><div class="th-tray" id="{eid}-t" style="left:{x_tray:.0f}px;top:{y}px;width:{width}px">'
            f'<div class="trh"><div class="trt">{esc(title.upper())}</div><div class="trn" id="{eid}-n">{n} apps</div><div class="trn dn" id="{eid}-dn">Done</div></div>{slots}</div></div>')
    ctx.enter(f"#{eid}-t", at, "y: 40, scale: 0.94", 0.38)
    # minus badges pop on, then the icons wiggle until the last removal
    ctx.hide(", ".join(f"#{eid}m{j}" for j in range(n)))
    ctx.js(f'tl.fromTo({js_json([f"#{eid}m{j}" for j in range(n)])}, {{ opacity: 0, scale: 0.3 }}, {{ opacity: 1, scale: 1, duration: 0.25, ease: "power3.out", stagger: 0.05, immediateRender: false }}, {t(at + 0.3)});')
    gone = [j for j in range(n) if j != keep]
    first = at + 0.9
    step = max(0.32, min(0.6, (out - 0.9 - first) / max(1, len(gone))))
    cues = [float(apps[j].get("at", first + k * step)) for k, j in enumerate(gone)]
    done = max(cues) + 0.45
    wig0 = at + 0.35
    reps = max(1, int((done - wig0) / 0.13) - 1)  # odd or even, the swing ends before `done`
    for j in range(n):
        ph = 1.8 if j % 2 else -1.8
        ctx.js(f'tl.fromTo("#{eid}j{j}", {{ rotation: {-ph} }}, {{ rotation: {ph}, duration: 0.13, yoyo: true, repeat: {reps}, ease: "sine.inOut", immediateRender: false }}, {t(wig0 + 0.03 * j)});')
    alive = list(range(n))
    for k, (j, cue) in enumerate(zip(gone, cues)):
        ctx.js(f'tl.to("#{eid}m{j}", {{ scale: 0.75, duration: 0.08, yoyo: true, repeat: 1, ease: "power2.out" }}, {t(cue - 0.16)});')
        # the deleted icon shrinks away over 0.3 s; it collapsed in two frames before, which read as a glitch
        ctx.js(f'tl.to("#{eid}s{j}", {{ scale: 0.15, opacity: 0, duration: 0.3, ease: "power2.in" }}, {t(cue)});')
        alive.remove(j)
        p2 = _slots(len(alive), width=width)
        for r, a in enumerate(alive):
            # the others glide into the gap: icons already in view ease in and out (an expo.out slide started at full
            # speed, 34-40 px in its first frame; Sid, sampler v03 N011: "there are glitches here")
            ctx.js(f'tl.to("#{eid}s{a}", {{ x: {p2[r] - pos[a]:.0f}, duration: 0.45, ease: "power2.inOut" }}, {t(cue + 0.2)});')
        left = n - k - 1
        # the count changes once the icon has gone, not while it is still on screen
        ctx.js(f'tl.set("#{eid}-n", {{ textContent: {js_json(f"{left} app" + ("" if left == 1 else "s"))} }}, {t(cue + 0.3)});')
    # the one left: stop wiggling, drop its badge, step forward; the tray says Done
    ctx.js(f'tl.to("#{eid}j{keep}", {{ rotation: 0, duration: 0.12, ease: "power3.out" }}, {t(done)});')
    ctx.js(f'tl.to("#{eid}m{keep}", {{ scale: 0.3, opacity: 0, duration: 0.2, ease: {IN} }}, {t(done)});')
    ctx.js(f'tl.to("#{eid}j{keep}", {{ scale: 1.12, duration: 0.4, ease: "power2.inOut" }}, {t(done + 0.05)});')
    ctx.hide(f"#{eid}-dn")
    ctx.js(f'tl.set("#{eid}-n", {{ opacity: 0 }}, {t(done + 0.05)}); tl.set("#{eid}-dn", {{ opacity: 1 }}, {t(done + 0.05)});')
    _drift(ctx, f"#{eid}-t", done + 0.4)
    return [("front", html)]


# ---- comment-ask -------------------------------------------------------------------------------------------------
# Inter 900 capital advances in em (measured roughly; the rest default to 0.74)
_ADV = {"M": 0.93, "W": 1.03, "I": 0.33, "J": 0.6, "L": 0.6, "E": 0.62, "F": 0.6, "T": 0.68, "O": 0.8, "Q": 0.8,
        "C": 0.74, "G": 0.78, "D": 0.76, "N": 0.78, "H": 0.78, "U": 0.76, "S": 0.68, "Y": 0.72, "R": 0.7, "1": 0.5}
_HEART = ('<svg viewBox="0 0 64 64"><path id="{id}" d="M32 54s-22-13-22-29c0-7 5-12 12-12 4 0 8 2 10 6 2-4 6-6 10-6 7 0 12 5 12 12 0 16-22 29-22 29z" '
          'fill="transparent" stroke="#8a847b" stroke-width="4.5" stroke-linejoin="round"/></svg>')


def _comment(ctx, e):
    """Two different asks, from the reference's comment CTA and comment drop (measured 2026-10-19).
    CTA: the keyword types into the comment bar and posts; the bar becomes the posted comment (handle, "now", a
    heart), Sid's reply slides out under it and types itself, and the heart fills.
    Drop ("drop": true): the bar waits empty while the keyword lands as giant letters above it, then each letter falls
    into the field and becomes the typed text, the Post button wakes up and it posts."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    text = str(e["text"])
    drop = bool(e.get("drop"))
    me, by = esc(e.get("handle", "you")), esc(e.get("from", "creator"))
    initial = esc(str(e.get("initial", "Y"))[:1].upper())
    by_initial = esc(str(e.get("from_initial", "S"))[:1].upper())
    word = text.upper() if drop else text
    # each giant letter gets its own advance: one 0.7 em box per letter let an M (about 0.93 em in Inter 900) run into
    # its neighbour (effects eval 2026-10-19, "MEMORY" letters overlapping)
    adv = [_ADV.get(ch, 0.74) + 0.05 for ch in word]
    big = int(min(170, 860 / max(0.7, sum(adv)))) if drop else 0
    y0 = int(e.get("y", ctx.safe_top))
    bar_y = y0 + (big + 24 if drop else 0)
    chars = "".join(f'<span class="ch" id="{eid}c{j}">{"&nbsp;" if ch == " " else esc(ch)}</span>' for j, ch in enumerate(word))
    reply = str(e.get("reply", "")) if not drop or e.get("reply") else ""
    rchars = "".join(f'<span class="ch" id="{eid}r{j}">{"&nbsp;" if ch == " " else esc(ch)}</span>' for j, ch in enumerate(reply))
    parts = ""
    xs, ws = [], []
    if drop:  # giant letters, each its own box so it can fall into its place in the field
        x = 540 - sum(adv) * big / 2
        for j, ch in enumerate(word):
            xs.append(x)
            ws.append(adv[j] * big)
            parts += (f'<div class="big" id="{eid}L{j}" style="left:{x:.0f}px;top:{y0}px;width:{ws[j]:.0f}px;font-size:{big}px">'
                      f'{"&nbsp;" if ch == " " else esc(ch)}</div>')
            x += ws[j]
    parts += (f'<div class="cbar" id="{eid}-bar" style="top:{bar_y}px"><div class="av">{initial}</div>'
              f'<div class="fld"><div class="meta" id="{eid}-meta">{me} &middot; now</div>'
              f'<div class="fph" id="{eid}-ph">{esc(e.get("placeholder", "Add a comment…"))}</div>'
              f'<div class="ftx" id="{eid}-tx">{chars}<span class="caret" id="{eid}-car"></span></div></div>'
              f'<div class="post"><span class="p0" id="{eid}-p0">Post</span><span class="p1" id="{eid}-go">Post</span>'
              f'<span id="{eid}-hw">{_HEART.format(id=eid + "-heart")}</span></div></div>')
    if reply:
        parts += (f'<div class="rbub" id="{eid}-r" style="top:{bar_y + 110}px"><div class="av ink">{by_initial}</div>'
                  f'<div class="rx"><div class="meta">{by} &middot; now</div><div class="msg">{rchars}</div></div></div>')
    html = f'<div id="{eid}"><div class="th-cmt" id="{eid}-w">{parts}</div></div>'
    for sel in (f"#{eid}-car", f"#{eid}-go", f"#{eid}-meta", f"#{eid}-hw"):
        ctx.hide(sel)
    ctx.enter(f"#{eid}-bar", at, "y: 30, scale: 0.96", 0.32)
    if drop:
        land = at + 0.25
        for j in range(len(word)):  # the letters drop in from above the frame, one by one
            ctx.hide(f"#{eid}L{j}")
            ctx.js(f'tl.fromTo("#{eid}L{j}", {{ opacity: 1, y: {-(y0 + big + 80)}, rotation: {(-8, 6, -5, 7)[j % 4]} }}, '
                   f'{{ opacity: 1, y: 0, rotation: 0, duration: 0.42, ease: "expo.out", immediateRender: false }}, {t(land + j * 0.09)});')
            ctx.js(f'tl.set("#{eid}L{j}", {{ opacity: 1 }}, {t(land + j * 0.09)});')
        fall = land + len(word) * 0.09 + float(e.get("hold", 0.45))
        cw = 25.5  # 34 px Inter 800 capitals at +0.02 em run about 25 px
        tx0 = 160 + 20 + 56 + 18
        ctx.js(f'tl.set("#{eid}-ph", {{ opacity: 0 }}, {t(fall)});')
        for j in range(len(word)):  # ...then fall into the field, each becoming its typed letter
            dx = tx0 + j * cw + cw / 2 - (xs[j] + ws[j] / 2)
            dy = (bar_y + 18 + 18) - (y0 + big / 2)
            when = fall + j * 0.08
            ctx.js(f'tl.to("#{eid}L{j}", {{ x: {dx:.0f}, y: {dy:.0f}, scale: {34 / big:.3f}, duration: 0.3, ease: "power3.in" }}, {t(when)});')
            ctx.js(f'tl.set("#{eid}L{j}", {{ opacity: 0 }}, {t(when + 0.3)});')
            ctx.js(f'tl.set("#{eid}c{j}", {{ display: "inline" }}, {t(when + 0.3)});')
        typed = fall + len(word) * 0.08 + 0.3
    else:
        t_type = float(e.get("type_at", at + 0.35))
        speed = float(e.get("speed", 0.07))
        ctx.js(f'tl.set("#{eid}-car", {{ opacity: 1 }}, {t(t_type - 0.15)});')
        ctx.js(f'tl.set("#{eid}-ph", {{ opacity: 0 }}, {t(t_type)});')
        for j in range(len(word)):
            ctx.js(f'tl.set("#{eid}c{j}", {{ display: "inline" }}, {t(t_type + j * speed)});')
        typed = t_type + len(word) * speed
    ctx.js(f'tl.set("#{eid}-go", {{ opacity: 1 }}, {t(typed)}); tl.set("#{eid}-p0", {{ opacity: 0 }}, {t(typed)});')
    posted = float(e.get("post_at", typed + 0.35))
    # Post: the button presses, and the bar becomes the posted comment (handle and time, a heart)
    ctx.js(f'tl.to("#{eid}-go", {{ scale: 0.86, duration: 0.08, yoyo: true, repeat: 1, ease: "power2.out" }}, {t(posted)});')
    ctx.js(f'tl.set("#{eid}-car", {{ opacity: 0 }}, {t(posted)});')
    ctx.js(f'tl.to("#{eid}-go", {{ opacity: 0, duration: 0.12, ease: {IN} }}, {t(posted + 0.16)});')
    ctx.js(f'tl.fromTo("#{eid}-tx", {{ y: 0 }}, {{ y: 10, duration: 0.25, ease: {OUT} }}, {t(posted + 0.16)});')
    ctx.js(f'tl.fromTo("#{eid}-meta", {{ opacity: 0, y: 8 }}, {{ opacity: 1, y: 0, duration: 0.25, ease: {OUT}, immediateRender: false }}, {t(posted + 0.2)});')
    ctx.js(f'tl.fromTo("#{eid}-hw", {{ opacity: 0, scale: 0.5 }}, {{ opacity: 1, scale: 1, duration: 0.25, ease: {OUT}, immediateRender: false }}, {t(posted + 0.25)});')
    last = posted + 0.5
    if reply:
        reply_at = float(e.get("reply_at", posted + 0.55))
        ctx.enter(f"#{eid}-r", reply_at, "y: -24, scale: 0.94", 0.32)
        for j in range(len(reply)):
            ctx.js(f'tl.set("#{eid}r{j}", {{ display: "inline" }}, {t(reply_at + 0.3 + j * 0.03)});')
        liked = reply_at + 0.3 + len(reply) * 0.03 + 0.15
        acc = str(ctx.build.cfg.get("theme", {}).get("accent", "#5B8CFF"))  # a hex: GSAP cannot tween a CSS variable
        ctx.js(f'tl.to("#{eid}-heart", {{ fill: "{acc}", stroke: "{acc}", duration: 0.12 }}, {t(liked)});')
        ctx.js(f'tl.fromTo("#{eid}-hw", {{ scale: 1 }}, {{ scale: 1.25, duration: 0.12, yoyo: true, repeat: 1, ease: "power2.out", immediateRender: false }}, {t(liked)});')
        last = liked + 0.3
    _drift(ctx, f"#{eid}-w", last)
    ctx.place({"effect": ctx.i, "kind": "comment-ask", "mode": "drop" if drop else "cta", "bar_y": bar_y})
    return [("front", html)]


def render(ctx, e):
    return {"timeline": _timeline, "jiggle-delete": _jiggle, "comment-ask": _comment}[e["kind"]](ctx, e)


def lint(e, i):
    k, errs = e["kind"], []
    if k == "timeline":
        clips = e.get("clips") or ["intro", "cut", "b-roll", "end"]
        if not 1 <= len(clips) <= 6:
            errs.append(f"effect {i} timeline takes 1 to 6 clips")
        elif max(len(str(c)) for c in clips) * 11 + 24 > 794 / len(clips) * 0.8:
            errs.append(f"effect {i} timeline clip names are too long for {len(clips)} blocks (about {int((794 / len(clips) * 0.8 - 24) / 11)} characters each)")
        if int(e.get("tracks", 3)) not in (2, 3):
            errs.append(f"effect {i} timeline takes 2 or 3 tracks")
        if len(str(e.get("label", "Timeline"))) > 22:
            errs.append(f"effect {i} timeline label is over 22 characters; it runs into the timecode")
        if len(e.get("cuts", [])) > 3:
            errs.append(f"effect {i} timeline takes at most 3 cuts")
        for c in e.get("cuts", []):
            if "at" in e and not float(e["at"]) + 0.45 <= float(c) <= float(e.get("out", 1e9)):
                errs.append(f"effect {i} timeline cut {c} is outside the playhead's run")
    if k == "jiggle-delete":
        apps = e.get("apps", [])
        if not 2 <= len(apps) <= 5:
            errs.append(f"effect {i} jiggle-delete takes 2 to 5 apps (4 fill the tray)")
        brands = _brands()
        for a in apps:
            if not a.get("logo") and a.get("app") not in brands:
                errs.append(f"effect {i} jiggle-delete app {a.get('app')!r} is not in the logo kit (third-party-logos/brands.tsv); give logo: <path> instead")
            nm = a.get("name") or brands.get(a.get("app"), (a.get("app", ""),))[0]
            if len(str(nm)) > 10:
                errs.append(f"effect {i} jiggle-delete name {nm!r} is over 10 characters; set a shorter name")
        keep = e.get("keep")
        if isinstance(keep, int) and not 0 <= keep < len(apps):
            errs.append(f"effect {i} jiggle-delete keep {keep} is not one of the apps")
        if isinstance(keep, str) and not any(a.get("app") == keep or a.get("name") == keep for a in apps):
            errs.append(f"effect {i} jiggle-delete keep {keep!r} is not one of the apps")
        if len(str(e.get("label", "EDIT MODE"))) > 18:
            errs.append(f"effect {i} jiggle-delete title is over 18 characters")
    if k == "comment-ask":
        text = str(e.get("text", ""))
        if not 1 <= len(text) <= 28:
            errs.append(f"effect {i} comment-ask text takes 1 to 28 characters (a keyword or a short question)")
        if e.get("drop") and len(text) > 8:
            errs.append(f"effect {i} comment-ask drop takes a keyword of 8 characters or fewer (each letter falls into the field)")
        if len(str(e.get("reply", ""))) > 30:
            errs.append(f"effect {i} comment-ask reply is over 30 characters; it runs out of the bubble")
        if e.get("label"):
            errs.append(f"effect {i} comment-ask takes no label; the keyword is the message")
    return errs
