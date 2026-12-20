#!/usr/bin/env python3
"""Loop seam check: does the end of a piece flow straight back into its start? Free, local.

    python3 tools/motion/runtime/seam.py render VIDEO [--kind graphic|short] [--period-frames N] [--json OUT]
    python3 tools/motion/runtime/seam.py --self-test
    from tools.motion.runtime.seam import render_seam, audio_seam, compare_states, structure_similarity

A loop plays its last frame and then its first, so the join must look like any other step of the piece. Two levels:

- Pre-render, exact (HTML graphics): `compare_states` takes element states that probe.js measured at 0, one frame,
  L minus one frame and L (the loop length) and flags a jump (state at L differs from state at 0) or a change of speed
  across the seam. probe.py `check_seam` calls it for a spec with `loop`.
- Render-level (any mp4 or mov): `render_seam` compares the last frame with the first on small grey frames against the
  ordinary frame-to-frame steps around the seam, plus their shapes (`structure_similarity`); `audio_seam` checks the
  sound does not fade or drop to silence at the end, jump in level, or click at the join.

Why it exists: Sid, 2026-10-22, after the @N01ennn "Turn Opus 5.5 Into a Studio" study ("frame 0 and the frame
exactly one loop later must be pixel-identical"): loop Shorts and looping graphics are wanted so auto-replay keeps
viewers watching. The one earlier loop Short (memory video s01-not-learning) was broken by an end card nobody checked.

Flags use the motion-probe shape plus a fix line: {check, severity: block|review|info, detail, fix, ...}. Thresholds
are marked with how they were set; recalibrate them on real pairs, never loosen one to pass a piece.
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

if __name__ == "__main__":
    sys.path.insert(0, str(repo_root()))
    from tools.shared.venv import reexec_in_workspace_venv

    reexec_in_workspace_venv("numpy")

try:  # render-level checks need numpy (the workspace .venv); compare_states does not
    import numpy as np  # noqa: E402
except ImportError:  # pragma: no cover
    np = None

# ---------------------------------------------------------------- thresholds
# Pre-render state comparison (exact; float noise only). Set from the article's "pixel-identical" rule with room for
# sin(2*pi) rounding: a position or size one pixel apart, an opacity 0.02 apart, a matrix scale/rotation term 0.005.
STATE_PX, STATE_OP, STATE_M, STATE_CANVAS = 1.0, 0.02, 0.005, 2.0
# speed across the seam: the step 0 -> 1f against the step L-1f -> L, measured on element centres (a spinning box's
# bounds widen and narrow symmetrically, so its left edge seems to reverse at the seam; its centre does not). The
# difference of the two steps is the second difference across the seam; smooth motion has one about as big as the
# second differences just inside the loop (from 2f and L-2f), a kink has one many times bigger. Calibrated 2026-10-22:
# a 4 s ring spinning 3 degrees a frame passes; out power2.out and back power2.in (a 20 px kink) blocks.
VEL_PX_MIN, VEL_REL, VEL_OP, VEL_M, VEL_CURVE = 1.0, 0.25, 0.02, 0.003, 3.0

# Render-level, mean absolute difference of grey frames (0..255). A graphic is exact by construction; a Short is a
# live take, so it gets slack. Calibrated 2026-10-22:
# - graphic, on the self-test fixtures: a good 4 s loop's seam 3.69 against steps 3.85 (p90 4.03); a 3 s period in
#   4 s jumps 125.9 against steps 5.2; the first frame repeated at the end steps 0.40 against 3.85.
# - short, on the memory video's s01-not-learning body (54x96 grey): Sid's face against his face 1-28 s later (same
#   framing, head, hands and captions moved) 21.8-45.9, shapes 0.61-0.79; its real end (a drawn page) into its
#   opening face 78.6, shapes 0.505; the posted master (end card into face) 75.7, shapes 0.42. Same framing at the join
#   therefore reads under ~46, another shot over ~75: review over 35, fail over 55.
GRAPHIC = {"w": 64, "jump_rel": 1.5, "jump_abs": 1.0, "stall_rel": 0.25, "stall_min_step": 2.0, "struct_drop": 0.10}
SHORT = {"w": 54, "h": 96, "review": 35.0, "fail": 55.0, "review_rel": 4.0, "struct_review": 0.55}
PERIOD_REPEAT = 1.0  # a whole-period repeat may only differ by codec noise
# Audio, dBFS over 0.30 s windows
AUDIO_WIN, AUDIO_PRE_OFFSET = 0.30, 1.0
FADE_DB, SILENT_DB, LIVE_DB, LEVEL_JUMP_DB = 9.0, -50.0, -40.0, 6.0
CLICK_ABS, CLICK_REL = 0.1, 8.0
CALIBRATION: dict = {}  # the self-test fills it with the fixture measurements, to compare with the comments above

FIX = {
    "loop-length-mismatch": "make the timeline exactly loop.length_s long (no head or tail handle on a loop)",
    "loop-seam-jump": "every repeating motion's period must divide loop.length_s: repeat = L/period - 1, or drive it "
                      "from phase = 2*pi*k*t/L; anything one-shot must be back at its frame-0 state by L",
    "loop-seam-velocity": "no power*.out/in across the seam: use sine.inOut or ease none on periodic tweens, or bring "
                          "every element to rest at the seam (a cycle loop)",
    "seam_jump": "the last frame does not lead into the first: match the end to the start (same framing, zoom and "
                 "graphic state) or fix the period so it divides the length",
    "seam_stall": "the last frame repeats the first, so the loop holds one frame: render frames 0..N-1, not 0..N",
    "seam_structure": "the shapes in the last frame are not the shapes in the first: end on the opening's layout",
    "period_repeat": "frames one period apart differ: a motion's period does not divide the loop",
    "audio_fades_out": "a loop must not fade out: drop the end fade (mix --loop, add_music_bed.py --loop)",
    "audio_silent_end": "the loop ends in silence while it starts with sound: trim the tail pause or carry the bed",
    "audio_level_jump": "end and start levels differ: match the bed level at both ends",
    "audio_click": "the waveform jumps at the join: cut on a zero crossing or add a 10 ms crossfade at both ends",
}


def flag(check, severity, detail, **extra):
    return {"check": check, "severity": severity, "detail": detail, "fix": FIX.get(check, ""), **extra}


# ---------------------------------------------------------------- shape similarity (moved from mmg.py 2026-10-22)
def _as_image(x):
    from PIL import Image
    if isinstance(x, (str, Path)):
        return Image.open(x)
    if isinstance(x, np.ndarray):
        return Image.fromarray(x.astype(np.uint8))
    return x


def _edge_mask(src, w=96):
    """Greyscale edge map of a still (alpha over mid grey), dilated a pixel, kept above its 85th percentile: the shapes
    without their colours. None for a near-blank still. `src` is a path, a PIL image or a 2-D uint8 array."""
    from PIL import Image, ImageFilter, ImageOps
    im = _as_image(src).convert("RGBA")
    bg = Image.new("RGBA", im.size, (128, 128, 128, 255))
    bg.alpha_composite(im)
    g = ImageOps.grayscale(bg.convert("RGB"))
    g = g.resize((w, max(1, round(w * g.height / g.width))), Image.LANCZOS)
    e = g.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))
    hist, n = e.histogram(), g.width * g.height
    acc, thr = 0, 255
    for v in range(256):
        acc += hist[v]
        if acc >= 0.85 * n:
            thr = v
            break
    thr = max(thr, 8)
    m = e.point(lambda v: 255 if v > thr else 0)
    return m if m.histogram()[255] >= 0.01 * n else None


def structure_similarity(a, b, w=96):
    """How much two stills share their shapes, 0..1: the F-score of their edge masks with a one-pixel tolerance (the
    same edge sits a pixel apart on a light and a dark ground). None when both are near blank."""
    from PIL import ImageChops, ImageFilter
    ma, mb = _edge_mask(a, w), _edge_mask(b, w)
    if ma is None and mb is None:
        return None
    if ma is None or mb is None or ma.size != mb.size:
        return 0.0
    na, nb = ma.histogram()[255], mb.histogram()[255]
    pa = ImageChops.multiply(ma, mb.filter(ImageFilter.MaxFilter(3))).histogram()[255] / na
    pb = ImageChops.multiply(mb, ma.filter(ImageFilter.MaxFilter(3))).histogram()[255] / nb
    return 2 * pa * pb / (pa + pb) if pa + pb else 0.0


# ---------------------------------------------------------------- pre-render: element states from probe.js
def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def compare_states(s0: dict, s1: dict, sLm1: dict, sL: dict, fps: float, s2: dict | None = None,
                   sLm2: dict | None = None) -> list[dict]:
    """Flags for a loop whose element states at 0, 1 frame, L-1 frame and L (and optionally 2 frames and L-2 frames,
    for the curvature allowance) are given as
    {path: {rect: [x, y, w, h], op, m: [a, b, c, d, e, f], color, bg, text, svg, canvas16: [256 greys]}}.
    The state at L must equal the state at 0 (loop-seam-jump) and the step into L must match the step out of 0
    (loop-seam-velocity). Elements invisible at both ends are ignored."""
    out = []
    for path in sorted(set(s0) | set(sL)):
        a, b = s0.get(path), sL.get(path)
        op_a = _num((a or {}).get("op")) or 0.0
        op_b = _num((b or {}).get("op")) or 0.0
        if a is None or b is None:
            if max(op_a, op_b) > STATE_OP:
                out.append(flag("loop-seam-jump", "block", f"{path} is on screen at only one end of the loop",
                                element=path))
            continue
        if max(op_a, op_b) <= STATE_OP:
            continue
        diffs = []
        ra, rb = a.get("rect") or [0, 0, 0, 0], b.get("rect") or [0, 0, 0, 0]
        dpos = max(abs(ra[0] - rb[0]), abs(ra[1] - rb[1]))
        dsize = max(abs(ra[2] - rb[2]), abs(ra[3] - rb[3]))
        if dpos > STATE_PX:
            diffs.append(f"moved {dpos:.1f} px")
        if dsize > STATE_PX:
            diffs.append(f"resized {dsize:.1f} px")
        if abs(op_a - op_b) > STATE_OP:
            diffs.append(f"opacity {op_a:.2f} -> {op_b:.2f}")
        ma, mb = a.get("m"), b.get("m")
        if ma and mb:
            dm = max(abs(ma[i] - mb[i]) for i in range(4))
            dt = max(abs(ma[4] - mb[4]), abs(ma[5] - mb[5]))
            if dm > STATE_M:
                diffs.append(f"scale/rotation term {dm:.3f}")
            if dt > STATE_PX:
                diffs.append(f"translate {dt:.1f} px")
        for key in ("color", "bg", "text", "svg"):
            if (a.get(key) or "") != (b.get(key) or ""):
                diffs.append(f"{key} differs")
        ca, cb = a.get("canvas16"), b.get("canvas16")
        if ca and cb and len(ca) == len(cb):
            dc = sum(abs(float(x) - float(y)) for x, y in zip(ca, cb)) / len(ca)
            if dc > STATE_CANVAS:
                diffs.append(f"canvas {dc:.1f}/255")
        if diffs:
            out.append(flag("loop-seam-jump", "block", f"{path} at L is not its frame-0 state: " + ", ".join(diffs),
                            element=path))
            continue
        # speed across the seam
        p1, pm = s1.get(path), sLm1.get(path)
        if not p1 or not pm:
            continue
        p2, pm2 = (s2 or {}).get(path), (sLm2 or {}).get(path)

        def cen(st, i):
            r = (st or {}).get("rect")
            return None if not r else r[i] + r[i + 2] / 2

        for i, axis in ((0, "x"), (1, "y")):
            c0, c1, cm, cl = cen(a, i), cen(p1, i), cen(pm, i), cen(b, i)
            v0, vl = c1 - c0, cl - cm
            curve = 0.0
            c2, cm2 = cen(p2, i), cen(pm2, i)
            if c2 is not None and cm2 is not None:
                curve = max(abs(c2 - 2 * c1 + c0), abs(cl - 2 * cm + cm2))
            lim = max(VEL_PX_MIN, VEL_REL * max(abs(v0), abs(vl)), VEL_CURVE * curve)
            if abs(v0 - vl) > lim:
                out.append(flag("loop-seam-velocity", "block",
                                f"{path} moves {vl:+.1f} px/frame on {axis} into the seam and {v0:+.1f} out of it",
                                element=path))
                break
        v0, vl = (_num(p1.get("op")) or 0) - op_a, op_b - (_num(pm.get("op")) or 0)
        if abs(v0 - vl) > VEL_OP:
            out.append(flag("loop-seam-velocity", "block",
                            f"{path} opacity changes {vl:+.3f}/frame into the seam and {v0:+.3f} out of it",
                            element=path))
        m1, mm = p1.get("m"), pm.get("m")
        if ma and mb and m1 and mm:
            dv = max(abs((m1[i] - ma[i]) - (mb[i] - mm[i])) for i in range(4))
            m2, mm2 = (p2 or {}).get("m"), (pm2 or {}).get("m")
            curve = max((max(abs(m2[i] - 2 * m1[i] + ma[i]), abs(mb[i] - 2 * mm[i] + mm2[i])) for i in range(4)),
                        default=0.0) if m2 and mm2 else 0.0
            if dv > max(VEL_M, VEL_CURVE * curve):
                out.append(flag("loop-seam-velocity", "block",
                                f"{path} scales or turns at a different speed either side of the seam ({dv:.4f}/frame)",
                                element=path))
    return out


# ---------------------------------------------------------------- render level
def probe_video(video) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,r_frame_rate,sample_aspect_ratio,nb_frames",
                        "-show_entries", "format=duration", "-of", "json", str(video)],
                       capture_output=True, text=True)
    info = json.loads(r.stdout or "{}")
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    num, _, den = (v.get("r_frame_rate") or "30/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 30.0
    return {"w": v.get("width"), "h": v.get("height"), "fps": fps, "sar": v.get("sample_aspect_ratio"),
            "duration_s": float(info.get("format", {}).get("duration") or 0),
            "has_audio": any(s.get("codec_type") == "audio" for s in info.get("streams", []))}


def _decode(video, args, w, h):
    raw = subprocess.run(["ffmpeg", "-v", "error", *args[0], "-i", str(video), *args[1],
                          "-vf", f"scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    n = len(raw) // (w * h)
    return np.frombuffer(raw[: n * w * h], np.uint8).reshape(n, h, w).astype(np.float32)


def head_tail_frames(video, n=12, w=64, h=None, info=None):
    """(head, tail): the first and last n frames as grey arrays at w x h (h keeps the aspect, even)."""
    info = info or probe_video(video)
    if h is None:
        h = max(2, int(round(w * (info["h"] or 9) / (info["w"] or 16) / 2)) * 2)
    head = _decode(video, ([], ["-frames:v", str(n)]), w, h)
    back = (n + 6) / (info["fps"] or 30)
    tail = _decode(video, (["-sseof", f"-{back:.3f}"], []), w, h)[-n:]
    return head, tail


def mad(a, b) -> float:
    return float(np.mean(np.abs(a - b)))


def render_seam(video, kind: str = "graphic", period_frames: int | None = None, n: int = 12) -> dict:
    """Does the rendered file's last frame lead into its first like any other step? {passed, metrics, flags}."""
    info = probe_video(video)
    if kind == "short":
        head, tail = head_tail_frames(video, n, SHORT["w"], SHORT["h"], info)
    else:
        head, tail = head_tail_frames(video, n, GRAPHIC["w"], None, info)
    flags = []
    if len(head) < 3 or len(tail) < 3:
        return {"passed": False, "metrics": {}, "flags": [flag("seam_jump", "block", "too few frames to judge")]}
    d_seam = mad(tail[-1], head[0])
    steps = [mad(tail[i], tail[i + 1]) for i in range(len(tail) - 1)] + \
            [mad(head[i], head[i + 1]) for i in range(len(head) - 1)]
    med, hi = float(np.median(steps)), float(np.percentile(steps, 90))
    s_seam = structure_similarity(tail[-1], head[0])
    s_nb = [structure_similarity(tail[i], tail[i + 1]) for i in range(len(tail) - 4, len(tail) - 1)] + \
           [structure_similarity(head[i], head[i + 1]) for i in range(3)]
    s_nb = [s for s in s_nb if s is not None]
    s_med = float(np.median(s_nb)) if s_nb else None
    m = {"seam_diff": round(d_seam, 2), "step_median": round(med, 2), "step_p90": round(hi, 2),
         "seam_shapes": None if s_seam is None else round(s_seam, 3),
         "step_shapes": None if s_med is None else round(s_med, 3), "frames": n, "kind": kind,
         "duration_s": round(info["duration_s"], 3), "fps": info["fps"]}
    if kind == "short":
        lim = max(SHORT["review_rel"] * med, SHORT["review"])
        if d_seam > SHORT["fail"]:
            flags.append(flag("seam_jump", "block", f"the end jumps {d_seam:.1f} into the start (fail over "
                              f"{SHORT['fail']:.0f}; the same framing reads under ~46, another shot over ~75)"))
        elif d_seam > lim:
            flags.append(flag("seam_jump", "review", f"the end differs {d_seam:.1f} from the start (steps "
                              f"{med:.1f}; review over {lim:.1f}): watch the join"))
        if s_seam is not None and s_seam < SHORT["struct_review"]:
            flags.append(flag("seam_structure", "review", f"shapes at the join match {s_seam:.2f} "
                              f"(review under {SHORT['struct_review']})"))
    else:
        lim = max(GRAPHIC["jump_rel"] * hi, GRAPHIC["jump_abs"])
        if d_seam > lim:
            flags.append(flag("seam_jump", "block", f"the last frame differs {d_seam:.2f} from the first; the "
                              f"steps around it are {med:.2f} (p90 {hi:.2f}, limit {lim:.2f})"))
        elif med > GRAPHIC["stall_min_step"] and d_seam < GRAPHIC["stall_rel"] * med:
            flags.append(flag("seam_stall", "review", f"the join barely changes ({d_seam:.2f}) while the piece moves "
                              f"{med:.2f} a frame: the first frame is probably repeated at the end"))
        if s_seam is not None and s_med is not None and s_seam < s_med - GRAPHIC["struct_drop"]:
            flags.append(flag("seam_structure", "block", f"shapes at the join match {s_seam:.2f} against "
                              f"{s_med:.2f} for ordinary steps"))
    if period_frames and info["fps"] and info["duration_s"] * info["fps"] >= period_frames + 5:
        ws = GRAPHIC["w"]
        hs = max(2, int(round(ws * (info["h"] or 9) / (info["w"] or 16) / 2)) * 2)
        a = _decode(video, ([], ["-frames:v", "5"]), ws, hs)
        b = _decode(video, (["-ss", f"{period_frames / info['fps']:.4f}"], ["-frames:v", "5"]), ws, hs)
        k = min(len(a), len(b))
        rep = max(mad(a[i], b[i]) for i in range(k)) if k else 99.0
        m["period_repeat"] = round(rep, 2)
        if rep > PERIOD_REPEAT:
            flags.append(flag("period_repeat", "block", f"frames {period_frames} apart differ {rep:.2f} "
                              f"(limit {PERIOD_REPEAT})"))
    return {"passed": not any(f["severity"] == "block" for f in flags), "metrics": m, "flags": flags}


def _db(x) -> float:
    if x.size == 0:
        return -120.0
    r = float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
    return 20 * math.log10(r) if r > 1e-6 else -120.0


def audio_seam(video, kind: str = "graphic", sr: int = 16000) -> dict:
    """Does the sound carry across the join? A video with no audio stream passes with a note."""
    info = probe_video(video)
    if not info["has_audio"]:
        return {"passed": True, "metrics": {"audio": "none"}, "flags": []}
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw[: len(raw) // 4 * 4], np.float32)
    win, pre = int(AUDIO_WIN * sr), int(AUDIO_PRE_OFFSET * sr)
    if x.size < pre + win:
        return {"passed": True, "metrics": {"audio": "too short"}, "flags": []}
    end, start, before = _db(x[-win:]), _db(x[:win]), _db(x[-pre - win:-pre])
    tail = x[-int(0.01 * sr):]
    step = float(np.median(np.abs(np.diff(tail)))) if tail.size > 2 else 0.0
    jump = float(abs(x[-1] - x[0]))
    m = {"end_db": round(end, 1), "start_db": round(start, 1), "pre_db": round(before, 1),
         "join_jump": round(jump, 3), "tail_step": round(step, 4)}
    flags = []
    if end < before - FADE_DB and end < start - FADE_DB:
        flags.append(flag("audio_fades_out", "block", f"the sound falls to {end:.0f} dB at the end from {before:.0f} "
                          f"a second before, and the start is {start:.0f} dB"))
    elif end < SILENT_DB and start > LIVE_DB:
        flags.append(flag("audio_silent_end", "block", f"the end is silent ({end:.0f} dB) and the start is not "
                          f"({start:.0f} dB)"))
    if abs(end - start) > LEVEL_JUMP_DB and not flags:
        flags.append(flag("audio_level_jump", "review", f"end {end:.0f} dB against start {start:.0f} dB"))
    if jump > CLICK_ABS and jump > CLICK_REL * max(step, 1e-4):
        flags.append(flag("audio_click", "review", f"the waveform jumps {jump:.2f} at the join "
                          f"(the samples before it step {step:.3f})"))
    return {"passed": not any(f["severity"] == "block" for f in flags), "metrics": m, "flags": flags}


def check(video, kind: str = "graphic", period_frames: int | None = None) -> dict:
    """Picture and sound together, as one report."""
    p, a = render_seam(video, kind, period_frames), audio_seam(video, kind)
    flags = p["flags"] + a["flags"]
    return {"schema": "loop-seam.v1", "video": str(video), "kind": kind, "passed": p["passed"] and a["passed"],
            "picture": p["metrics"], "audio": a["metrics"], "flags": flags,
            "counts": {s: sum(f["severity"] == s for f in flags) for s in ("block", "review", "info")}}


# ---------------------------------------------------------------- self-test
def _fixture(path, period, dur=4.0, extra_frame=False, audio=None):
    """A 128x72 scrolling sine whose motion repeats every `period` seconds; `audio`: good | fade | click | None."""
    frames = int(round(dur * 30)) + (1 if extra_frame else 0)
    vf = f"geq=lum='128+100*sin(2*PI*(X/W+T/{period}))':cb=128:cr=128,format=yuv420p"
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=gray:s=128x72:r=30:d={frames / 30:.4f}"]
    if audio:
        f = 440.0 if audio != "click" else 440.125
        cmd += ["-f", "lavfi", "-i", f"aevalsrc='0.5*cos(2*PI*{f}*t)':s=48000:d={frames / 30:.4f}"]
    cmd += ["-vf", vf, "-frames:v", str(frames), "-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p"]
    if audio:
        cmd += ["-af", f"afade=t=out:st={dur - 1:.2f}:d=1"] if audio == "fade" else []
        cmd += ["-c:a", "pcm_s16le", "-shortest"]
    cmd += [str(path)]
    subprocess.run(cmd, check=True)


def self_test() -> int:
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print(json.dumps({"self_test": "skip", "why": "ffmpeg missing"}))
        return 0
    results = []

    def ok(name, cond, info=""):
        results.append((name, bool(cond), info))

    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        _fixture(t / "good.mov", 4.0, audio="good")
        _fixture(t / "bad.mov", 3.0, audio="fade")
        _fixture(t / "stall.mov", 4.0, extra_frame=True)
        _fixture(t / "click.mov", 4.0, audio="click")
        _fixture(t / "twice.mov", 4.0, dur=8.0)
        g, b, s = render_seam(t / "good.mov"), render_seam(t / "bad.mov"), render_seam(t / "stall.mov")
        CALIBRATION.update(good=g["metrics"], bad=b["metrics"], stall=s["metrics"])
        ok("good loop passes", g["passed"] and not g["flags"], g)
        ok("wrong period fails seam_jump", any(f["check"] == "seam_jump" for f in b["flags"]) and not b["passed"], b)
        ok("repeated first frame is a stall", any(f["check"] == "seam_stall" for f in s["flags"]), s)
        tw = render_seam(t / "twice.mov", period_frames=120)
        ok("two whole periods repeat", tw["passed"] and tw["metrics"].get("period_repeat", 9) <= PERIOD_REPEAT, tw)
        bp = render_seam(t / "twice.mov", period_frames=90)
        ok("a wrong period_frames fails period_repeat", any(f["check"] == "period_repeat" for f in bp["flags"]), bp)
        ag, af, ac = audio_seam(t / "good.mov"), audio_seam(t / "bad.mov"), audio_seam(t / "click.mov")
        ok("steady sound passes", ag["passed"] and not ag["flags"], ag)
        ok("fade-out fails", any(f["check"] == "audio_fades_out" for f in af["flags"]), af)
        ok("half-cycle join clicks", any(f["check"] == "audio_click" for f in ac["flags"]), ac)
        ok("no audio stream passes", audio_seam(t / "stall.mov")["passed"])
        sh = render_seam(t / "good.mov", kind="short")
        ok("short mode passes a good loop", sh["passed"], sh)
        rep = check(t / "bad.mov")
        ok("flags carry a fix line", all(f.get("fix") for f in rep["flags"]) and rep["flags"], rep["flags"])

    # pre-render state comparison
    def st(x, op=1.0, sc=1.0, text="A"):
        return {"#a": {"rect": [x, 10, 50, 20], "op": op, "m": [sc, 0, 0, sc, 0, 0], "color": "rgb(0,0,0)",
                       "bg": "", "text": text, "svg": "", "canvas16": None}}

    ok("equal ends, equal speed: clean", not compare_states(st(0), st(2), st(-2), st(0), 30))
    ok("end displaced: jump", [f["check"] for f in compare_states(st(0), st(2), st(38), st(40), 30)]
       == ["loop-seam-jump"])
    ok("text changes: jump", any("text differs" in f["detail"]
                                  for f in compare_states(st(0), st(0), st(0, text="B"), st(0, text="B"), 30)))
    ok("eases to rest into the seam, leaves fast: velocity",
       [f["check"] for f in compare_states(st(0), st(6), st(0), st(0), 30)] == ["loop-seam-velocity"])
    def spin(deg, cx=200):  # a 100 px box spinning: its bounds widen symmetrically, its centre stays put
        th = math.radians(deg)
        half = 50 * (abs(math.cos(th)) + abs(math.sin(th)))
        return {"#r": {"rect": [cx - half, 100 - half, 2 * half, 2 * half], "op": 1.0,
                       "m": [math.cos(th), math.sin(th), -math.sin(th), math.cos(th), 0, 0], "color": "", "bg": "",
                       "text": "", "svg": "", "canvas16": None}}
    ok("a spinning box loops cleanly (centre, not the left edge)",
       not compare_states(spin(0), spin(3), spin(357), spin(360), 30, spin(6), spin(354)),
       compare_states(spin(0), spin(3), spin(357), spin(360), 30, spin(6), spin(354)))
    ok("invisible at both ends: ignored", not compare_states(st(0, op=0), st(0, op=0), st(9, op=0), st(40, op=0), 30))
    ok("element missing at L while visible: jump", compare_states(st(0), st(0), {}, {}, 30)[0]["check"]
       == "loop-seam-jump")
    ok("structure_similarity takes arrays", structure_similarity(np.zeros((40, 64)), np.zeros((40, 64))) is None)

    bad = [(n, i) for n, c, i in results if not c]
    print(json.dumps({"self_test": "pass" if not bad else "fail", "checks": len(results),
                      "failed": [n for n, _ in bad], "calibration": CALIBRATION,
                      **({"detail": {n: i for n, i in bad}} if bad else {})}, indent=1, default=str))
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("render", help="check a rendered file's loop seam (picture and sound)")
    r.add_argument("video", type=Path)
    r.add_argument("--kind", choices=("graphic", "short"), default="graphic")
    r.add_argument("--period-frames", type=int)
    r.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if a.cmd != "render":
        ap.error("render VIDEO or --self-test")
    rep = check(a.video, a.kind, a.period_frames)
    text = json.dumps(rep, indent=1)
    if a.json:
        a.json.write_text(text + "\n")
    print(text)
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
