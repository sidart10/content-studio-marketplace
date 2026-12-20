#!/usr/bin/env python3
"""Small one-line captions in a quiet band of the frame, for screen walkthroughs (Sid filming his monitor).

The boxed sketch captions low in frame were "very overbearing" and sat "over the important things" on the 2026-10-25
system walkthrough; Sid picked small one-line captions in the wall space above the monitor instead
(shorts-profile.md, Captions). Words keep the locked wording and timing from burn_captions.py's <cut>.captions.json
(or any [[start, end, word], ...] list); this only changes the look and placement. The audio keeps its level: copied
when the output container takes its codec, else re-encoded once with no filter (a phone MOV's PCM into an MP4).

- Cues: one line, at most 4 words and about 24 characters, broken after punctuation, never ending on a weak word
  when it can be avoided, at most 2.2 s, lingering at most 0.2 s after the last word.
- Look: Plus Jakarta Sans semibold, white with a thin dark outline and soft shadow (it reads on the wall and on the
  lamp), centred, no box. Trailing commas and full stops are dropped.
- Placement: --center-y (default 175 px on a 1080x1920 frame), between the platform header and the monitor top.

Usage: burn_band_captions.py --video joined.mov --words cut.captions.json --out out.mp4 [--center-y 175]
       [--font-px 46] [--stills 12,40,95 --stills-out sheet.jpg]   (stills: render only those seconds, for a look check)
       burn_band_captions.py --self-test
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root


import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.shared.media import integrated_lufs, keep_audio_args

PLUGIN = engine_root() / "studio-plugin"
VENV_PY = engine_root() / ".venv/bin/python"
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:  # Pillow lives in the workspace venv
    if VENV_PY.is_file() and Path(sys.executable).resolve() != VENV_PY.resolve():
        raise SystemExit(subprocess.call([str(VENV_PY), __file__, *sys.argv[1:]]))
    raise

FONT = (engine_root() / "tools/motion/runtime/fonts/PlusJakartaSans-Variable.ttf")
W, H = 1080, 1920
WEAK = {"a", "an", "the", "to", "and", "of", "my", "your", "is", "it", "in", "on", "for", "that", "but", "so", "i",
        "i'm", "you", "how", "by", "or", "with", "at", "as", "this", "these", "are"}


def load_words(path: Path) -> list[tuple[float, float, str]]:
    data = json.loads(path.read_text())
    if isinstance(data, dict):
        data = [(w["start"], w["end"], w["word"]) for w in data["words"]]
    return [(float(a), float(b), str(t)) for a, b, t in data]


def cues(words, max_words=4, max_chars=24, max_s=2.2, linger=0.2):
    out, cur = [], []
    for k, w in enumerate(words):
        cur.append(w)
        nxt = words[k + 1] if k + 1 < len(words) else None
        text = " ".join(x[2] for x in cur)
        punct = w[2][-1] in ".,?!:;"
        weak = w[2].lower().strip(".,?!:;") in WEAK
        nxt_len = len(text) + 1 + len(nxt[2]) if nxt else 0
        full = len(cur) >= max_words or nxt_len > max_chars or (nxt and nxt[1] - cur[0][0] > max_s)
        gap = nxt is not None and nxt[0] - w[1] > 0.6
        if nxt is None or punct or gap or (full and not weak) or len(cur) >= max_words + 2:
            out.append(cur)
            cur = []
    merged = []
    for c in out:  # no one-word orphans unless the word is long or stands after a pause
        if merged and len(c) == 1 and len(c[0][2]) < 6 and c[0][0] - merged[-1][-1][1] < 0.3 and len(merged[-1]) < 5:
            merged[-1] = merged[-1] + c
        else:
            merged.append(c)
    res = []
    for i, c in enumerate(merged):
        end = c[-1][1] + linger
        if i + 1 < len(merged):
            end = min(end, merged[i + 1][0][0])
        text = " ".join(x[2] for x in c).rstrip(".,;:")
        res.append((c[0][0], max(end, c[0][0] + 0.25), text))
    return res


def font(px):
    f = ImageFont.truetype(str(FONT), px)
    try:
        f.set_variation_by_axes([620])
    except Exception:
        pass
    return f


def draw_cue(text, center_y, px) -> Image.Image:
    f = font(px)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bbox = d.textbbox((0, 0), text, font=f, stroke_width=3)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x, y = (W - tw) // 2 - bbox[0], center_y - th // 2 - bbox[1]
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).text((x, y + 3), text, font=f, fill=(0, 0, 0, 150), stroke_width=4, stroke_fill=(0, 0, 0, 150))
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(6)))
    ImageDraw.Draw(img).text((x, y), text, font=f, fill=(255, 255, 255, 255), stroke_width=3, stroke_fill=(20, 20, 20, 235))
    return img


def run(cmd):
    subprocess.run([str(c) for c in cmd], check=True)


def burn(video: Path, words: Path, out: Path, center_y: int = 175, font_px: int = 46) -> dict:
    cs = cues(load_words(words))
    work = out.parent / (out.stem + "-band-work")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    blank = work / "blank.png"
    Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(blank)
    total = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                 capture_output=True, text=True, check=True).stdout)
    lines, t = [], 0.0
    for i, (s, e, text) in enumerate(cs):
        if s > t + 0.01:
            lines += [f"file '{blank}'", f"duration {s - t:.3f}"]
        p = work / f"c{i:04d}.png"
        draw_cue(text, center_y, font_px).save(p)
        lines += [f"file '{p}'", f"duration {e - max(s, t):.3f}"]
        t = e
    lines += [f"file '{blank}'", f"duration {max(total - t, 0.04):.3f}", f"file '{blank}'"]
    (work / "caps.txt").write_text("\n".join(lines) + "\n")
    # captions don't touch sound: the picture is re-encoded under the overlay and the source audio keeps its level
    # (stream copy, or one plain AAC encode when the container can't take the source codec); no loudnorm here
    run(["ffmpeg", "-v", "error", "-y", "-i", video, "-f", "concat", "-safe", "0", "-i", work / "caps.txt",
         "-filter_complex", "[1:v]format=rgba,fps=30[cap];[0:v][cap]overlay=0:0:shortest=1,format=yuv420p[v]",
         "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-r", "30",
         *keep_audio_args(video, out), "-movflags", "+faststart", out])
    out.with_suffix(".captions.json").write_text(json.dumps(
        {"style": "band", "center_y": center_y, "font_px": font_px,
         "cues": [{"start": round(s, 3), "end": round(e, 3), "text": x} for s, e, x in cs]}, indent=1) + "\n")
    shutil.rmtree(work, ignore_errors=True)
    return {"out": str(out), "cues": len(cs)}


def stills(video: Path, words: Path, out: Path, seconds: str, sheet_out: Path | None, center_y: int, font_px: int) -> dict:
    cs = cues(load_words(words))
    work = out.parent / (out.stem + "-band-work")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    tiles = []
    for t in [float(x) for x in seconds.split(",")]:
        fr = work / f"f{t:.2f}.png"
        run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", video, "-frames:v", "1", "-vf", f"scale={W}:{H}", fr])
        base = Image.open(fr).convert("RGBA")
        cue = next((c for c in cs if c[0] <= t < c[1]), None)
        if cue:
            base = Image.alpha_composite(base, draw_cue(cue[2], center_y, font_px))
        tiles.append(base.convert("RGB").resize((W // 3, H // 3)))
    cols = min(len(tiles), 4)
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * W // 3, rows * H // 3))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * W // 3, (i // cols) * H // 3))
    sheet.save(sheet_out or out.with_suffix(".jpg"), quality=88)
    return {"cues": len(cs), "sheet": str(sheet_out or out.with_suffix(".jpg"))}


def self_test() -> int:
    """The band burn leaves the sound alone: loudness in = loudness out, on a copyable source and on one that is not."""
    def codec(p):
        return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name", "-of",
                               "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip()

    def packets(p, n=0):
        return subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-map", f"0:a:{n}", "-c", "copy", "-f", "md5", "-"],
                              capture_output=True, text=True, check=True).stdout.strip()

    def codecs(p):
        return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_name", "-of",
                               "csv=p=0", str(p)], capture_output=True, text=True).stdout.split()

    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        words = tmp / "words.json"
        words.write_text(json.dumps([[0.2 + i * 0.4, 0.5 + i * 0.4, w] for i, w in enumerate("captions leave the sound alone here".split())]))
        # a fading read well under -14 LUFS: any normalisation in the burn would move it by more than 10 LU
        fade = "volume='1-0.85*t/3':eval=frame"
        src = ["-f", "lavfi", "-i", f"color=c=gray:s={W}x{H}:r=30:d=3", "-f", "lavfi"]
        aac, mulaw = tmp / "cut.mp4", tmp / "phone.mov"
        run(["ffmpeg", "-v", "error", "-y", *src, "-i", "sine=f=220:d=3:sample_rate=48000", "-shortest", "-pix_fmt", "yuv420p",
             "-af", fade, "-c:a", "aac", aac])
        run(["ffmpeg", "-v", "error", "-y", *src, "-i", "sine=f=220:d=3:sample_rate=8000", "-shortest", "-pix_fmt", "yuv420p",
             "-af", fade, "-c:a", "pcm_mulaw", mulaw])
        rec = burn(aac, words, tmp / "cut-band.mp4")
        burn(mulaw, words, tmp / "phone-band.mp4")   # the MP4 muxer refuses mu-law on a copy: re-encoded, level kept
        # one file with both kinds of track, in each order: the AAC track is copied, the mu-law track re-encoded
        two = {}
        for name, order in (("aac-first", ("aac", "pcm_mulaw")), ("mulaw-first", ("pcm_mulaw", "aac"))):
            mixed = tmp / f"{name}.mov"
            run(["ffmpeg", "-v", "error", "-y", *src, "-i", "sine=f=220:d=3:sample_rate=48000", "-f", "lavfi", "-i",
                 "sine=f=330:d=3:sample_rate=8000", "-map", "0:v", "-map", "1:a", "-map", "2:a", "-shortest", "-pix_fmt",
                 "yuv420p", "-c:a:0", order[0], "-c:a:1", order[1], mixed])
            burn(mixed, words, tmp / f"{name}-band.mp4")
            two[name] = (mixed, tmp / f"{name}-band.mp4", order.index("aac"))
        a_in, a_out = integrated_lufs(aac), integrated_lufs(tmp / "cut-band.mp4")
        m_in, m_out = integrated_lufs(mulaw), integrated_lufs(tmp / "phone-band.mp4")
        print(f"AAC MP4: loudness in {a_in:.2f} LUFS, out {a_out:.2f} LUFS; mu-law MOV: in {m_in:.2f}, out {m_out:.2f}")
        checks = {
            "cues cut and record written": rec["cues"] >= 2 and (tmp / "cut-band.captions.json").is_file(),
            "source is not near -14 LUFS (the check can fail)": abs(a_in + 14) > 5 and abs(m_in + 14) > 5,
            "AAC source: loudness in = out (+-0.1 LU)": abs(a_out - a_in) <= 0.1,
            "AAC source is stream-copied": packets(aac) == packets(tmp / "cut-band.mp4"),
            "mu-law MOV burns to MP4 as AAC": codec(tmp / "phone-band.mp4") == "aac",
            "mu-law MOV: loudness in = out (+-0.1 LU)": abs(m_out - m_in) <= 0.1,
        }
        for name, (mixed, burned, aac_at) in two.items():
            checks[f"{name}: both tracks come out as AAC"] = codecs(burned) == ["aac", "aac"]
            checks[f"{name}: the AAC track is stream-copied"] = packets(mixed, aac_at) == packets(burned, aac_at)
        for k, v in checks.items():
            print(("PASS " if v else "FAIL ") + k)
            ok &= v
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", type=Path)
    ap.add_argument("--words", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--center-y", type=int, default=175)
    ap.add_argument("--font-px", type=int, default=46)
    ap.add_argument("--stills", help="comma-separated seconds: render a contact sheet of these moments only")
    ap.add_argument("--stills-out", type=Path)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not (a.video and a.words and a.out):
        ap.error("--video, --words and --out are required")
    if a.stills:
        print(json.dumps(stills(a.video, a.words, a.out, a.stills, a.stills_out, a.center_y, a.font_px)))
        return 0
    print(json.dumps(burn(a.video, a.words, a.out, a.center_y, a.font_px)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
