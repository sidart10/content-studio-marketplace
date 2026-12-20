#!/usr/bin/env python3
"""Verify picture lock, timing, audio delivery, transcript continuity, and listening state."""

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
from tools.shared.hashing import sha256_file as sha256  # noqa: E402
from tools.shared.media import parse_loudnorm  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("picture_locked_video", type=Path)
    parser.add_argument("revised_video", type=Path)
    parser.add_argument("--baseline-audio", type=Path, required=True)
    parser.add_argument("--revised-audio", type=Path, required=True)
    parser.add_argument("--expected-transcript", type=Path)
    parser.add_argument("--revised-transcript", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument(
        "--human-listen-status",
        choices=("pending", "approved", "rejected"),
        default="pending",
    )
    parser.add_argument("--require-review-ready", action="store_true")
    parser.add_argument("--silence-threshold-db", type=float, default=-35.0)
    parser.add_argument("--silence-detect-min-s", type=float, default=0.5)
    parser.add_argument("--max-silence-s", type=float, default=0.85)
    parser.add_argument("--loudness-target-lufs", type=float, default=-14.0)
    parser.add_argument("--loudness-tolerance-lu", type=float, default=2.0)
    parser.add_argument("--max-true-peak-dbtp", type=float, default=-1.0)
    return parser.parse_args()


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def probe(ffprobe: str, path: Path) -> dict:
    completed = run(
        [
            ffprobe,
            "-v",
            "error",
            "-count_frames",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ]
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr[-3000:] or f"ffprobe failed for {path}")
    return json.loads(completed.stdout)


def stream(payload: dict, codec_type: str) -> dict:
    result = next(
        (item for item in payload.get("streams", []) if item.get("codec_type") == codec_type),
        None,
    )
    if not result:
        raise RuntimeError(f"missing {codec_type} stream")
    return result


def fps_value(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
        return None
    try:
        numerator, denominator = value.split("/", 1)
        return float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        return None


def video_stream_hash(ffmpeg: str, path: Path) -> str:
    completed = run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-c",
            "copy",
            "-f",
            "hash",
            "-hash",
            "sha256",
            "-",
        ]
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr[-3000:] or "video stream hashing failed")
    match = re.search(r"SHA256=([0-9a-f]{64})", completed.stdout)
    if not match:
        raise RuntimeError("could not parse video stream hash")
    return match.group(1)


def audio_sample_count(audio_stream: dict) -> int:
    try:
        duration_ts = int(audio_stream["duration_ts"])
        numerator, denominator = str(audio_stream["time_base"]).split("/", 1)
        sample_rate = int(audio_stream["sample_rate"])
        samples = duration_ts * int(numerator) * sample_rate / int(denominator)
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise RuntimeError("audio stream does not expose an exact sample count") from exc
    rounded = round(samples)
    if abs(samples - rounded) > 1e-6:
        raise RuntimeError(f"audio sample count is not integral: {samples}")
    return int(rounded)


def parse_silences(stderr: str) -> list[dict]:
    starts = [float(value) for value in re.findall(r"silence_start:\s*([0-9.]+)", stderr)]
    ends = [
        (float(end), float(duration))
        for end, duration in re.findall(
            r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)",
            stderr,
        )
    ]
    return [
        {"start_s": start, "end_s": end, "duration_s": duration}
        for start, (end, duration) in zip(starts, ends)
    ]


def main() -> int:
    args = parse_args()
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("ffmpeg and ffprobe are required")

    picture = args.picture_locked_video.expanduser().resolve()
    revision = args.revised_video.expanduser().resolve()
    baseline_audio = args.baseline_audio.expanduser().resolve()
    revised_audio = args.revised_audio.expanduser().resolve()
    report = args.report.expanduser().resolve()
    for path in (picture, revision, baseline_audio, revised_audio):
        if not path.is_file():
            raise FileNotFoundError(path)
    if report in {picture, revision, baseline_audio, revised_audio}:
        raise RuntimeError("report must not overwrite an input")
    report.parent.mkdir(parents=True, exist_ok=True)

    checks: list[dict] = []

    def check(name: str, passed: bool, expected: object, actual: object) -> None:
        checks.append(
            {"name": name, "passed": bool(passed), "expected": expected, "actual": actual}
        )

    picture_probe = probe(ffprobe, picture)
    revision_probe = probe(ffprobe, revision)
    picture_video = stream(picture_probe, "video")
    revision_video = stream(revision_probe, "video")
    picture_hash = video_stream_hash(ffmpeg, picture)
    revision_hash = video_stream_hash(ffmpeg, revision)
    check("video_stream_hash", picture_hash == revision_hash, picture_hash, revision_hash)

    picture_frames = picture_video.get("nb_read_frames") or picture_video.get("nb_frames")
    revision_frames = revision_video.get("nb_read_frames") or revision_video.get("nb_frames")
    if picture_frames is None or revision_frames is None:
        raise RuntimeError("frame counts are unavailable")
    check("video_frame_count", picture_frames == revision_frames, picture_frames, revision_frames)
    check(
        "video_dimensions",
        (picture_video.get("width"), picture_video.get("height"))
        == (revision_video.get("width"), revision_video.get("height")),
        [picture_video.get("width"), picture_video.get("height")],
        [revision_video.get("width"), revision_video.get("height")],
    )
    picture_fps = fps_value(
        picture_video.get("avg_frame_rate") or picture_video.get("r_frame_rate")
    )
    revision_fps = fps_value(
        revision_video.get("avg_frame_rate") or revision_video.get("r_frame_rate")
    )
    check(
        "video_frame_rate",
        picture_fps is not None
        and revision_fps is not None
        and abs(picture_fps - revision_fps) <= 0.01,
        picture_fps,
        revision_fps,
    )

    baseline_audio_stream = stream(probe(ffprobe, baseline_audio), "audio")
    revised_audio_stream = stream(probe(ffprobe, revised_audio), "audio")
    baseline_rate = int(baseline_audio_stream["sample_rate"])
    revised_rate = int(revised_audio_stream["sample_rate"])
    baseline_samples = audio_sample_count(baseline_audio_stream)
    revised_samples = audio_sample_count(revised_audio_stream)
    check("audio_sample_rate", baseline_rate == revised_rate, baseline_rate, revised_rate)
    check("audio_sample_count", baseline_samples == revised_samples, baseline_samples, revised_samples)

    decode = run([ffmpeg, "-v", "error", "-i", str(revision), "-f", "null", "-"])
    check("full_decode", decode.returncode == 0, 0, decode.returncode)

    loudness = run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostats",
            "-i",
            str(revision),
            "-af",
            (
                f"loudnorm=I={args.loudness_target_lufs}:"
                f"TP={args.max_true_peak_dbtp}:LRA=11:print_format=json"
            ),
            "-f",
            "null",
            "-",
        ]
    )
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
    check(
        "true_peak",
        true_peak <= args.max_true_peak_dbtp,
        f"<= {args.max_true_peak_dbtp} dBTP",
        true_peak,
    )

    silence = run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostats",
            "-i",
            str(revision),
            "-af",
            (
                f"silencedetect=noise={args.silence_threshold_db}dB:"
                f"d={args.silence_detect_min_s}"
            ),
            "-f",
            "null",
            "-",
        ]
    )
    if silence.returncode != 0:
        raise RuntimeError(silence.stderr[-3000:] or "silence analysis failed")
    silences = parse_silences(silence.stderr)
    excessive = [item for item in silences if item["duration_s"] >= args.max_silence_s]
    check(
        "speech_gap_limit",
        not excessive,
        f"no silence >= {args.max_silence_s}s",
        excessive,
    )

    transcript_status = "pending"
    transcript_report = None
    if bool(args.expected_transcript) != bool(args.revised_transcript):
        raise RuntimeError("expected and revised transcripts must be supplied together")
    if args.expected_transcript and args.revised_transcript:
        transcript_report = report.with_name(report.stem + "-transcript.json")
        comparison = run(
            [
                sys.executable,
                str(Path(__file__).with_name("compare_transcripts.py")),
                str(args.expected_transcript.expanduser().resolve()),
                str(args.revised_transcript.expanduser().resolve()),
                "--report",
                str(transcript_report),
                "--max-gap-s",
                str(args.max_silence_s),
            ]
        )
        transcript_status = "passed" if comparison.returncode == 0 else "failed"

    failures = [item for item in checks if not item["passed"]]
    mechanically_verified = not failures
    review_ready = (
        mechanically_verified
        and transcript_status == "passed"
        and args.human_listen_status == "approved"
    )
    status = "mechanical-failure"
    if mechanically_verified:
        status = "review-ready" if review_ready else "human-listen-pending"
    if args.human_listen_status == "rejected":
        status = "human-listen-rejected"

    payload = {
        "schema_version": 1,
        "mode": "picture-locked-audio-revision",
        "status": status,
        "mechanically_verified": mechanically_verified,
        "review_ready": review_ready,
        "picture_locked_video": {
            "path": str(picture),
            "sha256": sha256(picture),
            "video_stream_sha256": picture_hash,
            "frames": int(picture_frames),
        },
        "revised_video": {
            "path": str(revision),
            "sha256": sha256(revision),
            "video_stream_sha256": revision_hash,
            "frames": int(revision_frames),
        },
        "audio_timing": {
            "baseline_path": str(baseline_audio),
            "revised_path": str(revised_audio),
            "sample_rate_hz": revised_rate,
            "baseline_samples": baseline_samples,
            "revised_samples": revised_samples,
        },
        "audio_analysis": {
            "integrated_lufs": integrated,
            "true_peak_dbtp": true_peak,
            "silence_threshold_db": args.silence_threshold_db,
            "silence_detect_min_s": args.silence_detect_min_s,
            "max_silence_s": args.max_silence_s,
            "silences": silences,
            "excessive_silences": excessive,
        },
        "transcript_continuity": {
            "status": transcript_status,
            "report": str(transcript_report) if transcript_report else None,
        },
        "human_listening_review": args.human_listen_status,
        "checks": checks,
        "failures": failures,
    }
    report.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    passed = review_ready if args.require_review_ready else mechanically_verified
    print(
        json.dumps(
            {
                "passed": passed,
                "mechanically_verified": mechanically_verified,
                "review_ready": review_ready,
                "status": status,
                "failures": [item["name"] for item in failures],
                "report": str(report),
            }
        )
    )
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        FileNotFoundError,
        KeyError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
        json.JSONDecodeError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
