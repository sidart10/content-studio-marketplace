"""Scaffold a HyperFrames project from a page body, the same way every time.

    make(dir, body_html, script_js, seconds, css="", fonts=("Inter",), assets={}, width=1920, height=1080, fps=30,
         runtimes=())

Writes index.html (root composition "main" with a paused GSAP timeline registered on window.__timelines.main; the body
sits in a plain #stage wrapper, not a clip: a clip with nested elements fails `hyperframes check --strict` with
nested_structure_needs_subcomposition, and one graphic is one composition, so renders are the same frame for frame),
hyperframes.json, package.json, assets/ (GSAP, any `runtimes` from versions.RUNTIMES, chosen fonts as @font-face families, extra assets copied in), and a
one-line AGENTS.md pointing agents back to make-motion-graphics. Never runs `hyperframes init` (its boilerplate tells
agents to bypass the studio skills). Deterministic: every frame is a pure function of time; no timers or randomness.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from tools.shared.io import clone_copy

from .gsap_resolver import resolve_gsap_script
from .versions import FONT_FILES, FONTS, HERE, RUNTIMES

POINTER = ("# HyperFrames project made by studio-plugin lib/motion\n\nEdit through the make-motion-graphics skill "
           "(studio-plugin/skills/make-motion-graphics); do not re-init this folder.\n")

WEBGL_LOSS_MARKER = "[motion-webgl-context-lost]"
# MIT reference: lemo-opuscar core/render/browser.mjs. A later restoration cannot repair frames already captured.
WATCH_WEBGL = r"""
(() => {
  if (window.__motionWebglLosses) return;
  const losses = window.__motionWebglLosses = [];
  window.addEventListener("webglcontextlost", (event) => {
    const canvas = event.target;
    if (!(canvas instanceof HTMLCanvasElement)) return;
    const name = canvas.id ? "canvas#" + canvas.id : "canvas (no id)";
    const at = window.__timelines?.main?.time?.() ?? 0;
    losses.push({name, at});
    console.error("[motion-webgl-context-lost]", name, "at", at, "s");
  }, true);
})();
"""


def watch_webgl(html: str) -> str:
    """Place the observer before runtime scripts can create a context."""
    if WEBGL_LOSS_MARKER in html:
        return html
    head = re.search(r"<head\b[^>]*>", html, re.IGNORECASE)
    pos = head.end() if head else 0
    return f"{html[:pos]}<script>{WATCH_WEBGL}</script>{html[pos:]}"


def font_css(families) -> str:
    out = []
    for fam in families:
        f = FONT_FILES[fam]
        style = "italic" if "Italic" in fam else "normal"
        out.append(f'@font-face {{ font-family: "{fam}"; src: url("assets/{f}"); font-weight: 100 900; '
                   f'font-style: {style}; font-display: block; }}')
    return "\n".join(out)


def make(d: Path, body: str, script: str, seconds: float, css: str = "", fonts=("Inter",), assets: dict | None = None,
         width: int = 1920, height: int = 1080, fps: int = 30, runtimes=(), asset_dirs: dict[str, Path] | None = None,
         gsap_search_roots: list[Path] | None = None, gsap_cdn: bool = False) -> Path:
    d = Path(d)
    (d / "assets").mkdir(parents=True, exist_ok=True)
    roots = list(gsap_search_roots) if gsap_search_roots is not None else [d, d.parent, Path.cwd()]
    gsap_path, gsap_source = resolve_gsap_script(roots, allow_cdn=gsap_cdn)
    if gsap_path is not None:
        clone_copy(gsap_path, d / "assets" / "gsap.min.js")
        gsap_tag = '<script src="assets/gsap.min.js"></script>'
    else:
        gsap_tag = f'<script src="{gsap_source}"></script>'
    runtime_files = [f for r in runtimes for f in RUNTIMES[r]]
    for f in runtime_files:
        clone_copy(HERE / "vendor" / f, d / "assets" / f)
    runtime_tags = "".join(f'<script src="assets/{f}"></script>' for f in runtime_files)
    for fam in fonts:
        clone_copy(FONTS / FONT_FILES[fam], d / "assets" / FONT_FILES[fam])
    for name, src in (assets or {}).items():
        clone_copy(src, d / "assets" / name)
    for name, src in (asset_dirs or {}).items():
        target = d / "assets" / name
        if not name or Path(name).name != name or name in (".", ".."):
            raise ValueError("asset directory names must be a single folder name")
        shutil.copytree(src, target, copy_function=clone_copy)
    html = f"""<!doctype html><html lang="en"><head><meta charset="UTF-8" />
<meta name="viewport" content="width={width}, height={height}" />{gsap_tag}{runtime_tags}
<style>
{font_css(fonts)}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
html, body {{ width: {width}px; height: {height}px; overflow: hidden; background: transparent; }}
#root {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; }}
{css}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{seconds}" data-width="{width}" data-height="{height}" data-fps="{fps}">
<div id="stage">{body}</div></div>
<script>
const T = {seconds}; const tl = gsap.timeline({{ paused: true }});
{script}
window.__timelines = window.__timelines || {{}}; window.__timelines["main"] = tl; tl.seek(0);
</script></body></html>"""
    (d / "index.html").write_text(watch_webgl(html))
    (d / "hyperframes.json").write_text(json.dumps({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
                                                    "paths": {"assets": "assets"}}))
    (d / "package.json").write_text(json.dumps({"name": d.name.lower().replace(" ", "-"), "private": True,
                                                "type": "module"}))
    (d / "AGENTS.md").write_text(POINTER)
    return d
