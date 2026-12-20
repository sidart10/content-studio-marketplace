"""Frame effects: video-card (a 16:9 card with a play button pointing to a longer video), grid (Sid's own Short covers
pop in and tile across the headroom), phone-frame (the take shrinks into a phone with a scrubber, then grows back),
title-card (the one full-frame card: a timecode and one big word typing on, 1.6 s at most) and reel-feed (a whip into
a small vertical feed of Sid's own Short covers, then a whip back).

Images (covers, the video card's thumbnail) are paths relative to the build folder, like every other media path; copy
them into build/assets first. Only Sid's own published covers and thumbnails, or likeness-ledger "yes" images of him.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from ._common import IN, OUT, esc, t

KINDS = ("video-card", "grid", "phone-frame", "title-card", "reel-feed")
RESTAGE = ("phone-frame", "reel-feed")
BEHIND = ("grid",)  # the wall sits under the cut-out: his hair crosses it  # auto punch-ins skip these lines
OWN_LABEL = KINDS  # none of these takes the builder's label line: the headroom is theirs (lint rejects "label")

IMG = (".png", ".jpg", ".jpeg", ".webp")


def backdrop_for(e):
    """The video card puts the take in a mid-shot for its line, so the blurred backdrop has to be there."""
    # the mid-shot is opt-in (reframe: true): Sid 2026-10-19 on the reference, "he's doing none of that... the screen
    # stays as is... blurring makes it worse". By default the take stays full frame and nothing is blurred
    if e["kind"] in ("video-card", "grid") and e.get("reframe", False):
        return "soft"
    return False
P3 = '"power3.out"'

CSS = """
.th-vc { position: absolute; box-sizing: border-box; border-radius: 24px; overflow: hidden; box-shadow: 0 0 0 1.5px rgba(250,250,248,.12), 0 30px 60px rgba(0,0,0,.4); }
.th-vc .vcb { position: absolute; left: 0; right: 0; bottom: 0; background: rgba(25,23,20,.96); }
.th-vc .vct { position: absolute; left: 28px; top: 14px; font-family: var(--voice2); font-style: italic; font-weight: 500; letter-spacing: -0.02em; line-height: 1.05; color: var(--paper); white-space: nowrap; }
.th-vc .vcs { position: absolute; left: 30px; font-family: ui-monospace, "SF Mono", Menlo, monospace; font-weight: 600; font-size: 17px; letter-spacing: .14em; text-transform: uppercase; color: rgba(250,250,248,.62); white-space: nowrap; }
.th-vc .vcs span { position: absolute; left: 0; top: 0; }
.th-vc .vcplay { position: absolute; width: 96px; height: 96px; margin: -48px 0 0 -48px; border-radius: 50%; background: rgba(250,250,248,.92); box-shadow: 0 10px 26px rgba(0,0,0,.35); }
.th-vc .vcplay::after { content: ""; position: absolute; left: 38px; top: 30px; border-left: 30px solid var(--ink); border-top: 18px solid transparent; border-bottom: 18px solid transparent; }
.th-vc .vcbar { position: absolute; left: 18px; right: 18px; height: 5px; border-radius: 3px; background: rgba(250,250,248,.32); }
.th-vc .vcfill { width: 100%; height: 100%; border-radius: 3px; background: var(--paper); transform-origin: 0 50%; }
.th-vc img.vci { position: absolute; left: 0; top: 0; object-fit: cover; }
.th-grid-tile { position: absolute; box-sizing: border-box; border: 4px solid #fff; border-radius: 14px; overflow: hidden; background: #fff; box-shadow: 0 14px 30px rgba(25,23,20,.2); }
.th-grid-tile img { width: 100%; height: 100%; object-fit: cover; border-radius: 11px; }
.th-grid-count { position: absolute; display: flex; align-items: center; gap: 10px; height: 48px; padding: 0 20px; box-sizing: border-box; border-radius: 999px; background: var(--ink); color: #fff; font-weight: 700; font-size: 26px; white-space: nowrap; box-shadow: 0 10px 24px rgba(25,23,20,.22); }
.th-grid-count i { width: 12px; height: 12px; border-radius: 50%; background: var(--accent); }
.th-ph-bg { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }  /* the behind layer has no size of its own: inset: 0 paints nothing */
.th-ph-bg.bg-ink { background: radial-gradient(ellipse 85% 55% at 50% 44%, color-mix(in srgb, var(--accent) 26%, #1d1a17) 0%, #141210 62%, #0d0c0b 100%); }
.th-ph-bg.bg-paper { background: radial-gradient(ellipse 85% 55% at 50% 44%, #fffdf8 0%, #efe9df 70%, #e4ddd1 100%); }
.th-ph-bg.bg-accent { background: radial-gradient(ellipse 85% 55% at 50% 44%, color-mix(in srgb, var(--accent) 88%, #fff) 0%, var(--accent) 55%, color-mix(in srgb, var(--accent) 70%, #000) 100%); }
.th-ph-ov { position: absolute; box-sizing: border-box; }
.th-ph-ov .isl { position: absolute; left: 37%; width: 26%; top: 2.2%; height: 2.6%; border-radius: 999px; background: #0b0a09; }
.th-ph-ov .btn { position: absolute; width: 7px; border-radius: 4px; background: #e9e2d6; }
.th-ph-ov .tm { position: absolute; left: 9%; bottom: 7.5%; font-family: ui-monospace, Menlo, monospace; font-weight: 600; font-size: 42px; letter-spacing: 0.04em; color: #fff; text-shadow: 0 1px 8px rgba(0,0,0,.5); white-space: nowrap; }
.th-ph-ov .ph-bar { position: absolute; left: 9%; right: 9%; bottom: 5%; height: 10px; border-radius: 5px; background: rgba(255,255,255,.38); }
.th-ph-ov .ph-bar b { position: absolute; left: 0; top: 0; height: 10px; width: 100%; border-radius: 5px; background: #fff; transform-origin: 0 50%; }
.th-ph-ov .ph-bar i { position: absolute; left: 0; top: -12px; width: 34px; height: 34px; margin-left: -17px; border-radius: 50%; background: #fff; box-shadow: 0 2px 8px rgba(0,0,0,.35); }
.th-title-card { position: absolute; inset: 0; }
.th-title-card .th-tc-code { position: absolute; left: 96px; width: 888px; text-align: center; font-family: ui-monospace, Menlo, monospace; font-weight: 600; font-size: 30px; letter-spacing: 0.22em; color: color-mix(in srgb, var(--accent) 80%, #fff); }
.th-title-card .th-tc-lines { position: absolute; left: 0; right: 0; margin: 0 auto; width: fit-content; max-width: 888px; text-align: center; }
.th-title-card .th-tc-word { position: relative; display: block; white-space: nowrap; font-weight: 900; letter-spacing: -0.04em; line-height: 0.98; color: var(--paper); }
.th-title-card.bg-paper .th-tc-word { color: var(--ink); }
.th-title-card .th-tc-word .ch { visibility: hidden; }
.th-title-card .th-tc-cw { position: relative; display: inline-block; width: 0; height: 0.78em; vertical-align: -0.04em; }
.th-title-card .th-tc-cw i { position: absolute; top: 0; left: 0.06em; width: 0.42em; height: 100%; background: var(--accent); opacity: 0; }
.th-title-card .th-tc-line { height: 12px; width: 46%; margin: 26px auto 0; border-radius: 6px; background: var(--accent); transform-origin: 50% 50%; }
.th-rf { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; overflow: hidden; background: #000; }
.th-rf .col { position: absolute; left: 0; top: 0; width: 1080px; }
.th-rf .reel { position: relative; width: 1080px; height: 1920px; overflow: hidden; }
.th-rf .reel > img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.th-rf .reel .tshade { position: absolute; left: 0; right: 0; top: 0; height: 340px; background: linear-gradient(180deg, rgba(0,0,0,.62), transparent); }
.th-rf .reel .rshade { position: absolute; left: 0; right: 0; bottom: 0; height: 820px; background: linear-gradient(180deg, transparent, rgba(0,0,0,.6) 45%, rgba(0,0,0,.82)); }
.th-rf .reel .who { position: absolute; left: 40px; bottom: 300px; display: flex; align-items: center; gap: 18px; color: #fff; font-weight: 700; font-size: 34px; }
.th-rf .reel .who i { display: flex; align-items: center; justify-content: center; width: 68px; height: 68px; border-radius: 50%; background: var(--accent); font-style: normal; font-weight: 800; font-size: 30px; }
.th-rf .reel .who b { padding: 8px 22px; border: 2.5px solid rgba(255,255,255,.9); border-radius: 14px; font-weight: 700; font-size: 28px; }
.th-rf .reel .cap { position: absolute; left: 40px; right: 190px; bottom: 236px; color: #fff; font-weight: 500; font-size: 32px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.th-rf .reel .aud { position: absolute; left: 40px; bottom: 182px; color: rgba(255,255,255,.9); font-weight: 500; font-size: 27px; white-space: nowrap; }
.th-rf .rail { position: absolute; right: 30px; bottom: 260px; display: flex; flex-direction: column; align-items: center; gap: 38px; color: #fff; font-weight: 600; font-size: 25px; filter: drop-shadow(0 2px 6px rgba(0,0,0,.55)); }
.th-rf .rail span { display: flex; flex-direction: column; align-items: center; gap: 8px; }
.th-rf .rail svg { width: 64px; height: 64px; }
.th-rf .top { position: absolute; left: 0; right: 0; top: 60px; height: 70px; filter: drop-shadow(0 2px 6px rgba(0,0,0,.55)); }
.th-rf .top svg { position: absolute; top: 4px; width: 60px; height: 60px; }
.th-rf .top b { position: absolute; left: 0; right: 0; text-align: center; color: #fff; font-weight: 700; font-size: 38px; }
"""

_COVERS = ["assets/covers/s01-not-learning.png", "assets/covers/s02-rereads-everything.png",
           "assets/covers/s03-long-chats.png", "assets/covers/s05-four-places.png",
           "assets/covers/merged-changes.png", "assets/covers/haiku-5-5.png"]

EXAMPLE = {
    "video-card": {"kind": "video-card", "title": "What your AI remembers", "kicker": "Full video \u00b7 12 chapters",
                   "src": "assets/covers/memory-longform.png", "sub": "01 The memory files"},
    "grid": {"kind": "grid", "covers": _COVERS},
    "phone-frame": {"kind": "phone-frame", "time": "0:15 / 0:21"},
    "title-card": {"kind": "title-card", "text": "TITLE CARD", "out": 2.5},
    "reel-feed": {"kind": "reel-feed", "covers": _COVERS[:4], "top": "Reels", "out": 2.4},
}


def _src(c):
    return c if isinstance(c, str) else c["src"]


def _media(ctx, src):
    ctx.build.media.append(src)  # the builder's missing-media check covers these images too
    return esc(src)


def _timecode(sec, fps=30):
    f = int(round(sec * fps))
    return f"{f // (3600 * fps):02d}:{f // (60 * fps) % 60:02d}:{f // fps % 60:02d}:{f % fps:02d}"


def render(ctx, e):
    return {"video-card": _video_card, "grid": _grid, "phone-frame": _phone, "title-card": _title,
            "reel-feed": _feed}[e["kind"]](ctx, e)


def _video_card(ctx, e):
    """The reference's video card (measured 2026-10-19): a big card with the video itself playing in its 16:9 top
    half and a dark band under it carrying a large second-voice title and a small mono line that names the chapter
    playing. It pops up from small at its own centre, a play button shows and fades as the clip starts, and a thin
    progress line runs along the bottom of the picture. Beside a list panel it takes the room left of the panel;
    on its own it is centred over the head band. The take stays full frame (reframe: true opts into a mid-shot).

    chapters: [{"name", "src", "start", "at"}] (src a video or an image, build-relative; start = seconds into it;
    at = when it begins, the first one at the card's at). Or a single "src" (+ "start"). Only Sid's own videos."""
    from ._head import reframe, mid_shot, to_screen
    eid, at, out = ctx.eid, ctx.at, ctx.out
    chs = e.get("chapters") or [{"src": e["src"], "start": e.get("start", 0), "name": e.get("sub", "")}]
    from ._head import face_in
    mid = bool(e.get("reframe", False)) and not ctx.panel
    if ctx.panel:
        x0, w = ctx.panel["col_left"], ctx.panel["col_right"] - ctx.panel["col_left"]
        head_top = ctx.top  # the builder moves it when the panel holds a mid-shot
    else:
        w = int(e.get("width", 700))
        x0 = 540 - w // 2
        head_top = int(to_screen(540, ctx.top, *mid_shot())[1]) if mid else ctx.top
    band = 128
    y0 = int(e.get("y", ctx.safe_top))
    # full frame: the card may run over the hair and the top of the forehead, never down to the eyes
    fx, fy, fw, fh = face_in(ctx)
    floor = (head_top + 300) if mid else fy + fh * 0.12
    if y0 + w * 9 / 16 + band > floor:
        w2 = int(max(420, (floor - y0 - band) * 16 / 9))
        x0, w = x0 + (w - w2) // 2 if not ctx.panel else x0 + (w - w2) // 2, w2
    vh = round(w * 9 / 16)
    h = vh + band
    title = str(e["title"])
    tsize = int(min(62, (w - 56) / (0.48 * max(1, len(title)))))
    cx, cy = x0 + w / 2, y0 + h / 2
    hold_end = out if out < ctx.end - 0.01 else ctx.end
    parts, sels = [], [f"#{eid}-c"]
    for j, c in enumerate(chs):
        c_at = float(c.get("at", at)) if j else at
        c_end = float(chs[j + 1]["at"]) if j + 1 < len(chs) else hold_end
        style = (f"left:{x0}px;top:{y0}px;width:{w}px;height:{vh}px;border-radius:24px 24px 0 0;"
                 f"transform-origin:{w / 2:.0f}px {h / 2:.0f}px")
        if str(c["src"]).lower().endswith(IMG):  # a still chapter goes inside the card itself
            continue
        parts.append(("video", {"id": f"{eid}-v{j}", "src": c["src"], "at": c_at, "dur": max(0.3, c_end - c_at),
                                "media_start": float(c.get("start", 0)), "level": "front", "style": style}))
        sels.append(f"#{eid}-v{j}")
        ctx.hide(f"#{eid}-v{j}")
        if j:
            ctx.js(f'tl.set("#{eid}-v{j}", {{ opacity: 1 }}, {t(c_at)}); tl.set("#{eid}-v{j - 1}", {{ opacity: 0 }}, {t(c_at)});')
    stills = "".join(f'<img class="vci" id="{eid}-i{j}" src="{_media(ctx, c["src"])}" alt="" style="width:{w}px;height:{vh}px" />'
                     for j, c in enumerate(chs) if str(c["src"]).lower().endswith(IMG))
    subs = "".join(f'<span id="{eid}-s{j}">{esc(c.get("name", ""))}</span>' for j, c in enumerate(chs))
    kicker = e.get("kicker")
    if kicker:
        subs = f'<span id="{eid}-k">{esc(kicker)}</span>' + subs
    html = (f'<div id="{eid}"><div class="th-vc" id="{eid}-c" style="left:{x0}px;top:{y0}px;width:{w}px;height:{h}px;'
            f'transform-origin:{w / 2:.0f}px {h / 2:.0f}px">{stills}'
            f'<div class="vcplay" id="{eid}-play" style="left:{w / 2:.0f}px;top:{vh / 2:.0f}px"></div>'
            f'<div class="vcbar" style="top:{vh - 14}px"><div class="vcfill" id="{eid}-fill"></div></div>'
            f'<div class="vcb" style="height:{band}px"><div class="vct" style="font-size:{tsize}px">{esc(title)}</div>'
            f'<div class="vcs" style="top:{band - 34}px">{subs}</div></div></div></div>')
    # the chapter line: the kicker first (e.g. "Walkthrough · 2 chapters"), then each chapter's name at its cue
    lines = ([f"#{eid}-k"] if kicker else []) + [f"#{eid}-s{j}" for j in range(len(chs))]
    cues = ([at] if kicker else []) + [at + (0.9 if kicker else 0)] + [float(c["at"]) for c in chs[1:]]
    for k, sel in enumerate(lines):
        if k:
            ctx.hide(sel)
            ctx.js(f'tl.set("{lines[k - 1]}", {{ opacity: 0 }}, {t(cues[k])}); tl.set("{sel}", {{ opacity: 1 }}, {t(cues[k])});')
    for j, c in enumerate(chs):
        if str(c["src"]).lower().endswith(IMG) and j:
            ctx.hide(f"#{eid}-i{j}")
            ctx.js(f'tl.set("#{eid}-i{j}", {{ opacity: 1 }}, {t(float(c["at"]))});')
    group = ", ".join(sels)
    ctx.hide(f"#{eid}-c")
    # pops up from small at its own centre (the reference grows it in about 0.2 s, no bounce)
    ctx.js(f'tl.fromTo("{group}", {{ opacity: 1, scale: 0.12 }}, {{ opacity: 1, scale: 1, duration: 0.32, ease: "expo.out", immediateRender: false }}, {t(at)});')
    for j, c in enumerate(chs[1:], 1):  # later chapters stay hidden until their cue even though the group scaled in
        if f"#{eid}-v{j}" in sels:
            ctx.js(f'tl.set("#{eid}-v{j}", {{ opacity: 0 }}, {t(at)});')
    ctx.js(f'tl.fromTo("#{eid}-play", {{ opacity: 1, scale: 1 }}, {{ opacity: 0, scale: 1.3, duration: 0.3, ease: {IN}, immediateRender: false }}, {t(at + 0.7)});')
    ctx.js(f'tl.fromTo("#{eid}-fill", {{ scaleX: 0.04 }}, {{ scaleX: {e.get("progress", 0.6)}, duration: {max(0.4, hold_end - at - 0.3):.2f}, ease: "none", immediateRender: false }}, {t(at + 0.3)});')
    if mid:
        reframe(ctx, at - 0.15, out, dur=0.5)
    if out < ctx.end - 0.01:
        ctx.js(f'tl.to("{group}", {{ opacity: 0, scale: 0.9, duration: 0.25, ease: {IN} }}, {t(out - 0.25)});')
    ctx.place({"effect": ctx.i, "kind": "video-card", "x": x0, "y": y0, "w": w, "h": h, "panel": bool(ctx.panel)})
    return [("front", html)] + parts


def _grid(ctx, e):
    """The reference's playing grid (measured again 2026-10-19 after Sid: "all of those little reels around my head,
    hovering and going away... that's the main one"): his own reels, playing, drop in from above the frame one every
    two frames, tilted, and land in a loose grid around the head (3 x 2 beside a list panel, 4 x 2 on their own),
    under the cut-out so the hair crosses the bottom row. They hover while the line plays, then fly up and out to the
    top right. Cards are about 0.72 wide to tall with a white border. The take stays full frame, as his does (reframe:
    true opts into a mid-shot); the head and hair cover the middle of the bottom row, so the reels sit around it.

    reels: [{"src": video, "start": s}] (Sid's own published Shorts; they repeat to fill the grid), or covers: images."""
    import random
    from ._head import reframe
    eid, at, out = ctx.eid, ctx.at, ctx.out
    items = e.get("reels") or [{"src": c} for c in e.get("covers", [])]
    items = [it if isinstance(it, dict) else {"src": it} for it in items]
    if ctx.panel:
        left, right, cols = ctx.panel["col_left"], ctx.panel["col_right"], int(e.get("cols", 3))
    else:
        left, right, cols = 48, 1032, int(e.get("cols", 4))
    rows, gap = int(e.get("rows", 2)), 12
    w = (right - left - (cols - 1) * gap) / cols
    h = round(w / 0.72)
    x0 = left
    y0 = int(e.get("y", max(ctx.safe_top, 300 if ctx.panel else ctx.safe_top)))
    rnd = random.Random(int(e.get("seed", 7)))
    step = float(e.get("step", 0.067))  # one card every two frames, like the reference
    cells = [(r, c) for r in range(rows) for c in range(cols)]
    order = cells[:]
    rnd.shuffle(order)  # his land in a scattered order, not row by row
    hold_end = out if out < ctx.end - 0.01 else ctx.end
    exit_at = out - 0.45
    tiles, parts = "", []
    for k, (r, c) in enumerate(order):
        it = items[k % len(items)]
        x = x0 + c * (w + gap) + rnd.uniform(-8, 8)
        y = y0 + r * (h + gap) + rnd.uniform(-8, 8)
        land = rnd.uniform(-3.5, 3.5)
        tid = f"{eid}g{k}"
        box = (f"left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;height:{h}px;border-radius:14px;"
               f"box-shadow:0 0 0 4px #fff, 0 16px 34px rgba(0,0,0,.35);transform-origin:{w / 2:.0f}px {h / 2:.0f}px")
        if str(it["src"]).lower().endswith(IMG):
            tiles += (f'<div class="th-grid-tile" id="{tid}" style="left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;height:{h}px">'
                      f'<img src="{_media(ctx, _src(it["src"]))}" alt="" /></div>')
        else:  # a reel that plays: its own box under the cut-out
            parts.append(("video", {"id": tid, "src": it["src"], "at": at, "dur": max(0.5, hold_end - at),
                                    "media_start": float(it.get("start", 0)), "level": "behind", "style": box}))
        ctx.hide(f"#{tid}")
        when = at + k * step
        ctx.js(f'tl.fromTo("#{tid}", {{ opacity: 1, y: {-(y + h + 60):.0f}, rotation: {rnd.uniform(-18, 18):.1f} }}, '
               f'{{ opacity: 1, y: 0, rotation: {land:.1f}, duration: 0.42, ease: "expo.out", immediateRender: false }}, {t(when)});')
        # hovering while it holds: a slow float up and down with a little sway, each card on its own phase
        h0, h1 = when + 0.45, (exit_at if out < ctx.end - 0.01 else hold_end) - 0.05
        if h1 - h0 > 0.4:
            per = rnd.uniform(0.8, 1.1)
            reps = max(0, int((h1 - h0) / per) - 1)
            ctx.js(f'tl.to("#{tid}", {{ y: {rnd.choice((-1, 1)) * rnd.uniform(7, 12):.1f}, rotation: {land + rnd.uniform(-1.6, 1.6):.1f}, '
                   f'duration: {(h1 - h0) / (reps + 1):.2f}, ease: "sine.inOut", yoyo: true, repeat: {reps} }}, {t(h0)});')
        if out < ctx.end - 0.01:  # up and out to the top right, last in first out
            ctx.js(f'tl.to("#{tid}", {{ x: {380 + rnd.uniform(0, 200):.0f}, y: {-(y + h + 220):.0f}, rotation: {rnd.uniform(12, 30):.1f}, '
                   f'duration: 0.36, ease: "power3.in" }}, {t(exit_at + (len(order) - 1 - k) * 0.02)});')
    if not ctx.panel and e.get("reframe", False):
        reframe(ctx, at - 0.15, out, dur=0.5)
    ctx.place({"effect": ctx.i, "kind": "grid", "tiles": len(order), "top": y0, "bottom": round(y0 + rows * (h + gap)),
               "card_w": round(w), "panel": bool(ctx.panel)})
    return [("behind", f'<div id="{eid}">{tiles}</div>')] + parts


def _phone(ctx, e):
    """Sid inside a phone (the reference's title card -> phone push, measured 2026-10-19): a synced copy of the take in
    a cream-bezelled phone with an island and side buttons, over a designed background; it shrinks fast to `scale`,
    keeps pushing in slowly while the scrubber runs, then grows back to the full frame and swaps for the take.
    Moves only by transform (x, y, scale): layout properties snap to whole pixels and stutter under seek capture."""
    s1, cx = float(e.get("scale", 0.6)), 540.0
    if ctx.panel:  # beside a list panel the phone sits in the room left of it, like the reference (13 / 18)
        col = ctx.panel["col_right"] - ctx.panel["col_left"]
        s1 = min(s1, (col - 2 * float(e.get("bezel", 18))) / 1080)
        cx = (ctx.panel["col_left"] + ctx.panel["col_right"]) / 2
    parts, _ = phone_parts(ctx, e, s1, float(e.get("cy", 880)), bar=True, cx=float(e.get("cx", cx)))
    return parts


def phone_parts(ctx, e, s1, cy, bar=True, kind="phone-frame", cx=540.0):
    """The phone itself, shared by phone-frame and the staged kinds (shell, green-screen: Sid small in a phone at the
    bottom, the graphic above it; his idea on sampler v03 N009, "put me in a phone and then have this thing happening
    above it"). A synced copy of the take plays in the phone, so no matte is involved: nothing can show through him.
    Returns (parts, hold_end); the phone grows back from hold_end over 0.9 s (sine.inOut: Sid found 0.5 s returns
    "very snappy, rough") and lands exactly on the take before `out`."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    s0 = float(e.get("start_scale", 1.0))
    s2 = s1 * float(e.get("push", 0.95))
    bezel, radius = float(e.get("bezel", 18)), float(e.get("radius", 70))
    R, B = radius / s1, bezel / s1  # authored at full size; they read as radius and bezel at scale s1

    def ty(s):  # the centre moves from 960 (full) to cy (small) as the phone shrinks
        return (cy - 960) * (1 - s) / max(1e-6, 1 - s1)

    def tx(s):  # and from 540 to cx (left of a list panel)
        return (cx - 540) * (1 - s) / max(1e-6, 1 - s1)

    sc = ctx.scene
    back_dur = 0.9
    hold_end = max(at + 1.1, out - back_dur - 0.1)
    box = f"#{eid}-ph"
    shell = (f"left:0;top:0;width:1080px;height:1920px;transform-origin:540px 960px;border-radius:{R:.0f}px;background:#0b0a09;"
             f"box-shadow:0 0 0 {B:.0f}px #f3eee5, 0 60px 120px rgba(0,0,0,.45)")
    vid = ("video", {"id": f"{eid}-ph", "src": sc["video"]["src"], "at": at, "dur": max(0.5, out - at),
                     "media_start": at - float(sc["start"]), "level": "behind", "style": shell})
    bg = f'<div class="th-ph-bg bg-{esc(e.get("bg", "ink"))}" id="{eid}-bg"></div>'
    p0, p1 = (e.get("progress") or [0.62, 0.78])[:2]
    bw = 1080 * 0.82
    tm = f'<div class="tm" id="{eid}-tm">{esc(e["time"])}</div>' if e.get("time") and bar else ""
    k = B + 9  # side buttons sit just outside the bezel
    bar_html = f'<div class="ph-bar"><b id="{eid}-fill"></b><i id="{eid}-knob"></i></div>' if bar else ""
    ov = (f'<div class="th-ph-ov" id="{eid}-ov" style="left:0;top:0;width:1080px;height:1920px;transform-origin:540px 960px">'
          f'<div class="isl"></div><div class="btn" style="left:{-k:.0f}px;top:22%;height:7%;width:{12 / s1:.0f}px"></div>'
          f'<div class="btn" style="left:{-k:.0f}px;top:31%;height:7%;width:{12 / s1:.0f}px"></div>'
          f'<div class="btn" style="right:{-k:.0f}px;top:26%;height:11%;width:{12 / s1:.0f}px"></div>'
          f'{tm}{bar_html}</div>')
    for sel in (f"#{eid}-bg", box, f"#{eid}-ov"):
        ctx.hide(sel)
        ctx.js(f'tl.set("{sel}", {{ opacity: 1 }}, {t(at)});')  # a cut, like the reference: no fade
    cut = f"#{ctx.sid}-cut" if sc.get("cutout") else None
    if cut:  # the full-size silhouette would sit over the phone
        ctx.js(f'tl.set("{cut}", {{ opacity: 0 }}, {t(at)});')
    for sel in (box, f"#{eid}-ov"):
        ctx.js(f'tl.set("{sel}", {{ scale: {s0}, x: {tx(s0):.1f}, y: {ty(s0):.1f} }}, {t(at)});')
        ctx.js(f'tl.to("{sel}", {{ scale: {s1:.4f}, x: {tx(s1):.1f}, y: {ty(s1):.1f}, duration: 0.42, ease: "expo.out" }}, {t(at)});')
        ctx.js(f'tl.to("{sel}", {{ scale: {s2:.4f}, x: {tx(s2):.1f}, y: {ty(s2):.1f}, duration: {max(0.2, hold_end - at - 0.42):.2f}, ease: "none" }}, {t(at + 0.42)});')
        ctx.js(f'tl.to("{sel}", {{ scale: 1, x: 0, y: 0, duration: {back_dur}, ease: "sine.inOut" }}, {t(hold_end)});')
    # the bezel and corners melt away as it grows, so the full frame lands clean
    ctx.js(f'tl.to("{box}", {{ borderRadius: 0, boxShadow: "0 0 0 0px #f3eee5, 0 0px 0px rgba(0,0,0,0)", duration: {back_dur}, ease: "sine.inOut" }}, {t(hold_end)});')
    if bar:
        run = max(0.3, hold_end - at - 0.3)
        ctx.js(f'tl.fromTo("#{eid}-fill", {{ scaleX: {p0} }}, {{ scaleX: {p1}, duration: {run:.2f}, ease: "none" }}, {t(at + 0.3)});')
        ctx.js(f'tl.fromTo("#{eid}-knob", {{ x: {p0 * bw:.0f} }}, {{ x: {p1 * bw:.0f}, duration: {run:.2f}, ease: "none" }}, {t(at + 0.3)});')
    ctx.js(f'tl.to("#{eid}-ov", {{ opacity: 0, duration: 0.25, ease: "sine.inOut" }}, {t(hold_end)});')
    for sel in (f"#{eid}-bg", box):  # at full frame the phone shows exactly the take: swap back without a seam
        ctx.js(f'tl.set("{sel}", {{ opacity: 0 }}, {t(hold_end + back_dur)});')
    if cut:
        ctx.js(f'tl.set("{cut}", {{ opacity: 1 }}, {t(hold_end + back_dur)});')
    w1, h1 = 1080 * s1, 1920 * s1
    ctx.place({"effect": ctx.i, "kind": kind, "phone": [round(540 + tx(s1) - w1 / 2), round(960 + ty(s1) - h1 / 2), round(w1), round(h1)],
               "bg": e.get("bg", "ink")})
    return [("behind", f'<div id="{eid}-b">{bg}</div>'), vid, ("front", f'<div id="{eid}">{ov}</div>')], hold_end


def _title(ctx, e):
    """The full-frame card (the reference's TITLE CARD): a running timecode and one or two big lines typing on, an
    underline, on the same background the phone push uses, so a title card can cut straight into the phone."""
    eid, at = ctx.eid, ctx.at
    lines = str(e["text"]).upper().split()[:2]
    dur = min(1.8, float(e.get("dur", 1.5)), ctx.out - at)
    longest = max(len(x) for x in lines)
    size = int(min(250, 860 / (0.74 * longest)))
    h = size * 0.98 * len(lines) + 38
    wy = int(e.get("y", 880 - h / 2))
    bg = e.get("bg", "ink")
    code0 = float(e.get("timecode_s", at))
    # every letter holds its place from the start (visibility, not display) and the caret is one zero-width mark per
    # gap: typing into a centred line with display:none re-centred the word on every key, so typed letters slid
    # 28-71 px a frame (effects eval 2026-10-19, jolts)
    words, k = "", 0
    for ln in lines:
        chars = "".join(f'<span class="ch" id="{eid}c{k + j}">{esc(ch)}</span><span class="th-tc-cw"><i id="{eid}k{k + j}"></i></span>'
                        for j, ch in enumerate(ln))
        lead = f'<span class="th-tc-cw"><i id="{eid}k-s0"></i></span>' if k == 0 else ""
        words += f'<span class="th-tc-word" style="font-size:{size}px">{lead}{chars}</span>'
        k += len(ln)
    html = (f'<div id="{eid}"><div class="th-title-card bg-{esc(bg)}" id="{eid}-card" data-covers-frame><div class="th-ph-bg bg-{esc(bg)}"></div>'
            f'<div class="th-tc-code" id="{eid}-code" style="top:{wy - 80}px">{_timecode(code0)}</div>'
            f'<div class="th-tc-lines" style="top:{wy}px">{words}'
            f'<div class="th-tc-line" id="{eid}-line"></div></div></div></div>')
    ctx.hide(f"#{eid}-card")
    ctx.js(f'tl.set("#{eid}-card", {{ opacity: 1 }}, {t(at)});')  # a hard cut in, like the reference
    for f in range(1, int(dur * 15)):  # the timecode runs (every other frame)
        ctx.js(f'tl.set("#{eid}-code", {{ textContent: "{_timecode(code0 + f / 15)}" }}, {t(at + f / 15)});')
    speed = min(0.07, 0.6 / max(1, k))
    ctx.js(f'tl.set("#{eid}k-s0", {{ opacity: 1 }}, {t(at)});')
    prev = f"#{eid}k-s0"
    for j in range(k):
        tj = t(at + 0.12 + j * speed)
        ctx.js(f'tl.set("#{eid}c{j}", {{ visibility: "visible" }}, {tj}); tl.set("{prev}", {{ opacity: 0 }}, {tj}); '
               f'tl.set("#{eid}k{j}", {{ opacity: 1 }}, {tj});')
        prev = f"#{eid}k{j}"
    typed = at + 0.12 + k * speed
    ctx.js(f'tl.fromTo("#{eid}-line", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.3, ease: {OUT} }}, {t(typed)});')
    ctx.js(f'tl.set("{prev}", {{ opacity: 0 }}, {t(typed + 0.15)});')
    if not e.get("into_phone"):
        ctx.js(f'tl.to("#{eid}-card", {{ yPercent: -100, duration: 0.25, ease: {IN} }}, {t(at + dur - 0.25)});')
        ctx.js(f'tl.set("#{eid}-card", {{ opacity: 0 }}, {t(at + dur)});')  # gone: off the top, hidden too
    else:  # cut straight to the phone-frame effect that starts at this card's out
        ctx.js(f'tl.set("#{eid}-card", {{ opacity: 0 }}, {t(ctx.out)});')
    return [("front", html)]


_ICON = {
    "heart": '<path d="M32 54s-22-13-22-29c0-7 5-12 12-12 4 0 8 2 10 6 2-4 6-6 10-6 7 0 12 5 12 12 0 16-22 29-22 29z" fill="none" stroke="#fff" stroke-width="4.5" stroke-linejoin="round"/>',
    "comment": '<path d="M32 10c12 0 22 9 22 20s-10 20-22 20c-3 0-6-.5-9-1.5L11 52l3-10c-3-3.5-4-7.5-4-12 0-11 10-20 22-20z" fill="none" stroke="#fff" stroke-width="4.5" stroke-linejoin="round"/>',
    "repost": '<path d="M14 26v-4a6 6 0 016-6h28l-6-6M50 38v4a6 6 0 01-6 6H16l6 6" fill="none" stroke="#fff" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>',
    "send": '<path d="M54 10L10 28l18 7 7 18z M28 35l26-25" fill="none" stroke="#fff" stroke-width="4.5" stroke-linejoin="round"/>',
    "back": '<path d="M38 12L18 32l20 20" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>',
    "camera": '<rect x="10" y="18" width="44" height="32" rx="7" fill="none" stroke="#fff" stroke-width="4.5"/><circle cx="32" cy="34" r="9" fill="none" stroke="#fff" stroke-width="4.5"/>',
}


def _svg(name):
    return f'<svg viewBox="0 0 64 64">{_ICON[name]}</svg>'


def _feed(ctx, e):
    """The reference's reel feed (measured 2026-10-19): a vertical whip blur from the take into a full-frame Reels
    screen, a few reels flicked through with motion blur between them, then a whip back. Only Sid's own published
    covers, handle and real captions; the rail shows counts only when real ones are given (never invented)."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    reels = [c if isinstance(c, dict) else {"src": c} for c in e["covers"]]
    handle = esc(e.get("handle", "creator"))
    init = esc(str(e.get("initial", "S"))[:1])
    cards = ""
    for r in reels:
        cap = f'<div class="cap">{esc(r["caption"])}</div>' if r.get("caption") else ""
        cards += (f'<div class="reel"><img src="{_media(ctx, r["src"])}" alt="" /><div class="tshade"></div><div class="rshade"></div>'
                  f'<div class="who"><i>{init}</i>{handle}<b>Follow</b></div>{cap}'
                  f'<div class="aud">&#9835; {esc(r.get("audio", handle + " · Original audio"))}</div></div>')
    counts = reels[0]
    rail = "".join(f'<span>{_svg(k)}{esc(str(counts[c])) if counts.get(c) is not None else ""}</span>'
                   for k, c in (("heart", "likes"), ("comment", "comments"), ("repost", "reposts"), ("send", "shares")))
    top = (f'<div class="top"><span style="position:absolute;left:30px">{_svg("back")}</span><b>{esc(e.get("top", "Reels"))}</b>'
           f'<span style="position:absolute;right:94px">{_svg("camera")}</span></div>')
    html = (f'<div id="{eid}"><div class="th-rf" id="{eid}-rf" data-covers-frame><div class="col" id="{eid}-col">{cards}</div>'
            f'<div class="rail">{rail}</div>{top}</div></div>')
    wraps = f"#{ctx.sid}-base" + (f", #{ctx.sid}-cut" if ctx.scene.get("cutout") else "")
    whip = 0.24
    leave = max(at + whip + 0.3 * len(reels), out - 0.3)
    ctx.hide(f"#{eid}-rf")
    # whip in: the take smears upward as the feed rises from below, blurred
    ctx.js(f'tl.to("{wraps}", {{ y: -500, filter: "blur(16px)", duration: {whip}, ease: "power2.in" }}, {t(at)});')
    ctx.js(f'tl.fromTo("#{eid}-rf", {{ opacity: 1, y: 1920, filter: "blur(22px)" }}, {{ opacity: 1, y: 0, filter: "blur(0px)", duration: {whip + 0.08}, ease: "power3.out", immediateRender: false }}, {t(at + 0.06)});')
    # reset the take only once the feed covers the whole frame (at + whip + 0.1 left a strip of it snapping at the top)
    ctx.js(f'tl.set("{wraps}", {{ y: 0, filter: "blur(0px)" }}, {t(at + 0.06 + whip + 0.08 + 0.05)});')
    # the feed is a whole phone screen with its own handle and caption lines: Sid's captions step out while it is up
    # (they sat on the reel's "Follow" line, effects eval 2026-10-19)
    ctx.js(f'tl.to("#capwrap", {{ opacity: 0, duration: 0.15, ease: {IN} }}, {t(at)});')
    hold = (leave - at - whip) / max(1, len(reels))
    for k in range(1, len(reels)):  # flick: each reel snaps up with a smear
        when = at + whip + k * hold - 0.12
        ctx.js(f'tl.to("#{eid}-col", {{ y: {-k * 1920}, duration: 0.2, ease: "power3.inOut" }}, {t(when)});')
        ctx.js(f'tl.fromTo("#{eid}-col", {{ filter: "blur(0px)" }}, {{ filter: "blur(18px)", duration: 0.1, ease: "none", yoyo: true, repeat: 1, immediateRender: false }}, {t(when)});')
    # whip back: the feed leaves upward, smeared, and the take comes up from below
    ctx.js(f'tl.to("#{eid}-rf", {{ y: -1920, filter: "blur(22px)", duration: {whip}, ease: "power2.in" }}, {t(leave)});')
    ctx.js(f'tl.fromTo("{wraps}", {{ y: 500, filter: "blur(16px)" }}, {{ y: 0, filter: "blur(0px)", duration: {whip + 0.08}, ease: "power3.out", immediateRender: false }}, {t(leave + 0.06)});')
    ctx.js(f'tl.to("#capwrap", {{ opacity: 1, duration: 0.2, ease: "sine.inOut" }}, {t(leave + whip + 0.1)});')
    ctx.place({"effect": ctx.i, "kind": "reel-feed", "reels": len(reels), "leave": round(leave, 2)})
    return [("front", html)]


def lint(e, i):
    k, errs = e["kind"], []
    if e.get("label"):
        errs.append(f"effect {i} ({k}) takes no label line; its card fills the headroom")
    covers = e.get("covers") or []
    for c in covers:
        src = _src(c) if isinstance(c, (str, dict)) and (isinstance(c, str) or "src" in c) else ""
        if not str(src).lower().endswith(IMG):
            errs.append(f"effect {i} ({k}) cover {c!r} is not an image path (png, jpg, webp)")
    if k == "video-card":
        if not e.get("title"):
            errs.append(f"effect {i} video card needs a title")
        elif len(e["title"]) > 24:
            errs.append(f"effect {i} video card title is {len(e['title'])} characters; 24 at most (one line in the band)")
        chs = e.get("chapters") or ([{"src": e["src"]}] if e.get("src") else [])
        if not 1 <= len(chs) <= 4:
            errs.append(f"effect {i} video card needs a src or 1 to 4 chapters")
        if any(j and "at" not in c for j, c in enumerate(chs)) or any(len(str(c.get("name", ""))) > 28 for c in chs):
            errs.append(f"effect {i} video card chapters after the first need an 'at'; names 28 characters max")
        if len(str(e.get("kicker", ""))) > 28:
            errs.append(f"effect {i} video card kicker is 28 characters max")
    if k == "grid":
        n = len(e.get("reels") or covers)
        if not 3 <= n <= 14:
            errs.append(f"effect {i} grid takes 3 to 14 reels or covers (they repeat to fill the grid)")
        if not 2 <= int(e.get("cols", 4)) <= 5 or not 1 <= int(e.get("rows", 2)) <= 3:
            errs.append(f"effect {i} grid is 2 to 5 columns and 1 to 3 rows")
        if e.get("count"):
            errs.append(f"effect {i} grid has no count chip any more (the reference has none); drop 'count'")
    if k == "reel-feed":
        if not 2 <= len(covers) <= 5:
            errs.append(f"effect {i} reel feed takes 2 to 5 reels")
        if "out" in e and float(e["out"]) - float(e["at"]) < 1.2:
            errs.append(f"effect {i} reel feed needs 1.2 s or more (whip in, flick, whip back)")
    if k == "phone-frame":
        if not 0.5 <= float(e.get("scale", 0.6)) <= 0.75:
            errs.append(f"effect {i} phone frame scale must be 0.5 to 0.75")
        if not float(e.get("scale", 0.6)) <= float(e.get("start_scale", 1.0)) <= 1.0:
            errs.append(f"effect {i} phone frame start_scale runs from scale to 1.0 (below 1 = cut straight into the phone)")
        if e.get("bg", "ink") not in ("ink", "paper", "accent"):
            errs.append(f"effect {i} phone frame bg is ink, paper or accent")
        if "out" in e and float(e["out"]) - float(e["at"]) < 1.4:
            errs.append(f"effect {i} phone frame needs 1.4 s or more (shrink, hold, grow back)")
    if k == "title-card":
        w = str(e.get("text", "")).split()
        if not 1 <= len(w) <= 2 or any(len(x) > 12 for x in w):
            errs.append(f"effect {i} title card takes one or two words (two lines) of 1 to 12 characters")
        if float(e.get("dur", 1.5)) > 1.8:
            errs.append(f"effect {i} title card covers the face; 1.8 s at most")
        if "out" in e and float(e["out"]) - float(e["at"]) < 0.8:
            errs.append(f"effect {i} title card needs 0.8 s or more to type its word")
    return errs
