#!/usr/bin/env python3
"""Cover images for Shorts and Reels: the Short's title in the episode's sketch lettering over a drawing from that Short.

The title lives on the cover, not inside the video (Sid, 2026-10-12). One 1080x1920 PNG per Short, used as the YouTube
Shorts thumbnail, the Reels cover and the TikTok cover. On a page cover the title sits in the empty paper under the
drawing (centre y 1390, inside the 3:4 profile-grid crop); on a face cover it sits above his head.

Background per Short, first match wins:
  cover_frame  [time]  a clean frame of the master near that time, face-cropped like the Short (face Shorts)
  cover_page   name    a clean frame near the end of that page's portrait render
  pages[-1]            the last page the Short shows

Run from the project root:
  python3 make_short_covers.py --slate publish/derivatives/shorts/slate.json [--only s01-not-learning]
Writes publish/derivatives/shorts/<slug>/<slug>--cover.png and a contact sheet of all covers.
"""
from __future__ import annotations

import argparse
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

from tools.packaging.social.social_kit import find_chrome  # noqa: E402
from tools.packaging.cutdowns.assemble_vertical import render_png, probe_size  # noqa: E402
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402


def mark(text: str) -> str:
    return re.sub(r"\*(.+?)\*", r"<span class='hl'>\1</span>", text)


def background(slate: dict, s: dict, root: Path, out: Path) -> Path:
    from tools.motion.runtime.clean_frames import capture, scan

    if s.get("cover_frame") is not None:
        master = root / slate["master"]
        W, H = probe_size(master)
        ch = H // 2 * 2
        cw = round(ch * 9 / 16 / 2) * 2
        cx = float(s.get("face_x", slate.get("face_x", 0.5))) * W
        x0 = int(min(max(cx - cw / 2, 0), W - cw))
        crop = f"crop={cw}:{ch}:{x0}:0"
        at = scan(master, vf=crop).require(float(s["cover_frame"]))
        print(f"{s['slug']}: cover source frame {at:.3f} s", file=sys.stderr)
        capture(master, at, out, vf=f"{crop},scale=1080:1920:flags=lanczos")
        return out
    page = s.get("cover_page") or (s.get("pages") or [None])[-1]
    if not page:
        raise SystemExit(f"{s['slug']}: no cover_frame, cover_page or pages")
    src = root / slate.get("page_renders", "assets/motion/{page}-9x16/renders/{page}-9x16.mp4").format(page=page)
    frames = scan(src)
    at = frames.require(frames.times[-1] - 0.07)
    print(f"{s['slug']}: cover source frame {at:.3f} s", file=sys.stderr)
    capture(src, at, out, vf="scale=1080:1920")
    return out


def build(slate_path: Path, only: str | None = None, queue: Path | None = None) -> list[Path]:
    root = Path.cwd()
    slate = json.loads(slate_path.read_text())
    style_path = root / slate["style"]
    style = json.loads(style_path.read_text())
    font = (style_path.parent / style["font_path"]).resolve().as_uri()
    ink, paper, hl = style.get("ink", "#1d1b18"), style.get("paper", "#fbf8f1"), style.get("highlight", "#d9f99d")
    chrome = find_chrome()
    made = []
    # series numbering from the posting queue: "AI MEMORY · 2/8" written small inside the title card
    numbers, series = {}, ""
    if queue and queue.exists():
        qd = json.loads(queue.read_text())
        series, numbers = qd.get("series", ""), {x["slug"]: x["n"] for x in qd["posts"]}
        total = len(qd["posts"])
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for s in slate["shorts"]:
            if only and s["slug"] != only:
                continue
            bg = background(slate, s, root, work / f"{s['slug']}-bg.png")
            title = s.get("cover_title", s["card"])
            # page covers: the drawing fills y 220-1150, so the title goes in the empty paper under it (inside the 3:4 grid crop);
            # face covers: the title goes above his head
            # page covers: under the drawing; face covers: above his head but inside the 3:4 grid crop (y 240-1680)
            card_y = int(s.get("cover_card_y", 470 if s.get("cover_frame") is not None else 1390))
            # cover_bg_scale < 1 shrinks the drawing toward the top of the grid crop (y 240) to free paper for the card
            # when the page has lettering low down (2026-10-17: the card covered a stamp on two covers)
            scale = float(s.get("cover_bg_scale", 1.0))
            tag = f"<div class='tag'>{series} \u00b7 {numbers[s['slug']]}/{total}</div>" if s["slug"] in numbers else ""
            html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: SKETCH; src: url('{font}'); }}
html, body {{ margin: 0; width: 1080px; height: 1920px; overflow: hidden; }}
body {{ background: {paper}; }}
.bg {{ position: absolute; inset: 0; background: url('{bg.as_uri()}') center/cover; transform: scale({scale}); transform-origin: 50% 240px; }}
.card {{ position: absolute; left: 50%; top: {card_y}px; transform: translate(-50%, -50%) rotate(-1.5deg); width: max-content; max-width: 900px;
  text-wrap: balance; background: {paper}; border: 6px solid {ink}; border-radius: 18px; padding: 34px 48px 26px; color: {ink};
  font: 400 104px/1.08 SKETCH; text-transform: uppercase; letter-spacing: 4px; text-align: center; box-shadow: 12px 14px 0 rgba(29,27,24,.2); }}
.tag {{ font: 400 40px/1 SKETCH; letter-spacing: 4px; color: #6b655c; margin-top: 18px; }}
.hl {{ background: linear-gradient(transparent 30%, {hl} 30%, {hl} 92%, transparent 92%); padding: 0 12px; }}
</style></head><body><div class="bg"></div><div class="card">{mark(title)}{tag}</div></body></html>"""
            out = slate_path.resolve().parent / s["slug"] / f"{s['slug']}--cover.png"
            png = render_png(chrome, html, work / f"{s['slug']}-cover.png")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(png), "-vf", "format=rgb24", str(out)], check=True)
            made.append(out)
            print(out.relative_to(root))
    if len(made) > 1:
        sheet = slate_path.resolve().parent / "covers-contact-sheet.png"
        ins = [x for p in made for x in ("-i", str(p))]
        subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex",
                        "".join(f"[{i}]scale=270:-1[c{i}];" for i in range(len(made))) + "".join(f"[c{i}]" for i in range(len(made))) + f"hstack={len(made)}",
                        str(sheet)], check=True)
        print(sheet.relative_to(root))
    return made


def main() -> int:
    reexec_in_workspace_venv("numpy")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slate", required=True, type=Path)
    ap.add_argument("--only")
    ap.add_argument("--queue", type=Path, help="posting-queue.json; adds the series number to each cover")
    a = ap.parse_args()
    build(a.slate, a.only, a.queue)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
