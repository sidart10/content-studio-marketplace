#!/usr/bin/env python3
"""Copy a sketchnote page and time-warp it onto a new narration take.

warp_short_page.py <old-page-dir> <new-page-dir> <new-narration.mp3> <new-alignment.json> [--alias demmis=demis]

Anchors: each old cue word (cues.json, words + t) matched in order to the new take's ElevenLabs alignment words.
The page's GSAP timeline `tl` is left as written (old clock); a master timeline tweens tl.time piecewise-linearly
from the new clock, so every tween, hardcoded time and cue moves with its word. sfx.json times are mapped the same way.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import difflib, json, re, shutil, subprocess, sys
from pathlib import Path

old, new, narr, al = map(Path, sys.argv[1:5])
alias = dict(kv.split("=") for a in sys.argv[5:] if a != "--alias" for kv in [a] if "=" in kv)
norm = lambda w: alias.get(re.sub(r"[^a-z0-9]", "", w.lower()), re.sub(r"[^a-z0-9]", "", w.lower()))

if new.exists():
    sys.exit(f"{new} exists")
shutil.copytree(old, new, ignore=shutil.ignore_patterns("renders", "stills", "critic", "critic.jsonl"))
meta = json.loads((new / "meta.json").read_text())
meta["id"] = meta["name"] = new.name
meta["warped_from"] = {"page": old.name, "narration": str(narr)}
(new / "meta.json").write_text(json.dumps(meta, indent=2))

cues = json.loads((old / "cues.json").read_text())
old_dur = float(cues["window"]["duration_s"])
ow = [(norm(c["words"]), c["t"]) for c in cues["cues"] if c.get("words")]
ow.sort(key=lambda x: x[1])

a = json.loads(al.read_text())["alignment"]
nw, cur, t0 = [], "", None
for ch, s in zip(a["characters"], a["character_start_times_seconds"]):
    if ch.isspace():
        if cur: nw.append((norm(cur), t0)); cur = ""
    else:
        if not cur: t0 = s
        cur += ch
if cur: nw.append((norm(cur), t0))
new_dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(narr)],
                               capture_output=True, text=True).stdout)

sm = difflib.SequenceMatcher(None, [w for w, _ in ow], [w for w, _ in nw], autojunk=False)
anchors = [(0.0, 0.0)]
for blk in sm.get_matching_blocks():
    for k in range(blk.size):
        o, n = ow[blk.a + k][1], nw[blk.b + k][1]
        if o > anchors[-1][0] + 0.02 and n > anchors[-1][1] + 0.02:
            anchors.append((round(o, 3), round(n, 3)))
if old_dur > anchors[-1][0] and new_dur > anchors[-1][1]:
    anchors.append((round(old_dur, 3), round(new_dur, 3)))
matched = sum(b.size for b in sm.get_matching_blocks())


def warp(t):
    for (o0, n0), (o1, n1) in zip(anchors, anchors[1:]):
        if t <= o1:
            return round(n0 + (t - o0) * (n1 - n0) / (o1 - o0), 3)
    return round(anchors[-1][1] + (t - anchors[-1][0]), 3)


h = (new / "index.html").read_text()
h = re.sub(r'data-duration="[0-9.]+"', f'data-duration="{new_dur:.3f}"', h)
reg = 'window.__timelines["main"] = tl;'
assert h.count(reg) == 1, "page must register tl once"
h = h.replace(reg, (
    "// v11 time-warp (narration re-voiced on natural-brisk, 2026-11-12): tl keeps the old clock; the master timeline\n"
    "      // plays it piecewise-linearly so each cue word lands on the new take. (anchors: old and new seconds, from warp_short_page.py)\n"
    f"      const WARP = {json.dumps(anchors)};\n"
    "      const master = gsap.timeline({ paused: true });\n"
    "      for (let k = 1; k < WARP.length; k++) master.fromTo(tl, { time: WARP[k - 1][0] }, { time: WARP[k][0], duration: WARP[k][1] - WARP[k - 1][1], ease: \"none\", immediateRender: false }, WARP[k - 1][1]);\n"
    "      window.__timelines[\"main\"] = master;\n"
    "      master.seek(0);"))
(new / "index.html").write_text(h)

sfx = json.loads((new / "sfx.json").read_text())
sfx["narration"] = str(narr.resolve())
sfx["duration_s"] = round(new_dur, 3)
for e in sfx["events"]:
    e["t_old"] = e["t"]; e["t"] = warp(e["t"])
(new / "sfx.json").write_text(json.dumps(sfx, indent=1))
cues["warp"] = {"anchors": anchors, "new_narration": str(narr), "new_duration_s": new_dur,
                "note": "cue times stay on the page's old clock; the master timeline maps them onto the new take"}
(new / "cues.json").write_text(json.dumps(cues, indent=1))
print(json.dumps({"page": new.name, "old_s": old_dur, "new_s": round(new_dur, 3), "words_matched": f"{matched}/{len(ow)}",
                  "anchors": len(anchors), "sfx": [(e["t_old"], e["t"]) for e in sfx["events"]]}))
