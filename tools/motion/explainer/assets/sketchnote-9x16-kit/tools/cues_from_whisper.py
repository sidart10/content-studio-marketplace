#!/usr/bin/env python3
"""Write a beat's cues.json from a whisper.cpp -ml 1 -sow -oj word file.

Usage: python cues_from_whisper.py <whisper.json> <page>/cues.json --line "..." --narration narration/b1.mp3 --duration 3.622
       [--offset 9.567] [--fix id=t,...] [--append]
Ids are the lower-cased word without punctuation; repeats get 2, 3, ... --fix overrides a start (reason logged as
"whisper start corrected to the RMS envelope"); --offset shifts onto a longer beat timeline; --append adds to an existing file.
Word file: ffmpeg -i <narration> -ar 16000 -ac 1 n16.wav; whisper-cli -m ggml-large-v3-turbo-q5_0.bin -ml 1 -sow -oj -f n16.wav.
Whisper starts drift by up to about 0.3 s: check the payoff words against the audio's RMS envelope (50 ms windows) and --fix them.
"""
import argparse, json, re
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--line", default=""); ap.add_argument("--narration", default=""); ap.add_argument("--duration", type=float)
ap.add_argument("--offset", type=float, default=0.0); ap.add_argument("--fix", default=""); ap.add_argument("--append", action="store_true")
ap.add_argument("--prefix", default="")
a = ap.parse_args()
fix = dict((k, float(v)) for k, v in (kv.split("=") for kv in a.fix.split(",") if kv))
words = [s for s in json.loads(Path(a.src).read_text())["transcription"] if s["text"].strip()]
out = Path(a.out)
doc = json.loads(out.read_text()) if a.append and out.exists() else {"window": {}, "cues": []}
seen = {c["id"] for c in doc["cues"]}
for w in words:
    base = a.prefix + (re.sub(r"[^a-z0-9]", "", w["text"].lower()) or "w")
    cid, n = base, 2
    while cid in seen:
        cid, n = f"{base}{n}", n + 1
    seen.add(cid)
    t = w["offsets"]["from"] / 1000
    c = {"id": cid, "t": round(a.offset + fix.get(cid, t), 3), "words": w["text"].strip(), "source": "whisper"}
    if cid in fix:
        c.update(source="whisper start corrected to the RMS envelope (50 ms windows)", whisper_t=round(a.offset + t, 3))
    if a.offset:
        c["narration_t"] = round(fix.get(cid, t), 3)
    doc["cues"].append(c)
if not a.append:
    doc["window"] = {"timeline": a.line, "source": f"whisper.cpp ggml-large-v3-turbo-q5_0 -ml 1 -sow -oj on 16 kHz mono of {a.narration}",
                     "line": a.line, "duration_s": a.duration}
out.write_text(json.dumps(doc, indent=1))
print(out, [(c["id"], c["t"]) for c in doc["cues"]])
