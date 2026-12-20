#!/usr/bin/env python3
"""Safe-zone geometry and a frame scan for sketchnote 9:16 pages (kit sketchnote-9x16-v1).

Library (imported by scripts/check_short_page.py) and CLI:

    zones.py <page-dir> [--fps 5]            # scans <page>/renders/<id>-picture.mp4

Content = pixels more than 70 away from the paper colour on any channel, so the dot grid (#cfc8ba) is ignored.
Geometry mirrors plan-short-visuals/references/vertical-layouts.md (confirmed by the voice-clone pilot, 2026-10-12);
change both together.

- full page (1080x1920): art inside [96, 220, 984, 1360]; caption band y 1380-1580 stays empty (captions sit with their
  bottom edge at y 1580); right-rail caution x > 930 for y 900-1580 (no text there); margins x < 96 and x > 984.
- top panel (1080x960, stacked over the face twin): critical content in y 220-860; y 860-960 is the caption seam (the seam caption starts at y 880)
  (captions at y 880 in the stacked frame).
Needs numpy (run with the workspace .venv).
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

PAPER = np.array([251, 248, 241])
INK_DELTA = 70

FULL = dict(w=1080, h=1920, art=(96, 220, 984, 1360), caption_band=(0, 1380, 1080, 1580), right_rail=(931, 900, 1080, 1580))
TOP = dict(w=1080, h=960, critical=(96, 220, 984, 860), seam=(0, 861, 1080, 960))  # seam caption box starts at y 880 of the stack (2026-10-12)

# A zone breach is an error when it covers more than this share of the zone in more than PERSIST of the sampled frames;
# smaller or brief breaches are warnings. Calibrated so Sid's approved v4 pages (VID-2026-10-voice-clone-test) pass with
# warnings: their tapes graze the side margins and one label grazes the caption band (<1 percent of the band).
SHARE = {"caption_band": 0.01, "seam": 0.01, "top_band": 0.01, "left_margin": 0.02, "right_margin": 0.02, "right_rail": None}
PERSIST = 0.25


def kind_of(height):
    return "top-panel" if height == 960 else "full"


def probe(mp4):
    s = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                                            "stream=width,height", "-of", "json", str(mp4)]))["streams"][0]
    return s["width"], s["height"]


def frames(mp4, fps=5):
    w, h = probe(mp4)
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(mp4), "-vf", f"fps={fps}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    return w, h, np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def first_frame(mp4):
    w, h = probe(mp4)
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(mp4), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3)


def ink(frame):
    return np.abs(frame.astype(int) - PAPER).max(axis=2) > INK_DELTA


def zones_for(kind, w, h):
    """name -> (x0, y0, x1, y1) of each no-go zone, end-exclusive."""
    if kind == "top-panel":
        return {"top_band": (0, 0, w, 220), "seam": (0, 901, w, h), "left_margin": (0, 0, 96, h), "right_margin": (985, 0, w, h)}
    return {"top_band": (0, 0, w, 220), "caption_band": (0, 1380, w, 1580), "right_rail": (931, 900, w, 1580),
            "left_margin": (0, 0, 96, h), "right_margin": (985, 0, w, h)}


def frame_stats(m, kind):
    h, w = m.shape
    ys, xs = np.nonzero(m)
    out = {"ink_share": float(m.mean())}
    if len(ys):
        out["bbox"] = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
        out["bbox_share"] = (xs.max() - xs.min()) * (ys.max() - ys.min()) / (w * h)
    else:
        out["bbox"], out["bbox_share"] = None, 0.0
    out["zones"] = {}
    for name, (x0, y0, x1, y1) in zones_for(kind, w, h).items():
        n = int(m[y0:y1, x0:x1].sum())
        out["zones"][name] = (n, n / max(1, (x1 - x0) * (y1 - y0)))
    return out


def scan(mp4, fps=5):
    """Per-zone summary over the whole render: worst pixel count, worst share, share of frames breached past SHARE."""
    w, h, fr = frames(mp4, fps)
    kind = kind_of(h)
    stats = [frame_stats(ink(f), kind) for f in fr]
    zones = {}
    for name in zones_for(kind, w, h):
        counts = [s["zones"][name] for s in stats]
        limit = SHARE.get(name)
        over = [i for i, (n, sh) in enumerate(counts) if limit is not None and sh > limit]
        hit = [i for i, (n, sh) in enumerate(counts) if n > 0]
        zones[name] = {"max_px": max(n for n, _ in counts), "max_share": round(max(sh for _, sh in counts), 4),
                       "frames_hit": len(hit), "frames_over_limit": len(over), "frames": len(counts),
                       "first_hit_s": round(hit[0] / fps, 2) if hit else None}
    return {"kind": kind, "size": [w, h], "fps": fps, "frames": len(stats),
            "first": {k: stats[0][k] for k in ("ink_share", "bbox", "bbox_share")} if stats else None, "zones": zones}


def main():
    page = Path(sys.argv[1])
    fps = float(sys.argv[sys.argv.index("--fps") + 1]) if "--fps" in sys.argv else 5
    mp4 = page / "renders" / f"{page.name}-picture.mp4"
    print(json.dumps(scan(mp4, fps), indent=1, default=float))


if __name__ == "__main__":
    main()
