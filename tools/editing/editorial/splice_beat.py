#!/usr/bin/env python3
"""Re-render one beat of an editorial Short and put it back into the full picture, without re-rendering or
re-encoding the rest.

    splice_beat.py beat SCENES.json --build BUILD --old OLD.mp4 --from 49.0 --to 51.45 --out NEW.mp4 [--scratch DIR]
        the whole round trip: window, build, render the window, splice, check; a full render if the splice refuses
    splice_beat.py window OLD.mp4 --from 49.0 --to 51.45        -> {"start", "end"}: the beat widened to OLD's keyframes
    splice_beat.py splice OLD.mp4 WINDOW.mp4 --start S --out NEW.mp4 [--reference FULL.mp4]
    splice_beat.py compare A.mp4 B.mp4 [--start S --end E]       -> per-frame difference between two pictures

How it works. HyperFrames' picture has a keyframe at about every scene change and no B-frames, so a beat is widened
to the keyframes around it (window), build_composition.py --window START END writes window.html, render_picture.py
--composition window.html renders only those seconds, and splice joins three stream copies: OLD before START, the
window, OLD from END. Nothing outside the window is touched, so rounds do not wear the picture down. NEW is never
OLD (review pictures are not overwritten). splice refuses a window whose codec, size, frame rate or length does not
fit, and a result whose frame count differs from OLD's; with --reference (a full render of the same scenes) it also
proves the frames either side of each join match (a wrong frame scores under 30 dB; the same frame re-encoded, or a
blurred lift-out frame, 36 dB and up; the bar is 32). When it refuses, render the whole picture instead (beat does).

Proved 2026-11-11 on a copy of ai-agents-100's build (92 s, 2,767 frames): a 9 s graphics window rendered in 8 s and
a 7.5 s presenter window in 16 s, every frame outside the window bit-identical, the worst frame inside 46.6 dB
against the full render (36.9 dB on one blurred lift-out frame of the presenter window).
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


BAR_DB = 32  # a wrong frame at a join scores under 30 dB against the full render; a re-encode or a blurred frame 36+
HERE = Path(__file__).resolve().parent


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{cmd[0]} failed: {r.stderr[-1200:]}")
    return r.stdout


def stream(p: Path) -> dict:
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
               "stream=codec_name,profile,pix_fmt,width,height,r_frame_rate,nb_read_packets,has_b_frames", "-of", "json", str(p)])
    s = json.loads(out)["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    s["fps"], s["frames"] = int(num) / int(den), int(s["nb_read_packets"])
    return s


def keyframes(p: Path) -> list[float]:
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", str(p)])
    return [float(ln.split(",")[0]) for ln in out.splitlines() if ",K" in ln]


def window(old: Path, a: float, b: float) -> dict:
    st, keys = stream(old), keyframes(old)
    if st["has_b_frames"]:
        sys.exit("the picture has B-frames; a stream-copy splice is not frame-exact on it: render the whole picture")
    total = st["frames"] / st["fps"]
    start = max([k for k in keys if k <= a + 1e-3] or [0.0])
    end = min([k for k in keys if k >= b - 1e-3] or [total])
    return {"start": round(start, 6), "end": round(end, 6), "frames": round((end - start) * st["fps"]),
            "asked": [a, b], "picture_s": round(total, 4)}


def compare(a: Path, b: Path, start: float | None = None, end: float | None = None) -> dict:
    """PSNR per frame between two pictures (same size and frame rate), optionally only inside start..end."""
    trim = f"trim=start={start}:end={end},setpts=PTS-STARTPTS," if start is not None else ""
    with tempfile.TemporaryDirectory() as td:
        log = Path(td) / "psnr.log"
        run(["ffmpeg", "-v", "error", "-i", str(a), "-i", str(b), "-lavfi",
             f"[0:v]{trim}null[x];[1:v]{trim}null[y];[x][y]psnr=stats_file={log}", "-f", "null", "-"])
        vals = []
        for ln in log.read_text().splitlines():
            v = dict(kv.split(":") for kv in ln.split() if ":" in kv)["psnr_avg"]
            vals.append(float("inf") if v == "inf" else float(v))
    if not vals:
        sys.exit("compare: no frames")
    worst = min(range(len(vals)), key=vals.__getitem__)
    return {"frames": len(vals), "min_psnr": None if vals[worst] == float("inf") else round(vals[worst], 2),
            "worst_frame": worst, "identical": sum(v == float("inf") for v in vals),
            "below_32db": sum(v < BAR_DB for v in vals)}


def splice(old: Path, win: Path, start: float, out: Path, reference: Path | None = None) -> dict:
    if out.resolve() == old.resolve() or out.exists():
        sys.exit(f"{out} exists or is the old picture: a spliced picture gets a new name")
    so, sw, keys = stream(old), stream(win), keyframes(old)
    for k in ("codec_name", "profile", "pix_fmt", "width", "height", "r_frame_rate", "has_b_frames"):
        if so[k] != sw[k]:
            sys.exit(f"the window's {k} is {sw[k]}, the picture's is {so[k]}: render the window at the picture's settings")
    fps = so["fps"]
    end = start + sw["frames"] / fps
    total = so["frames"] / fps
    on_key = lambda x: x < 1e-3 or abs(x - total) < 0.5 / fps or any(abs(x - k) < 0.5 / fps for k in keys)  # noqa: E731
    if not on_key(start) or not on_key(end):
        sys.exit(f"the window ({start:.4f} to {end:.4f}) does not sit on the old picture's keyframes: take the times "
                 "from `splice_beat.py window`, or render the whole picture")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        td = Path(td)
        parts = []
        if start > 1e-3:  # the last frame before the window, by half a frame, so the copy stops on the frame edge
            run(["ffmpeg", "-v", "error", "-y", "-i", str(old), "-to", f"{start - 0.5 / fps:.5f}", "-an", "-c", "copy", str(td / "a.mp4")])
            parts.append(td / "a.mp4")
        parts.append(win.resolve())
        if end < total - 0.5 / fps:
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{end:.5f}", "-i", str(old), "-an", "-c", "copy", str(td / "c.mp4")])
            parts.append(td / "c.mp4")
        (td / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts))
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(td / "list.txt"), "-an", "-c", "copy",
             "-movflags", "+faststart", str(td / "joined.mp4")])
        got = stream(td / "joined.mp4")["frames"]
        if got != so["frames"]:
            sys.exit(f"the spliced picture has {got} frames, the old one {so['frames']}: not kept; render the whole picture")
        (td / "joined.mp4").replace(out)
    res = {"out": str(out), "frames": got, "window": [round(start, 4), round(end, 4)], "window_frames": sw["frames"],
           "copied_frames": got - sw["frames"]}
    # outside the window the new picture must be the old one, frame for frame (it is a stream copy)
    outside = [compare(old, out, 0, start)] if start > 1e-3 else []
    if end < total - 0.5 / fps:
        outside.append(compare(old, out, end, total))
    res["outside_window_changed_frames"] = sum(o["frames"] - o["identical"] for o in outside)
    if reference:  # the frames either side of each join against a full render of the same scenes
        res["joins_vs_reference"] = [compare(reference, out, max(0, x - 5 / fps), min(total, x + 5 / fps)) for x in (start, end)
                                     if 1e-3 < x < total - 0.5 / fps]
    res["ok"] = res["outside_window_changed_frames"] == 0 and all(j["below_32db"] == 0 for j in res.get("joins_vs_reference", []))
    return res


def beat(scenes: Path, build: Path, old: Path, a: float, b: float, out: Path, scratch: Path | None = None) -> dict:
    """Edit scenes.json first, then: window -> build --window -> render the window -> splice. Falls back to a full
    render of the new build when the splice refuses (B-frames, a window that does not fit, a frame-count change)."""
    import time
    if out.exists() or out.resolve() == old.resolve():
        sys.exit(f"{out} exists or is the old picture: a new picture gets a new name")
    t0, res = time.time(), {}
    extra = ["--scratch", str(scratch)] if scratch else []

    def step(cmd):
        r = subprocess.run([sys.executable] + [str(c) for c in cmd], capture_output=True, text=True)
        return r.returncode, (r.stderr or r.stdout)[-600:]

    try:
        w = window(old, a, b)
        code, why = step([HERE / "build_composition.py", scenes, "--out", build, "--window", w["start"], w["end"]])
        if code:
            sys.exit(f"the build failed (fix scenes.json; nothing was rendered):\n{why}")
        win = build / "renders" / f"window-{w['start']:.3f}-{w['end']:.3f}--{out.stem}.mp4"
        code, why = step([HERE / "render_picture.py", build, "--out", win, "--composition", "window.html"] + extra)
        if code:
            raise RuntimeError(f"the window render failed: {why}")
        r = subprocess.run([sys.executable, str(HERE / "splice_beat.py"), "splice", str(old), str(win), "--start", str(w["start"]),
                            "--out", str(out)], capture_output=True, text=True)
        if r.returncode:
            out.unlink(missing_ok=True)
            raise RuntimeError(f"the splice was refused: {(r.stderr or r.stdout)[-400:]}")
        res = {"how": "window", "window": [w["start"], w["end"]], **json.loads(r.stdout)}
    except RuntimeError as e:
        code, why = step([HERE / "render_picture.py", build, "--out", out] + extra)
        if code:
            sys.exit(f"{e}\nand the full render failed too: {why}")
        res = {"how": "full", "why": str(e), "out": str(out), "ok": True}
    res["seconds"] = round(time.time() - t0, 1)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("window"); w.add_argument("old", type=Path)
    w.add_argument("--from", dest="a", type=float, required=True); w.add_argument("--to", dest="b", type=float, required=True)
    bt = sub.add_parser("beat"); bt.add_argument("scenes", type=Path); bt.add_argument("--build", type=Path, required=True)
    bt.add_argument("--old", type=Path, required=True); bt.add_argument("--from", dest="a", type=float, required=True)
    bt.add_argument("--to", dest="b", type=float, required=True); bt.add_argument("--out", type=Path, required=True)
    bt.add_argument("--scratch", type=Path)
    s = sub.add_parser("splice"); s.add_argument("old", type=Path); s.add_argument("window", type=Path)
    s.add_argument("--start", type=float, required=True); s.add_argument("--out", type=Path, required=True)
    s.add_argument("--reference", type=Path)
    c = sub.add_parser("compare"); c.add_argument("a", type=Path); c.add_argument("b", type=Path)
    c.add_argument("--start", type=float); c.add_argument("--end", type=float)
    a = ap.parse_args()
    if a.cmd == "beat":
        res = beat(a.scenes, a.build, a.old, a.a, a.b, a.out, a.scratch)
    elif a.cmd == "window":
        res = window(a.old, a.a, a.b)
    elif a.cmd == "compare":
        res = compare(a.a, a.b, a.start, a.end)
    else:
        res = splice(a.old, a.window, a.start, a.out, a.reference)
    print(json.dumps(res, indent=1))
    sys.exit(0 if res.get("ok", True) else 1)


if __name__ == "__main__":
    main()
