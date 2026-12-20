#!/usr/bin/env python3
"""Clean a presenter cut-out before putting a new background behind it.

    clean_matte.py <cutout.webm> --out <cutout-clean.webm> [--min-share 0.02] [--head head.json --take take.mp4]

`npx hyperframes remove-background` leaves stray specks of the old background (window glints beside the hair on
the twin take, 2026-10-19) and, on blown-out skin, holes in the face (memory-video test, 2026-10-18). Over the
original room nobody sees them; over a designed background they show. Per frame: keep the presenter's silhouette
(connected parts at least --min-share of the largest one, so a raised hand survives), drop every smaller speck,
fill holes inside the silhouette, keep the soft hair edges. Re-encodes VP9 with alpha at the same fps.
Local and free (OpenCV in the analysis venv).

--head (head_track.py json) with --take: the face is made solid frame by frame. A hole at the edge of the face (a
window-lit cheek or temple) is not enclosed by the body, so the hole fill above misses it, and every fill behind Sid
then shows through his face (sampler v03 N010: green through his cheek on the Telegram skin). Each frame's head oval
(hairline to chin, 92% of the face width; face boxes interpolated between head_track samples, so it follows him) is
set solid, and its colour comes from the take itself, because the cut-out holds no usable colour where it dropped
skin. The take is scaled to the cut-out's size; use a take and cut-out that pass check_take.py (same frame count, in
sync).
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
try:
    import cv2  # noqa: E402
except ImportError:  # pragma: no cover - optional [media] extra
    cv2 = None
import numpy as np  # noqa: E402


def head_ovals(head_json, W, H, fps):
    """frame number -> (cx, cy, rx, ry) of the head oval in cut-out pixels, interpolated between head_track samples."""
    h = json.loads(Path(head_json).read_text())
    sw, sh = W / h.get("width", W), H / h.get("height", H)
    pts = []
    for f in h["frames"]:
        if f.get("face"):
            x, y, w, hh = f["face"]
            top = f.get("top") or (y - 0.45 * hh)
            y0, y1 = top + 0.12 * (y + hh - top), y + hh * 0.95
            pts.append((f["t"], (x + w / 2) * sw, (y0 + y1) / 2 * sh, w * 0.46 * sw, (y1 - y0) / 2 * sh))
    if not pts:
        return lambda i: None
    ts = np.array([p[0] for p in pts])
    cols = np.array([p[1:] for p in pts])

    def at(i):
        t = i / fps
        if t < ts[0] - 0.5 or t > ts[-1] + 0.5:
            return None
        return tuple(float(np.interp(t, ts, cols[:, k])) for k in range(4))
    return at


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cutout", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--min-share", type=float, default=0.02)
    ap.add_argument("--head", type=Path, help="head_track.py json: make each frame's head oval solid")
    ap.add_argument("--take", type=Path, help="the take, for the colour inside the head oval (needed with --head)")
    a = ap.parse_args()
    if a.head and not a.take:
        sys.exit("--head needs --take (the colour for the filled face comes from the take)")
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                    "stream=width,height,r_frame_rate", "-of", "json", str(a.cutout)],
                                   capture_output=True, text=True, check=True).stdout)["streams"][0]
    W, H, fps = pr["width"], pr["height"], pr["r_frame_rate"]
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-c:v", "libvpx-vp9", "-i", str(a.cutout), "-f", "rawvideo",
                            "-pix_fmt", "rgba", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
                            "-r", fps, "-i", "-", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "16",
                            "-row-mt", "1", "-auto-alt-ref", "0", str(a.out)], stdin=subprocess.PIPE)
    n, dropped, filled = 0, 0, 0
    size = W * H * 4
    ovals, tdec, solid_px = None, None, 0
    if a.head:
        fps_f = float(fps.split("/")[0]) / float(fps.split("/")[1]) if "/" in fps else float(fps)
        ovals = head_ovals(a.head, W, H, fps_f)
        tdec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(a.take), "-vf", f"scale={W}:{H}:flags=lanczos",
                                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        f = np.frombuffer(buf, np.uint8).reshape(H, W, 4).copy()
        alpha = f[..., 3]
        solid = (alpha > 128).astype(np.uint8)
        cnt, lab, stats, _ = cv2.connectedComponentsWithStats(solid, 8)
        if cnt > 1:
            areas = stats[1:, cv2.CC_STAT_AREA]
            keep_ids = 1 + np.flatnonzero(areas >= a.min_share * areas.max())
            body = np.isin(lab, keep_ids)
            # soft edges belong to the body when they touch it; specks far from it go
            near = cv2.dilate(body.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
            speck = (alpha > 0) & ~near
            dropped += int(speck.sum() > 0)
            alpha[speck] = 0
            # holes: background-coloured pockets fully enclosed by the body
            inv = (~body).astype(np.uint8)
            flood = inv.copy()
            mask = np.zeros((H + 2, W + 2), np.uint8)
            cv2.floodFill(flood, mask, (0, 0), 0)
            holes = flood.astype(bool)
            if holes.any():
                filled += 1
                alpha[holes] = 255
        if ovals is not None:
            tb = tdec.stdout.read(W * H * 3)
            ov = ovals(n)
            if ov and len(tb) == W * H * 3:
                cx, cy, rx, ry = ov
                inside = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1
                gap = inside & (alpha < 250)
                if gap.any():
                    solid_px += int(gap.sum())
                    take_rgb = np.frombuffer(tb, np.uint8).reshape(H, W, 3)
                    f[..., :3][inside] = take_rgb[inside]  # the whole oval from the take, so no seam between filled and kept skin
                    alpha[inside] = 255
        f[..., 3] = alpha
        enc.stdin.write(f.tobytes())
        n += 1
    enc.stdin.close()
    enc.wait()
    dec.wait()
    if tdec:
        tdec.stdout.close()
        tdec.wait()
    print(json.dumps({"frames": n, "frames_with_specks_dropped": dropped, "frames_with_holes_filled": filled,
                      "face_pixels_made_solid": solid_px, "out": str(a.out)}))


if __name__ == "__main__":
    main()
