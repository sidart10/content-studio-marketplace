"""Poster frames (1080x1920) in the two cover looks Sid approved, for Short covers and Story frames alike (Sid,
2026-10-21: "the skill that we use for creating these can be used to create our posters as well, for stories").

The looks come from the covers he picked:
- drawn: a bold colour field (blue, black or orange), white dot grid, sketch lettering with one marked word, the video's
  own sketch objects as white-edged stickers, the creator name chip;
- face: a frame from the video, bold white Inter caption with one blue word, creator name under it
  (VID-2026-10-claude-edits-my-videos cover A);
- screen: the drawn field with a real screenshot or video still as a rounded card under the line (for proof frames).

Text stays inside the Story safe area (y 250-1580) and the 3:4 grid crop. A `sticker` slot draws a dashed guide only in
the preview, never in the frame Sid posts: he adds the real poll, question or link sticker in Instagram.

    python3 -m tools.packaging.covers.poster <spec.json> --out <dir>     # frame-NN.png (clean), preview-NN.png (guides), sheet.jpg

spec.json: {"frames": [{"layout": "drawn"|"face"|"screen", "text": "line with *marked* words", "field": "blue"|"black"|
"orange"|"#hex", "size"?: px, "y"?: px, "image"?: path (face/screen), "stickers"?: [{"src", "x", "y", "w", "rot"}],
"kicker"?: "small label above", "sticker"?: {"kind": "poll"|"question"|"link", "label": "...", "y"?: px},
"bars"?: [{"label", "value", "text", "hi"?: bool, "icon"?: logo kit tile}], "bars_y"?: px, "list"?: ["item" | {"text", "icon"}, ...], "list_y"?: px, "list_size"?: px,
"note"?: "small source line"}], "canvas"?: "9x16" (default) | "4x5"}
Paths are relative to spec.json. `canvas: 4x5` (1080x1350) is the feed image a text post carries on X and LinkedIn
(Sid, 2026-10-22: every post gets a visual); bars draw a sourced comparison, list a short checklist from the post.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root
from tools.shared.workspace_layout import creator_profile, resolve_layout

PLUGIN = plugin_root()
from tools.packaging.social.social_kit import find_chrome  # noqa: E402

SANS = PLUGIN.parent / "tools/motion/runtime/fonts/Inter-Variable.ttf"


def _sketch_font() -> Path:
    p = resolve_layout().brand_dir / "styles/sketchnote-v0/kit/vendor/ArchitectsDaughter.woff2"
    return p if p.is_file() else SANS


def _brand_label() -> str:
    profile = creator_profile()
    return str(profile.get("byline") or profile.get("brand_name") or profile.get("name") or "").upper()


def __getattr__(name: str):
    if name == "SKETCH":
        return _sketch_font()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
FIELDS = {"blue": ("#2457ff", "#fff", "#ffd23f", "#16140f"), "black": ("#16140f", "#fff", "#5B8CFF", "#16140f"),
          "orange": ("#ff6a3d", "#16140f", "#fff", "#16140f")}   # field, ink, mark fill, mark ink
CSS = """
@font-face{font-family:AD;src:url('__AD__')} @font-face{font-family:IN;src:url('__IN__');font-weight:100 900}
*{margin:0;box-sizing:border-box} html,body{width:1080px;height:__H__px;overflow:hidden}
body{position:relative;font-family:AD,sans-serif}
.dots{position:absolute;inset:0;background-image:radial-gradient(rgba(255,255,255,.09) 2px,transparent 2.4px);background-size:36px 36px}
.o{position:absolute;filter:drop-shadow(5px 0 0 #fff) drop-shadow(-5px 0 0 #fff) drop-shadow(0 5px 0 #fff) drop-shadow(0 -5px 0 #fff) drop-shadow(0 18px 24px rgba(0,0,0,.35))}
.h{position:absolute;left:60px;right:60px;text-align:center;line-height:1.04;letter-spacing:2px;text-transform:uppercase;text-wrap:balance}
.mark{display:inline-block;padding:0 22px 6px;border-radius:10px;transform:rotate(-1.5deg)}
.kick{position:absolute;left:0;right:0;text-align:center;font:400 44px AD;letter-spacing:8px}
.card{position:absolute;left:50%;transform:translateX(-50%) rotate(-1.5deg);width:860px;border-radius:22px;border:8px solid #fff;
      box-shadow:0 26px 50px rgba(0,0,0,.4);overflow:hidden;background:#000} .card img{display:block;width:100%}
.bg{position:absolute;inset:0;background-size:cover;background-position:center}
.ft{position:absolute;left:60px;right:60px;text-align:center;font-family:IN;font-weight:850;line-height:1.02;letter-spacing:-.035em;color:#fff;
    text-shadow:0 4px 28px rgba(0,0,0,.7),0 2px 8px rgba(0,0,0,.6)} .ft b{color:#5B8CFF;font-weight:850}
.brand{position:absolute;left:0;right:0;top:__BY__px;text-align:center;z-index:20}
.brand span{display:inline-block;font:400 52px AD;letter-spacing:9px;padding:8px 34px 6px;border-radius:40px}
.fname{position:absolute;left:0;right:0;top:__FY__px;text-align:center;font:700 30px IN;letter-spacing:.22em;color:#fff;text-shadow:0 2px 10px rgba(0,0,0,.6)}
.bars{position:absolute;left:110px;right:110px} .bl{font:400 50px AD;letter-spacing:3px;text-transform:uppercase;margin:0 0 10px}
.bar{height:96px;border-radius:14px;display:flex;align-items:center;justify-content:flex-end;padding:0 26px;font:800 46px IN;margin-bottom:44px}
.ls{position:absolute;left:100px;right:100px} .li{display:flex;gap:28px;align-items:flex-start;margin-bottom:1em;font-weight:600;font-family:IN;line-height:1.18}
.li span{flex:none;width:64px;height:64px;border-radius:50%;display:flex;align-items:center;justify-content:center;font:800 36px IN}
.note{position:absolute;left:80px;right:80px;text-align:center;font:500 26px IN;opacity:.7}
.guide{position:absolute;left:50%;transform:translateX(-50%);width:700px;height:230px;border:5px dashed rgba(255,255,255,.75);border-radius:28px;
       display:flex;align-items:center;justify-content:center;font:600 34px IN;color:rgba(255,255,255,.9);background:rgba(0,0,0,.18);z-index:30}
"""


def marked(text: str, fill: str, ink: str) -> str:
    t = html.escape(text).replace("\n", "<br>")
    return re.sub(r"\*(.+?)\*", lambda m: f'<span class="mark" style="background:{fill};color:{ink}">{m.group(1)}</span>', t)


CANVAS = {"9x16": (1920, 1590), "4x5": (1350, 1190)}   # height, brand chip top


def frame_html(f: dict, base: Path, guide: bool, canvas: str = "9x16") -> str:
    H, BY = CANVAS[canvas]
    out = []
    lay = f.get("layout", "drawn")
    if lay == "face":
        img = (base / f["image"]).resolve().as_uri()
        t = re.sub(r"\*(.+?)\*", r"<b>\1</b>", html.escape(f["text"]).replace("\n", "<br>"))
        out.append(f'<div class="bg" style="background-image:url(\'{img}\')"></div>')
        if f.get("kicker"):
            out.append(f'<div class="kick" style="top:{f.get("kicker_y", 1090)}px;font-family:IN;font-weight:700;font-size:32px;letter-spacing:.22em;color:#fff;text-shadow:0 2px 10px rgba(0,0,0,.6)">{html.escape(f["kicker"])}</div>')
        out.append(f'<div class="ft" style="top:{f.get("y", 1170)}px;font-size:{f.get("size", 104)}px">{t}</div><div class="fname">{html.escape(_brand_label())}</div>')
        body = "#0b0b0c"
    else:
        field, ink, mfill, mink = FIELDS.get(f.get("field", "blue"), (f.get("field"), "#fff", "#5B8CFF", "#16140f"))
        body = field
        out.append('<div class="dots"></div>')
        if f.get("kicker"):
            out.append(f'<div class="kick" style="top:{f.get("kicker_y", 270)}px;color:{ink};opacity:.85">{html.escape(f["kicker"])}</div>')
        out.append(f'<div class="h" style="top:{f.get("y", 340)}px;font-size:{f.get("size", 120)}px;color:{ink}">{marked(f["text"], mfill, mink)}</div>')
        if lay == "screen" and f.get("image"):
            out.append(f'<div class="card" style="top:{f.get("card_y", 860)}px;width:{f.get("card_w", 760)}px"><img src="{(base / f["image"]).resolve().as_uri()}"></div>')
        for s in f.get("stickers") or []:
            out.append(f'<img class="o" src="{(base / s["src"]).resolve().as_uri()}" style="left:{s["x"]}px;top:{s["y"]}px;width:{s["w"]}px;transform:rotate({s.get("rot", 0)}deg);z-index:{s.get("z", 2)}">')
        if f.get("bars"):
            top = max(b["value"] for b in f["bars"])
            icon = lambda b: f'<img src="{(base / b["icon"]).resolve().as_uri()}" style="width:76px;height:76px;border-radius:18px">' if b.get("icon") else ""
            rows = "".join(f'<div class="bl" style="color:{ink};display:flex;align-items:center;gap:22px">{icon(b)}{html.escape(b["label"])}</div><div class="bar" style="width:{max(22, 100 * b["value"] / top):.1f}%;'
                           f'background:{mfill if b.get("hi") else ink};color:{mink if b.get("hi") else field};opacity:{1 if b.get("hi") else .55}">{html.escape(b.get("text", str(b["value"])))}</div>'
                           for b in f["bars"])
            out.append(f'<div class="bars" style="top:{f.get("bars_y", 640)}px">{rows}</div>')
        if f.get("list"):
            def marker(i, t):
                if isinstance(t, dict) and t.get("icon"):   # a Mochi sticker in place of the number
                    return f'<img src="{(base / t["icon"]).resolve().as_uri()}" style="flex:none;width:2.3em;height:2.3em;object-fit:contain">'
                return f'<span style="background:{mfill};color:{mink}">{i}</span>'
            rows = "".join(f'<div class="li" style="color:{ink};align-items:center">{marker(i, t)}{html.escape(t["text"] if isinstance(t, dict) else t)}</div>'
                           for i, t in enumerate(f["list"], 1))
            out.append(f'<div class="ls" style="top:{f.get("list_y", 620)}px;font-size:{f.get("list_size", 44)}px">{rows}</div>')
        if f.get("note"):
            out.append(f'<div class="note" style="top:{f.get("note_y", H - 230)}px;color:{ink}">{html.escape(f["note"])}</div>')
        chip = ("#fff", "#16140f") if field in ("#16140f", "#000", "#0b0b0c") else ("#16140f", "#fff")
        out.append(f'<div class="brand"><span style="background:{chip[0]};color:{chip[1]}">{html.escape(_brand_label())}</span></div>')
    if guide and f.get("sticker"):
        s = f["sticker"]
        out.append(f'<div class="guide" style="top:{s.get("y", 1250)}px">{html.escape(s["kind"].upper())} STICKER: {html.escape(s.get("label", ""))}</div>')
    css = (CSS.replace("__AD__", _sketch_font().as_uri()).replace("__IN__", SANS.as_uri()).replace("__H__", str(H))
           .replace("__BY__", str(BY)).replace("__FY__", str(BY + 10)))
    return f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body style="background:{body}">{"".join(out)}</body></html>'


def render(spec_path: Path, out: Path) -> dict:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    base, chrome = spec_path.resolve().parent, find_chrome()
    canvas = spec.get("canvas", "9x16")
    out.mkdir(parents=True, exist_ok=True)
    clean, prev = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for i, f in enumerate(spec["frames"], 1):
            for guide, dest in ((False, clean), (True, prev)):
                page = Path(tmp) / f"f{i}{'g' if guide else ''}.html"
                page.write_text(frame_html(f, base, guide, canvas), encoding="utf-8")
                png = out / (f"preview-{i:02d}.png" if guide else f"frame-{i:02d}.png")
                subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                                "--force-device-scale-factor=1", "--virtual-time-budget=3000", f"--window-size=1080,{CANVAS[canvas][0]}",
                                f"--screenshot={png}", page.as_uri()], capture_output=True, check=True)
                dest.append(png)
    if shutil.which("magick"):
        subprocess.run(["magick", *map(str, prev), "-resize", "x900", "-bordercolor", "#555", "-border", "6", "+append", str(out / "sheet.jpg")], check=True)
    return {"ok": True, "frames": [str(p) for p in clean], "previews": [str(p) for p in prev], "sheet": str(out / "sheet.jpg")}


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[2] == "--out":
        print(json.dumps(render(Path(sys.argv[1]), Path(sys.argv[3]))))
    else:
        print(__doc__)
        sys.exit(1)
