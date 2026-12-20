#!/usr/bin/env python3
"""Track the presenter's head through a talking-head clip, so graphics land around it instead of on it.

    head_track.py <clip.mp4> --out head.json [--every 0.2] [--cutout clip-cutout.webm]

Apple Vision face rectangles via tools.shared.vision on frames sampled every --every seconds (local, free).
On non-macOS hosts or without PyObjC Vision, writes a structured skipped result instead of crashing.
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

from tools.shared import vision


def faces(path: str | Path):
    res = vision.detect_faces(Path(path), landmarks=False)
    if res.status != "ok" or not res.items:
        return None
    b = res.items[0]
    return b["x"], b["y"], b["w"], b["h"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clip", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--every", type=float, default=0.2)
    ap.add_argument("--cutout", type=Path, help="presenter matte (transparent webm) for the real hairline")
    a = ap.parse_args()
    if not vision.vision_available():
        skip = vision.detect_faces(a.clip)
        payload = {"status": "skipped_platform_unsupported", "reason": skip.reason, "frames": [], "summary": None}
        a.out.write_text(json.dumps(payload, indent=1))
        print(json.dumps(payload))
        return 0
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                       "stream=width,height", "-of", "json", str(a.clip)],
                                      capture_output=True, text=True, check=True).stdout)["streams"][0]
    W, H = probe["width"], probe["height"]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(a.clip), "-vf", f"fps={1 / a.every},scale=540:-2",
                        "-q:v", "4", f"{tmp}/%05d.jpg"], check=True)
        frames = []
        for i, f in enumerate(sorted(Path(tmp).glob("*.jpg"))):
            b = faces(f)
            frames.append({"t": round(i * a.every, 2),
                           "face": [round(b[0] * W), round(b[1] * H), round(b[2] * W), round(b[3] * H)] if b else None})
    if a.cutout:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["ffmpeg", "-loglevel", "error", "-c:v", "libvpx-vp9", "-i", str(a.cutout), "-vf",
                            f"fps={1 / a.every},alphaextract,scale=270:-2", f"{tmp}/%05d.png"], check=True)
            from PIL import Image
            mattes = sorted(Path(tmp).glob("*.png"))
            for f, m in zip(frames, mattes):
                if not f["face"]:
                    continue
                img = Image.open(m).convert("L")
                sx = img.width / W
                x0, x1 = int((f["face"][0] + f["face"][2] * 0.25) * sx), int((f["face"][0] + f["face"][2] * 0.75) * sx)
                for y in range(img.height):
                    row = [img.getpixel((x, y)) for x in range(x0, x1)]
                    if row and sum(v > 128 for v in row) > 0.5 * len(row):
                        f["top"] = round(y / sx)
                        break
    hits = [f["face"] for f in frames if f["face"]]
    if not hits:
        sys.exit("no face found in the clip")
    med = lambda k: sorted(h[k] for h in hits)[len(hits) // 2]  # noqa: E731
    x, y, w, h = med(0), med(1), med(2), med(3)
    tops = sorted(f["top"] for f in frames if f.get("top") is not None)
    top = tops[len(tops) // 2] if tops else max(0, round(y - 0.45 * h))
    summary = {"face": [x, y, w, h], "head_top": top, "chin": y + h, "center_x": x + w // 2,
               "headroom": [0, top], "face_found_share": round(len(hits) / len(frames), 2)}
    a.out.write_text(json.dumps({"width": W, "height": H, "every_s": a.every, "frames": frames, "summary": summary},
                                indent=1))
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
