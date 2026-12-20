"""Film-burn recipe: a short warm burn that flares in from one frame edge over a cut, rendered on black for Screen.

    page(frames=14, edge="right", strength=0.8, fps=30) -> (body, script, css, fonts, assets) for project.make()
    seconds_for(frames, fps) -> float     the clip length to pass to project.make (frames / fps)

Looks like: the edge of a film frame catching light: a deep rust rim, then amber, then a cream core that swells to
cover about two thirds of the frame on the middle frame and recedes, two tall cream tongues lick in from the edge,
with a small per-frame flicker in brightness (film is uneven; a smooth fade reads as a dissolve). Place it so its middle frame sits on the cut. Lexicon rule of
thumb: 12 to 30 frames, and it only looks right when the piece already has a film-like grade; we use 10 to 14.
How it is used: render to ProRes (fmt="mov"), lay it on the track above the cut, CompositeMode = COMPOSITE_SCREEN.
Taste (Sid, 2026-10-18): muted and warm; the core is cream at <= 0.85, never a white flash.
Critic pass 2026-10-18: at strength 0.8 the core milked out faces on the outgoing shot and the streaks read as hard
vertical bars; the streaks are now blurred 36 px and samples use strength 0.6.
Deterministic: the flicker values come from a fixed table, not randomness.
"""

from __future__ import annotations

FLICKER = [0.0, 0.18, 0.42, 0.66, 0.84, 0.93, 1.0, 0.96, 1.0, 0.86, 0.70, 0.52, 0.34, 0.18, 0.08, 0.0]
LAYERS = [  # (r, g, b, start size, peak size in frame widths, offset of centre from the edge at peak)
    (122, 44, 26, 0.9, 2.3, 0.15),
    (196, 96, 46, 0.6, 1.8, 0.10),
    (232, 160, 92, 0.4, 1.35, 0.05),
    (246, 222, 184, 0.2, 0.95, 0.0),
]


def seconds_for(frames: int = 14, fps: int = 30) -> float:
    return round(frames / fps, 4)


def _env(frames: int) -> list[float]:
    """Resample the flicker table to `frames` values (first and last are 0)."""
    n = len(FLICKER) - 1
    out = []
    for i in range(frames):
        x = i * n / max(1, frames - 1)
        a = int(x); f = x - a
        out.append(FLICKER[a] * (1 - f) + FLICKER[min(n, a + 1)] * f)
    return out


def page(frames: int = 14, edge: str = "right", strength: float = 0.8, fps: int = 30, width: int = 1080,
         height: int = 1920):
    T = frames / fps
    env = _env(frames)
    cy = height * 0.42
    blobs, sets, tw = [], [], []
    for i, (r, g, b, s0, s1, off) in enumerate(LAYERS):
        d = width * s1
        x_edge = width if edge == "right" else 0
        sign = 1 if edge == "right" else -1
        blobs.append(f'<div class="b" id="b{i}" style="width:{d:.0f}px;height:{d * 1.5:.0f}px;margin:{-d * 0.75:.0f}px 0 0 {-d / 2:.0f}px;'
                     f'background:radial-gradient(closest-side, rgba({r},{g},{b},1) 0%, rgba({r},{g},{b},.75) 45%, '
                     f'rgba({r},{g},{b},0) 100%);"></div>')
        sets.append(f'gsap.set("#b{i}", {{x: {x_edge + sign * d * 0.45:.0f}, y: {cy + 120 * i:.0f}, scale: {s0 / s1:.3f}}});')
        tw.append(f'tl.to("#b{i}", {{x: {x_edge - sign * width * off:.0f}, y: {cy:.0f}, scale: 1, duration: {T * 0.5:.4f}, ease: "power2.out"}}, 0);'
                  f'tl.to("#b{i}", {{x: {x_edge + sign * d * 0.3:.0f}, y: {cy - 80 * i:.0f}, scale: {0.6 + 0.1 * i:.2f}, '
                  f'duration: {T * 0.5:.4f}, ease: "power2.in"}}, {T * 0.5:.4f});')
    # two tall, narrow streaks (film burns are uneven: a lit edge with bright tongues, not a round glow)
    for j, (sx, sw, delay) in enumerate(((0.08, 0.22, 0.15), (0.24, 0.14, 0.3))):
        xs = width - width * sx if edge == "right" else width * sx
        blobs.append(f'<div class="b s" id="s{j}" style="width:{width * sw:.0f}px;height:{height * 1.3:.0f}px;'
                     f'margin:{-height * 0.65:.0f}px 0 0 {-width * sw / 2:.0f}px;background:radial-gradient(closest-side, '
                     f'rgba(248,226,188,.95) 0%, rgba(236,170,100,.6) 50%, rgba(200,110,60,0) 100%);"></div>')
        sets.append(f'gsap.set("#s{j}", {{x: {xs + (1 if edge == "right" else -1) * width * 0.3:.0f}, y: {height * 0.5:.0f}, scaleY: 0.6, opacity: 0}});')
        tw.append(f'tl.to("#s{j}", {{x: {xs:.0f}, scaleY: 1, opacity: 1, duration: {T * 0.45:.4f}, ease: "power2.out"}}, {T * delay:.4f});'
                  f'tl.to("#s{j}", {{opacity: 0, duration: {T * 0.3:.4f}, ease: "power1.in"}}, {T * 0.62:.4f});')
    # per-frame brightness steps: a set at each frame time (frame 0 is set outside the timeline)
    flick = "".join(f'tl.set("#burn", {{opacity: {strength * v:.3f}}}, {i / fps:.4f});' for i, v in enumerate(env) if i)
    css = """
#bg { position: absolute; inset: 0; background: #000; }
#burn { position: absolute; inset: 0; }
.b { position: absolute; left: 0; top: 0; mix-blend-mode: screen; border-radius: 50%; }
.s { filter: blur(36px); }"""
    body = '<div id="bg"></div><div id="burn">' + "".join(blobs) + "</div>"
    script = "".join(sets) + f'gsap.set("#burn", {{opacity: {strength * env[0]:.3f}}});' + "".join(tw) + flick
    return body, script, css, (), {}
