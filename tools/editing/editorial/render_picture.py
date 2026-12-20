#!/usr/bin/env python3
"""Render a built editorial Short's picture in the foreground, inside the shared render lock.

    render_picture.py <build dir> --out <renders/name.mp4> [--scratch /path/to/render-scratch/<job>]
                      [--composition window.html] [--quality draft|looks|delivery]

--composition window.html renders the one-beat window that build_composition.py --window wrote (splice_beat.py puts it
back into the full picture; keep the quality the full picture was rendered at, or the splice refuses it).

A 50 s render writes about 7 GB of frames. With --scratch, TMPDIR, the HyperFrames extract cache and the frames cache
go there and the mp4 is rendered there, then copied to --out (SKILL.md, "Rendering when the disk is low"). Without
it, HyperFrames uses its defaults. Always foreground: a detached render is cancelled when its parent exits.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root


import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(engine_root() / "studio-plugin"))
from tools.motion.render_lock import render_lock  # noqa: E402

HF = "hyperframes@0.8.124"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("build", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--scratch", type=Path)
    ap.add_argument("--composition", help="a composition file in the build folder other than index.html (window.html)")
    ap.add_argument("--quality", choices=["draft", "looks", "delivery"], help="default: HyperFrames' own (looks)")
    a = ap.parse_args()
    out = a.out if a.out.is_absolute() else (Path.cwd() / a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    env, cmd, target = dict(os.environ), ["npx", "--yes", HF, "render"], out
    if a.scratch:
        for sub in ("tmp", "extract", "frames"):
            (a.scratch / sub).mkdir(parents=True, exist_ok=True)
        env.update(TMPDIR=str(a.scratch / "tmp"), HYPERFRAMES_EXTRACT_CACHE_DIR=str(a.scratch / "extract"))
        cmd += ["--frames-cache-dir", str(a.scratch / "frames")]
        target = a.scratch / out.name
    if a.composition:
        cmd += ["-c", a.composition]
    if a.quality:
        cmd += ["-q", a.quality]
    with render_lock(f"editorial short {out.name}"):
        subprocess.run(cmd + ["-o", str(target)], cwd=a.build, env=env, check=True)
    if target != out:
        shutil.copy2(target, out)
    print(out)


if __name__ == "__main__":
    main()
