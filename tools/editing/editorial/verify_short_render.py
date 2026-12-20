#!/usr/bin/env python3
"""Verify a motion Short before Sid sees it. Exit 1 on any failure; writes <cut stem>.verify.json next to the cut.

    verify_short_render.py CUT.mp4 --packet short-script.json [--probe PROBE.png] [--probe-times 0.5 3.2 ...] [--loop]
    verify_short_render.py CUT.mp4 --packet short-script.json --lang hinglish --words WORDS.json --chunks DIR \
        --lines-tts lines-tts.txt --timeline timeline.json     # a language version (2026-11-23): no whisper match;
        # tools/localize/qa.py checks alignment text, timeline == master, last caption word within 0.05 s, thirds
    verify_short_render.py --self-test

Checks: 1080x1920 at 30 fps; integrated loudness -14 +-1 LUFS and peak <= -1.0 dB; no black frames; no cut to
another shot in the last half second (the end frame is the phone's poster: the memory passage v13 ended on the long
video's next shot, a neural-net drawing, 2026-10-21: "Is my face not there? This is a weird snapshot."); every sentence
of the script packet heard in a local whisper transcript (fuzzy >= 0.80; lower scores usually mean a mispronounced
name, so listen there). --probe writes a contact sheet of frames at --probe-times (default: 24 evenly spaced) for the
frame review: look for empty halves, text too small for a phone, captions over the key line, clipped numbers.
Voice over the mix uses the cut's matching .mix.json or explicit --voice-stem and --voice-timing inputs
with an optional --sfx-stem. A measured line below the calibrated speech-band margin fails verification.
Square pixels: a sample aspect ratio other than 1:1 fails `sar` (some players squeeze the picture).
--loop (a loop Short, write-short-script rule 39; on by default when the packet has `loop`): the last frame must lead
into the first and the sound must not fade or fall silent at the end (lib/motion/seam.py, kind short): `loop_seam`,
`loop_audio`. The poster rule still holds, so a loop ends on the opening's framing. The result goes into the
verify.json `loop` block, which releases.py reads to tag the post for the loop-shorts experiment.
Placeholders (`placeholder_text`, `assets_not_ready`; Short 1 of the agents series reached Sid with "STAND-IN: DEMO
SCREEN TO RECORD" cards, 2026-11-14): fails when the composition (--build, its scenes.json, and the build/index.html of
every assets/motion/<id> that scenes.json names) has visible STAND-IN / PLACEHOLDER / TODO / lorem ipsum text, when one
frame per second OCRs to those words (Apple Vision via find_text_boxes.py; skipped, not failed, without pyobjc), or when
the project's short-visual-plan.json lists an asset whose status is not ready or done (built, approved, rendered,
recorded, placed... count as done; dropped and rejected are out of the cut). The project is the packet's folder
(--project to override). edit_guard.py re-runs the source and plan half before any review copy.
Run with the workspace .venv.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.venv import reexec_in_workspace_venv

import argparse, difflib, json, re, subprocess, sys, tempfile
from pathlib import Path

MODEL = Path.home() / ".local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin"


def _root() -> Path:
    return engine_root()


def _sheet() -> Path:
    return _root() / "tools/editing/longform/contact_sheet.py"


def __getattr__(name: str):
    if name == "ROOT":
        return _root()
    if name == "SHEET":
        return _sheet()
    raise AttributeError(name)


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def words(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred")):
        if n >= size:
            return words(n // size) + " " + name + ("" if n % size == 0 else " " + words(n % size))


def spoken(m):
    return words(int(m.group(0)))


def norm(s):
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s.lower())  # whisper writes "100,000"
    s = re.sub(r"\$(\d+)", r"\1 dollars", s)  # whisper writes "$50", scripts say "fifty dollars" (ai-security-race, 2026-10-22)
    s = re.sub(r"[^a-z0-9 ]", " ", s.replace("-", " "))
    s = re.sub(r"\b\d{1,10}\b", spoken, s)  # whisper writes "58", scripts say "fifty-eight"
    s = re.sub(r"\ba (hundred|thousand|million|billion)\b", r"one \1", s)  # "a hundred thousand" = "100,000"
    return re.sub(r"\s+", " ", s).strip()


def score_sentence(t: str, heard: str) -> float:
    """Best fuzzy match of one normalised sentence against the transcript. Windows start at every word boundary (a
    three-character stride skipped over two- and three-letter lines: "Yes." scored 0.67 and "No." 0.50 on Parts 3
    and 7 of the agents series though whisper heard both, 2026-12-02)."""
    n = len(t)
    if not t or not heard:
        return 0.0
    starts = [0] + [m.end() for m in re.finditer(" ", heard)]
    best = 0.0
    for i in starts:
        if i > max(0, len(heard) - 1):
            break
        r = difflib.SequenceMatcher(None, t, heard[i:i + n]).ratio()
        if r > best:
            best = r
            if best == 1.0:
                break
    return best


def transcript_rows(beats: list, heard: str) -> list:
    rows = []
    for bt in beats:
        for s in re.split(r"(?<=[.!?])\s+", bt["text"]):
            t = norm(s)
            if t:
                rows.append({"beat": bt["id"], "sentence": s, "score": round(score_sentence(t, heard), 2)})
    return rows


def rescue_rows(rows: list, texts: list) -> list:
    """Re-score each line under 0.80 against shorter transcripts (window_texts); a better window score replaces it
    and the row says so (`rescored_in_window`). Lines already passing are left as they are."""
    out = []
    for r in rows:
        if r["score"] < 0.80 and texts:
            best = max(score_sentence(norm(r["sentence"]), t) for t in texts)
            if best > r["score"]:
                r = {**r, "score": round(best, 2), "full_pass_score": r["score"], "rescored_in_window": True}
        out.append(r)
    return out


def window_texts(wav: Path, td: Path, duration: float, size: float = 24.0, hop: float = 12.0) -> list:
    """Normalised whisper transcripts of overlapping windows of the cut's audio (24 s, every 12 s)."""
    texts, k, t0 = [], 0, 0.0
    while t0 < max(duration, 0.1):
        seg = td / f"win{k}.wav"
        sh(["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.2f}", "-t", f"{size:.2f}", "-i", str(wav), str(seg)])
        sh(["whisper-cli", "-m", str(MODEL), "-f", str(seg), "-l", "en", "-np", "-mc", "0", "-otxt", "-of", str(td / f"win{k}")])
        txt = td / f"win{k}.txt"
        if txt.exists():
            texts.append(norm(txt.read_text()))
        if t0 + size >= duration:
            break
        t0 += hop; k += 1
    return texts


SQUARE_SAR = (None, "", "1:1", "0:1", "N/A")


def sar_ok(st: dict) -> bool:
    return st.get("sample_aspect_ratio") in SQUARE_SAR


PLACEHOLDER = re.compile(r"STAND[- ]INS?\b|PLACEHOLDERS?\b|\bTODO\b|\bTKTK\b|(?i:\blorem ipsum\b)")
ASSET_DONE = {"ready", "done", "built", "approved", "rendered", "recorded", "final", "verified", "locked", "delivered"}
ASSET_OUT = {"dropped", "rejected", "cut", "cancelled", "not_needed"}
NOT_SHOWN = {"id", "job", "form", "src", "brief", "own_graphic", "note", "notes", "why", "comment", "source", "credit_src"}


def visible_html(html: str) -> str:
    """Text nodes of an HTML page: no comments, scripts, styles, tags or attributes."""
    html = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1\s*>", " ", html, flags=re.S | re.I)
    return re.sub(r"<[^>]*>", " ", html)


def visible_json(obj, key="") -> list:
    """String values a scenes.json can put on screen (keys starting with _ and note or path keys are skipped)."""
    if key.startswith("_") or key in NOT_SHOWN:
        return []
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [t for k, v in obj.items() for t in visible_json(v, str(k))]
    if isinstance(obj, list):
        return [t for v in obj for t in visible_json(v, key)]
    return []


def placeholder_check(project: Path, build: Path = None) -> dict:
    """Source and plan half of the placeholder gate (standard library only: edit_guard.py imports it)."""
    project = Path(project)
    build = Path(build) if build else project / "assets/motion/short/build"
    hits, files = [], []
    scenes = build.parent / "scenes.json"
    raw = scenes.read_text(errors="replace") if scenes.exists() else ""
    if raw:
        try:
            files.append((scenes, " | ".join(visible_json(json.loads(raw)))))
        except ValueError:
            files.append((scenes, raw))
    pages = [build / "index.html"]
    motion = project / "assets/motion"
    if raw and motion.is_dir():  # graphics the composition names (Short 1's board: own_graphic chart-board-agents-s01)
        pages += [d / "build/index.html" for d in sorted(motion.iterdir()) if d.is_dir() and d != build.parent
                  and re.search(rf"(?<![\w-]){re.escape(d.name)}(?![\w-])", raw)]
    files += [(f, visible_html(f.read_text(errors="replace"))) for f in pages if f.exists()]
    for f, text in files:
        for m in PLACEHOLDER.finditer(text):
            hits.append({"file": str(f.relative_to(project) if f.is_relative_to(project) else f),
                         "text": re.sub(r"\s+", " ", text[max(0, m.start() - 20):m.end() + 40]).strip()})
    seen, uniq = set(), []
    for h in hits:
        if (h["file"], h["text"]) not in seen:
            seen.add((h["file"], h["text"])); uniq.append(h)
    open_assets = []
    plan = project / "short-visual-plan.json"
    if plan.exists():
        try:
            assets = json.loads(plan.read_text()).get("assets") or []
        except ValueError:
            assets = [{"asset_id": "short-visual-plan.json", "status": "unreadable"}]
        for a in assets:
            st = str(a.get("status") or "missing").strip().lower()
            if st in ASSET_DONE or st in ASSET_OUT or st.startswith("placed"):
                continue
            open_assets.append({"asset_id": a.get("asset_id"), "status": st})
    return {"scanned": [str(f) for f, _ in files], "text_hits": uniq[:20], "open_assets": open_assets}


def ocr_placeholders(cut: Path) -> dict:
    """OCR one frame per second for placeholder words (Apple Vision through tools.shared.vision)."""
    from tools.shared import vision

    if not vision.vision_available():
        return {"skipped": "no Apple Vision OCR (skipped_platform_unsupported); run on macOS with pyobjc"}
    hits, n = [], 0
    with tempfile.TemporaryDirectory() as td:
        sh(["ffmpeg", "-v", "error", "-i", str(cut), "-vf", "fps=1", str(Path(td) / "f%04d.png")])
        for f in sorted(Path(td).glob("f*.png")):
            n += 1
            res = vision.ocr_tiled_lines(f, phrases=None)
            if res.status != "ok":
                continue
            for item in res.items:
                t = item["text"]
                if PLACEHOLDER.search(t) or re.search(r"stand[- ]in\b", t, re.I):
                    hits.append({"t_s": int(f.stem[1:]) - 1, "text": t})
    return {"frames": n, "hits": hits[:20]}


def loop_check(cut: Path) -> dict:
    """The loop seam of a Short (picture and sound), from lib/motion/seam.py."""
    sys.path.insert(0, str(_root() / "studio-plugin"))
    from tools.motion.runtime import seam
    rep = seam.check(cut, "short")
    return {"experiment": "loop-shorts", "passed": rep["passed"], "picture": rep["picture"], "audio": rep["audio"],
            "flags": [{k: f[k] for k in ("check", "severity", "detail", "fix")} for f in rep["flags"]]}


def loop_failures(lp: dict) -> list:
    blocks = {f["check"] for f in lp["flags"] if f["severity"] == "block"}
    return (["loop_seam"] if blocks & {"seam_jump", "seam_structure", "period_repeat"} else []) + \
           (["loop_audio"] if blocks & {"audio_fades_out", "audio_silent_end"} else [])


def self_test() -> int:
    """The SAR rule and the loop block on lavfi fixtures (the whisper and loudness checks need a real cut)."""
    results = []
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=108x192:r=30:d=2", "-vf", "setsar=1",
            "-c:v", "libx264", str(t / "sq.mp4")])
        sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=108x192:r=30:d=2", "-vf", "setsar=4/3",
            "-c:v", "libx264", str(t / "wide.mp4")])
        for name, want in (("sq.mp4", True), ("wide.mp4", False)):
            st = json.loads(sh(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=sample_aspect_ratio", "-of", "json", str(t / name)]).stdout)["streams"][0]
            results.append((f"sar {name} {'passes' if want else 'fails'}", sar_ok(st) == want, st))
        # a loop: the same scrolling picture start to end with steady sound passes; a hard change at the end and a
        # fade to silence fail
        vf = "geq=lum='128+100*sin(2*PI*(X/W+T/4))':cb=128:cr=128,format=yuv420p"
        sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=108x192:r=30:d=4", "-f", "lavfi", "-i",
            "aevalsrc='0.3*cos(2*PI*440*t)':s=48000:d=4", "-vf", vf, "-c:v", "libx264", "-crf", "10", "-c:a", "pcm_s16le",
            "-shortest", str(t / "loop.mov")])
        sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=108x192:r=30:d=4", "-f", "lavfi", "-i",
            "aevalsrc='0.3*cos(2*PI*440*t)':s=48000:d=4", "-vf", vf + ",drawbox=enable='gte(t,3.5)':color=black:t=fill",
            "-af", "afade=t=out:st=3:d=1", "-c:v", "libx264", "-crf", "10", "-c:a", "pcm_s16le", "-shortest", str(t / "end.mov")])
        good, bad = loop_check(t / "loop.mov"), loop_check(t / "end.mov")
        results.append(("a seamless loop passes", good["passed"] and not loop_failures(good), good))
        results.append(("an end that cuts away and fades fails loop_seam and loop_audio",
                        loop_failures(bad) == ["loop_seam", "loop_audio"], bad))
        # placeholders: a named graphic with a STAND-IN card and a planned asset fail; notes, attributes and scripts don't
        pj = t / "proj"; (pj / "assets/motion/short/build").mkdir(parents=True); (pj / "assets/motion/board-x/build").mkdir(parents=True)
        (pj / "assets/motion/short/scenes.json").write_text(json.dumps({"_note": "TODO later", "scenes": [
            {"id": "b", "own_graphic": "board-x", "cta": {"text": "Follow"}}]}))
        (pj / "assets/motion/short/build/index.html").write_text('<div data-x="TODO"><!-- PLACEHOLDER --><script>// TODO</script>Hi</div>')
        (pj / "assets/motion/board-x/build/index.html").write_text('<div class="demo-tag">STAND-IN: DEMO SCREEN TO RECORD</div>')
        (pj / "short-visual-plan.json").write_text(json.dumps({"assets": [{"asset_id": "a1", "status": "ready"},
            {"asset_id": "a2", "status": "planned"}, {"asset_id": "a3", "status": "dropped"}, {"asset_id": "a4", "status": "placed in p1"}]}))
        pc = placeholder_check(pj)
        results.append(("a STAND-IN card on a named graphic and a planned asset fail",
                        [h["file"] for h in pc["text_hits"]] == ["assets/motion/board-x/build/index.html"]
                        and [a["asset_id"] for a in pc["open_assets"]] == ["a2"], pc))
        (pj / "assets/motion/board-x/build/index.html").write_text('<div>Gmail</div>')
        (pj / "short-visual-plan.json").write_text(json.dumps({"assets": [{"asset_id": "a1", "status": "done"}]}))
        pc = placeholder_check(pj)
        results.append(("a clean composition with ready assets passes", not pc["text_hits"] and not pc["open_assets"], pc))
    # the transcript match: two- and three-letter lines are found wherever whisper heard them (the old 3-character
    # stride missed "Yes." and "No."), a missing line still fails, and a line the full pass dropped at a seam passes
    # once a window transcript has it
    heard = norm("Yes, this is the series How AI agents actually work. Does it read every one? No. It reads the list.")
    rows = transcript_rows([{"id": "B1", "text": "Yes."}, {"id": "B5", "text": "No. It reads the list."},
                            {"id": "B9", "text": "Nothing like this was said."}], heard)
    sc = {r["sentence"]: r["score"] for r in rows}
    results.append(("short lines Yes. and No. match at 1.0; an unspoken line stays low",
                    sc["Yes."] == 1.0 and sc["No."] == 1.0 and sc["Nothing like this was said."] < 0.80, sc))
    full = norm("Claude Code calls that a fork. It doesn't called prompt caching.")
    win = norm("Claude Code calls that a fork it doesn't have to reread your chat from scratch that's called prompt caching")
    rows = transcript_rows([{"id": "B10", "text": "It doesn't have to reread your chat from scratch."},
                            {"id": "B11", "text": "Start with one agent."}], full)
    fixed = rescue_rows(rows, [win])
    results.append(("a line dropped by the full pass passes on its window; a line in neither still fails",
                    rows[0]["score"] < 0.80 and fixed[0]["score"] >= 0.95 and fixed[0].get("rescored_in_window")
                    and fixed[1]["score"] < 0.80 and not fixed[1].get("rescored_in_window"), fixed))
    bad_ = [(n, i) for n, ok, i in results if not ok]
    print(json.dumps({"self_test": "pass" if not bad_ else "fail", "checks": len(results), "failed": [n for n, _ in bad_],
                      **({"detail": {n: i for n, i in bad_}} if bad_ else {})}, indent=1, default=str))
    return 1 if bad_ else 0


def main():
    if "--self-test" in sys.argv[1:]:
        sys.exit(self_test())
    from tools.editing.editorial import mix_composition

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cut", type=Path); ap.add_argument("--packet", type=Path, required=True)
    ap.add_argument("--loop", action="store_true", help="check the loop seam (default when the packet has loop)")
    ap.add_argument("--probe", type=Path); ap.add_argument("--probe-times", type=float, nargs="*")
    ap.add_argument("--build", type=Path, help="the composition's build/ folder: its placements.json names planned dips "
                    "to black (zoom-through black_at), which are not counted as black-frame faults; its scenes.json and "
                    "index.html are scanned for placeholders (default <project>/assets/motion/short/build)")
    ap.add_argument("--project", type=Path, help="the video project (default: the packet's folder)")
    ap.add_argument("--no-ocr", action="store_true", help="skip the one-frame-a-second placeholder OCR")
    ap.add_argument("--lang", choices=["hinglish"], help="a language version: skip the whisper match, run tools/localize/qa.py")
    ap.add_argument("--words", type=Path); ap.add_argument("--chunks", type=Path); ap.add_argument("--lines-tts", type=Path)
    ap.add_argument("--timeline", type=Path, help="--lang: the narration master timeline (timeline.json / timeline-hi.json)")
    mix_composition.add_stem_arguments(ap)
    a = ap.parse_args()
    mix_composition.check_stem_arguments(ap, a)
    res, fails = {}, []
    v = sh(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate,sample_aspect_ratio",
            "-show_entries", "format=duration", "-of", "json", str(a.cut)])
    info = json.loads(v.stdout); st = info["streams"][0]; d = float(info["format"]["duration"])
    res["format"] = {"w": st["width"], "h": st["height"], "fps": st["r_frame_rate"], "duration_s": round(d, 2)}
    if (st["width"], st["height"]) != (1080, 1920) or st["r_frame_rate"] not in ("30/1", "30000/1000"):
        fails.append("format")
    res["format"]["sar"] = st.get("sample_aspect_ratio")
    if not sar_ok(st):
        fails.append("sar")
    e = sh(["ffmpeg", "-nostats", "-i", str(a.cut), "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
    I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", e)[-1]); pk = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e)[-1])
    res["loudness"] = {"lufs": I, "peak_db": pk}
    if abs(I + 14) > 1 or pk > -1.0:
        fails.append("loudness")
    try:
        voice_report = (mix_composition.report_from_stems(a.cut, a.voice_stem, a.voice_timing, a.sfx_stem)
                        if a.voice_stem else mix_composition.read_mix_report(a.cut))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        voice_report = {"status": "warn", "detail": f"could not measure voice over the mix: {error}"}
    res["voice_over_mix"] = voice_report or {
        "status": "warn", "detail": "supply aligned stems or a matching mix_composition report",
    }
    if res["voice_over_mix"]["status"] == "fail":
        fails.append("voice_over_mix")
    b = sh(["ffmpeg", "-nostats", "-i", str(a.cut), "-vf", "blackdetect=d=0.03:pic_th=0.98", "-an", "-f", "null", "-"]).stderr
    starts = [float(x) for x in re.findall(r"black_start:\s*([\d.]+)", b)]
    planned = []
    if a.build and (a.build / "placements.json").exists():
        planned = [float(p["black_at"]) for p in json.loads((a.build / "placements.json").read_text()) if "black_at" in p]
    # a dip the composition planned (zoom-through goes through black by design) is reported, not failed
    faults = [x for x in starts if not any(abs(x - pa) <= 0.35 for pa in planned)]
    res["black_frames"] = len(faults)
    if len(starts) > len(faults):
        res["planned_black"] = [round(x, 2) for x in starts if x not in faults]
    if faults:
        fails.append("black_frames")
    # the last half second against the frame just before it: a jump there is a shot change the take carried in
    raw = subprocess.run(["ffmpeg", "-v", "error", "-sseof", "-0.6", "-i", str(a.cut), "-vf", "scale=54:96,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    tail = [raw[i:i + 54 * 96] for i in range(0, len(raw) - 54 * 96 + 1, 54 * 96)]
    jumps = [sum(abs(x - y) for x, y in zip(tail[k], tail[k + 1])) / (54 * 96) for k in range(len(tail) - 1)]
    res["end_jump"] = round(max(jumps), 1) if jumps else 0.0
    if jumps and max(jumps) > 40:
        fails.append("ends_on_another_shot")
    rows = []
    if a.lang:
        try:
            from tools.localize import qa as LQ
        except ImportError:
            sys.exit(f"FAIL lang: --lang {a.lang} requires optional tools.localize.qa")
        if not (a.words and a.chunks and a.lines_tts and a.timeline):
            sys.exit("--lang needs --words, --chunks, --lines-tts and --timeline")
        lc = LQ.checks(a.cut, json.loads(a.words.read_text()), a.chunks, a.lines_tts,
                       LQ.narration_end_from_timeline(a.timeline), a.timeline)
        res["transcript"] = f"not applicable ({a.lang}): whisper can't read it"
        res["language_checks"] = lc
        fails += [f"lang:{c['check']}" for c in lc if c["status"] == "fail"]
    else:
        with tempfile.TemporaryDirectory() as td:
            w = Path(td) / "a.wav"
            sh(["ffmpeg", "-v", "error", "-y", "-i", str(a.cut), "-ac", "1", "-ar", "16000", str(w)])
            # -mc 0: no text context between segments. With context, a 2:17 narration looped on an earlier line ("I love you."
            # x20) and skipped 30 s of real speech (Elon 2008 Part 2 v06, 2026-10-23); the audio itself transcribed cleanly.
            sh(["whisper-cli", "-m", str(MODEL), "-f", str(w), "-l", "en", "-np", "-mc", "0", "-otxt", "-of", str(Path(td) / "t")])
            txt = Path(td) / "t.txt"
            if not txt.exists():
                sys.exit(f"FAIL transcript: whisper produced no text (is whisper-cli installed and {MODEL} present? does the cut have audio?)")
            heard = norm(txt.read_text())
            p = json.loads(a.packet.read_text())
            rows = transcript_rows(p["beats"], heard)
            if any(r["score"] < 0.80 for r in rows):
                # whole-file whisper with -mc 0 can drop a few words at a segment seam (Part 7 v07 B10, 2026-12-02:
                # "have to reread your chat from scratch" missing from the full pass, heard cleanly in a 12 s window);
                # re-hear the cut in overlapping windows and take each low line's best match there
                rows = rescue_rows(rows, window_texts(w, Path(td), d))
        res["transcript"] = rows
        low = [r for r in rows if r["score"] < 0.80]
        if low:
            fails.append("transcript")
    if a.probe:
        times = a.probe_times or [round(d * (i + 0.5) / 24, 2) for i in range(24)]
        sh([sys.executable, str(SHEET), str(a.cut), str(a.probe), "--cols", "8", "--width", "240", *map(str, times)])
        res["probe"] = {"sheet": str(a.probe), "times": times}
    pk = json.loads(a.packet.read_text())
    if a.loop or pk.get("loop") or pk.get("loop_experiment"):
        res["loop"] = loop_check(a.cut)
        fails += loop_failures(res["loop"])
    project = a.project or a.packet.resolve().parent
    ph = placeholder_check(project, a.build)
    if not a.no_ocr:
        ph["ocr"] = ocr_placeholders(a.cut)
    res["placeholders"] = ph
    if ph["text_hits"] or (ph.get("ocr") or {}).get("hits"):
        fails.append("placeholder_text")
    if ph["open_assets"]:
        fails.append("assets_not_ready")
    res["failures"] = fails
    out = a.cut.with_suffix(".verify.json"); out.write_text(json.dumps(res, indent=1))
    print(f"{'PASS' if not fails else 'FAIL ' + ', '.join(fails)}  {res['format']}  {res['loudness']}  black={res['black_frames']}")
    print(f"  voice over mix {res['voice_over_mix']['status']}: {res['voice_over_mix']['detail']}")
    for r in sorted(rows, key=lambda r: r["score"])[:3]:
        print(f"  lowest {r['score']:.2f} {r['beat']}: {r['sentence']}")
    for h in ph["text_hits"][:5] + (ph.get("ocr") or {}).get("hits", [])[:5]:
        print(f"  placeholder {h.get('file') or str(h['t_s']) + ' s'}: {h['text']}")
    for o in ph["open_assets"][:8]:
        print(f"  asset not ready: {o['asset_id']} ({o['status']}); finish it, or mark it dropped in short-visual-plan.json")
    for f in (res.get("loop") or {}).get("flags", []):
        print(f"  loop {f['severity']}: {f['detail']}\n       fix: {f['fix']}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    reexec_in_workspace_venv("numpy")
    main()
