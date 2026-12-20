"""Render and snapshot HyperFrames projects with one pinned CLI.

    render(dir, out, fmt="mov"|"mp4"|"webm", quality="draft"|"looks"|"delivery", fps=30, subframes=1) -> Path
    blend_subframes(src, out, n, fps, crf) -> Path   n rendered frames averaged into each output frame (motion blur)
    stills(dir, out_dir, times) -> [Path]           exact-time PNGs (styleframes, probes); never sends frames to Gemini

MOV is HyperFrames' own ProRes 4444 with alpha: never re-encode it with ffmpeg's prores_ks (that dropped the alpha).
`hyperframes snapshot` runs a Gemini description by default when GEMINI_API_KEY is set: always --describe false here,
so family frames never leave the Mac by accident. It also writes a contact sheet; stills snapshot into a temporary
folder outside the repo and copy out only the requested PNGs, so no frame (a graphic over family footage) lands in a
tracked path even for a moment (AGENTS.md rule 12; the old build/snapshots-tmp/ is git-ignored for leftovers).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .project import WEBGL_LOSS_MARKER, watch_webgl
from .versions import HF_CMD


class RenderError(RuntimeError):
    pass


def _run(args, cwd):
    r = subprocess.run(HF_CMD + args, cwd=cwd, capture_output=True, text=True)
    for line in (r.stdout + "\n" + r.stderr).splitlines():
        if WEBGL_LOSS_MARKER in line:
            detail = line.split(WEBGL_LOSS_MARKER, 1)[1].strip()
            raise RenderError(f"WebGL context lost in {cwd}: {detail}; reduce concurrent WebGL canvases "
                              "or use a host with reliable WebGL support")
    if r.returncode:
        raise RenderError(f"hyperframes {' '.join(args)} failed in {cwd}:\n{(r.stderr or r.stdout)[-2000:]}")
    return r


CRF = {"draft": 23, "looks": 16, "delivery": 12}


def blend_subframes(src: Path, out: Path, n: int, fps: float, crf: int = 16) -> Path:
    """Motion blur from sub-frames: src runs at n x fps; each output frame is the mean of the n rendered frames that
    fall inside it (the shutter open for the whole frame, starting at the frame's time), at fps. H.264 only: blending
    re-encodes, and an ffmpeg ProRes re-encode drops the alpha (see above)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = f"tmix=frames={n},select='eq(mod(n\\,{n})\\,{n - 1})',setpts=N/({fps}*TB)"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", vf, "-r", str(fps), "-an",
                        "-c:v", "libx264", "-crf", str(crf), "-preset", "slow", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(out)], capture_output=True, text=True)
    if r.returncode:
        raise RenderError(f"sub-frame blend failed: {r.stderr[-1500:]}")
    return out


def render(d: Path, out: Path, fmt: str = "mov", quality: str = "looks", fps: float = 30, subframes: int = 1) -> Path:
    d, out = Path(d).resolve(), Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    blur = subframes and subframes > 1
    if blur and fmt != "mp4":
        raise RenderError(f"motion blur from sub-frames is H.264 only (got {fmt}): blending re-encodes, which drops alpha")
    renders = d / "renders"
    renders.mkdir(exist_ok=True)
    source = (d / "index.html").read_text()
    with tempfile.TemporaryDirectory(prefix="motion-render-", dir=renders) as td:
        tmp = Path(td) / f"out.{fmt}"
        args = ["render", "--format", fmt, "--quality", "delivery" if blur else quality, "-o", str(tmp), "--quiet"]
        if blur:
            args += ["--fps", str(int(round(fps * subframes)))]
        if WEBGL_LOSS_MARKER in source:
            _run(args, d)
        else:
            # An older build also needs the watcher. Keep its original index and relative asset paths intact.
            with tempfile.NamedTemporaryFile(mode="w", prefix=".motion-webgl-", suffix=".html", dir=d) as entry:
                entry.write(watch_webgl(source))
                entry.flush()
                _run(args + ["--composition", Path(entry.name).name], d)
        if blur:
            blend_subframes(tmp, out, int(subframes), fps, CRF.get(quality, 16))
        else:
            shutil.move(tmp, out)
    return out


def stills(d: Path, out_dir: Path, times) -> list[Path]:
    d, out_dir, times = Path(d).resolve(), Path(out_dir), list(times)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="motion-stills-") as td:
        tmp = Path(td)
        _run(["snapshot", "--at", ",".join(f"{t:.3f}" for t in times), "--no-end", "--describe", "false",
              "-o", str(tmp)], d)
        # frame-NN-at-<t>s.png, NN in --at order (numbered, so frame-100 is not sorted before frame-11)
        pngs = {int(m.group(1)): f for f in tmp.glob("frame-*.png") if (m := re.match(r"frame-(\d+)", f.name))}
        if not all(i in pngs for i in range(len(times))):
            raise RenderError(f"snapshot wrote {len(pngs)} of {len(times)} stills ({sorted(f.name for f in pngs.values())})")
        outs = []
        for i, t in enumerate(times):
            q = out_dir / f"t{t:06.2f}.png"
            shutil.move(pngs[i], q)
            outs.append(q)
    return outs


# ---------------------------------------------------------------------------
# Portable HyperFrames CLI wrappers (used by `cs motion render|preview`)
# ---------------------------------------------------------------------------

DEFAULT_HYPERFRAMES_PACKAGE = "hyperframes"
VALID_QUALITIES: tuple[str, ...] = ("draft", "looks", "delivery")
VALID_FORMATS: tuple[str, ...] = ("mp4", "webm", "mov", "gif", "png-sequence", "hls")

_NODE_INSTALL_HINT = (
    "Install Node.js 22+ (includes npx) to run HyperFrames compositions "
    "(macOS: brew install node@22; Linux: nvm install 22; Windows: winget install OpenJS.NodeJS.LTS) "
    "and verify with `cs doctor`."
)

_PREVIEW_SCHEME = "http"
_PREVIEW_HOST = "localhost"


def _resolve_package(
    package: str | None = None,
    *,
    env: dict[str, str] | None = None,
    ctx=None,
) -> str:
    import os

    if package is not None:
        cleaned = package.strip()
        if not cleaned:
            from tools.shared.http_safety import HttpSafetyError
            raise HttpSafetyError(
                "invalid_package",
                "package",
                hint="package must be a non-empty npm package specifier.",
            )
        return cleaned
    source_env = os.environ if env is None else env
    env_pkg = source_env.get("HYPERFRAMES_PACKAGE")
    if env_pkg and env_pkg.strip():
        return env_pkg.strip()
    if env is None and ctx is not None and hasattr(ctx, "get_key"):
        ctx_pkg = ctx.get_key("HYPERFRAMES_PACKAGE")
        if ctx_pkg and ctx_pkg.strip():
            return ctx_pkg.strip()
    return DEFAULT_HYPERFRAMES_PACKAGE


def _require_npx(*, which_fn=None) -> str:
    from tools.shared.http_safety import HttpSafetyError

    resolver = which_fn or shutil.which
    resolved = resolver("npx")
    if not resolved:
        raise HttpSafetyError("missing_binary", "npx", hint=_NODE_INSTALL_HINT)
    return resolved


def _local_preview_url(port: int, project_name: str) -> str:
    import urllib.parse

    encoded = urllib.parse.quote(project_name, safe="")
    return urllib.parse.urlunsplit(
        (_PREVIEW_SCHEME, f"{_PREVIEW_HOST}:{port}", "/", "", f"project/{encoded}")
    )


def render_motion(
    scene_dir: Path,
    output_path: Path,
    *,
    composition: str | None = None,
    fps: int = 30,
    quality: str | None = None,
    fmt: str | None = None,
    contact_sheet_path: Path | None = None,
    package: str | None = None,
    dry_run: bool = False,
    which_fn=None,
    run_fn=None,
    env=None,
    ctx=None,
) -> dict:
    """Render a HyperFrames scene directory via `npx --yes hyperframes render`."""
    from tools.shared.http_safety import HttpSafetyError

    scene = Path(scene_dir).expanduser().resolve()
    if not scene.is_dir():
        raise HttpSafetyError(
            "scene_dir_not_found",
            str(scene),
            hint="Provide an existing HyperFrames scene directory.",
        )
    if fps < 1:
        raise HttpSafetyError("invalid_fps", "fps", hint="fps must be a positive integer.")
    if quality is not None and quality not in VALID_QUALITIES:
        raise HttpSafetyError(
            "invalid_quality",
            "quality",
            hint=f"quality must be one of: {', '.join(VALID_QUALITIES)}.",
        )
    if fmt is not None and fmt not in VALID_FORMATS:
        raise HttpSafetyError(
            "invalid_format",
            "fmt",
            hint=f"fmt must be one of: {', '.join(VALID_FORMATS)}.",
        )

    out = Path(output_path).expanduser().resolve()
    sheet_target = Path(contact_sheet_path).expanduser().resolve() if contact_sheet_path is not None else None
    pkg = _resolve_package(package, env=env, ctx=ctx)

    resolver = which_fn or shutil.which
    runner = run_fn or subprocess.run
    npx_bin = "npx" if dry_run else _require_npx(which_fn=which_fn)
    cmd = [npx_bin, "--yes", pkg, "render", "--output", str(out), "--fps", str(fps)]
    if composition:
        cmd.extend(["--composition", composition])
    if quality is not None:
        cmd.extend(["--quality", quality])
    if fmt is not None:
        cmd.extend(["--format", fmt])

    result: dict = {
        "ok": True,
        "dry_run": dry_run,
        "scene_dir": str(scene),
        "output": str(out),
        "composition": composition,
        "fps": fps,
        "quality": quality,
        "format": fmt,
        "package": pkg,
        "command": cmd,
    }
    if dry_run:
        result["npx_available"] = resolver("npx") is not None
        if sheet_target is not None:
            result["contact_sheet"] = {"ok": True, "dry_run": True, "output": str(sheet_target)}
        return result

    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = runner(cmd, cwd=str(scene), capture_output=True, text=True, check=False)
    except FileNotFoundError:
        raise HttpSafetyError("missing_binary", "npx", hint=_NODE_INSTALL_HINT) from None

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        lines = [line.strip() for line in detail.splitlines() if line.strip()]
        tail = " | ".join(lines[-4:])[:400] if lines else f"exit status {proc.returncode}"
        raise HttpSafetyError("motion_render_failed", str(scene), hint=tail)

    if sheet_target is not None:
        from tools.editing.shared.media_ops import make_contact_sheet

        result["contact_sheet"] = make_contact_sheet(out, sheet_target, dry_run=False)
    return result


def preview_motion(
    scene_dir: Path,
    *,
    port: int = 3002,
    background: bool = True,
    stop: bool = False,
    package: str | None = None,
    dry_run: bool = False,
    which_fn=None,
    run_fn=None,
    env=None,
    ctx=None,
) -> dict:
    """Start or stop a HyperFrames Studio local preview for a scene directory."""
    from tools.shared.http_safety import HttpSafetyError

    scene = Path(scene_dir).expanduser().resolve()
    if not scene.is_dir():
        raise HttpSafetyError(
            "scene_dir_not_found",
            str(scene),
            hint="Provide an existing HyperFrames scene directory.",
        )
    if not 1 <= port <= 65535:
        raise HttpSafetyError("invalid_port", "port", hint="port must be an integer between 1 and 65535.")

    pkg = _resolve_package(package, env=env, ctx=ctx)
    resolver = which_fn or shutil.which
    runner = run_fn or subprocess.run
    npx_bin = "npx" if dry_run else _require_npx(which_fn=which_fn)

    if stop:
        cmd = [npx_bin, "--yes", pkg, "preview", "--stop", "--port", str(port)]
        preview_url = None
    else:
        cmd = [npx_bin, "--yes", pkg, "preview", "--port", str(port)]
        if background:
            cmd.append("--background")
        preview_url = _local_preview_url(port, scene.name)

    payload: dict = {
        "ok": True,
        "dry_run": dry_run,
        "scene_dir": str(scene),
        "port": port,
        "background": False if stop else background,
        "stop": stop,
        "package": pkg,
        "preview_url": preview_url,
        "command": cmd,
    }
    if dry_run:
        payload["npx_available"] = resolver("npx") is not None
        return payload

    try:
        proc = runner(cmd, cwd=str(scene), capture_output=True, text=True, check=False)
    except FileNotFoundError:
        raise HttpSafetyError("missing_binary", "npx", hint=_NODE_INSTALL_HINT) from None

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        lines = [line.strip() for line in detail.splitlines() if line.strip()]
        tail = " | ".join(lines[-4:])[:400] if lines else f"exit status {proc.returncode}"
        raise HttpSafetyError("motion_preview_failed", str(scene), hint=tail)

    return payload
