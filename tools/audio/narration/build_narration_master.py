#!/usr/bin/env python3
"""Join stitched narration chunks into ONE master track with a timeline, so the picture is cut over a single voice.

    build_narration_master.py --chunks <dir of NNN-*.mp3 or .wav + .alignment.json> --out-dir <assets/audio/master>
                              [--lines lines.json] [--gap 0.55] [--lufs -18]

Chunks come from `presenter_voice.py --stitch` (one ElevenLabs read per script beat, with request stitching).
Each chunk is trimmed to its first/last spoken character (from the alignment, plus 60 ms of air), level-matched to
--lufs (integrated), and joined with a fixed --gap of silence. Internal pauses inside a chunk are kept: they are part
of the continuous read.
Writes narration-master.wav (48 kHz mono, 24-bit; pauses filled with the read's room tone by smooth_pauses.py) and timeline.json. After building, run align_master.py on the
master and use its whisper-timed timeline for captions, twin slicing and page cues (ElevenLabs alignment drifts).
timeline.json here:
  chunks: [{n, file, start, end, gain_db}], words: [{w, start, end, chunk}],
  lines: [{n, text, start, end}] when --lines gives [{n, text}] (each text must appear verbatim inside one chunk).
Implements the gap/level recipe in workspace/4-Resources/presenter/voice-clone-runbook.md.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse, json, re, subprocess, tempfile
import sys
from pathlib import Path

SR = 48000


from tools.shared.media import integrated_lufs as lufs  # noqa: E402
from tools.audio.narration import smooth_pauses as sp  # noqa: E402


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def words_from_alignment(al):
    chars, st, en = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    out, cur, s0 = [], "", None
    for c, a, b in zip(chars, st, en):
        if c.isspace():
            if cur:
                out.append((cur, s0, prev_end))
            cur, s0 = "", None
            continue
        if not cur:
            s0 = a
        cur += c
        prev_end = b
    if cur:
        out.append((cur, s0, prev_end))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--lines", help="JSON list of {n, text}: lines to locate on the master clock")
    ap.add_argument("--gap", type=float, default=0.55)
    ap.add_argument("--lufs", type=float, default=-18.0)
    ap.add_argument("--air", type=float, default=0.22)  # 0.06 clipped final consonants ("held", NVIDIA story, 2026-10-22): the alignment ends early
    a = ap.parse_args()
    # .wav: presenter_voice.py --format pcm_44100 (lossless); one format per folder
    chunks = sorted(Path(a.chunks).glob("[0-9][0-9][0-9]-*.mp3")) or sorted(Path(a.chunks).glob("[0-9][0-9][0-9]-*.wav"))
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tl = {"chunks": [], "words": [], "lines": [], "gap_s": a.gap, "target_lufs": a.lufs}
    t = 0.0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        parts = []
        for i, f in enumerate(chunks, 1):
            meta = json.loads(f.with_suffix(".alignment.json").read_text())
            al = meta["alignment"]
            ws = words_from_alignment(al)
            s0, s1 = max(0.0, ws[0][1] - a.air), ws[-1][2] + a.air
            # decode the whole mp3 first, then trim the PCM: seeking inside an mp3 is not sample-accurate and put
            # line times 0.2-0.4 s off on 2026-10-13
            full = tmp / f"f{i:03d}.wav"
            run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s24le", str(full)])
            trimmed = tmp / f"t{i:03d}.wav"
            run(["ffmpeg", "-v", "error", "-y", "-i", str(full), "-af", f"atrim=start={s0:.4f}:end={s1:.4f},asetpts=PTS-STARTPTS",
                 "-c:a", "pcm_s24le", str(trimmed)])
            gain = a.lufs - lufs(trimmed)
            lev = tmp / f"l{i:03d}.wav"
            run(["ffmpeg", "-v", "error", "-y", "-i", str(trimmed), "-af", f"volume={gain:.2f}dB", "-c:a", "pcm_s24le", str(lev)])
            parts.append(lev)
            # the real trimmed length, not s1 - s0: when the take ends right on its last word (the Hinglish reads,
            # 2026-11-20) the --air past the end isn't there, and s1 - s0 put the clock 0.22 s late per chunk
            d = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(lev)]).stdout)
            tl["chunks"].append({"n": i, "file": str(f), "text": meta["text"], "start": round(t, 3), "end": round(t + d, 3),
                                 "gain_db": round(gain, 2), "request_id": meta.get("request_id")})
            off = t - s0
            char_st = al["character_start_times_seconds"]
            char_en = al["character_end_times_seconds"]
            tl["chunks"][-1]["_chars"] = (al["characters"], [x + off for x in char_st], [x + off for x in char_en])
            for w, ws0, ws1 in ws:
                tl["words"].append({"w": w, "start": round(ws0 + off, 3), "end": round(ws1 + off, 3), "chunk": i})
            t += d
            if i < len(chunks):
                sil = tmp / f"g{i:03d}.wav"
                run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=mono", "-t", f"{a.gap:.3f}",
                     "-c:a", "pcm_s24le", str(sil)])
                parts.append(sil)
                t += a.gap
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts))
        master = out / "narration-master.wav"
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "pcm_s24le", str(master)])
        # the joins and the <break> pauses are dead silence while the read carries a floor: fill them with that floor
        # and fade their edges, or every pause clicks and drops out (Elon 2008, 2026-10-23); timings are unchanged
        sp.save(sp.smooth(sp.load(master))[0], master)
    if a.lines:
        for ln in json.loads(Path(a.lines).read_text()):
            for c in tl["chunks"]:
                chars, cs, ce = c["_chars"]
                text = "".join(chars)
                k = text.find(ln["text"])
                if k >= 0:
                    tl["lines"].append({"n": ln["n"], "text": ln["text"], "chunk": c["n"],
                                        "start": round(cs[k], 3), "end": round(ce[k + len(ln["text"]) - 1], 3)})
                    break
            else:
                raise SystemExit(f"line {ln['n']} not found verbatim in any chunk: {ln['text'][:60]!r}")
    for c in tl["chunks"]:
        c.pop("_chars")
    tl["duration_s"] = round(t, 3)
    (out / "timeline.json").write_text(json.dumps(tl, indent=1))
    print(json.dumps({"master": str(out / "narration-master.wav"), "seconds": round(t, 2), "chunks": len(tl["chunks"]),
                      "lines": len(tl["lines"]), "gains_db": [c["gain_db"] for c in tl["chunks"]]}))


if __name__ == "__main__":
    main()
