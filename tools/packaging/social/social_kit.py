"""Shared kit for social images (carousels, quote cards, single diagrams).

The episode owns its look: pass the path to the episode's `publish/social/build/style.json`.
Slides are plain HTML rendered locally with Chrome, so text is exact and nothing is billed.

    from tools.packaging.social.social_kit import Kit
    kit = Kit("<episode>/publish/social/build/style.json")
    kit.render_set(slides, "<episode>/publish/social/carousels/<slug>", "slide", pdf_name="<slug>")

style.json keys:
    paper, dots (or null), ink, muted, accent, highlight, blocked: colors
    font_path: local font file for all lettering (must be licensed for this use)
    uppercase: true/false
    object_dirs: {"name": "<dir of drawn objects>", ...}   referenced as kit.o("name", "file.png")
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from pathlib import Path

CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/opt/pw-browsers/chromium",
    "google-chrome",
    "chromium",
)
W, H = 1080, 1350


def find_chrome() -> str:
    for candidate in CHROME_CANDIDATES:
        if os.path.isfile(candidate) or shutil.which(candidate):
            return candidate
    raise SystemExit("No Chrome or Chromium found for local rendering.")


class Kit:
    def __init__(self, style_path: str | Path, extra_css: str = ""):
        self.extra_css = extra_css
        self.style_path = Path(style_path).resolve()
        self.s = json.loads(self.style_path.read_text(encoding="utf-8"))
        base = self.style_path.parent
        self.font = (base / self.s["font_path"]).resolve()
        self.objects = {k: (base / v).resolve() for k, v in self.s.get("object_dirs", {}).items()}
        self.chrome = find_chrome()
        # Chromium refuses to run as root (cloud sessions) without --no-sandbox.
        self.chrome_flags = ["--no-sandbox"] if hasattr(os, "geteuid") and os.geteuid() == 0 else []

    # ---------- building blocks ----------
    def base(self, group: str) -> str:
        """file:// URI of an object folder, for f"{kit.base('set')}/chip.png" style references."""
        return self.objects[group].as_uri()

    def o(self, group: str, name: str) -> str:
        path = self.objects[group] / name
        if not path.is_file():
            raise FileNotFoundError(path)
        return path.as_uri()

    def css(self) -> str:
        s = self.s
        dots = (f"background-image: radial-gradient({s['dots']} 1.7px, transparent 1.9px); background-size:32px 32px; background-position:16px 16px;"
                if s.get("dots") else "")
        case = "uppercase" if s.get("uppercase", True) else "none"
        return f"""
@font-face {{ font-family: KIT; src: url('{self.font.as_uri()}'); }}
@page {{ size: {W}px {H}px; margin: 0; }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
.slide {{ width:{W}px; height:{H}px; position:relative; overflow:hidden; page-break-after:always;
  background-color:{s['paper']}; {dots} font-family: KIT; color:{s['ink']}; text-transform:{case}; }}
.kick {{ position:absolute; top:72px; left:84px; font-size:34px; color:{s['muted']}; letter-spacing:.04em; }}
.title {{ position:absolute; left:84px; right:84px; top:130px; font-size:76px; line-height:1.12; }}
.hl {{ background: linear-gradient(transparent 18%, {s['highlight']} 18%, {s['highlight']} 88%, transparent 88%); padding:0 6px; }}
.sub {{ font-size:42px; line-height:1.25; color:{s['muted']}; }}
.lab {{ position:absolute; font-size:46px; line-height:1.15; }}
.lab.s {{ font-size:40px; line-height:1.3; color:{s['muted']}; }}
.obj {{ position:absolute; mix-blend-mode:multiply; filter: brightness(1.06) contrast(1.04); }}
.foot {{ position:absolute; left:84px; right:84px; bottom:56px; display:flex; justify-content:space-between; font-size:34px; color:{s['muted']}; }}
.foot .sw {{ color:{s['accent']}; }}
.num {{ width:52px; height:52px; border:3px solid {s['ink']}; border-radius:50%; display:flex; align-items:center; justify-content:center; font-size:30px; background:{s['paper']}; flex:none; }}
svg {{ position:absolute; overflow:visible; left:0; top:0; }}
.ink {{ fill:none; stroke:{s['ink']}; stroke-width:4; stroke-linecap:round; }}
.no {{ fill:none; stroke:{s['blocked']}; stroke-width:5; stroke-dasharray:14 12; stroke-linecap:round; }}
""" + self.extra_css

    def foot(self, i: int, n: int, byline: str) -> str:
        if n <= 1:
            return f'<div class="foot"><span>{byline}</span></div>'
        sw = '<span class="sw">swipe →</span>' if i < n else ''
        return f'<div class="foot"><span>{byline} · {i}/{n}</span>{sw}</div>'

    def arrow(self, x1, y1, cx, cy, x2, y2, cls="ink") -> str:
        a = math.atan2(y2 - cy, x2 - cx); h = 26
        p1 = (x2 - h * math.cos(a - 0.45), y2 - h * math.sin(a - 0.45))
        p2 = (x2 - h * math.cos(a + 0.45), y2 - h * math.sin(a + 0.45))
        col = self.s["blocked"] if cls == "no" else self.s["ink"]
        return (f'<svg width="{W}" height="{H}"><path class="{cls}" d="M{x1},{y1} Q{cx},{cy} {x2},{y2}"/>'
                f'<path d="M{p1[0]:.0f},{p1[1]:.0f} L{x2},{y2} L{p2[0]:.0f},{p2[1]:.0f}" style="fill:none;stroke:{col};stroke-width:5;stroke-linecap:round;stroke-linejoin:round"/></svg>')

    def cross(self, x, y) -> str:
        return (f'<svg width="{W}" height="{H}"><path d="M{x-26},{y-26} L{x+26},{y+26} M{x+26},{y-26} L{x-26},{y+26}" '
                f'style="stroke:{self.s["blocked"]};stroke-width:8;stroke-linecap:round"/></svg>')

    def obj(self, src: str, x, y, w) -> str:
        return f'<img class="obj" src="{src}" style="left:{x}px;top:{y}px;width:{w}px">'

    def sheet(self, x, y, title, lines=4, fill=None, rot=-4, w=150, h=190) -> str:
        fill = fill or self.s["paper"]; ink = self.s["ink"]
        ls = ''.join(f'<path d="M18,{70+k*30} Q{w/2},{66+k*30} {w-22},{70+k*30}" style="fill:none;stroke:{ink};stroke-width:3;stroke-linecap:round"/>' for k in range(lines))
        return (f'<svg width="{W}" height="{H}"><g transform="translate({x},{y}) rotate({rot})"><rect x="0" y="0" width="{w}" height="{h}" rx="6" style="fill:{fill};stroke:{ink};stroke-width:4"/>'
                f'<text x="16" y="42" style="font:28px KIT;fill:{ink}">{title}</text>{ls}</g></svg>')

    def sticky(self, x, y, text, rot=3, fill=None, w=300, h=200, size=40) -> str:
        fill = fill or self.s["highlight"]
        return (f'<div style="position:absolute;left:{x}px;top:{y}px;width:{w}px;height:{h}px;background:{fill};border:3px solid {self.s["ink"]};'
                f'transform:rotate({rot}deg);display:flex;align-items:center;justify-content:center;text-align:center;font-size:{size}px;padding:16px">{text}</div>')

    # ---------- rendering ----------
    def _head(self) -> str:
        return f'<!doctype html><html><head><meta charset="utf-8"><style>{self.css()}</style></head><body>'

    def _shot(self, html_path: Path, png_path: Path) -> None:
        # Newer headless Chromium on Linux gives a page shorter than the window (1263px for a
        # 1350px window), clipping the footer. Shoot a taller window and crop back to W x H.
        raw = png_path.with_name(png_path.stem + ".raw.png")
        subprocess.run([self.chrome, *self.chrome_flags, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                        "--force-device-scale-factor=1", f"--window-size={W},{H + 200}", f"--screenshot={raw}", html_path.as_uri()],
                       capture_output=True, check=False)
        if not raw.is_file():
            raise SystemExit(f"Render failed: {png_path}")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-vf", f"crop={W}:{H}:0:0", str(png_path)], check=True)
        raw.unlink()

    def render_set(self, slides: list[str], out_dir: str | Path, prefix: str, pdf_name: str | None = None) -> list[Path]:
        """Render slides to out_dir/png/<prefix>-NN.png, an optional PDF, and a contact sheet.
        HTML sources go to out_dir/source/ (git-ignored is fine; they are rebuilt from build scripts)."""
        out = Path(out_dir); src = out / "source"; png = out / "png"
        src.mkdir(parents=True, exist_ok=True); png.mkdir(parents=True, exist_ok=True)
        for old in png.glob(f"{prefix}-*.png"):
            old.unlink()
        head = self._head(); pngs = []
        for i, body in enumerate(slides, 1):
            h = src / f"{prefix}-{i:02d}.html"; p = png / f"{prefix}-{i:02d}.png"
            h.write_text(head + body + "</body></html>", encoding="utf-8")
            self._shot(h, p); pngs.append(p)
        if pdf_name:
            allh = src / "all.html"; allh.write_text(head + "".join(slides) + "</body></html>", encoding="utf-8")
            subprocess.run([self.chrome, *self.chrome_flags, "--headless=new", "--disable-gpu", "--allow-file-access-from-files", "--no-pdf-header-footer",
                            f"--print-to-pdf={out / (pdf_name + '.pdf')}", allh.as_uri()], capture_output=True, check=False)
        cols = min(5, len(pngs)); rows = math.ceil(len(pngs) / cols)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(png / f"{prefix}-%02d.png"), "-vf",
                        f"scale=432:540,tile={cols}x{rows}:padding=8:color=0x666666", "-frames:v", "1", str(out / "contact-sheet.png")], check=True)
        return pngs
