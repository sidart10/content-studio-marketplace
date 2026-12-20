"""Solo auto-framing: where a 9:16 window sits in landscape presenter footage, shot by shot.

    python3 -m tools.editing.shared.reframe track <video> [--out track.json] [--aspect 9:16] [--start S --end E]
                                                [--faceless zoom|pan] [--shots auto|ffmpeg]
    python3 -m tools.editing.shared.reframe --self-test

Method (adapted from AutoClip backend/services/studio/framing.py, MIT, (c) 2024 AutoClip Team: split_shots,
sample_offsets, frame_shot, segment_track, merge_points, crop_x_for_center, window_fraction; restated here, with
Apple Vision instead of YuNet and no mouth-motion step, because the subject is one person):
- Shots: the footage index's shots when the file is indexed (readthrough stage, matched by name and size in the
  optional footage bank catalog db, read-only), else ffmpeg scene cuts (`select='gt(scene,0.3)',showinfo` at 320 px).
  Cuts under 0.4 s apart (or from a shot edge) are merged.
- Faces: Apple Vision face rectangles + landmarks on sampled frames (1 sample for shots up to 1.5 s, 3 up to 6 s,
  then one every 2.5 s; samples stay 0.3 s clear of cuts). Faces narrower than 3.5 % of the frame are dropped (far
  wide shots, posters); the largest face left is the presenter.
- Per shot: a face in at least half the samples -> mode "crop" at the median face centre, the window placed so the
  eyes land on the layout's eye line (vertical-layouts.md full-face: eyes at y 700-760 of 1920, so 0.38 of the
  window height). A faceless shot that is a page or graphic (a light page with drawn content, not footage) is never
  cropped: its segment carries "needs_vertical": true and the beat must use a vertical version of the page. Its
  window is only a placeholder centre so a draft still renders. Other faceless footage (B-roll, a screen) gets
  "zoom" (a still window at the frame centre, the default) or "pan" (an eased move across the frame centre, at most
  300 source px/s at 1920 wide). Never a blurred fit.
- Moves: at a cut the window may jump (the picture changes anyway). Inside a long shot (> 6 s, >= 3 detections) it
  moves only when the position changes by >= 0.12 of the frame width and holds for two samples (hysteresis), and
  then as an eased move (smoothstep, no faster than the pan speed), never a hard jump inside a take.

Output (JSON): {"video", "width", "height", "start", "end", "aspect", "window": [w, h], "shots_from", "faceless",
"counts", "segments": [{"start", "end", "mode", "cx", "cy", "w", "h", "move", ...}]} in source pixels and source
seconds. cx/cy is the window centre (clamped inside the frame); crop segments also carry face_x (0-1), eye_y and
face_w; pan segments carry cx_end; a segment whose move is "ease" glides from the previous position over ease_s.

Helpers for callers: face_x(track, t) (window centre, 0-1 of the width), crop_for(track, t, out_w, out_h) (static
ffmpeg crop arguments "w:h:x:y", the DEFAULT_TWIN_CROP format), crop_expr(track, out_w, out_h, t0) (the same with
per-frame x/y expressions, so cuts jump and eased moves glide inside one ffmpeg crop), and to_punch_in_keys(track)
(keyframes [{t, cx, cy, w}]). track() runs Vision in-process when tools.shared.vision reports it available, re-runs
under the workspace .venv on macOS when PyObjC Vision is installed there, and gracefully yields empty face detections
on non-macOS systems.
"""
from __future__ import annotations

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse
import json
import os
import sqlite3
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.shared.vision import detect_faces, vision_available
from tools.shared.workspace_layout import resolve_layout

CUT_THRESHOLD = 0.3      # ffmpeg scene score that counts as a hard cut (AutoClip)
MIN_SHOT = 0.4           # s; cuts closer than this are flicker/transitions, not shots
CUT_MARGIN = 0.3         # s kept clear of a cut when sampling (transition frames lie)
SHORT_SHOT = 1.5         # s; shots up to this get one sample
LONG_SHOT = 6.0          # s; up to this three samples, beyond it one every SAMPLE_INTERVAL and moves inside allowed
SAMPLE_INTERVAL = 2.5    # s between samples inside a long shot
MIN_FACE = 0.035         # face width below this share of the frame width is too small to frame on
MIN_HOLD = 2             # samples a new position must hold before the window moves inside a shot
MIN_JUMP = 0.12          # share of the frame width below which two positions are the same framing
PAN_SPEED = 300.0        # source px/s at 1920 wide (vertical-layouts.md pan rule); scaled with the source width
MIN_EASE = 0.5           # s; the shortest eased move inside a take
EYE_FRAC = 0.38          # eyes at y 700-760 of a 1920 full-face frame (vertical-layouts.md `full-face`)
FRAME_W = 640            # px; sample frames are scaled to this width for Vision


# ------------------------------------------------------------------------------------------------ pure math ---
def parse_aspect(aspect: str) -> tuple[int, int]:
    a, b = (int(x) for x in str(aspect).replace("x", ":").split(":"))
    return a, b


def window_size(W: int, H: int, out_w: int, out_h: int, height_frac: float = 1.0) -> tuple[int, int]:
    """Largest out_w:out_h window inside a W x H frame (times height_frac), even pixel sizes."""
    h = min(H, W * out_h / out_w) * height_frac
    w = h * out_w / out_h
    return max(2, round(w / 2) * 2), max(2, round(h / 2) * 2)


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if hi < lo else max(lo, min(hi, v))


def split_shots(length: float, cuts: list[float], min_shot: float = MIN_SHOT) -> list[tuple[float, float]]:
    """(start, end) shots from cut times; cuts too close to each other or to either end collapse into one shot."""
    bounds = [0.0]
    for cut in sorted(cuts):
        if cut - bounds[-1] >= min_shot and length - cut >= min_shot:
            bounds.append(cut)
    return [(bounds[i], bounds[i + 1] if i + 1 < len(bounds) else length) for i in range(len(bounds))]


def sample_offsets(start: float, end: float) -> list[float]:
    """Where to look inside one shot: 1 sample up to 1.5 s, 3 up to 6 s, then every 2.5 s; 0.3 s clear of cuts."""
    length = end - start
    margin = min(CUT_MARGIN, length / 4)
    first, last = start + margin, end - margin
    if length <= SHORT_SHOT or last <= first:
        return [round((start + end) / 2, 3)]
    if length <= LONG_SHOT:
        return [round(first + (last - first) * i / 2, 3) for i in range(3)]
    count = int((last - first) // SAMPLE_INTERVAL) + 1
    return [round(first + SAMPLE_INTERVAL * i, 3) for i in range(count)]


def pick_face(faces: list[dict], W: int) -> dict | None:
    """The largest face at least MIN_FACE of the frame wide (one solo presenter), in source pixels."""
    big = [f for f in faces or [] if f["w"] >= MIN_FACE * W]
    return max(big, key=lambda f: f["w"] * f["h"]) if big else None


def hysteresis(points: list[tuple[float, float]], min_hold: int = MIN_HOLD, min_jump: float = MIN_JUMP) -> list[tuple[float, float]]:
    """(t, x) samples (x in 0-1) -> [(t, x)] hold starts. The window moves only when a clearly different position
    (>= min_jump) persists for min_hold samples, so a glance or one bad detection never swings the frame.
    Restated from AutoClip framing.py segment_track (MIT)."""
    if not points:
        return []
    current = points[0][1]
    out = [(points[0][0], current)]
    pending: list[tuple[float, float]] = []
    for t, x in points[1:]:
        if abs(x - current) < min_jump:
            pending = []
            continue
        if pending and abs(x - pending[0][1]) >= min_jump:
            pending = []
        pending.append((t, x))
        if len(pending) >= min_hold:
            current = statistics.median(v for _, v in pending)
            out.append((pending[0][0], current))
            pending = []
    return out


def ease_seconds(dist_px: float, W: int) -> float:
    """Eased-move length: never faster than the pan speed, never shorter than MIN_EASE."""
    return round(max(MIN_EASE, abs(dist_px) / (PAN_SPEED * W / 1920)), 3)


def _crop_pos(cx: float, eye_y: float | None, W: int, H: int, w: int, h: int, eye_frac: float = EYE_FRAC) -> tuple[float, float]:
    """Window centre for a face at cx with eyes at eye_y: x centred on the face, eyes on the eye line, clamped."""
    cx = clamp(cx, w / 2, W - w / 2)
    cy = clamp((eye_y - eye_frac * h) + h / 2 if eye_y is not None else H / 2, h / 2, H - h / 2)
    return round(cx, 1), round(cy, 1)


def frame_shot(samples: list[tuple[float, dict | None]], shot: tuple[float, float], W: int, H: int, win: tuple[int, int],
               faceless: str = "zoom", index: int = 0, content: dict | None = None) -> list[dict]:
    """Segments for one shot from (time, face | None) samples (faces in source px: cx, cy, w, h, eye_y). content:
    {sample time: content_profile dict or None}; any sample that reads as a page marks the shot needs_vertical."""
    s0, s1 = shot
    w, h = win
    seen = [(t, f) for t, f in samples if f]
    base = {"w": w, "h": h, "samples": len(samples), "faces": len(seen)}
    if not samples or len(seen) * 2 < len(samples):
        if content and any(content.get(t) for t, _ in samples):
            # a page or graphic: never cropped; the beat needs the page's vertical version (placeholder centre)
            return [{"start": s0, "end": s1, "mode": "zoom", "needs_vertical": True, "cx": W / 2, "cy": H / 2, **base}]
        if faceless == "pan" and W > w:
            travel = min(PAN_SPEED * W / 1920 * (s1 - s0), (W - w) / 2)
            a, b = W / 2 - travel / 2, W / 2 + travel / 2
            if index % 2:
                a, b = b, a
            return [{"start": s0, "end": s1, "mode": "pan", "cx": round(a, 1), "cx_end": round(b, 1), "cy": H / 2, **base}]
        return [{"start": s0, "end": s1, "mode": "zoom", "cx": W / 2, "cy": H / 2, **base}]
    eye = [f["eye_y"] for _, f in seen if f.get("eye_y") is not None]
    eye_y = statistics.median(eye) if eye else None
    face_w = round(statistics.median(f["w"] for _, f in seen), 1)

    def seg(start, end, cx_face, **extra):
        cx, cy = _crop_pos(cx_face, eye_y, W, H, w, h)
        return {"start": round(start, 3), "end": round(end, 3), "mode": "crop", "cx": cx, "cy": cy,
                "face_x": round(cx_face / W, 4), "eye_y": None if eye_y is None else round(eye_y, 1), "face_w": face_w,
                **base, **extra}

    if (s1 - s0) <= LONG_SHOT or len(seen) < 3:
        return [seg(s0, s1, statistics.median(f["cx"] for _, f in seen))]
    # compare positions the viewer would see: window centres after clamping, as a share of the width
    pts = [(t, clamp(f["cx"], w / 2, W - w / 2) / W) for t, f in seen]
    holds = hysteresis(pts)
    out = []
    for i, (t, _) in enumerate(holds):
        start = s0 if i == 0 else t
        end = holds[i + 1][0] if i + 1 < len(holds) else s1
        cx_face = statistics.median(f["cx"] for tt, f in seen if t <= tt < end)  # this hold's own samples
        if i == 0:
            out.append(seg(start, end, cx_face))
        else:
            target = clamp(cx_face, w / 2, W - w / 2)
            ease = min(ease_seconds(target - out[-1]["cx"], W), max(0.1, end - start))
            out.append(seg(start, end, cx_face, move="ease", ease_s=round(ease, 3)))
    return out


def merge_segments(segs: list[dict], W: int, min_jump: float = MIN_JUMP) -> list[dict]:
    """Join neighbours that would look the same (same still mode, positions within min_jump of the width)."""
    out: list[dict] = []
    for s in segs:
        last = out[-1] if out else None
        if (last and s["mode"] == last["mode"] and s["mode"] in ("crop", "zoom") and s.get("move") != "ease"
                and bool(s.get("needs_vertical")) == bool(last.get("needs_vertical"))
                and abs(s["cx"] - last["cx"]) < min_jump * W and abs(s["cy"] - last["cy"]) < min_jump * W):
            last["end"] = s["end"]
            last["samples"] += s["samples"]
            last["faces"] += s["faces"]
            continue
        out.append(dict(s))
    for i, s in enumerate(out):
        s.setdefault("move", "start" if i == 0 else ("ease" if s.get("move") == "ease" else "cut"))
    return out


def build_track(video: str, W: int, H: int, start: float, end: float, cuts: list[float], detections: dict,
                aspect: str = "9:16", faceless: str = "zoom", shots_from: str = "ffmpeg", content: dict | None = None) -> dict:
    """Assemble the track from cut times (source seconds) and {sample time: [faces]} detections (pure)."""
    aw, ah = parse_aspect(aspect)
    win = window_size(W, H, aw, ah)
    shots = [(start + a, start + b) for a, b in split_shots(end - start, [c - start for c in cuts])]
    segs = []
    for i, shot in enumerate(shots):
        samples = [(t, pick_face(detections.get(t, []), W)) for t in sample_offsets(*shot)]
        segs += frame_shot(samples, shot, W, H, win, faceless, i, content)
    segs = merge_segments(segs, W)
    for s in segs:
        s["start"], s["end"] = round(s["start"], 3), round(s["end"], 3)
    n_samples = sum(len(sample_offsets(*s)) for s in shots)
    n_faces = sum(1 for t, fs in detections.items() if pick_face(fs, W))
    return {"video": str(video), "width": W, "height": H, "start": round(start, 3), "end": round(end, 3), "aspect": aspect,
            "window": list(win), "shots_from": shots_from, "faceless": faceless,
            "counts": {"shots": len(shots), "samples": n_samples, "samples_with_face": n_faces,
                       "crop": sum(s["mode"] == "crop" for s in segs), "zoom": sum(s["mode"] == "zoom" for s in segs),
                       "pan": sum(s["mode"] == "pan" for s in segs), "needs_vertical": sum(bool(s.get("needs_vertical")) for s in segs),
                       "eased_moves": sum(s["move"] == "ease" for s in segs)},
            "segments": segs,
            "method": "reframe.py (AutoClip framing method, MIT): shots, Vision faces, hysteresis 0.12 x 2, eased moves"}


# ------------------------------------------------------------------------------------------- reading a track ---
def _segment_at(track: dict, t: float) -> tuple[int, dict]:
    segs = track["segments"]
    for i, s in enumerate(segs):
        if t < s["end"] or i == len(segs) - 1:
            return i, s
    return len(segs) - 1, segs[-1]


def _smooth(u: float) -> float:
    u = clamp(u, 0.0, 1.0)
    return u * u * (3 - 2 * u)


def _end_x(s: dict) -> float:
    return s.get("cx_end", s["cx"])


def position_at(track: dict, t: float) -> tuple[float, float]:
    """Window centre (cx, cy) in source px at source time t: holds, jumps at cuts, eases inside a take, pans."""
    i, s = _segment_at(track, t)
    if s["mode"] == "pan":
        u = _smooth((t - s["start"]) / max(1e-6, s["end"] - s["start"]))
        return s["cx"] + (s["cx_end"] - s["cx"]) * u, s["cy"]
    if s.get("move") == "ease" and i > 0 and t < s["start"] + s.get("ease_s", 0):
        p = track["segments"][i - 1]
        u = _smooth((t - s["start"]) / s["ease_s"])
        return _end_x(p) + (s["cx"] - _end_x(p)) * u, p["cy"] + (s["cy"] - p["cy"]) * u
    return s["cx"], s["cy"]


def face_x(track: dict, t: float) -> float:
    """Window centre at source time t as a share (0-1) of the frame width."""
    return round(position_at(track, t)[0] / track["width"], 4)


def _box(track: dict, s: dict, cx: float, cy: float, w: int, h: int, eye_frac: float | None) -> tuple[float, float]:
    W, H = track["width"], track["height"]
    if eye_frac is not None and s.get("eye_y") is not None:
        y0 = s["eye_y"] - eye_frac * h
    else:
        y0 = cy - h / 2
    return clamp(cx - w / 2, 0, W - w), clamp(y0, 0, H - h)


def crop_for(track: dict, t: float, out_w: int, out_h: int, height_frac: float = 1.0, eye_frac: float | None = EYE_FRAC) -> str:
    """Static ffmpeg crop arguments "w:h:x:y" for an out_w:out_h window at source time t (DEFAULT_TWIN_CROP format).
    height_frac shrinks the window (1080x960 split panel of a 1080p twin: 960/1080); eye_frac puts the eyes on that
    layout's line (0.38 full-face, 0.29 for the 50/50 split's face panel)."""
    w, h = window_size(track["width"], track["height"], out_w, out_h, height_frac)
    _, s = _segment_at(track, t)
    cx, cy = position_at(track, t)
    x0, y0 = _box(track, s, cx, cy, w, h, eye_frac)
    return f"{w}:{h}:{int(round(x0))}:{int(round(y0))}"


def _num(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def crop_expr(track: dict, out_w: int, out_h: int, t0: float = 0.0, t1: float | None = None,
              height_frac: float = 1.0, eye_frac: float | None = EYE_FRAC) -> str:
    """ffmpeg crop arguments with per-frame x/y expressions in t (t = 0 at source time t0, as after `-ss t0 -i`):
    "w:h:x='...':y='...'". Jumps at cuts, smoothstep glides for eased moves and pans. Use inside -vf/-filter_complex."""
    W, H = track["width"], track["height"]
    w, h = window_size(W, H, out_w, out_h, height_frac)
    t1 = track["end"] if t1 is None else t1
    segs = [(i, s) for i, s in enumerate(track["segments"]) if s["end"] > t0 and s["start"] < t1] or [_segment_at(track, t0)]
    xs, ys = [], []
    for i, s in segs:
        a = s["start"] - t0
        x_hold, y_hold = _box(track, s, s["cx"], s["cy"], w, h, eye_frac)
        if s["mode"] == "pan":
            xa, _ = _box(track, s, s["cx"], s["cy"], w, h, eye_frac)
            xb, _ = _box(track, s, s["cx_end"], s["cy"], w, h, eye_frac)
            d = max(1e-3, s["end"] - s["start"])
            u = f"clip((t-{_num(a)})/{_num(d)},0,1)"
            xs.append((a, f"{_num(xa)}+({_num(xb - xa)})*{u}*{u}*(3-2*{u})"))
            ys.append((a, _num(y_hold)))
        elif s.get("move") == "ease" and i > 0 and s.get("ease_s"):
            p = track["segments"][i - 1]
            xp, yp = _box(track, p, _end_x(p), p["cy"], w, h, eye_frac)
            u = f"clip((t-{_num(a)})/{_num(s['ease_s'])},0,1)"
            sm = f"{u}*{u}*(3-2*{u})"
            xs.append((a, f"{_num(xp)}+({_num(x_hold - xp)})*{sm}"))
            ys.append((a, f"{_num(yp)}+({_num(y_hold - yp)})*{sm}"))
        else:
            xs.append((a, _num(x_hold)))
            ys.append((a, _num(y_hold)))

    def nest(pieces):
        expr = pieces[-1][1]
        for k in range(len(pieces) - 2, -1, -1):
            expr = f"if(lt(t,{_num(pieces[k + 1][0])}),{pieces[k][1]},{expr})"
        return expr

    return f"{w}:{h}:x='{nest(xs)}':y='{nest(ys)}'"


def to_punch_in_keys(track: dict, t0: float = 0.0, zoom: float = 1.0) -> list[dict]:
    """punch_in keyframes [{t, cx, cy, w, note}] (t relative to t0): a hold key per segment, a 1 ms step at cuts,
    a glide over ease_s for eased moves, start and end keys for pans. w is the track window width / zoom."""
    keys: list[dict] = []
    for i, s in enumerate(track["segments"]):
        w = round(s["w"] / zoom, 1)
        a = round(s["start"] - t0, 3)
        if i > 0:
            p = track["segments"][i - 1]
            px, py = position_at(track, s["start"] - 1e-4)
            if s.get("move") == "ease":
                keys.append({"t": a, "cx": round(px, 1), "cy": round(py, 1), "w": round(p["w"] / zoom, 1), "note": "ease from"})
                a = round(a + s.get("ease_s", MIN_EASE), 3)
            else:
                keys.append({"t": round(a - 0.001, 3), "cx": round(px, 1), "cy": round(py, 1), "w": round(p["w"] / zoom, 1),
                             "note": "hold to cut"})
        keys.append({"t": max(0.0, a), "cx": s["cx"], "cy": s["cy"], "w": w, "note": s["mode"]})
        if s["mode"] == "pan":
            keys.append({"t": round(s["end"] - t0 - 0.002, 3), "cx": s["cx_end"], "cy": s["cy"], "w": w, "note": "pan end"})
    keys = [k for k in keys if k["t"] >= 0]
    return sorted(keys, key=lambda k: k["t"])


# ------------------------------------------------------------------------------------------- media + Vision ---
def probe(video: Path) -> tuple[int, int, float]:
    """Displayed width, height (rotation applied) and duration."""
    out = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                     "stream=width,height:stream_side_data=rotation:format=duration", "-of", "json", str(video)],
                                    capture_output=True, text=True, check=True).stdout)
    s = out["streams"][0]
    W, H = int(s["width"]), int(s["height"])
    rot = next((abs(int(d.get("rotation", 0))) for d in s.get("side_data_list", []) if "rotation" in d), 0)
    if rot in (90, 270):
        W, H = H, W
    return W, H, float(out.get("format", {}).get("duration") or 0)


def detect_cuts(video: Path, start: float, length: float) -> list[float]:
    """Hard cuts in [start, start + length) as source seconds (ffmpeg scene score > 0.3 at 320 px)."""
    proc = subprocess.run(["ffmpeg", "-v", "info", "-nostats", "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(video),
                           "-an", "-vf", f"scale=320:-2,select='gt(scene,{CUT_THRESHOLD})',showinfo", "-f", "null", "-"],
                          capture_output=True, text=True, timeout=max(60, length * 4))
    cuts = []
    for line in proc.stderr.splitlines():
        if "pts_time:" in line:
            try:
                cuts.append(round(start + float(line.split("pts_time:")[1].split()[0]), 3))
            except (IndexError, ValueError):
                pass
    return cuts


def engine_cuts(video: Path, start: float, end: float) -> list[float] | None:
    """Cut times from the optional footage bank's readthrough shots when indexed (name + size match), else None."""
    try:
        bank = Path(os.environ.get("FOOTAGE_BANK") or resolve_layout().banks_dir / "footage-bank")
        db = bank / "footage-bank.db"
        if not db.is_file():
            return None
        size = video.stat().st_size
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            rows = con.execute("select s.output from assets a join stages s on s.sha256 = a.sha256 "
                               "where a.size = ? and a.rel_path like ? and s.stage = 'readthrough' order by s.at desc",
                               (size, f"%{video.name}")).fetchall()
        finally:
            con.close()
        if not rows:
            return None
        data = json.loads((bank / rows[0][0]).read_text()).get("data") or {}
        shots = data.get("shots")
        if not shots:
            return None
        return [s["start"] for s in shots if start < s["start"] < end]
    except (OSError, StopIteration, sqlite3.Error, ValueError, KeyError):
        return None


def vision_faces(image: Path, W: int, H: int) -> list[dict]:
    """Apple Vision faces on one frame, in source pixels (frame scaled from W x H): cx, cy, w, h, eye_y."""
    result = detect_faces(Path(image), landmarks=True)
    if result.status != "ok":
        return []
    faces = []
    for item in result.items:
        x, y_top, bw, bh = item["x"], item["y"], item["w"], item["h"]
        eye = item.get("eye_y")
        if eye is None:
            eye = y_top + 0.3 * bh  # Vision's box runs about brow to chin; eyes near its upper third
        faces.append({
            "cx": round((x + bw / 2) * W, 1),
            "cy": round((y_top + bh / 2) * H, 1),
            "w": round(bw * W, 1),
            "h": round(bh * H, 1),
            "eye_y": round(eye * H, 1),
        })
    return faces


def grab(video: Path, t: float, out: Path) -> bool:
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={FRAME_W}:-2", "-q:v", "3", str(out)], capture_output=True)
    return r.returncode == 0 and out.is_file()


def _vision_python() -> str | None:
    if vision_available():
        return sys.executable
    for parent in Path(__file__).resolve().parents:
        py = parent / ".venv/bin/python"
        if py.is_file():
            return str(py)
    override = os.environ.get("FOOTAGE_ANALYSIS_PYTHON")
    if override and Path(override).is_file():
        return override
    try:
        from tools.shared.venv import ANALYSIS_VENV
        py = ANALYSIS_VENV / "bin/python"
        if py.is_file():
            return str(py)
    except ImportError:
        return None
    return None


def content_profile(img: Path, prev: Path | None, W: int, bins: int = 96) -> dict | None:
    """Whether a still is a page or graphic (None for footage), with the span of pixels unlike the page colour (the modal border
    colour), the span that changed since prev (what is being drawn), and the per-column ink share. Source px."""
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return None
    im = Image.open(img).convert("RGB")
    small = im.resize((bins, max(1, round(bins * im.height / im.width))))
    border = [small.getpixel((x, 0)) for x in range(bins)] + [small.getpixel((x, small.height - 1)) for x in range(bins)]
    paper = max(set(border), key=border.count)
    ink = ImageChops.difference(im, Image.new("RGB", im.size, paper)).convert("L").point(lambda v: 255 if v > 40 else 0)
    if ink.histogram()[255] > 0.6 * im.width * im.height:   # footage or a full-bleed screen, not a page
        return None
    scale = W / im.width
    box = ink.getbbox()
    colimg = ink.resize((bins, 1), Image.BOX)
    cols = [colimg.getpixel((x, 0)) / 255 for x in range(bins)]
    act = None
    if prev is not None and prev.is_file():
        p = Image.open(prev).convert("L").resize(im.size)
        diff = ImageChops.difference(im.convert("L"), p).point(lambda v: 255 if v > 30 else 0)
        b = diff.getbbox()
        if b and diff.histogram()[255] > 0.0005 * im.width * im.height:
            act = [round(b[0] * scale, 1), round(b[2] * scale, 1)]
    return {"ink": [round(box[0] * scale, 1), round(box[2] * scale, 1)] if box else None, "active": act, "cols": cols}


def track(video, start: float = 0.0, end: float | None = None, aspect: str = "9:16", faceless: str = "zoom",
          shots: str = "auto") -> dict:
    """Run the framer on a file (or a range of it). Vision runs here when available, else in a macOS venv subprocess."""
    video = Path(video).resolve()
    if sys.platform == "darwin" and not vision_available():
        py = _vision_python()
        if py and py != sys.executable:
            cmd = [py, str(Path(__file__).resolve()), "track", str(video), "--start", str(start), "--aspect", aspect,
                   "--faceless", faceless, "--shots", shots] + (["--end", str(end)] if end is not None else [])
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f"reframe track failed: {r.stderr.strip()[-400:]}")
            return json.loads(r.stdout)
    W, H, dur = probe(video)
    end = dur if end is None else min(end, dur or end)
    cuts, shots_from = None, "ffmpeg"
    if shots == "auto":
        cuts = engine_cuts(video, start, end)
        shots_from = "footage-engine" if cuts is not None else "ffmpeg"
    if cuts is None:
        cuts = detect_cuts(video, start, end - start)
    det, content = {}, {}
    with tempfile.TemporaryDirectory(prefix="reframe-") as tmp:
        for k, (a, b) in enumerate(split_shots(end - start, [c - start for c in cuts])):
            for j, t in enumerate(sample_offsets(start + a, start + b)):
                img = Path(tmp) / f"{k:03d}-{j:02d}.jpg"
                det[t] = vision_faces(img, W, H) if grab(video, t, img) else []
                if not det[t] and img.is_file():
                    # what was added since the previous sample of this shot (or 0.5 s earlier for the first one)
                    prev = Path(tmp) / f"{k:03d}-{j - 1:02d}.jpg"
                    if j == 0 or not prev.is_file():
                        prev = Path(tmp) / f"{k:03d}-{j:02d}-prev.jpg"
                        prev = prev if grab(video, max(start + a, t - 0.5), prev) else None
                    content[t] = content_profile(img, prev, W)
    return build_track(str(video), W, H, start, end, cuts, det, aspect, faceless, shots_from, content)


# ---------------------------------------------------------------------------------------------------- tests ---
def self_test() -> int:
    ok = True

    def check(name, cond, extra=""):
        nonlocal ok
        ok &= bool(cond)
        print(("PASS " if cond else "FAIL ") + name + (f"  ({extra})" if extra else ""))

    W, H = 1920, 1080
    win = window_size(W, H, 9, 16)
    check("9:16 window of 1080p is 608x1080", win == (608, 1080), win)
    check("split window 1080x960 (height_frac 960/1080, 9:8)", window_size(W, H, 9, 8, 960 / 1080) == (1080, 960))

    shots = split_shots(10.0, [0.2, 3.0, 3.3, 7.0, 9.8])
    check("shot split merges cuts < 0.4 s apart and near the ends", shots == [(0.0, 3.0), (3.0, 7.0), (7.0, 10.0)], shots)

    s1, s3, sl = sample_offsets(2.0, 3.2), sample_offsets(0.0, 4.0), sample_offsets(0.0, 10.0)
    check("1.2 s shot -> 1 sample", len(s1) == 1, s1)
    check("4 s shot -> 3 samples, 0.3 s clear of cuts", len(s3) == 3 and min(s3) >= 0.3 and max(s3) <= 3.7, s3)
    check("10 s shot -> every 2.5 s, clear of cuts", sl == [0.3, 2.8, 5.3, 7.8], sl)

    face = lambda x, w=200: {"cx": x, "cy": 420.0, "w": w, "h": w * 1.2, "eye_y": 380.0}  # noqa: E731
    check("faces under 3.5 % of width dropped", pick_face([face(500, 50)], W) is None and pick_face([face(500, 50), face(900)], W)["cx"] == 900)

    crop = frame_shot([(0.5, face(1100)), (1.5, None), (2.5, face(1120))], (0.0, 3.0), W, H, win)
    check("face in >= half the samples -> crop at the median face x", crop[0]["mode"] == "crop" and crop[0]["cx"] == 1110, crop[0]["cx"])
    zoom = frame_shot([(0.5, face(1100)), (1.5, None), (2.5, None)], (0.0, 3.0), W, H, win)
    check("face in < half -> zoom at the frame centre, never a fit/blur", zoom[0]["mode"] == "zoom" and zoom[0]["cx"] == 960)
    # a faceless page or graphic is never cropped: flagged for its vertical version
    page = {"ink": [200.0, 1700.0], "active": None, "cols": [0.1] * 96}
    pg = frame_shot([(1.0, None), (2.0, None), (3.0, None)], (0.0, 4.0), W, H, win, content={1.0: page, 2.0: None, 3.0: page})[0]
    check("page shot: needs_vertical, never a placed or blurred crop", pg.get("needs_vertical") is True and pg["mode"] == "zoom", pg)
    fo = frame_shot([(1.0, None), (2.0, None)], (0.0, 3.0), W, H, win, content={1.0: None, 2.0: None})[0]
    check("faceless footage (no page): a centre zoom, not flagged", not fo.get("needs_vertical") and fo["cx"] == W / 2, fo)
    pan = frame_shot([(1.0, None), (4.0, None)], (0.0, 5.0), W, H, win, faceless="pan")[0]
    speed = abs(pan["cx_end"] - pan["cx"]) / 5.0
    check("faceless pan stays under 300 px/s and inside the frame", pan["mode"] == "pan" and 0 < speed <= 300
          and min(pan["cx"], pan["cx_end"]) - 304 >= 0 and max(pan["cx"], pan["cx_end"]) + 304 <= W, f"{speed:.0f} px/s")
    edge = frame_shot([(0.5, face(40))], (0.0, 1.0), W, H, win)[0]
    check("window clamped inside the frame at the left edge", edge["cx"] == 304)

    glance = hysteresis([(0, .3), (2.5, .3), (5, .6), (7.5, .3), (10, .3)])
    check("hysteresis: one glance does not move the window", len(glance) == 1, glance)
    small = hysteresis([(0, .3), (2.5, .35), (5, .38), (7.5, .4)])
    check("hysteresis: moves under 0.12 of the width ignored", len(small) == 1, small)
    move = hysteresis([(0, .3), (2.5, .3), (5, .6), (7.5, .6), (10, .6)])
    check("hysteresis: a held new position moves once, at its first sample", len(move) == 2 and move[1][0] == 5, move)

    long_samples = [(t, face(x)) for t, x in [(0.3, 576), (2.8, 576), (5.3, 1150), (7.8, 1152), (10.3, 1150), (12.8, 1150)]]
    segs = frame_shot(long_samples, (0.0, 13.5), W, H, win)
    check("long shot: one eased move inside the take", len(segs) == 2 and segs[1]["move"] == "ease", [s.get("move") for s in segs])
    dist = abs(segs[1]["cx"] - segs[0]["cx"])
    check("eased move no faster than the pan speed", segs[1]["ease_s"] >= max(MIN_EASE, dist / PAN_SPEED) - 1e-3,
          f"{dist:.0f} px over {segs[1]['ease_s']} s")

    cuts = [4.0, 9.0]
    det = {t: [face(700)] for t in sample_offsets(0, 4)}
    det.update({t: [] for t in sample_offsets(4, 9)})
    det.update({t: [face(1300)] for t in sample_offsets(9, 12)})
    tr = build_track("synthetic.mp4", W, H, 0.0, 12.0, cuts, det)
    modes = [s["mode"] for s in tr["segments"]]
    check("track: crop / zoom / crop across the cuts", modes == ["crop", "zoom", "crop"], modes)
    check("track: moves at cuts are jumps", [s["move"] for s in tr["segments"]] == ["start", "cut", "cut"])
    check("face_x at t=1 is the face share of the width", face_x(tr, 1.0) == round(700 / W, 4), face_x(tr, 1.0))
    check("crop_for 9:16 at t=1 -> 608:1080:396:0", crop_for(tr, 1.0, 1080, 1920) == "608:1080:396:0", crop_for(tr, 1.0, 1080, 1920))
    sp = crop_for(tr, 10.0, 1080, 960, height_frac=960 / 1080, eye_frac=0.29).split(":")
    check("split crop puts the eyes on the 0.29 line", sp[:2] == ["1080", "960"] and int(sp[3]) == round(clamp(380 - 0.29 * 960, 0, 120)), sp)

    tr2 = build_track("synthetic.mp4", W, H, 0.0, 13.5, [], {t: [f] for t, f in long_samples})
    s2 = tr2["segments"][1]
    mid = position_at(tr2, s2["start"] + s2["ease_s"] / 2)[0]
    check("position glides during the eased move", min(tr2["segments"][0]["cx"], s2["cx"]) < mid < max(tr2["segments"][0]["cx"], s2["cx"]), mid)

    keys = to_punch_in_keys(tr)
    ts = [k["t"] for k in keys]
    check("punch-in keys sorted, a 1 ms step at each cut", ts == sorted(ts) and any(abs(b - a - 0.001) < 1e-6 for a, b in zip(ts, ts[1:])), ts)
    keys2 = to_punch_in_keys(tr2)
    gaps = [b["t"] - a["t"] for a, b in zip(keys2, keys2[1:])]
    check("punch-in keys glide over ease_s for an eased move", any(abs(g - s2["ease_s"]) < 1e-3 for g in gaps), gaps)
    check("punch-in keys have t, cx, cy, w", all({"t", "cx", "cy", "w"} <= set(k) for k in keys))

    # the moving crop expression must parse and render in ffmpeg; the scene-cut finder must see a hard cut
    with tempfile.TemporaryDirectory(prefix="reframe-test-") as tmp:
        clip, out = Path(tmp) / "src.mp4", Path(tmp) / "out.mp4"
        r1 = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=1920x1080:r=30:d=2",
                             "-f", "lavfi", "-i", "color=c=blue:s=1920x1080:r=30:d=2", "-filter_complex",
                             "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-pix_fmt", "yuv420p", str(clip)], capture_output=True)
        cuts_found = detect_cuts(clip, 0.0, 4.0) if r1.returncode == 0 else []
        check("ffmpeg scene cut found at 2.0 s", any(abs(c - 2.0) < 0.1 for c in cuts_found), cuts_found)
        expr = crop_expr(tr2, 1080, 1920, t0=0.0, t1=4.0)
        r2 = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-vf", f"crop={expr},scale=270:480", "-frames:v", "20",
                             str(out)], capture_output=True, text=True)
        size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of",
                               "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip() if r2.returncode == 0 else r2.stderr[-200:]
        check("crop_expr renders in ffmpeg", size == "270,480", size)
    print("reframe self-test: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", choices=["track"])
    ap.add_argument("video", nargs="?", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--aspect", default="9:16")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float)
    ap.add_argument("--faceless", choices=["zoom", "pan"], default="zoom",
                    help="faceless footage: a still centre crop or an eased pan (pages are never cropped: flagged "
                         "needs_vertical)")
    ap.add_argument("--shots", choices=["auto", "ffmpeg"], default="auto", help="auto: footage-engine shots when indexed")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if a.cmd != "track" or not a.video:
        ap.error("usage: reframe.py track <video> [--out track.json]")
    from tools.shared.venv import reexec_in_workspace_venv
    reexec_in_workspace_venv("Vision")
    tr = track(a.video, a.start, a.end, a.aspect, a.faceless, a.shots)
    text = json.dumps(tr, indent=1)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text + "\n")
        print(json.dumps({"out": str(a.out), **tr["counts"], "window": tr["window"], "shots_from": tr["shots_from"]}))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
