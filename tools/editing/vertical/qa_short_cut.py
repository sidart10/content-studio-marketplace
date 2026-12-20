#!/usr/bin/env python3
"""QA a vertical Short cut before Sid sees it. Exit 1 on any failed check; writes <cut stem>.qa.json next to the cut.

Checks (each from a pilot lesson):
- format: 1080x1920, 30 fps, duration 10-180 s and equal to the assembly receipt's beat sum (+-0.1 s)
- loudness: integrated -14 LUFS +-1, true peak <= -1.0 dBTP
- voice over the mix: per narration line in 300–4000 Hz, with SFX peak vs voice peak
- transcript: every sentence of the locked script is heard in a local whisper transcript of the cut (fuzzy, >= 0.80);
  v2 lost narration on full pages and only a transcript check caught it
- captions vs art: no caption box covers art (non-paper pixels of the beat graphic's final frame; > 150 px fails)
- caption safe zone: every box inside x 96-984, y 220-1580 (DESIGN.md portrait safe box)
- black frames: none (ffmpeg blackdetect)
- AI-content note: present in the plan and the receipt when the plan declares a synthetic voice or avatar
- square pixels: sample aspect ratio 1:1 (2026-10-22)
- loop seam (a plan with "loop": true, the loop-shorts experiment): the last frame leads into the first and the sound
  does not fade or fall silent at the end (lib/motion/seam.py, kind short)

Usage: qa_short_cut.py --cut cut.mp4 --plan short-edit-plan.json [--captions cut.captions.json] [--no-transcript]
       qa_short_cut.py ... --lang hinglish --words words.json --chunks NARRATION_DIR --lines-tts lines-tts.txt
  --lang hinglish (a language version, 2026-11-23): whisper can't read Hinglish, so the transcript match is skipped and
  tools/localize/qa.py's checks run instead (alignment text, last caption word within 0.05 s, thirds within 2 dB;
  voice_qa tail_band reported only).
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root


import argparse
import difflib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import tools.editing.vertical.short_edit_lib as L  # noqa: E402

L.reexec_in_venv("numpy")

import numpy as np

from tools.editing.editorial import mix_composition as mix
from tools.shared.hashing import sha256_file

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
ART_PX_FAIL = 150


def num_words(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else ONES[n % 10])
    return str(n)


def flat(text: str) -> list[str]:
    out = []
    for w in text.split():
        w = L.norm(w).replace("'", "")
        for piece in re.findall(r"\d+|[a-z]+", w):
            out.append(num_words(int(piece)) if piece.isdigit() and int(piece) < 100 else piece)
    return out


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s]


def line_score(line: list[str], heard: list[str]) -> float:
    s, n, best = "".join(line), len(line), 0.0
    for size in range(max(1, n - 2), n + 3):
        for i in range(0, max(1, len(heard) - size + 1)):
            r = difflib.SequenceMatcher(None, s, "".join(heard[i:i + size]), autojunk=False).ratio()
            if r > best:
                best = r
    return best


def loudness(cut: Path) -> tuple[float, float]:
    err = subprocess.run(["ffmpeg", "-nostats", "-i", str(cut), "-filter_complex", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    summary = err[err.rfind("Summary:"):]
    i = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summary).group(1))
    tp = float(re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summary).group(1))
    return i, tp


def black_frames(cut: Path) -> list[tuple[float, float]]:
    err = subprocess.run(["ffmpeg", "-nostats", "-i", str(cut), "-vf", "blackdetect=d=0.1:pix_th=0.10", "-an", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]


def voice_report_from_plan(cut: Path, plan: dict, root: Path, receipt: dict, seconds: float) -> dict:
    """Place the narration parts and effects on the clock recorded by Short assembly."""
    sfx = np.zeros((round(seconds * mix.SAMPLE_RATE), 2), dtype=np.float32)
    lines = []
    missing = []
    by_id = {row["id"]: row for row in receipt["beats"] if "id" in row}
    input_hashes = receipt.get("inputs_sha256", {})
    verified_paths = {}

    def read_input(relative_path, start=None, end=None):
        if relative_path not in verified_paths:
            path = L.rp(root, relative_path)
            if not input_hashes.get(relative_path) or sha256_file(path) != input_hashes[relative_path]:
                raise ValueError(f"{relative_path} does not match the assembly receipt")
            verified_paths[relative_path] = path
        return mix.read_audio(verified_paths[relative_path], start, end)

    for beat in plan["beats"]:
        label = beat["id"]
        row = by_id.get(label)
        if row is None or beat["layout"] == "custom":
            missing.append(label)
            continue
        start = float(row["start"])
        stop = start + float(row.get("audio_seconds", row["seconds"]))
        if beat.get("sfx"):
            effect = read_input(beat["sfx"])
            first = round(start * mix.SAMPLE_RATE)
            last = min(len(sfx), round(stop * mix.SAMPLE_RATE), first + len(effect))
            sfx[first:last] += effect[:max(0, last - first)]
        if beat["layout"] in ("split", "face"):
            parts = [{"path": path} for path in beat.get("twin", [])]
        else:
            parts = beat.get("audio", [])
        if not parts:
            missing.append(label)
        for i, part in enumerate(parts, 1):
            part_start = part.get("start")
            part_end = part.get("end")
            voice = read_input(part["path"], part_start, part_end)
            if part.get("kind") != "sample":
                line_id = label if len(parts) == 1 else f"{label}.{i}"
                lines.append((line_id, start, voice[:max(0, round((stop - start) * mix.SAMPLE_RATE))]))
            start += len(voice) / mix.SAMPLE_RATE
    if not lines:
        return {"status": "warn", "detail": "no timed narration parts in the edit receipt and plan"}
    report = mix.measure_voice_over_mix(cut, lines, sfx)
    if missing:
        if report["status"] == "pass":
            report["status"] = "warn"
        report["detail"] += f", stem unavailable for beats {', '.join(missing)}"
    return report


def qa(cut: Path, plan_path: Path, captions: Path | None, transcript=True, lang: str | None = None,
       lang_inputs: dict | None = None, *, voice_stem: Path | None = None,
       voice_timing: Path | None = None, sfx_stem: Path | None = None) -> dict:
    plan, root = L.load_plan(plan_path)
    checks = []

    def add(name, ok, detail, warn=False):
        checks.append({"check": name, "status": "pass" if ok else ("warn" if warn else "fail"), "detail": detail})

    w, h = L.size(cut)
    fps = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                                   "-of", "csv=p=0", str(cut)]).decode().strip()
    d = L.dur(cut)
    add("resolution 1080x1920", (w, h) == (1080, 1920), f"{w}x{h}")
    add("30 fps", fps in ("30/1", "30"), fps)
    receipt_p = cut.with_suffix(".edit.json")
    receipt = json.loads(receipt_p.read_text()) if receipt_p.is_file() else None
    beat_sum = sum(b["seconds"] for b in receipt["beats"]) if receipt else None
    add("duration", 10 <= d <= 180 and (beat_sum is None or abs(d - beat_sum) <= 0.1),
        f"{d:.2f} s" + (f", beat sum {beat_sum:.2f} s" if beat_sum is not None else ", no assembly receipt"))

    target = plan.get("audio", {}).get("lufs", -14)
    i, tp = loudness(cut)
    add("loudness -14 LUFS +-1", abs(i - target) <= 1.0, f"integrated {i:.1f} LUFS")
    add("true peak <= -1.0 dBTP", tp <= -1.0, f"{tp:.1f} dBTP")
    try:
        if voice_stem and voice_timing:
            voice_report = mix.report_from_stems(cut, voice_stem, voice_timing, sfx_stem)
        else:
            voice_report = mix.read_mix_report(cut)
            if voice_report is None and receipt and receipt.get("plan_sha256") == sha256_file(plan_path):
                voice_report = voice_report_from_plan(cut, plan, root, receipt, d)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        voice_report = {"status": "warn", "detail": f"could not measure voice over the mix: {error}"}
    voice_report = voice_report or {"status": "warn", "detail": "supply aligned stems or a matching edit receipt"}
    checks.append({"check": "voice over the mix", **voice_report})

    if lang:
        add("every script line heard", True, f"not applicable ({lang}): whisper can't read it; timing is checked from the "
            "ElevenLabs alignment below")
        checks[-1]["status"] = "skip"
        li = lang_inputs or {}
        if not (li.get("words") and li.get("chunks") and li.get("lines")):
            add(f"{lang} checks", False, "--lang needs --words, --chunks and --lines-tts")
        else:
            try:
                from tools.localize import qa as LQ
            except ImportError:
                add(f"{lang} checks", False, f"--lang {lang} requires optional tools.localize.qa")
            else:
                end = LQ.narration_end_from_beats(receipt_p, Path(li["chunks"])) if receipt else None
                if end is None:
                    add(f"{lang} checks", False, f"no assembly receipt {receipt_p} to place the narration")
                else:
                    checks.extend(LQ.checks(cut, json.loads(Path(li["words"]).read_text()), Path(li["chunks"]),
                                            Path(li["lines"]), end))
    elif transcript:
        with tempfile.TemporaryDirectory() as tmp:
            heard = flat(" ".join(t for _, _, t in L.whisper_words(cut, Path(tmp), "cut")))
        rows = []
        for b in plan["beats"]:
            for s in sentences(b["text"]):
                rows.append({"beat": b["id"], "line": s, "score": round(line_score(flat(s), heard), 3)})
        missing = [r for r in rows if r["score"] < 0.80]
        add("every script line heard", not missing,
            f"{len(rows) - len(missing)}/{len(rows)} lines" + ("; missing: " + "; ".join(f"{r['beat']} {r['line']!r} ({r['score']})" for r in missing) if missing else ""))
        checks[-1]["lines"] = rows
    else:
        add("every script line heard", True, "skipped (--no-transcript)", warn=True)

    cap_p = captions or cut.with_suffix(".captions.json")
    cues = json.loads(cap_p.read_text())["cues"] if cap_p.is_file() else []
    if not cues and L.caption_cfg(plan)["enabled"]:
        add("captions present", False, f"no cues in {cap_p}")
    x0, y0, x1, y1 = L.SAFE
    bad = [c for c in cues if c.get("box") and not (c["box"][0] >= x0 and c["box"][1] >= y0 and c["box"][2] <= x1 and c["box"][3] <= y1)]
    unmeasured = [c for c in cues if not c.get("box")]
    add("captions inside the safe box", not bad and not unmeasured,
        f"{len(cues)} cues" + "".join(f"; {c['beat']} {c['text']!r} box {c['box']}" for c in bad[:5])
        + (f"; {len(unmeasured)} cues without a measured box" if unmeasured else ""))

    with tempfile.TemporaryDirectory() as tmp:
        overlaps, per_beat = [], {}
        for b in plan["beats"]:
            bc = [c for c in cues if c["beat"] == b["id"] and c.get("box")]
            if not bc or b["layout"] not in ("full", "compare", "split") or not b.get("picture"):
                continue
            rgb = L.last_frame_rgb(L.rp(root, b["picture"]), Path(tmp), b["id"])
            m = L.art_mask(rgb)
            art_bb = L.bbox(m)
            box = [min(c["box"][0] for c in bc), min(c["box"][1] for c in bc), max(c["box"][2] for c in bc), max(c["box"][3] for c in bc)]
            px = int(m[box[1]:min(box[3], m.shape[0]), box[0]:box[2]].sum()) if box[1] < m.shape[0] else 0
            bb_hit = bool(art_bb and not (box[2] < art_bb[0] or box[0] > art_bb[2] or box[3] < art_bb[1] or box[1] > art_bb[3]))
            per_beat[b["id"]] = {"art_bbox": art_bb, "caption_box": box, "art_px_under_captions": px, "bbox_overlap": bb_hit}
            if px > ART_PX_FAIL:
                overlaps.append(f"{b['id']}: {px} art px under captions {box} (art bbox {art_bb})")
        add("captions clear of the art", not overlaps, "; ".join(overlaps) or f"{len(per_beat)} captioned graphic beats clear")
        checks[-1]["beats"] = per_beat

    bl = black_frames(cut)
    add("no black frames", not bl, "; ".join(f"{a:.2f}-{b:.2f} s" for a, b in bl) or "none")

    sar = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=sample_aspect_ratio", "-of", "csv=p=0", str(cut)]).decode().strip()
    add("square pixels", sar in ("", "1:1", "0:1", "N/A"), sar or "unset")

    if plan.get("loop"):
        sys.path.insert(0, str(engine_root() / "studio-plugin"))
        from tools.motion.runtime import seam
        lp = seam.check(cut, "short")
        blocks = [f for f in lp["flags"] if f["severity"] == "block"]
        add("loop seam", not blocks, "; ".join(f"{f['detail']} (fix: {f['fix']})" for f in blocks) or
            f"seam {lp['picture'].get('seam_diff')} against steps {lp['picture'].get('step_median')}; end "
            f"{lp['audio'].get('end_db')} dB, start {lp['audio'].get('start_db')} dB")
        checks[-1]["loop"] = {"picture": lp["picture"], "audio": lp["audio"], "flags": lp["flags"]}

    disc = plan.get("disclosure") or {}
    if disc.get("synthetic_voice") or disc.get("synthetic_avatar"):
        rnote = ((receipt or {}).get("disclosure") or {}).get("note")
        add("AI-content note", bool(disc.get("note")) and bool(rnote),
            disc.get("note") or "plan declares synthetic voice/avatar but has no note")
    else:
        add("AI-content note", True, "plan declares no synthetic voice or avatar")

    failed = [c["check"] for c in checks if c["status"] == "fail"]
    report = {"cut": str(cut), "plan": str(plan_path), "seconds": round(d, 3), "result": "fail" if failed else "pass",
              "failed": failed, "checks": checks}
    cut.with_suffix(".qa.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


def self_test() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        pic = tmp / "b1-picture.mp4"
        L.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0xFBF8F1:s=1080x1920:r=30:d=12", "-vf",
               "drawbox=x=200:y=300:w=600:h=400:c=black:t=fill,drawbox=x=300:y=1450:w=400:h=80:c=0x8D3925:t=fill",
               "-pix_fmt", "yuv420p", pic])

        def make_cut(name, black: bool):
            cut = tmp / f"{name}.mp4"
            vf = "drawbox=x=0:y=0:w=1080:h=1920:c=black:t=fill:enable='between(t,5,5.5)'" if black else "null"
            L.run(["ffmpeg", "-v", "error", "-y", "-i", pic, "-f", "lavfi", "-i", "sine=f=300:d=12:sample_rate=48000",
                   "-vf", vf, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-shortest", "-pix_fmt", "yuv420p", "-r", "30",
                   "-c:a", "aac", "-ar", "48000", cut])
            return cut

        def plan_for(note):
            p = tmp / f"plan-{bool(note)}.json"
            p.write_text(json.dumps({"project_root": str(tmp), "beats": [{"id": "B1", "text": "One line.", "layout": "full",
                                                                          "picture": pic.name, "caption": "low"}],
                                     "disclosure": {"synthetic_voice": True, "note": note}}))
            return p

        bad, good = make_cut("bad", True), make_cut("good", False)
        for cut, boxes, note in ((bad, [[100, 1400, 980, 1580], [100, 1500, 980, 1700]], ""), (good, [[100, 900, 980, 1080]], "AI note")):
            cut.with_suffix(".captions.json").write_text(json.dumps({"cues": [{"beat": "B1", "text": "x y", "box": b} for b in boxes]}))
            cut.with_suffix(".edit.json").write_text(json.dumps({"beats": [{"seconds": L.dur(cut)}], "disclosure": {"note": note}}))
        rb = qa(bad, plan_for(""), None, transcript=False)
        rg = qa(good, plan_for("AI note"), None, transcript=False)
        fb = set(rb["failed"])
        checks = {
            "bad cut fails": rb["result"] == "fail",
            "flags art under captions": "captions clear of the art" in fb,
            "flags caption in unsafe band": "captions inside the safe box" in fb,
            "flags black frames": "no black frames" in fb,
            "flags missing AI note": "AI-content note" in fb,
            "good cut passes": rg["result"] == "pass",
            "loudness within -14 +-1": next(c for c in rg["checks"] if c["check"].startswith("loudness"))["status"] == "pass",
            "report written": good.with_suffix(".qa.json").is_file(),
            "fuzzy line match tolerates 11 vs eleven": line_score(flat("I gave ElevenLabs over an hour"), flat("I gave 11 Labs over an hour")) >= 0.8,
            "fuzzy line match rejects a missing line": line_score(flat("And then I'm never recording again."), flat("so I went all in today")) < 0.8,
        }
        for k, v in checks.items():
            print(("PASS " if v else "FAIL ") + k)
            ok &= v
        if not checks["good cut passes"]:
            print(json.dumps(rg["checks"], indent=1))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cut", type=Path)
    ap.add_argument("--plan", type=Path)
    ap.add_argument("--captions", type=Path)
    ap.add_argument("--no-transcript", action="store_true")
    ap.add_argument("--lang", choices=["hinglish"], help="a language version: tools/localize/qa.py profile")
    ap.add_argument("--words", type=Path, help="--lang: the caption words JSON (tools.localize.words)")
    ap.add_argument("--chunks", type=Path, help="--lang: the narration chunk folder")
    ap.add_argument("--lines-tts", type=Path, help="--lang: what ElevenLabs read, one line per chunk")
    ap.add_argument("--self-test", action="store_true")
    mix.add_stem_arguments(ap)
    a = ap.parse_args()
    mix.check_stem_arguments(ap, a)
    if a.self_test:
        return self_test()
    if not (a.cut and a.plan):
        ap.error("--cut and --plan are required")
    r = qa(a.cut, a.plan, a.captions, not a.no_transcript, a.lang,
           {"words": a.words, "chunks": a.chunks, "lines": a.lines_tts},
           voice_stem=a.voice_stem, voice_timing=a.voice_timing, sfx_stem=a.sfx_stem)
    for c in r["checks"]:
        print(f"{c['status'].upper():4} {c['check']}: {c['detail']}")
    print(f"RESULT {r['result'].upper()}  report: {a.cut.with_suffix('.qa.json')}")
    return 1 if r["result"] == "fail" else 0


if __name__ == "__main__":
    sys.exit(main())
