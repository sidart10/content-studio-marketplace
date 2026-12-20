#!/usr/bin/env python3
"""Measure 10 ms broadband and >2.5 kHz speech energy relative to each band's floor.

Broadband silence detection misses soft fricatives ("s", "sh", "ch") whose energy
sits above 2.5 kHz. This module decodes one audio stream with FFmpeg, splits it into
broadband and a 4th-order Butterworth 2.5 kHz high-pass band, and reports per-frame
energy in dB above each band's 10th-percentile floor. It needs only FFmpeg and the
standard library, so it can run inside the edit validator.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import math
import shutil
import subprocess
from array import array
from dataclasses import dataclass
from operator import mul
from pathlib import Path

SAMPLE_RATE = 48000
FRAME_S = 0.01
FRAME_SAMPLES = int(SAMPLE_RATE * FRAME_S)
HIGH_BAND_HZ = 2500
FLOOR_PERCENTILE = 10
# Two cascaded biquads with these Q values form a 4th-order Butterworth high-pass.
BUTTERWORTH_4_Q = (0.5411961, 1.3065630)

# Boundary policy shared by refine_speech_boundaries.py and validate_edit_plan.py.
QUIET_BROADBAND_DB = 9.0
QUIET_HIGH_BAND_DB = 20.0
QUIET_RUN_S = 0.06
OUT_CAP_S = 0.35
IN_CAP_S = 0.30
OUT_PAD_S = 0.06
IN_PAD_S = 0.05
NEIGHBOUR_GUARD_S = 0.05
CONTIGUOUS_TOLERANCE_S = 0.02
JOIN_WINDOW_S = 0.04
JOIN_HIGH_BAND_LIMIT_DB = 20.0


@dataclass(frozen=True)
class BandProfile:
    """Per-frame energy in dB above each band's floor; frame k covers [k, k+1) * 10 ms."""

    broadband: list[float]
    high: list[float]

    @property
    def duration_s(self) -> float:
        return len(self.broadband) * FRAME_S

    def quiet(self, index: int) -> bool:
        if index < 0 or index >= len(self.broadband):
            return False
        return self.broadband[index] < QUIET_BROADBAND_DB and self.high[index] < QUIET_HIGH_BAND_DB

    def window(self, start_s: float, end_s: float) -> range:
        first = max(0, math.floor(round(start_s / FRAME_S, 6)))
        last = min(len(self.high), math.ceil(round(end_s / FRAME_S, 6)))
        return range(first, max(first, last))

    def pre_cut_peak(self, cut_s: float, window_s: float = JOIN_WINDOW_S) -> tuple[float | None, float | None]:
        """Return the peak (high band, broadband) in the window just before a cut."""
        frames = self.window(cut_s - window_s, cut_s)
        if not frames:
            return None, None
        return max(self.high[k] for k in frames), max(self.broadband[k] for k in frames)


def percentile(values: list[float], q: float) -> float:
    """Linear-interpolated percentile, matching numpy's default method."""
    ordered = sorted(values)
    if not ordered:
        raise ValueError("cannot take a percentile of no values")
    position = (len(ordered) - 1) * q / 100.0
    lower = math.floor(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _decode_command(ffmpeg: str, path: Path) -> list[str]:
    q1, q2 = BUTTERWORTH_4_Q
    graph = (
        f"[0:a:0]aformat=sample_fmts=flt:sample_rates={SAMPLE_RATE}:channel_layouts=mono,asplit=2[broad][raw];"
        f"[raw]highpass=f={HIGH_BAND_HZ}:p=2:t=q:w={q1},highpass=f={HIGH_BAND_HZ}:p=2:t=q:w={q2}[high];"
        "[broad][high]join=inputs=2:channel_layout=stereo[out]"
    )
    return [
        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(path),
        "-filter_complex", graph, "-map", "[out]", "-f", "f32le", "-",
    ]


def band_profile(path: Path) -> BandProfile:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required for band-energy analysis")
    frame_bytes = FRAME_SAMPLES * 2 * 4
    chunk_frames = 1000
    broadband: list[float] = []
    high: list[float] = []
    process = subprocess.Popen(_decode_command(ffmpeg, Path(path)), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert process.stdout is not None
    pending = b""
    while True:
        block = process.stdout.read(frame_bytes * chunk_frames)
        if not block:
            break
        pending += block
        usable = len(pending) - len(pending) % frame_bytes
        samples = array("f")
        samples.frombytes(pending[:usable])
        pending = pending[usable:]
        step = FRAME_SAMPLES * 2
        for offset in range(0, len(samples), step):
            frame_broad = samples[offset:offset + step:2]
            frame_high = samples[offset + 1:offset + step:2]
            broadband.append(10 * math.log10(sum(map(mul, frame_broad, frame_broad)) / FRAME_SAMPLES + 1e-12))
            high.append(10 * math.log10(sum(map(mul, frame_high, frame_high)) / FRAME_SAMPLES + 1e-12))
    stderr = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
    if process.wait() != 0:
        raise RuntimeError(f"ffmpeg could not decode audio from {path}: {stderr.strip()}")
    if not broadband:
        raise RuntimeError(f"no audio frames decoded from {path}")
    broad_floor = percentile(broadband, FLOOR_PERCENTILE)
    high_floor = percentile(high, FLOOR_PERCENTILE)
    return BandProfile(
        broadband=[value - broad_floor for value in broadband],
        high=[value - high_floor for value in high],
    )


_CACHE: dict[str, BandProfile] = {}


def cached_band_profile(path: Path) -> BandProfile:
    key = str(Path(path).resolve())
    if key not in _CACHE:
        _CACHE[key] = band_profile(Path(path))
    return _CACHE[key]
