#!/usr/bin/env python3
"""Keyframed punch-in: a smooth virtual camera over a clip, rendered to a vertical (or any) frame.

Use it when the subject is small in the source and must be read on a phone: the lens text in glasses POV
footage, a screen recording's one line, a detail in a wide shot. The camera eases between keyframes
(smoothstep), cropping with sub-pixel boxes (Pillow `resize(box=...)`) so slow zooms don't jitter the way
ffmpeg's zoompan does. Audio is copied from the source.

    python3 punch_in.py --src clip.mp4 --keys keys.json --out out.mp4 [--size 1080x1920] [--crf 18]

keys.json is a list of keyframes in source pixels and seconds, sorted by t:
    [{"t": 0, "cx": 360, "cy": 478, "w": 538, "note": "wide: the room"},
     {"t": 2.2, "cx": 370, "cy": 420, "w": 400, "note": "the reply on the lens"}]
w is the crop width; the height follows the output aspect. Boxes are clamped inside the frame. Between two
keyframes with the same box the camera holds. Before the first and after the last key it holds too.

Sid 2026-10-19 (muse-glasses clip): "I can barely see anything" on a fitted 9:16; he picked the punch-in on the
lens ("I like the first one").
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root


import argparse
import json
import subprocess
import sys
from pathlib import Path

ENGINE = engine_root()
PLUGIN = ENGINE / "studio-plugin"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(ENGINE))
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402

reexec_in_workspace_venv("PIL")
from PIL import Image  # noqa: E402


def probe(src: Path) -> tuple[int, int, float, float]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(src)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    s = d["streams"][0]
    num, den = (int(x) for x in s["r_frame_rate"].split("/"))
    return int(s["width"]), int(s["height"]), num / den, float(d["format"]["duration"])


def smooth(u: float) -> float:
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def box_at(t: float, keys: list[dict], aspect: float, W: int, H: int) -> tuple[float, float, float, float]:
    if t <= keys[0]["t"]:
        k = keys[0]; cx, cy, w = k["cx"], k["cy"], k["w"]
    elif t >= keys[-1]["t"]:
        k = keys[-1]; cx, cy, w = k["cx"], k["cy"], k["w"]
    else:
        i = max(j for j in range(len(keys)) if keys[j]["t"] <= t)
        a, b = keys[i], keys[i + 1]
        s = smooth((t - a["t"]) / (b["t"] - a["t"]))
        cx, cy, w = (a[k] + (b[k] - a[k]) * s for k in ("cx", "cy", "w"))
    w = min(w, W, H * aspect)
    h = w / aspect
    x0 = min(max(cx - w / 2, 0), W - w)
    y0 = min(max(cy - h / 2, 0), H - h)
    return x0, y0, x0 + w, y0 + h


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True)
    ap.add_argument("--keys", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", default="1080x1920")
    ap.add_argument("--crf", type=int, default=18)
    a = ap.parse_args()
    src, out = Path(a.src), Path(a.out)
    OW, OH = (int(x) for x in a.size.lower().split("x"))
    keys = sorted(json.loads(Path(a.keys).read_text()), key=lambda k: k["t"])
    if not keys:
        sys.exit("no keyframes")
    W, H, fps, dur = probe(src)
    aspect = OW / OH
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}",
                            "-r", f"{fps:.6f}", "-i", "-", "-i", str(src), "-map", "0:v", "-map", "1:a?",
                            "-c:v", "libx264", "-crf", str(a.crf), "-preset", "slow", "-pix_fmt", "yuv420p",
                            "-c:a", "copy", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    # No -shortest: it dropped the last frames (5 of 164 on a twin clip, 2026-11-11); every source frame is kept.
    size = W * H * 3
    n = 0
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        img = Image.frombytes("RGB", (W, H), buf)
        enc.stdin.write(img.resize((OW, OH), Image.LANCZOS, box=box_at(n / fps, keys, aspect, W, H)).tobytes())
        n += 1
    enc.stdin.close()
    dec.wait()
    rc = enc.wait()
    print(json.dumps({"ok": rc == 0, "out": str(out), "frames": n, "fps": round(fps, 3), "source": [W, H],
                      "size": [OW, OH], "keys": len(keys)}))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
