"""Pure non-ML frame sampling, hashing, cut detection, and contact-sheet helpers."""
from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path
from typing import Any

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}


def _sh(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def probe(path: str | Path) -> dict[str, Any]:
    """Read basic video/audio metadata via ffprobe."""
    data = json.loads(
        _sh(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]).stdout
    )
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    num, _, den = (video.get("avg_frame_rate") or "30/1").partition("/")
    return {
        "duration": float(data["format"].get("duration", 0)),
        "width": video.get("width"),
        "height": video.get("height"),
        "fps": round(float(num) / float(den or 1), 3) if float(den or 1) else None,
        "has_audio": any(s["codec_type"] == "audio" for s in data["streams"]),
    }


def scene_scores(path: str | Path) -> tuple[list[float], list[float]]:
    """Per-frame scene-change score at full frame rate on a 160 px copy."""
    err = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(path),
            "-an",
            "-vf",
            "scale=160:-2,select='gte(scene,0)',metadata=print",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    ).stderr
    times: list[float] = []
    scores: list[float] = []
    for t, s in re.findall(r"pts_time:([\d.]+).*?\n.*?lavfi\.scene_score=([\d.]+)", err):
        times.append(float(t))
        scores.append(float(s))
    return times, scores


def find_cuts(
    times: list[float],
    scores: list[float],
    floor: float = 0.12,
    ratio: float = 5.0,
    min_gap: float = 0.25,
) -> list[float]:
    """Local peaks above max(floor, ratio * rolling median); catches same-background jump cuts."""
    cuts: list[float] = []
    last = -1e9
    for i, s in enumerate(scores):
        window = sorted(scores[max(0, i - 15) : i + 16])
        med = window[len(window) // 2] if window else 0
        is_peak = s >= max(scores[max(0, i - 1) : i + 2])
        if is_peak and s > max(floor, ratio * med) and times[i] - last >= min_gap:
            cuts.append(round(times[i], 3))
            last = times[i]
    return cuts


def loudness(path: str | Path) -> dict[str, float | None]:
    """Measure integrated LUFS and loudness range (LRA) via ffmpeg ebur128."""
    err = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(path),
            "-vn",
            "-af",
            "ebur128=framelog=quiet",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    ).stderr
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    lra = re.findall(r"LRA:\s+([\d.]+) LU", err)
    return {
        "lufs": float(i[-1]) if i else None,
        "lra": float(lra[-1]) if lra else None,
    }


def silences(path: str | Path, db: int = -35, dur: float = 0.25) -> list[list[float]]:
    """Detect silence intervals [start, end] via ffmpeg silencedetect."""
    err = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(path),
            "-vn",
            "-af",
            f"silencedetect=n={db}dB:d={dur}",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    ).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    return [[round(a, 2), round(b, 2)] for a, b in zip(starts, ends)]


def ahash(path: str | Path, size: int = 16) -> Any:
    """Compute a grayscale average hash boolean vector of length size*size."""
    import numpy as np
    from PIL import Image

    im = Image.open(path).convert("L").resize((size, size), Image.BILINEAR)
    arr = np.asarray(im, np.float32)
    return (arr > arr.mean()).flatten()


def hamming_distance(a: Any, b: Any) -> int:
    """Return Hamming distance between two equal-length boolean hash arrays."""
    return int((a != b).sum())


def frame_seconds(folder: str, name: str) -> int | None:
    """Parse frame timestamp in seconds from f_NNNNN.jpg / ch_NNNNN.jpg filenames."""
    m = re.match(r"(f|ch)_(\d+)\.jpg$", name)
    if not m:
        return None
    n = int(m.group(2))
    if folder.startswith("ig_") and m.group(1) == "f":
        return (n - 1) * 2  # ffmpeg fps=1/2 numbering starts at 1
    return n


def contact_sheet(paths: list[Path], dst: str | Path, cols: int = 6, w: int = 180) -> None:
    """Render a JPEG contact sheet grid from a list of frame paths."""
    from PIL import Image

    ims = [Image.open(p).convert("RGB") for p in paths]
    if not ims:
        return
    h = int(w * ims[0].height / ims[0].width)
    sheet = Image.new("RGB", (cols * w, math.ceil(len(ims) / cols) * h), "black")
    for k, im in enumerate(ims):
        sheet.paste(im.resize((w, h)), ((k % cols) * w, (k // cols) * h))
    sheet.save(dst, quality=82)
