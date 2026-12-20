#!/usr/bin/env python3
"""Cut a captioned 9:16 clip from an approved landscape cut. Local only: ffmpeg, Chrome, whisper-cli.

Example:
  python3 make_vertical_clip.py --source exports/review/cut.mp4 --start 0 --end 31.98 \
      --out publish/social/clips/clip-01-cold-open.mp4 --tag "How AI memory actually works" \
      --style publish/social/build/style.json

Captions come from a word-timed local whisper.cpp pass over just this range (not billed),
chunked so lines never end on small words. Audio is normalized to -14 LUFS with short fades.
The crop is a straight vertical crop around --crop-x (centre of the subject, in source pixels; default the frame
centre). --crop-x auto frames each shot on Sid's measured face (lib/reframe.py): moves only at cuts or eased inside a
take, faceless shots get a centre zoom, never a blur.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root

from tools.packaging.social.social_kit import find_chrome  # noqa: E402

PLUGIN = plugin_root()
DEFAULT_FONT = PLUGIN.parent / "tools/editing/legacy/remotion/public/fonts/Inter-Variable.ttf"
DEFAULT_MODEL = Path.home() / ".local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin"
WEAK = {"is", "or", "the", "a", "an", "to", "and", "of", "that", "your", "you", "in", "on", "at", "it", "my", "its", "be",
        "about", "with", "for", "what", "this", "how", "where", "so", "but", "if", "when", "then", "than", "are", "was",
        "get", "can", "not", "either"}


def video_size(path: Path) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    for stream in json.loads(out).get("streams", []):
        if stream.get("width") and stream.get("height"):
            return int(stream["width"]), int(stream["height"])
    raise SystemExit(f"No video stream with a size in {path}")


def transcribe(source: Path, start: float, dur: float, work: Path, model: Path) -> list[list]:
    wav = work / "range.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start}", "-t", f"{dur}", "-i", str(source), "-ac", "1", "-ar", "16000", str(wav)], check=True)
    subprocess.run(["whisper-cli", "-m", str(model), "-f", str(wav), "-l", "en", "-ml", "1", "-sow", "-oj", "-of", str(work / "range"), "-np"],
                   capture_output=True, check=True)
    data = json.loads((work / "range.json").read_text(encoding="utf-8"))
    words = []
    for seg in data["transcription"]:
        t = seg["text"].strip()
        if t:
            words.append([seg["offsets"]["from"] / 1000, seg["offsets"]["to"] / 1000, t])
    return words


def chunk(words: list[list], dur: float) -> list[tuple[float, float, str]]:
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        txt = " ".join(x[2] for x in cur)
        weak = w[2].lower().strip(".,?!") in WEAK
        if w[2][-1] in ".,?!" or ((len(cur) >= 4 or len(txt) >= 22) and not weak) or len(cur) >= 6 or len(txt) >= 30:
            chunks.append(cur); cur = []
    if cur:
        chunks.append(cur)
    segs = []
    for i, c in enumerate(chunks):
        s, e = c[0][0], c[-1][1]
        nxt = chunks[i + 1][0][0] if i + 1 < len(chunks) else dur
        segs.append((max(s, 0.0), min(max(e + 0.15, s + 0.5), nxt), " ".join(x[2] for x in c)))
    return segs


def crop_x_arg(v: str):
    return v if v == "auto" else float(v)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True, type=Path)
    ap.add_argument("--start", required=True, type=float)
    ap.add_argument("--end", required=True, type=float)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--tag", default="", help="small label at the top of every frame")
    ap.add_argument("--crop-x", type=crop_x_arg, default=None,
                    help="subject centre x in source pixels, or auto (face track, lib/reframe.py); default: frame centre")
    ap.add_argument("--style", type=Path, default=None, help="episode style.json (caption_bg, caption_ink, accent, caption_font_path)")
    ap.add_argument("--fixes", type=Path, default=None, help="JSON {wrong: right} transcription fixes, e.g. {\"Clawed\": \"Claude\"}")
    ap.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    a = ap.parse_args()

    style = json.loads(a.style.read_text(encoding="utf-8")) if a.style else {}
    base = a.style.parent if a.style else Path.cwd()
    font = (base / style["caption_font_path"]).resolve() if style.get("caption_font_path") else DEFAULT_FONT
    bg, ink, accent = style.get("caption_bg", "#F3EDE2"), style.get("caption_ink", "#191714"), style.get("caption_accent", style.get("accent", "#8D3925"))
    fixes = json.loads(a.fixes.read_text(encoding="utf-8")) if a.fixes else {}

    width, height = video_size(a.source)
    cw = round(height * 9 / 16 / 2) * 2
    if a.crop_x == "auto":
        from tools.editing.shared import reframe
        track = reframe.track(a.source, a.start, a.end)
        for s in track["segments"]:
            if s.get("needs_vertical"):
                print(f"warning: {s['start']:.1f}-{s['end']:.1f} s looks like a page or graphic; graphics are never cropped "
                      "into 9:16 (Sid, 2026-10-21): use its vertical version instead", file=sys.stderr)
        crop = reframe.crop_expr(track, 9, 16, a.start, a.end)
        x0 = [reframe.crop_for(track, s["start"], 9, 16) for s in track["segments"]]
    else:
        cx = a.crop_x if a.crop_x is not None else width / 2
        x0 = int(min(max(cx - cw / 2, 0), width - cw))
        crop = f"{cw}:{height}:{x0}:0"
    dur = a.end - a.start
    chrome = find_chrome()
    a.out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        words = transcribe(a.source, a.start, dur, work, a.model)
        for w in words:
            for wrong, right in fixes.items():
                w[2] = w[2].replace(wrong, right)
        segs = chunk(words, dur)
        css = (f"@font-face {{ font-family: CAP; src: url('{font.as_uri()}'); }} html,body {{ margin:0; background:transparent; width:1080px; height:1920px; }}"
               f".tag {{ position:absolute; top:236px; left:50%; transform:translateX(-50%); background:{bg}; color:{ink}; font:600 34px/1 CAP;"
               f" letter-spacing:.06em; padding:18px 28px; white-space:nowrap; border-bottom:4px solid {accent}; }}"
               f".cap {{ position:absolute; left:50%; transform:translateX(-50%); bottom:345px; max-width:860px; background:{bg}; color:{ink};"
               f" font:650 60px/1.15 CAP; padding:20px 30px; text-align:center; }}")

        def render(name: str, text: str) -> Path:
            tag = f'<div class="tag">{a.tag}</div>' if a.tag else ''
            cap = f'<div class="cap">{text}</div>' if text else ''
            h = work / f"{name}.html"; p = work / f"{name}.png"
            h.write_text(f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body>{tag}{cap}</body></html>', encoding="utf-8")
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                            "--default-background-color=00000000", "--force-device-scale-factor=1", "--window-size=1080,1920",
                            f"--screenshot={p}", h.as_uri()], capture_output=True)
            return p

        blank = render("blank", "")
        lines, t = [], 0.0
        for i, (s, e, text) in enumerate(segs):
            if s > t + 0.01:
                lines += [f"file '{blank}'", f"duration {s - t:.3f}"]
            lines += [f"file '{render(f'c{i:03d}', text)}'", f"duration {e - s:.3f}"]
            t = e
        if dur > t:
            lines += [f"file '{blank}'", f"duration {dur - t:.3f}"]
        lines += [f"file '{blank}'"]
        (work / "caps.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        fc = (f"[0:v]crop={crop},scale=1080:1920:flags=lanczos,setsar=1[bg];"
              "[1:v]format=rgba,fps=30000/1001[cap];[bg][cap]overlay=0:0:shortest=1,format=yuv420p[v];"
              f"[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=in:d=0.03,afade=t=out:st={dur - 0.04:.3f}:d=0.04[a]")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a.start}", "-t", f"{dur}", "-i", str(a.source),
                        "-f", "concat", "-safe", "0", "-i", str(work / "caps.txt"), "-filter_complex", fc,
                        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", "30000/1001",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(a.out)], check=True)
        a.out.with_suffix(".captions.json").write_text(json.dumps(
            {"source": str(a.source), "start": a.start, "end": a.end, "crop_x0": x0, "segments": segs}, indent=1), encoding="utf-8")
    print(json.dumps({"out": str(a.out), "seconds": round(dur, 2), "caption_chunks": len(segs)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
