#!/usr/bin/env python3
"""Make a free X Article cover (1500x600, 5:2): a short headline over one true image, in Sid's profile identity.

    article_cover.py --title "Claude edits my videos|inside DaVinci Resolve" --kicker "The full setup" \
                     --image media/resolve-node-tree.png [--focus 28] --out media/cover-1500x600.png
    article_cover.py --self-test

`|` in the title breaks the line. The image fills a rounded strip under the headline; --focus is the vertical crop
point in percent (0 top, 100 bottom) so the part that matters stays in view. The accent colour and the name typeface
are read from the brand's "Profile identity" table (<brand>/DESIGN.md), never
copied here. Renders an HTML page with Chrome headless (the font loads from Google Fonts). A generated cover is the
other route: it is paid, so it needs Sid's OK first. Look the cover over before using it (labels cut off by the crop
were the first fix on 2026-10-21).
"""

from __future__ import annotations

import argparse
import base64
import html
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

from tools.shared.workspace_layout import creator_profile, resolve_layout
from tools.packaging.social.social_kit import find_chrome


def _default_design() -> Path:
    return resolve_layout().brand_dir / "DESIGN.md"


def _default_name() -> str:
    profile = creator_profile()
    return str(profile.get("name") or profile.get("brand_name") or "")


def __getattr__(name: str):
    if name == "ROOT":
        return resolve_layout().workspace_root
    if name == "DESIGN":
        return _default_design()
    if name == "CHROME":
        return find_chrome()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def brand(design: Path | None = None) -> dict:
    design = _default_design() if design is None else design
    text = design.read_text(encoding="utf-8")
    colour = re.search(r"\|\s*Colour\s*\|[^|]*?`(#[0-9A-Fa-f]{6})`", text)
    font = re.search(r"\|\s*Name\s*\|[^|]*?\*\*([^*]+)\*\*", text)
    if not colour or not font:
        raise SystemExit(f"could not read the accent colour and name font from {design} (Profile identity table)")
    return {"accent": colour.group(1), "font": font.group(1).strip()}


def page(title: str, kicker: str, name: str, image: Path | None, focus: int, b: dict) -> str:
    fam = b["font"].replace(" ", "+")
    lines = "<br>".join(html.escape(p.strip()) for p in title.split("|"))
    strip = ""
    if image:
        uri = f"data:image/{image.suffix.lstrip('.').replace('jpg', 'jpeg')};base64," + base64.b64encode(image.read_bytes()).decode()
        strip = f'<div class="strip"><img src="{uri}" style="object-position:center {focus}%"></div>'
    return f"""<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family={fam}:wght@500;800&display=block" rel="stylesheet">
<style>
html,body{{margin:0;width:1500px;height:600px;background:#0b0b0c;overflow:hidden}}
.w{{position:relative;width:1500px;height:600px;font-family:'{b["font"]}',sans-serif;color:#f4f4f5}}
.k{{position:absolute;left:80px;top:78px;font-weight:800;font-size:26px;letter-spacing:.14em;color:{b["accent"]};text-transform:uppercase}}
.n{{position:absolute;right:80px;top:84px;font-weight:500;font-size:22px;color:#a1a1aa}}
h1{{position:absolute;left:80px;top:120px;margin:0;width:1340px;font-weight:800;font-size:84px;line-height:1.02;letter-spacing:-.02em}}
.strip{{position:absolute;left:80px;right:80px;bottom:60px;height:190px;border-radius:14px;overflow:hidden;border:1px solid #2a2a2e;background:#1f1f22}}
.strip img{{width:100%;height:100%;object-fit:cover}}
</style></head><body><div class="w"><div class="k">{html.escape(kicker)}</div><div class="n">{html.escape(name)}</div>
<h1>{lines}</h1>{strip}</div></body></html>"""


def render(html_text: str, out: Path) -> None:
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "cover.html"
        src.write_text(html_text, encoding="utf-8")
        subprocess.run([find_chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1500,600",
                        "--virtual-time-budget=4000", f"--screenshot={out}", src.as_uri()],
                       check=True, capture_output=True, timeout=90)


def self_test() -> int:
    b = brand()
    p = page("One|Two", "Kick", "Creator Name", None, 30, b)
    checks = {"accent read": bool(re.fullmatch(r"#[0-9A-Fa-f]{6}", b["accent"])), "font read": bool(b["font"]),
              "title lines": "One<br>Two" in p, "accent used": b["accent"] in p, "chrome present": Path(find_chrome()).exists()}
    print(json.dumps({"ok": all(checks.values()), "brand": b, "checks": checks}, indent=1))
    return 0 if all(checks.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--title")
    ap.add_argument("--kicker", default="The full setup")
    ap.add_argument("--name", default=None)
    ap.add_argument("--image", type=Path)
    ap.add_argument("--focus", type=int, default=30)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.title or not a.out:
        ap.error("--title and --out are required")
    render(page(a.title, a.kicker, a.name or _default_name(), a.image, a.focus, brand()), a.out)
    print(json.dumps({"ok": a.out.is_file(), "out": str(a.out), "size": [1500, 600]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
