#!/usr/bin/env python3
"""Measure a local reference edit without copying any of its assets."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import re
import shutil
import statistics
import subprocess
import sys
from datetime import date
from pathlib import Path


PTS_RE = re.compile(r"pts_time:([0-9.]+)")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--label", default="Reference edit")
    parser.add_argument("--url", default="")
    parser.add_argument("--scene-threshold", type=float, default=0.32)
    return parser.parse_args()


def command_json(command: list[str]) -> dict:
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr[-1200:].strip())
    return json.loads(completed.stdout)


def fps(value: str | None) -> float | None:
    if not value or value == "0/0":
        return None
    numerator, denominator = value.split("/", 1)
    return float(numerator) / float(denominator)


def main() -> int:
    args = parse_args()
    media = args.media.expanduser().resolve()
    if not media.is_file():
        raise FileNotFoundError(media)
    if not 0.01 <= args.scene_threshold <= 0.99:
        raise ValueError("scene threshold must be between 0.01 and 0.99")
    ffprobe = shutil.which("ffprobe")
    ffmpeg = shutil.which("ffmpeg")
    if not ffprobe or not ffmpeg:
        raise RuntimeError("ffmpeg and ffprobe are required")

    probe = command_json(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=index,codec_type,width,height,avg_frame_rate",
            "-of",
            "json",
            str(media),
        ]
    )
    video = next((item for item in probe.get("streams", []) if item.get("codec_type") == "video"), None)
    if not video:
        raise ValueError("reference has no video stream")
    duration = float(probe.get("format", {}).get("duration", 0.0))
    scene = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "info",
            "-i",
            str(media),
            "-vf",
            f"select='gt(scene,{args.scene_threshold})',showinfo",
            "-an",
            "-f",
            "null",
            "-",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if scene.returncode != 0:
        raise RuntimeError(scene.stderr[-1200:].strip())
    cut_times = sorted({round(float(match), 3) for match in PTS_RE.findall(scene.stderr) if 0 < float(match) < duration})
    boundaries = [0.0, *cut_times, duration]
    shot_lengths = [round(boundaries[index + 1] - boundaries[index], 3) for index in range(len(boundaries) - 1)]
    measured = {
        "duration_s": round(duration, 3),
        "width": video.get("width"),
        "height": video.get("height"),
        "fps": round(fps(video.get("avg_frame_rate")) or 0.0, 3),
        "scene_threshold": args.scene_threshold,
        "candidate_cut_count": len(cut_times),
        "candidate_cut_times_s": cut_times,
        "median_shot_length_s": round(statistics.median(shot_lengths), 3) if shot_lengths else None,
        "shot_length_range_s": [min(shot_lengths), max(shot_lengths)] if shot_lengths else [None, None],
        "measurement_note": "Candidate hard cuts are automated estimates and require human review.",
    }
    payload = {
        "schema_version": 1,
        "project": args.project,
        "sources": [
            {
                "reference_id": "REF-EDIT-001",
                "label": args.label,
                "url": args.url,
                "local_analysis_path": str(media),
                "analyzed_on": date.today().isoformat(),
                "rights_note": "Analysis only; no source assets may be copied.",
            }
        ],
        "measured": measured,
        "creative_grammar": {
            "opening": {"time_to_first_proof_s": None, "rule": ""},
            "coverage_ratios": {
                "talking_head": None,
                "screen": None,
                "broll": None,
                "motion": None,
                "intentional_hold": None,
            },
            "punch_ins": {"frequency_per_minute": None, "scale_range": [1.0, 1.0], "rule": ""},
            "layouts": [],
            "text": {"max_lines": None, "minimum_hold_s": None, "rule": ""},
            "transitions": {"families": [], "rule": ""},
            "sound_design": {"categories": [], "rule": ""},
            "adopt": [],
            "avoid": [],
            "do_not_copy": [],
        },
        "approval": {"status": "pending", "approved_by": "", "approved_on": ""},
    }
    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "candidate_cuts": len(cut_times), "duration_s": round(duration, 3)}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
