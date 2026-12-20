#!/usr/bin/env python3
"""One picture per join: frames, waveform, silences, words and the cut line, +-1.5 s around a cut.

    cut_view.py RENDER T_CUT [--words words.json] [--left-id X --right-id Y] [--left-src S --right-src S]
                [--audio DIALOGUE.wav] [--window 1.5] [--frames 8] [--note TEXT] [--no-transcribe] [-o out.png]
    cut_view.py --self-test

T_CUT is the join time in the render's timeline seconds. The PNG shows, top to bottom:
- a frame strip: half the frames before the cut (the last one is the final frame of the left piece), half after
  (the first one is the first frame of the right piece), each labelled with its offset and linked to its time;
- the waveform (peak envelope every 5 ms, read with audio_envelope.py) with quiet runs of 0.10 s or more shaded and
  timed, so the pause across the cut can be read off directly;
- local whisper.cpp word bars and labels (from --words, e.g. cut_qa.py's words.json or a transcripts/cut/*--words.json;
  without --words the window is transcribed locally with slice_transcribe.py unless --no-transcribe);
- a time ruler relative to the cut, with timeline timecodes;
- the CUT line through all of it, with the left and right segment ids and source times when given. A word whose bar
  spans the cut is drawn in orange (a clipped or swallowed word is likely there).

cut_qa.py calls draw_join() for every flagged join and links sheets/join-<t>.png in its report; the cut reviewer reads
that image first and digs deeper with slice_transcribe.py / audio_envelope.py only where it looks wrong.

Silences come from the audio, not from word gaps: whisper word times run early and stretch across pauses
(slice_transcribe.py). Text is drawn with Pillow (this ffmpeg build has no drawtext). Run with the workspace venv.

Layout adapted from video-use `helpers/timeline_view.py` (filmstrip + waveform + word labels + silence shading + time
ruler), MIT License, Copyright (c) 2026 Browser Use. The cut line, ids, per-frame time links and the audio-measured
pause are ours.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tools.editing.longform.audio_envelope as audio_envelope  # noqa: E402
from tools.editing.longform.pack_takes import load_words, tidy_words  # noqa: E402

SR = 16000
HOP_S = 0.005
QUIET_PEAK = 0.04        # audio_envelope.py --bars default: below this peak a 20 ms cell reads as quiet
MIN_SILENCE_S = 0.10

# review page kit palette (studio-plugin/references/review-pages/DESIGN.md)
GROUND = (12, 12, 12); SURFACE = (22, 22, 22); FIELD = (28, 28, 28); HAIR = (68, 68, 68)
INK = (242, 242, 242); QUIET = (143, 143, 143); SIGNAL = (255, 90, 31); LOOK = (180, 156, 255)
LEFT_TINT = (24, 26, 32); RIGHT_TINT = (32, 26, 22)

W, M = 1920, 40
FONT_FILES = ["/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/SFNSMono.ttf", "/System/Library/Fonts/Helvetica.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]


def font(size: int):
    for f in FONT_FILES:
        if Path(f).exists():
            try:
                return ImageFont.truetype(f, size)
            except Exception:
                continue
    return ImageFont.load_default()


def fmt(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


def probe(path: str) -> tuple[float, float]:
    """(duration_s, fps) of a media file; fps 0 when it has no video."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,r_frame_rate", "-of", "json", path],
                       capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    dur = float(d.get("format", {}).get("duration", 0) or 0)
    fps = 0.0
    for s in d.get("streams", []):
        if s.get("codec_type") == "video":
            n, _, q = s.get("r_frame_rate", "0/1").partition("/")
            fps = float(n) / float(q or 1) if float(q or 1) else 0.0
            break
    return dur, fps


# ---------------------------------------------------------------- data
def envelope(audio: str | None, samples: np.ndarray | None, t0: float, t1: float, sr: int = SR) -> tuple[np.ndarray, np.ndarray]:
    """(times, peak) every 5 ms. From a preloaded mono array (cut_qa's dialogue) or from a file via audio_envelope.py."""
    if samples is not None:
        h = int(sr * HOP_S); a = max(0, int(t0 * sr)); seg = samples[a: int(t1 * sr)]
        n = len(seg) // h
        if n == 0:
            return np.zeros(0), np.zeros(0)
        pk = np.abs(seg[: n * h].reshape(n, h)).max(1)
        return a / sr + np.arange(n) * HOP_S, pk
    env = audio_envelope.envelope(audio, t0, t1 - t0, hop_s=HOP_S)
    if not env:
        return np.zeros(0), np.zeros(0)
    return t0 + np.arange(len(env)) * HOP_S, np.array([v for _, v in env])   # audio_envelope rounds its times to 0.01 s


def silences(times: np.ndarray, peak: np.ndarray, quiet: float = QUIET_PEAK) -> list[tuple[float, float]]:
    """Quiet runs of MIN_SILENCE_S or more (peak below `quiet`, or below a quarter of the window's loudest peak
    when the whole window is quiet)."""
    if not len(peak):
        return []
    thr = quiet if peak.max() >= 2 * quiet else 0.25 * float(peak.max())
    q = peak < thr; out, i = [], 0
    while i < len(q):
        if q[i]:
            j = i
            while j < len(q) and q[j]:
                j += 1
            a, b = float(times[i]), float(times[j - 1] + HOP_S)
            if b - a >= MIN_SILENCE_S:
                out.append((round(a, 3), round(b, 3)))
            i = j
        else:
            i += 1
    return out


def frame_times(t_cut: float, t0: float, t1: float, n: int, fps: float) -> list[tuple[float, float, str]]:
    """(seek_time, shown_time, label). The last frame before the cut and the first after it are exact frames:
    An input seek returns the frame nearest the seek time, rounding up from about half a frame early (measured on
    a frame-numbered clip), so every frame is sought a quarter frame before its timestamp."""
    f = 1.0 / (fps or 29.97); nb = n // 2; na = n - nb; out = []
    before = list(np.linspace(t0, t_cut - f, nb)) if nb > 1 else [t_cut - f]
    after = list(np.linspace(t_cut, t1 - f, na)) if na > 1 else [t_cut]
    for i, t in enumerate(before):
        last = i == len(before) - 1
        out.append((max(0.0, t - 0.25 * f), t, "-1 f (last)" if last else f"{t - t_cut:+.2f} s"))
    for i, t in enumerate(after):
        out.append((max(0.0, t - 0.25 * f), t, "0 f (first)" if i == 0 else f"{t - t_cut:+.2f} s"))
    return out


def grab_frames(video: str, seeks: list[float], width: int = 320) -> list[Image.Image | None]:
    frames = []
    with tempfile.TemporaryDirectory() as d:
        for i, t in enumerate(seeks):
            p = f"{d}/f{i:02d}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.4f}", "-i", video, "-an", "-frames:v", "1", "-vf", f"scale={width}:-2", p],
                           capture_output=True)
            frames.append(Image.open(p).convert("RGB") if os.path.exists(p) else None)
    return frames


def window_words(words, t0: float, t1: float, audio: str | None, transcribe: bool) -> tuple[list, str]:
    if isinstance(words, (str, Path)):
        words = load_words(words); src = "words file"
    elif words is not None:
        src = "cut_qa words"
    elif transcribe and audio and shutil.which("whisper-cli"):
        import tools.editing.longform.slice_transcribe as slice_transcribe
        if not os.path.exists(slice_transcribe.MODEL):
            return [], "no words (whisper model missing)"
        words = slice_transcribe.transcribe(audio, t0, t1 - t0, words=True); src = "whisper.cpp on this window"
    else:
        return [], "no words"
    norm = [(float(w[0]), float(w[1]), str(w[2]).strip()) for w in words]
    return [w for w in tidy_words(norm) if w[1] > t0 and w[0] < t1 and w[2]], src


# ---------------------------------------------------------------- drawing
def draw_join(video: str | None, t_cut: float, out: str | Path, *, words=None, audio: str | None = None, samples: np.ndarray | None = None,
              sr: int = SR, left_id: str | None = None, right_id: str | None = None, left_src: str | None = None, right_src: str | None = None,
              note: str | None = None, window: float = 1.5, n_frames: int = 8, transcribe: bool = True, duration: float | None = None,
              quiet: float = QUIET_PEAK) -> dict:
    """Draw the join picture to `out`. `words`: list of (start, end, text) in render time, or a transcript path.
    `samples`: mono float array at `sr` in render time (skips reading audio). Returns what was drawn and measured."""
    audio = audio or video
    dur, fps = probe(video) if video else (0.0, 0.0)
    if duration is None:
        duration = dur or (len(samples) / sr if samples is not None else (probe(audio)[0] if audio else 0.0))
    t0 = max(0.0, t_cut - window); t1 = min(duration, t_cut + window) if duration > t_cut else t_cut + window
    span = max(1e-6, t1 - t0)
    ft = frame_times(t_cut, t0, t1, n_frames, fps) if video else []
    frames = grab_frames(video, [s for s, _, _ in ft]) if video else []
    times, peak = envelope(audio, samples, t0, t1, sr)
    sil = silences(times, peak, quiet)
    pause = next((b - a for a, b in sil if a - 0.03 <= t_cut <= b + 0.03), 0.0)
    wl, wsrc = window_words(words, t0, t1, audio, transcribe)

    # geometry
    gutter, cutgap = 6, 28
    nb = n_frames // 2
    slot = (W - 2 * M - gutter * (n_frames - 2) - cutgap) / max(1, n_frames)
    fr_h = int(min(180, slot * 9 / 16 if not frames or not frames[0] else slot * frames[0].height / frames[0].width))
    strip_y = 96; strip_b = strip_y + (fr_h + 34 if video else 30)
    wave_y = strip_b + 70; wave_h = 200; wave_b = wave_y + wave_h
    word_y = wave_b + 10; word_h = 56
    ruler_y = word_y + word_h + 6; H = ruler_y + 84
    X = lambda t: int(M + (t - t0) / span * (W - 2 * M))
    xc = X(t_cut)

    img = Image.new("RGB", (W, H), GROUND)
    d = ImageDraw.Draw(img, "RGBA")
    f24, f16, f14, f12 = font(24), font(16), font(14), font(12)

    # header
    ids = f"{left_id or '?'}  |  {right_id or '?'}" if (left_id or right_id) else "segment ids not given"
    d.text((M, 14), f"JOIN {fmt(t_cut)}  ({t_cut:.2f} s)   {ids}", fill=INK, font=f24)
    sub = [Path(video).name if video else f"{Path(audio).name if audio else 'audio'} (no picture)", f"window {fmt(t0)}-{fmt(t1)}",
           f"pause across the cut {pause:.2f} s" if pause else "no pause across the cut", f"words: {wsrc}"]
    d.text((M, 50), "   ".join(sub), fill=QUIET, font=f16)
    if note:
        d.text((M, 72), note[:180], fill=SIGNAL, font=f14)

    # frame strip
    cut_strip_x = None
    if video:
        x = float(M)
        for i, ((_, shown, label), fr) in enumerate(zip(ft, frames)):
            if i == nb:
                cut_strip_x = int(x - gutter + cutgap / 2); x += cutgap - gutter
            box = (int(x), strip_y, int(x + slot), strip_y + fr_h)
            d.rectangle(box, fill=SURFACE)
            if fr is not None:
                th = fr.copy(); th.thumbnail((int(slot), fr_h))
                img.paste(th, (int(x + (slot - th.width) / 2), strip_y + (fr_h - th.height) // 2))
            edge = i in (nb - 1, nb)
            if edge:
                d.rectangle(box, outline=SIGNAL, width=2)
            d.text((int(x + 4), strip_y + fr_h + 4), label, fill=SIGNAL if edge else INK, font=f14)
            d.text((int(x + 4), strip_y + fr_h + 20), fmt(shown), fill=QUIET, font=f12)
            # link the frame to its time on the waveform
            cx = int(x + slot / 2)
            d.line((cx, strip_b + 2, X(shown), wave_y - 30), fill=(*HAIR, 255), width=1)
            d.line((X(shown), wave_y - 30, X(shown), wave_y), fill=(*HAIR, 255), width=1)
            x += slot + gutter
    else:
        d.text((M, strip_y), "no render given: picture not shown", fill=QUIET, font=f16)

    # waveform panel, left / right of the cut tinted apart
    d.rectangle((M, wave_y, xc, wave_b), fill=LEFT_TINT)
    d.rectangle((xc, wave_y, W - M, wave_b), fill=RIGHT_TINT)
    for a, b in sil:
        d.rectangle((X(a), wave_y, X(b), wave_b), fill=(*LOOK, 70))
        lab = f"{b - a:.2f} s"
        if X(b) - X(a) > 40:
            d.text((X(a) + 4, wave_b - 18), lab, fill=LOOK, font=f12)
    mid = wave_y + wave_h // 2; amp = wave_h // 2 - 8
    if len(peak):
        top = [(X(float(t)), int(mid - min(1.0, float(v)) * amp)) for t, v in zip(times, peak)]
        bot = [(px, 2 * mid - py) for px, py in top]
        d.polygon(top + bot[::-1], fill=(*INK, 150))
        thr_px = int(quiet * amp)
        d.line((M, mid - thr_px, W - M, mid - thr_px), fill=(*QUIET, 90), width=1)
        d.line((M, mid + thr_px, W - M, mid + thr_px), fill=(*QUIET, 90), width=1)
    d.line((M, mid, W - M, mid), fill=(*HAIR, 255), width=1)

    # segment ids and source times beside the cut
    lt = " ".join(s for s in (left_id, f"src {left_src}" if left_src else None) if s)
    rt = " ".join(s for s in (right_id, f"src {right_src}" if right_src else None) if s)
    if lt:
        w_ = d.textlength(lt + "  <", font=f14); d.text((xc - 8 - w_, wave_y - 24), lt + "  <", fill=INK, font=f14)
    if rt:
        d.text((xc + 8, wave_y - 24), ">  " + rt, fill=INK, font=f14)

    # words: bar over the word's span, label above it, two rows so neighbours do not collide
    row_end = [-1e9, -1e9]
    for s, e, t in wl:
        xs, xe = X(max(s, t0)), X(min(e, t1))
        spans_cut = s < t_cut - 0.02 and e > t_cut + 0.02
        col = SIGNAL if spans_cut else INK
        tw = d.textlength(t, font=f14)
        row = 0 if xs >= row_end[0] + 6 else (1 if xs >= row_end[1] + 6 else None)
        y = word_y + (0 if row in (0, None) else 26)
        d.rectangle((xs, y + 20, max(xs + 2, xe), y + 23), fill=col if spans_cut else (*QUIET, 255))
        d.line((xs, y + 16, xs, y + 24), fill=col, width=1)
        if row is not None:
            tx = min(xs + 2, W - 4 - tw); d.text((tx, y), t, fill=col, font=f14); row_end[row] = tx + tw

    # ruler: 0.1 s ticks, labels every 0.5 s relative to the cut, timecodes under them
    k0 = int(np.ceil((t0 - t_cut) / 0.1 - 1e-6)); k1 = int(np.floor((t1 - t_cut) / 0.1 + 1e-6))
    d.line((M, ruler_y, W - M, ruler_y), fill=HAIR, width=1)
    for k in range(k0, k1 + 1):
        t = t_cut + k * 0.1; xi = X(t); major = k % 5 == 0
        d.line((xi, ruler_y, xi, ruler_y + (12 if major else 5)), fill=QUIET, width=1)
        if major and k != 0:
            lab = f"{k * 0.1:+.1f} s"; d.text((xi - d.textlength(lab, font=f14) / 2, ruler_y + 16), lab, fill=QUIET, font=f14)
            d.text((xi - d.textlength(fmt(t), font=f12) / 2, ruler_y + 34), fmt(t), fill=(*HAIR, 255), font=f12)
    d.text((M, H - 22), f"grey = audio peak every {int(HOP_S * 1000)} ms (lines = quiet level {quiet:g})   violet = quiet {MIN_SILENCE_S:.2f} s or more, timed   "
           "bars = whisper words   orange = the cut, its two frames, a word spanning it", fill=QUIET, font=f12)

    # the cut line, through the strip gap and every lane
    if cut_strip_x is not None:
        d.line((cut_strip_x, strip_y - 6, cut_strip_x, strip_b), fill=SIGNAL, width=3)
        d.line((cut_strip_x, strip_b, xc, wave_y - 30), fill=SIGNAL, width=2)
    d.line((xc, wave_y - 30, xc, ruler_y + 14), fill=SIGNAL, width=3)
    d.text((xc - d.textlength("CUT", font=f16) / 2, ruler_y + 16), "CUT", fill=SIGNAL, font=f16)

    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG", optimize=True)
    return dict(png=str(out), t_cut=round(t_cut, 3), window=[round(t0, 3), round(t1, 3)], frames=sum(f is not None for f in frames),
                words=len(wl), words_from=wsrc, silences=sil, pause_at_cut_s=round(pause, 3), size=[W, H])


def sheet_name(t_cut: float) -> str:
    return f"join-{t_cut:.2f}.png"


# ---------------------------------------------------------------- self-test
def self_test() -> int:
    ok = True
    def check(name, cond, extra=""):
        nonlocal ok; ok &= bool(cond); print(("ok   " if cond else "FAIL ") + name + (f"  ({extra})" if extra else ""))
    with tempfile.TemporaryDirectory() as d:
        clip = f"{d}/clip.mkv"; f = 1001 / 30000; J = 90 * f   # joins sit on frame boundaries: frame 90 = 3.003 s
        # 6 s clip whose picture encodes the frame number (luma = 7 N mod 256) and a 440 Hz tone silent from 2.6 to 3.2 s
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "nullsrc=size=640x360:rate=30000/1001:duration=6,format=gray,geq=lum='mod(N*7\\,256)'",
                        "-f", "lavfi", "-i", "aevalsrc='0.3*sin(2*PI*440*t)*(1-between(t\\,2.6\\,3.2))':s=16000:d=6",
                        "-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", "-shortest", clip], check=True)
        words = [(1.55, 1.95, "hello"), (2.05, 2.55, "world,"), (3.25, 3.6, "again"), (3.7, 4.2, "today"), (2.9, 3.1, "cl-")]
        wj = f"{d}/words.json"
        json.dump(dict(transcription=[dict(offsets={"from": int(s * 1000), "to": int(e * 1000)}, text=" " + t) for s, e, t in sorted(words)]), open(wj, "w"))
        r = draw_join(clip, J, f"{d}/a.png", words=wj, left_id="S01", right_id="S02", left_src="10.00-13.00", right_src="40.00-43.00", note="synthetic")
        print(json.dumps({k: r[k] for k in ("frames", "words", "silences", "pause_at_cut_s", "size")}))
        im = Image.open(r["png"]).convert("RGB")
        check("png written at the layout size", list(im.size) == r["size"], f"{im.size}")
        check("8 frames drawn", r["frames"] == 8)
        check("5 words from whisper.cpp JSON", r["words"] == 5)
        band = [s for s in r["silences"] if s[0] <= J <= s[1]]
        check("silence 2.6-3.2 found around the cut", band and abs(band[0][0] - 2.6) < 0.01 and abs(band[0][1] - 3.2) < 0.01, f"{band}")
        check("pause across the cut 0.60 s", abs(r["pause_at_cut_s"] - 0.6) < 0.01, f"{r['pause_at_cut_s']}")
        xc = int(M + 1.5 / 3.0 * (W - 2 * M))
        px = [im.getpixel((xc + dx, y)) for dx in (-1, 0, 1) for y in range(300, r["size"][1] - 120, 7)]
        check("orange cut line drawn at the join", sum(abs(p[0] - SIGNAL[0]) < 30 and abs(p[1] - SIGNAL[1]) < 40 and p[2] < 90 for p in px) > 20)
        # the two edge frames are exactly frames 89 (end of the left piece) and 90 (start of the right piece)
        ft = frame_times(J, J - 1.5, J + 1.5, 8, 1 / f)
        got = [int(round(np.asarray(im_.convert("L"), dtype=float).mean())) for im_ in grab_frames(clip, [s_ for s_, _, _ in ft[3:5]])]
        nearest = [min(range(80, 100), key=lambda n: abs((7 * n) % 256 - g)) for g in got]   # +-3 luma from the yuv round trip
        check("edge frames are frames 89 and 90", nearest == [89, 90], f"luma {got} -> frames {nearest}")
        # preloaded samples (cut_qa path) and audio-only (no render) agree
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", clip, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
        x = np.frombuffer(raw, np.float32)
        r2 = draw_join(None, J, f"{d}/b.png", words=[w for w in words], samples=x, left_id="S01", right_id="S02")
        check("samples array, no picture: same silence", r2["frames"] == 0 and r2["silences"] and abs(r2["pause_at_cut_s"] - 0.6) < 0.01, f"{r2['silences']}")
        r3 = draw_join(clip, 0.4, f"{d}/c.png", transcribe=False)
        check("cut near the start clamps the window", r3["window"][0] == 0.0 and r3["frames"] == 8 and r3["words_from"] == "no words")
        out = Path("/tmp/cut_view-self-test"); out.mkdir(exist_ok=True); shutil.copy(r["png"], out / "join-3.00.png")
        print(f"sample: {out / 'join-3.00.png'}")
    print("self-test", "passed" if ok else "FAILED")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("render", nargs="?"); ap.add_argument("t_cut", nargs="?", type=float)
    ap.add_argument("--words", help="word transcript in render time (whisper.cpp JSON, normalised words, or start/end list)")
    ap.add_argument("--audio", help="audio to draw (default: the render's own audio), e.g. the dialogue wav cut_qa checked")
    ap.add_argument("--left-id"); ap.add_argument("--right-id"); ap.add_argument("--left-src"); ap.add_argument("--right-src")
    ap.add_argument("--window", type=float, default=1.5); ap.add_argument("--frames", type=int, default=8); ap.add_argument("--note")
    ap.add_argument("--quiet", type=float, default=QUIET_PEAK, help="peak level below which audio counts as quiet (default 0.04; raise it on a render with music, or pass --audio DIALOGUE)")
    ap.add_argument("--no-transcribe", action="store_true", help="without --words, draw no words instead of transcribing the window locally")
    ap.add_argument("-o", "--out"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.render or a.t_cut is None:
        ap.error("RENDER and T_CUT are required (or --self-test)")
    out = a.out or f"{Path(a.render).stem}--{sheet_name(a.t_cut)}"   # current folder; never beside a project's render
    r = draw_join(a.render, a.t_cut, out, words=a.words, audio=a.audio, left_id=a.left_id, right_id=a.right_id, left_src=a.left_src,
                  right_src=a.right_src, note=a.note, window=a.window, n_frames=a.frames, transcribe=not a.no_transcribe, quiet=a.quiet)
    print(json.dumps(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
