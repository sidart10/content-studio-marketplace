#!/usr/bin/env python3
"""One command: concept spec (YAML) -> composited, rendered, checked, logged thumbnail.

Usage:
  make_thumbnail.py <concept.yaml> [<concept.yaml> ...] [--sheet] [--open]

For each spec it:
  1. places Sid on the plate (compose_on_plate.compose), unless the plate
     already contains him (`subject.baked: true`)
  2. builds the HTML layout from the spec's layers (logos, props, text, chips, shades)
  3. renders the thumbnail plus helper layers for the checks
  4. runs review-video-thumbnails' check_thumbnail.py
  5. writes videos/<VID>/renders/<concept>-v<N>.png (+ .html, .checks.json)
  6. appends a `render` event to history.jsonl
--scratch DIR renders experiments outside the studio without logging.
--sheet builds videos/<VID>/review/options-sheet.png with every latest render
at full and phone size. Nothing here calls a paid provider: generate props and
Sid edits first (see SKILL.md), then reference them in the spec.

Spec format: see ../references/concept-spec.md.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse
import glob
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import yaml
from PIL import Image

from tools.thumbnails.composition import compose_on_plate as C  # noqa: E402
from tools.thumbnails import studio_lib as L  # noqa: E402

FONTS = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../motion/runtime/fonts"))
BASE_CSS = """
@font-face{font-family:Inter;src:url("file://%s");font-weight:100 900;}
@font-face{font-family:'Instrument Serif';src:url("file://%s/InstrumentSerif-Regular.ttf");font-style:normal;}
@font-face{font-family:'Instrument Serif';src:url("file://%s/InstrumentSerif-Italic.ttf");font-style:italic;}
*{margin:0;padding:0;box-sizing:border-box}html,body{width:1280px;height:720px;overflow:hidden;background:transparent}
.s{position:relative;width:1280px;height:720px;overflow:hidden}
.p{position:absolute}
.headline{position:absolute;font-family:Impact,'Inter';font-weight:900;text-transform:uppercase;line-height:.9;letter-spacing:-.01em}
.sub{position:absolute;font-family:Inter;font-weight:900;letter-spacing:-.03em;line-height:1}
.chip{position:absolute;font-family:Menlo,monospace;font-weight:700;background:#fff;color:#111;border-radius:6px;padding:4px 12px;box-shadow:0 4px 10px rgba(0,0,0,.5)}
.bubble{position:absolute;font-family:Inter;font-weight:700;border-radius:28px;padding:18px 26px}
.bars{position:absolute;display:flex;flex-direction:column;gap:12px}
.bar{display:inline-block;width:max-content;font-family:'Instrument Serif',Georgia,serif;font-weight:400;line-height:1.02;padding:4px 22px 12px}
.bar.i{font-style:italic}
body.mask-text .base,body.mask-text .shade,body.mask-text .img,body.mask-text .logo{visibility:hidden}
body.mask-overlay .base,body.mask-overlay .shade{visibility:hidden}
body.no-overlay .ov{visibility:hidden}
body.mask-text .txt,body.mask-overlay .txt{text-shadow:none!important;box-shadow:none!important}
""" % (os.path.join(FONTS, "Inter-Variable.ttf"), FONTS, FONTS)

SHADES = {
    "left": "linear-gradient(90deg,rgba(0,0,0,{s}) 0%,rgba(0,0,0,{h}) 34%,rgba(0,0,0,0) {stop}%)",
    "right": "linear-gradient(270deg,rgba(0,0,0,{s}) 0%,rgba(0,0,0,{h}) 34%,rgba(0,0,0,0) {stop}%)",
    "top": "linear-gradient(180deg,rgba(0,0,0,{s}) 0%,rgba(0,0,0,{h}) 30%,rgba(0,0,0,0) {stop}%)",
    "bottom": "linear-gradient(0deg,rgba(0,0,0,{s}) 0%,rgba(0,0,0,{h}) 30%,rgba(0,0,0,0) {stop}%)",
}


def text_html(text, accent):
    out = []
    for line in str(text).replace("\\n", "\n").split("\n"):
        line = html.escape(line)
        line = re.sub(r"\[([^\]]+)\]", lambda m: f'<span style="color:{accent}">{m.group(1)}</span>', line)
        out.append(line)
    return "<br>".join(out)


def layer_html(l):
    t = l["type"]
    pos = f"left:{l.get('x', 0)}px;top:{l.get('y', 0)}px;"
    tr = f"transform:rotate({l['rotate']}deg);" if l.get("rotate") else ""
    op = f"opacity:{l['opacity']};" if "opacity" in l else ""
    blend = f"mix-blend-mode:{l['blend']};" if l.get("blend") else ""
    if t == "shade":
        s = l.get("strength", 0.9)
        g = SHADES[l.get("side", "left")].format(s=s, h=round(s * 0.66, 2), stop=l.get("stop", 52))
        return f'<div class="p shade" style="inset:0;background:{g}"></div>'
    if t == "logo":
        src = L.logo_file(l["slug"], l.get("variant", "color"))
        return f'<img class="p ov logo" src="file://{src}" style="{pos}width:{l.get("w", 120)}px;{tr}{op}{blend}">'
    if t == "image":
        return f'<img class="p ov img" src="file://{L.studio_path(l["src"])}" style="{pos}width:{l.get("w", 300)}px;{tr}{op}{blend}">'
    if t == "text":
        style = l.get("style", "headline")
        shadow = "text-shadow:0 6px 18px rgba(0,0,0,.55);" if l.get("shadow", True) else ""
        return (f'<div class="ov txt {style}" style="{pos}font-size:{l.get("size", 100)}px;color:{l.get("color", "#fff")};'
                f'{shadow}{tr}{op}">{text_html(l["text"], l.get("accent", "#FFE58A"))}</div>')
    if t == "bars":
        # Editorial caption bars, as on the NVIDIA story cover: Instrument Serif, sentence case, one solid bar per line.
        # lines: [{text, size, italic}] or plain strings; bg/color pick from the photo's own palette.
        align = {"left": "flex-start", "center": "center", "right": "flex-end"}[l.get("align", "left")]
        rows = []
        for ln in l["lines"]:
            ln = ln if isinstance(ln, dict) else {"text": ln}
            rows.append(f'<div class="bar{" i" if ln.get("italic") else ""}" style="font-size:{ln.get("size", l.get("size", 72))}px;'
                        f'background:{l.get("bg", "#2346b8")};color:{l.get("color", "#e6e2e6")}">{html.escape(ln["text"])}</div>')
        return f'<div class="ov txt bars" style="{pos}align-items:{align};{tr}{op}">{"".join(rows)}</div>'
    if t == "chip":
        return f'<div class="ov txt chip" style="{pos}font-size:{l.get("size", 28)}px;{tr}">{html.escape(l["text"])}</div>'
    if t == "bubble":
        return (f'<div class="ov txt bubble" style="{pos}font-size:{l.get("size", 34)}px;background:{l.get("bg", "#fff")};'
                f'color:{l.get("color", "#111")};{tr}">{text_html(l["text"], l.get("accent", "#0a84ff"))}</div>')
    raise ValueError(f"unknown layer type {t!r}")


def page(base_png, spec, mode):
    bg = spec.get("background", "#000")
    body_bg = "transparent" if mode.startswith("mask") else bg
    layers = "\n".join(layer_html(l) for l in spec.get("layers", []))
    return (f'<!doctype html><html><head><meta charset=utf-8><style>{BASE_CSS}</style></head>'
            f'<body class="{mode}" style="background:{body_bg}"><div class=s>'
            f'<img class="p base" src="file://{base_png}" style="left:0;top:0;width:1280px;height:720px">\n{layers}\n</div></body></html>')


def shoot(html_text, out, transparent=False):
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
        f.write(html_text)
        path = f.name
    args = ["--allow-file-access-from-files", "--hide-scrollbars", "--window-size=1280,720", "--virtual-time-budget=3000"]
    if transparent:
        args.append("--default-background-color=00000000")
    try:
        L.chrome_screenshot(args + [f"file://{path}"], out)
    finally:
        os.unlink(path)


def validate(spec, path):
    need = ["concept", "video", "idea", "template", "plate"]
    missing = [k for k in need if not spec.get(k)]
    if missing:
        raise SystemExit(f"{path}: missing {missing} (see references/concept-spec.md)")
    for value, kind in ((spec["concept"], "concept"), (spec["video"], "video")):
        why = L.check_name(value, kind)
        if why:
            raise SystemExit(f"{path}: {kind} '{value}': {why} (references/naming.md)")
    ap_ = os.path.abspath(path)
    if "/concepts/" in ap_:
        if os.path.splitext(os.path.basename(path))[0] != spec["concept"]:
            raise SystemExit(f"{path}: file name must be concepts/{spec['concept']}.yaml")
        folder = os.path.basename(os.path.dirname(os.path.dirname(ap_)))
        if folder != spec["video"]:
            raise SystemExit(f"{path}: spec says video {spec['video']} but lives in {folder} (copied spec?)")
    if spec.get("subject") and not spec["subject"].get("source"):
        raise SystemExit(f"{path}: subject needs source: (the ledger-approved image of Sid), even when baked")
    if spec.get("slot") and str(spec["slot"]).lower() not in L.SLOTS:
        raise SystemExit(f"{path}: slot must be a, b or c")


def next_version(rdir, concept):
    nums = [int(m.group(1)) for f in glob.glob(os.path.join(rdir, f"{concept}-v*.png"))
            if (m := re.search(rf"{re.escape(concept)}-v(\d+)\.png$", f))]
    return max(nums, default=0) + 1


def make(spec_path, scratch=None):
    spec = yaml.safe_load(open(spec_path))
    validate(spec, spec_path)
    vdir = L.video_dir(spec["video"])
    rdir = scratch or os.path.join(vdir, "renders")
    hdir = os.path.join(rdir, ".layers")
    os.makedirs(hdir, exist_ok=True)
    v = next_version(rdir, spec["concept"]) if scratch else L.next_version(spec["video"], spec["concept"], rdir)
    name = f"{spec['concept']}-v{v}"
    out = os.path.join(rdir, f"{name}.png")
    hp = lambda k: os.path.join(hdir, f"{name}.{k}.png")  # noqa: E731

    p = spec["plate"] if isinstance(spec["plate"], dict) else {"image": spec["plate"]}
    subj = spec.get("subject")
    if subj and not subj.get("baked"):
        plate_only, composite, alpha = C.compose(
            L.studio_path(p["image"]), L.studio_path(subj["source"]), subj.get("mode", "lighten"),
            subj.get("scale", 1.2), subj.get("src_x", 0.5), subj.get("dst_x", 900), subj.get("top", 0.02),
            tuple(p.get("offset", (0, 0))), tuple(p.get("size", (1280, 720))), subj.get("fade_left", 160),
            p.get("darken"), p.get("darken_strength", 0.8))
        plate_only.save(hp("plate"))
        Image.fromarray((alpha * 255).astype("uint8")).save(hp("subject"))
    else:
        composite = C.plate(L.studio_path(p["image"]), tuple(p.get("size", (1280, 720))), tuple(p.get("offset", (0, 0))))
    base_png = hp("composite")
    composite.save(base_png)

    shoot(page(base_png, spec, "full"), out)
    shoot(page(base_png, spec, "no-overlay"), hp("base"))
    shoot(page(base_png, spec, "mask-text"), hp("text"), transparent=True)
    shoot(page(base_png, spec, "mask-overlay"), hp("overlay"), transparent=True)
    open(os.path.join(rdir, f"{name}.html"), "w").write(page(base_png, spec, "full"))
    snap = os.path.join(rdir, f"{name}.spec.yaml")   # exact spec this render came from (visual regression input)
    shutil.copy2(spec_path, snap)

    from tools.thumbnails.checks import check_thumbnail
    report = check_thumbnail.check(out, spec, {k: hp(k) for k in ("base", "text", "overlay", "subject", "plate")})
    json.dump(report, open(os.path.join(rdir, f"{name}.checks.json"), "w"), indent=1)
    if not scratch:
        L.log_event("render", video=spec["video"], concept=spec["concept"], version=v, render=L.rel(out),
                    spec=L.rel(os.path.abspath(spec_path)), spec_sha256=L.sha(snap), sha256=L.sha(out), template=spec["template"],
                    title=spec.get("title", ""), subject=(subj or {}).get("source"),
                    checks=report["overall"], fails=[r["check"] for r in report["results"] if r["status"] == "fail"],
                    warns=[r["check"] for r in report["results"] if r["status"] == "warn"])
    print(f"{out}  checks: {report['overall'].upper()}")
    for r in report["results"]:
        if r["status"] != "pass":
            print(f"   {r['status'].upper():5} {r['check']}: {r['message']}")
    return spec["video"], out


def options_sheet(video, out_dir=None):
    renders = [os.path.join(L.STUDIO, ev["render"]) for ev in L.latest_renders(video).values()]
    renders = [r for r in renders if os.path.exists(r)]
    if not renders:
        return None
    out = os.path.join(out_dir or os.path.join(L.video_dir(video), "review"), "options-sheet.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    from tools.thumbnails.composition import render_thumbnail
    render_thumbnail.sheet(renders, out)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("specs", nargs="+")
    ap.add_argument("--sheet", action="store_true", help="also build the options sheet for each video")
    ap.add_argument("--open", action="store_true", help="open the renders (macOS)")
    ap.add_argument("--scratch", metavar="DIR", help="experiment: render into DIR, log nothing to history")
    a = ap.parse_args()
    try:
        made = [make(s, a.scratch) for s in a.specs]
    except (KeyError, FileNotFoundError) as e:
        raise SystemExit(f"stopped: {e}")
    if a.sheet:
        if a.scratch:
            from tools.thumbnails.composition import render_thumbnail
            render_thumbnail.sheet([o for _, o in made], os.path.join(a.scratch, "options-sheet.png"))
            print(os.path.join(a.scratch, "options-sheet.png"))
        else:
            for video in sorted({v for v, _ in made}):
                print(options_sheet(video))
    if a.open:
        subprocess.run(["open", *[o for _, o in made]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
