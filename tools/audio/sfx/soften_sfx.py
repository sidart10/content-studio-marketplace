#!/usr/bin/env python3
"""Apply Sid's sound rule (2026-10-13) to rendered sketchnote pages and rebuild their SFX bus.

    soften_sfx.py <page-dir> [<page-dir> ...] [--minus 3] [--floor -14]

Drops every pen-scratch event (pen.wav, penclick.mp3: no sound on handwriting or strokes), lowers the rest by
--minus dB (never quieter than --floor), keeps at most one hit per 0.6 s (the louder wins), then rebuilds
renders/<id>-sfx.wav and mix-report.json with build_short_page.py --sfx-only. The picture is untouched.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import engine_root

import argparse, json, subprocess, sys
from pathlib import Path

PEN = {"pen.wav", "penclick.mp3", "whoosh-short.mp3", "reel-whir.wav"}  # scratchy or hissy textures Sid finds grating


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pages", nargs="+")
    ap.add_argument("--minus", type=float, default=3.0)
    ap.add_argument("--floor", type=float, default=-14.0)
    ap.add_argument("--min-gap", type=float, default=0.6)
    a = ap.parse_args()
    for p in a.pages:
        page = Path(p).resolve()
        f = page / "sfx.json"
        cfg = json.loads(f.read_text())
        ev = [e for e in cfg.get("events", []) if e["sfx"] not in PEN]
        for e in ev:
            e["level_db"] = max(a.floor, float(e["level_db"]) - a.minus)
        ev.sort(key=lambda e: e["t"])
        kept = []
        for e in ev:
            if kept and e["t"] - kept[-1]["t"] < a.min_gap:
                if e["level_db"] > kept[-1]["level_db"]:
                    kept[-1] = e
                continue
            kept.append(e)
        before = len(cfg.get("events", []))
        cfg["events"] = kept
        cfg["softened"] = {"rule": "Sid 2026-10-13: no pen scratch; hits softer", "minus_db": a.minus, "dropped": before - len(kept)}
        f.write_text(json.dumps(cfg, indent=1) + "\n")
        r = subprocess.run([sys.executable, str(engine_root() / "tools/motion/explainer/build_short_page.py"), str(page), "--sfx-only", "--ref-dbfs", "-6"],
                           capture_output=True, text=True)
        print(f"{page.name}: {before} -> {len(kept)} hits{'' if r.returncode == 0 else ' (rebuild FAILED: ' + r.stderr[-200:] + ')'}")


if __name__ == "__main__":
    main()
