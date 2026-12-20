"""Head geometry shared by the effects that re-stage the presenter or fill the room behind him (depth.py, walls.py).

Coordinates are the take's own 1080 x 1920 frame. The take and its cut-out scale about the wraps' origin
(50% 40% = 540, 768), so a point (x, y) of the take lands at (540 + (x - 540) * s + tx, 768 + (y - 768) * s + ty).
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from statistics import median

OX, OY = 540, 768  # the .wrap transform origin


def face_in(ctx, lo=None, hi=None):
    """The face box [x, y, w, h] while this line plays: the median of head_track.py frames in the window, or one
    built from the static head summary (head top, chin, centre)."""
    lo = ctx.at if lo is None else lo
    hi = ctx.out if hi is None else hi
    track, s = ctx.build.cfg.get("_head_frames") or [], ctx.scene
    fs = [f["face"] for f in track if f["face"] and lo <= f["t"] + s["start"] < hi]
    if fs:
        return [median(f[k] for f in fs) for k in range(4)]
    h = s.get("head", {})
    top, chin = float(h.get("top", 505)), float(h.get("chin", 1511))
    side = (chin - top) * 0.69
    return [float(h.get("center_x", 540)) - side / 2, chin - side, side, side]


def to_screen(x, y, s=1.0, tx=0.0, ty=0.0):
    return OX + (x - OX) * s + tx, OY + (y - OY) * s + ty


def punch_before(ctx):
    """The punch-in scale already holding when this effect starts (kept while the take is re-staged, restored after)."""
    punch = 1.0
    for p in ctx.scene.get("_punches", ctx.scene.get("punches", [])):  # manual + auto, computed by the builder
        if float(p["at"]) <= ctx.at:
            punch = float(p["scale"])
    return punch


# The reference creator is shot as a mid-shot (head top near y 770, the face in the middle third); our takes are tight
# close-ups (head top near 416). For his two-column layouts (the list panel down the right third, a big video card over
# the head) the take eases back to a mid-shot: scaled about the wraps' origin and dropped so its bottom edge stays on
# the frame's bottom, nudged left clear of the panel. The builder's blurred backdrop fills the edges it uncovers.
MID_S = 0.8


def mid_shot(s=MID_S, tx=0.0):
    """(scale, tx, ty) of the mid-shot: ty keeps the take's bottom edge at y 1920."""
    return s, tx, (1920 - OY) * (1 - s)


def reframe(ctx, at, out, s=MID_S, tx=0.0, dur=0.6):
    """Ease the take (and its cut-out) back to the mid-shot at `at`, and to its punch scale at `out` (unless the line
    runs to the end of the scene)."""
    s, tx, ty = mid_shot(s, tx)
    w = wraps(ctx)
    ctx.js(f'tl.set("{w}", {{ attr: {{ class: "wrap th-mid" }} }}, {at:.3f});')
    ctx.js(f'tl.to("{w}", {{ scale: {s}, x: {tx:.0f}, y: {ty:.1f}, "--fe": "150px", duration: {dur}, ease: "sine.inOut" }}, {at:.3f});')
    if out < ctx.end - 0.01:
        back = max(at + dur, out - dur)
        ctx.js(f'tl.to("{w}", {{ scale: {punch_before(ctx)}, x: 0, y: 0, "--fe": "0px", duration: {dur}, ease: "sine.inOut" }}, {back:.3f});')
        ctx.js(f'tl.set("{w}", {{ attr: {{ class: "wrap" }} }}, {back + dur:.3f});')


def wraps(ctx):
    """The take and its cut-out (when the scene has one): moved together so the silhouette stays on the take."""
    return f"#{ctx.sid}-base" + (f", #{ctx.sid}-cut" if ctx.scene.get("cutout") else "")


def head_oval(face, head_top, keep=0.96):
    """An ellipse inside the head, from just under the hairline to the chin (take pixels): where the matte drops
    skin (window light on a forehead or cheek, 2026-10-18 and 2026-10-19 previews) a fill must not show through.
    An ellipse narrows at its top, so it stays inside the hair."""
    x, y, w, h = face
    y0, y1 = head_top + 0.12 * (y + h - head_top), y + h * 0.95
    return x + w / 2, (y0 + y1) / 2, w * keep / 2, (y1 - y0) / 2


def face_hole(face, head_top, s=1.0, tx=0.0, ty=0.0, line=None, feather=160):
    """A CSS mask that keeps a fill everywhere except head_oval, placed where the re-staged head lands. The
    presenter cut-out covers the head anyway; through the hole the take's own face shows wherever the matte fails.
    With `line` (screen y) the fill also fades out above it, so below the shoulders the take itself shows: the
    matte drops hands and shirt edges as well as skin (green-screen, sampler N003 "masking not done properly")."""
    cx, cy, rx, ry = head_oval(face, head_top)
    cx, cy = to_screen(cx, cy, s, tx, ty)
    g = f"radial-gradient(ellipse {rx * s:.0f}px {ry * s:.0f}px at {cx:.0f}px {cy:.0f}px, transparent 96%, #000 100%)"
    if line is None:
        return f"-webkit-mask-image:{g};mask-image:{g};"
    fade = f"linear-gradient(180deg, #000 {line - feather:.0f}px, transparent {line:.0f}px)"
    return (f"-webkit-mask-image:{g},{fade};-webkit-mask-composite:source-in;"
            f"mask-image:{g},{fade};mask-composite:intersect;")


def fill_mask(face, head_top, line=None, feather=160):
    """face_hole plus an optional soft bottom edge: the fill fades out over `feather` px above `line` (y), so only the
    room above the shoulders changes (couch wall, ui world)."""
    cx, cy, rx, ry = head_oval(face, head_top)
    hole = f"radial-gradient(ellipse {rx:.0f}px {ry:.0f}px at {cx:.0f}px {cy:.0f}px, transparent 96%, #000 100%)"
    if line is None:
        return f"-webkit-mask-image:{hole};mask-image:{hole};"
    fade = f"linear-gradient(180deg, #000 {line - feather:.0f}px, transparent {line:.0f}px)"
    return (f"-webkit-mask-image:{hole},{fade};-webkit-mask-composite:source-in;"
            f"mask-image:{hole},{fade};mask-composite:intersect;")


CHOKE_SVG = ('<svg width="0" height="0" style="position:absolute"><filter id="th-choke" x="0" y="0" width="100%" height="100%">'
             '<feMorphology in="SourceAlpha" operator="erode" radius="2" result="a"/>'
             '<feComposite in="SourceGraphic" in2="a" operator="in"/></filter></svg>')


def choke(ctx, on, off):
    """A 2 px choke of the cut-out's alpha from `on` to `off`, for dark fills: a light wall behind Sid leaves a pale
    fringe on his hair that reads as a halo on a dark room (green-screen, dark app skins). Returns the filter's SVG,
    which must sit somewhere in the effect's HTML."""
    cut = f"#{ctx.sid}-cut"
    ctx.js(f'tl.set("{cut}", {{ filter: "url(#th-choke)" }}, {on:.2f}); tl.set("{cut}", {{ filter: "none" }}, {off:.2f});')
    return CHOKE_SVG


def side_strips(eid, s, background, tx=0.0):
    """Two full-height strips of `background` beside a take scaled by s: the shoulder fade of a fill (which lets the
    take's own hands and shirt show where the matte drops them) is only wanted over the take, not beside it, where it
    would show the blurred backdrop as grey bands (shell preview, 2026-10-19)."""
    left = OX - OX * s + tx
    right = OX + (1080 - OX) * s + tx
    soft = "linear-gradient(90deg, #000 calc(100% - 24px), transparent)"
    return (f'<div id="{eid}-sl" style="position:absolute;left:0;top:0;width:{left + 24:.0f}px;height:1920px;background:{background};'
            f'-webkit-mask-image:{soft};mask-image:{soft}"></div>'
            f'<div id="{eid}-sr" style="position:absolute;left:{right - 24:.0f}px;top:0;width:{1080 - right + 24:.0f}px;height:1920px;'
            f'background:{background};-webkit-mask-image:{soft.replace("90deg", "270deg")};mask-image:{soft.replace("90deg", "270deg")}"></div>')


CHEST_FLOOR = 1494  # the small caption pill's top at its usual spot (bottom 1580, 70 px tall, 16 px air)
CHEST_FLOOR_LOW = 1604  # the pill's top at its lowest (bottom 1690): chest UI may ask the captions to step down


def chest_y(ctx, h, gap=34):
    """Where an element h px tall sits across the chest, under the chin and above the caption band, or None when it
    does not fit. The reference creator puts his app UI (timeline, edit-mode tray, swatch strip, storyboard deck) over
    his chest, full width, not in a strip above his hair (fidelity gallery, 2026-10-19)."""
    track, s = ctx.build.cfg.get("_head_frames") or [], ctx.scene
    chins = [f["face"][1] + f["face"][3] for f in track if f["face"] and ctx.at <= f["t"] + s["start"] < ctx.out]
    chin = max(chins) if chins else float(s.get("head", {}).get("chin", 1511))
    top = chin + gap
    if top + h <= CHEST_FLOOR:
        return int(top + (CHEST_FLOOR - top - h) * 0.3)
    if top + h <= CHEST_FLOOR_LOW:  # fits once the captions step down to their lowest for this line
        ctx.build.cap_low.append((ctx.at, ctx.out))
        return int(top)
    return None
