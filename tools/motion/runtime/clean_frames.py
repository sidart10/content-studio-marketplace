"""Select representative frames near requested times using the render's own picture statistics."""
from __future__ import annotations

import bisect
import json
import math
import re
import subprocess
import tempfile
from itertools import accumulate
from pathlib import Path
from statistics import median

SIZE = (160, 90)
SEARCH_S = 2.5


class FramePickError(RuntimeError):
    pass


# Adapted from Lemo-Opuscar by Lemomo (LemoLab), styleboard/media.py:111–143.
# https://github.com/lemomo-ai/lemo-opuscar
# Copyright (c) 2026 SecondFirst Pty Ltd, trading as LemoLab
#
# Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
# associated documentation files (the "Software"), to deal in the Software without restriction, including
# without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the
# following conditions:
#
# The above copyright notice and this permission notice shall be included in all copies or substantial
# portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT
# LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO
# EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER
# IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
# USE OR OTHER DEALINGS IN THE SOFTWARE.
def frame_defects(stats, times):
    """Classify frames by luminance, contrast, adjacent change and edge detail."""
    # Integrate change over a quarter second so a short dissolve is visible even at high frame rates.
    change_sum = list(accumulate((row[3] for row in stats), initial=0))
    cut = []
    for i, t in enumerate(times):
        lo = bisect.bisect_left(times, t - 0.125)
        hi = bisect.bisect_right(times, t + 0.125)
        cut.append(change_sum[min(len(times), max(hi, i + 2))] - change_sum[lo])
    mean, contrast, detail = (median(row[k] for row in stats) for k in range(3))
    typical_cut = median(cut)
    defects = []
    for (luma, spread, grad, _), change in zip(stats, cut):
        why = []
        if luma < max(0.025, 0.35 * mean):
            why.append("black")
        if luma > 0.90 and luma > mean + 0.25:
            why.append("flash")
        if spread < max(0.004, min(0.04, 0.3 * contrast)):
            why.append("flat")
        if change > max(0.10, 3.5 * typical_cut):
            why.append("cut/dissolve")
        if grad < 0.4 * detail:
            why.append("blurred")
        defects.append(tuple(why))
    return defects


class FrameScan:
    def __init__(self, times, defects):
        self.times = times
        self.defects = defects

    def at(self, time):
        """First source frame at or after the seek time, clamped at the last frame."""
        return min(bisect.bisect_left(self.times, time - 1e-6), len(self.times) - 1)

    def pick(self, time, *, others=(), radius=SEARCH_S):
        """Return a clean source time. Comparisons also require a clean corresponding frame on each other side."""
        time = min(time, self.times[-1], *(s.times[-1] for s in others))
        index = self.at(time)
        at = self.times[index]
        if not self.defects[index] and all(at <= s.times[-1] + 1e-6 and not s.defects[s.at(at)] for s in others):
            return at
        first = bisect.bisect_left(self.times, time - radius)
        end = bisect.bisect_right(self.times, time + radius)
        for i in sorted(range(first, end), key=lambda i: (abs(self.times[i] - time), i)):
            at = self.times[i]
            if not self.defects[i] and all(at <= s.times[-1] + 1e-6 and not s.defects[s.at(at)] for s in others):
                return at
        return None

    def require(self, time):
        pick = self.pick(time)
        if pick is None:
            reasons = ", ".join(self.defects[self.at(time)])
            raise FramePickError(f"no clean frame within {SEARCH_S:g} s of {time:.3f} s ({reasons})")
        return pick


def _decoder(video: Path) -> list[str]:
    if video.suffix.lower() != ".webm":
        return []
    # FFmpeg's native VP8/VP9 decoders drop the WebM alpha plane.
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=codec_name:stream_tags=alpha_mode", "-of", "json", str(video)],
                           capture_output=True, text=True)
    if probe.returncode:
        raise FramePickError(f"could not probe {video}: {probe.stderr.strip()}")
    stream = next(iter(json.loads(probe.stdout).get("streams", [])), {})
    decoder = {"vp8": "libvpx", "vp9": "libvpx-vp9"}.get(stream.get("codec_name"))
    return ["-c:v", decoder] if decoder and stream.get("tags", {}).get("alpha_mode") == "1" else []


def scan(video: Path, *, matte=(128, 128, 128), vf="") -> FrameScan:
    """Decode at source cadence. Composite alpha over the same matte used to inspect the frame."""
    import numpy as np

    w, h = SIZE
    frame_bytes = w * h * 2
    filters = ",".join(filter(None, (vf, f"scale={w}:{h}:flags=area", "format=ya8", "showinfo")))
    cmd = ["ffmpeg", "-nostdin", "-v", "info", *_decoder(video), "-i", str(video), "-map", "0:v:0", "-vf", filters,
           "-fps_mode", "passthrough", "-an", "-pix_fmt", "ya8", "-f", "rawvideo", "-"]
    mat = sum(c * weight for c, weight in zip(matte, (0.299, 0.587, 0.114))) / 255
    stats, prev = [], None
    with tempfile.TemporaryFile() as log:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log) as proc:
            while data := proc.stdout.read(frame_bytes):
                if len(data) != frame_bytes:
                    break
                gray, alpha = (np.frombuffer(data, dtype=np.uint8).reshape(h, w, 2).astype(np.float32) / 255).transpose(2, 0, 1)
                gray = gray * alpha + mat * (1 - alpha)
                grad = np.abs(np.diff(gray, axis=0)).mean() + np.abs(np.diff(gray, axis=1)).mean()
                diff = np.abs(gray - prev).mean() if prev is not None else 0
                stats.append((float(gray.mean()), float(gray.std()), float(grad), float(diff)))
                prev = gray
            status = proc.wait()
        log.seek(0)
        diagnostics = log.read().decode(errors="replace")
    pts = re.findall(r"\bpts:\s*(-?\d+)\s+pts_time:", diagnostics)
    base = re.search(r"config in time_base: (\d+)/(\d+)", diagnostics)
    if status or not stats or not base or len(pts) != len(stats):
        raise FramePickError(f"could not scan {video} ({len(stats)} frames, {len(pts)} timestamps): {diagnostics[-500:]}")
    num, den = map(int, base.groups())
    times = [int(t) * num / den for t in pts]
    return FrameScan(times, frame_defects(stats, times))


def capture(video: Path, time: float, out: Path, *, vf="") -> None:
    # Round toward the earlier frame boundary when converting to FFmpeg's seek time base.
    seek_us = max(0, math.floor(time * 1e6))
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y", *_decoder(video), "-ss", f"{seek_us}us", "-i", str(video),
            "-map", "0:v:0", "-frames:v", "1"]
    if vf:
        args += ["-vf", vf]
    result = subprocess.run([*args, "-update", "1", str(out)], capture_output=True, text=True)
    if result.returncode or not out.is_file():
        raise FramePickError(f"could not grab {video} at {time:.3f} s: {result.stderr.strip()}")
