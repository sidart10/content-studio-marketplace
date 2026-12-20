#!/usr/bin/env python3
"""Check local executable and FFmpeg capabilities required by the edit skill."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import shutil
import subprocess
import sys


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-subtitles", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    checks = []
    errors = []
    paths = {name: shutil.which(name) for name in ("ffmpeg", "ffprobe", "curl")}
    for name, path in paths.items():
        item = {"name": name, "passed": path is not None, "path": path}
        checks.append(item)
        if not item["passed"]:
            errors.append(item)
    subtitle_filter = False
    if paths["ffmpeg"]:
        completed = subprocess.run(
            [paths["ffmpeg"], "-hide_banner", "-filters"],
            check=False,
            capture_output=True,
            text=True,
        )
        subtitle_filter = completed.returncode == 0 and any(
            line.split()[1:2] == ["subtitles"] for line in completed.stdout.splitlines() if len(line.split()) >= 2
        )
    subtitle_check = {
        "name": "ffmpeg_subtitles_filter",
        "passed": subtitle_filter or not args.require_subtitles,
        "available": subtitle_filter,
        "required": args.require_subtitles,
    }
    checks.append(subtitle_check)
    if not subtitle_check["passed"]:
        errors.append(subtitle_check)
    payload = {"passed": not errors, "checks": checks, "errors": errors}
    print(json.dumps(payload))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
