#!/usr/bin/env python3
"""Lay a quiet music bed under a finished cut, ducked under the voice, and remux at -14 LUFS.

    add_music_bed.py --video CUT.mp4 --music BED.wav --voice VOICE.wav --out OUT.mp4
                     [--under 5] [--duck 2] [--start 0] [--duration 0] [--loop-from 30] [--xfade 4] [--loop]

Sid 2026-10-14: the OpenAI–Hugging Face Reel felt like "something lacking" without background music on X and other
places without a music picker; he wants it "not too much but like ominous". Since 2026-10-18 the result is the one
master for every platform (posting is automated, so nobody picks in-app music).
- Level (Sid 2026-10-18, chat+Cowork Reel: "I don't hear any background music at all"): the old --under 20 --duck 5
  left the bed 25.6 dB under the voice, inaudible on a phone. --under 7 --duck 3 measures about 11 dB under the voice in the
  finished mix, clearly heard, every word still clear. The bed sits --under dB below the voice (integrated loudness), and dips a further --duck dB while the voice
  is speaking (50 ms envelope, about 150 ms attack and 450 ms release), so it never fights the words.
- Length: a bed shorter than the cut repeats from --loop-from s with an --xfade s equal-power crossfade. It fades in
  over 1.5 s and out over the last 3 s.
- --loop (a loop Short, the loop-shorts experiment, Sid 2026-10-22): no fade in or out, so the bed holds its level
  across the join where the last frame plays into the first (lib/motion/seam.py fails audio_fades_out otherwise).
- --voice is the narration on the cut's clock (the dry master), used for the ducking envelope and as the level the bed
  is balanced against. So --video should carry that voice at the same level: a cut levelled after the voice track was
  made has its voice lifted and its bed left behind by the same amount (tools.localize.build assembles with
  assemble_short --no-level for this; loudness is then set once, here).
- --start/--duration render a preview excerpt.
The picture is stream-copied; the audio is the cut's own mix plus the bed, loudness-normalised to -14 LUFS, then a brick-wall limiter at -3 dB, 4x oversampled (single-pass loudnorm alone let a slow, dynamic
narration peak at +2 dB on the Elon 2008 Part 1 mix, 2026-10-22; a -2 dB limit came out at -0.7 dBTP after AAC on How AI learns 1/8 rough-v12 (a transient lo-fi bed; AAC adds about 1.3 dB), so the ceiling is -3 dB since 2026-11-12; a -1.5 dB limit still came out at -0.9 dBTP after AAC on
Short 3 rough-v4, 2026-11-11).
- --hits t1,t2:12,... dips the bed --hit-dip dB (default 6; t:dB for one hit's own depth) for about half a second around each SFX hit. Soft page hits that
  measure at or under the bed (50 ms RMS at the hit) are lost on a phone; measure first and list only those.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse, json, re, subprocess, tempfile
from pathlib import Path
import numpy as np

from tools.shared.media import audio_input, normalize_audio, require_audio

SR = 48000


def load(p, ss=0.0, t=0.0, ch=2):
    source = audio_input(p)
    strict = [] if "-ignore_length" in source else ["-xerror"]
    cmd = ["ffmpeg", "-v", "error", *strict, "-ss", f"{ss:.3f}"]
    cmd += ["-t", f"{t:.3f}"] if t else []
    cmd += [*source, "-map", "0:a:0", "-ac", str(ch), "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.check_output(cmd), np.float32).reshape(-1, ch).copy()


def lufs(x):
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", str(x.shape[1]), "-ar", str(SR), "-i", "-", f.name],
                       input=x.astype(np.float32).tobytes(), check=True)
        e = subprocess.run(["ffmpeg", "-hide_banner", "-i", f.name, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", e)[-1])


def extend(m, n, loop_from, xfade):
    out = m.copy()
    while len(out) < n:
        seg = m[int(loop_from * SR):]
        k = int(xfade * SR)
        t = np.linspace(0, np.pi / 2, k)[:, None]
        tail, head = out[-k:] * np.cos(t), seg[:k] * np.sin(t)
        out = np.concatenate([out[:-k], tail + head, seg[k:]])
    return out[:n]



def true_peak(path):
    """Encoded true peak (dBTP) of a file's audio, from ffmpeg's ebur128 filter; None if it can't be read."""
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-map", "0:a", "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    import re as _re
    m = _re.findall(r"Peak:\s*(-?[0-9.]+|-inf) dBFS", r.stderr)
    try:
        return float(m[-1]) if m else None
    except ValueError:
        return None

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", required=True); ap.add_argument("--music", required=True); ap.add_argument("--voice", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--under", type=float, default=5); ap.add_argument("--duck", type=float, default=2)
    ap.add_argument("--start", type=float, default=0); ap.add_argument("--duration", type=float, default=0)
    ap.add_argument("--loop-from", type=float, default=30); ap.add_argument("--xfade", type=float, default=4)
    ap.add_argument("--loop", action="store_true", help="loop Short: hold the bed level at both ends (no fades)")
    ap.add_argument("--hits", default="", help="comma-separated SFX hit times (s, cut clock) to dip the bed under; t:dB sets one hit's own dip")
    ap.add_argument("--hit-dip", type=float, default=6, help="dB the bed dips around each --hits time")
    a = ap.parse_args()
    try:
        for path in (a.video, a.voice, a.music):
            require_audio(path)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error
    base = load(a.video, a.start, a.duration)
    n = len(base)
    voice = load(a.voice, a.start, a.duration, ch=1)[:n, 0]
    voice = np.pad(voice, (0, n - len(voice)))
    music = extend(load(a.music), int(a.start * SR) + n, a.loop_from, a.xfade)[int(a.start * SR):]
    # level: bed integrated loudness = voice loudness - under (measured over the whole voice track, not the excerpt)
    v_lufs = lufs(load(a.voice, ch=1))
    m_lufs = lufs(load(a.music))
    g = 10 ** ((v_lufs - a.under - m_lufs) / 20)
    # ducking: voice envelope -> extra attenuation while speaking
    hop = int(0.05 * SR)
    env = np.sqrt(np.convolve(voice ** 2, np.ones(hop) / hop, "same"))
    talk = (20 * np.log10(env + 1e-9) > 20 * np.log10(np.percentile(env, 95) + 1e-9) - 30).astype(np.float32)
    # one-pole attack/release on a 1 ms grid (a per-sample Python loop is too slow for a 4-minute cut)
    step = SR // 1000
    t_ms = talk[: len(talk) // step * step].reshape(-1, step).max(1)
    d_ms = np.empty_like(t_ms); cur = 0.0
    att, rel = 1 - np.exp(-1 / 150.0), 1 - np.exp(-1 / 450.0)
    for i, v in enumerate(t_ms):
        cur += (v - cur) * (att if v > cur else rel)
        d_ms[i] = cur
    duck = np.repeat(d_ms, step)
    duck = np.pad(duck, (0, len(talk) - len(duck)), mode="edge")
    gain = g * 10 ** (-a.duck * duck / 20)
    # hit dips: soft page hits sat at or under the bed (Short 3 rough-v4, 2026-11-11: B7's hit 5 dB under it),
    # so the bed dips --hit-dip dB around each listed hit: 40 ms down before the peak, held 120 ms, 300 ms back up.
    if a.hits:
        dip = np.zeros(n, np.float32)
        for item in (x.strip() for x in a.hits.split(",") if x.strip()):
            t, _, db = item.partition(":")
            t, depth = float(t), float(db) if db else a.hit_dip
            c = int((t - a.start) * SR)
            pts = [(c - int(0.10 * SR), 0.0), (c - int(0.06 * SR), 1.0), (c + int(0.12 * SR), 1.0), (c + int(0.42 * SR), 0.0)]
            lo, hi = max(0, pts[0][0]), min(n, pts[-1][0])
            if lo < hi:
                idx = np.arange(lo, hi)
                dip[lo:hi] = np.maximum(dip[lo:hi], depth * np.interp(idx, [p[0] for p in pts], [p[1] for p in pts]))
        gain = gain * 10 ** (-dip / 20)
    fade = np.ones(n, np.float32)
    fi, fo = int(1.5 * SR), int(3.0 * SR)
    if a.start == 0 and not a.loop:
        fade[:fi] = np.linspace(0, 1, fi)
    if not a.duration and not a.loop:
        fade[-fo:] = np.linspace(1, 0, fo)
    mix = base + music[:n] * (gain * fade)[:, None]
    out = Path(a.out)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        encoded = Path(tmp) / out.name
        raw = Path(tmp) / "mix.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-i", "-", "-c:a", "pcm_f32le", str(raw)],
                       input=mix.astype(np.float32).tobytes(), check=True)
        norm = Path(tmp) / "norm.wav"
        normalize_audio(raw, norm, ceiling_db=-3)
        vin = ["-ss", f"{a.start:.3f}"] + (["-t", f"{a.duration:.3f}"] if a.duration else []) + ["-i", a.video]

        def encode(src, kbps=192):
            subprocess.run(["ffmpeg", "-v", "error", "-y", *vin, "-i", str(src), "-map", "0:v", "-map", "1:a", "-c:v", "copy" if not (a.start or a.duration) else "libx264",
                            "-c:a", "aac", "-b:a", f"{kbps}k", *(["-shortest"] if (a.start or a.duration) else []), "-movflags", "+faststart", str(encoded)], check=True)

        encode(norm)
        # AAC can still lift a transient bed's peaks past the -3 dB ceiling (How AI learns 1/8 rough-v17, New Computers:
        # -0.6 dBTP at 192k, 2026-11-14). Measure the encoded true peak; if it is over -1.2 dBTP, re-encode at 256k (less
        # overshoot, loudness unchanged), and only if that is still over, lower the audio by the excess and encode again.
        # A plain trim on the first try cost 0.9 LU (-15.0 LUFS), which would bias a music A/B test.
        tp = true_peak(encoded)
        if tp is not None and tp > -1.2:
            encode(norm, 256)
            tp = true_peak(encoded)
        if tp is not None and tp > -1.2:
            trim = Path(tmp) / "trim.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(norm), "-af", f"volume={-1.5 - tp:.2f}dB", str(trim)], check=True)
            encode(trim, 256)
        encoded.replace(out)
        # full cut: no -shortest, it trimmed the audio 0.1 s short of the picture (Short 3 rough-v8, 2026-11-12)
    print(json.dumps({"out": a.out, "voice_lufs": v_lufs, "music_lufs": m_lufs, "bed_gain_db": round(20 * np.log10(g), 1),
                      "under_db": a.under, "duck_db": a.duck, "hits": a.hits or None, "hit_dip_db": a.hit_dip if a.hits else None,
                      "seconds": round(n / SR, 2)}))


if __name__ == "__main__":
    main()
