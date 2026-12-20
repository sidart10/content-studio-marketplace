"""ffprobe / ffmpeg measurement helpers (ffmpeg and ffprobe must be on PATH)."""

from __future__ import annotations

import json
import math
import re
import struct
import subprocess
from typing import Union
import os
from pathlib import Path

PathLike = Union[str, "os.PathLike[str]"]


def ffprobe_duration(path: PathLike) -> float:
    """Container duration in seconds from `format=duration`; 0.0 when ffprobe prints nothing."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    ).stdout.strip()
    return float(out or 0)


def parse_loudnorm(stderr: str) -> dict:
    """Last `loudnorm ... print_format=json` block from FFmpeg stderr (input_i, input_tp, ...)."""
    matches = re.findall(r"\{\s*\"input_i\".*?\}", stderr, flags=re.DOTALL)
    if not matches:
        raise RuntimeError("FFmpeg did not return loudness measurements")
    return json.loads(matches[-1])


def integrated_lufs(path: PathLike) -> float:
    """Integrated loudness (LUFS) from FFmpeg's ebur128 summary; raises IndexError if absent."""
    err = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
        capture_output=True, text=True,
    ).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", err)[-1])


# Containers a caption burn writes, and the audio codec each one carries as a Short master. Anything else in the
# source (PCM mu-law or 16-bit PCM from a phone or screen recording in a MOV, Opus, FLAC) is re-encoded.
_COPY_AUDIO = {".mp4": {"aac"}, ".m4v": {"aac"}, ".mov": {"aac"}}


def keep_audio_args(source: PathLike, out: PathLike) -> list[str]:
    """FFmpeg output options that carry every audio stream of `source` into `out` at its own level.

    Each stream is copied when its codec can sit in the output container (AAC in MP4, M4V or MOV); otherwise that
    stream gets one AAC encode with no filter, so its loudness stays as it is (a MOV with PCM mu-law audio fails in
    the MP4 muxer on a copy). The encoder keeps the sample rate and channels it supports: 48 kHz mono, stereo and 5.1
    pass unchanged, a 192 kHz source comes out at 96 kHz. A file can mix the two cases (an AAC track and a mu-law
    track), so the choice is made per stream. [] when the source has no audio. Never normalises: loudness is set
    once, upstream.
    """
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_name", "-of", "csv=p=0",
         str(source)], capture_output=True, text=True,
    )
    codecs = [line.strip().strip(",") for line in probe.stdout.splitlines() if line.strip().strip(",")]
    if not codecs:
        return []
    copyable = _COPY_AUDIO.get(Path(out).suffix.lower(), set())
    if all(codec in copyable for codec in codecs):
        return ["-c:a", "copy"]
    args: list[str] = []
    for n, codec in enumerate(codecs):
        args += [f"-c:a:{n}", "copy"] if codec in copyable else [f"-c:a:{n}", "aac", f"-b:a:{n}", "320k"]
    return args


def audio_input(path: PathLike) -> list[str]:
    """FFmpeg input options for regular audio and WAVs written to a pipe."""
    # RIFF data-size check adapted from lemo-opuscar core/render/mux.sh (MIT).
    with Path(path).open("rb") as audio:
        header = audio.read(12)
        if header[:4] == b"RIFF" and header[8:] == b"WAVE":
            size = os.fstat(audio.fileno()).st_size
            block_align = 0
            while (chunk := audio.read(8)) and len(chunk) == 8:
                length = struct.unpack("<I", chunk[4:])[0]
                if chunk[:4] == b"data" and length in (0, 0xFFFFFFFF):
                    if block_align and (size - audio.tell()) % block_align:
                        raise ValueError(f"audio {path} is cut off: streamed WAV ends within a sample frame")
                    return ["-ignore_length", "1", "-i", str(path)]
                if audio.tell() + length > size:
                    raise ValueError(f"audio {path} is cut off: WAV chunk exceeds file size")
                if chunk[:4] == b"data":
                    break
                next_chunk = audio.tell() + length + (length & 1)
                if chunk[:4] == b"fmt " and length >= 16:
                    block_align = struct.unpack_from("<H", audio.read(16), 12)[0]
                audio.seek(next_chunk)
    return ["-i", str(path)]


def _strict_audio_run(args: list[str], path: PathLike) -> subprocess.CompletedProcess:
    streamed = "-ignore_length" in args
    strict = [] if streamed else ["-xerror"]
    result = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *strict, *args],
                            capture_output=True, text=True)
    if result.returncode:
        detail = "\n".join(result.stderr.strip().splitlines()[-4:])
        raise ValueError(f"cannot decode or process audio {path}\n{detail}")
    # Some demuxers log an error and exit successfully. A streamed WAV marks its
    # last short packet as corrupt because its header has no data length.
    for log in result.stderr.splitlines():
        if streamed and re.fullmatch(
            r"\[.*?\] (?:Ignoring maximum wav data size(?:, file may be invalid)?|"
            r"Packet corrupt \(stream = \d+, dts = NOPTS\)\.?|corrupt input packet in stream \d+)", log
        ):
            continue
        if re.search(r"^\[.*?\].*(corrupt|invalid|error|truncat|overread|header missing)", log, re.IGNORECASE):
            raise ValueError(f"damaged audio {path}: {log}")
    return result


def require_audio(path: PathLike, expected_s: float = 0.0) -> float:
    """Decode the first audio stream and verify that the promised samples are present."""
    source = audio_input(path)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
         "stream=duration:format=format_name,duration", "-of", "json", *source],
        capture_output=True, text=True,
    )
    if probe.returncode or not (metadata := json.loads(probe.stdout)).get("streams"):
        raise ValueError(f"no readable audio stream in {path}")
    # Count decoded time from samples, independent of container PTS and video duration.
    result = _strict_audio_run(["-progress", "pipe:1", *source, "-map", "0:a:0",
                                "-af", "asetpts=N/SR/TB", "-f", "null", "-"], path)
    decoded = re.findall(r"^out_time_us=(\d+)$", result.stdout, re.MULTILINE)
    seconds = int(decoded[-1]) / 1_000_000 if decoded else 0
    declared = metadata["streams"][0].get("duration")
    if not declared and metadata["format"]["format_name"] in {"flac", "mp3", "wav"}:
        declared = metadata["format"].get("duration")
    if ("-ignore_length" in source or "Estimating duration from bitrate" in result.stderr
            or declared in (None, "N/A")):
        declared = 0
    required = max(float(declared), expected_s)
    if seconds <= 0 or seconds + 0.05 < required:
        raise ValueError(f"audio {path} is cut off: decoded {seconds:.3f} s, expected {required:.3f} s")
    return seconds


def normalize_audio(source: PathLike, out: PathLike, *, ceiling_db: float) -> str:
    """Two-pass Short loudness normalization followed by a latency-compensated limiter."""
    require_audio(source)
    inputs = audio_input(source)
    target = "loudnorm=I=-14:TP=-1.5:LRA=11"

    def measure(prefix: str) -> dict:
        result = _strict_audio_run([*inputs, "-map", "0:a:0", "-af", f"{prefix}{target}:print_format=json",
                                    "-f", "null", "-"], source)
        return parse_loudnorm(result.stderr)

    # Measured loudnorm and look-ahead compensation adapted from lemo-opuscar core/render/mux.sh (MIT).
    prefix = ""
    measured = measure(prefix)
    if float(measured["input_i"]) > 0:
        prefix = f"volume={-14 - float(measured['input_i']):.2f}dB,"
        measured = measure(prefix)
    fields = {"I": "input_i", "TP": "input_tp", "LRA": "input_lra", "thresh": "input_thresh"}
    if all(math.isfinite(float(measured[key])) for key in (*fields.values(), "target_offset")):
        params = "".join(f":measured_{field}={measured[key]}" for field, key in fields.items())
        loudnorm = f"{prefix}{target}{params}:offset={measured['target_offset']}:linear=true:print_format=json"
    else:
        # Valid silence and material below the loudness gate still have samples to preserve.
        loudnorm = "anull"
    ceiling = 10 ** (ceiling_db / 20)
    limiter = f"aresample=192000,alimiter=limit={ceiling:.6f}:level=false:latency=true,aresample=48000"
    result = _strict_audio_run(["-y", *inputs, "-map", "0:a:0", "-af", f"{loudnorm},{limiter}",
                                "-c:a", "pcm_f32le", str(out)], source)
    if loudnorm == "anull":
        return "below loudness gate"
    # FFmpeg can fall back to dynamic when linear gain would exceed TP or the LRA target.
    return parse_loudnorm(result.stderr)["normalization_type"].lower()
