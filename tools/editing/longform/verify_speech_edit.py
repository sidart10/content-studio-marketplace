#!/usr/bin/env python3
"""Verify a polished speech edit as one review-readiness contract."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root


import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


sys.path.insert(0, str(engine_root()))
from tools.shared.media import parse_loudnorm  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("render", type=Path)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--speech-plan-report", type=Path)
    parser.add_argument("--expected-transcript", type=Path)
    parser.add_argument("--rendered-transcript", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--allow-pending-transcript", action="store_true")
    parser.add_argument("--silence-detect-min-s", type=float, default=0.5)
    parser.add_argument("--max-silence-s", type=float)
    parser.add_argument("--loudness-target-lufs", type=float, default=-14.0)
    parser.add_argument("--loudness-tolerance-lu", type=float, default=2.0)
    parser.add_argument("--max-true-peak-dbfs", type=float, default=-1.0)
    return parser.parse_args()


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_silences(stderr: str) -> list[dict]:
    starts = [float(value) for value in re.findall(r"silence_start:\s*([0-9.]+)", stderr)]
    ends = [
        (float(end), float(duration))
        for end, duration in re.findall(
            r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)", stderr
        )
    ]
    return [
        {"start_s": start, "end_s": end, "duration_s": duration}
        for start, (end, duration) in zip(starts, ends)
    ]


def main() -> int:
    args = parse_args()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required")

    plan_path = args.plan.expanduser().resolve()
    render_path = args.render.expanduser().resolve()
    plan = load(plan_path)
    project = plan_path.parent.parent.resolve()
    report_path = (args.report or project / "edit/verification/speech-edit-verification.json").resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    checks: list[dict] = []

    def check(name: str, passed: bool, expected: object, actual: object) -> None:
        checks.append({"name": name, "passed": bool(passed), "expected": expected, "actual": actual})

    mechanical_report = report_path.with_name(report_path.stem + "-mechanical.json")
    mechanical_command = [
        sys.executable,
        str(Path(__file__).with_name("verify_render.py")),
        str(plan_path),
        str(render_path),
        "--report",
        str(mechanical_report),
    ]
    if args.inventory:
        mechanical_command.extend(["--inventory", str(args.inventory.expanduser().resolve())])
    mechanical = run(mechanical_command)
    mechanical_payload = load(mechanical_report) if mechanical_report.is_file() else {}
    check("mechanical_render_contract", mechanical.returncode == 0, True, mechanical_payload.get("passed", False))

    policy = plan.get("speech_tightening", {})
    threshold_db = float(policy.get("silence_threshold_db", -35.0))
    maximum_silence = float(args.max_silence_s or policy.get("minimum_silence_s", 0.85))
    silence = run([
        ffmpeg,
        "-hide_banner",
        "-nostats",
        "-i",
        str(render_path),
        "-af",
        f"silencedetect=noise={threshold_db}dB:d={args.silence_detect_min_s}",
        "-f",
        "null",
        "-",
    ])
    if silence.returncode != 0:
        raise RuntimeError(silence.stderr[-3000:] or "silence analysis failed")
    silences = parse_silences(silence.stderr)
    excessive = [item for item in silences if item["duration_s"] >= maximum_silence]
    check("speech_gap_limit", not excessive, f"no silence >= {maximum_silence:.3f}s", excessive)

    loudness = run([
        ffmpeg,
        "-hide_banner",
        "-nostats",
        "-i",
        str(render_path),
        "-af",
        f"loudnorm=I={args.loudness_target_lufs}:TP=-1.8:LRA=11:print_format=json",
        "-f",
        "null",
        "-",
    ])
    if loudness.returncode != 0:
        raise RuntimeError(loudness.stderr[-3000:] or "loudness analysis failed")
    loudness_payload = parse_loudnorm(loudness.stderr)
    integrated = float(loudness_payload["input_i"])
    true_peak = float(loudness_payload["input_tp"])
    check(
        "integrated_loudness",
        abs(integrated - args.loudness_target_lufs) <= args.loudness_tolerance_lu,
        f"{args.loudness_target_lufs} +/- {args.loudness_tolerance_lu} LUFS",
        integrated,
    )
    check("true_peak", true_peak <= args.max_true_peak_dbfs, f"<= {args.max_true_peak_dbfs} dBFS", true_peak)

    plan_report_payload: dict = {}
    if args.speech_plan_report:
        plan_report_path = args.speech_plan_report.expanduser().resolve()
        plan_report_payload = load(plan_report_path)
        sensitive = {"filler", "false_start", "immediate_repeat", "repeated_phrase"}
        unverified = []
        for removal in plan_report_payload.get("removals", []):
            if not sensitive.intersection(removal.get("reasons", [])):
                continue
            evidences = [detail.get("evidence") for detail in removal.get("details", []) if detail.get("evidence")]
            if not any(
                evidence.get("status") in {"source_verified", "approved"} and evidence.get("method")
                for evidence in evidences
            ):
                unverified.append(removal)
        check("source_verified_speech_removals", not unverified, "all sensitive removals verified", unverified)
    else:
        check("speech_plan_report", False, "required", None)

    transcript_report = None
    if args.expected_transcript and args.rendered_transcript:
        transcript_report = report_path.with_name(report_path.stem + "-transcript.json")
        transcript = run([
            sys.executable,
            str(Path(__file__).with_name("compare_transcripts.py")),
            str(args.expected_transcript.expanduser().resolve()),
            str(args.rendered_transcript.expanduser().resolve()),
            "--report",
            str(transcript_report),
            "--max-gap-s",
            str(maximum_silence),
        ])
        comparison = load(transcript_report) if transcript_report.is_file() else {}
        check("post_edit_transcript", transcript.returncode == 0, True, comparison.get("failures", []))
    elif args.allow_pending_transcript:
        check("post_edit_transcript", True, "explicitly pending for intermediate render", "pending")
    else:
        check("post_edit_transcript", False, "expected and rendered transcripts required", "missing")

    failures = [item for item in checks if not item["passed"]]
    report = {
        "schema_version": 1,
        "plan": str(plan_path),
        "render": str(render_path),
        "passed": not failures,
        "review_ready": not failures,
        "checks": checks,
        "failures": failures,
        "audio_analysis": {
            "silence_threshold_db": threshold_db,
            "silence_detect_min_s": args.silence_detect_min_s,
            "max_allowed_silence_s": maximum_silence,
            "silences": silences,
            "integrated_lufs": integrated,
            "true_peak_dbfs": true_peak,
        },
        "evidence": {
            "mechanical_report": str(mechanical_report),
            "speech_plan_report": str(args.speech_plan_report.expanduser().resolve()) if args.speech_plan_report else None,
            "transcript_report": str(transcript_report) if transcript_report else None,
        },
        "human_rough_cut_review": "pending",
    }
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": not failures, "failures": [item["name"] for item in failures], "report": str(report_path)}))
    return 0 if not failures else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, KeyError, OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
