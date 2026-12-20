#!/usr/bin/env python3
"""Face covers for Shorts, Reels and TikToks: Sid's face, the title and a colour pair, built from a layer spec.

Since 2026-11-18 a Short's cover carries one intriguing idea and Sid's face is optional (shorts-profile.md, "An idea on
the cover, face optional"); this tool builds the covers that use his face. The all-blue sticker covers stay rejected. This builds 1080x1920 covers locally with Chrome, nothing billed, from:
  - a frame of the Short's own cut (his twin) or a likeness-ledger "yes" image, used as a photo or as a cut-out
    (Apple Vision person segmentation, on this Mac; the matte tool is edit-vlog's text_behind_subject.py);
  - the episode's own stickers (model chip, padlock...), a field colour and one pop colour 120-180 degrees apart
    (thumbnail colour-pair rule), checked here;
  - the title, with *marked* words in the pop colour, kept inside the 3:4 profile-grid crop (y 240-1680).

    face_cover.py cutout --image IN.png --out OUT.png [--fade-below Y]          person cut-out as RGBA PNG
    face_cover.py cutout --video CUT.mp4 --at 98.0 --out OUT.png [--fade-below Y] the same from a frame of a cut
    face_cover.py build SPEC.json --out DIR [--guides] [--sheet NAME.jpg]       one PNG per cover (+ side-by-side sheet)

SPEC.json: {"covers": [{"name": "mock-A", "field": "#hex", "pop": "#hex", "layers": [...]}]}; paths relative to it.
Layers are drawn in order, absolutely placed on the 1080x1920 canvas:
  {"type": "rect", "x", "y", "w", "h", "fill"}                         a colour block (fill may be "field"/"pop")
  {"type": "image", "src", "x", "y", "w", "h"?, "rot"?, "fit"?, "pos"?, "sticker"?: true, "outline"?: px, "shadow"?: true}
      fit/pos: CSS object-fit/object-position when both w and h are given (a photo window); sticker: white edge
  {"type": "text", "text", "y", "size", "font": "jakarta"|"anton"|"sketch"|"inter", "color"?, "x"?, "w"?,
   "align"?, "weight"?, "upper"?, "band"?: "#hex"|"pop", "rot"?, "lh"?, "shadow"?: true}
      *word* is drawn in the pop colour (or on a pop band when "band" is set on the layer as "marks")
  {"type": "pill", "text", "y", "fill"?, "color"?, "size"?, "font"?}   a centred label (series tag, CREATOR)
--guides also writes <name>--guides.png with the grid crop (y 240-1680) and the Story safe area drawn in.
"""
from __future__ import annotations

import argparse
import colorsys
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.shared.paths import plugin_root
from tools.shared.vision import person_matte
from tools.shared.workspace_layout import resolve_layout

HERE = Path(__file__).resolve().parent
PLUGIN = plugin_root()
sys.path.insert(0, str(PLUGIN))
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402

reexec_in_workspace_venv("numpy")
from tools.packaging.social.social_kit import find_chrome  # noqa: E402
from tools.packaging.cutdowns.assemble_vertical import render_png  # noqa: E402

W, H = 1080, 1920
GRID = (240, 1680)          # Instagram profile grid shows the 3:4 middle of a 9:16 cover


def _fonts_map() -> dict[str, tuple[Path, str]]:
    inter = PLUGIN.parent / "tools/motion/runtime/fonts/Inter-Variable.ttf"
    sketch = resolve_layout().brand_dir / "styles/sketchnote-v0/kit/vendor/ArchitectsDaughter.woff2"
    return {
        "jakarta": (PLUGIN.parent / "tools/motion/runtime/fonts/PlusJakartaSans-Variable.ttf", '"Plus Jakarta Sans"'),
        "anton": (PLUGIN.parent / "tools/motion/runtime/fonts/Anton-Regular.ttf", '"Anton"'),
        "inter": (inter, '"Inter"'),
        "sketch": (sketch if sketch.is_file() else inter, '"Sketch"' if sketch.is_file() else '"Inter"'),
    }


def __getattr__(name: str):
    if name == "FONTS":
        return _fonts_map()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# ---------- colour pair ----------
def hue(hexcol: str) -> float:
    h = hexcol.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return colorsys.rgb_to_hsv(r, g, b)[0] * 360


def pair_gap(a: str, b: str) -> float:
    d = abs(hue(a) - hue(b)) % 360
    return min(d, 360 - d)


# ---------- cut-out ----------
def cutout(src: Path, out: Path, fade_below: int | None = None, quality: str = "accurate") -> dict:
    """Person cut-out via tools.shared.vision.person_matte; returns a structured skip dict on unsupported platforms."""
    import numpy as np
    from PIL import Image, ImageFilter
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        img_path = t / "frame-0001.png"
        matte_path = t / "matte-0001.png"
        img = Image.open(src).convert("RGB")
        img.save(img_path)
        res = person_matte(img_path, matte_path)
        if res.status == "skipped_platform_unsupported":
            return {"status": "skipped_platform_unsupported", "reason": res.reason, "out": None}
        if res.status != "ok" or res.output_path is None:
            return {"status": "error", "reason": res.reason or f"person segmentation failed ({res.status})", "out": None}
        m = Image.open(res.output_path).convert("L").filter(ImageFilter.GaussianBlur(1.2))
    a = np.clip((np.asarray(m, dtype=np.float32) / 255.0 - 0.15) / 0.6, 0, 1)
    if fade_below is not None:      # fade out the bottom (burned captions, desk, crop line)
        ramp = np.clip((fade_below + 80 - np.arange(a.shape[0])) / 80.0, 0, 1)[:, None]
        a = a * ramp
    rgba = np.dstack([np.asarray(img), (a * 255).astype(np.uint8)])
    Image.fromarray(rgba, "RGBA").save(out)
    return {"status": "ok", "reason": None, "out": str(out)}


def frame_of(video: Path, at: float, out: Path) -> Path:
    from tools.motion.runtime.clean_frames import capture, scan

    picked = scan(video).require(at)
    print(f"Cover source frame {picked:.3f} s (requested {at:.3f} s)", file=sys.stderr)
    capture(video, picked, out)
    return out


# ---------- cover html ----------
def marked(text: str, pop: str, band: str | None) -> str:
    t = html.escape(text).replace("\n", "<br>")
    if band:
        return re.sub(r"\*(.+?)\*", lambda m: f"<span class='band' style='background:{band}'>{m.group(1)}</span>", t)
    return re.sub(r"\*(.+?)\*", lambda m: f"<span style='color:{pop}'>{m.group(1)}</span>", t)


def layer_html(L: dict, base: Path, field: str, pop: str) -> str:
    col = lambda c: field if c == "field" else pop if c == "pop" else c  # noqa: E731
    t = L["type"]
    if t == "rect":
        return (f"<div style='position:absolute;left:{L.get('x', 0)}px;top:{L['y']}px;width:{L.get('w', W)}px;"
                f"height:{L['h']}px;background:{col(L.get('fill', 'field'))};{L.get('css', '')}'></div>")
    if t == "image":
        src = (base / L["src"]).resolve().as_uri()
        st = f"position:absolute;left:{L['x']}px;top:{L['y']}px;width:{L['w']}px;"
        if "h" in L:
            st += f"height:{L['h']}px;object-fit:{L.get('fit', 'cover')};object-position:{L.get('pos', '50% 50%')};"
        if L.get("rot"):
            st += f"transform:rotate({L['rot']}deg);"
        f = []
        if L.get("sticker") or L.get("outline"):
            o = L.get("outline", 6)
            f += [f"drop-shadow({o}px 0 0 #fff)", f"drop-shadow(-{o}px 0 0 #fff)", f"drop-shadow(0 {o}px 0 #fff)", f"drop-shadow(0 -{o}px 0 #fff)"]
        if L.get("shadow", L.get("sticker")):
            f.append("drop-shadow(0 18px 24px rgba(0,0,0,.35))")
        if f:
            st += "filter:" + " ".join(f) + ";"
        return f"<img src='{src}' style='{st}{L.get('css', '')}'>"
    if t == "text":
        fam = _fonts_map()[L.get("font", "jakarta")][1]
        band = col(L["band"]) if L.get("band") else None
        st = (f"position:absolute;left:{L.get('x', 60)}px;top:{L['y']}px;width:{L.get('w', W - 2 * L.get('x', 60))}px;"
              f"text-align:{L.get('align', 'center')};font-family:{fam};font-size:{L['size']}px;font-weight:{L.get('weight', 800)};"
              f"line-height:{L.get('lh', 1.0)};color:{col(L.get('color', '#fff'))};letter-spacing:{L.get('ls', 0)}px;"
              f"{'text-transform:uppercase;' if L.get('upper', True) else ''}")
        if L.get("rot"):
            st += f"transform:rotate({L['rot']}deg);"
        if L.get("shadow", True):
            st += "text-shadow:0 4px 0 rgba(0,0,0,.22),0 10px 30px rgba(0,0,0,.35);"
        return f"<div style='{st}{L.get('css', '')}'>{marked(L['text'], col(L.get('mark', 'pop')), band)}</div>"
    if t == "pill":
        fam = _fonts_map()[L.get("font", "jakarta")][1]
        return (f"<div style='position:absolute;left:50%;top:{L['y']}px;transform:translateX(-50%) rotate({L.get('rot', 0)}deg);"
                f"background:{col(L.get('fill', '#111'))};color:{col(L.get('color', '#fff'))};font-family:{fam};"
                f"font-weight:{L.get('weight', 800)};font-size:{L.get('size', 38)}px;letter-spacing:{L.get('ls', 4)}px;"
                f"padding:12px 30px 10px;border-radius:60px;white-space:nowrap;text-transform:uppercase;{L.get('css', '')}'>"
                f"{html.escape(L['text'])}</div>")
    raise SystemExit(f"unknown layer type {t}")


def page(cover: dict, base: Path, guides: bool) -> str:
    field, pop = cover["field"], cover["pop"]
    faces = "".join(f"@font-face{{font-family:{fam};src:url('{p.resolve().as_uri()}');font-weight:100 900}}" for p, fam in _fonts_map().values() if p.exists())
    body = "".join(layer_html(L, base, field, pop) for L in cover["layers"])
    g = ""
    if guides:
        g = (f"<div style='position:absolute;left:0;right:0;top:{GRID[0]}px;height:{GRID[1] - GRID[0]}px;"
             "outline:4px dashed #ff2bd6;z-index:99'></div>"
             "<div style='position:absolute;left:96px;right:96px;top:220px;bottom:340px;outline:3px dotted #00e5ff;z-index:99'></div>")
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{faces}"
            f"*{{margin:0;padding:0;box-sizing:border-box}}html,body{{width:{W}px;height:{H}px;overflow:hidden}}"
            f"body{{position:relative;background:{field}}}"
            ".band{display:inline-block;padding:2px 22px 0;margin:6px 0;transform:rotate(-1.5deg);text-shadow:none}"
            f"</style></head><body>{body}{g}</body></html>")


def correction_checks(c: dict, base: Path) -> list[dict]:
    """The cover checks from Sid's repeated corrections (tools/review/corrections.py): no near-black or brown field,
    only likeness-ledger "yes" images of Sid, no drawer or filing-cabinet prop."""
    from tools.review import corrections
    from tools.thumbnails.studio_lib import likeness_verdict
    images = [(base / l["src"]).resolve() for l in c.get("layers", []) if l.get("type") == "image" and l.get("src")]
    return (corrections.cover_colours(c.get("field", ""), c.get("pop"))
            + corrections.cover_face([p for p in images if p.is_file()], likeness_verdict)
            + corrections.no_drawers(json.dumps(c), c.get("name", "cover")))


def build(spec_path: Path, out_dir: Path, guides: bool, sheet: str | None) -> list[Path]:
    spec = json.loads(spec_path.read_text())
    base = spec_path.resolve().parent
    out_dir.mkdir(parents=True, exist_ok=True)
    chrome = find_chrome()
    made = []
    with tempfile.TemporaryDirectory() as tmp:
        for c in spec["covers"]:
            gap = pair_gap(c["field"], c["pop"])
            ok = 120 <= gap <= 180
            print(f"{c['name']}: field {c['field']} / pop {c['pop']} = {gap:.0f} deg apart {'ok' if ok else 'OUTSIDE 120-180'}")
            if not ok and not c.get("allow_pair"):
                raise SystemExit(f"{c['name']}: colour pair {gap:.0f} deg apart; the rule is 120-180 (thumbnail-colour-pair)")
            bad = [f for f in correction_checks(c, base) if f["level"] == "fail"]
            if bad:   # Sid's repeated corrections (ticket #47); allow_pair does not exempt these
                raise SystemExit(f"{c['name']}:\n" + "\n".join(f"  {f['code']}: {f['message']}\n  Sid: {f['sid_said']}" for f in bad))
            for g in ([False, True] if guides else [False]):
                png = render_png(chrome, page(c, base, g), Path(tmp) / f"{c['name']}{'-g' if g else ''}.png")
                dst = out_dir / f"{c['name']}{'--guides' if g else ''}.png"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(png), "-vf", "format=rgb24", str(dst)], check=True)
                if not g:
                    made.append(dst)
    if sheet and made:
        ins = [x for p in made for x in ("-i", str(p))]
        n = len(made)
        fc = "".join(f"[{i}]scale=540:-1,pad=560:980:10:10:white[c{i}];" for i in range(n)) + "".join(f"[c{i}]" for i in range(n)) + f"hstack={n}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", fc, "-q:v", "3", str(out_dir / sheet)], check=True)
        made.append(out_dir / sheet)
    for p in made:
        print(p)
    return made


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("cutout")
    c.add_argument("--image", type=Path)
    c.add_argument("--video", type=Path)
    c.add_argument("--at", type=float)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--fade-below", type=int)
    b = sp.add_parser("build")
    b.add_argument("spec", type=Path)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--guides", action="store_true")
    b.add_argument("--sheet")
    a = ap.parse_args()
    if a.cmd == "cutout":
        if a.video:
            with tempfile.TemporaryDirectory() as tmp:
                src = frame_of(a.video, a.at, Path(tmp) / "frame.png")
                res = cutout(src, a.out, a.fade_below)
        else:
            res = cutout(a.image, a.out, a.fade_below)
        if res["status"] == "skipped_platform_unsupported":
            print(json.dumps(res))
            return 0
        if res["status"] != "ok":
            print(json.dumps(res), file=sys.stderr)
            return 1
        print(a.out)
    else:
        build(a.spec, a.out, a.guides, a.sheet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
