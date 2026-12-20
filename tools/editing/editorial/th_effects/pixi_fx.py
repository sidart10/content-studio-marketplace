"""GPU effects drawn with PixiJS (lib/motion/vendor, runtime "pixi"), driven frame-exactly from the timeline.

  glitch-word  a big word tears in with slice glitch and RGB split, the take drains of colour and goes grainy for the
               line, small glitch bursts keep it unsettled, and an optional accent bar strikes it through on its own
               word. For a "this was bad" beat ("the first versions were ROUGH"). Sid on claude-edits rough v2
               (2026-10-19): the strike in a paper slab was "not looking that great"; he pointed at PixiJS for it.

The word sits in front, across the headroom and over the hair, never down at the eyes: on a close-up there is no
room behind the head (the slab fallback was the weak look). Canvas pattern: lib/motion/vendor/README.md ("Driving a
canvas runtime frame-exactly"): GSAP is the clock, renderAt(u) redraws from nothing, every random source is seeded
from the frame number.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from ._common import IN, OUT, esc, t
from ._head import face_in, wraps

KINDS = ("glitch-word",)
OWN_LABEL = KINDS

CSS = """
.th-gw-cv { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }
"""

EXAMPLE = {
    "glitch-word": {"kind": "glitch-word", "text": "ROUGH", "label": "The first versions were", "strike_at": 1.6},
}


def render(ctx, e):
    eid, at, out = ctx.eid, ctx.at, ctx.out
    ctx.runtime("pixi")
    word = str(e["text"]).upper()
    face = face_in(ctx)
    size = int(e.get("size", min(240, 888 / (0.7 * max(1, len(word))))))
    label = e.get("label")
    wy = int(e.get("y", ctx.safe_top + (78 if label else 0)))  # the word's top; with a label it sits under the pill
    # the eyes stay clear: the word's foot stops above the brow line (about a fifth down the face box)
    wy = min(wy, int(face[1] + face[3] * 0.18 - size * 0.95))
    word_at = float(e.get("word_at", at)) - at
    strike_at = float(e["strike_at"]) - at if e.get("strike_at") is not None else None
    dur = max(0.5, out - at)
    accent = int(str(ctx.build.cfg.get("theme", {}).get("accent", "#5B8CFF")).lstrip("#"), 16)
    fx = f"__fx_{eid.replace('-', '_')}"
    lab = (f'<div class="cbox th-label" id="{eid}-lab" style="top:{ctx.safe_top}px">{esc(label)}</div>' if label else "")
    # the canvas first, so the label pill paints over it (the check flags text under the canvas)
    html = f'<div id="{eid}"><canvas class="th-gw-cv" id="{eid}-cv" width="1080" height="1920"></canvas>{lab}</div>'
    js_word = word.replace("\\", "\\\\").replace('"', '\\"')
    ctx.setup(f"""window.__fxInit.push((async () => {{
        await document.fonts.load('900 {size}px Inter');
        const app = new PIXI.Application();
        await app.init({{ canvas: document.getElementById("{eid}-cv"), width: 1080, height: 1920, backgroundAlpha: 0, antialias: true,
                          autoStart: false, preserveDrawingBuffer: true, resolution: 1, autoDensity: false, preference: "webgl" }});
        app.ticker.stop();
        const F = PIXI.filters;
        const grain = new PIXI.Graphics().rect(0, 0, 1080, 1920).fill({{ color: 0x7f7f7f }});
        const noise = new PIXI.NoiseFilter({{ noise: 0.7, seed: 0.5 }});
        grain.filters = [noise]; grain.alpha = 0;
        const word = new PIXI.Container();
        const txt = new PIXI.Text({{ text: "{js_word}", style: {{ fontFamily: "Inter", fontWeight: "900", fontSize: {size},
            fill: "#FAFAF8", letterSpacing: {-size * 0.03:.1f}, stroke: {{ color: "#191714", width: {max(6, size * 0.055):.1f}, join: "round" }} }} }});
        txt.anchor.set(0.5, 0); txt.x = 540; txt.y = {wy};
        const bw = Math.min(980, txt.width + 40), bh = {max(14, size * 0.11):.1f};
        const bar = new PIXI.Graphics().rect(-bw / 2, -bh / 2, bw, bh).fill({{ color: {accent} }});
        bar.x = 540; bar.y = {wy + size * 0.56:.1f}; bar.scale.x = 0;
        word.addChild(txt, bar);
        const glitch = new F.GlitchFilter({{ slices: 8, offset: 0, fillMode: 0, seed: 0.3 }});
        const rgb = new F.RGBSplitFilter({{ red: {{ x: 0, y: 0 }}, green: {{ x: 0, y: 0 }}, blue: {{ x: 0, y: 0 }} }});
        glitch.padding = 220; rgb.padding = 60;
        word.filters = [glitch, rgb];
        app.stage.addChild(grain, word);
        const prng = s => () => (s = (s * 1664525 + 1013904223) % 4294967296) / 4294967296;
        const W = {word_at:.3f}, S = {"null" if strike_at is None else f"{strike_at:.3f}"}, D = {dur:.3f};
        function renderAt(u) {{
            const f = Math.round(u * 30), r = prng(f * 7919 + 13);
            if (u < W) {{ word.visible = false; grain.alpha = 0; app.render(); return; }}
            word.visible = true;
            const k = u - W;
            let amt = Math.max(0, 1 - k / 0.45);                         // tear in, settling over 0.45 s
            const ph = (k - 0.6) % 0.8;
            if (k > 0.6 && ph < 0.12) amt = Math.max(amt, 0.4);           // a short burst every 0.8 s keeps it rough
            if (S !== null && u >= S && u < S + 0.2) amt = Math.max(amt, 0.65);
            const tail = u > D - 0.25 ? (u - (D - 0.25)) / 0.25 : 0;     // tears out at the end
            amt = Math.max(amt, tail);
            const saved = Math.random; Math.random = r;
            glitch.slices = 5 + Math.floor(r() * 9); glitch.refresh();
            Math.random = saved;
            glitch.offset = 150 * amt * amt; glitch.seed = r();
            rgb.red = {{ x: -(20 * amt + 3), y: 0 }}; rgb.blue = {{ x: 20 * amt + 3, y: 0 }};
            txt.alpha = (k < 0.05 ? 0.5 : 1) * (1 - tail);
            word.x = (r() - 0.5) * 34 * amt;
            const p = S === null ? 0 : Math.min(1, Math.max(0, (u - S) / 0.22));
            bar.scale.x = 1 - Math.pow(1 - p, 3); bar.alpha = 1 - tail;
            grain.alpha = 0.09 * Math.min(1, k / 0.3) * (1 - tail);
            noise.seed = r();
            app.render();
        }}
        window.{fx} = {{ renderAt }};
        window.addEventListener("hf-seek", ev => {{ const u = ev.detail.time - {at:.3f}; if (u >= 0 && u <= D) renderAt(u); }});
    }})());""")
    # the canvas only exists on screen for its line: a transparent canvas still sits over earlier effects' text
    ctx.hide(f"#{eid}-cv")
    ctx.js(f'tl.set("#{eid}-cv", {{ opacity: 1 }}, {t(at)});')
    ctx.js(f'const {fx}_clk = {{ u: 0 }};')
    ctx.js(f'tl.to({fx}_clk, {{ u: {dur:.3f}, duration: {dur:.3f}, ease: "none", onUpdate: () => window.{fx}.renderAt({fx}_clk.u) }}, {t(at)});')
    if label:
        ctx.enter(f"#{eid}-lab", at, "y: 20", 0.3)
        if out < ctx.end - 0.01:
            ctx.js(f'tl.to("#{eid}-lab", {{ y: -40, opacity: 0, duration: 0.2, ease: {IN} }}, {t(out - 0.2)});')
    # the take drains of colour for the line and comes back slowly (Sid: returns must not snap, 2026-10-19)
    w = wraps(ctx)
    ctx.js(f'tl.fromTo("{w}", {{ filter: "saturate(1) contrast(1) brightness(1)" }}, {{ filter: "saturate(0.45) contrast(1.12) brightness(0.95)", duration: 0.35, ease: {OUT}, immediateRender: false }}, {t(at + word_at)});')
    ctx.js(f'tl.to("{w}", {{ filter: "saturate(1) contrast(1) brightness(1)", duration: 0.8, ease: "sine.inOut" }}, {t(max(at + word_at + 0.4, out - 0.8))});')
    ctx.place({"effect": ctx.i, "kind": "glitch-word", "y": wy, "size": size, "strike": strike_at is not None})
    return [("front", html)]


def lint(e, i):
    errs = []
    if len(str(e.get("text", ""))) > 8:
        errs.append(f"effect {i} glitch-word word is over 8 letters; it will not fit one line at a readable size")
    if len(str(e.get("label", ""))) > 30:
        errs.append(f"effect {i} glitch-word label over 30 characters")
    for k in ("word_at", "strike_at"):
        if e.get(k) is not None and "at" in e and float(e[k]) < float(e["at"]):
            errs.append(f"effect {i} glitch-word {k} is before the effect's cue")
    return errs
