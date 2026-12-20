#!/usr/bin/env python3
"""Turn a vlog_assemble.py timeline (OUT.timeline.json) into the minimal edit plan cut_qa.py reads, and extract the
render's audio as the dialogue track.

    vlog_timeline_plan.py RENDER.mp4 OUT_DIR

Writes OUT_DIR/edit-plan.json ({"segments": [{segment_id, source_id, source_in_s, source_out_s}]}: clips keep their
source range; photos and black cards become synthetic segments of their duration) and OUT_DIR/dialogue.wav (48 kHz
mono from the render, sample 0 = frame 0). The render's mix is the dialogue: these cuts have no separate music or VO.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import json
import subprocess
import sys
from pathlib import Path


def main():
    render, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    tl = json.loads(Path(str(render) + ".timeline.json").read_text())
    segs = []
    for it in tl["items"]:
        if it["type"] == "clip":
            src, a = Path(it["src"]).name, float(it["in"]); b = a + float(it["duration"])
        else:
            src, a, b = f"{it['type']}-{it['i']:03d}", 0.0, float(it["duration"])
        segs.append({"segment_id": f"seg-{it['i']:03d}", "source_id": src, "source_in_s": a, "source_out_s": b,
                     "note": it.get("note")})
    (out / "edit-plan.json").write_text(json.dumps({"schema": "vlog-timeline-plan.v1", "render": str(render),
                                                    "segments": segs}, indent=1))
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(render), "-ac", "1", "-ar", "48000",
                    str(out / "dialogue.wav")], check=True)
    print(f"{len(segs)} segments -> {out / 'edit-plan.json'}; dialogue -> {out / 'dialogue.wav'}")


if __name__ == "__main__":
    sys.exit(main())
