#!/usr/bin/env python3
"""Cut Shorts straight out of a finished 9:16 master (a long vertical explainer whose captions are already burned in).

    python3 cut_vertical_master.py --slate publish/derivatives/shorts/slate.json [--only s3-slug] [--self-test]

First used on the OpenAI–Hugging Face Reel (2026-10-15): the master was already vertical with captions, so the
assemble_vertical.py route (face crops, 9:16 page re-layouts, new captions) was not needed. Each Short is a span of
the master, cut in the pause between sentences, followed by the sketch end card.

Slate (run from the project root; paths relative to it):
  master          clean 9:16 master (no music)
  captions_json   the master's captions JSON: "words" [{start, end, word}] and the burned-in "cues" [{start, end}],
                  both on the master clock (cuts stay inside the Short's own cues)
  outros          {"youtube": end-card clip, "social": end-card clip}  (1080x1920, 30 fps, with voice)
  music           optional {"bed": wav, "under": 20, "duck": 5, "loop_from": 30, "xfade": 4}
  out_dir         default publish/derivatives/shorts
  shorts          [{"slug", "title", "cut": [a, b], "hold_from"?, "loop"?}]  a = first word's start, b = last word's end
                  (whole sentences); hold_from = master time the next page appears, if before the last word ends;
                  tail_page {"src", "t0"} = that page's picture render and the master time of its frame 0, to play
                  it on (with the burned-in caption kept) instead of freezing; loop = a loop Short (the
                  loop-shorts experiment, Sid 2026-10-22): no end card or outro, the music bed holds its level to the
                  end, and the full-video pointer goes on screen before the last sentence (slate "pointer_png", a
                  1080x1920 transparent PNG) and in the caption

Writes per Short, under <out_dir>/<slug>/:
  <slug>--social.mp4   clean + social end card     (Instagram, TikTok: music added in-app)
  <slug>--youtube.mp4  music bed + YouTube end card (YouTube Shorts)
  <slug>--x.mp4        music bed + social end card  (X, LinkedIn)
  <slug>--<variant>.srt  closed captions on the Short's clock (master cues + slate "outro_cues" per end card)
  cut.json             the cut points, frame counts, loudness and input hashes
Words are never changed: cuts land only in the pause before the first word and after the last.
A loop Short's outputs are the body alone; check its join with lib/motion/seam.py (verify_short_render.py --loop).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root

import numpy as np

SR = 48000
FPS = 30
def _music_script() -> Path:
    return engine_root() / "tools/audio/music/add_music_bed.py"


def __getattr__(name: str):
    if name == "MUSIC":
        return _music_script()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def pcm(path: Path, ss: float, t: float) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{max(ss, 0):.3f}", "-t", f"{t:.3f}", "-i", str(path), "-vn", "-ac", "1",
           "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.check_output(cmd), np.float32)


def quietest(path: Path, lo: float, hi: float) -> float:
    """Frame-grid time in [lo, hi] whose surrounding 1-frame window has the least energy."""
    lo, hi = max(lo, 0.0), max(hi, lo + 1 / FPS)
    x = pcm(path, lo, hi - lo + 0.05)
    win = SR // FPS
    best, best_t = None, None
    f0, f1 = int(np.ceil(lo * FPS)), int(np.floor(hi * FPS))
    for f in range(f0, f1 + 1):
        i = int((f / FPS - lo) * SR)
        seg = x[max(i - win // 2, 0): i + win // 2]
        if len(seg) == 0:
            continue
        e = float(np.sqrt(np.mean(seg ** 2)))
        if best is None or e < best - 1e-6:
            best, best_t = e, f / FPS
    return best_t if best_t is not None else round(lo * FPS) / FPS


def cut_points(words: list, a: float, b: float, master: Path, duration: float, cues: list | None = None) -> tuple[float, float]:
    first = min(words, key=lambda w: abs(w["start"] - a))
    last = [w for w in words if w["start"] < b - 0.02][-1]   # the last word that starts before b
    i, j = words.index(first), words.index(last)
    prev_end = words[i - 1]["end"] if i > 0 else 0.0
    next_start = words[j + 1]["start"] if j + 1 < len(words) else duration
    # The pause before the first word, at most 0.4 s back; after the last word, at most 0.6 s on.
    s = 0.0 if i == 0 else quietest(master, max(prev_end, first["start"] - 0.4), first["start"] - 1 / FPS)
    e = duration if j + 1 == len(words) else quietest(master, last["end"] + 1 / FPS, min(next_start, last["end"] + 0.6))
    # Burned-in captions can switch before the voice does (2026-10-15: the first frame of a Short showed the previous
    # sentence's caption). Keep the cut inside the Short's own cues: start on or after the first cue, end by the next.
    if cues:
        c0 = max((c["start"] for c in cues if c["start"] <= first["start"] + 1e-6), default=0.0)
        c1 = min((c["start"] for c in cues if c["start"] > last["start"] + 1e-6), default=duration)
        s = max(s, np.ceil(c0 * FPS - 1e-6) / FPS)
        e = min(e, np.floor(c1 * FPS + 1e-6) / FPS)
    return float(s), float(e)


def loudness(path: Path) -> dict:
    err = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return {"lufs": float(re.findall(r"I:\s+(-?[\d.]+) LUFS", err)[-1]),
            "true_peak_db": float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", err)[-1])}


def frames(path: Path) -> int:
    out = subprocess.check_output(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                                   "stream=nb_read_frames", "-of", "csv=p=0", str(path)], text=True)
    return int(out.strip().split(",")[0])


def build(master: Path, s: float, e: float, outro: Path | None, out: Path, hold_from: float | None = None,
          tail: dict | None = None, pointer: dict | None = None) -> None:
    """Body (frame-exact, 10 ms audio edges) + end card, then -14 LUFS / -1.5 dBTP in a second pass.
    outro None: a loop Short, the body alone (its last frame plays straight into its first).
    pointer: {"png": transparent 1080x1920 PNG, "from_s", "until_s"} on the Short's clock, laid over the body.
    hold_from: master time where the next section's page appears before the Short's last words end; the picture
    freezes on the frame before it until the body ends, so the Short never shows the next section.
    tail: {"src": page picture render, "t0": master time of its frame 0, "box": [x0, y0, x1, y1] caption box} plays the
    page on from hold_from instead of freezing (so a label still being written finishes), with the master's burned-in
    caption box from the frame before hold_from laid over it."""
    n = round((e - s) * FPS)
    keep = n if hold_from is None else max(1, min(n, round(hold_from * FPS) - round(s * FPS)))
    with tempfile.TemporaryDirectory() as td:
        joined = Path(td) / "joined.mp4"
        f0 = round(s * FPS)
        ins = [str(master)] + ([str(outro)] if outro else [])
        ti = len(ins)  # input index of the tail page, when there is one
        if tail and keep < n:
            ins.append(str(tail["src"]))
        pi = len(ins)  # input index of the pointer PNG
        if pointer:
            ins.append(str(pointer["png"]))
        if tail and keep < n:
            x0, y0, x1, y1 = tail["box"]
            pf = round((hold_from - tail["t0"]) * FPS)
            video = (f"[0:v]fps={FPS},split=2[m1][m2];"
                     f"[m1]trim=start_frame={f0}:end_frame={f0 + keep},setpts=PTS-STARTPTS[body];"
                     f"[m2]trim=start_frame={f0 + keep - 1}:end_frame={f0 + keep},setpts=PTS-STARTPTS,crop={x1 - x0}:{y1 - y0}:{x0}:{y0},"
                     f"loop=loop={n - keep}:size=1,setpts=N/{FPS}/TB[cap];"
                     f"[{ti}:v]fps={FPS},trim=start_frame={pf},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop={n - keep},"
                     f"trim=end_frame={n - keep}[pg];[pg][cap]overlay={x0}:{y0},trim=end_frame={n - keep}[tl];"
                     f"[body][tl]concat=n=2:v=1:a=0,format=yuv420p,setsar=1[bv];")
        else:
            video = (f"[0:v]trim=start_frame={f0}:end_frame={f0 + keep},setpts=PTS-STARTPTS,fps={FPS},"
                     f"tpad=stop_mode=clone:stop={n - keep},trim=end_frame={n},format=yuv420p,setsar=1[bv];")
        if pointer:
            video = video.replace("[bv];", "[bv0];") + (
                f"[{pi}:v]format=rgba[ptr];[bv0][ptr]overlay=0:0:format=auto:"
                f"enable='between(t,{pointer['from_s']:.3f},{pointer['until_s']:.3f})',format=yuv420p[bv];")
        fc = (video +
              f"[0:a]atrim={s:.6f}:{s + n / FPS:.6f},asetpts=PTS-STARTPTS,aresample={SR},afade=t=in:d=0.01,"
              f"afade=t=out:st={n / FPS - 0.01:.4f}:d=0.01,aformat=channel_layouts=stereo[ba]")
        if outro:
            fc += (f";[1:v]fps={FPS},format=yuv420p,setsar=1[ov];[1:a]aresample={SR},aformat=channel_layouts=stereo[oa];"
                   f"[bv][ba][ov][oa]concat=n=2:v=1:a=1[v][a]")
            maps = ["-map", "[v]", "-map", "[a]"]
        else:
            maps = ["-map", "[bv]", "-map", "[ba]"]
        inputs = [x for i_ in ins for x in ("-i", i_)]
        subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fc,
                        *maps, "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
                        "-c:a", "pcm_s16le", str(joined.with_suffix(".mov"))], check=True)
        src = joined.with_suffix(".mov")
        m = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", str(src), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
            capture_output=True, text=True).stderr, re.S).group(0))
        ln = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
              f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,aresample={SR}")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c:v", "copy", "-af", ln, "-c:a", "aac", "-b:a", "192k",
                        "-movflags", "+faststart", str(out)], check=True)


def add_music(video: Path, music: dict, root: Path, out: Path, loop: bool = False) -> None:
    subprocess.run([sys.executable, str(_music_script()), "--video", str(video), "--music", str(root / music["bed"]), "--voice", str(video),
                    "--under", str(music.get("under", 20)), "--duck", str(music.get("duck", 5)),
                    "--loop-from", str(music.get("loop_from", 30)), "--xfade", str(music.get("xfade", 4)), "--out", str(out),
                    *(["--loop"] if loop else [])],
                   check=True)


def last_sentence_start(words: list, s: float, e: float) -> float:
    """Master time of the first word of the Short's last sentence (after the last . ! ? before the final word)."""
    inside = [w for w in words if w["start"] >= s - 1e-6 and w["end"] <= e + 1e-6]
    start = inside[0]["start"] if inside else s
    for a, b in zip(inside, inside[1:]):
        if re.search(r"[.!?][\"')\]]*$", a["word"].strip()):
            start = b["start"]
    return start


def ts(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def write_srt(cues: list, s: float, e: float, outro: list, out: Path) -> None:
    """The master's caption cues inside [s, e] on the Short's clock, then the end card's spoken lines (outro cues are
    [start, end, text] relative to the end card's first frame). For YouTube's closed captions; the picture already has them burned in."""
    rows = [(max(c["start"], s) - s, min(c["end"], e) - s, c["text"]) for c in cues if c["end"] > s + 0.05 and c["start"] < e - 0.05]
    rows += [(e - s + a, e - s + b, t) for a, b, t in outro]
    out.write_text("\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(rows, 1)), encoding="utf-8")


def run(slate_path: Path, only: str | None, srt_only: bool = False) -> list[dict]:
    root = Path.cwd()
    slate = json.loads(slate_path.read_text())
    master = root / slate["master"]
    caps = json.loads((root / slate["captions_json"]).read_text())
    words, cues = caps["words"], caps.get("cues")
    duration = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                              str(master)], text=True).split()[0])
    outros = {k: root / v for k, v in slate["outros"].items()}
    out_dir = root / slate.get("out_dir", "publish/derivatives/shorts")
    receipts = []
    for sh in slate["shorts"]:
        if only and sh["slug"] != only:
            continue
        d = out_dir / sh["slug"]
        d.mkdir(parents=True, exist_ok=True)
        s, e = cut_points(words, *sh["cut"], master, duration, cues)
        n = round((e - s) * FPS)
        loop = bool(sh.get("loop"))
        for var, card in (("social", "social"), ("youtube", "youtube"), ("x", "social")):
            outro_cues = [] if loop else slate.get("outro_cues", {}).get(card, [])
            write_srt(cues or [], s, s + n / FPS, outro_cues, d / f"{sh['slug']}--{var}.srt")
        if srt_only:
            continue
        rec = {"slug": sh["slug"], "title": sh.get("title"), "master": slate["master"], "master_sha256": sha(master),
               "requested": sh["cut"], "cut": [round(s, 4), round(e, 4)], "body_frames": round((e - s) * FPS),
               "body_seconds": round(round((e - s) * FPS) / FPS, 3), "outputs": {}}
        social = d / f"{sh['slug']}--social.mp4"
        pointer = None
        if loop:
            rec["loop"] = {"experiment": "loop-shorts", "end_card": None}
            if slate.get("pointer_png"):
                until = last_sentence_start(words, s, e) - s
                pointer = {"png": root / slate["pointer_png"], "from_s": max(0.0, until - 2.0), "until_s": until}
                rec["loop"]["pointer"] = {"png": slate["pointer_png"], "from_s": round(pointer["from_s"], 3),
                                          "until_s": round(until, 3)}
            else:
                rec["loop"]["warning"] = "no pointer_png in the slate: the full-video pointer is in the caption only"
        hold = sh.get("hold_from")
        tail = None
        if hold is not None:
            rec["hold_from"] = hold
            if sh.get("tail_page"):
                cue = max((c for c in cues or [] if c["start"] <= hold - 1 / FPS), key=lambda c: c["start"])
                tail = {"src": root / sh["tail_page"]["src"], "t0": sh["tail_page"]["t0"], "box": cue["box"]}
                rec["tail_page"] = {**sh["tail_page"], "caption_box": cue["box"], "sha256": sha(tail["src"])}
        build(master, s, e, None if loop else outros["social"], social, hold, tail, pointer)
        rec["outputs"]["social"] = {"path": str(social.relative_to(root)), "platforms": ["instagram", "tiktok"], "music": False}
        if slate.get("music"):
            with tempfile.TemporaryDirectory() as td:
                yt_clean = Path(td) / "yt.mp4"
                build(master, s, e, None if loop else outros["youtube"], yt_clean, hold, tail, pointer)
                yt = d / f"{sh['slug']}--youtube.mp4"
                add_music(yt_clean, slate["music"], root, yt, loop)
            x = d / f"{sh['slug']}--x.mp4"
            add_music(social, slate["music"], root, x, loop)
            rec["outputs"]["youtube"] = {"path": str(yt.relative_to(root)), "platforms": ["youtube"], "music": True}
            rec["outputs"]["x"] = {"path": str(x.relative_to(root)), "platforms": ["x", "linkedin"], "music": True}
        for k, o in rec["outputs"].items():
            p = root / o["path"]
            o.update(loudness(p), frames=frames(p), sha256=sha(p))
        if not loop:
            rec["outros"] = {k: {"path": slate["outros"][k], "sha256": sha(v)} for k, v in outros.items()}
        (d / "cut.json").write_text(json.dumps(rec, indent=1) + "\n")
        receipts.append(rec)
        print(json.dumps({"slug": sh["slug"], "cut": rec["cut"], "body_s": rec["body_seconds"],
                          **{k: v["lufs"] for k, v in rec["outputs"].items()}}))
    return receipts


def self_test() -> None:
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        # 4 s master: tone 0-1.2 s, silence 1.2-1.8 s, tone 1.8-4 s; a 1 s outro.
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=1080x1920:r=30:d=4", "-f", "lavfi", "-i",
                        "sine=f=440:d=4:sample_rate=48000", "-af", "volume='if(between(t,1.2,1.8),0,1)':eval=frame",
                        "-shortest", "-c:v", "libx264", "-c:a", "aac", str(t / "m.mp4")], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:r=30:d=1", "-f", "lavfi", "-i",
                        "sine=f=220:d=1:sample_rate=48000", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(t / "o.mp4")], check=True)
        words = [{"start": 0.1, "end": 1.2, "word": "one."}, {"start": 1.8, "end": 3.9, "word": "two."}]
        s, e = cut_points(words, 1.8, 3.9, t / "m.mp4", 4.0)
        assert 1.4 <= s <= 1.8 and abs(s * FPS - round(s * FPS)) < 1e-6, s
        build(t / "m.mp4", s, e, t / "o.mp4", t / "out.mp4")
        assert frames(t / "out.mp4") == round((e - s) * FPS) + 30, frames(t / "out.mp4")
        assert abs(loudness(t / "out.mp4")["lufs"] + 14) < 1.0
        build(t / "m.mp4", s, e, t / "o.mp4", t / "held.mp4", hold_from=3.0)
        assert frames(t / "held.mp4") == round((e - s) * FPS) + 30
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=1080x1920:r=30:d=4", "-c:v", "libx264",
                        str(t / "pg.mp4")], check=True)
        build(t / "m.mp4", s, e, t / "o.mp4", t / "tail.mp4", hold_from=3.0, tail={"src": t / "pg.mp4", "t0": 0.0,
                                                                                  "box": [300, 1400, 780, 1580]})
        assert frames(t / "tail.mp4") == round((e - s) * FPS) + 30
        # a loop Short: the body alone, with the pointer laid over it before the last sentence
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black@0.0:s=1080x1920,format=rgba",
                        "-vf", "drawbox=x=300:y=1500:w=480:h=60:color=blue@1:t=fill", "-frames:v", "1", str(t / "ptr.png")],
                       check=True)
        build(t / "m.mp4", s, e, None, t / "loop.mp4", pointer={"png": t / "ptr.png", "from_s": 0.5, "until_s": 1.5})
        assert frames(t / "loop.mp4") == round((e - s) * FPS), frames(t / "loop.mp4")
        assert abs(last_sentence_start([{"start": 0, "end": .5, "word": "One"}, {"start": .6, "end": 1, "word": "two."},
                                        {"start": 1.2, "end": 1.6, "word": "Three"}, {"start": 1.7, "end": 2, "word": "four."}],
                                       0, 2) - 1.2) < 1e-9
    print("self-test ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slate")
    ap.add_argument("--only")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--srt-only", action="store_true", help="write the SRTs from the slate without re-rendering")
    a = ap.parse_args()
    if a.self_test:
        self_test()
    else:
        run(Path(a.slate), a.only, a.srt_only)
