#!/usr/bin/env python3
"""Render a sketchnote 9:16 page and mix its sound hits (kit sketchnote-9x16-v1).

    build_short_page.py <page-dir> [--no-render] [--stills 0,1.5,3] [--ref-dbfs -6] [--sfx-only]

Writes, in <page>/renders/:
  <id>-picture.mp4   picture only, Hyperframes 0.8.124, quality delivery (no audio)
  <id>-sfx.wav       the SFX bus only, 48 kHz; narration is added at assembly, never baked in here
  <id>.mp4           review copy: picture + SFX (no narration)
  <id>.png           last frame
  mix-report.json    every event with its file, level vs the narration peak, onset alignment and the windowed bus peak
and <page>/cues.js from cues.json (window.CUES = {id: seconds}).

sfx.json: {"narration": <file>, "duration_s": <s>, "events": [{"sfx", "t", "level_db", "why", ["trim"]}]}.
level_db is relative to the narration's peak; the kit rule is -9 to -14 dB, hits only where something lands, none on strokes. The narration
path may be absolute, relative to the page, or relative to the VID project's assets/audio. --ref-dbfs replaces the
narration peak when there is no narration yet (a template proof). Each event's file onset (first sample within 20 dB of
its peak) is aligned to its cue time so the hit lands on the frame. SFX files come from the page's own assets/sfx/.
The page's kit copy is never refreshed here (new_short_page.py --refresh-kit does that on Sid's say-so).
Needs numpy (workspace .venv), ffmpeg, npx.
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
from pathlib import Path

# numpy lives in the workspace .venv; re-run there when the system python lacks it
try:
    import numpy  # noqa: F401
except ImportError:
    import os
    _venv = (engine_root() / ".venv/bin/python")
    if _venv.exists() and Path(sys.executable).resolve() != _venv.resolve():
        os.execv(str(_venv), [str(_venv), *sys.argv])

import numpy as np

from tools.motion.runtime.gsap_resolver import resolve_gsap_script

SR = 48000
HYPERFRAMES = "hyperframes@0.8.124"
_GSAP_TAG_RE = re.compile(r'<script\s+src="(assets/(?:vendor/)?gsap[^"]*\.js)"\s*></script>')


def ensure_gsap(
    page: Path,
    *,
    allow_cdn: bool = False,
    search_roots: list[Path] | None = None,
) -> tuple[Path | None, str] | None:
    """Ensure a page's local GSAP script tag resolves before rendering."""
    index_path = page / "index.html"
    if not index_path.is_file():
        return None
    html = index_path.read_text(encoding="utf-8")
    match = _GSAP_TAG_RE.search(html)
    if not match:
        return None
    rel_src = match.group(1)
    existing = page / rel_src
    if existing.is_file():
        return existing.resolve(), "existing"
    roots = list(search_roots) if search_roots is not None else [page, page.parent, Path.cwd()]
    gsap_path, gsap_source = resolve_gsap_script(roots, allow_cdn=allow_cdn)
    if gsap_path is not None:
        target = page / "assets" / "gsap.min.js"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(gsap_path, target)
        if rel_src != "assets/gsap.min.js":
            updated = html[:match.start(1)] + "assets/gsap.min.js" + html[match.end(1):]
            index_path.write_text(updated, encoding="utf-8")
    else:
        updated = html[:match.start(1)] + gsap_source + html[match.end(1):]
        index_path.write_text(updated, encoding="utf-8")
    return gsap_path, gsap_source


def run(cmd, **kw):
    subprocess.run(cmd, check=True, **kw)


def load(path, trim=None):
    cmd = ["ffmpeg", "-v", "error", "-i", str(path)] + (["-t", str(trim)] if trim else []) + ["-f", "f32le", "-ac", "2", "-ar", str(SR), "-"]
    return np.frombuffer(subprocess.check_output(cmd), dtype=np.float32).reshape(-1, 2).copy()


def db(x):
    return 20 * np.log10(max(float(np.abs(x).max()), 1e-9)) if len(x) else -180.0


def onset(x):
    env = np.abs(x).max(axis=1)
    return int(np.argmax(env >= env.max() * 0.1))


def vid_root(page: Path):
    for p in [page, *page.parents]:
        if p.name.startswith("VID-"):
            return p
    return None


def narration_path(page: Path, name: str):
    if not name or name.startswith("REPLACE"):
        return None
    cands = [Path(name), page / name]
    v = vid_root(page)
    if v:
        cands.append(v / "assets/audio" / name)
    return next((c for c in cands if c.is_file()), None)


def _sfx_candidates(base: Path, name: str) -> list[Path]:
    cands = [base / name]
    p = Path(name)
    ext = p.suffix.lower()
    if ext == ".mp3":
        cands.append(base / f"{p.stem}.wav")
    elif ext == ".wav":
        cands.append(base / f"{p.stem}.mp3")
    return cands


def sfx_file(page: Path, name: str):
    kit_sfx = Path(__file__).resolve().parent / "assets/sketchnote-9x16-kit/sfx"
    for base in (page / "assets/sfx", kit_sfx):
        for c in _sfx_candidates(base, name):
            if c.is_file():
                return c
    sys.exit(f"no sfx file {name} in {page}/assets/sfx")


def mix(page: Path, cfg: dict, ref_dbfs):
    dur = float(cfg["duration_s"])
    narr = narration_path(page, cfg.get("narration", ""))
    if narr:
        ref = db(load(narr))
    elif ref_dbfs is not None:
        ref = float(ref_dbfs)
    else:
        sys.exit(f"narration {cfg.get('narration')!r} not found (absolute, page-relative or VID assets/audio); pass --ref-dbfs for a proof without narration")
    bus = np.zeros((int(round(dur * SR)), 2), np.float32)
    report = []
    for ev in cfg.get("events", []):
        src = sfx_file(page, ev["sfx"])
        x = load(src, ev.get("trim"))
        fade = min(len(x), int(0.08 * SR))
        if fade:
            x[-fade:] *= np.linspace(1, 0, fade)[:, None]
        x *= 10 ** ((ref + float(ev["level_db"]) - db(x)) / 20)
        start = int(round(float(ev["t"]) * SR)) - onset(x)
        a, b = max(0, start), min(len(bus), start + len(x))
        if b > a:
            bus[a:b] += x[a - start:b - start]
        report.append({**ev, "file": str(src.relative_to(page)) if page in src.parents else str(src),
                       "peak_vs_narration_db": round(db(x) - ref, 1), "file_start_s": round(start / SR, 3)})
    pk = float(np.abs(bus).max()) if len(bus) else 0.0
    if pk > 0.95:
        bus *= 0.95 / pk
    out = page / "renders" / f"{page.name}-sfx.wav"
    run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-i", "-", "-c:a", "pcm_s16le", str(out)],
        input=bus.astype(np.float32).tobytes())
    for r in report:
        i = int(float(r["t"]) * SR)
        w = bus[max(0, i - int(0.1 * SR)): i + int(0.4 * SR)]
        r["bus_peak_vs_narration_db"] = round(db(w) - ref, 1) if len(w) else None
    return out, ref, narr, report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page")
    ap.add_argument("--no-render", action="store_true", help="reuse the existing picture render")
    ap.add_argument("--sfx-only", action="store_true", help="only write cues.js and the SFX bus")
    ap.add_argument("--stills", default="", help="comma list of seconds to grab as stills/at-<t>s.png")
    ap.add_argument("--ref-dbfs", type=float, help="narration peak to mix against when there is no narration file")
    ap.add_argument("--gsap-cdn", action="store_true", help="opt in to loading GSAP from CDN when no local GSAP is installed")
    a = ap.parse_args()
    page = Path(a.page).resolve()
    cfg = json.loads((page / "sfx.json").read_text())
    cues = json.loads((page / "cues.json").read_text())
    m = {c["id"]: c["t"] for c in cues["cues"]}
    (page / "cues.js").write_text("// generated from cues.json by build_short_page.py; do not edit\n"
                                  f"window.CUES = {json.dumps(m)};\nwindow.CUES_DURATION = {cfg['duration_s']};\n")
    (page / "renders").mkdir(exist_ok=True)
    pic = page / "renders" / f"{page.name}-picture.mp4"
    if not (a.no_render or a.sfx_only):
        ensure_gsap(page, allow_cdn=a.gsap_cdn)
        run(["npx", "--yes", HYPERFRAMES, "render", str(page), "-q", "delivery", "-o", str(pic), "--quiet"])
    wav, ref, narr, report = mix(page, cfg, a.ref_dbfs)
    result = {"page": page.name, "sfx": str(wav), "narration": str(narr) if narr else None, "narration_peak_dbfs": round(ref, 1),
              "levels": [(r["sfx"], r["t"], r["bus_peak_vs_narration_db"]) for r in report]}
    probe = None
    if not a.sfx_only:
        if not pic.exists():
            sys.exit(f"no picture render at {pic}")
        final = page / "renders" / f"{page.name}.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-i", str(pic), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
             "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-t", f"{float(cfg['duration_s']):.3f}", str(final)])
        stills = page / "stills"
        stills.mkdir(exist_ok=True)
        for t in [float(x) for x in a.stills.split(",") if x]:
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(pic), "-frames:v", "1", str(stills / f"at-{t:.2f}s.png")])
        run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.05", "-i", str(pic), "-frames:v", "1", "-update", "1", str(page / "renders" / f"{page.name}.png")])
        probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                                    "format=duration:stream=codec_type,width,height,nb_frames,duration", "-of", "json", str(final)]))
        result["review_copy"] = str(final)
    (page / "renders" / "mix-report.json").write_text(json.dumps({
        "narration": cfg.get("narration"), "narration_resolved": str(narr) if narr else None,
        "narration_peak_dbfs": round(ref, 1), "reference": "narration peak" if narr else "--ref-dbfs (no narration)",
        "rule": "hits only where something lands, each 9 to 14 dB under the narration peak; no sound on strokes", "events": report, "probe": probe}, indent=1) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
