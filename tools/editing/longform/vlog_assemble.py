#!/usr/bin/env python3
"""Assemble a footage-vlog section or rough cut from a JSON spec with FFmpeg (no Resolve needed).

    vlog_assemble.py SPEC.json [--force]

Spec keys:
  out            output MP4 (refuses to overwrite unless --force)
  work           folder for intermediates (ProRes 422 LT + PCM, one per item, reused when unchanged)
  lut            optional .cube applied to every clip and photo before layout (e.g. the warm travel look)
  lines          optional speaker-labelled lines file (analyze-footage-speech `speech.py lines`): {sha: [lines]}
  subtitles      true to burn each line inside a clip window as a bottom-centred caption (PNG overlay)
  fade_in, fade_out   seconds of fade from/to black at the start and end (default 1.0 / 1.5)
  loudness       integrated LUFS target for the single-pass loudnorm (default -14)
  items: [
    {"type": "clip", "src": PATH, "sha": SHA, "in": S, "out": E, "gain_db": 0, "title": MOV, "subs": true, "note": "..."},
    {"type": "photo", "src": PATH, "seconds": 4.0, "zoom": 1.06, "bed": {"src": PATH, "in": S, "gain_db": -8}},
    {"type": "black", "seconds": 1.0, "title": MOV}
  ]
Layout: 1920x1080 at 29.97 fps. Every picture sits whole ("contain") over a blurred, darkened copy of itself filling
the frame, so portrait phone clips keep their full height and nothing is cropped. Titles are transparent overlays
(editorial_titles.py) laid over the item from its start. Sources are only read. Writes OUT plus OUT.timeline.json
(each item's timeline start, duration, source range and subtitle lines) for verification and cut QA.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root


import argparse
import hashlib
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

W, H, FPS = 1920, 1080, "30000/1001"
FRAME = 1001 / 30000


def frames(d):
    """Round a duration to whole frames so pieces concatenate without timestamp gaps."""
    return round(round(d / FRAME) * FRAME, 6)
KIT_FONTS = (engine_root() / "tools/editing/legacy/remotion/public/fonts")
BG = ("split[m][b];[b]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=30:3,"
      "eq=brightness=-0.10:saturation=0.85[bg];[m]scale=1920:1080:force_original_aspect_ratio=decrease[fg];"
      "[bg][fg]overlay=(W-w)/2:(H-h)/2")


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"ffmpeg failed: {' '.join(cmd[:8])}…\n{r.stderr[-1500:]}")


def probe_dur(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def stream_durs(p):
    def one(sel):
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", sel, "-show_entries", "stream=duration",
                              "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True).stdout.split()
        return float(out[0]) if out else 0.0
    return one("v:0"), one("a:0")


def key(*parts):
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:12]


def subtitle_png(text, path):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    font = ImageFont.truetype(str(KIT_FONTS / "Inter-Variable.ttf"), 44)
    try:
        font.set_variation_by_name("SemiBold")
    except Exception:
        pass
    lines = textwrap.wrap(text, 46)[:2]
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(im), ImageDraw.Draw(sh)
    lh = 58
    y = H - 80 - len(lines) * lh
    for ln in lines:
        w = d.textlength(ln, font=font)
        x = (W - w) / 2
        ds.text((x + 2, y + 3), ln, font=font, fill=(0, 0, 0, 200))
        d.text((x, y), ln, font=font, fill=(255, 255, 255, 255))
        y += lh
    out = Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4)), im)
    out.save(path)


def fix_text(spec, text):
    """Spec "text_fixes" {wrong: right} (substring replace) and "drop_subs" [substring] for mistranslations."""
    for wrong, right in (spec.get("text_fixes") or {}).items():
        text = text.replace(wrong, right)
    if any(d.lower() in text.lower() for d in spec.get("drop_subs") or []):
        return ""
    return text.strip()


def chunk_cue(start, end, text, width=46):
    """Split a long line into balanced two-line chunks timed across the whole line (no orphan last word)."""
    rows = textwrap.wrap(text, width)
    n = max(1, -(-len(rows) // 2))
    if n == 1:
        return [{"start": round(start, 2), "end": round(end, 2), "text": text}]
    words, chunks, per = text.split(), [], -(-len(text.split()) // n)
    for k in range(n):
        part = " ".join(words[k * per:(k + 1) * per])
        if part:
            chunks.append(part)
    span = max(0.6, end - start)
    total = sum(len(c) for c in chunks)
    out, t = [], start
    for c in chunks:  # time each chunk by its share of the characters
        d = span * len(c) / total
        out.append({"start": round(t, 2), "end": round(t + d, 2), "text": c})
        t += d
    return out


def merge_short(cues, dur):
    """Merge a too-short cue into the next one when they are close and fit on two lines together."""
    out = []
    for c in sorted(cues, key=lambda c: c["start"]):
        if out:
            p = out[-1]
            short = p["end"] - p["start"] < max(1.2, len(p["text"]) / 17.0)
            if short and c["start"] - p["end"] < 0.5 and len(p["text"]) + len(c["text"]) <= 88:
                p["text"], p["end"] = f"{p['text']} {c['text']}", c["end"]
                continue
        out.append(dict(c))
    return out


def look_chain(spec):
    return f"lut3d=file='{spec['lut']}'," if spec.get("lut") else ""


def render_item(spec, it, work, lines):
    """Renders one item to an intermediate MOV; returns (path, duration, subtitle cues relative to item start)."""
    cues = []
    if it["type"] == "clip":
        a, b = float(it["in"]), float(it["out"])
        src_len = probe_dur(it["src"])
        if b > src_len - 0.05:  # the plan asked past the end of the clip
            b = max(a + 0.5, src_len - 0.05)
        dur = frames(b - a)
        b = a + dur
        it["_effective_out"] = round(b, 3)
        if it.get("cues") is not None and spec.get("subtitles"):  # hand-written cues in source time
            for c in it["cues"]:
                cs, ce = float(c["start_s"]), float(c["end_s"])
                if ce > a + 0.1 and cs < b - 0.1:
                    cues += chunk_cue(max(0.0, cs - a), min(dur, ce - a + 0.2), c["text"])
        elif it.get("subs", True) and spec.get("subtitles") and lines is not None:
            for ln in lines.get(it.get("sha"), []):
                s, e = float(ln.get("start_s") or 0), float(ln.get("end_s") or 0)
                text = fix_text(spec, (ln.get("text") or "").strip())
                inside = max(0.0, min(e, b) - max(s, a)) / max(0.01, e - s)
                if text and inside >= 0.7:  # only lines the viewer actually hears
                    cues += chunk_cue(max(0.0, s - a), min(dur, e - a + 0.25), text)
        cues = merge_short(cues, dur)
        for i, c in enumerate(cues):  # at most ~17 characters per second on screen
            need = max(1.2, len(c["text"]) / 17.0)
            limit = cues[i + 1]["start"] - 0.05 if i + 1 < len(cues) else dur
            if c["end"] - c["start"] < need:
                c["end"] = c["start"] + need
            c["end"] = round(min(c["end"], limit), 2)  # never two lines on screen at once (Sid, r002: "overlapping")
        cues = [c for c in cues if c["end"] - c["start"] >= 0.3]
        k = key("clip", it["src"], a, b, spec.get("lut"), it.get("gain_db", 0), it.get("title"), cues)
        out = work / f"{Path(it['src']).stem[:24]}--{a:.1f}-{b:.1f}--{k}.mov"
        if out.exists():
            return out, dur, cues
        inputs = ["-ss", f"{a:.3f}", "-t", f"{dur:.3f}", "-i", it["src"]]
        chain = f"[0:v]{look_chain(spec)}{BG},fps={FPS},format=yuv422p10le[v0]"
        last, n = "v0", 1
        if it.get("title"):
            inputs += ["-i", it["title"]]
            chain += f";[{n}:v]format=yuva444p10le,setpts=PTS-STARTPTS[t{n}];[{last}][t{n}]overlay=0:0:eof_action=pass[v{n}]"
            last, n = f"v{n}", n + 1
        for c in cues:
            png = work / f"sub-{key(c['text'])}.png"
            if not png.exists():
                subtitle_png(c["text"], png)
            inputs += ["-loop", "1", "-t", f"{dur:.3f}", "-i", str(png)]
            chain += (f";[{last}][{n}:v]overlay=0:0:enable='between(t,{c['start']:.2f},{c['end']:.2f})'[v{n}]")
            last, n = f"v{n}", n + 1
        gain = float(it.get("gain_db", 0))
        chain += (f";[0:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{dur:.3f},volume={gain}dB,"
                  f"afade=t=in:d=0.06,afade=t=out:st={max(0.0, dur - 0.08):.3f}:d=0.08[a]")
        run(["ffmpeg", "-nostdin", "-y", "-v", "error", *inputs, "-filter_complex", chain, "-map", f"[{last}]",
             "-map", "[a]", "-t", f"{dur:.3f}", "-c:v", "prores_ks", "-profile:v", "1", "-c:a", "pcm_s16le", str(out)])
        return out, dur, cues
    if it["type"] == "photo":
        dur = frames(float(it.get("seconds", 4.0)))
        zoom = float(it.get("zoom", 1.06))
        src = it["src"]
        if src.lower().endswith((".heic", ".heif")):
            jpg = work / f"{Path(src).stem}-{key(src)}.jpg"
            if not jpg.exists():
                run(["sips", "-s", "format", "jpeg", src, "--out", str(jpg)])
            src = str(jpg)
        bed = it.get("bed")
        k = key("photo", src, dur, zoom, spec.get("lut"), bed, it.get("title"))
        out = work / f"photo-{Path(src).stem[:20]}--{k}.mov"
        if out.exists():
            return out, dur, cues
        nframes = int(round(dur * 30000 / 1001))
        # slow push-in on the whole picture (contain), blurred copy behind
        chain = (f"[0:v]{look_chain(spec)}scale=1920:1080:force_original_aspect_ratio=decrease,"
                 f"scale=trunc(iw*2/2):trunc(ih*2/2),pad=ceil(iw/2)*2:ceil(ih/2)*2[p];"
                 f"[p]split[m][b];[b]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=30:3,"
                 f"eq=brightness=-0.10:saturation=0.85[bg];"
                 f"[m]scale=iw*4:ih*4,zoompan=z='1+({zoom}-1)*on/{nframes}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                 f":d={nframes}:fps={FPS}:s=1920x1080,scale=1920:1080:force_original_aspect_ratio=decrease[fg];"
                 f"[bg][fg]overlay=(W-w)/2:(H-h)/2,fps={FPS},format=yuv422p10le[v]")
        title_in = []
        if it.get("title"):  # editorial card over the photo, from its start
            title_in = ["-i", it["title"]]
            chain = chain.replace("format=yuv422p10le[v]", "format=yuv422p10le[v0]")
            chain += ";[2:v]format=yuva444p10le,setpts=PTS-STARTPTS[t];[v0][t]overlay=0:0:eof_action=pass[v]"
        if bed:  # natural sound under a still (wind, waves) instead of dead silence
            if float(bed["in"]) + dur > probe_dur(bed["src"]) - 0.05:
                raise SystemExit(f"bed for {Path(it['src']).name} runs past the end of {Path(bed['src']).name} "
                                 f"({float(bed['in']):.2f}+{dur:.2f} s); pick an earlier start or another clip")
            audio_in = ["-ss", f"{float(bed['in']):.3f}", "-t", f"{dur:.3f}", "-i", bed["src"]]
            chain += (f";[1:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{dur:.3f},"
                      f"volume={float(bed.get('gain_db', -8))}dB,"
                      f"afade=t=in:d=0.3,afade=t=out:st={max(0.0, dur - 0.3):.3f}:d=0.3[a]")
            amap = "[a]"
        else:
            audio_in = ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
            amap = "1:a"
        run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-loop", "1", "-t", f"{dur:.3f}", "-i", src, *audio_in, *title_in,
             "-filter_complex", chain, "-map", "[v]", "-map", amap, "-t", f"{dur:.3f}", "-c:v", "prores_ks",
             "-profile:v", "1", "-c:a", "pcm_s16le", str(out)])
        return out, dur, cues
    if it["type"] == "black":
        dur = frames(float(it.get("seconds", 1.0)))
        k = key("black", dur, it.get("title"))
        out = work / f"black--{k}.mov"
        if out.exists():
            return out, dur, cues
        inputs = ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", f"color=black:s=1920x1080:r={FPS}",
                  "-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        chain, last = "[0:v]format=yuv422p10le[v0]", "v0"
        if it.get("title"):
            inputs += ["-i", it["title"]]
            chain += ";[2:v]format=yuva444p10le[t];[v0][t]overlay=0:0:eof_action=pass[v1]"
            last = "v1"
        run(["ffmpeg", "-nostdin", "-y", "-v", "error", *inputs, "-filter_complex", chain, "-map", f"[{last}]",
             "-map", "1:a", "-t", f"{dur:.3f}", "-c:v", "prores_ks", "-profile:v", "1", "-c:a", "pcm_s16le", str(out)])
        return out, dur, cues
    raise SystemExit(f"unknown item type {it['type']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    spec = json.loads(Path(a.spec).read_text())
    out = Path(spec["out"])
    if out.exists() and not a.force:
        raise SystemExit(f"{out} exists; make a new version instead of overwriting")
    work = Path(spec["work"])
    work.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = json.loads(Path(spec["lines"]).read_text()) if spec.get("lines") else None
    parts, timeline, t = [], [], 0.0
    for i, it in enumerate(spec["items"]):
        p, d, cues = render_item(spec, it, work, lines)
        vd, ad = stream_durs(p)
        if 0.004 < d - vd <= 0.1:  # frame-rate conversion dropped a frame at the trim: hold the last frame
            fixed = p.with_name(p.stem + "--fr.mov")
            if not fixed.exists():
                n = int(round(d / FRAME))
                run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(p), "-vf",
                     f"tpad=stop_mode=clone:stop_duration=0.2,trim=end_frame={n},setpts=PTS-STARTPTS", "-af",
                     f"apad,atrim=0:{d:.6f}", "-c:v", "prores_ks", "-profile:v", "1", "-c:a", "pcm_s16le", str(fixed)])
            p = fixed
            vd, ad = stream_durs(p)
        if abs(vd - ad) > 0.04 or abs(vd - d) > 0.05:  # a short audio stream would shift every later item's sound
            raise SystemExit(f"item {i} {p.name}: video {vd:.3f}s, audio {ad:.3f}s, planned {d:.3f}s; delete it and rerun")
        parts.append(p)
        timeline.append({"i": i, "type": it["type"], "src": it.get("src"), "in": it.get("in"),
                         "out": it.get("_effective_out", it.get("out")),
                         "start": round(t, 3), "duration": d, "note": it.get("note"),
                         "subtitles": [{"start": round(t + c["start"], 2), "end": round(t + c["end"], 2),
                                        "text": c["text"]} for c in cues]})
        t += d
        print(f"  {i:02d} {it['type']:5s} {d:6.2f}s  {Path(it.get('src') or 'black').name}", flush=True)
    total = round(t, 3)
    subs = sorted((c["start"], c["end"]) for it in timeline for c in it["subtitles"])
    clash = [(a, b) for (a, b), (c, d) in zip(subs, subs[1:]) if c < b - 0.01]
    if clash:
        raise SystemExit(f"{len(clash)} overlapping subtitles, first at {clash[0][0]:.2f} s")
    fi, fo = float(spec.get("fade_in", 1.0)), float(spec.get("fade_out", 1.5))
    lst = work / f"concat-{out.stem}.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    # concat filter (not the demuxer): pieces are laid end to end by their decoded length, so container
    # timestamp offsets cannot add gaps (v06/v07 ran 0.37-0.6 s long with the demuxer)
    inputs = [x for p in parts for x in ("-i", str(p))]
    # reset each piece's timestamps: a piece whose first frame is stamped 0.033 s would open a one-frame gap
    graph = "".join(f"[{k}:v:0]setpts=PTS-STARTPTS[v{k}];[{k}:a:0]asetpts=PTS-STARTPTS[a{k}];" for k in range(len(parts)))
    graph += "".join(f"[v{k}][a{k}]" for k in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=1[cv][ca];"
    graph += (f"[cv]fade=t=in:d={fi},fade=t=out:st={max(0, total - fo):.3f}:d={fo},format=yuv420p[v];"
              f"[ca]afade=t=in:d={fi},afade=t=out:st={max(0, total - fo):.3f}:d={fo},"
              f"loudnorm=I={spec.get('loudness', -14)}:TP=-2.0:LRA=11,alimiter=limit=0.79:level=disabled[a]")
    run(["ffmpeg", "-nostdin", "-y", "-v", "error", *inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
         "-ar", "48000", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(out)])
    Path(str(out) + ".timeline.json").write_text(json.dumps({"spec": str(Path(a.spec).resolve()), "duration": total,
                                                             "items": timeline}, indent=1, ensure_ascii=False))
    print(f"wrote {out} ({total:.1f} s, {len(parts)} items; rendered {probe_dur(out):.1f} s)")


if __name__ == "__main__":
    sys.exit(main())
