#!/usr/bin/env python3
"""Export a seamless loop for feeds and for holds inside a video, and prove each file still loops. Free, local.

    python3 tools/motion/runtime/loop_export.py SRC --period S --out DIR [--feed x,linkedin,instagram,article|all]
        [--hold S] [--bg "#0E0E0E"] [--name STEM]
    python3 tools/motion/runtime/loop_export.py --self-test
    from tools.motion.runtime.loop_export import export_loop

SRC is one rendered cycle of a loop graphic (mmg.py render of a spec with `loop`, exactly `period` seconds, frames
0..N-1). Outputs, each checked with seam.render_seam:
- feed mp4 (X, LinkedIn, Instagram, X Article): the cycle repeated in whole periods to the feed's minimum, H.264,
  setsar=1, +faststart, silent (feed loops play muted; Instagram and X replay video by themselves). One re-encode of the
  repeated stream, so no join falls on a GOP edge. Alpha is flattened over --bg.
- GIF (X, LinkedIn, X Article): one cycle, `-loop 0`, two-pass palette, stepped down (colours, then width, then fps)
  until it fits the feed's budget. Instagram takes no GIF.
- hold (inside a video, --hold S): whole periods covering S seconds. ProRes and other intra-only sources are joined
  with -c copy, so the seam stays exact; anything else is re-encoded once. The editor trims the end on its own cut.

Feed limits (FEED_LIMITS) checked 2026-10-22 for API posting (treg posts through the platforms' APIs):
X media docs (docs.x.com/x-api/media, best practices): GIF <= 15 MB, <= 1280x1080, <= 350 frames, width x height x
frames <= 300 million; LinkedIn: 5 MB and 300 frames for animated GIFs in its own ad specs, 250 frames in the API
guidance, so 5 MB / 250 frames here. Instagram takes video only (3 s minimum). Re-check before relying on them.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import repo_root, plugin_root


import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(plugin_root()))
if __name__ == "__main__":
    sys.path.insert(0, str(repo_root()))
    from tools.shared.venv import reexec_in_workspace_venv

    reexec_in_workspace_venv("numpy")

from tools.motion.runtime import seam  # noqa: E402

FEED_LIMITS = {
    "x": {"mp4_min_s": 6.0, "gif": True, "gif_bytes": 15_000_000, "gif_max_w": 1280, "gif_max_h": 1080,
          "gif_frames": 350, "gif_pixels": 300_000_000},
    "linkedin": {"mp4_min_s": 3.0, "gif": True, "gif_bytes": 5_000_000, "gif_max_w": 1200, "gif_max_h": 1200,
                 "gif_frames": 250, "gif_pixels": None},
    "instagram": {"mp4_min_s": 3.0, "gif": False},
    "article": {"mp4_min_s": 6.0, "gif": True, "gif_bytes": 15_000_000, "gif_max_w": 1280, "gif_max_h": 1080,
                "gif_frames": 350, "gif_pixels": 300_000_000},
}
MP4_MAX_S = 30.0
GIF_FPS, GIF_WIDTHS, GIF_COLOURS = (15, 12, 10), (720, 600, 480, 360), (128, 96, 64)
INTRA = {"prores", "png", "qtrle", "ffv1", "mjpeg", "dnxhd"}


def _probe(path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=codec_name,pix_fmt,width,height,r_frame_rate:format=duration", "-of", "json",
                        str(path)], capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    s = (d.get("streams") or [{}])[0]
    num, _, den = (s.get("r_frame_rate") or "30/1").partition("/")
    return {"codec": s.get("codec_name"), "pix_fmt": s.get("pix_fmt") or "", "w": s.get("width"), "h": s.get("height"),
            "fps": float(num) / float(den or 1), "duration_s": float((d.get("format") or {}).get("duration") or 0)}


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg failed: {' '.join(map(str, cmd))[:300]}\n{r.stderr[-800:]}")


def _flatten(info, bg):
    """Filter prefix that flattens an alpha source over a solid colour (feeds have no alpha)."""
    if info["pix_fmt"].startswith(("yuva", "rgba", "bgra", "argb", "abgr", "gbrap", "ya", "pal8")):
        return (f"color=c={bg}:s={info['w']}x{info['h']}:r={info['fps']:g}[bgc];"
                f"[bgc][0:v]overlay=shortest=1:format=auto,")
    return "[0:v]"


def feed_mp4(src, out, period_s: float, min_s: float, bg="#0E0E0E") -> Path:
    info = _probe(src)
    n = max(1, math.ceil(min_s / period_s - 1e-6))
    n = max(1, min(n, int(MP4_MAX_S // period_s)))
    pre = _flatten(info, bg)
    vf = f"{pre}fps={info['fps']:g},setsar=1,format=yuv420p[v]"
    _run(["ffmpeg", "-v", "error", "-y", "-stream_loop", str(n - 1), "-i", str(src), "-filter_complex", vf,
          "-map", "[v]", "-t", f"{n * period_s:.4f}", "-c:v", "libx264", "-crf", "18", "-preset", "slow",
          "-movflags", "+faststart", "-an", str(out)])
    return Path(out)


def gif(src, out, period_s: float, limits: dict, bg="#0E0E0E") -> dict:
    """One cycle as a looping GIF inside the budget; {path, bytes, frames, fps, width, colours} or {error}."""
    info = _probe(src)
    pre = _flatten(info, bg)
    tried = []
    for fps in GIF_FPS:
        frames = period_s * fps
        if abs(frames - round(frames)) > 1e-6 or round(frames) > limits["gif_frames"]:
            continue  # the cycle must be a whole number of GIF frames, or the GIF loop drifts
        frames = int(round(frames))
        for w in GIF_WIDTHS:
            w = min(w, limits["gif_max_w"])
            h = int(round(w * info["h"] / info["w"] / 2) * 2)
            if h > limits["gif_max_h"]:
                h = limits["gif_max_h"]
                w = int(round(h * info["w"] / info["h"] / 2) * 2)
            if limits.get("gif_pixels") and w * h * frames > limits["gif_pixels"]:
                continue
            for colours in GIF_COLOURS:
                with tempfile.TemporaryDirectory() as td:
                    pal = Path(td) / "pal.png"
                    base = f"{pre}fps={fps},scale={w}:{h}:flags=lanczos"
                    _run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-t", f"{period_s:.4f}", "-filter_complex",
                          f"{base},palettegen=max_colors={colours}:stats_mode=diff[p]", "-map", "[p]", str(pal)])
                    _run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-i", str(pal), "-t", f"{period_s:.4f}",
                          "-filter_complex", f"{base}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=5:"
                          "diff_mode=rectangle[g]", "-map", "[g]", "-loop", "0", str(out)])
                size = Path(out).stat().st_size
                tried.append((fps, w, colours, size))
                if size <= limits["gif_bytes"]:
                    return {"path": str(out), "bytes": size, "frames": frames, "fps": fps, "width": w, "height": h,
                            "colours": colours}
    Path(out).unlink(missing_ok=True)
    return {"error": f"no GIF setting fits {limits['gif_bytes']} bytes", "tried": tried[-4:]}


def hold(src, out, period_s: float, hold_s: float) -> Path:
    info = _probe(src)
    n = max(1, math.ceil(hold_s / period_s - 1e-6))
    if info["codec"] in INTRA:
        _run(["ffmpeg", "-v", "error", "-y", "-stream_loop", str(n - 1), "-i", str(src), "-t", f"{n * period_s:.4f}",
              "-c", "copy", str(out)])
    else:
        _run(["ffmpeg", "-v", "error", "-y", "-stream_loop", str(n - 1), "-i", str(src), "-t", f"{n * period_s:.4f}",
              "-vf", "setsar=1", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-an", str(out)])
    return Path(out)


def export_loop(src, period_s: float, out_dir, feeds=("x", "linkedin", "instagram", "article"), hold_s=None,
                bg="#0E0E0E", name=None) -> list[dict]:
    """Every requested output with its seam result. A file whose seam fails is kept but marked passed: false."""
    src, out_dir = Path(src), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = name or src.stem
    info = _probe(src)
    period_frames = int(round(period_s * info["fps"]))
    outs = []
    if abs(info["duration_s"] - period_s) > 1.5 / (info["fps"] or 30):
        outs.append({"kind": "source", "path": str(src), "passed": False,
                     "error": f"the source is {info['duration_s']:.3f} s, not one {period_s:g} s cycle"})
        return outs
    done_mp4 = {}
    for feed in feeds:
        lim = FEED_LIMITS[feed]
        key = lim["mp4_min_s"]
        if key not in done_mp4:
            p = feed_mp4(src, out_dir / f"{stem}--loop--{int(key)}s.mp4", period_s, key, bg)
            rs = seam.render_seam(p, "graphic", period_frames=period_frames)
            done_mp4[key] = {"kind": "mp4", "path": str(p), "bytes": p.stat().st_size, "feeds": [],
                             "passed": rs["passed"], "seam": rs["metrics"], "flags": rs["flags"]}
            outs.append(done_mp4[key])
        done_mp4[key]["feeds"].append(feed)
        if lim.get("gif"):
            g = gif(src, out_dir / f"{stem}--loop--{feed}.gif", period_s, lim, bg)
            if "error" in g:
                outs.append({"kind": "gif", "feed": feed, "passed": False, **g})
                continue
            rs = seam.render_seam(g["path"], "graphic")
            outs.append({"kind": "gif", "feed": feed, **g, "passed": rs["passed"], "seam": rs["metrics"],
                         "flags": rs["flags"]})
    if hold_s:
        ext = ".mov" if info["codec"] in INTRA else ".mp4"
        p = hold(src, out_dir / f"{stem}--hold--{hold_s:g}s{ext}", period_s, hold_s)
        rs = seam.render_seam(p, "graphic", period_frames=period_frames)
        outs.append({"kind": "hold", "path": str(p), "bytes": p.stat().st_size, "passed": rs["passed"],
                     "seam": rs["metrics"], "flags": rs["flags"]})
    return outs


# ---------------------------------------------------------------- self-test
def self_test() -> int:
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print(json.dumps({"self_test": "skip", "why": "ffmpeg missing"}))
        return 0
    results = []

    def ok(name, cond, info=""):
        results.append((name, bool(cond), info))

    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        seam._fixture(t / "cycle.mp4", 4.0)
        seam._fixture(t / "wrong.mp4", 3.0)
        outs = export_loop(t / "cycle.mp4", 4.0, t / "out", hold_s=10)
        by = {(o["kind"], o.get("feed") or ",".join(o.get("feeds", []))): o for o in outs}
        mp6 = next(o for o in outs if o["kind"] == "mp4" and "x" in o["feeds"])
        mp3 = next(o for o in outs if o["kind"] == "mp4" and "instagram" in o["feeds"])
        ok("X mp4 repeats to at least 6 s in whole periods", abs(_probe(mp6["path"])["duration_s"] - 8.0) < 0.05, mp6)
        ok("Instagram mp4 is one 4 s period (>= 3 s)", abs(_probe(mp3["path"])["duration_s"] - 4.0) < 0.05, mp3)
        ok("feed mp4s keep the seam", mp6["passed"] and mp3["passed"], (mp6.get("flags"), mp3.get("flags")))
        gx, gl = by.get(("gif", "x")), by.get(("gif", "linkedin"))
        ok("X GIF fits its budget and loops", gx and gx["passed"] and gx["bytes"] <= FEED_LIMITS["x"]["gif_bytes"], gx)
        ok("LinkedIn GIF frames within 250", gl and gl["frames"] <= 250 and gl["passed"], gl)
        ok("no Instagram GIF", ("gif", "instagram") not in by)
        hd = next(o for o in outs if o["kind"] == "hold")
        ok("hold covers 10 s in whole periods (12 s) and loops", hd["passed"] and
           abs(_probe(hd["path"])["duration_s"] - 12.0) < 0.05, hd)
        bad_src = export_loop(t / "wrong.mp4", 5.0, t / "out2", feeds=("x",))
        ok("a source that is not one cycle is refused", bad_src[0]["kind"] == "source" and not bad_src[0]["passed"])
        wr = export_loop(t / "wrong.mp4", 3.0, t / "out3", feeds=("instagram",))
        ok("a non-looping cycle exports but fails its seam", wr and not wr[0]["passed"], wr)
    bad = [(n, i) for n, c, i in results if not c]
    print(json.dumps({"self_test": "pass" if not bad else "fail", "checks": len(results),
                      "failed": [n for n, _ in bad], **({"detail": {n: i for n, i in bad}} if bad else {})},
                     indent=1, default=str))
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("src", nargs="?", type=Path)
    ap.add_argument("--period", type=float)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--feed", default="all")
    ap.add_argument("--hold", type=float)
    ap.add_argument("--bg", default="#0E0E0E")
    ap.add_argument("--name")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not (a.src and a.period and a.out):
        ap.error("SRC --period S --out DIR (or --self-test)")
    feeds = tuple(FEED_LIMITS) if a.feed == "all" else tuple(f.strip() for f in a.feed.split(",") if f.strip())
    if a.feed == "none":
        feeds = ()
    outs = export_loop(a.src, a.period, a.out, feeds, a.hold, a.bg, a.name)
    print(json.dumps(outs, indent=1))
    return 0 if outs and all(o["passed"] for o in outs) else 1


if __name__ == "__main__":
    sys.exit(main())
