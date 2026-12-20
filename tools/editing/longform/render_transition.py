#!/usr/bin/env python3
"""Render one designed transition between two shots as a short opaque clip that sits over the cut on its own track.

    render_transition.py <kind> <a_path> <a_end_s> <b_path> <b_start_s> <out.mov> [--work DIR]

kind:  leak  light leak blooms over a 0.4 s dissolve (day changes)          pre 0.6 s, post 0.7 s
       whip  both shots smear sideways with motion blur (location changes)  pre 0.25 s, post 0.35 s
       push  zoom through the outgoing shot into the next (energy beats)    pre 0.3 s, post 0.4 s
The segment covers [cut - pre, cut + post]: A's own frames up to (and a little past) its out point, B's frames from a
little before its in point, so it lines up exactly with the shots on V1 at both ends. Missing handles (a photo burst
that starts at 0, a shot at the end of its file) are filled by holding the first or last frame. Picture only; the
sound stays on the clips underneath (add a whoosh or J-cut separately). Output: ProRes 422 HQ, 29.97 fps.
Prints {"pre": s, "post": s, "out": path}. Needs npx (HyperFrames 0.8.124) and ffmpeg.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import json
import os
import shutil
import subprocess

ap = argparse.ArgumentParser()
ap.add_argument("kind", choices=["leak", "whip", "push"])
ap.add_argument("a"); ap.add_argument("a_end", type=float); ap.add_argument("b"); ap.add_argument("b_start", type=float)
ap.add_argument("out"); ap.add_argument("--work")
ap.add_argument("--a-vf", default="", help="ffmpeg filter applied to the outgoing shot before the move (e.g. its grade)")
ap.add_argument("--b-vf", default="", help="same for the incoming shot")
a = ap.parse_args()
PRE, POST = {"leak": (0.6, 0.7), "whip": (0.25, 0.35), "push": (0.3, 0.4)}[a.kind]
T = round(PRE + POST, 3)
W = a.work or os.path.splitext(a.out)[0] + "-work"
os.makedirs(f"{W}/assets", exist_ok=True)
from tools.motion.runtime.gsap_resolver import resolve_gsap
_gsap_path, _ = resolve_gsap()
if _gsap_path is not None:
    shutil.copy(_gsap_path, f"{W}/assets/gsap.min.js")
dur = lambda f: float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f], capture_output=True, text=True).stdout)


def window(src, start, out, grade=""):
    """src frames for [start, start + T], holding the first/last frame where the file has none; `grade` (an ffmpeg filter
    chain) is applied after scaling, so a graded cut can carry transitions built from graded pictures."""
    D = dur(src)
    s0, lead = max(0.0, start), max(0.0, -start)
    tail = max(0.0, start + T - D)
    vf = f"scale=1920:1080,{grade + ',' if grade else ''}fps=30000/1001,tpad=start_duration={lead:.3f}:start_mode=clone:stop_duration={tail + 0.1:.3f}:stop_mode=clone"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{s0:.3f}", "-i", src, "-t", f"{T - lead:.3f}", "-vf", vf, "-t", f"{T:.3f}",
                    "-an", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", out], check=True)


window(a.a, a.a_end - PRE, f"{W}/assets/a.mp4", a.a_vf)
window(a.b, a.b_start - PRE, f"{W}/assets/b.mp4", a.b_vf)
C = PRE   # the cut, in segment time
anim = {
    "leak": f"""tl.set("#b", {{ opacity: 0 }}, 0);
      tl.fromTo("#leak", {{ opacity: 0, x: -500 }}, {{ opacity: 1, x: 0, duration: 0.45, ease: "power2.out", immediateRender: false }}, {C - 0.45});
      tl.to("#leak", {{ opacity: 0, x: 400, duration: 0.6, ease: "power2.in" }}, {C});
      tl.fromTo("#b", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.4, ease: "sine.inOut", immediateRender: false }}, {C - 0.2});""",
    "whip": f"""tl.set("#b", {{ x: 1920 }}, 0);
      tl.fromTo("#a", {{ x: 0, filter: "blur(0px)" }}, {{ x: -1920, filter: "blur(40px)", duration: 0.2, ease: "power1.in", immediateRender: false }}, {C - 0.02});
      tl.fromTo("#b", {{ x: 1920, filter: "blur(40px)" }}, {{ x: 0, filter: "blur(0px)", duration: 0.26, ease: "power2.out", immediateRender: false }}, {C + 0.02});""",
    "push": f"""tl.set("#b", {{ opacity: 0 }}, 0);
      tl.fromTo("#a", {{ scale: 1, filter: "blur(0px)", opacity: 1 }}, {{ scale: 1.55, filter: "blur(26px)", opacity: 0, duration: 0.3, ease: "power2.in", immediateRender: false }}, {C - 0.1});
      tl.fromTo("#b", {{ scale: 1.22, opacity: 0, filter: "blur(14px)" }}, {{ scale: 1, opacity: 1, filter: "blur(0px)", duration: 0.32, ease: "power3.out", immediateRender: false }}, {C});""",
}[a.kind]
html = f"""<!doctype html><html lang="en" data-resolution="landscape"><head><meta charset="UTF-8" />
<meta name="viewport" content="width=1920, height=1080" /><script src="assets/gsap.min.js"></script><style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }} html, body {{ width: 1920px; height: 1080px; overflow: hidden; background: #000; }}
#root {{ position: relative; width: 1920px; height: 1080px; overflow: hidden; background: #000; }}
.v {{ position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; object-fit: cover; transform-origin: 50% 50%; }}
#leak {{ position: absolute; inset: -200px; opacity: 0; mix-blend-mode: screen; pointer-events: none; filter: blur(30px);
  background: radial-gradient(ellipse 38% 60% at 30% 50%, rgba(255,150,40,.95), rgba(255,90,30,.55) 40%, transparent 70%),
              radial-gradient(ellipse 30% 45% at 62% 40%, rgba(255,210,120,.9), rgba(255,120,60,.4) 45%, transparent 72%),
              radial-gradient(ellipse 25% 80% at 85% 60%, rgba(255,80,120,.55), transparent 70%); }}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{T}" data-width="1920" data-height="1080">
  <video id="a" class="v" src="assets/a.mp4" muted playsinline data-start="0" data-duration="{T}" data-track-index="1"></video>
  <video id="b" class="v" src="assets/b.mp4" muted playsinline data-start="0" data-duration="{T}" data-track-index="2"></video>
  <div id="leak" class="clip" data-start="0" data-duration="{T}" data-track-index="3"></div>
</div>
<script>
  const tl = gsap.timeline({{ paused: true }});
  {anim}
  window.__timelines = window.__timelines || {{}}; window.__timelines["main"] = tl; tl.seek(0);
</script></body></html>"""
open(f"{W}/index.html", "w").write(html)
json.dump({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json", "paths": {"assets": "assets"}}, open(f"{W}/hyperframes.json", "w"))
json.dump({"name": "transition", "private": True, "type": "module"}, open(f"{W}/package.json", "w"))
subprocess.run(["npx", "--yes", "hyperframes@0.8.124", "render", "-o", "renders/picture.mp4"], cwd=W, check=True, capture_output=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{W}/renders/picture.mp4", "-vf", "fps=30000/1001", "-t", f"{T:.3f}", "-an",
                "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le", a.out], check=True)
print(json.dumps({"kind": a.kind, "pre": PRE, "post": POST, "out": a.out}))
