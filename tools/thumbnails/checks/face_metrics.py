#!/usr/bin/env python3
"""Measure faces in an image with Apple Vision via tools.shared.vision (on-device, free).

Usage:
  face_metrics.py <image> [<image> ...]      prints one JSON object per image

On non-macOS hosts or when Apple Vision is unavailable, returns structured
{"status": "skipped_platform_unsupported", "faces": [], "reason": ...} without crashing.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import json
import sys
from pathlib import Path

from tools.shared import vision


def analyze(path: str | Path) -> dict:
    p = Path(path)
    res = vision.detect_faces(p, landmarks=True)
    if res.status == "skipped_platform_unsupported":
        return {"status": res.status, "reason": res.reason, "image": str(p), "size": None, "faces": []}
    if res.status != "ok":
        return {"status": res.status, "reason": res.reason, "image": str(p), "size": None, "faces": []}
    faces = []
    size = None
    for item in res.items:
        iw, ih = item["image_size"]
        size = [iw, ih]
        sx, sy = 1280 / iw, 720 / ih
        x, y, w, h = item["x"] * iw, item["y"] * ih, item["w"] * iw, item["h"] * ih
        faces.append({
            "box": [round(x * sx), round(y * sy), round(w * sx), round(h * sy)],
            "height_share": item["height_share"],
            "confidence": item["confidence"],
            "eye_openness": item.get("eye_openness") or {"left": None, "right": None, "mean": None},
        })
    if size is None and p.is_file():
        try:
            from PIL import Image

            with Image.open(p) as im:
                size = [im.width, im.height]
        except Exception:
            size = None
    faces.sort(key=lambda f: -f["box"][2] * f["box"][3])
    return {"status": "ok", "image": str(p), "size": size, "faces": faces}


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(json.dumps(analyze(p)))
