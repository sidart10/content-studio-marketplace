#!/usr/bin/env python3
"""Finalize a timed caption JSON track and emit JSON, SRT, VTT, and QA metadata."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import re
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--json", dest="json_output", type=Path, required=True)
    parser.add_argument("--srt", type=Path, required=True)
    parser.add_argument("--vtt", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--remove-trailing-text")
    parser.add_argument("--final-end-ms", type=int)
    parser.add_argument("--max-line-chars", type=int, default=42)
    return parser.parse_args()


def timestamp(milliseconds: int, separator: str) -> str:
    hours, remainder = divmod(max(0, milliseconds), 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1_000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{separator}{millis:03d}"


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def balanced_lines(value: str, max_chars: int) -> str:
    text = clean_text(value)
    if len(text) <= max_chars:
        return text
    words = text.split()
    candidates: list[tuple[int, str, str]] = []
    for index in range(1, len(words)):
        first = " ".join(words[:index])
        second = " ".join(words[index:])
        if len(first) <= max_chars and len(second) <= max_chars:
            candidates.append((abs(len(first) - len(second)), first, second))
    if not candidates:
        return text
    _, first, second = min(candidates, key=lambda item: item[0])
    return f"{first}\n{second}"


def main() -> int:
    args = parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    cues = payload.get("cues", [])
    if not cues:
        raise ValueError("caption track has no cues")

    removed_trailing_text = False
    if args.remove_trailing_text:
        final_text = clean_text(cues[-1]["text"])
        suffix = clean_text(args.remove_trailing_text)
        if final_text.endswith(suffix):
            cues[-1]["text"] = final_text[: -len(suffix)].rstrip()
            removed_trailing_text = True
    if args.final_end_ms is not None:
        cues[-1]["endMs"] = args.final_end_ms

    for cue in cues:
        cue["text"] = balanced_lines(cue["text"], args.max_line_chars)

    overlaps = 0
    excessive_lines = 0
    excessive_line_lengths = 0
    high_reading_speed = 0
    previous_end = 0
    for cue in cues:
        start = int(cue["startMs"])
        end = int(cue["endMs"])
        if start < previous_end:
            overlaps += 1
        previous_end = end
        lines = cue["text"].splitlines()
        excessive_lines += int(len(lines) > 2)
        excessive_line_lengths += int(any(len(line) > args.max_line_chars for line in lines))
        duration_seconds = max(0.001, (end - start) / 1000)
        high_reading_speed += int(len(clean_text(cue["text"])) / duration_seconds > 24)

    payload["cues"] = cues
    payload["finalization"] = {
        "line_breaking": "balanced_two_line_max",
        "max_line_chars": args.max_line_chars,
        "removed_trailing_low_confidence_text": removed_trailing_text,
    }

    for path in (args.json_output, args.srt, args.vtt, args.report):
        path.parent.mkdir(parents=True, exist_ok=True)
    args.json_output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    srt_blocks = []
    vtt_blocks = ["WEBVTT\n"]
    for index, cue in enumerate(cues, start=1):
        srt_blocks.append(
            f"{index}\n{timestamp(int(cue['startMs']), ',')} --> {timestamp(int(cue['endMs']), ',')}\n{cue['text']}\n"
        )
        vtt_blocks.append(
            f"{timestamp(int(cue['startMs']), '.')} --> {timestamp(int(cue['endMs']), '.')}\n{cue['text']}\n"
        )
    args.srt.write_text("\n".join(srt_blocks), encoding="utf-8")
    args.vtt.write_text("\n".join(vtt_blocks), encoding="utf-8")

    report = {
        "schema_version": 1,
        "passed": overlaps == 0 and excessive_lines == 0 and excessive_line_lengths == 0,
        "cue_count": len(cues),
        "first_start_ms": cues[0]["startMs"],
        "last_end_ms": cues[-1]["endMs"],
        "overlaps": overlaps,
        "excessive_line_count": excessive_lines,
        "excessive_line_length_count": excessive_line_lengths,
        "cues_over_24_characters_per_second": high_reading_speed,
        "removed_trailing_low_confidence_text": removed_trailing_text,
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
