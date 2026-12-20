"""Build a same-origin engine page driven by the root HyperFrames clock."""

import json
from pathlib import Path
from urllib.parse import quote

from ..versions import HERE


def engine_files(params, spec_dir):
    """Keep the complete distributable engine inside its dedicated spec subfolder."""
    base = spec_dir.resolve()
    folder = Path(params.get("engine_dir") or ".")
    entry = Path(params.get("entry_html") or ".")
    if folder.is_absolute() or entry.is_absolute() or ".." in folder.parts + entry.parts:
        raise ValueError("engine_dir and entry_html must be local relative paths")
    source = (base / folder).resolve()
    if source == base or not source.is_relative_to(base) or not source.is_dir():
        raise ValueError("engine_dir must be a dedicated directory inside the spec folder")
    if source.relative_to(base).parts[0] in ("build", "frames", "renders", "checks"):
        raise ValueError("engine_dir must be source material outside generated output folders")
    for file in source.rglob("*"):
        if file.is_symlink() or file.name in (".git", ".env"):
            raise ValueError(f"engine_dir contains a non-distributable entry: {file.relative_to(source)}")
    if entry.suffix.lower() not in (".html", ".htm") or not (source / entry).is_file():
        raise ValueError("entry_html must name an existing HTML page inside engine_dir")
    return source, entry


def from_spec(spec, params, ctx):
    engine, entry = engine_files(params, ctx["spec_dir"])
    ctx["asset_dirs"] = {"engine": engine}
    body = '<iframe id="canvas-engine" title="Canvas graphic"></iframe><script src="assets/canvas-page.js"></script>'
    url = json.dumps("assets/engine/" + quote(entry.as_posix()))
    script = f'mountCanvasPage(tl, document.getElementById("canvas-engine"), {url}, page => page.canvasReady);'
    css = "#canvas-engine { position: absolute; inset: 0; width: 100%; height: 100%; border: 0; display: block; }"
    return body, script, css, (), {"canvas-page.js": HERE / "assets/canvas-page.js"}
