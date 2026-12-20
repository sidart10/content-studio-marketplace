#!/usr/bin/env python3
"""Animated editorial title overlays (Newsreader + Inter, the channel's own fonts) as transparent ProRes 4444 files.

    editorial_titles.py <spec.json> <work-dir>

Writes <work-dir>/<id>.mov (30 fps ProRes 4444 with alpha; Resolve conforms it on a 29.97 timeline).
GSAP is resolved lazily at render time via tools.motion.runtime.gsap_resolver.resolve_gsap_script().
"""
from __future__ import annotations

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import json
import os
import shutil
import subprocess
import sys

from tools.shared.paths import engine_root

CSS = """
  @font-face { font-family: "Newsreader"; src: url("assets/Newsreader-Variable.ttf"); font-weight: 200 800; font-display: block; }
  @font-face { font-family: "Inter"; src: url("assets/Inter-Variable.ttf"); font-weight: 100 900; font-display: block; }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  html, body { width: 1920px; height: 1080px; overflow: hidden; background: transparent; }
  #root { position: relative; width: 1920px; height: 1080px; overflow: hidden; }
  .shade { position: absolute; inset: 0; opacity: 0; }
  .blk { position: absolute; left: 130px; color: #fff; text-shadow: 0 3px 14px rgba(0,0,0,.45); }
  .eye { font: 600 32px/1 "Inter"; letter-spacing: .28em; text-transform: uppercase; }
  .big { font-family: "Newsreader"; font-weight: 560; font-variation-settings: "opsz" 72; line-height: .95; letter-spacing: -.01em; }
  .sub { font: 500 28px/1 "Inter"; letter-spacing: .25em; color: #ececec; text-transform: uppercase; }
  .rule { height: 3px; width: 200px; background: #fff; transform-origin: 0 50%; box-shadow: 0 2px 8px rgba(0,0,0,.35); }
"""


def _kit_dir() -> str:
    return str(engine_root() / "tools/editing/legacy/remotion/public/fonts")


def __getattr__(name: str):
    if name == "KIT":
        return _kit_dir()
    raise AttributeError(name)


def body(t):
    k = t["kind"]
    shade = ('<div class="shade" style="background:linear-gradient(180deg,transparent 42%,rgba(0,0,0,.62) 100%)"></div>' if k != "name"
             else '<div class="shade" style="background:linear-gradient(180deg,transparent 62%,rgba(0,0,0,.55) 100%)"></div>')
    if k == "title":
        txt = t["title"].replace("\n", "<br>")
        return shade + f'''<div class="blk" style="bottom:150px"><div class="eye a">{t["eyebrow"]}</div>
          <div class="big a" style="font-size:{t.get('size', 190)}px;margin-top:22px">{txt}</div></div>'''
    if k == "day" and t.get("pos") == "top":
        return ('<div class="shade" style="background:linear-gradient(0deg,transparent 55%,rgba(0,0,0,.6) 100%)"></div>'
                + f'''<div class="blk" style="top:90px"><div class="eye a">{t["eyebrow"]}</div><div class="rule" style="margin:16px 0 18px"></div>
          <div class="big a" style="font-size:130px">{t["title"]}</div><div class="sub a" style="margin-top:28px">{t["sub"]}</div></div>''')
    if k == "day":
        return shade + f'''<div class="blk" style="bottom:150px"><div class="eye a">{t["eyebrow"]}</div><div class="rule" style="margin:16px 0 18px"></div>
          <div class="big a" style="font-size:160px">{t["title"]}</div><div class="sub a" style="margin-top:34px">{t["sub"]}</div></div>'''
    if k == "name":
        return shade + f'''<div class="blk" style="bottom:96px"><div class="rule" style="width:80px;margin-bottom:16px"></div>
          <div class="big a" style="font-size:96px">{t["title"]}</div><div class="sub a" style="font-size:26px;margin-top:20px">{t["sub"]}</div></div>'''
    if k == "end":
        sub = f'<div class="sub a" style="margin-top:48px;font-size:40px">{t["sub"]}</div>' if t.get("sub") else ""
        return f'''<div style="position:absolute;inset:0;background:#000"></div><div class="blk" style="left:0;right:0;top:430px;text-align:center">
          <div class="big a" style="font-size:150px">{t["title"]}</div>{sub}</div>'''
    raise SystemExit(f"unknown kind {k}")


def main(argv: list[str] | None = None) -> int:
    from tools.motion.runtime.gsap_resolver import resolve_gsap_script

    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        raise SystemExit("Usage: editorial_titles.py <spec.json> <work-dir>")
    spec_path, work_dir = args
    with open(spec_path, encoding="utf-8") as fh:
        spec = json.load(fh)
    kit = _kit_dir()
    gsap_path, gsap_source = resolve_gsap_script()
    os.makedirs(work_dir, exist_ok=True)
    for t in spec["titles"]:
        d = os.path.join(work_dir, t["id"])
        os.makedirs(f"{d}/assets", exist_ok=True)
        for f in ("Newsreader-Variable.ttf", "Inter-Variable.ttf"):
            shutil.copy(os.path.join(kit, f), f"{d}/assets/{f}")
        if gsap_path is not None:
            shutil.copy(str(gsap_path), f"{d}/assets/gsap.min.js")
            gsap_src_attr = "assets/gsap.min.js"
        else:
            gsap_src_attr = gsap_source
        T = float(t["seconds"])
        html = f"""<!doctype html><html lang="en" data-resolution="landscape"><head><meta charset="UTF-8" />
<meta name="viewport" content="width=1920, height=1080" /><script src="{gsap_src_attr}"></script><style>{CSS}</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{T}" data-width="1920" data-height="1080">
  <div id="stage" class="clip" data-start="0" data-duration="{T}" data-track-index="0">{body(t)}</div></div>
<script>
  const T = {T}, tl = gsap.timeline({{ paused: true }}), END = {json.dumps(t["kind"] == "end")};
  tl.set(".a", {{ opacity: 0, y: 24 }}, 0); tl.set(".rule", {{ scaleX: 0 }}, 0); tl.set(".shade", {{ opacity: 0 }}, 0);
  tl.to(".shade", {{ opacity: 1, duration: 0.5, ease: "sine.out" }}, 0);
  tl.to(".rule", {{ scaleX: 1, duration: 0.5, ease: "power3.out" }}, 0.15);
  tl.to(".a", {{ opacity: 1, y: 0, duration: 0.6, ease: "power3.out", stagger: 0.12 }}, 0.1);
  if (!END) tl.to(["#stage"], {{ opacity: 0, duration: 0.4, ease: "sine.in" }}, T - 0.45);
  window.__timelines = window.__timelines || {{}}; window.__timelines["main"] = tl; tl.seek(0);
</script></body></html>"""
        with open(f"{d}/index.html", "w", encoding="utf-8") as fh:
            fh.write(html)
        with open(f"{d}/hyperframes.json", "w", encoding="utf-8") as fh:
            json.dump({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json", "paths": {"assets": "assets"}}, fh)
        with open(f"{d}/package.json", "w", encoding="utf-8") as fh:
            json.dump({"name": f"title-{t['id']}", "private": True, "type": "module"}, fh)
        subprocess.run(["npx", "--yes", "hyperframes@0.8.124", "render", "--format", "mov", "-o", "renders/raw.mov"], cwd=d, check=True, capture_output=True)
        out = os.path.join(work_dir, f"{t['id']}.mov")
        shutil.copy(f"{d}/renders/raw.mov", out)
        print(json.dumps({"id": t["id"], "out": out, "seconds": T}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
