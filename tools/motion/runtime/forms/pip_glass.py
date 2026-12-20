"""iPhone-style picture-in-picture window with a Liquid Glass edge, rendered as a full-frame alpha overlay.

    page(inset="inset.mp4", inset_seconds, moves, seconds, width=1080, height=1920, win_w=400)
        -> (body, script, css, fonts, assets) for project.make(...)
    render_overlay(out_mov, inset_file, inset_in, inset_dur, moves, seconds, workdir=None) -> Path
    corner(name, win_w, win_h) -> (x, y)         "bl", "br", "tl", "tr" with iOS-like margins
    python3 -m lib.motion.forms.pip_glass self-test   (from studio-plugin/)

Why (Sid, picks 2026-10-18, on layouts-pip): "this should be with the way Apple's picture-in-picture is now ... with
the whole glass thing". What iOS PiP looks like (iOS 17-26, observed; Apple documents no PiP numbers): a small video
window resting in a screen corner with an even margin, continuous rounded corners, a soft drop shadow lifting it off
the picture, no border; under iOS 26 Liquid Glass the system chrome gets a thin specular rim (lighter on the edge that
faces the light, darker opposite) and a slight lens-like softening at the very edge. It arrives and moves between
corners on a spring (critically under-damped, small overshoot), never a linear slide.

How it is built (HyperFrames, alpha ProRes 4444): the inset clip is a <video> clip inside a rounded window that GSAP
moves; the window carries
  - corner radius 11 % of the window width (iOS reads as 10-12 % of the short side);
  - a two-layer drop shadow (wide soft 0 24 60 at .40, tight 0 6 16 at .22) - black only, no glow;
  - a 1.5 px rim cut out with a mask: a 150-degree gradient, faint cream at the top-left (.32 alpha), almost nothing on
    the long sides, a weaker return at the bottom-right (.14; at 2 px / .38 / .22 it read as a light outline, QA 2026-10-18) - the only light-coloured pixels, never a white halo outside;
  - an 8 px glass edge band with backdrop-filter blur 3 px + brightness 1.05 over the inset's own edge (lensing);
  - an inner bevel: light inset shadow at the top, dark at the bottom, 1 px dark hairline inside the rim.
The window, rim and shadow are one element, so every move keeps them together. The overlay sits on V2 in Resolve
above the full-frame shot with Normal composite (devices_layouts `ov:` layers).
Springs: closed-form damped spring (response 0.55 s, damping 0.8: about 1.5 % overshoot, settled in 0.76 s), fed to
GSAP as an ease function so every frame is a pure function of time.
Taste: muted, classy, no white halo (the rim stays inside the window edge), small, sits in a corner clear of the
Reels UI (bottom 300 px, top 220 px).
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))


import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

W, H, FPS = 1080, 1920, 30
WIN_W = 400                     # window width (37 % of the frame, iPhone PiP default size reads about a third)
RADIUS_FRAC = 0.11              # corner radius as a share of the window's short side
MARGIN_X = 44                   # side margin = the radius, so the corner arc and the margin read as one system
MARGIN_TOP = 220                # clear of the status bar / top UI
MARGIN_BOTTOM = 300             # clear of the Reels caption and buttons
RESPONSE, DAMPING = 0.55, 0.80  # spring (SwiftUI terms)


def win_size(win_w: int = WIN_W, aspect: float = 9 / 16) -> tuple[int, int]:
    return win_w, round(win_w / aspect)


def corner(name: str, win_w: int = WIN_W, win_h: int | None = None, width: int = W, height: int = H) -> tuple[int, int]:
    win_h = win_h or win_size(win_w)[1]
    x = MARGIN_X if name[1] == "l" else width - MARGIN_X - win_w
    y = MARGIN_TOP if name[0] == "t" else height - MARGIN_BOTTOM - win_h
    return x, y


def spring(t: float, response: float = RESPONSE, damping: float = DAMPING) -> float:
    """Under-damped spring from 0 to 1 at time t (seconds)."""
    w0 = 2 * math.pi / response
    wd = w0 * math.sqrt(1 - damping ** 2)
    return 1 - math.exp(-damping * w0 * t) * (math.cos(wd * t) + damping * w0 / wd * math.sin(wd * t))


def settle_time(response: float = RESPONSE, damping: float = DAMPING, eps: float = 1e-3) -> float:
    return math.log(1 / eps) / (damping * 2 * math.pi / response)


def _spring_js(response: float = RESPONSE, damping: float = DAMPING) -> str:
    d = settle_time(response, damping)
    return (f"const SPR_D = {d:.4f}; function sprRaw(t){{const w0={2 * math.pi / response:.6f}, z={damping}, "
            f"wd=w0*Math.sqrt(1-z*z); return 1-Math.exp(-z*w0*t)*(Math.cos(wd*t)+z*w0/wd*Math.sin(wd*t));}}"
            f"const SPR_END = sprRaw(SPR_D); const spr = p => p >= 1 ? 1 : sprRaw(p*SPR_D)/SPR_END;")


def page(inset: str = "inset.mp4", inset_seconds: float = 4.0, moves=(("arrive", "bl", 0.5),), seconds: float = 4.5,
         width: int = W, height: int = H, win_w: int = WIN_W):
    """moves: ("arrive", corner, at) first, then ("move", corner, at) ... ; the inset video starts at the arrival."""
    ww, wh = win_size(win_w)
    r = round(ww * RADIUS_FRAC)
    kind0, c0, t0 = moves[0]
    if kind0 != "arrive":
        raise ValueError("the first move must be the arrival")
    x0, y0 = corner(c0, ww, wh, width, height)
    dur = settle_time()
    css = f"""
#pip {{ position: absolute; left: 0; top: 0; width: {ww}px; height: {wh}px; border-radius: {r}px;
  box-shadow: 0 24px 60px rgba(0,0,0,.40), 0 6px 16px rgba(0,0,0,.22); will-change: transform, opacity; }}
#win {{ position: absolute; inset: 0; border-radius: {r}px; overflow: hidden; background: #111; }}
#win video {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
#lens {{ position: absolute; inset: 0; border-radius: {r}px; padding: 8px;
  -webkit-backdrop-filter: blur(3px) brightness(1.05); backdrop-filter: blur(3px) brightness(1.05);
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0); -webkit-mask-composite: xor;
  mask: linear-gradient(#000 0 0) content-box exclude, linear-gradient(#000 0 0); }}
#bevel {{ position: absolute; inset: 0; border-radius: {r}px;
  box-shadow: inset 0 0 0 1px rgba(0,0,0,.22), inset 0 14px 22px -16px rgba(255,250,240,.22),
              inset 0 -14px 22px -16px rgba(0,0,0,.30); }}
#rim {{ position: absolute; inset: 0; border-radius: {r}px; padding: 1.5px;
  background: linear-gradient(150deg, rgba(255,250,240,.32) 0%, rgba(255,250,240,.08) 20%, rgba(255,250,240,.02) 45%,
              rgba(255,250,240,.03) 75%, rgba(255,250,240,.14) 100%);
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0); -webkit-mask-composite: xor;
  mask: linear-gradient(#000 0 0) content-box exclude, linear-gradient(#000 0 0); }}"""
    body = (f'<div id="pip"><div id="win"><video id="inset" class="clip" src="assets/{inset}" muted playsinline '
            f'data-start="{t0:.4f}" data-duration="{min(inset_seconds, seconds - t0):.4f}" data-track-index="1"></video></div>'
            '<div id="lens"></div><div id="bevel"></div><div id="rim"></div></div>')
    js = [_spring_js(), f'gsap.set("#pip", {{x: {x0}, y: {y0 + 110}, scale: 0.9, opacity: 0, transformOrigin: "50% 50%"}});',
          f'tl.to("#pip", {{y: {y0}, scale: 1, duration: {dur:.4f}, ease: spr}}, {t0:.4f});',
          f'tl.to("#pip", {{opacity: 1, duration: 0.12, ease: "sine.out"}}, {t0:.4f});']
    for kind, c, at in moves[1:]:
        if kind != "move":
            raise ValueError(kind)
        x, y = corner(c, ww, wh, width, height)
        js.append(f'tl.to("#pip", {{x: {x}, y: {y}, duration: {dur:.4f}, ease: spr}}, {at:.4f});')
    js.append(f'tl.set({{}}, {{}}, {seconds:.4f});')
    return body, "\n".join(js), css, (), {}


def render_overlay(out_mov: Path, inset_file: str, inset_in: float, inset_dur: float, moves, seconds: float,
                   win_w: int = WIN_W) -> Path:
    """Cut the inset range to a small H.264 file (Chrome cannot decode the ProRes working copies), build the
    HyperFrames page and render alpha ProRes 4444 to out_mov."""
    from tools.motion.runtime import project, render
    out_mov = Path(out_mov)
    with tempfile.TemporaryDirectory(prefix="pip-glass-") as td:
        tdp = Path(td)
        inset = tdp / "inset.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{inset_in:.3f}", "-i", inset_file, "-t",
                        f"{inset_dur:.3f}", "-an", "-vf", f"fps={FPS}", "-c:v", "libx264", "-crf", "10", "-preset", "slow",
                        "-pix_fmt", "yuv420p", str(inset)], check=True)
        body, script, css, fonts, assets = page("inset.mp4", inset_dur, moves, seconds, win_w=win_w)
        d = project.make(tdp / "pip", body, script, round(seconds, 4), css=css, fonts=fonts or ("Inter",),
                         assets={"inset.mp4": str(inset)}, width=W, height=H, fps=FPS)
        render.render(d, out_mov, fmt="mov", quality="delivery")
    return out_mov


def measure(mov: Path, frame: int, want_corner: str, win_w: int = WIN_W) -> dict:
    """Measure the settled window on the alpha overlay: the opaque box (alpha >= 250) against the planned corner,
    the corner radius from the 45-degree diagonal (the arc point sits r(1 - 1/sqrt 2) in from the box corner), and
    the brightest pixel outside the window (must be the shadow only: no light halo)."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(mov), "-vf", f"select=eq(n\\,{frame})", "-frames:v",
                          "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(H, W, 4)
    al = a[..., 3]
    ys, xs = np.where(al >= 250)
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    ww, wh = win_size(win_w)
    wx, wy = corner(want_corner, ww, wh)
    k = next(i for i in range(ww // 2) if al[y0 + i, x0 + i] >= 128)
    r = (k + 0.5) / (1 - 1 / math.sqrt(2))
    out = al < 250
    out[y0:y1, x0:x1] = False
    rgb_out = a[..., :3][out & (al > 0)]
    return {"box": [x0, y0, x1 - x0, y1 - y0], "want": [wx, wy, ww, wh],
            "err_px": max(abs(x0 - wx), abs(y0 - wy), abs(x1 - x0 - ww), abs(y1 - y0 - wh)),
            "radius_px": round(r, 1), "radius_frac": round(r / ww, 3),
            "max_rgb_outside": int(rgb_out.max()) if rgb_out.size else 0,
            "shadow_max_alpha": int(al[out].max()) if out.any() else 0}


def self_test() -> int:
    bad = []
    d = settle_time()
    if abs(spring(d) - 1) > 2e-3:
        bad.append(f"spring not settled at {d:.3f}s: {spring(d):.4f}")
    peak = max(spring(k / 1000) for k in range(1, 1500))
    if not 1.005 < peak < 1.03:
        bad.append(f"overshoot {peak - 1:.3%} outside 0.5-3 %")
    ww, wh = win_size()
    if (ww, wh) != (400, 711):
        bad.append(f"window {ww}x{wh}")
    r = round(ww * RADIUS_FRAC)
    if not 0.10 * ww <= r <= 0.12 * ww:
        bad.append(f"radius {r}")
    for c in ("bl", "br", "tl", "tr"):
        x, y = corner(c)
        if x < MARGIN_X or x + ww > W - MARGIN_X + 0.5 or y < MARGIN_TOP or y + wh > H - MARGIN_BOTTOM + 0.5:
            bad.append(f"corner {c} outside the safe box: {x},{y}")
    body, script, css, *_ = page(moves=(("arrive", "bl", 0.5), ("move", "br", 2.0)), seconds=4.0)
    if "assets/inset.mp4" not in body or "spr" not in script or "rgba(255,255,255" in css:
        bad.append("page markup (rim must be warm cream, never pure white)")
    print("pip_glass self-test:", "OK" if not bad else "FAIL")
    for b in bad:
        print("  ", b)
    print(f"   spring settles in {d:.3f}s, overshoot {peak - 1:.2%}, window {ww}x{wh} r{r}")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "self-test":
        sys.exit(self_test())
    print(__doc__)
