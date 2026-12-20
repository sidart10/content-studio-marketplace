#!/usr/bin/env python3
"""Write one sticky-note pop page per entry in an episode's pops.json (sketchnote style).

    make_pops.py <VID-project>/assets/motion/pops/pops.json [--style sketchnote-v0]

Each pop is a square sticky note in the left or right third: a small ink doodle draws stroke by stroke, then the
words write on under it. pops.json lists {id, side, dur, lines, words, doodle, [cx, cy, fs2, padx, ls, out]};
doodle names come from the style's templates/pop-sticky/doodles.json (add new doodles there, in the same viewBox
0 0 260 190). Output: <pops dir>/<id>/ with index.html, the kit copied to assets/kit/, hyperframes.json and
package.json. Render each with `npx --yes hyperframes@0.8.124 render --format mov -o renders/<id>.mov` (alpha),
then re-encode to 30000/1001 before it goes on the timeline. Keep pops clear of Sid's face (x ~780-1240).
--aspect 9x16: a 1080x1920 page for vertical cuts over the full-face twin crop. His hair fills the width there, so the
note is smaller (doodle 236x172, 62 px words) and sits in the band above his head (default cx 270 left / 810 right,
cy 245, clear of the Reels top bar); check the frames, since the head position varies by shot.
Refuses a rejected or archived style (see new_page.py). Generalised from the memory video's make2.py (cycle 5).
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


import argparse
import json
import shutil
import sys
from pathlib import Path



def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pops_json"); ap.add_argument("--style", default="sketchnote-v0")
    ap.add_argument("--aspect", choices=["16x9", "9x16"], default="16x9")
    a = ap.parse_args()
    from tools.motion.explainer.new_page import copy_kit, resolve_style

    style = resolve_style(a.style); tdir = style / "templates/pop-sticky"
    P = json.load(open(a.pops_json)); DD = json.load(open(tdir / "doodles.json")); TPL = (tdir / "template.html").read_text()
    out = Path(a.pops_json).parent
    for p in P["pops"]:
        if p["doodle"] not in DD: sys.exit(f"{p['id']}: unknown doodle {p['doodle']}; add it to {tdir / 'doodles.json'}")
        d = out / p["id"]; dur = p["dur"]; vert = a.aspect == "9x16"
        cx = p.get("cx") or ((270 if p["side"] == "left" else 810) if vert else (430 if p["side"] == "left" else 1500))
        draw = round(min(0.75, dur * 0.32), 2)
        rep = {"__DUR__": str(dur), "__CX__": str(cx), "__CY__": str(p.get("cy", 245 if vert else 300)), "__ROT__": "-3" if p["side"] == "left" else "3",
               "__FS__": str(p.get("fs2", 62 if vert else 64)), "__PADX__": str(p.get("padx", 30)), "__LS__": str(p.get("ls", 2)), "__LINES__": "<br>".join(p["lines"]),
               "__ID__": p["id"], "__WORDS__": p["words"], "__PATHS__": "".join(f'<path class="{c}" d="{pd}"/>' for c, pd in DD[p["doodle"]]),
               "__DRAW__": str(draw), "__TXT__": str(round(min(0.3, draw * 0.5), 2)), "__OUT__": str(p.get("out", 0.25))}
        html = TPL
        for k, v in rep.items(): html = html.replace(k, v)
        if vert:
            for k, v in (("1920", "@W@"), ("1080", "1920"), ("@W@", "1080"), ('data-resolution="landscape"', 'data-resolution="portrait"'),
                         ("width: 260px; height: 190px", "width: 236px; height: 172px"), ("border: 5px solid", "border: 4px solid")):
                html = html.replace(k, v)
        (d / "renders").mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(html)
        copy_kit(style, d)
        proj = style / "templates/_project"
        shutil.copy(proj / "hyperframes.json", d / "hyperframes.json")
        (d / "package.json").write_text((proj / "package.json").read_text().replace("__PAGE_ID__", p["id"]))
    print(len(P["pops"]), "pops written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
