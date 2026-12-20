"""The `swarm` talking-head kind: places the swarm reactor on a talking-head take.

The reactor (simulation, drawing, fields, lint), its spec and its probe belong to make-reactive-effects
(lib/motion/reactive/swarm.py, that skill's references/reactors/swarm.md). This module is only the talking-head glue:
the scene's hand track and head oval in, the two layers and the timeline drive out.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from tools.shared.paths import engine_root

import sys
from pathlib import Path

sys.path.insert(0, str(engine_root() / "studio-plugin"))  # studio-plugin, for lib.motion.reactive
from tools.motion.runtime.reactive import stage, tracks  # noqa: E402
from tools.motion.runtime.reactive import swarm as R  # noqa: E402

from ._head import face_in, head_oval, punch_before, to_screen  # noqa: E402

KINDS = ("swarm",)
BEHIND = KINDS  # half the ring is under the cut-out: the lint requires one

CSS = """
.th-sw-cv { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }
"""

EXAMPLE = {"swarm": R.EXAMPLE}


def render(ctx, e):
    eid, at, out = ctx.eid, ctx.at, ctx.out
    ctx.runtime(R.RUNTIME)
    dur = max(1.0, out - at)
    frames = int(dur * R.FPS) + 2
    punch = punch_before(ctx)
    rows = tracks.resample(ctx.build.cfg.get("_hand_frames") or [], float(ctx.build.cfg.get("_hand_offset", ctx.scene["start"])),
                           at, frames, R.FPS, lambda x, y: to_screen(x, y, punch))
    rows = [[v if k % 3 != 2 or v < 0 else round(v * punch) for k, v in enumerate(r)] for r in rows]
    cx, cy, rx, ry = head_oval(face_in(ctx), ctx.top, keep=1.0)
    cx, cy = to_screen(cx, cy, punch)
    theme = ctx.build.cfg.get("theme", {})
    accent = int(str(theme.get("accent", "#5B8CFF")).lstrip("#"), 16)
    cfg = R.config(e, at, dur, rows, [cx, cy, rx * punch, ry * punch], to_screen(540, ctx.top, punch)[1], accent)
    ctx.setup(stage.setup_js(R, eid, cfg, at))
    behind, front_cv = stage.layers(eid, "th-sw-cv")
    front = f'<div id="{eid}">{front_cv}{ctx.label}</div>'
    fx = stage.fx_name(eid)
    sel = f"#{eid}-cb, #{eid}-cf"
    ctx.hide(f"#{eid}-cb")
    ctx.hide(f"#{eid}-cf")
    ctx.js(f'tl.set("{sel}", {{ opacity: 1 }}, {at:.2f});')
    ctx.js(f'const {fx}_clk = {{ u: 0 }};')
    ctx.js(f'tl.to({fx}_clk, {{ u: {dur:.3f}, duration: {dur:.3f}, ease: "none", onUpdate: () => window.{fx}.renderAt({fx}_clk.u) }}, {at:.2f});')
    if not ctx.holds_to_end():
        ctx.js(f'tl.set("{sel}", {{ opacity: 0 }}, {out:.2f});')
    ctx.place({"effect": ctx.i, "kind": "swarm", "count": cfg["n"], "hands_seen": tracks.seen_share(rows),
               "cues": [[c[0], R.DOES[c[1]]] for c in cfg["cues"]]})
    return [("behind", behind), ("front", front)]


def lint(e, i):
    return R.lint(e, i)
