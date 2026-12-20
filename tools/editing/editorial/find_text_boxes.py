#!/usr/bin/env python3
"""Find exact highlight boxes for phrases on a captured page (Apple Vision OCR via tools.shared.vision).

    find_text_boxes.py page.png --phrase "Launching Meta Enterprise Platform" --phrase "Muse Code" [--width 1080] [--pad 6]
    find_text_boxes.py page.png --all-lines        # every line's box, for check_layout.py

Prints one JSON row per phrase: {"phrase", "rect": [x, y, w, h], "line"} with rect in pixels of the image shown
--width wide (page-zoom scenes show the capture 1080 wide). On non-macOS hosts or when Apple Vision is unavailable,
exits 0 with structured {"status": "skipped_platform_unsupported", ...} output.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import json
import sys
from pathlib import Path

from tools.shared import vision

TILE, OVERLAP = 2400, 300


def lines(path: str | Path, *, width: float = 1080.0):
    """Recognised text lines as structured dicts via tools.shared.vision.ocr_tiled_lines."""
    res = vision.ocr_tiled_lines(Path(path), tile=TILE, overlap=OVERLAP, phrases=None, width=width)
    if res.status != "ok":
        return res
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--phrase", action="append", default=[])
    ap.add_argument("--all-lines", action="store_true", help="print every recognised line's box instead (check_layout.py uses it)")
    ap.add_argument("--width", type=float, default=1080)
    ap.add_argument("--pad", type=float, default=6)
    a = ap.parse_args()
    if a.all_lines:
        res = vision.ocr_tiled_lines(Path(a.image), tile=TILE, overlap=OVERLAP, phrases=None, width=a.width, pad=a.pad)
        if res.status == "skipped_platform_unsupported":
            print(json.dumps({"status": res.status, "reason": res.reason, "image": a.image, "width": a.width, "lines": []}))
            return 0
        if res.status != "ok":
            sys.exit(f"vision failed: {res.reason}")
        print(json.dumps({"status": "ok", "image": a.image, "width": a.width, "lines": [{"text": r["text"], "rect": r["rect"]} for r in res.items]}))
        return 0
    if not a.phrase:
        sys.exit("give --phrase (one or more) or --all-lines")
    res = vision.ocr_tiled_lines(Path(a.image), tile=TILE, overlap=OVERLAP, phrases=a.phrase, width=a.width, pad=a.pad)
    if res.status == "skipped_platform_unsupported":
        print(json.dumps({"status": res.status, "reason": res.reason, "items": []}))
        return 0
    if res.status != "ok":
        sys.exit(f"vision failed: {res.reason}")
    for row in res.items:
        print(json.dumps(row))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
