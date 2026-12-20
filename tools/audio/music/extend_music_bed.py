#!/usr/bin/env python3
"""Extend a short music take into a full-length bed by looping its groove with crossfades (free, local).

    extend_music_bed.py TAKE.wav OUT.wav --length 42 --drop-in-take 4.55 --drop-at 3.70 [--loop-end 15.2] [--xfade 0.35] [--fade 1.8]

Use when a long generation fails (ACE-Step on this Mac runs out of MPS memory above ~16 s, and while a HyperFrames
render is running). Trims the take so its drop lands at --drop-at on the timeline, then repeats the groove
(--drop-in-take to --loop-end) with triangular crossfades until --length, and fades out. Writes OUT.json beside it
with the recipe so the bed can be rebuilt.
"""
import argparse, json, math, subprocess, sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("take", type=Path); ap.add_argument("out", type=Path)
    ap.add_argument("--length", type=float, required=True); ap.add_argument("--drop-in-take", type=float, required=True)
    ap.add_argument("--drop-at", type=float, required=True); ap.add_argument("--loop-end", type=float)
    ap.add_argument("--xfade", type=float, default=0.35); ap.add_argument("--fade", type=float, default=1.8)
    a = ap.parse_args()
    take_len = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(a.take)]))
    loop_end = a.loop_end or take_len - 0.5
    head_start = a.drop_in_take - a.drop_at
    if head_start < 0:
        raise SystemExit("drop-at is later than the drop in the take; pad the start instead")
    head = loop_end - head_start
    loop = loop_end - a.drop_in_take
    if loop <= a.xfade * 2:
        sys.exit(f"loop is {loop:.2f} s; it must be longer than twice --xfade ({a.xfade} s). Check --drop-in-take and --loop-end")
    if a.length <= a.fade:
        sys.exit("--length must be longer than --fade")
    n = max(0, math.ceil((a.length - head) / (loop - a.xfade)))
    ins, fc = [], []
    for i in range(n + 1):
        ins += ["-i", str(a.take)]
        s = head_start if i == 0 else a.drop_in_take
        fc.append(f"[{i}:a]atrim={s:.3f}:{loop_end:.3f},asetpts=PTS-STARTPTS[p{i}]")
    cur = "p0"
    for i in range(1, n + 1):
        fc.append(f"[{cur}][p{i}]acrossfade=d={a.xfade}:c1=tri:c2=tri[x{i}]"); cur = f"x{i}"
    fc.append(f"[{cur}]atrim=0:{a.length:.3f},afade=t=out:st={a.length - a.fade:.3f}:d={a.fade}[o]")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(fc), "-map", "[o]", str(a.out)], check=True)
    recipe = {"take": str(a.take), "length_s": a.length, "drop_in_take_s": a.drop_in_take, "drop_at_s": a.drop_at,
              "loop": [a.drop_in_take, loop_end], "loops": n, "xfade_s": a.xfade, "fade_s": a.fade}
    a.out.with_suffix(".json").write_text(json.dumps(recipe, indent=1))
    print(json.dumps({"out": str(a.out), **recipe}))


if __name__ == "__main__":
    main()
