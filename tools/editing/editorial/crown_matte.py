#!/usr/bin/env python3
"""Clean the hair edge of a presenter cut-out against a bright room: drop the window and wall the matte kept beside
the hair.

    crown_matte.py <source.mp4> <cutout.webm> --out <cutout-crown.webm> [--head head.json --x0 656 --crop-scale 1.7778
                   --offset 0.067] [--bright 120 --dark 75] [--band 60]

`npx hyperframes remove-background` keeps chunks of a bright background where dark hair meets it (the arched window
left of the twin's crown, stage-split preview 2026-10-20: Sid, "there is this white thing right next to my hair, so the
masking is not done properly"). clean_matte.py drops loose specks, but this chunk is attached to the hair. Sid's hair
is dark and the room behind him is bright, so near the silhouette's edge (within --band px of the background) every
pixel is weighed by its brightness in the source: luma at or over --bright leaves the matte, at or under --dark stays,
linear between. The face is protected (its oval from head_track.py, mapped into this source's pixels with --x0,
--crop-scale and --offset when the source is the landscape a 9:16 take was cropped from), since a lit forehead can be as
bright as a wall. Then the edge is softened by 1 px. RGB comes from the source, not the cut-out's colours.
Local and free (OpenCV in the analysis venv). Run clean_matte.py on the result to drop any specks left.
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


def probe(p):
    s = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,r_frame_rate", "-of", "json", str(p)],
                                  capture_output=True, text=True, check=True).stdout)["streams"][0]
    return s["width"], s["height"], s["r_frame_rate"]


def face_ovals(head_json, x0, cs, offset):
    """seconds -> (cx, cy, rx, ry) of the face oval in source pixels (take pixels / cs + x0), or None."""
    h = json.loads(Path(head_json).read_text())
    pts = []
    for f in h["frames"]:
        if f.get("face"):
            x, y, w, hh = f["face"]
            pts.append((f["t"], (x + w / 2) / cs + x0, (y + hh * 0.5) / cs, w * 0.5 / cs, hh * 0.62 / cs))
    if not pts:
        return lambda t: None
    ts, cols = np.array([p[0] for p in pts]), np.array([p[1:] for p in pts])

    def at(t):
        t = t - offset  # source time -> take time
        if t < ts[0] - 0.5 or t > ts[-1] + 0.5:
            return None
        return tuple(float(np.interp(t, ts, cols[:, k])) for k in range(4))
    return at


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path)
    ap.add_argument("cutout", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--head", type=Path)
    ap.add_argument("--x0", type=float, default=0.0)
    ap.add_argument("--crop-scale", type=float, default=1.0)
    ap.add_argument("--offset", type=float, default=0.0, help="source time minus the take's (head.json is in take time)")
    ap.add_argument("--bright", type=float, default=120.0)
    ap.add_argument("--dark", type=float, default=75.0)
    ap.add_argument("--band", type=int, default=60, help="px from the background that count as the edge")
    a = ap.parse_args()
    W, H, fps = probe(a.cutout)
    if probe(a.source)[:2] != (W, H):
        sys.exit("source and cut-out differ in size; the cut-out must be made from this source")
    num, den = (int(x) for x in fps.split("/"))
    rate = num / den
    oval = face_ovals(a.head, a.x0, a.crop_scale, a.offset) if a.head else (lambda t: None)
    src = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(a.source), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    cut = subprocess.Popen(["ffmpeg", "-v", "error", "-c:v", "libvpx-vp9", "-i", str(a.cutout), "-f", "rawvideo",
                            "-pix_fmt", "rgba", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
                            "-r", fps, "-i", "-", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "14",
                            "-row-mt", "1", "-auto-alt-ref", "0", str(a.out)], stdin=subprocess.PIPE)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * a.band + 1, 2 * a.band + 1))
    n, removed = 0, 0
    while True:
        rgb = src.stdout.read(W * H * 3)
        rgba = cut.stdout.read(W * H * 4)
        if len(rgb) < W * H * 3 or len(rgba) < W * H * 4:
            break
        rgb = np.frombuffer(rgb, np.uint8).reshape(H, W, 3)
        alpha = np.frombuffer(rgba, np.uint8).reshape(H, W, 4)[..., 3].astype(np.float32) / 255
        luma = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
        # the edge band: inside the silhouette but within `band` px of the background
        core = cv2.erode((alpha > 0.5).astype(np.uint8), k)
        band = (alpha > 0.01) & (core == 0)
        o = oval(n / rate)
        if o:
            m = np.zeros((H, W), np.uint8)
            cv2.ellipse(m, (int(o[0]), int(o[1])), (int(o[2]), int(o[3])), 0, 0, 360, 1, -1)
            band &= m == 0
        keep = np.clip((a.bright - luma) / max(1.0, a.bright - a.dark), 0, 1)
        new = np.where(band, alpha * keep, alpha)
        removed += int(((alpha - new) > 0.5).sum())
        new = cv2.GaussianBlur(new, (3, 3), 0.8)  # a 1 px soft edge, not a cut line
        out = np.dstack([rgb, (np.clip(new, 0, 1) * 255).astype(np.uint8)])
        enc.stdin.write(out.tobytes())
        n += 1
    enc.stdin.close()
    enc.wait()
    print(json.dumps({"frames": n, "pixels_removed_per_frame": round(removed / max(1, n)), "out": str(a.out)}))


if __name__ == "__main__":
    main()
