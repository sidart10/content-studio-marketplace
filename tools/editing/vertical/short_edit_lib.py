"""Shared helpers for edit-vertical-short: probing, plan loading and validation, whisper word timing, art masks.

Values here are the ones the voice-clone pilot Short proved (rough cut v4, approved by Sid 2026-10-12).
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root

# Unmigrated plugin dependencies still expose their original package.
import sys as _sys

_sys.path.append(str(engine_root() / "studio-plugin"))


import json
import os
import re
import subprocess
import sys
from pathlib import Path

PLUGIN = engine_root() / "studio-plugin"
FONT = (engine_root() / "tools/editing/legacy/remotion/public/fonts/Inter-Variable.ttf")  # only for the retired "inter" caption look
SKETCH_FONT = (engine_root() / "tools/motion/explainer/assets/sketchnote-9x16-kit/page-assets/vendor/ArchitectsDaughter.woff2")
MODEL = Path(os.environ.get("WHISPER_MODEL", Path.home() / ".local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin"))
W, H, FPS = 1080, 1920, 30
ENC = ["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", str(FPS),
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
LAYOUTS = {"full", "split", "face", "compare", "custom"}
CAPTION_MODES = {"low", "seam", "none"}
PAPER = (251, 248, 241)  # sketchnote 9:16 v1 paper
SAFE = (96, 220, 984, 1580)  # DESIGN.md portrait safe box
DEFAULT_CAPTIONS = {
    "enabled": True,
    # The sketch box's CSS bottom edge sits at y 1568 on full pages; its 0.8 degree tilt reaches up to 6 px lower,
    # so the measured box still ends inside the safe box (y 1580). At 340 it ended at y 1585-1587.
    "low_bottom_px": 352,
    "seam_top_px": 880,         # box top on 50/50 splits
    "linger_s": 0.25,           # max hold after the last word of a cue
    "max_cue_s": 2.6,
    # Sid 2026-10-18: sketchnote Shorts use the sketch lettering (Architects Daughter, uppercase, ink on paper, the
    # spoken word in lime), the same as social-derivatives' cut-downs; the Inter paper box is dropped ("horrendous").
    # "inter" stays only to rebuild an old cut exactly as it was.
    "style": "sketch",
    "max_line_chars": 20,
    "font": str(SKETCH_FONT),
    "bg": "#FBF8F1", "ink": "#1D1B18", "highlight": "#D7F27A", "label_ink": "#8D3925",
    # Sizes for the sketch lettering: what every sketch Short's plan sets by hand (46 px, a few at 44; 20
    # characters a line; 880 px). The old defaults (62 px, 22 characters, 900 px) were the Inter box's: in uppercase
    # Architects Daughter a full line made the box 962 px wide, x 59-1021, outside the safe box (x 96-984), which
    # tools.editing.vertical.burn_captions --self-test and qa_short_cut both flag.
    "font_px": 46, "label_px": 30, "max_width_px": 880,
}
DEFAULT_TWIN_CROP = {"split": "1080:960:420:120", "face": "608:1080:656:0"}  # fallback when a beat is not auto-framed
# Auto-framing (lib/reframe.py): the same windows as the constants, placed on the measured face per shot.
# (out_w, out_h, height_frac, eye_frac): split = native 1080x960 of a 1080p twin, eyes near y 1240 of 1920 (0.29 of
# the panel); face = full-height 9:16, eyes at y 700-760 (0.38). vertical-layouts.md `split-graphic-face`/`full-face`.
TWIN_WINDOWS = {"split": (1080, 960, 960 / 1080, 0.29), "face": (1080, 1920, 1.0, 0.38)}


sys.path.insert(0, str(PLUGIN))  # studio-plugin root, for lib/
sys.path.insert(0, str(PLUGIN.parent))
from tools.shared.hashing import sha256_file as sha256  # noqa: E402


def auto_twin_crop(clip: Path, layout: str) -> tuple[str, dict]:
    """ffmpeg crop arguments for a twin or camera clip from tools.editing.shared.reframe's per-shot face track
    (jumps at cuts, eased moves inside a take), plus the track. A clip with no face at all keeps DEFAULT_TWIN_CROP."""
    from tools.editing.shared import reframe
    out_w, out_h, frac, eye = TWIN_WINDOWS[layout]
    tr = reframe.track(clip, aspect=f"{out_w}:{out_h}")
    if not tr["counts"]["crop"]:
        return DEFAULT_TWIN_CROP[layout], tr
    return reframe.crop_expr(tr, out_w, out_h, 0.0, None, frac, eye), tr


def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def dur(p) -> float:
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]).decode())


def stream_dur(p, kind="a") -> float:
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", f"{kind}:0", "-show_entries", "stream=duration",
                                   "-of", "csv=p=0", str(p)]).decode().strip()
    return float(out) if out and out != "N/A" else dur(p)


def size(p) -> tuple[int, int]:
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                   "-of", "csv=p=0:s=x", str(p)]).decode().strip()
    w, h = out.split("x")[:2]
    return int(w), int(h)


def norm(w: str) -> str:
    return re.sub(r"[^a-z0-9']", "", w.lower().replace("’", "'"))


def reexec_in_venv(module: str):
    """Re-run under the workspace .venv when the current interpreter lacks `module` (numpy, PIL)."""
    import importlib.util
    if importlib.util.find_spec(module):
        return
    for parent in Path(__file__).resolve().parents:
        venv = parent / ".venv"
        if (venv / "bin/python").is_file() and Path(sys.prefix).resolve() != venv.resolve():
            os.execv(str(venv / "bin/python"), [str(venv / "bin/python"), *sys.argv])


# ---------- plan ----------

def load_plan(path) -> tuple[dict, Path]:
    plan = json.loads(Path(path).read_text())
    root = Path(plan.get("project_root") or Path(path).parent)
    return plan, root


def rp(root: Path, p) -> Path | None:
    if not p:
        return None
    p = Path(p)
    return p if p.is_absolute() else root / p


INTER_CAPTIONS = {"font": str(FONT), "bg": "#F3EDE2", "ink": "#191714", "highlight": "#CDEB7B",
                  "max_line_chars": 26, "max_width_px": 880,  # the retired look, for rebuilding an old cut only:
                  "font_px": 62, "low_bottom_px": 340}        # it keeps its own size and its untilted box at y 1580


def caption_cfg(plan: dict) -> dict:
    own = plan.get("captions") or {}
    base = {**DEFAULT_CAPTIONS, **(INTER_CAPTIONS if own.get("style") == "inter" else {})}
    return {**base, **own}


def beat_words(beat: dict) -> list[tuple[str, str | None]]:
    """Spoken words of a beat in order, with the sample label for played-sample words.
    Words come from the locked script (beat text) and each part's `text`; whisper never supplies wording."""
    parts = beat.get("audio") or []
    if any(p.get("kind") == "sample" for p in parts):
        out = []
        for p in parts:
            lab = p.get("label") if p.get("kind") == "sample" else None
            out += [(w, lab) for w in (p.get("text") or "").split()]
        return out
    return [(w, None) for w in beat.get("text", "").split()]


def validate_plan(plan: dict, root: Path, check_files=True) -> list[str]:
    errs = []
    if not plan.get("beats"):
        errs.append("plan has no beats")
    ids = set()
    for b in plan.get("beats", []):
        bid = b.get("id", "?")
        if bid in ids:
            errs.append(f"{bid}: duplicate beat id")
        ids.add(bid)
        lay = b.get("layout")
        if lay not in LAYOUTS:
            errs.append(f"{bid}: layout {lay!r} not in {sorted(LAYOUTS)}")
        if b.get("caption", "low") not in CAPTION_MODES:
            errs.append(f"{bid}: caption {b.get('caption')!r} not in {sorted(CAPTION_MODES)}")
        if b.get("todo"):
            errs.append(f"{bid}: open TODO: {b['todo']}")
        files = []
        if lay in ("full", "compare", "split"):
            if not b.get("picture"):
                errs.append(f"{bid}: {lay} needs a picture render")
            files += [b.get("picture"), b.get("sfx")]
        if lay in ("split", "face"):
            if not b.get("twin"):
                errs.append(f"{bid}: {lay} needs twin clip(s)")
            files += list(b.get("twin") or [])
        if lay == "custom":
            if not b.get("clip"):
                errs.append(f"{bid}: custom needs a clip")
            files.append(b.get("clip"))
        if lay in ("full", "compare"):
            parts = b.get("audio") or []
            if not parts:
                errs.append(f"{bid}: no audio parts (narration missing)")
            for p in parts:
                if p.get("kind") not in ("narration", "sample"):
                    errs.append(f"{bid}: audio part kind {p.get('kind')!r} must be narration or sample on a {lay} beat")
                if p.get("kind") == "sample" and not (p.get("label") and p.get("text")):
                    errs.append(f"{bid}: played sample needs an on-screen label and its real words (text)")
                files.append(p.get("path"))
            if lay == "compare" and not any(p.get("kind") == "sample" for p in parts):
                errs.append(f"{bid}: compare beat has no sample inserts")
            narr = " ".join(p.get("text", "") for p in parts if p.get("kind") == "narration")
            if parts and all(p.get("text") is not None for p in parts if p.get("kind") == "narration") \
                    and [norm(w) for w in narr.split()] != [norm(w) for w in b.get("text", "").split()]:
                errs.append(f"{bid}: narration part texts do not add up to the locked beat text")
        if check_files:
            for f in files:
                if f and not rp(root, f).is_file():
                    errs.append(f"{bid}: missing file {f}")
    d = plan.get("disclosure") or {}
    if (d.get("synthetic_voice") or d.get("synthetic_avatar")) and not d.get("note"):
        errs.append("disclosure: synthetic voice or avatar without an AI-content note")
    return errs


# ---------- whisper ----------

def whisper_words(media, work: Path, tag="w") -> list[tuple[float, float, str]]:
    """Word timings from local whisper.cpp (free). Sub-word pieces are merged onto the previous word."""
    work.mkdir(parents=True, exist_ok=True)
    wav = work / f"{tag}.wav"
    run(["ffmpeg", "-v", "error", "-y", "-i", media, "-ac", "1", "-ar", "16000", wav])
    subprocess.run(["whisper-cli", "-m", str(MODEL), "-f", str(wav), "-l", "en", "-ml", "1", "-sow", "-oj", "-of", str(work / tag), "-np"],
                   capture_output=True, check=True)
    raw = [(s["offsets"]["from"] / 1000, s["offsets"]["to"] / 1000, s["text"].strip())
           for s in json.loads((work / f"{tag}.json").read_text())["transcription"] if s["text"].strip()]
    heard = []
    for a, b, t in raw:
        if heard and (t.startswith("'") or not re.match(r"[A-Za-z0-9]", t)):
            heard[-1] = (heard[-1][0], b, heard[-1][2] + t)
        else:
            heard.append((a, b, t))
    return heard


# ---------- art masks (numpy) ----------

def last_frame_rgb(video, work: Path, tag: str):
    """Final frame of a picture render as an HxWx3 int array (what the beat holds on)."""
    import numpy as np
    from PIL import Image
    png = work / f"{tag}-last.png"
    run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.2", "-i", video, "-frames:v", "1", "-update", "1", png])
    return np.asarray(Image.open(png).convert("RGB")).astype(int)


def art_mask(rgb, paper=PAPER, thresh=70):
    """Pixels more than `thresh` away from the paper colour (the dot grid stays below it), as in v4 _kit/zones.py."""
    import numpy as np
    return np.abs(rgb - np.array(paper)).max(axis=2) > thresh


def bbox(mask):
    import numpy as np
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
