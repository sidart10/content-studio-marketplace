"""Compare and colour effects: wipe-compare (a before/after divider sweeps across the frame over a flattened copy
of the take), swatch (an eyedropper samples colours into a strip with hex codes), logo-strike (real app logos pop
in, a red bar strikes them, they tumble away: the logo version of `strike`)."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from tools.shared.workspace_layout import resolve_layout

import base64
import re
from functools import lru_cache
from pathlib import Path

from ._common import IN, OUT, esc, js_json, n, t  # noqa: F401
from ._head import chest_y

KINDS = ("wipe-compare", "swatch", "logo-strike")

def _logos() -> Path:
    return resolve_layout().banks_dir / "third-party-logos"


def __getattr__(name: str):
    if name == "LOGOS":
        return _logos()
    raise AttributeError(name)
HEX = re.compile(r"^#?[0-9A-Fa-f]{6}$")
FLAT = "saturate(0.3) contrast(0.72) brightness(1.08)"  # the "before" look: washed out, low contrast

CSS = """
.th-wipe-before { position: absolute; inset: 0; }
.th-wipe-line { position: absolute; left: 0; top: 0; width: 0; height: 1920px; }
.th-wipe-line .ln { position: absolute; left: -2px; top: 0; width: 4px; height: 1920px; background: #fff; box-shadow: 0 0 14px rgba(25,23,20,.35); }
.th-wipe-line .knob { position: absolute; left: -38px; width: 76px; height: 76px; box-sizing: border-box; border: 4px solid #fff; border-radius: 50%; background: var(--ink); color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 30px; letter-spacing: 0.04em; box-shadow: 0 12px 28px rgba(25,23,20,.3); }
.th-wipe-line .pill { position: absolute; padding: 10px 22px 12px; border-radius: 999px; background: rgba(250,250,248,.95); color: var(--ink); font-weight: 700; font-size: 30px; letter-spacing: 0.12em; white-space: nowrap; box-shadow: 0 10px 24px rgba(25,23,20,.18); }
.th-logo-word { position: absolute; left: 0; right: 0; margin: 0 auto; width: fit-content; padding: 8px 34px 16px; border-radius: 28px; background: rgba(25,23,20,.78); text-align: center; font-family: var(--voice2); font-style: italic; font-weight: 500; font-size: 96px; line-height: 1; color: var(--paper); }
.th-swatch { position: absolute; display: flex; gap: 18px; box-sizing: border-box; padding: 22px 26px 20px; border-radius: 26px; background: #fff; box-shadow: 0 18px 40px rgba(25,23,20,.16); }
.th-swatch .slot { width: 150px; text-align: left; }
.th-swatch .sw-chip { position: relative; height: 60px; box-sizing: border-box; border: 3px dashed #d8d3cb; border-radius: 14px; }
.th-swatch .fill { position: absolute; inset: -3px; border-radius: 14px; box-shadow: inset 0 0 0 2px rgba(25,23,20,.08); transform-origin: 50% 0; }
.th-swatch .hex { margin-top: 10px; font-weight: 700; font-size: 30px; letter-spacing: -0.01em; line-height: 34px; color: var(--ink); font-variant-numeric: tabular-nums; }
.th-swatch .nm { margin-top: 2px; font-weight: 500; font-size: 20px; letter-spacing: 0.08em; line-height: 24px; color: var(--graphite); text-transform: uppercase; white-space: nowrap; overflow: hidden; }
.th-swatch-drop { position: absolute; width: 42px; height: 112px; }
.th-swatch-drop svg { display: block; transform-origin: 21px 108px; transform: rotate(32deg); filter: drop-shadow(0 6px 10px rgba(25,23,20,.25)); }
.th-logos { position: absolute; left: 0; width: 1080px; display: flex; justify-content: center; }
.th-logos .lg { display: flex; flex-direction: column; align-items: center; }
.th-logos .lg img { display: block; filter: drop-shadow(0 14px 24px rgba(25,23,20,.18)); }
.th-logos .lg span { margin-top: 2px; padding: 1px 14px 3px; border-radius: 999px; background: rgba(250,250,248,.94); font-weight: 600; font-size: 30px; letter-spacing: -0.01em; color: var(--ink); white-space: nowrap; }
.th-logo-grp { position: absolute; inset: 0; }
.th-logo-bar { position: absolute; height: 18px; border-radius: 9px; background: #ff4b3a; transform-origin: 0 50%; box-shadow: 0 6px 14px rgba(255,75,58,.3); }
"""

EXAMPLE = {
    "wipe-compare": {"kind": "wipe-compare"},
    "swatch": {"kind": "swatch", "swatches": [{"hex": "#F4F1EA", "name": "wall"}, {"hex": "#8C6F58", "name": "shirt"},
                                              {"hex": "#1E1A17", "name": "hair"}, {"hex": "#5B8CFF", "name": "accent"}]},
    "logo-strike": {"kind": "logo-strike", "logos": [{"slug": "capcut"}, {"slug": "figma"}]},
}

# the eyedropper, drawn upright in 24 x 64 and tilted by CSS so its tip points down-left at the chip
DROPPER = ('<svg width="42" height="112" viewBox="0 0 24 64"><rect x="6" y="0" width="12" height="19" rx="6" fill="#191714"/>'
           '<rect x="3" y="17" width="18" height="6" rx="2" fill="#191714"/>'
           '<rect x="8.2" y="23" width="7.6" height="30" rx="1.5" fill="#fff" stroke="#191714" stroke-width="2.4"/>'
           '<rect id="{ink}" x="10.4" y="36" width="3.2" height="16" fill="#d8d3cb"/>'
           '<path d="M8.6 52.5 L15.4 52.5 L12 62 Z" fill="#191714"/></svg>')


@lru_cache(maxsize=None)
def brands():
    out = {}
    tsv = _logos() / "brands.tsv"
    if tsv.exists():
        for ln in tsv.read_text().splitlines():
            if ln.strip() and not ln.startswith("#"):
                p = ln.split("\t")
                out[p[0]] = p[1] if len(p) > 1 else p[0]
    return out


@lru_cache(maxsize=None)
def tile_uri(slug):
    # embedded, so the build needs no copied logo files (the kit's tile: 1024 px app-icon style, transparent corners)
    return "data:image/png;base64," + base64.b64encode((_logos() / slug / f"{slug}-tile.png").read_bytes()).decode()


def chin_in(ctx, lo, hi):
    """The lowest the chin gets while this line plays (head_track.py frames), or the static summary."""
    track, s = ctx.build.cfg.get("_head_frames") or [], ctx.scene
    chins = [f["face"][1] + f["face"][3] for f in track if f["face"] and lo <= f["t"] + s["start"] < hi]
    return max(chins) if chins else int(s.get("head", {}).get("chin", 1511))


def render(ctx, e):
    return {"wipe-compare": wipe, "swatch": swatch, "logo-strike": logo_strike}[e["kind"]](ctx, e)


def wipe(ctx, e):
    """The "before" side is a full-frame pane in the FRONT layer whose backdrop-filter flattens everything under it
    (the take, the cut-out, any behind effect), clipped to the left of the divider by an inset clip-path that tweens
    in step with the divider's x. A second copy of the take is not possible here: HyperFrames rejects a <video> with
    its own data-start inside the timed front layer (video_nested_in_timed_element), and the backdrop is the same
    pixels, so it cannot drift out of sync and follows punch-ins for free."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    filt = esc(e.get("filter", FLAT))
    # the handle and its pills ride in the headroom; with no headroom they sit over the hair, below any label
    hy = int(e.get("y", max(ctx.safe_top + 40 + (64 if ctx.label else 0), min(ctx.band - 70, 470))))
    b_txt, a_txt = str(e.get("before", "BEFORE")).upper(), str(e.get("after", "AFTER")).upper()
    html = (f'<div id="{eid}">{ctx.label}'
            f'<div class="th-wipe-before" id="{eid}-bw" style="clip-path:inset(0px 1080px 0px 0px);backdrop-filter:{filt};-webkit-backdrop-filter:{filt}"></div>'
            f'<div class="th-wipe-line" id="{eid}-ln"><div class="ln"></div>'
            f'<div class="pill" id="{eid}-pb" style="top:{hy - 27}px;right:50px">{esc(b_txt)}</div>'
            f'<div class="knob" style="top:{hy - 38}px">&lsaquo;&rsaquo;</div>'
            f'<div class="pill" id="{eid}-pa" style="top:{hy - 27}px;left:50px">{esc(a_txt)}</div></div></div>')
    stops = [float(x) for x in e.get("stops", [0.68, 0.32, 0.5])]
    step = float(e.get("step", min(0.9, max(0.5, (out - at - 0.6) / max(1, len(stops))))))
    ctx.hide(f"#{eid}-ln")
    ctx.js(f'tl.set("#{eid}-ln", {{ opacity: 1 }}, {t(at)});')
    ctx.hide(f"#{eid}-pb, #{eid}-pa")
    ctx.js(f'tl.to("#{eid}-pb, #{eid}-pa", {{ opacity: 1, duration: 0.2, ease: {OUT} }}, {t(at + 0.25)});')
    x_prev, t_k = 0.0, at
    for k, f in enumerate(stops):
        x = round(1080 * f)
        # the divider is already in view, so every sweep eases in and out: a power3.out from rest leapt 86 px in its
        # first frame (effects eval 2026-10-19, a jolt at full speed)
        dur = min(0.8 if k == 0 else 0.6, step)  # never overlap the next sweep's fromTo (it would snap back)
        ctx.js(f'tl.fromTo("#{eid}-bw", {{ clipPath: "inset(0px {1080 - x_prev:.0f}px 0px 0px)" }}, {{ clipPath: "inset(0px {1080 - x}px 0px 0px)", duration: {dur}, ease: "power2.inOut", immediateRender: false }}, {t(t_k)}); '
               f'tl.fromTo("#{eid}-ln", {{ x: {x_prev:.0f} }}, {{ x: {x}, duration: {dur}, ease: "power2.inOut", immediateRender: false }}, {t(t_k)});')
        x_prev, t_k = x, t_k + step
    last = t_k - step + 0.6
    if out - last > 3.0:  # no static holds over 3 s: the divider drifts a little while the line plays on
        x2 = round(x_prev + (40 if x_prev < 540 else -40))
        ctx.js(f'tl.fromTo("#{eid}-bw", {{ clipPath: "inset(0px {1080 - x_prev:.0f}px 0px 0px)" }}, {{ clipPath: "inset(0px {1080 - x2}px 0px 0px)", duration: {t(out - last - 0.8)}, ease: "none", immediateRender: false }}, {t(last + 0.3)}); '
               f'tl.fromTo("#{eid}-ln", {{ x: {x_prev:.0f} }}, {{ x: {x2}, duration: {t(out - last - 0.8)}, ease: "none", immediateRender: false }}, {t(last + 0.3)});')
        x_prev = x2
    if not ctx.holds_to_end():  # the divider leaves to the left edge before the builder's exit fades the rest
        ctx.js(f'tl.to("#{eid}-pb, #{eid}-pa", {{ opacity: 0, duration: 0.15, ease: {IN} }}, {t(out - 0.5)}); '
               f'tl.fromTo("#{eid}-bw", {{ clipPath: "inset(0px {1080 - x_prev:.0f}px 0px 0px)" }}, {{ clipPath: "inset(0px 1080px 0px 0px)", duration: 0.3, ease: {IN}, immediateRender: false }}, {t(out - 0.5)}); '
               f'tl.fromTo("#{eid}-ln", {{ x: {x_prev:.0f} }}, {{ x: 0, duration: 0.3, ease: {IN}, immediateRender: false }}, {t(out - 0.5)});')
    ctx.place({"effect": ctx.i, "kind": "wipe-compare", "head_top": ctx.top, "handle_y": hy})
    return [("front", html)]


def swatch(ctx, e):
    eid, at = ctx.eid, ctx.at
    sw = e["swatches"]
    h, slot, gap = 172, 150, 18
    w = len(sw) * slot + (len(sw) - 1) * gap + 52
    top_y = max(ctx.safe_top + 76 + (60 if ctx.label else 0), ctx.band - h)  # 76: room for the dropper above the strip
    placed = "headroom" if top_y == ctx.band - h else "over hair"
    cy = top_y
    if e.get("place", "auto") in ("auto", "lower"):  # across the chest like the reference's swatch strip, when it fits
        low = chest_y(ctx, h + 76, gap=20)  # 76: the dropper above the strip
        if low is not None:
            cy, placed = low + 76, "chest"
        elif e.get("place") == "lower":
            placed += " (no room under the chin)"
    cy = int(e.get("y", cy))
    x0 = 540 - w / 2
    slots = ""
    for j, c in enumerate(sw):
        hx = "#" + c["hex"].lstrip("#").upper()
        slots += (f'<div class="slot"><div class="sw-chip"><div class="fill" id="{eid}c{j}" style="background:{hx}"></div></div>'
                  f'<div class="hex" id="{eid}h{j}">{hx}</div><div class="nm" id="{eid}n{j}">{esc(c.get("name", ""))}</div></div>')
    sx0 = x0 + 26 + slot / 2  # the first chip's centre
    tip_y = cy + 22 + 4
    html = (f'<div id="{eid}">{ctx.label}<div class="th-swatch" id="{eid}-card" style="left:{x0:.0f}px;top:{cy}px">{slots}</div>'
            f'<div class="th-swatch-drop" id="{eid}-dr" style="left:{sx0 - 21:.0f}px;top:{tip_y - 108}px">{DROPPER.format(ink=f"{eid}-ink")}</div></div>')
    ctx.enter(f"#{eid}-card", at, "y: 30", 0.35)
    ctx.enter(f"#{eid}-dr", at + 0.15, "y: -40", 0.3)
    t0 = at + 0.45
    for j, c in enumerate(sw):
        hx = "#" + c["hex"].lstrip("#").upper()
        tj = float(c.get("at", t0 + j * 0.32))
        if j:
            ctx.js(f'tl.to("#{eid}-dr", {{ x: {j * (slot + gap)}, duration: 0.18, ease: "power3.out" }}, {t(tj - 0.18)});')
        ctx.js(f'tl.to("#{eid}-dr", {{ y: 10, duration: 0.07, ease: "power3.out" }}, {t(tj)}); '
               f'tl.to("#{eid}-dr", {{ y: 0, duration: 0.1, ease: "power3.out" }}, {t(tj + 0.07)}); '
               f'tl.set("#{eid}-ink", {{ attr: {{ fill: {js_json(hx)} }} }}, {t(tj)});')
        ctx.hide(f"#{eid}c{j}")
        ctx.js(f'tl.fromTo("#{eid}c{j}", {{ opacity: 1, scaleY: 0 }}, {{ opacity: 1, scaleY: 1, duration: 0.22, ease: "power3.out", immediateRender: false }}, {t(tj + 0.05)});')
        ctx.enter(f"#{eid}h{j}, #{eid}n{j}", tj + 0.1, "y: 10", 0.22)
    done = float(sw[-1].get("at", t0 + (len(sw) - 1) * 0.32))
    ctx.js(f'tl.to("#{eid}-dr", {{ y: -40, opacity: 0, duration: 0.25, ease: {IN} }}, {t(done + 0.55)});')
    # the reference re-grades the whole frame once the palette is built (cool, then back): the sample becomes the look
    if e.get("regrade", True):
        w8 = f"#{ctx.sid}-base" + (f", #{ctx.sid}-cut" if ctx.scene.get("cutout") else "")
        look = e.get("look", "saturate(0.9) hue-rotate(-10deg) brightness(1.04) contrast(1.05)")
        back = max(done + 0.6, ctx.out - 0.7)
        # from a matching list: GSAP blending "none" into a filter list flashed the frame grey (2026-10-19 preview)
        ctx.js(f'tl.fromTo("{w8}", {{ filter: "saturate(1) hue-rotate(0deg) brightness(1) contrast(1)" }}, {{ filter: {js_json(look)}, duration: 0.5, ease: "sine.inOut", immediateRender: false }}, {t(done + 0.15)});')
        ctx.js(f'tl.to("{w8}", {{ filter: "saturate(1) hue-rotate(0deg) brightness(1) contrast(1)", duration: 0.6, ease: "sine.inOut" }}, {t(back)});')
    ctx.place({"effect": ctx.i, "kind": "swatch", "head_top": ctx.top, "placed": placed, "y": cy})
    return [("front", html)]


def logo_strike(ctx, e):
    eid, at, out = ctx.eid, ctx.at, ctx.out
    logos = e["logos"]
    room = ctx.band - ctx.safe_top - (60 if ctx.label else 0)
    size = int(e.get("size", 200 if room >= 250 else 176 if room >= 220 else 140))  # the tile PNG has about 7% transparent margin
    names = e.get("names", True)
    lh = size + (40 if names else 0)
    gap = 44
    ly = int(e.get("y", max(ctx.safe_top + (60 if ctx.label else 0), ctx.band - lh)))
    tiles = ""
    for j, lg in enumerate(logos):
        if lg.get("src"):  # a build-relative file instead of a kit slug
            ctx.build.media.append(lg["src"])
            src = esc(lg["src"])
        else:
            src = tile_uri(lg["slug"])
        nm = lg.get("name", brands().get(lg.get("slug", ""), ""))
        fs = int(min(30, (size + gap - 36) / (0.56 * max(1, len(nm))))) if nm else 30  # long names shrink to the slot
        cap = f'<span style="font-size:{fs}px">{esc(nm)}</span>' if names and nm else ""
        tiles += (f'<div class="lg" id="{eid}g{j}" style="width:{size + gap}px"><img src="{src}" alt="" '
                  f'style="width:{size}px;height:{size}px" />{cap}</div>')
    gw = len(logos) * (size + gap)
    bar_w = gw - gap + 40
    html = (f'<div id="{eid}">{ctx.label}<div class="th-logo-grp" id="{eid}-grp"><div class="th-logos" id="{eid}-row" style="top:{ly}px">{tiles}</div>'
            f'<div class="th-logo-bar" id="{eid}-bar" style="left:{540 - bar_w / 2:.0f}px;width:{bar_w:.0f}px;top:{ly + size / 2 - 9:.0f}px"></div></div></div>')
    for j, lg in enumerate(logos):
        ctx.enter(f"#{eid}g{j}", float(lg.get("at", at + j * 0.12)), "scale: 0.6, y: 30", 0.35)
    sa = float(e.get("strike_at", at + 0.35 + len(logos) * 0.12))
    ctx.hide(f"#{eid}-bar")
    ctx.js(f'tl.fromTo("#{eid}-bar", {{ opacity: 1, scaleX: 0 }}, {{ opacity: 1, scaleX: 1, duration: 0.22, ease: "power3.out", immediateRender: false }}, {t(sa)});')
    # the struck logos hold while the line plays and tumble away as its exit (a hold over 2.5 s drifts slowly)
    # the reference strikes and the icons tumble off at once, then a second-voice word takes their place
    da = float(e.get("drop_at", min(out - 0.55, sa + 0.5) if e.get("word") else out - 0.55))
    if da - sa > 2.8:
        ctx.js(f'tl.to("#{eid}-grp", {{ scale: 1.04, transformOrigin: "540px {ly + size / 2:.0f}px", duration: {t(da - sa - 0.5)}, ease: "none" }}, {t(sa + 0.4)});')
    if da > sa + 0.25:  # tumble up and out of the frame, away from the face, spinning outward from the centre
        for j in range(len(logos)):
            side = (j - (len(logos) - 1) / 2) or (0.6 if j % 2 == 0 else -0.6)
            ctx.js(f'tl.to("#{eid}g{j}", {{ x: {side * 380:.0f}, y: {-ly - size - 80}, rotation: {side * 70:.0f}, opacity: 0, duration: 0.45, ease: "power3.in" }}, {t(da + j * 0.05)});')
        ctx.js(f'tl.to("#{eid}-bar", {{ opacity: 0, scaleX: 0.6, duration: 0.2, ease: {IN} }}, {t(da)});')
    if e.get("word") and da > sa + 0.25:
        wd = (f'<div class="th-logo-word" id="{eid}-w" style="top:{ly + size / 2 - 50:.0f}px">{esc(e["word"])}</div>')
        html = html[:-len("</div>")] + wd + "</div>"
        ctx.hide(f"#{eid}-w")
        ctx.js(f'tl.fromTo("#{eid}-w", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: "power2.out", immediateRender: false }}, {t(da + 0.2)});')
    ctx.place({"effect": ctx.i, "kind": "logo-strike", "head_top": ctx.top, "y": ly, "size": size})
    return [("front", html)]


def lint(e, i):
    k, errs = e["kind"], []
    if k == "wipe-compare":
        for f in e.get("stops", []):
            if not 0.29 <= float(f) <= 0.71:
                errs.append(f"effect {i} wipe-compare stop {f} is outside 0.29-0.71 (the pills leave the safe box)")
        for key in ("before", "after"):
            if len(str(e.get(key, ""))) > 8:
                errs.append(f"effect {i} wipe-compare {key} pill is over 8 characters")
    if k == "swatch":
        sw = e.get("swatches", [])
        if not 3 <= len(sw) <= 5:
            errs.append(f"effect {i} swatch takes 3 to 5 swatches (4-5 reads best)")
        for c in sw:
            if not HEX.match(str(c.get("hex", ""))):
                errs.append(f"effect {i} swatch hex {c.get('hex')!r} is not a 6-digit hex colour")
            if len(str(c.get("name", ""))) > 10:
                errs.append(f"effect {i} swatch name {c.get('name')!r} is over 10 characters")
        if e.get("place", "auto") not in ("auto", "top", "lower"):
            errs.append(f"effect {i} swatch place is 'auto', 'top' or 'lower'")
    if k == "logo-strike":
        lg = e.get("logos", [])
        if not 1 <= len(lg) <= 3:
            errs.append(f"effect {i} logo-strike takes 1 to 3 logos")
        for x in lg:
            slug = x.get("slug")
            if not x.get("src") and not (slug and (_logos() / str(slug) / f"{slug}-tile.png").exists()):
                errs.append(f"effect {i} logo {slug!r} is not in the logo kit (workspace/4-Resources/third-party-logos, brands.tsv)")
    return errs
