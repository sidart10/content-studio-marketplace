#!/usr/bin/env python3
"""Check a talking-head take and its presenter cut-out before any effect is built on them.

    check_take.py <take.mp4> [--cutout take-cutout.webm] [--head head.json] [--json out.json] [--fix]

Four checks, all measured (local, free; OpenCV in the analysis venv):
  ends     stray frames of another shot at either end of the take: a hard cut inside the first or last 10 frames.
           The v8 46 s test take began with 2 frames of a sketchnote page and ended with 3 of another (it was cut from
           the memory video's edit a few frames wide); Sid caught both ("First frame itself is of the wrong video",
           sampler N006, and "the last graphic page is also wrong").
  empty    cut-out frames at either end with almost no presenter in them (the matte of those stray frames).
  count    the take and the cut-out have the same number of frames (an effect mounts both; a drift desyncs them).
  sync     the cut-out shows the same moment as the take: its colour pixels are matched against the take at offsets of
           -15..15 frames. The v8 take's cut-out ran 1 frame late (made from a longer version of the take), so its
           hair edge trailed his head whenever he moved.
  holes    with --head (head_track.py json): per frame, the share of the head oval where the matte is not solid.
           remove-background drops window-lit skin, and any fill behind Sid then shows through his face (sampler
           N010: "my hair is not cut out properly"). Fix with clean_matte.py --head before building fills.
--fix writes <take>.clean.mp4 and <cutout>.clean.webm with every stray frame replaced by the nearest clean one
(frame count and sync kept); the originals are never touched. Exit 1 when ends, empty or count fail.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root


import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(engine_root() / "studio-plugin/lib"))
from tools.shared import venv  # noqa: E402

venv.reexec_in_analysis_venv("cv2")
import numpy as np  # noqa: E402

TW, TH = 36, 64  # thumbnail size: enough to see a cut, cheap to decode
END = 10


def probe(path):
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,r_frame_rate", "-of", "json", str(path)],
                                  capture_output=True, text=True, check=True).stdout)["streams"][0]
    num, _, den = d["r_frame_rate"].partition("/")
    return d["width"], d["height"], float(num) / float(den or 1)


def thumbs(path, alpha=False):
    """Every frame as a small grey (or alpha) thumbnail, decoded once."""
    pre = ["-c:v", "libvpx-vp9"] if alpha else []
    vf = ("alphaextract," if alpha else "") + f"scale={TW}:{TH}:flags=area"
    raw = subprocess.run(["ffmpeg", "-v", "error", *pre, "-i", str(path), "-vf", vf, "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, TH, TW).astype(np.float32)


def stray_ends(fr):
    """Frames at either end that do not belong to the take: each of the first and last END frames is compared with
    the median of clean frames just inside it, so a hard cut and a blend frame into another shot are both caught."""
    d = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))
    base = float(np.median(d)) if len(d) else 0.0
    lim = max(45.0, 15 * base)  # another shot sits 75-105 grey levels off the clean frames; head motion over 10 frames reaches about 25
    n = len(fr)
    if n < 4 * END:
        return [], [], round(base, 2)
    ref0 = np.median(fr[END:2 * END], axis=0)
    ref1 = np.median(fr[n - 2 * END:n - END], axis=0)
    off0 = [i for i in range(END) if np.abs(fr[i] - ref0).mean() > lim]
    off1 = [i for i in range(n - END, n) if np.abs(fr[i] - ref1).mean() > lim]
    # only runs touching the very ends count (a gesture mid-way through the first 10 frames is not a cut)
    start = [i for i in range(END) if all(j in off0 for j in range(i + 1))]
    end = [i for i in range(n - END, n) if all(j in off1 for j in range(i, n))]
    return start, end, round(base, 2)


def sync_offset(take, cutout, span=15):
    """Frames by which the cut-out runs late (+) or early (-) against the take: the cut-out's own colour pixels are
    compared with the take's at each offset, on frames spread through the middle. 0 is in sync."""
    T = thumbs_rgb(take)
    C = thumbs_rgb(cutout, alpha=True)
    m = min(len(T), len(C))
    idx = range(min(200, m // 4), m - min(200, m // 4), max(1, m // 30))
    errs = {}
    for off in range(-span, span + 1):
        e = []
        for i in idx:
            j = i + off
            if 0 <= j < len(C):
                a = C[j][..., 3] > 200
                if a.sum() > 50:
                    e.append(np.abs(T[i][a] - C[j][..., :3][a]).mean())
        if e:
            errs[off] = float(np.mean(e))
    best = min(errs, key=errs.get)
    return best, round(errs[best], 2), round(errs.get(0, float("nan")), 2)


def thumbs_rgb(path, alpha=False):
    pre = ["-c:v", "libvpx-vp9"] if alpha else []
    fmt, ch = ("rgba", 4) if alpha else ("rgb24", 3)
    raw = subprocess.run(["ffmpeg", "-v", "error", *pre, "-i", str(path), "-vf", "scale=54:96:flags=area", "-f", "rawvideo",
                          "-pix_fmt", fmt, "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 96, 54, ch).astype(np.float32)


def empty_ends(al):
    cov = (al > 128).mean(axis=(1, 2))
    med = float(np.median(cov))
    low = cov < 0.25 * med
    start, end = [], []
    for i in range(min(END, len(cov))):
        if not low[i]:
            break
        start.append(i)
    for i in range(len(cov) - 1, max(len(cov) - END, -1), -1):
        if not low[i]:
            break
        end.append(i)
    return start, sorted(end), round(med, 3)


def holes(cutout, head):
    """Per sampled frame of head.json: share of the head oval (hairline to chin, 90% of the face width) where the
    matte alpha is under 128, measured at full resolution on that frame."""
    h = json.loads(Path(head).read_text())
    W, H, fps = probe(cutout)
    sw, sh = W / h.get("width", W), H / h.get("height", H)
    out = []
    for f in h["frames"]:
        if not f.get("face"):
            continue
        x, y, w, hh = [v * s for v, s in zip(f["face"], (sw, sh, sw, sh))]
        top = (f.get("top") or (f["face"][1] - 0.45 * f["face"][3])) * sh
        y0, y1 = top + 0.12 * (y + hh - top), y + hh * 0.95
        raw = subprocess.run(["ffmpeg", "-v", "error", "-c:v", "libvpx-vp9", "-ss", f"{f['t']:.3f}", "-i", str(cutout),
                              "-frames:v", "1", "-vf", "alphaextract", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                             capture_output=True).stdout
        if len(raw) < W * H:
            continue
        a = np.frombuffer(raw[:W * H], np.uint8).reshape(H, W)
        yy, xx = np.mgrid[0:H, 0:W]
        cx, cy, rx, ry = x + w / 2, (y0 + y1) / 2, w * 0.45, (y1 - y0) / 2
        oval = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1
        out.append({"t": f["t"], "hole_share": round(float((a[oval] < 128).mean()), 4)})
    return out


def clean_copy(src, dst, bad, alpha=False, shift=0, length=None):
    """Copy with every frame in `bad` replaced by the nearest good frame. With shift/length (a cut-out), output frame
    i is source frame i + shift, and the copy has exactly `length` frames (the take's), so the two play in sync."""
    W, H, fps = probe(src)
    n_bad = set(bad)
    pre = ["-c:v", "libvpx-vp9"] if alpha else []
    pix = "rgba" if alpha else "rgb24"
    ch = 4 if alpha else 3
    dec = subprocess.Popen(["ffmpeg", "-v", "error", *pre, "-i", str(src), "-f", "rawvideo", "-pix_fmt", pix, "-"], stdout=subprocess.PIPE)
    frames = []
    size = W * H * ch
    while True:
        b = dec.stdout.read(size)
        if len(b) < size:
            break
        frames.append(b)
    dec.wait()
    if shift or length:
        n = length or len(frames)
        frames = [frames[min(max(i + shift, 0), len(frames) - 1)] for i in range(n)]
    good = [i for i in range(len(frames)) if i not in n_bad]
    enc_args = (["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "16", "-row-mt", "1", "-auto-alt-ref", "0"] if alpha
                else ["-c:v", "libx264", "-crf", "14", "-preset", "slow", "-g", "30", "-pix_fmt", "yuv420p"])
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", pix, "-s", f"{W}x{H}", "-r", f"{fps}",
                            "-i", "-", *enc_args, str(dst)], stdin=subprocess.PIPE)
    for i in range(len(frames)):
        j = i if i not in n_bad else min(good, key=lambda g: abs(g - i))
        enc.stdin.write(frames[j])
    enc.stdin.close()
    enc.wait()


def clean_name(path):
    """take.mp4 -> take.clean.mp4 (a trailing .orig backup suffix is dropped first: take.mp4.orig -> take.clean.mp4)."""
    name = path.name[:-5] if path.name.endswith(".orig") else path.name
    stem, dot, ext = name.rpartition(".")
    return path.with_name(f"{stem}.clean.{ext}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("take", type=Path)
    ap.add_argument("--cutout", type=Path)
    ap.add_argument("--head", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--fix", action="store_true")
    a = ap.parse_args()
    rep, fail = {"take": str(a.take)}, []
    fr = thumbs(a.take)
    s0, s1, base = stray_ends(fr)
    rep["frames"] = len(fr)
    rep["ends"] = {"stray_start": s0, "stray_end": s1, "median_change": base}
    if s0 or s1:
        fail.append(f"stray frames of another shot: start {s0}, end {s1}")
    if a.cutout:
        al = thumbs(a.cutout, alpha=True)
        e0, e1, med = empty_ends(al)
        rep["cutout"] = {"frames": len(al), "empty_start": e0, "empty_end": e1, "median_coverage": med}
        if e0 or e1:
            fail.append(f"cut-out frames with no presenter: start {e0}, end {e1}")
        if abs(len(al) - len(fr)) > 1:
            fail.append(f"frame counts differ: take {len(fr)}, cut-out {len(al)}")
        off, e_best, e_zero = sync_offset(a.take, a.cutout)
        rep["sync"] = {"cutout_late_frames": off, "error_at_best": e_best, "error_in_sync": e_zero}
        if off != 0 and e_best < 0.7 * e_zero:
            fail.append(f"the cut-out runs {abs(off)} frame(s) {'late' if off > 0 else 'early'} against the take "
                        f"(colour error {e_best} at that offset, {e_zero} in sync)")
        if a.head:
            hs = holes(a.cutout, a.head)
            shares = [x["hole_share"] for x in hs]
            rep["holes"] = {"samples": len(hs), "median": round(float(np.median(shares)), 4) if shares else None,
                            "max": max(shares) if shares else None,
                            "over_2pct": [x["t"] for x in hs if x["hole_share"] > 0.02]}
    if a.fix and fail:
        bad_take = s0 + s1
        dst = clean_name(a.take)
        clean_copy(a.take, dst, bad_take)
        rep["fixed_take"] = str(dst)
        if a.cutout:
            cdst = clean_name(a.cutout)
            off = rep.get("sync", {}).get("cutout_late_frames", 0) if "sync" in rep and any("runs" in f for f in fail) else 0
            # in the take's frame numbers: cut-out frame i + off shows take frame i
            bad_cut = sorted(set(i - off for i in rep["cutout"]["empty_start"] + rep["cutout"]["empty_end"]) | set(bad_take))
            clean_copy(a.cutout, cdst, bad_cut, alpha=True, shift=off, length=len(fr))
            rep["fixed_cutout"] = str(cdst)
    rep["problems"] = fail
    out = json.dumps(rep, indent=1)
    if a.json:
        a.json.write_text(out)
    print(out)
    sys.exit(1 if fail and not a.fix else 0)


if __name__ == "__main__":
    main()
