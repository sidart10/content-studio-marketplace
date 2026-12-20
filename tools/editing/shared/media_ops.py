"""Portable local media processing runners backed by FFmpeg, FFprobe, and whisper.cpp.

Cross-platform (macOS, Linux, Windows): uses Python stdlib plus `ffmpeg`,
`ffprobe`, and optional `whisper-cli` subprocesses only, with zero OS-specific
helpers or private paths.
"""
from __future__ import annotations

import difflib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any, Callable, Mapping
import unicodedata

from tools.shared.http_safety import HttpSafetyError

_FFMPEG_INSTALL_HINT = (
    "Install FFmpeg/FFprobe (macOS: brew install ffmpeg; "
    "Ubuntu/Debian: sudo apt install ffmpeg; Windows: winget install Gyan.FFmpeg) "
    "and verify with `cs doctor`."
)

_WHISPER_INSTALL_HINT = (
    "Install whisper.cpp (`whisper-cli`) (macOS: brew install whisper-cpp; "
    "Linux/Windows: build whisper.cpp or use `cs transcribe` with OPENAI_API_KEY) "
    "and verify with `cs doctor`."
)

WHISPER_MODEL_HINT = (
    "Download a whisper.cpp model, e.g.: mkdir -p ~/.local/share/whisper-cpp/models && "
    "curl -L -o ~/.local/share/whisper-cpp/models/ggml-base.en.bin "
    "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin "
    "(or set WHISPER_MODEL=/path/to/ggml.bin, or use `cs transcribe` with OPENAI_API_KEY)."
)

WHISPER_MODEL_PREFERENCE: tuple[str, ...] = (
    "ggml-large-v3-turbo-q5_0.bin",
    "ggml-large-v3-turbo.bin",
    "ggml-medium.en.bin",
    "ggml-small.en.bin",
    "ggml-base.en.bin",
)

_SYSTEM_WHISPER_DIRS: tuple[Path, ...] = (
    Path("/opt/homebrew/share/whisper-cpp"),
    Path("/usr/local/share/whisper-cpp"),
)

CAPTION_PRESETS: dict[str, dict[str, int]] = {
    "landscape": {"font_size": 20, "margin_v": 40},
    "vertical": {"font_size": 18, "margin_v": 96},
}

_SILENCE_START_RE = re.compile(r"silence_start:\s*([-0-9.eE+]+)")
_SILENCE_END_RE = re.compile(r"silence_end:\s*([-0-9.eE+]+)")
_EBUR128_I_RE = re.compile(r"^\s*I:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*LUFS\s*$", re.MULTILINE)
_SENTENCE_END_RE = re.compile(r"[.?!।。][\"')\]]*$")


def _require_binary(name: str, *, hint: str | None = None) -> str:
    resolved = shutil.which(name)
    if not resolved:
        raise HttpSafetyError(
            "missing_binary",
            name,
            hint=hint or _FFMPEG_INSTALL_HINT,
        )
    return resolved


def _run_cmd(
    cmd: list[str],
    *,
    field_name: str,
    cwd: Path | str | None = None,
) -> subprocess.CompletedProcess[str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, cwd=cwd)
    except FileNotFoundError:
        binary = Path(cmd[0]).name if cmd else field_name
        raise HttpSafetyError("missing_binary", binary, hint=_FFMPEG_INSTALL_HINT) from None
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        lines = [line.strip() for line in detail.splitlines() if line.strip()]
        tail = " | ".join(lines[-4:])[:400] if lines else f"exit status {proc.returncode}"
        raise HttpSafetyError("ffmpeg_failed", field_name, hint=tail)
    return proc


def _parse_fps(raw: Any) -> float | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if "/" in text:
        parts = text.split("/", 1)
        try:
            num = float(parts[0])
            den = float(parts[1])
        except ValueError:
            return None
        if den == 0.0 or num <= 0.0:
            return None
        return round(num / den, 3)
    try:
        val = float(text)
    except ValueError:
        return None
    return round(val, 3) if val > 0.0 else None


def _escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape a filesystem path for FFmpeg filter options on POSIX and Windows."""
    posix = path.resolve().as_posix()
    escaped = posix.replace("\\", "\\\\")
    escaped = escaped.replace(":", "\\:")
    escaped = escaped.replace("'", "\\'")
    escaped = escaped.replace("[", "\\[").replace("]", "\\]")
    return escaped


def _audio_codec_args(output_path: Path) -> list[str]:
    suffix = output_path.suffix.lower()
    if suffix == ".wav":
        return ["-c:a", "pcm_s16le"]
    if suffix == ".mp3":
        return ["-c:a", "libmp3lame", "-b:a", "192k"]
    if suffix == ".flac":
        return ["-c:a", "flac"]
    if suffix in (".ogg", ".opus"):
        return ["-c:a", "libopus", "-b:a", "160k"]
    return ["-c:a", "aac", "-b:a", "192k"]


def _measure_integrated_lufs(media_path: Path) -> float | None:
    ffmpeg = _require_binary("ffmpeg")
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-nostats",
        "-i",
        str(media_path),
        "-vn",
        "-af",
        "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
        "-f",
        "null",
        "-",
    ]
    proc = _run_cmd(cmd, field_name=str(media_path))
    stderr = proc.stderr or ""
    brace_start = stderr.rfind("{")
    brace_end = stderr.rfind("}")
    if brace_start != -1 and brace_end > brace_start:
        try:
            payload = json.loads(stderr[brace_start : brace_end + 1])
            raw_i = payload.get("input_i")
            if raw_i is not None and str(raw_i).lower() not in ("-inf", "inf", "nan"):
                return round(float(raw_i), 2)
        except (ValueError, TypeError, json.JSONDecodeError):
            pass

    # Fallback: ebur128 summary scan
    ebur_cmd = [
        ffmpeg,
        "-hide_banner",
        "-nostats",
        "-i",
        str(media_path),
        "-vn",
        "-af",
        "ebur128=framelog=quiet",
        "-f",
        "null",
        "-",
    ]
    ebur_proc = _run_cmd(ebur_cmd, field_name=str(media_path))
    matches = _EBUR128_I_RE.findall(ebur_proc.stderr or "")
    if matches:
        try:
            return round(float(matches[-1]), 2)
        except ValueError:
            return None
    return None


def probe_media(path: Path, *, measure_lufs: bool = False) -> dict[str, Any]:
    """Inspect a local media file with ffprobe and optional FFmpeg LUFS loudness."""
    ffprobe = _require_binary("ffprobe")
    media_path = Path(path).expanduser().resolve()
    if not media_path.is_file():
        raise HttpSafetyError(
            "file_not_found",
            str(media_path),
            hint="Provide an existing media file path.",
        )

    cmd = [
        ffprobe,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(media_path),
    ]
    proc = _run_cmd(cmd, field_name=str(media_path))
    try:
        raw = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise HttpSafetyError("probe_parse_error", str(media_path), hint=str(exc)) from None

    fmt = raw.get("format") if isinstance(raw.get("format"), dict) else {}
    streams = raw.get("streams") if isinstance(raw.get("streams"), list) else []

    duration_s = 0.0
    if fmt.get("duration") is not None:
        try:
            duration_s = float(fmt["duration"])
        except (ValueError, TypeError):
            duration_s = 0.0
    if duration_s <= 0.0:
        stream_durs: list[float] = []
        for st in streams:
            if isinstance(st, dict) and st.get("duration") is not None:
                try:
                    stream_durs.append(float(st["duration"]))
                except (ValueError, TypeError):
                    pass
        if stream_durs:
            duration_s = max(stream_durs)

    try:
        size_bytes = int(fmt["size"]) if fmt.get("size") is not None else media_path.stat().st_size
    except (ValueError, TypeError):
        size_bytes = media_path.stat().st_size

    video_info: dict[str, Any] | None = None
    audio_info: dict[str, Any] | None = None

    for st in streams:
        if not isinstance(st, dict):
            continue
        codec_type = st.get("codec_type")
        disposition = st.get("disposition") if isinstance(st.get("disposition"), dict) else {}
        if codec_type == "video" and video_info is None and not disposition.get("attached_pic"):
            width = int(st["width"]) if st.get("width") is not None else None
            height = int(st["height"]) if st.get("height") is not None else None
            fps = _parse_fps(st.get("avg_frame_rate")) or _parse_fps(st.get("r_frame_rate"))
            video_info = {
                "width": width,
                "height": height,
                "fps": fps,
                "codec": st.get("codec_name"),
            }
        elif codec_type == "audio" and audio_info is None:
            sample_rate = int(st["sample_rate"]) if st.get("sample_rate") else None
            channels = int(st["channels"]) if st.get("channels") is not None else None
            audio_info = {
                "codec": st.get("codec_name"),
                "sample_rate": sample_rate,
                "channels": channels,
            }

    result: dict[str, Any] = {
        "ok": True,
        "path": str(media_path),
        "duration_s": round(duration_s, 3),
        "size_bytes": size_bytes,
        "video": video_info,
        "audio": audio_info,
    }
    if measure_lufs:
        result["integrated_lufs"] = _measure_integrated_lufs(media_path) if audio_info is not None else None
    return result


def _detect_silences(
    ffmpeg: str,
    input_path: Path,
    *,
    noise_db: float,
    min_silence: float,
    duration_s: float,
) -> list[tuple[float, float]]:
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-i",
        str(input_path),
        "-af",
        f"silencedetect=noise={noise_db}dB:d={min_silence}",
        "-f",
        "null",
        "-",
    ]
    proc = _run_cmd(cmd, field_name=str(input_path))
    silences: list[tuple[float, float]] = []
    current_start: float | None = None
    for line in (proc.stderr or "").splitlines():
        m_start = _SILENCE_START_RE.search(line)
        if m_start:
            try:
                current_start = max(0.0, min(duration_s, float(m_start.group(1))))
            except ValueError:
                current_start = None
            continue
        m_end = _SILENCE_END_RE.search(line)
        if m_end and current_start is not None:
            try:
                end_val = max(current_start, min(duration_s, float(m_end.group(1))))
            except ValueError:
                end_val = current_start
            if end_val > current_start:
                silences.append((current_start, end_val))
            current_start = None
    if current_start is not None and duration_s > current_start:
        silences.append((current_start, duration_s))
    return silences


def _compute_kept_intervals(
    silences: list[tuple[float, float]],
    *,
    duration_s: float,
    pad_s: float,
) -> list[tuple[float, float]]:
    if duration_s <= 0.0:
        return []
    if not silences:
        return [(0.0, duration_s)]

    raw_kept: list[tuple[float, float]] = []
    cursor = 0.0
    for s_start, s_end in sorted(silences):
        if s_start > cursor + 0.005:
            raw_kept.append((cursor, s_start))
        cursor = max(cursor, s_end)
    if duration_s > cursor + 0.005:
        raw_kept.append((cursor, duration_s))

    padded: list[tuple[float, float]] = []
    for start, end in raw_kept:
        p_start = max(0.0, start - pad_s)
        p_end = min(duration_s, end + pad_s)
        if p_end - p_start > 0.01:
            padded.append((p_start, p_end))

    if not padded:
        return []

    merged: list[tuple[float, float]] = [padded[0]]
    for start, end in padded[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + 0.01:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def cut_silence(
    input_path: Path,
    output_path: Path,
    *,
    noise_db: float = -35.0,
    min_silence: float = 0.45,
    pad_s: float = 0.08,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Detect silent spans via FFmpeg silencedetect and trim/concat kept intervals."""
    ffmpeg = _require_binary("ffmpeg")
    if min_silence <= 0:
        raise HttpSafetyError("invalid_argument", "min_silence", hint="min_silence must be positive.")
    if pad_s < 0:
        raise HttpSafetyError("invalid_argument", "pad_s", hint="pad_s must be non-negative.")

    inp = Path(input_path).expanduser().resolve()
    out = Path(output_path).expanduser().resolve()
    info = probe_media(inp)
    if info["audio"] is None:
        raise HttpSafetyError("no_audio_stream", str(inp), hint="Silence cutting requires an audio stream.")

    duration_s = float(info["duration_s"])
    has_video = info["video"] is not None
    silences = _detect_silences(
        ffmpeg,
        inp,
        noise_db=noise_db,
        min_silence=min_silence,
        duration_s=duration_s,
    )
    kept = _compute_kept_intervals(silences, duration_s=duration_s, pad_s=pad_s)
    kept_duration = sum(end - start for start, end in kept)

    cmd: list[str] = []
    if kept:
        filter_parts: list[str] = []
        if has_video:
            concat_inputs: list[str] = []
            for idx, (start, end) in enumerate(kept):
                filter_parts.append(
                    f"[0:v]trim=start={start:.4f}:end={end:.4f},setpts=PTS-STARTPTS[v{idx}]"
                )
                filter_parts.append(
                    f"[0:a]atrim=start={start:.4f}:end={end:.4f},asetpts=PTS-STARTPTS[a{idx}]"
                )
                concat_inputs.append(f"[v{idx}][a{idx}]")
            if len(kept) == 1:
                out_v, out_a = "[v0]", "[a0]"
            else:
                filter_parts.append(f"{''.join(concat_inputs)}concat=n={len(kept)}:v=1:a=1[outv][outa]")
                out_v, out_a = "[outv]", "[outa]"
            cmd = [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-i",
                str(inp),
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                out_v,
                "-map",
                out_a,
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(out),
            ]
        else:
            concat_inputs = []
            for idx, (start, end) in enumerate(kept):
                filter_parts.append(
                    f"[0:a]atrim=start={start:.4f}:end={end:.4f},asetpts=PTS-STARTPTS[a{idx}]"
                )
                concat_inputs.append(f"[a{idx}]")
            if len(kept) == 1:
                out_a = "[a0]"
            else:
                filter_parts.append(f"{''.join(concat_inputs)}concat=n={len(kept)}:v=0:a=1[outa]")
                out_a = "[outa]"
            cmd = [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-i",
                str(inp),
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                out_a,
                *_audio_codec_args(out),
                str(out),
            ]

    if not dry_run:
        if not kept:
            raise HttpSafetyError(
                "no_non_silent_segments",
                str(inp),
                hint="Entire audio track was classified as silence; raise noise_db or min_silence.",
            )
        out.parent.mkdir(parents=True, exist_ok=True)
        _run_cmd(cmd, field_name=str(out))

    return {
        "ok": True,
        "dry_run": dry_run,
        "input": str(inp),
        "output": str(out),
        "has_video": has_video,
        "original_duration_s": round(duration_s, 3),
        "kept_duration_s": round(kept_duration, 3),
        "removed_duration_s": round(max(0.0, duration_s - kept_duration), 3),
        "silences": [{"start": round(s, 3), "end": round(e, 3)} for s, e in silences],
        "kept_intervals": [{"start": round(s, 3), "end": round(e, 3)} for s, e in kept],
        "command": cmd,
    }


def mix_audio(
    voice_path: Path,
    output_path: Path,
    *,
    music_path: Path | None = None,
    music_db: float = -20.0,
    target_lufs: float = -14.0,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Normalize voice or mix voice with an attenuated/looped music bed to target LUFS."""
    ffmpeg = _require_binary("ffmpeg")
    voice = Path(voice_path).expanduser().resolve()
    if not voice.is_file():
        raise HttpSafetyError("file_not_found", str(voice), hint="Provide an existing voice audio file.")

    music: Path | None = None
    if music_path is not None:
        music = Path(music_path).expanduser().resolve()
        if not music.is_file():
            raise HttpSafetyError("file_not_found", str(music), hint="Provide an existing music bed file.")

    out = Path(output_path).expanduser().resolve()
    codec_args = _audio_codec_args(out)

    if music is None:
        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-i",
            str(voice),
            "-vn",
            "-af",
            f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11",
            "-ar",
            "48000",
            *codec_args,
            str(out),
        ]
    else:
        filter_complex = (
            "[0:a]aformat=sample_rates=48000:channel_layouts=stereo[voice];"
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={music_db}dB[bed];"
            f"[voice][bed]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11[outa]"
        )
        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-i",
            str(voice),
            "-stream_loop",
            "-1",
            "-i",
            str(music),
            "-filter_complex",
            filter_complex,
            "-map",
            "[outa]",
            "-ar",
            "48000",
            *codec_args,
            str(out),
        ]

    if not dry_run:
        out.parent.mkdir(parents=True, exist_ok=True)
        _run_cmd(cmd, field_name=str(out))

    return {
        "ok": True,
        "dry_run": dry_run,
        "voice": str(voice),
        "music": str(music) if music else None,
        "output": str(out),
        "music_db": music_db if music else None,
        "target_lufs": target_lufs,
        "command": cmd,
    }


def _format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def generate_caption_srt(
    text: str,
    output_path: Path,
    *,
    duration_s: float,
    max_words_per_cue: int = 7,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Split text into evenly timed SRT caption cues across duration_s."""
    if duration_s <= 0:
        raise HttpSafetyError("invalid_duration", "duration_s", hint="duration_s must be positive.")
    if max_words_per_cue < 1:
        raise HttpSafetyError(
            "invalid_argument",
            "max_words_per_cue",
            hint="max_words_per_cue must be at least 1.",
        )

    words = text.split()
    if not words:
        raise HttpSafetyError("empty_text", "text", hint="Provide non-empty caption text.")

    chunks = [
        " ".join(words[i : i + max_words_per_cue])
        for i in range(0, len(words), max_words_per_cue)
    ]
    step = duration_s / len(chunks)
    cues: list[dict[str, Any]] = []
    srt_blocks: list[str] = []

    for idx, chunk in enumerate(chunks, start=1):
        start_s = (idx - 1) * step
        end_s = duration_s if idx == len(chunks) else idx * step
        start_tc = _format_srt_timestamp(start_s)
        end_tc = _format_srt_timestamp(end_s)
        cues.append(
            {
                "index": idx,
                "start_s": round(start_s, 3),
                "end_s": round(end_s, 3),
                "text": chunk,
            }
        )
        srt_blocks.append(f"{idx}\n{start_tc} --> {end_tc}\n{chunk}\n")

    out = Path(output_path).expanduser().resolve()
    if not dry_run:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(srt_blocks), encoding="utf-8")

    return {
        "ok": True,
        "dry_run": dry_run,
        "output": str(out),
        "cue_count": len(cues),
        "duration_s": round(duration_s, 3),
        "max_words_per_cue": max_words_per_cue,
        "cues": cues,
    }


def _subtitle_filter(
    srt_path: Path | str,
    *,
    preset: str = "landscape",
    font_size: int | None = None,
    margin_v: int | None = None,
) -> str:
    if preset not in CAPTION_PRESETS:
        raise HttpSafetyError(
            "invalid_preset",
            "preset",
            hint=f"preset must be one of: {', '.join(sorted(CAPTION_PRESETS))}.",
        )
    defaults = CAPTION_PRESETS[preset]
    resolved_font_size = defaults["font_size"] if font_size is None else font_size
    resolved_margin_v = defaults["margin_v"] if margin_v is None else margin_v
    if resolved_font_size < 1:
        raise HttpSafetyError("invalid_argument", "font_size", hint="font_size must be a positive integer.")
    if resolved_margin_v < 0:
        raise HttpSafetyError("invalid_argument", "margin_v", hint="margin_v must be non-negative.")

    escaped = srt_path if isinstance(srt_path, str) else _escape_ffmpeg_filter_path(srt_path)
    style = (
        f"FontSize={resolved_font_size},PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
        f"BorderStyle=1,Outline=2,Shadow=1,MarginV={resolved_margin_v}"
    )
    return f"subtitles=filename='{escaped}':force_style='{style}'"


def _resolve_home(source_env: Mapping[str, str]) -> Path:
    for key in ("HOME", "USERPROFILE"):
        val = source_env.get(key)
        if val and val.strip():
            return Path(val).expanduser()
    return Path.home()


def _pick_whisper_model_in_dir(directory: Path) -> Path | None:
    if not directory.is_dir():
        return None
    for name in WHISPER_MODEL_PREFERENCE:
        candidate = directory / name
        if candidate.is_file():
            return candidate.resolve()
    try:
        fallback = sorted(
            (p for p in directory.glob("ggml-*.bin") if p.is_file()),
            key=lambda p: p.name,
        )
    except OSError:
        return None
    return fallback[0].resolve() if fallback else None


def _creator_model_roots(workspace_root: Path | None) -> list[Path]:
    if workspace_root is None:
        return []
    ws = Path(workspace_root).expanduser().resolve()
    cfg_path = ws / "creator.json"
    if not cfg_path.is_file():
        return []
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(raw, dict):
        return []
    storage = raw.get("storage")
    if not isinstance(storage, dict):
        return []
    raw_roots = storage.get("model_roots")
    if not isinstance(raw_roots, list):
        return []
    roots: list[Path] = []
    for entry in raw_roots:
        if isinstance(entry, str) and entry.strip():
            cand = Path(entry.strip()).expanduser()
            if not cand.is_absolute():
                cand = ws / cand
            roots.append(cand)
    return roots


def find_whisper_model(
    *,
    explicit_model: Path | str | None = None,
    workspace_root: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> Path | None:
    """Locate a local whisper.cpp `ggml-*.bin` model across standard roots."""
    if explicit_model is not None:
        if not isinstance(explicit_model, str) or explicit_model.strip():
            cand = Path(explicit_model).expanduser()
            if cand.is_file():
                return cand.resolve()
            if cand.is_dir():
                return _pick_whisper_model_in_dir(cand)
            return None

    source_env = os.environ if env is None else env
    env_model = (source_env.get("WHISPER_MODEL") or "").strip()
    if env_model:
        cand = Path(env_model).expanduser()
        if cand.is_file():
            return cand.resolve()
        if cand.is_dir():
            found = _pick_whisper_model_in_dir(cand)
            if found is not None:
                return found

    for root in _creator_model_roots(workspace_root):
        if root.is_file():
            return root.resolve()
        if root.is_dir():
            for sub in (root, root / "whisper-cpp", root / "whisper-cpp" / "models"):
                found = _pick_whisper_model_in_dir(sub)
                if found is not None:
                    return found

    home = _resolve_home(source_env)
    search_dirs: list[Path] = [
        home / ".local" / "share" / "whisper-cpp" / "models",
        home / ".cache" / "whisper-cpp" / "models",
        *_SYSTEM_WHISPER_DIRS,
    ]
    local_app_data = (source_env.get("LOCALAPPDATA") or "").strip()
    if local_app_data:
        search_dirs.append(Path(local_app_data) / "whisper-cpp" / "models")

    for directory in search_dirs:
        found = _pick_whisper_model_in_dir(directory)
        if found is not None:
            return found

    return None


def _resolve_script_text(script_text: Path | str | None) -> str | None:
    if script_text is None:
        return None
    if isinstance(script_text, Path):
        p = script_text.expanduser().resolve()
        if not p.is_file():
            raise HttpSafetyError("file_not_found", str(p), hint="Provide an existing script file.")
        return p.read_text(encoding="utf-8")
    stripped = script_text.strip()
    if stripped and "\n" not in script_text and len(stripped) < 1024:
        cand = Path(stripped).expanduser()
        try:
            if cand.suffix.lower() in (".txt", ".md") and cand.is_file():
                return cand.read_text(encoding="utf-8")
        except OSError:
            pass
    return script_text


def _has_word_char(text: str) -> bool:
    return any(unicodedata.category(ch)[0] in ("L", "N") for ch in text)


def _starts_with_word_char(text: str) -> bool:
    return bool(text) and unicodedata.category(text[0])[0] in ("L", "N")


def _parse_whisper_words(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    transcription = payload.get("transcription")
    if not isinstance(transcription, list):
        raise HttpSafetyError(
            "whisper_parse_error",
            "transcription",
            hint="whisper-cli JSON output did not contain a transcription list.",
        )
    heard: list[dict[str, Any]] = []
    for seg in transcription:
        if not isinstance(seg, dict):
            continue
        raw_text = seg.get("text")
        if not isinstance(raw_text, str):
            continue
        token = raw_text.strip()
        if not token:
            continue
        if re.fullmatch(r"\[(?:_[^\]]+|BLANK_AUDIO)\]", token):
            continue
        offsets = seg.get("offsets") if isinstance(seg.get("offsets"), dict) else {}
        try:
            start_s = float(offsets.get("from", 0.0)) / 1000.0
            end_s = float(offsets.get("to", start_s * 1000.0)) / 1000.0
        except (TypeError, ValueError):
            continue
        if end_s < start_s:
            end_s = start_s
        has_word_char = _has_word_char(token)
        is_contraction = (
            token.startswith(("'", "\u2019"))
            or (not raw_text[0].isspace() and token.lower() in ("n't", "n\u2019t"))
        )
        is_suffix = (
            is_contraction
            or not has_word_char
            or (not raw_text[0].isspace() and not _starts_with_word_char(token))
        )
        if heard and is_suffix:
            heard[-1]["end_s"] = max(heard[-1]["end_s"], round(end_s, 3))
            heard[-1]["w"] = heard[-1]["w"] + token
        else:
            heard.append(
                {
                    "w": token,
                    "start_s": round(start_s, 3),
                    "end_s": round(end_s, 3),
                }
            )
    return heard


def _norm_word(word: str) -> str:
    return "".join(ch for ch in word.lower() if unicodedata.category(ch)[0] in ("L", "M", "N"))


def _align_script_words(
    script_text: str,
    heard: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    script_words = script_text.split()
    if not script_words:
        raise HttpSafetyError("empty_text", "script_text", hint="Provide non-empty script text for alignment.")
    if not heard:
        return []

    s_norm = [_norm_word(w) for w in script_words]
    h_norm = [_norm_word(item["w"]) for item in heard]

    aligned: list[tuple[float, float] | None] = [None] * len(script_words)
    matcher = difflib.SequenceMatcher(None, s_norm, h_norm, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                item = heard[j1 + offset]
                aligned[i1 + offset] = (float(item["start_s"]), float(item["end_s"]))
        elif tag == "replace":
            span_start = float(heard[j1]["start_s"])
            span_end = max(span_start, float(heard[j2 - 1]["end_s"]))
            count = i2 - i1
            for offset in range(count):
                w_start = span_start + (span_end - span_start) * (offset / count)
                w_end = span_start + (span_end - span_start) * ((offset + 1) / count)
                aligned[i1 + offset] = (w_start, w_end)

    # Interpolate any unmatched ("delete") runs between neighboring timed words.
    total = len(aligned)
    idx = 0
    while idx < total:
        if aligned[idx] is not None:
            idx += 1
            continue
        run_start = idx
        while idx < total and aligned[idx] is None:
            idx += 1
        run_end = idx
        count = run_end - run_start

        prev_timing = aligned[run_start - 1] if run_start > 0 else None
        next_timing = aligned[run_end] if run_end < total else None

        if prev_timing is not None and next_timing is not None:
            anchor_start = prev_timing[1]
            anchor_end = max(anchor_start, next_timing[0])
        elif prev_timing is not None:
            anchor_start = prev_timing[1]
            anchor_end = max(anchor_start, float(heard[-1]["end_s"]))
        elif next_timing is not None:
            next_start = next_timing[0]
            first_heard = float(heard[0]["start_s"])
            anchor_start = first_heard if first_heard < next_start else 0.0
            anchor_end = max(anchor_start, next_start)
        else:
            anchor_start = float(heard[0]["start_s"])
            anchor_end = max(anchor_start, float(heard[-1]["end_s"]))

        for offset in range(count):
            w_start = anchor_start + (anchor_end - anchor_start) * (offset / count)
            w_end = anchor_start + (anchor_end - anchor_start) * ((offset + 1) / count)
            aligned[run_start + offset] = (w_start, w_end)

    result: list[dict[str, Any]] = []
    for word, timing in zip(script_words, aligned):
        start_s, end_s = timing if timing is not None else (0.0, 0.0)
        end_s = max(start_s, end_s)
        result.append(
            {
                "w": word,
                "start_s": round(start_s, 3),
                "end_s": round(end_s, 3),
            }
        )
    return result


def _group_words_to_cues(
    words: list[dict[str, Any]],
    *,
    max_words: int = 6,
    pause_gap_s: float = 0.6,
) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []
    buf: list[dict[str, Any]] = []

    def _flush() -> None:
        if not buf:
            return
        start_s = float(buf[0]["start_s"])
        end_s = max(start_s, float(buf[-1]["end_s"]))
        cues.append(
            {
                "index": len(cues) + 1,
                "start_s": round(start_s, 3),
                "end_s": round(end_s, 3),
                "text": " ".join(item["w"] for item in buf),
            }
        )
        buf.clear()

    for word in words:
        if buf:
            gap = float(word["start_s"]) - float(buf[-1]["end_s"])
            if gap > pause_gap_s:
                _flush()
        buf.append(word)
        if len(buf) >= max_words or _SENTENCE_END_RE.search(word["w"]):
            _flush()

    _flush()
    return cues


def transcribe_local_whisper(
    ctx: Any | None,
    media_path: Path | str,
    srt_out: Path | str,
    *,
    words_out: Path | str | None = None,
    model: Path | str | None = None,
    language: str = "en",
    max_words: int = 6,
    script_text: Path | str | None = None,
    dry_run: bool = False,
    which_fn: Callable[[str], str | None] | None = None,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    workspace_root: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Transcribe local audio/video offline via FFmpeg + `whisper-cli` into SRT & word timings."""
    if max_words < 1:
        raise HttpSafetyError("invalid_argument", "max_words", hint="max_words must be at least 1.")

    media = Path(media_path).expanduser().resolve()
    if not media.is_file():
        raise HttpSafetyError("file_not_found", str(media), hint="Provide an existing audio or video file.")

    srt = Path(srt_out).expanduser().resolve()
    words_target = Path(words_out).expanduser().resolve() if words_out is not None else None

    resolved_script = _resolve_script_text(script_text)
    if resolved_script is not None and not resolved_script.split():
        raise HttpSafetyError("empty_text", "script_text", hint="Provide non-empty script text for alignment.")

    resolver = which_fn or shutil.which
    runner = run_fn or subprocess.run

    ffmpeg_bin = resolver("ffmpeg")
    if not ffmpeg_bin:
        raise HttpSafetyError("missing_binary", "ffmpeg", hint=_FFMPEG_INSTALL_HINT)
    whisper_bin = resolver("whisper-cli")
    if not whisper_bin:
        raise HttpSafetyError("missing_binary", "whisper-cli", hint=_WHISPER_INSTALL_HINT)

    ws_root = workspace_root
    if ws_root is None and ctx is not None and hasattr(ctx, "workspace"):
        ws_root = getattr(ctx, "workspace")

    effective_env: Mapping[str, str] | None = env
    if effective_env is None and ctx is not None and hasattr(ctx, "get_key") and not os.environ.get("WHISPER_MODEL"):
        ctx_model = ctx.get_key("WHISPER_MODEL")
        if ctx_model:
            effective_env = {**os.environ, "WHISPER_MODEL": ctx_model}

    model_path = find_whisper_model(
        explicit_model=model,
        workspace_root=ws_root,
        env=effective_env,
    )
    if model_path is None:
        raise HttpSafetyError("missing_whisper_model", "model", hint=WHISPER_MODEL_HINT)

    ffmpeg_preview = [
        ffmpeg_bin,
        "-v",
        "error",
        "-y",
        "-i",
        str(media),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        "<tmp>/audio.wav",
    ]
    whisper_preview = [
        whisper_bin,
        "-m",
        str(model_path),
        "-f",
        "<tmp>/audio.wav",
        "-l",
        language,
        "-ml",
        "1",
        "-sow",
        "-oj",
        "-of",
        "<tmp>/whisper",
        "-np",
    ]

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "media": str(media),
            "model": str(model_path),
            "language": language,
            "max_words": max_words,
            "script_aligned": resolved_script is not None,
            "srt_out": str(srt),
            "words_out": str(words_target) if words_target is not None else None,
            "commands": [ffmpeg_preview, whisper_preview],
        }

    with tempfile.TemporaryDirectory(prefix="cs-whisper-") as td:
        tmp = Path(td)
        wav_path = tmp / "audio.wav"
        out_prefix = tmp / "whisper"

        ffmpeg_cmd = [
            ffmpeg_bin,
            "-v",
            "error",
            "-y",
            "-i",
            str(media),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(wav_path),
        ]
        try:
            ff_proc = runner(ffmpeg_cmd, capture_output=True, text=True, check=False)
        except FileNotFoundError:
            raise HttpSafetyError("missing_binary", "ffmpeg", hint=_FFMPEG_INSTALL_HINT) from None
        if ff_proc.returncode != 0:
            detail = (ff_proc.stderr or ff_proc.stdout or "").strip()
            lines = [line.strip() for line in detail.splitlines() if line.strip()]
            tail = " | ".join(lines[-4:])[:400] if lines else f"exit status {ff_proc.returncode}"
            raise HttpSafetyError("ffmpeg_failed", str(media), hint=tail)

        whisper_cmd = [
            whisper_bin,
            "-m",
            str(model_path),
            "-f",
            str(wav_path),
            "-l",
            language,
            "-ml",
            "1",
            "-sow",
            "-oj",
            "-of",
            str(out_prefix),
            "-np",
        ]
        try:
            wh_proc = runner(whisper_cmd, capture_output=True, text=True, check=False)
        except FileNotFoundError:
            raise HttpSafetyError("missing_binary", "whisper-cli", hint=_WHISPER_INSTALL_HINT) from None
        if wh_proc.returncode != 0:
            detail = (wh_proc.stderr or wh_proc.stdout or "").strip()
            lines = [line.strip() for line in detail.splitlines() if line.strip()]
            tail = " | ".join(lines[-4:])[:400] if lines else f"exit status {wh_proc.returncode}"
            raise HttpSafetyError("whisper_failed", str(media), hint=tail)

        json_path = tmp / "whisper.json"
        if not json_path.is_file():
            raise HttpSafetyError(
                "whisper_output_missing",
                str(json_path),
                hint="whisper-cli exited cleanly without producing a JSON transcript.",
            )
        try:
            raw_payload = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HttpSafetyError("whisper_parse_error", str(json_path), hint=str(exc)) from None

    words = _parse_whisper_words(raw_payload)
    if not words:
        raise HttpSafetyError(
            "empty_transcript",
            str(media),
            hint="whisper-cli detected no speech in the media file.",
        )

    if resolved_script is not None:
        words = _align_script_words(resolved_script, words)

    cues = _group_words_to_cues(words, max_words=max_words, pause_gap_s=0.6)
    srt_blocks = [
        f"{cue['index']}\n{_format_srt_timestamp(cue['start_s'])} --> {_format_srt_timestamp(cue['end_s'])}\n{cue['text']}\n"
        for cue in cues
    ]
    srt.parent.mkdir(parents=True, exist_ok=True)
    srt.write_text("\n".join(srt_blocks), encoding="utf-8")

    if words_target is not None:
        words_target.parent.mkdir(parents=True, exist_ok=True)
        words_target.write_text(
            json.dumps({"words": words}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return {
        "ok": True,
        "dry_run": False,
        "media": str(media),
        "model": str(model_path),
        "language": language,
        "max_words": max_words,
        "script_aligned": resolved_script is not None,
        "srt_out": str(srt),
        "words_out": str(words_target) if words_target is not None else None,
        "word_count": len(words),
        "cue_count": len(cues),
        "cues": cues,
        "words": words,
    }


def burn_captions(
    video_path: Path,
    srt_path: Path,
    output_path: Path,
    *,
    preset: str = "landscape",
    font_size: int | None = None,
    margin_v: int | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Burn an SRT subtitle file onto a video via FFmpeg."""
    ffmpeg = _require_binary("ffmpeg")
    vid = Path(video_path).expanduser().resolve()
    srt = Path(srt_path).expanduser().resolve()
    out = Path(output_path).expanduser().resolve()

    if not vid.is_file():
        raise HttpSafetyError("file_not_found", str(vid), hint="Provide an existing video file.")
    if not srt.is_file():
        raise HttpSafetyError("file_not_found", str(srt), hint="Provide an existing .srt caption file.")

    # Stage SRT under a safe ASCII filename inside a temp dir to avoid FFmpeg filtergraph
    # escaping failures on paths containing apostrophes, brackets, colons, or Unicode.
    vf = _subtitle_filter("captions.srt", preset=preset, font_size=font_size, margin_v=margin_v)
    defaults = CAPTION_PRESETS[preset]
    resolved_font_size = defaults["font_size"] if font_size is None else font_size
    resolved_margin_v = defaults["margin_v"] if margin_v is None else margin_v

    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-i",
        str(vid),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        str(out),
    ]

    if not dry_run:
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="cs-srt-") as td:
            staged_srt = Path(td) / "captions.srt"
            shutil.copyfile(srt, staged_srt)
            _run_cmd(cmd, field_name=str(out), cwd=td)

    return {
        "ok": True,
        "dry_run": dry_run,
        "video": str(vid),
        "srt": str(srt),
        "output": str(out),
        "preset": preset,
        "font_size": resolved_font_size,
        "margin_v": resolved_margin_v,
        "command": cmd,
    }


def make_contact_sheet(
    video_path: Path,
    output_path: Path,
    *,
    cols: int = 3,
    rows: int = 2,
    tile_width: int = 480,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Extract evenly spaced video frames into a PNG contact sheet."""
    ffmpeg = _require_binary("ffmpeg")
    if cols < 1 or rows < 1:
        raise HttpSafetyError("invalid_grid", "cols/rows", hint="cols and rows must be at least 1.")
    if tile_width < 16:
        raise HttpSafetyError("invalid_argument", "tile_width", hint="tile_width must be at least 16.")

    vid = Path(video_path).expanduser().resolve()
    out = Path(output_path).expanduser().resolve()
    info = probe_media(vid)
    if info["video"] is None:
        raise HttpSafetyError("no_video_stream", str(vid), hint="Contact sheets require a video stream.")

    duration_s = float(info["duration_s"])
    if duration_s <= 0.0:
        duration_s = 1.0
    total_tiles = cols * rows
    vf = (
        f"fps={total_tiles}/{duration_s:.6f},"
        f"scale={tile_width}:-2:flags=lanczos,"
        f"tile={cols}x{rows}:padding=4:margin=4:color=black"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-i",
        str(vid),
        "-vf",
        vf,
        "-frames:v",
        "1",
        "-update",
        "1",
        str(out),
    ]

    if not dry_run:
        out.parent.mkdir(parents=True, exist_ok=True)
        _run_cmd(cmd, field_name=str(out))

    return {
        "ok": True,
        "dry_run": dry_run,
        "video": str(vid),
        "output": str(out),
        "cols": cols,
        "rows": rows,
        "tiles": total_tiles,
        "tile_width": tile_width,
        "duration_s": round(duration_s, 3),
        "command": cmd,
    }


def render_short(
    video_path: Path,
    output_path: Path,
    *,
    audio_path: Path | None = None,
    srt_path: Path | None = None,
    width: int = 1080,
    height: int = 1920,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Render a vertical 9:16 Short (H.264/AAC MP4) with optional audio mux and burned captions."""
    ffmpeg = _require_binary("ffmpeg")
    if width < 16 or height < 16 or width % 2 != 0 or height % 2 != 0:
        raise HttpSafetyError(
            "invalid_dimensions",
            f"{width}x{height}",
            hint="width and height must be even integers >= 16.",
        )

    vid = Path(video_path).expanduser().resolve()
    if not vid.is_file():
        raise HttpSafetyError("file_not_found", str(vid), hint="Provide an existing video file.")

    aud: Path | None = None
    if audio_path is not None:
        aud = Path(audio_path).expanduser().resolve()
        if not aud.is_file():
            raise HttpSafetyError("file_not_found", str(aud), hint="Provide an existing audio file.")

    srt: Path | None = None
    if srt_path is not None:
        srt = Path(srt_path).expanduser().resolve()
        if not srt.is_file():
            raise HttpSafetyError("file_not_found", str(srt), hint="Provide an existing .srt caption file.")

    out = Path(output_path).expanduser().resolve()
    vf_steps = [
        f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos",
        f"crop={width}:{height}",
        "setsar=1",
    ]
    if srt is not None:
        vf_steps.append(_subtitle_filter("captions.srt", preset="vertical" if height > width else "landscape"))

    cmd = [ffmpeg, "-y", "-hide_banner", "-i", str(vid)]
    if aud is not None:
        cmd.extend(["-i", str(aud)])

    cmd.extend(["-vf", ",".join(vf_steps)])
    if aud is not None:
        cmd.extend(["-map", "0:v:0", "-map", "1:a:0", "-shortest"])
    else:
        cmd.extend(["-map", "0:v:0", "-map", "0:a?"])

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-movflags",
            "+faststart",
            str(out),
        ]
    )

    if not dry_run:
        out.parent.mkdir(parents=True, exist_ok=True)
        if srt is not None:
            with tempfile.TemporaryDirectory(prefix="cs-srt-") as td:
                staged_srt = Path(td) / "captions.srt"
                shutil.copyfile(srt, staged_srt)
                _run_cmd(cmd, field_name=str(out), cwd=td)
        else:
            _run_cmd(cmd, field_name=str(out))

    return {
        "ok": True,
        "dry_run": dry_run,
        "video": str(vid),
        "audio": str(aud) if aud else None,
        "srt": str(srt) if srt else None,
        "output": str(out),
        "width": width,
        "height": height,
        "command": cmd,
    }
