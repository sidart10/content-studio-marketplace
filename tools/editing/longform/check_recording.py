#!/usr/bin/env python3
"""Check a shoot right after recording, before any editing: catch what would otherwise force a reshoot or a fix in post.

    check_recording.py FILE [FILE ...] --out a-roll/recording-check [--every 20] [--mic MIC_FILE]

FILE is a camera or screen recording (video) or a separate mic file (audio). `--mic` names the file that carries the
voice that will be used (usually the OBS mic); camera files are then also measured for their offset against it.
Run it with the workspace Python (`.venv/bin/python`): it needs numpy, and Apple Vision (pyobjc) for the face checks.

What it checks (each one maps to a problem found only after editing on the memory video):
- format: resolution, frame rate (30 vs 29.97 mixes drop frames in Resolve), duration, audio streams; frame rates that
  differ between files are flagged;
- voice audio: clipping, speech level too low or too hot, room-noise floor per 30 s (fan, AC or fridge noise; a step
  between windows is what made the hiss jump at 11:38), mains hum (50/60 Hz), dropouts (digital silence mid-take);
- picture, a frame every --every seconds: face present, framing drift (face centre and size against the take's median),
  face exposure (too dark, too bright, clipped highlights on skin), soft focus on the face, white-balance drift;
- sync: each camera's audio offset against the mic file, for files of the SAME take (on the memory video the Sony full
  read measured -4.34 s, the timeline's 4.343 s offset with the opposite sign: add -offset to a mic time).

Output: <out>/report.md, <out>/recording-check.json and a contact sheet per video. "block" = fix before editing (reshoot
or re-record the part); "review" = look at the frames or listen, then note why it is fine.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

SR = 16000
HERE = Path(__file__).resolve().parent


def probe(path: str) -> dict:
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate,sample_rate,channels",
                                   "-of", "json", path], capture_output=True, text=True).stdout or "{}")
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), None)
    a = [s for s in j.get("streams", []) if s.get("codec_type") == "audio"]
    fps = None
    if v and v.get("r_frame_rate"):
        n, d = v["r_frame_rate"].split("/"); fps = round(int(n) / int(d), 3) if int(d) else None
    return dict(duration_s=round(float(j.get("format", {}).get("duration", 0) or 0), 2), video=bool(v), width=v and v.get("width"), height=v and v.get("height"),
                fps=fps, audio_streams=len(a), sample_rate=a and int(a[0].get("sample_rate", 0)), channels=a and a[0].get("channels"))


def load_audio(path: str, secs: float | None = None) -> np.ndarray:
    args = ["ffmpeg", "-v", "error", "-i", path] + (["-t", str(secs)] if secs else []) + ["-map", "0:a:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(args, capture_output=True).stdout, np.float32)


def fmt(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


class Flags:
    def __init__(self): self.items = []
    def add(self, file, check, t, severity, what): self.items.append(dict(file=Path(file).name, check=check, t=round(t, 2), at=fmt(t), severity=severity, what=what))


def check_audio(path: str, flags: Flags) -> dict:
    x = load_audio(path)
    if not len(x): flags.add(path, "audio", 0, "block", "no audio stream could be read"); return {}
    full = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-ac", "1", "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
    clip = np.abs(full) >= 0.995; n_clip = int(clip.sum())
    if n_clip > 20:
        where = np.flatnonzero(clip)[:1][0] / (len(full) / max(len(x) / SR, 1e-9))
        flags.add(path, "clipping", where, "block", f"{n_clip} clipped samples (first near here): the mic gain is too high; distortion cannot be removed in post")
    h = int(SR * 0.05); n = len(x) // h; fr = x[: n * h].reshape(n, h); db = 20 * np.log10(np.sqrt((fr ** 2).mean(1)) + 1e-9)
    speech = float(np.percentile(db, 95)); floor = float(np.percentile(db, 10))
    if speech < -30: flags.add(path, "level", 0, "review", f"speech is quiet ({speech:.1f} dBFS at the 95th percentile; aim for -24 to -12): noise rises when it is boosted")
    if speech > -8: flags.add(path, "level", 0, "review", f"speech is hot ({speech:.1f} dBFS): close to clipping on loud words")
    # room noise per 30 s: the 5th-percentile level of 50 ms frames (the pauses between sentences). A step that holds
    # for a minute is a fan, AC or fridge switching; on the memory video's full read it rose 6 dB at 6:30 and fell at 20:30,
    # which is what made the hiss jump at cuts.
    win = int(30 / 0.05); levels = [(s * 0.05, float(np.percentile(db[s:s + win], 5))) for s in range(0, n - win // 3, win)]
    L = [l for _, l in levels]; last = -99
    for i in range(2, len(L) - 1):
        before, after = np.median(L[max(0, i - 3):i]), np.median(L[i:i + 3])
        if abs(after - before) >= 4 and i - last > 3:
            j = max(range(i - 1, min(i + 2, len(L))), key=lambda k: abs(L[k] - L[k - 1])); last = j
            flags.add(path, "noise-step", levels[j][0], "block", f"room noise changes {after - before:+.1f} dB here and stays (fan, AC or fridge switching): it will jump at cuts; switch it off and re-record, or keep each section on one side of it")
    if floor > -50: flags.add(path, "noise-floor", 0, "review", f"room noise floor is {floor:.1f} dBFS (aim below -55): heavy noise reduction will make the voice sound processed")
    # mains hum: 50/60 Hz and harmonics standing out in the quiet frames
    q = np.flatnonzero(db <= np.percentile(db, 10))[:400]
    if len(q) > 20:
        L = int(SR * 0.5); segs = [x[i * h: i * h + L] for i in q if i * h + L <= len(x)][:60]
        if segs:
            P = np.mean(np.abs(np.fft.rfft(np.array(segs) * np.hanning(L), axis=1)) ** 2, axis=0); fq2 = np.fft.rfftfreq(L, 1 / SR)
            for base in (50, 60):
                pk = [P[np.argmin(np.abs(fq2 - k * base))] for k in (1, 2, 3)]
                ref = np.median(P[(fq2 > 30) & (fq2 < 400)])
                if np.mean(pk) > ref * 30: flags.add(path, "hum", 0, "review", f"{base} Hz mains hum in the room noise: check cables, lights or a ground loop")
    # dropouts: exact digital silence mid-take
    z = np.abs(x) < 1e-7; runs, i = [], 0
    while i < len(z):
        if z[i]:
            j = i
            while j < len(z) and z[j]: j += 1
            if (j - i) / SR > 0.1 and i > SR and j < len(z) - SR: runs.append((i / SR, (j - i) / SR))
            i = j
        else: i += 1
    for t, d in runs[:10]: flags.add(path, "dropout", t, "block", f"{d:.2f} s of digital silence mid-take (recorder dropped audio)")
    return dict(speech_dbfs=round(speech, 1), floor_dbfs=round(floor, 1), noise_by_30s=[(fmt(t), round(l, 1)) for t, l in levels], clipped=n_clip, dropouts=len(runs))


def face(path: str):
    from tools.shared import vision

    res = vision.detect_faces(Path(path), landmarks=False)
    if res.status != "ok" or not res.items:
        return None
    bb = res.items[0]["vision_bbox"]
    return dict(x=bb[0], y=bb[1], w=bb[2], h=bb[3])  # normalised, origin bottom-left


def check_picture(path: str, info: dict, every: float, flags: Flags, sheets: Path) -> dict:
    from tools.shared import vision

    if not vision.vision_available():
        flags.add(path, "picture", 0, "review", "Apple Vision (pyobjc) not available: run with the workspace .venv Python for face checks")
        return {}
    times = list(np.arange(min(5.0, info["duration_s"] / 2), max(info["duration_s"] - 1, 1), every))
    rows = []
    from PIL import Image
    with tempfile.TemporaryDirectory() as d:
        for i, t in enumerate(times):
            f = f"{d}/f{i:04d}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=960:-2", f], check=True)
            im = np.asarray(Image.open(f).convert("RGB")).astype(np.float32); H, W, _ = im.shape
            fc = face(f); r = dict(t=float(t), face=fc)
            Y = 0.2126 * im[..., 0] + 0.7152 * im[..., 1] + 0.0722 * im[..., 2]
            r["rb"] = float(im[..., 0].mean() / max(im[..., 2].mean(), 1)); r["blown"] = float((Y >= 250).mean())
            if fc:
                x0, x1 = int(fc["x"] * W), int((fc["x"] + fc["w"]) * W); y1, y0 = int((1 - fc["y"]) * H), int((1 - fc["y"] - fc["h"]) * H)
                roi = Y[max(0, y0):y1, max(0, x0):x1]
                if roi.size:
                    r["face_luma"] = float(roi.mean()); r["face_clip"] = float((roi >= 250).mean())
                    lap = roi[1:-1, 1:-1] * 4 - roi[:-2, 1:-1] - roi[2:, 1:-1] - roi[1:-1, :-2] - roi[1:-1, 2:]
                    r["sharp"] = float(lap.var())
            rows.append(r)
        if times:
            from tools.editing.longform.contact_sheet import sheet
            sheets.mkdir(parents=True, exist_ok=True); pick = times[:: max(1, len(times) // 24)][:24]
            sheet(path, str(sheets / f"{Path(path).stem}.png"), [float(t) for t in pick], cols=6, width=320)
    F = [r for r in rows if r["face"]]
    missing = [r for r in rows if not r["face"]]
    if rows and len(missing) / len(rows) > 0.1:
        flags.add(path, "no-face", missing[0]["t"], "review", f"no face found in {len(missing)} of {len(rows)} sampled frames (first here): out of frame, turned away, or a screen recording")
    if F:
        cx = np.median([r["face"]["x"] + r["face"]["w"] / 2 for r in F]); cy = np.median([r["face"]["y"] + r["face"]["h"] / 2 for r in F]); w = np.median([r["face"]["w"] for r in F])
        top = np.median([1 - (r["face"]["y"] + r["face"]["h"]) for r in F])
        if top < 0.04: flags.add(path, "headroom", 0, "review", "the top of the face is almost at the frame edge: the 1.18 punch-in will crop the head")
        for r in F:
            f = r["face"]
            dx = abs(f["x"] + f["w"] / 2 - cx); dy = abs(f["y"] + f["h"] / 2 - cy); dw = abs(f["w"] - w) / w
            if dx > 0.08 or dy > 0.08 or dw > 0.2:
                flags.add(path, "framing-drift", r["t"], "review", f"framing moved (face centre off by {dx:.2f}/{dy:.2f}, size by {dw:.0%}): camera bumped or Sid shifted; jump cuts here will show it"); break
        lum = [r["face_luma"] for r in F if "face_luma" in r]
        if lum:
            m = float(np.median(lum))
            if m < 70: flags.add(path, "exposure", 0, "block", f"face is dark (median luma {m:.0f}/255): add light; lifting it in the grade adds noise")
            if m > 200: flags.add(path, "exposure", 0, "block", f"face is very bright (median luma {m:.0f}/255): lower exposure; clipped skin cannot be recovered")
            cl = [r for r in F if r.get("face_clip", 0) > 0.05]
            if len(cl) > len(F) * 0.2: flags.add(path, "skin-clipping", cl[0]["t"], "review", f"highlights clipped on the face in {len(cl)} of {len(F)} frames")
        sh = [r["sharp"] for r in F if "sharp" in r]
        if len(sh) > 4:
            med = float(np.median(sh)); soft = [r for r in F if r.get("sharp", med) < med * 0.4]
            if soft: flags.add(path, "focus", soft[0]["t"], "review", f"face much softer than the rest of the take in {len(soft)} frame(s) (first here): focus hunting or motion")
    bl = [r["blown"] for r in rows]
    if bl and np.median(bl) > 0.15: flags.add(path, "blown-background", 0, "review", f"{np.median(bl):.0%} of the frame is pure white (windows or background blown out): lower exposure or close the blinds")
    rb = [r["rb"] for r in rows]
    if len(rb) > 4 and (max(rb) - min(rb)) / np.median(rb) > 0.15:
        t = rows[int(np.argmax(np.abs(np.array(rb) - np.median(rb))))]["t"]
        flags.add(path, "white-balance", t, "review", f"colour balance shifts {(max(rb) - min(rb)) / np.median(rb):.0%} across the take (auto white balance or daylight change): set it manually")
    return dict(frames=len(rows), with_face=len(F))


def offset(ref: np.ndarray, other: np.ndarray, max_s: float = 30.0) -> tuple[float, float]:
    """Offset (s) to add to a time in `other` to get the same moment in `ref`, from 100 Hz envelopes; plus a confidence."""
    def env(x):
        h = SR // 100; n = len(x) // h; e = np.sqrt((x[: n * h].reshape(n, h) ** 2).mean(1)); e = np.log(e + 1e-4); return (e - e.mean()) / (e.std() + 1e-9)
    a, b = env(ref), env(other); L = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    c = np.fft.irfft(np.fft.rfft(a, L) * np.conj(np.fft.rfft(b, L)), L); m = int(max_s * 100)
    cand = np.concatenate([c[: m + 1], c[-m:]]); lags = np.concatenate([np.arange(m + 1), np.arange(-m, 0)])
    k = int(np.argmax(cand)); conf = float(cand[k] / (np.sort(cand)[-20] + 1e-9))
    return float(lags[k] / 100), conf


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+"); ap.add_argument("--out", required=True); ap.add_argument("--every", type=float, default=20.0); ap.add_argument("--mic")
    a = ap.parse_args()
    sys.path.insert(0, str(HERE))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True); flags = Flags(); res = {}
    files = list(dict.fromkeys(a.files + ([a.mic] if a.mic else [])))
    for f in files:
        info = probe(f); r = res[f] = dict(info=info)
        if not info["audio_streams"] and not info["video"]: flags.add(f, "format", 0, "block", "no audio or video stream: not a media file or not finalised"); continue
        if info["video"]:
            if info["fps"] and abs(info["fps"] - 29.97) > 0.01: flags.add(f, "fps", 0, "review", f"{info['fps']} fps (timeline is 29.97): re-encode with setpts before Resolve or it drops frames")
            r["picture"] = check_picture(f, info, a.every, flags, out / "sheets")
        if info["audio_streams"] and (f == a.mic or not a.mic): r["audio"] = check_audio(f, flags)
    fr = {round(v["info"]["fps"], 2) for v in res.values() if v["info"].get("fps")}
    if len(fr) > 1: flags.add(files[0], "fps-mix", 0, "review", f"frame rates differ between files: {sorted(fr)}")
    if a.mic:
        ref = load_audio(a.mic, 600)
        for f in files:
            if f == a.mic or not res[f]["info"]["audio_streams"]: continue
            off, conf = offset(ref, load_audio(f, 600)); res[f]["offset_to_mic_s"] = round(off, 3); res[f]["offset_confidence"] = round(conf, 2)
            if conf < 1.3: flags.add(f, "sync", 0, "review", f"offset against the mic is unsure (best {off:+.2f} s, confidence {conf:.2f}): clap at the start of each take")
    json.dump(dict(files=res, flags=flags.items), open(out / "recording-check.json", "w"), indent=1, default=str)
    order = {"block": 0, "review": 1}; F = sorted(flags.items, key=lambda f: (order[f["severity"]], f["file"], f["t"]))
    blocks = sum(f["severity"] == "block" for f in F)
    md = ["---", "type: report", f"description: Recording check of {len(files)} file(s): {blocks} block, {len(F) - blocks} review.", "---", "", "# Recording check", "",
          "Block = fix before editing (re-record or relight). Review = look or listen, then note why it is fine.", "",
          "| File | Duration | Size | fps | Voice level | Noise floor | Offset to mic |", "|---|---|---|---|---|---|---|"]
    for f, r in res.items():
        i = r["info"]; au = r.get("audio", {})
        md.append(f"| {Path(f).name} | {fmt(i['duration_s'])} | {i['width'] or '-'}x{i['height'] or '-'} | {i['fps'] or '-'} | {au.get('speech_dbfs', '-')} | {au.get('floor_dbfs', '-')} | {r.get('offset_to_mic_s', '-')} |")
    md += ["", "| File | At | Check | Severity | What |", "|---|---|---|---|---|"] + [f"| {f['file']} | {f['at']} | {f['check']} | {f['severity']} | {f['what']} |" for f in F]
    if not F: md.append("| - | - | - | - | nothing flagged |")
    md += ["", "Contact sheets: `sheets/` (one per video, frames left to right in time order)."]
    (out / "report.md").write_text("\n".join(md) + "\n")
    print(json.dumps(dict(block=blocks, review=len(F) - blocks, report=str(out / "report.md"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
