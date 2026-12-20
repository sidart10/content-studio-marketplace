#!/usr/bin/env python3
"""QA gate for a sketchnote 9:16 page (kit sketchnote-9x16-v1). Run after build_short_page.py, before Sid sees it.

    check_short_page.py <page-dir> [--kind full|top-panel] [--static] [--json]
    check_short_page.py --self-test

Errors (exit 1):
  blank_frame0        frame 0 is blank paper (ink under 0.5 percent of the frame or content box under 10 percent)
  label_too_small     a CSS font-size or a kit fs/fsPx value under 64 px in index.html (mark a decorative glyph with
                      a `qa:decor` comment on the same line to exempt it)
  sfx_missing         sfx.json has no events; sfx_file_missing / sfx_event_invalid / sfx_too_loud (level_db above -9)
  sfx_pen_scratch     a pen-scratch or hissy sound (pen.wav, penclick.mp3, whoosh-short.mp3, reel-whir.wav): Sid wants
                      no sound on handwriting or strokes, only soft hits where something lands (soften_sfx.py drops them)
  cues_placeholder    cue times still come from the template, not whisper word times
  zone_caption_band   full page: content in y 1380-1580 on more than 25 percent of frames (over 1 percent of the band)
  zone_seam           top panel: content in y 860-960 the same way
  zone_top_band, zone_left_margin, zone_right_margin   content above y 220 or outside x 96-984 the same way
  render_missing      no renders/<id>-picture.mp4 (use --static to run only the source checks)
  render_size         picture is not 1080x1920 (full) or 1080x960 (top-panel)
  hidden_code         code after a // comment on the same line (edit-youtube-video/scripts/hidden_code_check.py)
  nondeterministic_seek  the same moments seeked in three orders give different frames (lib/motion/determinism.py);
                      skipped with --static
Warnings: brief or small zone breaches, right-rail content (x > 930, y 900-1580: keep text out), a light frame 0,
quiet SFX (below -14 dB), a missing or stale mix-report.json, a render length that differs from sfx.json.

Zone geometry comes from the kit's tools/zones.py, which mirrors plan-short-visuals/references/vertical-layouts.md.
Thresholds are calibrated so Sid's approved v4 voice-clone pages pass, except v4 b6, whose decorative 54 px "zzz"
predates the qa:decor marker. Needs numpy (workspace .venv) and ffmpeg.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# numpy lives in the workspace .venv; re-run there when the system python lacks it
try:
    import numpy  # noqa: F401
except ImportError:
    import os
    _venv = (engine_root() / ".venv/bin/python")
    if _venv.exists() and Path(sys.executable).resolve() != _venv.resolve():
        os.execv(str(_venv), [str(_venv), *sys.argv])

HERE = Path(__file__).resolve().parent
KIT = Path(__file__).resolve().parent / "assets/sketchnote-9x16-kit"
sys.path.insert(0, str(Path(__file__).resolve().parent / "assets/sketchnote-9x16-kit/tools"))
import zones  # noqa: E402

MIN_LABEL_PX = 64
FONT_RES = [re.compile(r"font-size\s*:\s*([\d.]+)px"), re.compile(r"\bfs(?:Px)?\s*:\s*([\d.]+)\b"),
            re.compile(r"\bfont\s*:\s*(?:\d+\s+)?([\d.]+)px")]
HIDDEN = engine_root() / "tools/editing/longform/hidden_code_check.py"
SIZES = {"full": (1080, 1920), "top-panel": (1080, 960)}
PEN_SFX = {"pen.wav", "penclick.mp3", "whoosh-short.mp3", "reel-whir.wav"}  # same set as check_page.py; retired to kit sfx/_retired/
SFX_LOUDEST, SFX_QUIETEST = -9, -14  # one rule for every sketchnote page: hits 9 to 14 dB under the narration peak


def seek_findings(page: Path, err, warn) -> None:
    """The seek-order determinism proof (lib/motion/determinism.py, since 2026-10-22): the same moments seeked
    forward, backward and interleaved must give the same frame. A nondeterministic page is an error; a page the probe
    cannot seek, or a load problem, is a warning here (this gate's own checks cover fonts and frame 0)."""
    _plugin = engine_root() / "studio-plugin"
    if _plugin.is_dir():
        sys.path.insert(0, str(_plugin))
    from tools.motion.runtime.determinism import seek_check
    det = seek_check(page)
    if not det["ran"]:
        warn("seek_not_run", f"seek-order determinism not checked: {det.get('why')}")
        return
    for f in det["flags"]:
        if f["check"] == "nondeterministic-seek":
            err("nondeterministic_seek", f"{f['detail']} (fix: {f['fix']})")
        else:
            warn(f["check"].replace("-", "_"), f"{f['detail']} (fix: {f['fix']})")


def check_page(page: Path, kind=None, static=False) -> dict:
    errors, warnings = [], []
    err = lambda code, msg: errors.append({"code": code, "message": msg})
    warn = lambda code, msg: warnings.append({"code": code, "message": msg})
    html_p = page / "index.html"
    if not html_p.exists():
        return {"page": str(page), "ok": False, "errors": [{"code": "page_missing", "message": f"no {html_p}"}], "warnings": []}
    html = html_p.read_text()
    if kind is None:
        m = re.search(r'data-height="(\d+)"', html)
        kind = "top-panel" if m and m.group(1) == "960" else "full"

    # Labels at least 64 px at 1080 wide
    for n, line in enumerate(html.splitlines(), 1):
        if "qa:decor" in line:
            continue
        for rx in FONT_RES:
            for v in rx.findall(line):
                px = float(v)
                if 1 <= px < MIN_LABEL_PX:
                    err("label_too_small", f"line {n}: {px:g} px is under {MIN_LABEL_PX} px (reads as grey noise on a phone): {line.strip()[:90]}")

    # Hidden code after a // comment
    if HIDDEN.exists():
        r = subprocess.run([sys.executable, str(HIDDEN), str(html_p)], capture_output=True, text=True)
        if r.returncode:
            err("hidden_code", (r.stdout or r.stderr).strip()[:300])

    # Cues and SFX
    dur = None
    try:
        cfg = json.loads((page / "sfx.json").read_text())
        dur = float(cfg.get("duration_s") or 0)
    except FileNotFoundError:
        cfg = None
        err("sfx_missing", "no sfx.json: every action needs a sound hit")
    if cfg is not None:
        evs = cfg.get("events") or []
        if not evs:
            err("sfx_missing", "sfx.json has no events: every action needs a sound hit")
        for i, ev in enumerate(evs):
            if not all(k in ev for k in ("sfx", "t", "level_db", "why")):
                err("sfx_event_invalid", f"event {i} needs sfx, t, level_db and why: {ev}")
                continue
            if ev["sfx"] in PEN_SFX:
                err("sfx_pen_scratch", f"event {i}: {ev['sfx']} (Sid: no sound on handwriting or strokes, only hits where something lands); run soften_sfx.py")
            sfx_name = ev["sfx"]
            sfx_p = Path(sfx_name)
            alt_sfx = (
                f"{sfx_p.stem}.wav" if sfx_p.suffix.lower() == ".mp3"
                else f"{sfx_p.stem}.mp3" if sfx_p.suffix.lower() == ".wav"
                else None
            )
            has_page_sfx = (page / "assets/sfx" / sfx_name).is_file() or (
                alt_sfx is not None and (page / "assets/sfx" / alt_sfx).is_file()
            )
            if not has_page_sfx:
                if (page.parent / "_kit/sfx" / sfx_name).is_file() or (
                    alt_sfx is not None and (page.parent / "_kit/sfx" / alt_sfx).is_file()
                ):
                    warn("sfx_shared_kit", f"event {i}: {sfx_name} comes from the shared ../_kit/sfx (pilot layout); new pages keep their own copy")
                else:
                    err("sfx_file_missing", f"event {i}: {sfx_name} is not in the page's assets/sfx")
            if float(ev["level_db"]) > SFX_LOUDEST:
                err("sfx_too_loud", f"event {i} ({ev['sfx']} at {ev['t']} s) is {ev['level_db']} dB; the rule is 9 to 14 dB under the narration")
            elif float(ev["level_db"]) < SFX_QUIETEST:
                warn("sfx_quiet", f"event {i} ({ev['sfx']}) at {ev['level_db']} dB may not be heard under the narration")
            if dur and not (0 <= float(ev["t"]) <= dur):
                err("sfx_event_invalid", f"event {i} at {ev['t']} s is outside the beat (0-{dur} s)")
        rep_p = page / "renders/mix-report.json"
        if rep_p.exists():
            rep = json.loads(rep_p.read_text())
            if len(rep.get("events") or []) != len(evs) or any(
                    (r.get("sfx"), r.get("t"), r.get("level_db")) != (e.get("sfx"), e.get("t"), e.get("level_db"))
                    for r, e in zip(rep.get("events") or [], evs)):
                warn("mix_report_stale", "mix-report.json does not match sfx.json; re-run build_short_page.py")
        else:
            warn("mix_report_missing", "no renders/mix-report.json; build with build_short_page.py so every hit is logged")
    try:
        cues = json.loads((page / "cues.json").read_text())["cues"]
        if any(c.get("source") == "placeholder" for c in cues):
            err("cues_placeholder", "cue times are template placeholders; time every object to whisper word times")
        if dur and any(not (0 <= float(c["t"]) <= dur) for c in cues):
            warn("cue_outside_beat", "a cue time falls outside the beat")
    except FileNotFoundError:
        err("cues_missing", "no cues.json")

    # Render-based checks
    scan = None
    pic = page / "renders" / f"{page.name}-picture.mp4"
    if static:
        warn("render_not_checked", "--static: frame 0 and safe zones not checked")
    elif not pic.exists():
        err("render_missing", f"no {pic.relative_to(page)}; render with build_short_page.py (or pass --static)")
    else:
        scan = zones.scan(pic)
        w, h = scan["size"]
        if (w, h) != SIZES[kind]:
            err("render_size", f"picture is {w}x{h}; a {kind} page is {SIZES[kind][0]}x{SIZES[kind][1]}")
        f0 = scan["first"]
        if f0["ink_share"] < 0.005 or f0["bbox_share"] < 0.10:
            err("blank_frame0", f"frame 0 is nearly blank paper (ink {f0['ink_share']:.1%}, content box {f0['bbox_share']:.0%}); put the hero on screen at 0 s")
        elif f0["ink_share"] < 0.02:
            warn("light_frame0", f"frame 0 has little ink ({f0['ink_share']:.1%}); is the hero object big enough?")
        for name, z in scan["zones"].items():
            if not z["frames_hit"]:
                continue
            detail = f"{z['frames_hit']}/{z['frames']} frames, worst {z['max_px']} px ({z['max_share']:.2%}), from {z['first_hit_s']} s"
            if name == "right_rail":
                warn("zone_right_rail", f"content at x>930, y 900-1580 ({detail}); no text there (platform buttons)")
            elif z["frames_over_limit"] > zones.PERSIST * z["frames"]:
                err(f"zone_{name}", f"content in the {name.replace('_', ' ')} ({detail})")
            else:
                warn(f"zone_{name}", f"brief or small content in the {name.replace('_', ' ')} ({detail})")
        if dur:
            pd = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(pic)]).decode())
            if abs(pd - dur) > 0.1:
                warn("render_length", f"picture is {pd:.2f} s, sfx.json says {dur:.2f} s")
    if not static:
        seek_findings(page, err, warn)
    return {"page": str(page), "kind": kind, "ok": not errors, "errors": errors, "warnings": warnings,
            "frame0": scan["first"] if scan else None}


def summary(rep):
    lines = [f"{'PASS' if rep['ok'] else 'FAIL'}  {rep['page']} ({rep.get('kind')})"]
    lines += [f"  ERROR {e['code']}: {e['message']}" for e in rep["errors"]]
    lines += [f"  warn  {w['code']}: {w['message']}" for w in rep["warnings"]]
    return "\n".join(lines)


# Self-test: each fixture folder has index.html, cues.json, sfx.json and fixture.json with an ffmpeg lavfi picture
# recipe and the codes it must (and must not) produce.
def self_test() -> int:
    fx = HERE / "fixtures/short-page"
    fails = 0
    with tempfile.TemporaryDirectory() as tmp:
        for d in sorted(p for p in fx.iterdir() if (p / "fixture.json").exists()):
            spec = json.loads((d / "fixture.json").read_text())
            page = Path(tmp) / d.name
            shutil.copytree(d, page, ignore=shutil.ignore_patterns("fixture.json"))
            shutil.copytree(KIT / "sfx", page / "assets/sfx")
            (page / "renders").mkdir()
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", spec["lavfi"], "-vf", spec["vf"], "-pix_fmt", "yuv420p",
                            "-c:v", "libx264", "-crf", "12", str(page / "renders" / f"{d.name}-picture.mp4")], check=True)
            rep = check_page(page)
            codes = {x["code"] for x in rep["errors"]} | {x["code"] for x in rep["warnings"]}
            probs = []
            if rep["ok"] != spec["ok"]:
                probs.append(f"ok={rep['ok']} expected {spec['ok']}")
            probs += [f"missing {c}" for c in spec["has"] if c not in codes]
            probs += [f"unexpected {c}" for c in spec["lacks"] if c in codes]
            fails += bool(probs)
            print(f"{'ok  ' if not probs else 'FAIL'} {d.name}: codes {sorted(codes)}")
            for p in probs:
                print("     " + p)
    n = len([p for p in fx.iterdir() if (p / "fixture.json").exists()])
    print(f"self-test: {n - fails}/{n} fixtures as expected")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page", nargs="*")
    ap.add_argument("--kind", choices=sorted(SIZES))
    ap.add_argument("--static", action="store_true", help="source checks only (before the first render)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.page:
        ap.error("page folder required (or --self-test)")
    bad = 0
    for p in a.page:
        rep = check_page(Path(p), a.kind, a.static)
        bad += not rep["ok"]
        print(json.dumps(rep, indent=1, default=float) if a.json else summary(rep))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
