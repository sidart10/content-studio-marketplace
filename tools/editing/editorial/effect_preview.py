#!/usr/bin/env python3
"""Preview one talking-head effect on an 8 s slice of the test take: build, check, render, contact sheet.

    effect_preview.py <kind> [--effect '{"text": "..."}'] [--start 0] [--dur 8] [--at 1.0] [--out-at 7.0]
                      [--test <talking-head-test dir>] [--no-render]

The effect is the kind's EXAMPLE from its th_effects module, with --effect fields merged over it. The slice comes
from the 2026-10-18 test take (Sid's memory-video close, with its cut-out, head track and word timings), so the
effect is judged over real footage, real captions and a real head. Use --start 19 for a lean-in window where the
head fills the top (no headroom), --start 0 for a normal one.

Writes <test>/previews/<kind>/: scenes.json, build/, <kind>.mp4, sheet.jpg (entrance, settle, middle, exit) and
check.log. The render waits for tools/motion/render_lock.py, so parallel sessions never render at once.
Exit codes: 0 ok, 1 the check failed (nothing rendered), 2 bad input.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout


import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

def _root() -> Path:
    return engine_root()


def _test_dir() -> Path:
    return resolve_layout().banks_dir / "research/talking-head-test"


def __getattr__(name: str):
    if name == "ROOT":
        return _root()
    if name == "TEST":
        return _test_dir()
    raise AttributeError(name)


HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(engine_root() / "studio-plugin/lib")]
import tools.editing.editorial.th_effects as th_effects  # noqa: E402
from tools.motion.render_lock import render_lock  # noqa: E402

HF = "hyperframes@0.8.124"


def sh(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def slice_media(test, build, start, dur):
    assets = build / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    take, cut = assets / "take.mp4", assets / "take-cutout.webm"
    key = assets / ".slice"
    # the clean copies (check_take.py --fix: stray end frames replaced, cut-out synced) when they exist
    src_take = test / "src/talk.clean.mp4" if (test / "src/talk.clean.mp4").exists() else test / "src/talk.mp4"
    # the solid cut-out (clean_matte.py --head: no face holes) first, then the synced copy, then the raw one
    src_cut = next(p for p in (test / "src/talk-cutout.solid.webm", test / "src/talk-cutout.clean.webm", test / "src/talk-cutout.webm")
                   if p.exists())
    stamp = f"{start}:{dur}:{src_take.name}:{src_cut.name}"
    if not (take.exists() and cut.exists() and key.exists() and key.read_text() == stamp):
        sh(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(start), "-i", str(src_take), "-t", str(dur),
            "-an", "-c:v", "libx264", "-crf", "16", "-g", "30", "-keyint_min", "30", "-pix_fmt", "yuv420p", str(take)])
        # decode with libvpx so the alpha plane survives, re-encode with alpha
        sh(["ffmpeg", "-y", "-loglevel", "error", "-c:v", "libvpx-vp9", "-ss", str(start), "-i", str(src_cut),
            "-t", str(dur), "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "18", "-auto-alt-ref", "0", str(cut)])
        key.write_text(stamp)
    wide, wkey = test / "src/talk-wide.mp4", assets / ".slice-wide"  # the landscape source a 9:16 take was cropped from (stage-split's card)
    if wide.exists() and not ((assets / "take-wide.mp4").exists() and wkey.exists() and wkey.read_text() == stamp):
        sh(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(start), "-i", str(wide), "-t", str(dur),
            "-an", "-c:v", "libx264", "-crf", "16", "-g", "30", "-keyint_min", "30", "-pix_fmt", "yuv420p", str(assets / "take-wide.mp4")])
        wkey.write_text(stamp)
    head = json.loads((test / "src/head.json").read_text())
    frames = [{**f, "t": round(f["t"] - start, 2)} for f in head["frames"] if start <= f["t"] < start + dur]
    (build.parent / "head.json").write_text(json.dumps({**head, "frames": frames}))
    words = [w for ln in json.loads((test / "timing.json").read_text())["lines"] for w in ln["words"]]  # every narration line, not just the first
    words = [{"w": w["w"], "t_s": round(w["t_s"] - start, 3)} for w in words if start <= w["t_s"] < start + dur - 0.2]
    (build.parent / "timing.json").write_text(json.dumps({"total_s": dur, "lines": [{"start_s": 0, "dur_s": dur, "end_s": dur, "words": words}]}))
    caps, cur = [], []
    for w in words:  # phrases of up to 8 words, the builder chunks them small
        cur.append(w)
        if len(cur) == 8 or w["w"].endswith((".", "?", ",")):
            caps.append([cur[0]["t_s"], " ".join(x["w"] for x in cur)]); cur = []
    if cur:
        caps.append([cur[0]["t_s"], " ".join(x["w"] for x in cur)])
    return head["summary"], caps + [[round(dur - 0.05, 2), ""]]


def crown_cutout(build, wide):
    """stage-split's crown matte, made on the landscape slice: remove-background, clean_matte.py (specks), then
    crown_matte.py (the bright room the matte kept beside dark hair). About 40 s for an 8 s slice."""
    src, dst = build / wide["src"], build / wide["cut"]
    raw, clean = dst.with_suffix(".raw.webm"), dst.with_suffix(".clean.webm")
    sh(["npx", "--yes", HF, "remove-background", str(src), "-o", str(raw), "--quality", "best"])
    sh([sys.executable, str(HERE / "clean_matte.py"), str(raw), "--out", str(clean)])
    sh([sys.executable, str(HERE / "crown_matte.py"), str(src), str(clean), "--out", str(dst), "--head", str(build.parent / "head.json"),
        "--x0", str(wide.get("x0", 0)), "--crop-scale", str(wide.get("crop_scale", 1)), "--offset", str(wide.get("offset", 0)),
        "--bright", "120", "--dark", "75"])
    raw.unlink(missing_ok=True)
    clean.unlink(missing_ok=True)


def add_voice(test, mp4, start, dur):
    """Put the take's own voice under a preview (Sid 2026-10-20: "I'm not hearing anything"). The slice is cut with
    -an and the render has no audio, so the voice comes back from src/talk.wav (the twin's narration) or the take."""
    src = test / "src/talk.wav" if (test / "src/talk.wav").exists() else test / "src/talk.mp4"
    tmp = mp4.with_suffix(".voice.mp4")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-ss", str(start), "-t", str(dur), "-i", str(src),
                        "-map", "0:v", "-map", "1:a?", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(tmp)])
    if r.returncode == 0 and tmp.exists():
        tmp.replace(mp4)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind")
    ap.add_argument("--effect", default="{}", help="JSON fields merged over the kind's EXAMPLE")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--dur", type=float, default=8.0)
    ap.add_argument("--at", type=float, default=1.0)
    ap.add_argument("--out-at", type=float)
    ap.add_argument("--test", type=Path, default=None)
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--voice2", choices=("sans", "serif"), default="serif", help="the second type voice (theme.voice2)")
    ap.add_argument("--with", dest="extra", default="[]", help="JSON list of other effects in the same slice (e.g. a list panel beside a card)")
    ap.add_argument("--name", help="preview folder name (default: the kind), to keep variants side by side")
    a = ap.parse_args()
    if a.kind not in th_effects.REGISTRY:
        print(f"unknown kind {a.kind!r}; registered: {', '.join(th_effects.kinds())}")
        sys.exit(2)
    ex = {**th_effects.examples().get(a.kind, {"kind": a.kind}), **json.loads(a.effect), "kind": a.kind, "at": a.at}
    if a.out_at is not None:
        ex["out"] = a.out_at
    test_dir = a.test or _test_dir()
    out = test_dir / "previews" / (a.name or a.kind)
    build = out / "build"
    summary, caps = slice_media(test_dir, build, a.start, a.dur)
    wide = ex.get("wide") or {}
    if wide.get("cut") and not (build / wide["cut"]).exists():
        crown_cutout(build, wide)
    scenes = {"total_s": a.dur, "theme": {"accent": "#5B8CFF", "voice2": a.voice2}, "caption_style": "small", "caption_words": "timing.json",
              "captions": caps,
              "scenes": [{"id": "preview", "job": "presenter", "form": "talking-head", "start": 0, "end": a.dur,
                          "video": {"src": "assets/take.mp4", "dur": a.dur}, "cutout": {"src": "assets/take-cutout.webm"},
                          "head": {k: summary[k] for k in ("head_top", "chin", "center_x")} | {"top": summary["head_top"]},
                          "head_track": "head.json", "effects": sorted([ex, *json.loads(a.extra)], key=lambda x: float(x["at"]))}]}
    (out / "scenes.json").write_text(json.dumps(scenes, indent=1))
    r = subprocess.run([sys.executable, str(HERE / "build_composition.py"), str(out / "scenes.json"), "--out", str(build), "--check"],
                       capture_output=True, text=True)
    (out / "check.log").write_text(r.stdout + r.stderr)
    if r.returncode or "Check passed" not in r.stdout + r.stderr:
        print(f"check FAILED for {a.kind}; see {out / 'check.log'}")
        print("\n".join([l for l in (r.stdout + r.stderr).splitlines() if "✗" in l or "problems" in l or l.startswith("  ")][:20]))
        sys.exit(1)
    print(f"check passed: {out / 'check.log'}")
    if a.no_render:
        return
    mp4 = out / f"{a.name or a.kind}.mp4"
    with render_lock(who=f"effect_preview {a.kind}"):
        rr = subprocess.run(["npx", "--yes", HF, "render", "-o", str(mp4.resolve())], cwd=build, capture_output=True, text=True)
    if rr.returncode or not mp4.exists():
        print(rr.stdout[-1500:] + rr.stderr[-1500:])
        sys.exit(1)
    add_voice(a.test, mp4, a.start, a.dur)
    end = float(ex.get("out", a.dur))
    times = [a.at + 0.1, a.at + 0.45, (a.at + end) / 2, max(a.at + 0.5, end - 0.25)]
    tiles = []
    for k, tt in enumerate(times):
        f = out / f".sheet{k}.jpg"
        sh(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{tt:.2f}", "-i", str(mp4), "-frames:v", "1", "-vf", "scale=360:-2", "-update", "1", str(f)])
        tiles.append(f)
    sh(["ffmpeg", "-y", "-loglevel", "error", *sum([["-i", str(f)] for f in tiles], []), "-filter_complex",
        f"{''.join(f'[{k}]' for k in range(len(tiles)))}hstack={len(tiles)}", "-update", "1", str(out / "sheet.jpg")])
    for f in tiles:
        f.unlink(missing_ok=True)
    print(json.dumps({"kind": a.kind, "render": str(mp4), "sheet": str(out / "sheet.jpg"), "sheet_times": [round(x, 2) for x in times]}))


if __name__ == "__main__":
    main()
