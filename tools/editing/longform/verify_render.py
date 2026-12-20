#!/usr/bin/env python3
"""Verify a rendered cut against its edit-plan output contract."""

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
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("render", type=Path)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--report", type=Path)
    return parser.parse_args()


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def fps_value(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
        return None
    try:
        numerator, denominator = value.split("/", 1)
        return float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        return None


def main() -> int:
    args = parse_args()
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("ffprobe is required but was not found on PATH")
    plan_path = args.plan.expanduser().resolve()
    render_path = args.render.expanduser().resolve()
    plan = load(plan_path)
    project = plan_path.parent.parent
    inventory_path = (args.inventory or project / plan.get("inventory_path", "edit/source-inventory.json")).resolve()
    inventory = load(inventory_path)
    if not render_path.is_file():
        raise FileNotFoundError(render_path)

    completed = subprocess.run(
        [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(render_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "ffprobe failed")
    probe = json.loads(completed.stdout)
    streams = probe.get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
    errors: list[dict] = []
    checks: list[dict] = []

    def check(name: str, passed: bool, expected: object, actual: object) -> None:
        item = {"name": name, "passed": passed, "expected": expected, "actual": actual}
        checks.append(item)
        if not passed:
            errors.append(item)

    spec = plan["output"]
    check("video_stream", video is not None, True, video is not None)
    if video:
        check("width", video.get("width") == int(spec["width"]), int(spec["width"]), video.get("width"))
        check("height", video.get("height") == int(spec["height"]), int(spec["height"]), video.get("height"))
        actual_fps = fps_value(video.get("avg_frame_rate") or video.get("r_frame_rate"))
        check("fps", actual_fps is not None and abs(actual_fps - float(spec["fps"])) <= 0.01, float(spec["fps"]), actual_fps)
    check("audio_stream", not spec.get("audio_required") or audio is not None, bool(spec.get("audio_required")), audio is not None)

    actual_duration = float(probe.get("format", {}).get("duration", 0.0))
    expected_duration = sum(
        float(segment["source_out_s"]) - float(segment["source_in_s"]) for segment in plan["segments"]
    )
    tolerance = float(spec.get("duration_tolerance_s", 0.15))
    check("duration", abs(actual_duration - expected_duration) <= tolerance, expected_duration, actual_duration)

    source_hashes_current = True
    changed_sources: list[str] = []
    import hashlib

    for source in inventory.get("sources", []):
        path = project / source["path"]
        if not path.is_file():
            source_hashes_current = False
            changed_sources.append(f"missing:{source['source_id']}")
            continue
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != source.get("sha256"):
            source_hashes_current = False
            changed_sources.append(source["source_id"])
    check("source_immutability", source_hashes_current, [], changed_sources)

    command_log = project / "edit/verification/render-command-log.json"
    consumed = []
    if command_log.is_file():
        consumed = load(command_log).get("layers_consumed", [])
    expected_layers = [layer["layer_id"] for layer in plan.get("layers", [])]
    check("layers_consumed", sorted(consumed) == sorted(expected_layers), sorted(expected_layers), sorted(consumed))

    report = {
        "schema_version": 1,
        "plan": str(plan_path),
        "render": str(render_path),
        "passed": not errors,
        "checks": checks,
        "errors": errors,
        "editorial_verification": {
            "post_edit_transcript": "pending",
            "human_rough_cut_review": "pending",
        },
    }
    report_path = (args.report or project / "edit/verification/render-verification.json").resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": not errors, "errors": len(errors), "report": str(report_path)}))
    return 0 if not errors else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, KeyError, OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
