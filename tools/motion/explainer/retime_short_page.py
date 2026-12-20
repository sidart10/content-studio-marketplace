#!/usr/bin/env python3
"""Re-time a built sketchnote 9:16 page to a new narration take of the same line (a re-voice).

    retime_short_page.py <page> --narration <new.mp3> --alignment <new.alignment.json> [--line "..."] [--dry-run]
    retime_short_page.py --self-test

A page reads every word time from its cues.json (window.CUES via build_short_page.py), so a re-voice only needs new
cue times, not a rebuild by hand. Made for How AI learns 3/8 (2026-11-12): Sid moved every Short off the calm-steady
preset ("this doesn't again sound like the correct audio generation"), and eight finished pages had to follow a
natural-brisk read of the same words.

- New word starts come from the ElevenLabs alignment (`presenter_voice.py --stitch` writes NNN-<preset>.alignment.json,
  character times from the TTS itself), so no whisper pass and no RMS fixes are needed.
- Old cue words are matched to the new words in order (difflib on normalised tokens; hyphenated words split, as
  whisper split them); each cue keeps its id, so `K.<id>` in index.html still works. Its old time is kept as `prev_t`.
  A cue with no match is placed by linear interpolation between its matched neighbours. A new word (an added word
  such as "supervised") becomes a new cue with its own id.
- sfx.json: narration path, duration and every event time are moved with the same old-to-new time map.
- index.html: every data-duration equal to the old duration becomes the new one. Hard-coded timeline positions after
  0.6 s are listed for a look; --warp-positions moves them with the same word map. Positions near 0 are the opening
  state and stay.
Then run build_short_page.py --stills and check_short_page.py as for any page.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse, bisect, difflib, json, re, subprocess, sys
from pathlib import Path


def norm_tokens(text):
    return [t for t in re.split(r"[^a-z0-9']+", text.lower().replace("’", "'")) if t]


def alignment_tokens(al):
    a = al.get("alignment") or al
    chars, starts = a["characters"], a["character_start_times_seconds"]
    toks, cur, t0 = [], "", None
    for ch, t in zip(chars, starts):
        if re.match(r"[A-Za-z0-9'’]", ch):
            if not cur:
                t0 = t
            cur += ch
        else:
            if cur:
                toks.append((norm_tokens(cur)[0], round(t0, 3)))
            cur = ""
    if cur:
        toks.append((norm_tokens(cur)[0], round(t0, 3)))
    return toks


def build_map(old_pts, new_pts):
    """Piecewise-linear old->new time map from matched (old_t, new_t) pairs, monotonic."""
    pairs = sorted(set(zip(old_pts, new_pts)))
    xs, ys = [0.0], [0.0]
    for x, y in pairs:
        if x > xs[-1] and y >= ys[-1]:
            xs.append(x); ys.append(y)

    def f(t):
        if t <= xs[0]:
            return ys[0]
        i = bisect.bisect_right(xs, t) - 1
        if i >= len(xs) - 1:
            return ys[-1] + (t - xs[-1])
        x0, x1, y0, y1 = xs[i], xs[i + 1], ys[i], ys[i + 1]
        return y0 + (y1 - y0) * (t - x0) / (x1 - x0)
    return f


def retime(cues_doc, new_toks, new_duration, line, narration):
    cues = cues_doc["cues"]
    # one token per cue part ("fine-tuning" -> fine, tuning): each cue anchors on its first token
    old_seq, owner = [], []
    for i, c in enumerate(cues):
        for k, tok in enumerate(norm_tokens(c["words"]) or [c["id"]]):
            old_seq.append(tok); owner.append((i, k))
    new_seq = [t for t, _ in new_toks]
    sm = difflib.SequenceMatcher(None, old_seq, new_seq, autojunk=False)
    got = {}
    for blk in sm.get_matching_blocks():
        for j in range(blk.size):
            i, k = owner[blk.a + j]
            if k == 0 and i not in got:
                got[i] = new_toks[blk.b + j][1]
    used_new = {blk.b + j for blk in sm.get_matching_blocks() for j in range(blk.size)}
    known = sorted(got)
    out = []
    for i, c in enumerate(cues):
        c = dict(c)
        c["prev_t"] = c.get("t")
        if i in got:
            c["t"] = got[i]
            c["source"] = "elevenlabs alignment (re-voice)"
        else:
            lo = max([j for j in known if j < i], default=None)
            hi = min([j for j in known if j > i], default=None)
            if lo is not None and hi is not None and cues[hi]["t"] != cues[lo]["t"]:
                r = (c["t"] - cues[lo]["t"]) / (cues[hi]["t"] - cues[lo]["t"])
                c["t"] = round(got[lo] + r * (got[hi] - got[lo]), 3)
            elif lo is not None:
                c["t"] = round(got[lo] + (c["t"] - cues[lo]["t"]), 3)
            elif hi is not None:
                c["t"] = round(max(0.0, got[hi] - (cues[hi]["t"] - c["t"])), 3)
            c["source"] = "interpolated between matched cues (re-voice)"
        c.pop("whisper_t", None)
        out.append(c)
    ids = {c["id"] for c in out}
    added = []
    for j, (tok, t) in enumerate(new_toks):
        if j in used_new:
            continue
        cid, n = tok, 2
        while cid in ids:
            cid, n = f"{tok}{n}", n + 1
        ids.add(cid)
        added.append({"id": cid, "t": t, "words": tok, "source": "elevenlabs alignment (re-voice, new word)"})
    out = sorted(out + added, key=lambda c: c["t"])
    tmap = build_map([cues[i]["t"] for i in known], [got[i] for i in known])
    win = dict(cues_doc.get("window") or {})
    win.update({"timeline": line or win.get("timeline", ""), "line": line or win.get("line", ""), "duration_s": new_duration,
                "source": f"ElevenLabs alignment of {narration} (re-timed by retime_short_page.py)"})
    return {"window": win, "cues": out}, tmap, [a["id"] for a in added], len(cues) - len(known)


def duration(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True, check=True).stdout)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page", nargs="?"); ap.add_argument("--narration"); ap.add_argument("--alignment")
    ap.add_argument("--line", default=""); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--warp-positions", action="store_true",
                    help="also move hard-coded timeline positions after 0.6 s with the old-to-new word map")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    page = Path(a.page)
    cues_doc = json.loads((page / "cues.json").read_text())
    old_dur = float(cues_doc["window"]["duration_s"])
    new_dur = round(duration(a.narration), 3)
    toks = alignment_tokens(json.loads(Path(a.alignment).read_text()))
    doc, tmap, added, unmatched = retime(cues_doc, toks, new_dur, a.line, a.narration)
    sfx_p = page / "sfx.json"
    sfx = json.loads(sfx_p.read_text()) if sfx_p.exists() else None
    if sfx:
        sfx["narration"] = str(Path(a.narration).resolve()); sfx["duration_s"] = new_dur
        for e in sfx.get("events", []):
            e["prev_t"] = e["t"]; e["t"] = round(tmap(e["t"]), 3)
    html_p = page / "index.html"
    html = html_p.read_text()
    olds = {f'data-duration="{old_dur:.3f}"', f'data-duration="{old_dur}"', f'data-duration="{old_dur:.2f}"'}
    n_dur = sum(html.count(o) for o in olds)
    for o in olds:
        html = html.replace(o, f'data-duration="{new_dur:.3f}"')
    pos = re.compile(r"(\},\s*)([0-9]+\.?[0-9]*)(\s*\)\s*;)")
    late, lines = [], html.splitlines(keepends=True)
    for i, l in enumerate(lines):
        m = pos.search(l)
        if l.strip().startswith("//") or not m or float(m.group(2)) <= 0.6:
            continue
        if a.warp_positions:
            nt = round(tmap(float(m.group(2))), 3)
            lines[i] = l[:m.start(2)] + f"{nt}" + l[m.end(2):]
            late.append((i + 1, f"{m.group(2)} -> {nt}", l.strip()[:90]))
        else:
            late.append((i + 1, l.strip()[:110]))
    html = "".join(lines)
    report = {"page": str(page), "old_duration": old_dur, "new_duration": new_dur, "cues": len(doc["cues"]),
              "unmatched_interpolated": unmatched, "added": added, "data_duration_replaced": n_dur,
              "sfx_events": [(e.get("prev_t"), e["t"]) for e in (sfx or {}).get("events", [])],
              "hardcoded_positions_after_0.6s": late}
    if not a.dry_run:
        (page / "cues.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
        if sfx:
            sfx_p.write_text(json.dumps(sfx, indent=1, ensure_ascii=False) + "\n")
        html_p.write_text(html)
    print(json.dumps(report, indent=1, ensure_ascii=False))


def self_test():
    old = {"window": {"duration_s": 3.0}, "cues": [
        {"id": "that", "t": 0.1, "words": "That", "source": "whisper"},
        {"id": "step", "t": 0.5, "words": "step", "source": "whisper"},
        {"id": "is", "t": 0.9, "words": "is", "source": "whisper"},
        {"id": "called", "t": 1.1, "words": "called", "source": "whisper"},
        {"id": "fine", "t": 1.6, "words": "fine-", "source": "whisper"},
        {"id": "tuning", "t": 1.9, "words": "tuning.", "source": "whisper"}]}
    text = "That step is called supervised fine-tuning."
    chars, starts, t = list(text), [], 0.0
    for ch in chars:
        starts.append(round(t, 3)); t += 0.05
    toks = alignment_tokens({"alignment": {"characters": chars, "character_start_times_seconds": starts}})
    doc, tmap, added, unmatched = retime(old, toks, 2.5, text, "x.mp3")
    by = {c["id"]: c["t"] for c in doc["cues"]}
    checks = {
        "tokens split on hyphens": [k for k, _ in toks] == ["that", "step", "is", "called", "supervised", "fine", "tuning"],
        "ids kept": all(i in by for i in ("that", "step", "is", "called", "fine", "tuning")),
        "new word added": added == ["supervised"],
        "fine moved to its new start": abs(by["fine"] - 1.55) < 1e-6,  # 31 characters before it, 0.05 s each
        "cues in time order": [c["t"] for c in doc["cues"]] == sorted(c["t"] for c in doc["cues"]),
        "map is monotonic": tmap(1.0) <= tmap(1.5) <= tmap(1.9),
        "nothing interpolated": unmatched == 0,
    }
    for k, v in checks.items():
        print(("PASS " if v else "FAIL ") + k)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main() or 0)
