#!/usr/bin/env python3
"""Where is the main face in a photo? Prints {"box": [x, y, w, h], "size": [w, h]}: the largest face as fractions of the image
(top-left origin), or "box": null, and the image size in pixels. Apple Vision face rectangles only: no landmarks kept, no fingerprints.
Needs pyobjc Vision/Quartz, so it runs under the workspace .venv; render_story calls it for `"focus": "auto"`.

  .venv/bin/python -m tools.writing.posts.face_focus <image>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from tools.shared.vision import detect_faces


def _image_size(path: Path) -> list[int]:
    try:
        from PIL import Image

        with Image.open(path) as img:
            return [int(img.width), int(img.height)]
    except Exception:  # noqa: BLE001
        return [0, 0]


def find(path: str) -> list | None:
    p = Path(path)
    res = detect_faces(p)
    if res.status == "ok" and res.items:
        top = res.items[0]
        find.size = list(top.get("image_size") or _image_size(p))
        return [round(top["x"], 4), round(top["y"], 4), round(top["w"], 4), round(top["h"], 4)]
    find.size = _image_size(p)
    return None


def crop(img_w: int, img_h: int, box: list, frame_w: int, frame_h: int, at=(0.5, 0.4), face_h: float = 0.36) -> tuple[str, float]:
    """object-position and zoom for an <img> with object-fit:cover in a frame_w x frame_h frame, scaled by
    transform:scale(zoom) about the same point, so the face's centre lands at `at` (fractions of the frame) and
    the face is `face_h` of the frame's height. Never zooms below 1, so the frame stays covered."""
    s0 = max(frame_w / img_w, frame_h / img_h)
    cx, cy = (box[0] + box[2] / 2) * img_w, (box[1] + box[3] / 2) * img_h
    z = max(1.0, face_h * frame_h / (box[3] * img_h * s0))

    def axis(target, c, frame, size):
        den = frame - z * size * s0
        if abs(den) < 1e-6:
            return 0.5
        return min(1.0, max(0.0, (target - z * c * s0) / den))

    # Keep the whole head: Vision's box runs brow to chin, so the hair reaches about 0.6 of a face height above it
    # (Sid, 2026-11-29: Dario's hair was cut off at the top). Zoom out until the head's top sits at least 5% below
    # the frame's top edge, or zoom reaches 1.
    head_top = (box[1] - 0.6 * box[3]) * img_h
    while True:
        px, py = axis(at[0] * frame_w, cx, frame_w, img_w), axis(at[1] * frame_h, cy, frame_h, img_h)
        oy = (frame_h - img_h * s0) * py
        top = py * frame_h + z * (oy + head_top * s0 - py * frame_h)
        if top >= 0.05 * frame_h or z <= 1.0:
            break
        z = max(1.0, z * 0.95)
    return f"{px * 100:.1f}% {py * 100:.1f}%", round(z, 3)


if __name__ == "__main__":
    box = find(sys.argv[1])
    print(json.dumps({"box": box, "size": find.size}))
