#!/usr/bin/env python3
"""Snapshot photo burst: a run of real photos taken "with a camera" and piled up as prints (HyperFrames, local render).

    snapshot_burst.py <spec.json> <work-dir> <out.mov>

spec: {"photos": [{"path": "/abs/photo.jpg", "stamp": "'26 5 8", "pos": "50% 50%"}, ...],
       "first": 2.2, "each": 1.6, "sfx": {"focus": file, "shutter": file, "land": file}, "levels": {"focus": -18, ...}}
Look (approved by Sid 2026-10-12, "Snapshot"): the first photo fills the frame under a viewfinder (corner brackets, focus
box locks with a tick); every photo then gets a hard white flash (2 frames white + 4-frame fade) with a shutter sound,
shrinks into a bordered print and lands on the pile with a small bump and a paper sound; older prints dim and lose
their date stamp. Portrait photos become portrait prints. "pos" is the CSS object-position for a print's crop;
"aspect" (width/height) overrides the print shape, e.g. to crop something off a photo's edge.
Photos are downsized into <work-dir>/assets (read-only on the source). Output: ProRes 422 HQ 29.97 with the SFX as its
sync sound (levels relative to full scale; the edit's master pass sets loudness). Needs Pillow (workspace .venv), ffmpeg, npx.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from PIL import Image, ImageOps

from tools.motion.runtime.gsap_resolver import resolve_gsap_script

spec_path, d, out = sys.argv[1], sys.argv[2], sys.argv[3]
S = json.load(open(spec_path))
explicit_gsap = S.get("gsap")
gsap_src_tag = '<script src="assets/gsap.min.js"></script>'
if explicit_gsap:
    gsap_path = Path(explicit_gsap)
else:
    gsap_path, gsap_source = resolve_gsap_script([Path(d), Path(spec_path).resolve().parent, Path.cwd()], allow_cdn=bool(S.get("gsap_cdn")))
    if gsap_path is None:
        gsap_src_tag = f'<script src="{gsap_source}"></script>'
first, each = float(S.get("first", 2.2)), float(S.get("each", 1.6))
ph = S["photos"]
n = len(ph)
T = round(first + each * (n - 1), 3)
os.makedirs(f"{d}/assets", exist_ok=True)
os.makedirs(f"{d}/renders", exist_ok=True)
if gsap_path is not None:
    shutil.copy(gsap_path, f"{d}/assets/gsap.min.js")
dims = []
for i, p in enumerate(ph):
    dst = f"{d}/assets/p{i}.jpg"
    if not os.path.exists(dst):
        im = ImageOps.exif_transpose(Image.open(p["path"]))     # iPhone photos store rotation in EXIF
        im.thumbnail((2000, 2000))
        im.convert("RGB").save(dst, quality=88)
    dims.append(Image.open(dst).size)
json.dump({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json", "paths": {"assets": "assets"}}, open(f"{d}/hyperframes.json", "w"))
json.dump({"name": os.path.basename(d.rstrip("/")), "private": True, "type": "module"}, open(f"{d}/package.json", "w"))

ROT = [-3.0, 2.2, -1.4, 2.8, -2.2, 1.6, -2.6, 1.2]
OFF = [(-40, 10), (35, -15), (-15, 20), (30, 5), (-30, -10), (20, 15), (-10, -20), (40, 0)]
PH_H = 846
prints, starts = [], []
for i, (p, (w, h)) in enumerate(zip(ph, dims)):
    ar = float(p.get("aspect", w / h))       # a narrower "aspect" than the photo crops its sides (with "pos")
    pw, phh = (1240, PH_H) if ar >= 1.2 else (round(PH_H * max(ar, 0.62)), PH_H)
    prints.append(f'        <div class="pr" id="p{i}" style="width:{pw}px;height:{phh}px;margin:-{phh // 2}px 0 0 -{pw // 2}px" '
                  f'data-layout-allow-overlap="prints pile up on purpose" data-layout-allow-occlusion="older prints sit under newer ones">'
                  f'<img src="assets/p{i}.jpg" style="object-position:{p.get("pos", "50% 50%")}"/><div class="stamp">{p.get("stamp", "")}</div></div>')
    starts.append(0.0 if i == 0 else round(first + each * (i - 1), 3))
html = f"""<!doctype html>
<html lang="en" data-resolution="landscape">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    {gsap_src_tag}
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1920px; height: 1080px; overflow: hidden; background: #000; }}
      #root {{ position: relative; width: 1920px; height: 1080px; overflow: hidden; background: #000; }}
      #shake {{ position: absolute; inset: 0; }}
      .bgp {{ position: absolute; inset: -80px; background-size: cover; background-position: center; filter: blur(36px) brightness(.45) saturate(.9); opacity: 0; }}
      .pr {{ position: absolute; left: 50%; top: 50%; padding: 16px; background: #fbfaf6;
             box-shadow: 0 30px 70px rgba(0,0,0,.55), 0 3px 8px rgba(0,0,0,.35); opacity: 0; transform-origin: 50% 50%; }}
      .pr img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
      .stamp {{ position: absolute; right: 44px; bottom: 40px; font: 700 38px/1 "Menlo", monospace; letter-spacing: 4px; color: #ff9a2e;
               text-shadow: 0 0 2px rgba(0,0,0,.85), 0 1px 3px rgba(0,0,0,.7), 0 0 10px rgba(255,110,10,.6); opacity: .92; }}
      #full {{ position: absolute; inset: 0; opacity: 0; overflow: hidden; }}
      #full .fb {{ position: absolute; inset: -80px; background: url(assets/p0.jpg) center/cover; filter: blur(36px) brightness(.5); }}
      #full img {{ position: absolute; inset: 0; width: 1920px; height: 1080px; object-fit: {"cover" if dims[0][0] / dims[0][1] >= 1.2 else "contain"}; transform-origin: 50% 50%; }}
      #vf {{ position: absolute; inset: 0; opacity: 0; pointer-events: none; }}
      .br {{ position: absolute; width: 120px; height: 120px; border: 0 solid rgba(255,255,255,.92); }}
      .tl {{ left: 90px; top: 80px; border-left-width: 5px; border-top-width: 5px; }}
      .tr {{ right: 90px; top: 80px; border-right-width: 5px; border-top-width: 5px; }}
      .bl {{ left: 90px; bottom: 80px; border-left-width: 5px; border-bottom-width: 5px; }}
      .brr {{ right: 90px; bottom: 80px; border-right-width: 5px; border-bottom-width: 5px; }}
      #focus {{ position: absolute; left: 50%; top: 46%; width: 230px; height: 160px; margin: -80px 0 0 -115px; border: 4px solid rgba(255,255,255,.95); border-radius: 6px; }}
      #flash {{ position: absolute; inset: 0; background: #fff; opacity: 0; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{T}" data-width="1920" data-height="1080">
      <div id="stage" class="clip" data-start="0" data-duration="{T}" data-track-index="0">
        <div id="shake">
{chr(10).join(f'          <div class="bgp" id="b{i}" style="background-image:url(assets/p{i}.jpg)"></div>' for i in range(n))}
{chr(10).join(prints)}
        </div>
        <div id="full"><div class="fb"></div><img src="assets/p0.jpg" style="object-position:{ph[0].get("pos", "50% 50%")}"/></div>
        <div id="vf"><div class="br tl"></div><div class="br tr"></div><div class="br bl"></div><div class="br brr"></div><div id="focus"></div></div>
        <div id="flash"></div>
      </div>
    </div>
    <script>
      const N = {n}, ST = {json.dumps(starts)}, ROT = {json.dumps(ROT)}, OFF = {json.dumps(OFF)}, F = 1 / 29.97, END = {T};
      const VF = Math.min(0.5, {first} * 0.24), tl = gsap.timeline({{ paused: true }});
      tl.set("#full", {{ opacity: 1 }}, 0); tl.set("#full", {{ opacity: 0 }}, VF + 2 * F);
      tl.fromTo("#full img", {{ scale: 1.06, x: -8, y: 4 }}, {{ scale: 1.03, x: 6, y: -3, duration: VF, ease: "sine.inOut", immediateRender: false }}, 0);
      tl.set("#vf", {{ opacity: 1 }}, 0); tl.set("#vf", {{ opacity: 0 }}, VF);
      tl.fromTo("#focus", {{ scale: 1.35 }}, {{ scale: 1, duration: VF * 0.6, ease: "expo.out", immediateRender: false }}, 0);
      tl.to("#focus", {{ borderColor: "rgba(120,255,140,.98)", duration: 0.01 }}, VF * 0.65);
      for (let i = 0; i < N; i++) {{
        const shot = i === 0 ? VF : ST[i], hold = (i + 1 < N ? ST[i + 1] : END) - shot - 0.42, r = ROT[i % ROT.length], o = OFF[i % OFF.length];
        tl.set("#flash", {{ opacity: 1 }}, shot); tl.to("#flash", {{ opacity: 0, duration: 4 * F, ease: "power1.out" }}, shot + 2 * F);
        tl.set(["#b" + i, "#p" + i], {{ opacity: 1 }}, shot);
        if (i > 0) {{ tl.set("#b" + (i - 1), {{ opacity: 0 }}, shot);
          tl.to("#p" + (i - 1), {{ filter: "brightness(.82)", duration: 0.3 }}, shot + 0.2);
          tl.to("#p" + (i - 1) + " .stamp", {{ opacity: 0, duration: 0.2 }}, shot); }}
        tl.fromTo("#p" + i, {{ scale: 1.55, rotation: 0, x: 0, y: 0 }},
                  {{ scale: 1, rotation: r, x: o[0], y: o[1], duration: 0.42, ease: "power3.out", immediateRender: false }}, shot);
        tl.fromTo("#shake", {{ x: 0, y: 0 }}, {{ keyframes: [{{ x: 0, y: 7, duration: 2 * F }}, {{ x: -3, y: -3, duration: 2 * F }}, {{ x: 0, y: 0, duration: 3 * F }}], immediateRender: false }}, shot + 0.36);
        tl.to("#p" + i, {{ scale: 1.025, duration: Math.max(0.1, hold), ease: "none" }}, shot + 0.42);
      }}
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""
open(f"{d}/index.html", "w").write(html)
pic = f"{d}/renders/picture.mp4"
subprocess.run(["npx", "--yes", "hyperframes@0.8.124", "render", "-o", "renders/picture.mp4"], cwd=d, check=True, capture_output=True)
vf = min(0.5, first * 0.24)
shots = [vf] + starts[1:]
hits = []
sfx, lv = S.get("sfx", {}), {"focus": -18, "shutter": -8, "land": -14, **S.get("levels", {})}
if sfx.get("focus"):
    hits.append((sfx["focus"], vf * 0.65, lv["focus"]))
for s in shots:
    if sfx.get("shutter"):
        hits.append((sfx["shutter"], s, lv["shutter"]))
    if sfx.get("land"):
        hits.append((sfx["land"], s + 0.36, lv["land"]))
ins, fc, mix = [], "", ""
for k, (f, t, db) in enumerate(hits):
    ins += ["-i", f]
    ms = int(t * 1000)
    fc += f"[{k + 2}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms},volume={db}dB[s{k}];"
    mix += f"[s{k}]"
fc += f"[1:a]{mix}amix=inputs={len(hits) + 1}:normalize=0,atrim=0:{T}[a]"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", pic, "-f", "lavfi", "-t", str(T), "-i", "anullsrc=r=48000:cl=stereo", *ins,
                "-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-vf", "fps=30000/1001", "-c:v", "prores_ks", "-profile:v", "3",
                "-pix_fmt", "yuv422p10le", "-c:a", "pcm_s16le", "-t", str(T), out], check=True)
print(json.dumps({"out": out, "seconds": T, "photos": n, "shots_s": [round(s, 3) for s in shots]}))
