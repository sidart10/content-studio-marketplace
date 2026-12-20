#!/usr/bin/env python3
"""Render a picture-locked audio revision without changing the video stream."""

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
import tempfile
from pathlib import Path


sys.path.insert(0, str(engine_root()))
from tools.shared.hashing import sha256_file as sha256  # noqa: E402
from tools.shared.media import parse_loudnorm  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("picture_locked_video", type=Path)
    parser.add_argument("processed_audio", type=Path)
    parser.add_argument("output_video", type=Path)
    parser.add_argument("--mastered-audio", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--target-lufs", type=float, default=-14.0)
    parser.add_argument("--true-peak-dbtp", type=float, default=-1.5)
    parser.add_argument("--lra", type=float, default=11.0)
    parser.add_argument("--audio-bitrate", default="320k")
    parser.add_argument("--delivery-channels", type=int)
    parser.add_argument("--low-mid-frequency-hz", type=float, default=220.0)
    parser.add_argument("--low-mid-gain-db", type=float, default=0.0)
    parser.add_argument("--low-mid-q", type=float, default=0.9)
    parser.add_argument("--presence-frequency-hz", type=float, default=3200.0)
    parser.add_argument("--presence-gain-db", type=float, default=0.0)
    parser.add_argument("--presence-q", type=float, default=0.9)
    parser.add_argument("--air-frequency-hz", type=float, default=7200.0)
    parser.add_argument("--air-gain-db", type=float, default=0.0)
    return parser.parse_args()


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def require_success(completed: subprocess.CompletedProcess[str], label: str) -> None:
    if completed.returncode != 0:
        detail = completed.stderr[-4000:] or completed.stdout[-4000:] or "unknown error"
        raise RuntimeError(f"{label} failed: {detail}")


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
    require_success(completed, f"ffprobe {path.name}")
    return json.loads(completed.stdout)


def first_stream(payload: dict, codec_type: str) -> dict:
    stream = next(
        (item for item in payload.get("streams", []) if item.get("codec_type") == codec_type),
        None,
    )
    if not stream:
        raise RuntimeError(f"missing {codec_type} stream")
    return stream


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
    require_success(completed, f"video stream hash {path.name}")
    match = re.search(r"SHA256=([0-9a-f]{64})", completed.stdout)
    if not match:
        raise RuntimeError(f"could not parse video stream hash for {path}")
    return match.group(1)


def loudness_measurement(
    ffmpeg: str,
    path: Path,
    target_lufs: float,
    true_peak_dbtp: float,
    lra: float,
) -> dict:
    completed = run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostats",
            "-i",
            str(path),
            "-af",
            f"loudnorm=I={target_lufs}:TP={true_peak_dbtp}:LRA={lra}:print_format=json",
            "-f",
            "null",
            "-",
        ]
    )
    require_success(completed, f"loudness measurement {path.name}")
    return parse_loudnorm(completed.stderr)


def audio_sample_count(stream: dict) -> int:
    try:
        duration_ts = int(stream["duration_ts"])
        numerator, denominator = str(stream["time_base"]).split("/", 1)
        sample_rate = int(stream["sample_rate"])
        samples = duration_ts * int(numerator) * sample_rate / int(denominator)
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise RuntimeError("audio stream does not expose an exact sample count") from exc
    rounded = round(samples)
    if abs(samples - rounded) > 1e-6:
        raise RuntimeError(f"audio sample count is not integral: {samples}")
    return int(rounded)


def eq_filter(args: argparse.Namespace) -> str:
    filters: list[str] = []
    if args.low_mid_gain_db:
        filters.append(
            "equalizer="
            f"f={args.low_mid_frequency_hz}:t=q:w={args.low_mid_q}:g={args.low_mid_gain_db}"
        )
    if args.presence_gain_db:
        filters.append(
            "equalizer="
            f"f={args.presence_frequency_hz}:t=q:w={args.presence_q}:g={args.presence_gain_db}"
        )
    if args.air_gain_db:
        filters.append(f"highshelf=f={args.air_frequency_hz}:g={args.air_gain_db}")
    return ",".join(filters) if filters else "anull"


def main() -> int:
    args = parse_args()
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("ffmpeg and ffprobe are required")

    picture = args.picture_locked_video.expanduser().resolve()
    audio = args.processed_audio.expanduser().resolve()
    output = args.output_video.expanduser().resolve()
    master = args.mastered_audio.expanduser().resolve()
    report = (
        args.report.expanduser().resolve()
        if args.report
        else output.with_name(output.stem + "-audio-revision.json")
    )
    if not picture.is_file() or not audio.is_file():
        raise FileNotFoundError("picture-locked video and processed audio must exist")
    destinations = (output, master, report)
    if len(set(destinations)) != len(destinations):
        raise RuntimeError("output video, mastered audio, and report must use distinct paths")
    if report in {picture, audio}:
        raise RuntimeError("report must not overwrite an input")
    for destination in destinations:
        if destination.exists():
            raise FileExistsError(f"refusing to overwrite {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
    if picture in {output, master} or audio in {output, master}:
        raise RuntimeError("outputs must use new paths")

    picture_probe = probe(ffprobe, picture)
    picture_video = first_stream(picture_probe, "video")
    audio_probe = probe(ffprobe, audio)
    audio_stream = first_stream(audio_probe, "audio")
    sample_rate = int(audio_stream["sample_rate"])
    input_samples = audio_sample_count(audio_stream)
    filter_chain = eq_filter(args)

    with tempfile.TemporaryDirectory(prefix="audio-revision-", dir=output.parent) as temporary:
        temporary_dir = Path(temporary)
        prepared = temporary_dir / "prepared.wav"
        candidate_master = temporary_dir / "mastered.wav"
        candidate_video = temporary_dir / "review.mp4"

        prepared_result = run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-n",
                "-i",
                str(audio),
                "-af",
                filter_chain,
                "-ar",
                str(sample_rate),
                "-c:a",
                "pcm_s24le",
                str(prepared),
            ]
        )
        require_success(prepared_result, "audio EQ preparation")

        pass_one = loudness_measurement(
            ffmpeg,
            prepared,
            args.target_lufs,
            args.true_peak_dbtp,
            args.lra,
        )
        loudnorm_filter = (
            f"loudnorm=I={args.target_lufs}:LRA={args.lra}:TP={args.true_peak_dbtp}:"
            f"measured_I={pass_one['input_i']}:measured_TP={pass_one['input_tp']}:"
            f"measured_LRA={pass_one['input_lra']}:measured_thresh={pass_one['input_thresh']}:"
            f"offset={pass_one['target_offset']}:linear=true:print_format=summary"
        )
        master_result = run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-n",
                "-i",
                str(prepared),
                "-af",
                loudnorm_filter,
                "-ar",
                str(sample_rate),
                "-c:a",
                "pcm_s24le",
                str(candidate_master),
            ]
        )
        require_success(master_result, "two-pass loudness normalization")

        mastered_probe = probe(ffprobe, candidate_master)
        mastered_stream = first_stream(mastered_probe, "audio")
        mastered_samples = audio_sample_count(mastered_stream)
        if mastered_samples != input_samples:
            raise RuntimeError(
                f"audio timing changed: expected {input_samples} samples, got {mastered_samples}"
            )

        remux_command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-n",
            "-i",
            str(picture),
            "-i",
            str(candidate_master),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            args.audio_bitrate,
            "-ar",
            str(sample_rate),
        ]
        if args.delivery_channels:
            remux_command.extend(["-ac", str(args.delivery_channels)])
        remux_command.extend(["-movflags", "+faststart", str(candidate_video)])
        remux_result = run(remux_command)
        require_success(remux_result, "audio-only review remux")

        source_video_hash = video_stream_hash(ffmpeg, picture)
        revised_video_hash = video_stream_hash(ffmpeg, candidate_video)
        if source_video_hash != revised_video_hash:
            raise RuntimeError("picture lock failed: video stream changed")
        revised_probe = probe(ffprobe, candidate_video)
        revised_video = first_stream(revised_probe, "video")
        source_frames = picture_video.get("nb_read_frames") or picture_video.get("nb_frames")
        revised_frames = revised_video.get("nb_read_frames") or revised_video.get("nb_frames")
        if source_frames is None or revised_frames is None:
            raise RuntimeError("picture lock failed: frame counts are unavailable")
        if source_frames != revised_frames:
            raise RuntimeError(
                f"picture lock failed: frame count changed from {source_frames} to {revised_frames}"
            )

        final_loudness = loudness_measurement(
            ffmpeg,
            candidate_video,
            args.target_lufs,
            args.true_peak_dbtp,
            args.lra,
        )
        shutil.move(str(candidate_master), master)
        shutil.move(str(candidate_video), output)

    payload = {
        "schema_version": 1,
        "mode": "picture-locked-audio-revision",
        "picture_locked_video": str(picture),
        "processed_audio": str(audio),
        "output_video": str(output),
        "mastered_audio": str(master),
        "output_sha256": sha256(output),
        "mastered_audio_sha256": sha256(master),
        "video_stream_sha256": {
            "picture_locked": source_video_hash,
            "revision": revised_video_hash,
            "matched": True,
        },
        "frame_count": {
            "picture_locked": int(source_frames),
            "revision": int(revised_frames),
            "matched": True,
        },
        "audio_timing": {
            "sample_rate_hz": sample_rate,
            "input_samples": input_samples,
            "mastered_samples": mastered_samples,
            "matched": True,
        },
        "eq": {
            "filter": filter_chain,
            "low_mid": {
                "frequency_hz": args.low_mid_frequency_hz,
                "gain_db": args.low_mid_gain_db,
                "q": args.low_mid_q,
            },
            "presence": {
                "frequency_hz": args.presence_frequency_hz,
                "gain_db": args.presence_gain_db,
                "q": args.presence_q,
            },
            "air": {
                "frequency_hz": args.air_frequency_hz,
                "gain_db": args.air_gain_db,
            },
        },
        "delivery_loudness": {
            "integrated_lufs": float(final_loudness["input_i"]),
            "true_peak_dbtp": float(final_loudness["input_tp"]),
            "lra": float(final_loudness["input_lra"]),
        },
        "human_listening_review": "pending",
    }
    report.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "passed": True,
                "output": str(output),
                "report": str(report),
                "human_listening_review": "pending",
            }
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        FileExistsError,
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
