"""The stage every reactor shares: two canvases (behind the presenter cut-out, and in front), the flight simulated
once at page load, and renderAt(u) on every seek, so any frame comes out the same in any seek order.

A reactor module gives SIM_JS (C -> {P, S, N, FR}: S numbers per element per frame, x, y, z first and alpha last)
and DRAW_JS ((C, sim, back, fore) -> renderAt(u)); setup_js() mounts them on PixiJS (runtime "pixi",
lib/motion/vendor). The page carries a marker before C, /*reactive:<name>:<eid>*/, which
make-reactive-effects/scripts/reactive.py probe reads to rerun the same flight outside the browser.
"""
import json

MARK = "/*reactive:{name}:{eid}*/"


def js_json(v):
    # JSON inside <script>: escape "</" so text like "</script>" cannot close the tag
    return json.dumps(v).replace("</", "<\\/")


def layers(eid, cls, width=1080, height=1920):
    """(behind_html, front_html): one canvas each. Wrap extra front parts (a label) in the front div yourself."""
    cv = f'<canvas class="{cls}" id="{{}}" width="{width}" height="{height}"></canvas>'
    return f'<div id="{eid}-b">{cv.format(eid + "-cb")}</div>', cv.format(eid + "-cf")


def setup_js(reactor, eid, cfg, at, width=1080, height=1920):
    """The async init a builder pushes onto window.__fxInit: simulate once, make both Pixi canvases, expose
    window.__fx_<eid> = {renderAt, sim}, and redraw on hf-seek. The caller drives renderAt from its timeline."""
    fx = fx_name(eid)
    mark = MARK.format(name=reactor.NAME, eid=eid)
    return f"""window.__fxInit.push((async () => {{
        {mark} const C = {js_json(cfg)};
        const sim = ({reactor.SIM_JS})(C);
        const mk = async id => {{
            const app = new PIXI.Application();
            await app.init({{ canvas: document.getElementById(id), width: {width}, height: {height}, backgroundAlpha: 0, antialias: true,
                              autoStart: false, preserveDrawingBuffer: true, resolution: 1, autoDensity: false, preference: "webgl" }});
            app.ticker.stop();
            const g = new PIXI.Graphics(); app.stage.addChild(g);
            return {{ app, g }};
        }};
        const back = await mk("{eid}-cb"), fore = await mk("{eid}-cf");
        const renderAt = ({reactor.DRAW_JS})(C, sim, back, fore);
        window.{fx} = {{ renderAt, sim }};
        window.addEventListener("hf-seek", ev => {{ const u = ev.detail.time - {at:.3f}; if (u >= 0 && u <= C.dur) renderAt(u); }});
    }})());"""


def fx_name(eid):
    return f"__fx_{eid.replace('-', '_')}"
