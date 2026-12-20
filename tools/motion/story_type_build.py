#!/usr/bin/env python3
"""Build a 4-frame Instagram Story in the two measured kinetic-type looks (lib/motion/forms/story_type.py).

  story_type_build.py <story.json> <out-dir> [--looks a,b] [--frames 1,2,3,4] [--quality looks|delivery]
  story_type_build.py <story.json> <out-dir> --keymove      # transparent renders of each look's key move, for
                                                            # reverse-engineer-motion glyph_motion.py alpha
  story_type_build.py <story.json> <out-dir> --sheet         # frames-sheet.jpg: every built frame at 3 moments

Writes <out>/build/<look>-f<n>/ (HyperFrames project) and <out>/look<A|B>-f<n>.mp4 (1080x1920, 30 fps, H.264, no
audio). Copy strings come from story.json and are never changed except for case (look A sets caps). Frame 3's
question sticker is a dashed guide labelled "question box goes here"; Sid adds the real sticker in the app.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))

from tools.shared.paths import plugin_root


import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

LIB = (plugin_root() / "lib")
sys.path.insert(0, str(LIB))

from tools.motion.runtime import project, render  # noqa: E402
from tools.motion.runtime.forms import story_type as st  # noqa: E402

SECONDS = {"a": 6.0, "b": 6.0}


def frames_a(story):
    f = story["frames"]
    post = f[1]["post"]
    out = {}
    out[1] = st.page_a(["AI does the", "doing now.", "Knowing when", "it's wrong", "still takes", "years."],
                       key=f[0]["key"], seconds=SECONDS["a"])
    cb, cc, cs = st.post_card(post, top=900)
    out[2] = st.page_a(["My agent 'fixed'", "one animation by", "redoing the whole", "voiceover."], key=f[1]["key"],
                       seconds=SECONDS["a"], block_top=360, extra_body=cb, extra_css=cc, extra_script=cs)
    gb, gc = st.guide_box(top=820, h=420)
    out[3] = st.page_a(["Your turn."], seconds=SECONDS["a"], block_top=520, px=132, extra_body=gb, extra_css=gc)
    out[4] = st.page_a(["Best answers", "go in", "tomorrow's", "Story."], key=f[3]["key"], seconds=SECONDS["a"])
    return out


def frames_b(story):
    f = story["frames"]
    post = f[1]["post"]
    G = st.GREY
    out = {}
    out[1] = st.page_b([
        {"kind": "lines", "lines": ["AI does the doing now."], "px": 56, "at": 0.1, "color": "#B8B8C0"},
        {"kind": "assemble", "lines": ["Knowing when", "it's wrong"], "px": 124, "at": 0.35, "key": f[0]["key"]},
        {"kind": "lines", "lines": ["still takes years."], "px": 76, "at": 2.0}], seconds=SECONDS["b"])
    cb, cc, cs = st.post_card(post, top=930, reveal_at=2.3)
    out[2] = st.page_b([
        {"kind": "lines", "lines": ["My agent 'fixed' one", "animation by redoing"], "px": 62, "at": 0.1},
        {"kind": "assemble", "lines": ["the whole", "voiceover."], "px": 112, "at": 0.75, "key": f[1]["key"]}],
        seconds=SECONDS["b"], block_top=300, extra_body=cb, extra_css=cc, extra_script=cs)
    gb, gc = st.guide_box(top=820, h=420)
    out[3] = st.page_b([{"kind": "assemble", "lines": ["Your turn."], "px": 140, "at": 0.3}],
                       seconds=SECONDS["b"], block_top=540, extra_body=gb, extra_css=gc)
    out[4] = st.page_b([
        {"kind": "lines", "lines": ["Best answers", "go in"], "px": 84, "at": 0.1, "gap": 0.33},
        {"kind": "echo", "line": "tomorrow's Story.", "px": 84, "at": 1.4, "n": 5, "key": f[3]["key"]}],
        seconds=SECONDS["b"], block_top=300,
        extra_script='gsap.set("#e1_0",{opacity:0});tl.to("#e1_0",{opacity:1,duration:0.034,ease:"none"},0.8);')
    return out


def keymoves(story):
    """Each look's key move alone on a transparent ground, at the reference's own scale."""
    a = st.page_a(["GET AHEAD", "OF THE", "ALGORITHM"], seconds=6.0, bg=False, px=78)
    b = st.page_b([{"kind": "assemble", "lines": ["Solve Problems"], "px": 34, "at": 0.2}], seconds=1.6, bg=False,
                  block_top=600)
    return {"a": (a, 6.0), "b": (b, 1.6)}


def build_one(d: Path, parts, seconds):
    body, script, css, fonts, assets = parts
    if d.exists():
        shutil.rmtree(d)
    project.make(d, body, script, seconds, css=css, fonts=fonts, assets=assets, width=st.W, height=st.H, fps=30)
    return d


def to_h264(src: Path, out: Path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-an", "-c:v", "libx264", "-crf", "16", "-preset", "slow",
                    "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart", str(out)], check=True)


def sheet(out: Path):
    vids = sorted(out.glob("look[AB]-f[1-4].mp4"))
    tiles = []
    tmp = out / "build/_sheet"
    tmp.mkdir(parents=True, exist_ok=True)
    for v in vids:
        for t in (0.3, 2.0, 5.5):
            p = tmp / f"{v.stem}-{t:.1f}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t}", "-i", str(v), "-frames:v", "1",
                            "-vf", "scale=270:480", str(p)], check=True)
            tiles.append(p)
    # 8 rows (frames) x 3 moments -> lay out as 2 blocks of 4 rows side by side: 6 columns x 4 rows
    import cv2
    import numpy as np
    imgs = [cv2.imread(str(p)) for p in tiles]
    rows = []
    for r in range(4):
        row = []
        for look in range(2):
            k = look * 4 + r
            row += imgs[k * 3: k * 3 + 3] + ([np.full((480, 20, 3), 40, np.uint8)] if look == 0 else [])
        rows.append(np.hstack(row))
    grid = np.vstack([np.vstack([r, np.full((12, r.shape[1], 3), 40, np.uint8)]) for r in rows])
    cv2.imwrite(str(out / "frames-sheet.jpg"), grid, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return out / "frames-sheet.jpg"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("story")
    ap.add_argument("out")
    ap.add_argument("--looks", default="a,b")
    ap.add_argument("--frames", default="1,2,3,4")
    ap.add_argument("--quality", default="delivery")
    ap.add_argument("--keymove", action="store_true")
    ap.add_argument("--sheet", action="store_true")
    a = ap.parse_args()
    story = json.loads(Path(a.story).read_text())
    out = Path(a.out)
    if a.sheet:
        print(sheet(out))
        return
    if a.keymove:
        for look, (parts, secs) in keymoves(story).items():
            d = build_one(out / f"build/keymove-{look}", parts, secs)
            mov = render.render(d, out / f"build/keymove-{look}.mov", fmt="mov", quality=a.quality)
            print(mov)
        return
    for look in a.looks.split(","):
        fr = (frames_a if look == "a" else frames_b)(story)
        for n in [int(x) for x in a.frames.split(",")]:
            d = build_one(out / f"build/{look}-f{n}", fr[n], SECONDS[look])
            raw = render.render(d, d / "renders/raw.mp4", fmt="mp4", quality=a.quality)
            dst = out / f"look{look.upper()}-f{n}.mp4"
            to_h264(raw, dst)
            print(dst)


if __name__ == "__main__":
    main()
