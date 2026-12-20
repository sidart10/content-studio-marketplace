#!/usr/bin/env python3
"""Read the words in a thumbnail with Apple Vision via tools.shared.vision and check them against intended text.

Usage: text_ocr.py IMAGE [--expect "4 YEARS LATER"]
On non-macOS hosts or when Apple Vision is unavailable, returns structured
{"status": "skipped_platform_unsupported", "found": [], "message": ...} without crashing.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import json
import re
import sys
from pathlib import Path

from tools.shared import vision


def read_text(path: str | Path) -> list[str]:
    """Recognised text lines, most confident candidate each, top of the image first."""
    res = vision.ocr_text_boxes(Path(path), accurate=True)
    if res.status != "ok":
        return []
    return [item["text"] for item in res.items]


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Z0-9]+", text.upper().replace("’", "'").replace("'", ""))


def check(path: str | Path, expected: str) -> dict:
    """pass if the expected letters appear in order, spaces ignored."""
    res = vision.ocr_text_boxes(Path(path), accurate=True)
    if res.status == "skipped_platform_unsupported":
        return {
            "status": res.status,
            "expected": expected,
            "found": [],
            "message": res.reason or "Apple Vision OCR unavailable on this platform",
        }
    if res.status != "ok":
        return {
            "status": "fail",
            "expected": expected,
            "found": [],
            "message": res.reason or "Apple Vision OCR failed",
        }
    found = [item["text"] for item in res.items]
    same = str.maketrans("0", "O")
    got = "".join(_words(" ".join(found))).translate(same)
    want = "".join(_words(expected)).translate(same)
    ok = want in got
    return {
        "status": "pass" if ok else "fail",
        "expected": expected,
        "found": found,
        "message": "headline spelled as intended" if ok else f"headline wrong or unreadable; read {found}",
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--expect")
    a = ap.parse_args()
    if a.expect:
        print(json.dumps(check(a.image, a.expect), indent=1))
    else:
        res = vision.ocr_text_boxes(Path(a.image), accurate=True)
        print(json.dumps({"status": res.status, "found": [i["text"] for i in res.items], "reason": res.reason}, indent=1))
    sys.exit(0)
