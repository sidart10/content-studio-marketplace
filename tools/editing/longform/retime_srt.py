#!/usr/bin/env python3
"""Scale an SRT track to a verified render duration without changing cue text."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import re
from pathlib import Path


STAMP = re.compile(r"(?P<h>\d{2}):(?P<m>\d{2}):(?P<s>\d{2}),(?P<ms>\d{3})")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--expected-duration-s", type=float, required=True)
    parser.add_argument("--actual-duration-s", type=float, required=True)
    parser.add_argument("--report", type=Path, required=True)
    return parser.parse_args()


def milliseconds(match: re.Match[str]) -> int:
    return (((int(match["h"]) * 60 + int(match["m"])) * 60 + int(match["s"])) * 1000 + int(match["ms"]))


def stamp(value: int) -> str:
    hours, remainder = divmod(max(0, value), 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1_000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def main() -> int:
    args = parse_args()
    if args.expected_duration_s <= 0 or args.actual_duration_s <= 0:
        raise ValueError("durations must be positive")
    factor = args.actual_duration_s / args.expected_duration_s
    text = args.input.read_text(encoding="utf-8")
    retimed = STAMP.sub(lambda match: stamp(round(milliseconds(match) * factor)), text)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(retimed, encoding="utf-8")
    report = {
        "schema_version": 1,
        "input": str(args.input.resolve()),
        "output": str(args.output.resolve()),
        "expected_duration_s": args.expected_duration_s,
        "actual_duration_s": args.actual_duration_s,
        "scale_factor": factor,
        "cue_count": len(re.findall(r"(?m)^\d+\s*$", text)),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": True, **report}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        print(f"error: {exc}")
        raise SystemExit(1)
