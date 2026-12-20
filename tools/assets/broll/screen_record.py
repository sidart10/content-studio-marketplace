#!/usr/bin/env python3
"""Click log for screen recordings: the agent writes down its OWN clicks while it drives a page, so a cursor zoom
can be computed later (edit-vertical-short/scripts/cursor_zoom.py). Optional wrapper for the macOS ffmpeg capture
in references/capture-recipes.md §5.

Sid's rule (2026-10-21): the log comes only from the clicks the agent itself makes (in-app browser, Chrome, or
iPhone Mirroring through computer use). No system event tap, no keystroke logging, no scripted logged-out browser.

  S=tools/assets/broll/screen_record.py
  python3 $S js                                   # JS to run in the page: viewport origin, size and devicePixelRatio
  python3 $S start <id>.cursor.json --crop X,Y,W,H --dpr 2 --window-origin 120,87 [--video <id>.mp4]
  python3 $S click <id>.cursor.json --x 412 --y 230 [--kind click|double|select|field|dropdown] [--note "Save"]
  python3 $S click <id>.cursor.json --x 900 --y 610 --screen     # x,y are screen points (iPhone Mirroring)
  python3 $S stop <id>.cursor.json [--video <id>.mp4]            # reconciles the clock with the video's length
  python3 $S record <id>.mp4 --crop X,Y,W,H --dpr 2 --window-origin 120,87 [--screen 0] [--size 1080x1920]
      [--max-seconds 120] [--dry-run]                            # starts ffmpeg in the background + `start`
  python3 $S --self-test

Coordinates. `click --x/--y` take browser CSS pixels inside the page viewport (what the browser tools click with).
They map to the screen as (window_origin + css) * dpr physical pixels, then to the capture crop (physical pixels,
the ffmpeg `crop=` of §5) as normalised 0-1. Pass `--screen` when x,y are already screen points. Clicks outside the
crop are kept with in_crop=false; cursor_zoom ignores them.

Timing. `start` stores the wall clock; each click stores t = seconds since start. ffmpeg's avfoundation input
opens late (about 0.3-1 s), so `stop --video` measures (stop - start) - video duration and stores it as
video_offset_s; cursor_zoom subtracts it so clicks land on the right frames. When the clock and the video start
together (a browser's own video recording), the offset is about 0.

Log format (<id>.cursor.json, written atomically after every call so separate CLI calls can share it):
  {"version": 1, "crop": {"x","y","w","h"}, "dpr", "window_origin": [x, y], "started_at", "stopped_at",
   "video", "video_duration_s", "video_offset_s", "samples": [{"t", "x", "y", "kind", "in_crop", "note"}]}

The recording needs Screen Recording permission for the app running ffmpeg (System Settings > Privacy & Security);
Sid grants it, the agent never changes security settings. Register the recording with
`broll_manifest.py add ... --kind screen-recording`; the log beside it (<stem>.cursor.json) is picked up and hashed.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

VERSION = 1
KINDS = ("click", "double", "select", "field", "dropdown")
VIEWPORT_JS = ("JSON.stringify({x: window.screenX, y: window.screenY + (window.outerHeight - window.innerHeight), "
               "w: window.innerWidth, h: window.innerHeight, dpr: window.devicePixelRatio})")


def _pair(s: str, n: int, name: str) -> list[float]:
    parts = [float(v) for v in str(s).replace("x", ",").split(",")]
    if len(parts) != n:
        raise ValueError(f"{name} needs {n} comma-separated numbers, got {s!r}")
    return parts


def log_path_for(video: str | Path) -> Path:
    """The cursor log that belongs beside a recording: <stem>.cursor.json."""
    v = Path(video)
    return v.with_name(v.stem + ".cursor.json")


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    os.replace(tmp, path)


def _read(path: Path) -> dict:
    data = json.loads(Path(path).read_text())
    if data.get("version") != VERSION:
        raise ValueError(f"{path}: unknown cursor log version {data.get('version')}")
    return data


def start(path, crop, dpr=1.0, window_origin=(0.0, 0.0), video=None, started_at=None) -> dict:
    """Begin a log. crop = (x, y, w, h) in physical screen pixels (the ffmpeg crop); window_origin = the page
    viewport's top-left in screen points; dpr = window.devicePixelRatio."""
    x, y, w, h = (float(v) for v in crop)
    if w <= 0 or h <= 0 or dpr <= 0:
        raise ValueError("crop size and dpr must be positive")
    data = {"version": VERSION, "crop": {"x": x, "y": y, "w": w, "h": h}, "dpr": float(dpr),
            "window_origin": [float(window_origin[0]), float(window_origin[1])],
            "started_at": float(started_at if started_at is not None else time.time()), "stopped_at": None,
            "video": str(video) if video else None, "video_duration_s": None, "video_offset_s": 0.0,
            "pid": None, "samples": []}
    _write(Path(path), data)
    return data


def to_normalised(data: dict, x: float, y: float, screen: bool = False) -> tuple[float, float]:
    """Browser CSS px (or screen points with screen=True) -> 0-1 inside the capture crop."""
    ox, oy = (0.0, 0.0) if screen else data["window_origin"]
    px, py = (ox + x) * data["dpr"], (oy + y) * data["dpr"]
    c = data["crop"]
    return (px - c["x"]) / c["w"], (py - c["y"]) / c["h"]


def click(path, x, y, kind="click", screen=False, t=None, note=None, now=None) -> dict:
    """Append one click the agent just made. t (seconds since start) defaults to the wall clock."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    data = _read(Path(path))
    if t is None:
        t = (now if now is not None else time.time()) - data["started_at"]
    nx, ny = to_normalised(data, float(x), float(y), screen)
    s = {"t": round(float(t), 3), "x": round(nx, 5), "y": round(ny, 5), "kind": kind,
         "in_crop": 0.0 <= nx <= 1.0 and 0.0 <= ny <= 1.0}
    if note:
        s["note"] = note
    data["samples"].append(s)
    data["samples"].sort(key=lambda r: r["t"])
    _write(Path(path), data)
    return s


def video_duration(video) -> float | None:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(video)],
                             capture_output=True, text=True, timeout=60).stdout
        return float(json.loads(out)["format"]["duration"])
    except (subprocess.SubprocessError, ValueError, KeyError, TypeError, OSError):
        return None


def stop(path, video=None, now=None, duration=None) -> dict:
    """Close the log; stop a `record` ffmpeg if one is running; reconcile the clock with the video length."""
    path = Path(path)
    data = _read(path)
    data["stopped_at"] = float(now if now is not None else time.time())
    pid = data.get("pid")
    if pid:
        try:
            os.kill(pid, signal.SIGINT)  # ffmpeg finalises the file on SIGINT, like pressing q
            for _ in range(100):
                os.kill(pid, 0)
                time.sleep(0.1)
        except ProcessLookupError:
            pass
        data["pid"] = None
    video = video or data.get("video")
    if video:
        data["video"] = str(video)
    dur = duration if duration is not None else (video_duration(video) if video and Path(video).is_file() else None)
    if dur:
        data["video_duration_s"] = round(dur, 3)
        data["video_offset_s"] = round(max(0.0, (data["stopped_at"] - data["started_at"]) - dur), 3)
    _write(path, data)
    return data


def ffmpeg_cmd(out, crop, screen=0, size="1080x1920", fps=30, max_seconds=120, show_clicks=False) -> list[str]:
    """The §5 avfoundation capture as an argv list. crop in physical pixels."""
    x, y, w, h = (int(round(v)) for v in crop)
    ow, oh = (int(v) for v in size.lower().split("x"))
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "avfoundation", "-capture_cursor", "1"]
    if show_clicks:
        cmd += ["-capture_mouse_clicks", "1"]
    cmd += ["-framerate", str(fps), "-i", f"{screen}:none", "-t", str(max_seconds),
            "-vf", f"crop={w}:{h}:{x}:{y},scale={ow}:{oh}", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
            str(out)]
    return cmd


def record(out, crop, dpr, window_origin, screen=0, size="1080x1920", fps=30, max_seconds=120, show_clicks=False,
           dry_run=False) -> dict:
    """Start the capture in the background and open the log beside it. Not run by any test: it needs Screen
    Recording permission, which only Sid can grant."""
    cmd = ffmpeg_cmd(out, crop, screen, size, fps, max_seconds, show_clicks)
    log = log_path_for(out)
    if dry_run:
        return {"cmd": shlex.join(cmd), "log": str(log)}
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, start_new_session=True)
    data = start(log, crop, dpr, window_origin, video=out)
    data["pid"] = proc.pid
    _write(log, data)
    return {"cmd": shlex.join(cmd), "log": str(log), "pid": proc.pid}


def self_test() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "demo.cursor.json"
        assert log_path_for(Path(tmp) / "demo.mp4") == log
        # Retina window: viewport top-left at (100, 80) points, dpr 2; capture crop = that viewport, 540x960 pt.
        d = start(log, (200, 160, 1080, 1920), dpr=2, window_origin=(100, 80), started_at=1000.0)
        assert d["samples"] == [] and d["crop"]["w"] == 1080
        s = click(log, 270, 480, now=1002.5)                       # viewport centre
        assert s["t"] == 2.5 and abs(s["x"] - 0.5) < 1e-9 and abs(s["y"] - 0.5) < 1e-9 and s["in_crop"], s
        s = click(log, 0, 0, kind="double", now=1003.0)            # viewport corner -> crop origin
        assert s["x"] == 0 and s["y"] == 0 and s["kind"] == "double", s
        s = click(log, 640, 1040, screen=True, now=1004.0)         # screen points -> (1280-200)/1080 = 1.0
        assert abs(s["x"] - 1.0) < 1e-9 and abs(s["y"] - 1.0) < 1e-9, s
        s = click(log, 700, 100, now=1005.0)                       # right of the viewport
        assert not s["in_crop"], s
        s = click(log, 10, 10, t=0.75, note="retro")               # explicit t, sorted into place
        data = _read(log)
        assert [r["t"] for r in data["samples"]] == [0.75, 2.5, 3.0, 4.0, 5.0], data["samples"]
        try:
            click(log, 1, 1, kind="hover")
            raise AssertionError("bad kind accepted")
        except ValueError:
            pass
        d = stop(log, now=1010.0, duration=9.4)                    # ffmpeg opened 0.6 s late
        assert d["video_offset_s"] == 0.6 and d["video_duration_s"] == 9.4, d
        cmd = record(Path(tmp) / "x.mp4", (200, 160, 1080, 1920), 2, (100, 80), dry_run=True)["cmd"]
        assert "crop=1080:1920:200:160,scale=1080:1920" in cmd and "-capture_cursor 1" in cmd and "0:none" in cmd, cmd
    print("screen_record self-test: PASS (CSS->crop mapping on a dpr-2 window, screen points, out-of-crop flag, "
          "explicit t + sort, kind check, clock offset from video length, ffmpeg command)")


def main() -> int:
    if "--self-test" in sys.argv:
        self_test()
        return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("js", help="print the JS that reports viewport origin, size and devicePixelRatio")

    def geometry(p, crop_required=True):
        p.add_argument("--crop", required=crop_required, help="capture crop X,Y,W,H in physical screen pixels")
        p.add_argument("--dpr", type=float, default=1.0, help="window.devicePixelRatio (2 on Retina)")
        p.add_argument("--window-origin", default="0,0", help="viewport top-left X,Y in screen points (see `js`)")

    p = sub.add_parser("start", help="open a click log (stores the clock start)")
    p.add_argument("log")
    geometry(p, crop_required=False)
    p.add_argument("--viewport", default=None, help="W,H in CSS px: crop = the viewport itself (instead of --crop)")
    p.add_argument("--video", default=None)
    p = sub.add_parser("click", help="append one click the agent just made")
    p.add_argument("log")
    p.add_argument("--x", type=float, required=True)
    p.add_argument("--y", type=float, required=True)
    p.add_argument("--kind", default="click", choices=KINDS)
    p.add_argument("--screen", action="store_true", help="x,y are screen points, not viewport CSS px")
    p.add_argument("--t", type=float, default=None, help="seconds since start (default: now)")
    p.add_argument("--note", default=None, help="what was clicked, e.g. 'Save button'")
    p = sub.add_parser("stop", help="close the log (and a `record` capture)")
    p.add_argument("log")
    p.add_argument("--video", default=None)
    p = sub.add_parser("record", help="start the §5 ffmpeg capture in the background plus the log beside it")
    p.add_argument("out")
    geometry(p)
    p.add_argument("--screen", default="0", help="avfoundation screen index (ffmpeg -list_devices)")
    p.add_argument("--size", default="1080x1920")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--max-seconds", type=int, default=120, help="safety cap; `stop` ends it earlier")
    p.add_argument("--show-clicks", action="store_true", help="draw macOS click highlights into the video")
    p.add_argument("--dry-run", action="store_true", help="print the command, start nothing")
    a = ap.parse_args()
    try:
        if a.cmd == "js":
            print(VIEWPORT_JS)
        elif a.cmd == "start":
            origin = _pair(a.window_origin, 2, "--window-origin")
            if a.crop:
                crop = _pair(a.crop, 4, "--crop")
            elif a.viewport:
                vw, vh = _pair(a.viewport, 2, "--viewport")
                crop = [origin[0] * a.dpr, origin[1] * a.dpr, vw * a.dpr, vh * a.dpr]
            else:
                raise ValueError("pass --crop or --viewport")
            print(json.dumps(start(a.log, crop, a.dpr, origin, a.video), indent=2))
        elif a.cmd == "click":
            print(json.dumps(click(a.log, a.x, a.y, a.kind, a.screen, a.t, a.note)))
        elif a.cmd == "stop":
            d = stop(a.log, a.video)
            print(json.dumps({k: d[k] for k in ("video", "video_duration_s", "video_offset_s")} |
                             {"clicks": len(d["samples"])}))
        elif a.cmd == "record":
            print(json.dumps(record(a.out, _pair(a.crop, 4, "--crop"), a.dpr, _pair(a.window_origin, 2, "--window-origin"),
                                    a.screen, a.size, a.fps, a.max_seconds, a.show_clicks, a.dry_run), indent=2))
    except ValueError as e:
        sys.exit(f"error: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
