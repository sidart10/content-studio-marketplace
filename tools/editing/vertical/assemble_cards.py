#!/usr/bin/env python3
"""Assemble a silent 9:16 cut from per-beat motion-graphic cards placed on one narration timeline.

    python3 -m tools.editing.vertical.assemble_cards <cards.json> --out <silent.mp4> [--total S] [--fps 30]

cards.json: {"total": <s, optional>, "cards": [{"id": "...", "render": "<mp4>", "t0": <s on the master>}, ...]}
Each card's own time 0 sits at its t0 on the narration master (the card was cued to that master's word times). A card
plays from its start until the next card's t0 (the last one until --total); when a render is shorter than its slot,
its last frame is held (tpad clone), never stretched. Every segment is normalised to 1080x1920, the given fps,
yuv420p, so cards rendered at different settings join cleanly. Writes <out> and <out>.json (the segment table).
Used for "How the AI race started" Part 1 (2026-11-16), the documentary desk-collage Short built card by card with
make-motion-graphics; generic for any Short assembled from timed cards.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

W, H = 1080, 1920


def probe_duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


def segments(cards: list[dict], total: float) -> list[dict]:
    cards = sorted(cards, key=lambda c: c["t0"])
    segs = []
    for i, c in enumerate(cards):
        end = cards[i + 1]["t0"] if i + 1 < len(cards) else total
        if end <= c["t0"]:
            raise SystemExit(f"card {c['id']} has no time: t0 {c['t0']} >= next {end}")
        segs.append({"id": c["id"], "render": c["render"], "start": round(c["t0"], 3), "dur": round(end - c["t0"], 3)})
    if segs and segs[0]["start"] > 0:
        raise SystemExit(f"the first card starts at {segs[0]['start']} s; the cut must start at 0")
    return segs


def build(cards_json: Path, out: Path, total: float | None, fps: int) -> dict:
    spec = json.loads(cards_json.read_text())
    base = cards_json.parent
    cards = [dict(c, render=str((base / c["render"]).resolve()) if not Path(c["render"]).is_absolute() else c["render"])
             for c in spec["cards"]]
    total = total or spec.get("total")
    if not total:
        raise SystemExit("give --total or a \"total\" in cards.json")
    segs = segments(cards, float(total))
    with tempfile.TemporaryDirectory() as td:
        parts = []
        for k, s in enumerate(segs):
            src = Path(s["render"])
            if not src.exists():
                raise SystemExit(f"missing render for {s['id']}: {src}")
            have = probe_duration(src)
            hold = max(0.0, s["dur"] - have)
            s["render_s"], s["held_s"] = round(have, 3), round(hold, 3)
            part = Path(td) / f"{k:03d}.mp4"
            vf = (f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,fps={fps},"
                  f"tpad=stop_mode=clone:stop_duration={hold + 0.1:.3f},trim=duration={s['dur']:.3f},setpts=PTS-STARTPTS,"
                  "format=yuv420p")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-an", "-vf", vf, "-c:v", "libx264", "-crf", "16",
                            "-preset", "medium", str(part)], check=True)
            parts.append(part)
        lst = Path(td) / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts))
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)],
                       check=True)
    report = {"out": str(out), "total": total, "fps": fps, "segments": segs, "duration": round(probe_duration(out), 3)}
    Path(str(out) + ".json").write_text(json.dumps(report, indent=1) + "\n")
    return report


def self_test() -> None:
    segs = segments([{"id": "b", "render": "x", "t0": 4.5}, {"id": "a", "render": "y", "t0": 0}], 10)
    assert [s["id"] for s in segs] == ["a", "b"] and segs[0]["dur"] == 4.5 and segs[1]["dur"] == 5.5
    try:
        segments([{"id": "a", "render": "y", "t0": 1}], 3)
        raise AssertionError("a late first card must fail")
    except SystemExit:
        pass
    print("self-test ok")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cards", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--total", type=float)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.cards or not a.out:
        ap.error("cards.json and --out are required")
    print(json.dumps(build(Path(a.cards), Path(a.out), a.total, a.fps), indent=1))


if __name__ == "__main__":
    main()
