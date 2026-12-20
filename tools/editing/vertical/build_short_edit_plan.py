#!/usr/bin/env python3
"""Draft short-edit-plan.json for a vertical Short from its script packet, visual plan and the project's files.

Discovery (newest version folder first, every pick recorded in `sources` so Sid can see why):
- picture + SFX: assets/motion/v*/<beat>/renders/<beat>-picture.mp4 and <beat>-sfx.wav
- narration: the narration file whose recorded text (lines.tsv / lines.txt in assets/audio/narration*) equals the
  locked beat text; a beat spoken in two files (e.g. b3 + b3tail) gets both. Falls back to the page's mix-report.json.
- twin: assets/presenter/*/receipt.json clips whose source audio names the beat (1-B6.mp3 -> B6)
- layout: the visual plan's layout, else the packet's visual_intent (split -> split, face -> face, else full)
- twin crop: DEFAULT_TWIN_CROP, or "auto" with --auto-frame (assemble_short.py frames it on the measured face)
- caption: seam on splits; none on full pages whose final frame has art in the low caption band; low otherwise
- sample inserts (compare beats): from --overrides {"beats": {"B3": {"inserts": [...]}}}; the narration is split
  after each insert's `after_text` using local whisper word timing (free).

Usage: build_short_edit_plan.py --project <VID dir> --out <plan.json> [--overrides o.json] [--real-voice] [--auto-frame]
Exit 2 when the plan has open problems (it is still written, with `problems`).
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import difflib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import tools.editing.vertical.short_edit_lib as L  # noqa: E402

L.reexec_in_venv("numpy")

VISUAL_LAYOUT = {"full-face": "face", "split-graphic-face": "split", "full-graphic-page": "full", "text-punch-card": "full",
                 "full-screen": "full", "broll-full-bleed": "full", "face-pip-screen": "custom"}
LOW_BAND = (100, 1380, 980, 1580)  # where a low caption box lands (two lines, ending by y 1580)


def vkey(p: Path) -> int:
    m = re.search(r"-?v(\d+)$", p.name)
    return int(m.group(1)) if m else 0


def rel(root: Path, p: Path) -> str:
    return os.path.relpath(p, root)


def ntext(t: str) -> list[str]:
    return [L.norm(w) for w in t.split() if L.norm(w)]


def narration_texts(root: Path) -> list[tuple[Path, str]]:
    """(file, recorded text) for every narration line file, newest folder first."""
    out = []
    for d in sorted((root / "assets/audio").glob("narration*"), key=vkey, reverse=True):
        tsv, txt = d / "lines.tsv", d / "lines.txt"
        if tsv.is_file():
            for line in tsv.read_text().splitlines():
                if "\t" in line:
                    name, text = line.split("\t", 1)
                    for f in sorted(d.glob(f"{name}.*")):
                        if f.suffix in (".mp3", ".wav", ".m4a"):
                            out.append((f, text.strip()))
                            break
        if txt.is_file():
            for i, text in enumerate(txt.read_text().splitlines(), 1):
                cands = [f for f in sorted(d.glob(f"{i:03d}-*")) if "--" not in f.name and f.suffix in (".mp3", ".wav")]
                if cands and text.strip():
                    out.append((cands[0], text.strip()))
    return out


def find_narration(root: Path, beat: dict, texts, mix_report: Path | None, notes: list) -> list[dict]:
    want = ntext(beat["text"])
    for f, t in texts:  # one file that says the whole beat
        if ntext(t) == want:
            notes.append(f"narration matched by text: {rel(root, f)}")
            return [{"kind": "narration", "path": rel(root, f), "text": t}]
    for f, t in texts:  # a file that says the start, plus files for the rest
        head = ntext(t)
        if head and want[:len(head)] == head and len(head) < len(want):
            parts, k = [{"kind": "narration", "path": rel(root, f), "text": t}], len(head)
            while k < len(want):
                nxt = next(((g, u) for g, u in texts if ntext(u) and want[k:k + len(ntext(u))] == ntext(u)), None)
                if not nxt:
                    break
                parts.append({"kind": "narration", "path": rel(root, nxt[0]), "text": nxt[1]})
                k += len(ntext(nxt[1]))
            if k == len(want):
                notes.append("narration matched by text across files: " + " + ".join(p["path"] for p in parts))
                return parts
    if mix_report and mix_report.is_file():
        name = json.loads(mix_report.read_text()).get("narration")
        if name:
            cands = [root / "assets/audio" / name] + sorted((root / "assets/audio").rglob(Path(name).name))
            f = next((c for c in cands if c.is_file()), None)
            if f:
                notes.append(f"narration from mix-report.json (text NOT verified against the beat): {rel(root, f)}")
                return [{"kind": "narration", "path": rel(root, f), "text": beat["text"]}]
    return []


def find_picture(root: Path, bid: str):
    b = bid.lower()
    for d in sorted((root / "assets/motion").glob("v*"), key=vkey, reverse=True):
        pic = d / b / "renders" / f"{b}-picture.mp4"
        if pic.is_file():
            sfx = d / b / "renders" / f"{b}-sfx.wav"
            return pic, (sfx if sfx.is_file() else None), d / b / "renders" / "mix-report.json"
    return None, None, None


def find_twin(root: Path, bid: str) -> list[Path]:
    rx = re.compile(rf"(^|[-_]){re.escape(bid)}([a-z])?$", re.I)
    for rec in sorted((root / "assets/presenter").glob("*/receipt.json"), key=lambda p: vkey(p.parent), reverse=True):
        clips = []
        for c in json.loads(rec.read_text()).get("clips", []):
            if c.get("status") == "completed" and rx.search(Path(c.get("source_audio", "")).stem):
                f = rec.parent / f"line{int(c['n']):03d}.mp4"
                if f.is_file():
                    clips.append(f)
        if clips:
            return clips
    return []


def low_band_art(pic: Path, work: Path, tag: str) -> int:
    rgb = L.last_frame_rgb(pic, work, tag)
    if rgb.shape[0] != L.H:
        return 0
    x0, y0, x1, y1 = LOW_BAND
    return int(L.art_mask(rgb)[y0:y1, x0:x1].sum())


def resolve_inserts(root: Path, beat: dict, inserts: list, work: Path, notes: list) -> list[dict]:
    """Split the beat's narration after each insert's after_text and put the sample there."""
    parts = beat["audio"]
    exp = []  # (part index, word)
    for i, p in enumerate(parts):
        exp += [(i, w) for w in p["text"].split()]
    times = {}
    for i, p in enumerate(parts):
        heard = L.whisper_words(L.rp(root, p["path"]), work, f"{beat['id']}-{i}")
        words = p["text"].split()
        A, B = [L.norm(w) for w in words], [L.norm(t) for _, _, t in heard]
        t = [None] * len(words)
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
            if op == "equal":
                for k in range(i2 - i1):
                    t[i1 + k] = heard[j1 + k][:2]
        times[i] = t
    cuts = {}  # part index -> [(split time or None at end, insert)]
    for ins in inserts:
        target = ntext(ins["after_text"])
        flat = [L.norm(w) for _, w in exp]
        k = next((j + len(target) - 1 for j in range(len(flat)) if flat[j:j + len(target)] == target), None)
        if k is None:
            raise SystemExit(f"{beat['id']}: after_text not found in narration: {ins['after_text']!r}")
        pi = exp[k][0]
        wi = k - sum(1 for q, _ in exp[:k] if q != pi)
        tw = times[pi]
        if wi + 1 < len(tw) and ins.get("split_at") is not None:
            at = float(ins["split_at"])
            notes.append(f"sample {ins['label']} inserted at {at:.3f} s of {parts[pi]['path']} (split_at given)")
        elif wi + 1 < len(tw):
            if not (tw[wi] and tw[wi + 1]):
                raise SystemExit(f"{beat['id']}: whisper did not time the words around {ins['after_text']!r}; give split_at")
            at = round((tw[wi][1] + tw[wi + 1][0]) / 2, 3)
            notes.append(f"sample {ins['label']} inserted at {at:.3f} s of {parts[pi]['path']} "
                         f"(word end {tw[wi][1]:.2f}, next word {tw[wi + 1][0]:.2f})")
        else:
            at = None
        cuts.setdefault(pi, []).append((at, wi, ins))
    out = []
    for i, p in enumerate(parts):
        words, start, w0 = p["text"].split(), p.get("start", 0.0), 0
        for at, wi, ins in sorted(cuts.get(i, []), key=lambda c: c[1]):
            if at is not None:
                out.append({**p, "start": start, "end": at, "text": " ".join(words[w0:wi + 1])})
                start, w0 = at, wi + 1
            sample = {"kind": "sample", **{k: v for k, v in ins.items() if k not in ("after_text", "split_at")}}
            if at is None:
                out.append({**p, "start": start, "end": p.get("end"), "text": " ".join(words[w0:])})
                w0 = len(words)
            out.append(sample)
        if w0 < len(words):
            out.append({**p, "start": start, "end": p.get("end"), "text": " ".join(words[w0:])})
    for q in out:
        if q.get("kind") == "narration" and not q.get("start"):
            q.pop("start", None)
    return out


def build(project: Path, script: Path, visual: Path | None, overrides: dict, real_voice: bool, work: Path,
          auto_frame: bool = False) -> dict:
    root = project.resolve()
    packet = json.loads(script.read_text())
    vplan = json.loads(visual.read_text()) if visual and visual.is_file() else None
    vbeats = {b["beat_id"]: b for b in (vplan or {}).get("beats", [])}
    texts = narration_texts(root)
    ob = (overrides or {}).get("beats", {})
    problems, beats = [], []
    if packet.get("status") != "locked":
        problems_warn = f"script packet status is {packet.get('status')!r}, not locked: label the cut a rough review copy"
    else:
        problems_warn = None
    for sb in packet["beats"]:
        bid, notes = sb["id"], []
        beat = {"id": bid, "text": sb["text"]}
        o = dict(ob.get(bid, {}))
        pic, sfx, mixrep = find_picture(root, bid)
        twin = find_twin(root, bid)
        vb = vbeats.get(bid)
        if vb:
            layout = VISUAL_LAYOUT.get(vb.get("layout"), "custom")
            notes.append(f"layout from visual plan: {vb.get('layout')}")
        else:
            layout = {"split": "split", "face": "face"}.get(sb.get("visual_intent"), "full")
            notes.append(f"layout from packet visual_intent: {sb.get('visual_intent')} (no visual plan)")
        if pic is not None:
            w, h = L.size(pic)
            if layout == "full" and h == 960 and twin:
                layout = "split"
                notes.append("picture is a 1080x960 top panel and a twin clip exists: split")
            if layout == "split" and h != 960:
                beat["todo"] = f"split beat but picture is {w}x{h}, expected 1080x960"
        if pic is not None and layout != "face":
            beat["picture"], notes = rel(root, pic), notes + [f"picture: {rel(root, pic)}"]
            if sfx:
                beat["sfx"] = rel(root, sfx)
        if layout in ("split", "face"):
            if twin:
                beat["twin"] = [rel(root, t) for t in twin]
                beat["twin_crop"] = "auto" if auto_frame else L.DEFAULT_TWIN_CROP[layout]
                notes.append("twin from receipt: " + ", ".join(beat["twin"]))
                if auto_frame:
                    notes.append("twin_crop auto: assemble_short.py places the crop on the measured face (lib/reframe.py)")
            else:
                beat["todo"] = "no completed twin clip names this beat (make-avatar-video)"
            beat["audio"] = [{"kind": "twin"}]
        else:
            beat["audio"] = find_narration(root, sb, texts, mixrep, notes)
            if not beat["audio"]:
                beat["todo"] = "no narration file found for this beat's text"
            if not beat.get("picture"):
                beat["todo"] = "no graphic render (<beat>-picture.mp4) found"
        inserts = o.pop("inserts", None)
        if inserts and beat.get("audio") and not beat.get("todo"):
            beat["audio"] = resolve_inserts(root, beat, inserts, work, notes)
            layout = "compare"
        beat["layout"] = layout
        # caption placement
        if layout == "split":
            beat["caption"] = "seam"
        elif layout == "full" and sb.get("intent") == "hook":
            # the hook page carries its own labels (pilot v4, approved by Sid 2026-10-12)
            beat["caption"], beat["caption_reason"] = "none", "hook page carries its own labels"
        elif layout in ("full", "compare") and beat.get("picture"):
            px = low_band_art(L.rp(root, beat["picture"]), work, bid)
            if px > 150:
                beat["caption"], beat["caption_reason"] = "none", f"final frame has {px} art px in the low caption band"
            else:
                beat["caption"] = "low"
        else:
            beat["caption"] = "low"
        beat.update(o)
        beat["sources"] = notes
        beats.append(beat)
    synthetic_avatar = any(b.get("twin") for b in beats)
    plan = {
        "schema_version": 1,
        "project": packet.get("project_id", root.name),
        "project_root": str(root),
        "slug": re.sub(r"^VID-\d{4}-\d{2}-", "", root.name),
        "status": "draft",
        "script_ref": {"path": rel(root, script.resolve()), "sha256": L.sha256(script), "status": packet.get("status")},
        "visual_plan_ref": {"path": rel(root, visual.resolve()), "sha256": L.sha256(visual)} if vplan else None,
        "canvas": {"width": L.W, "height": L.H, "fps": L.FPS},
        "audio": {"lufs": -14, "true_peak": -1.5, "lra": 11},
        "captions": {k: v for k, v in L.DEFAULT_CAPTIONS.items() if k in ("enabled", "low_bottom_px", "seam_top_px", "linger_s", "max_cue_s", "max_line_chars")},
        "disclosure": {
            "synthetic_voice": not real_voice,
            "synthetic_avatar": synthetic_avatar,
            "note": ("" if real_voice and not synthetic_avatar else
                     "Synthetic voice" + (" and AI twin" if synthetic_avatar else "") +
                     ": set the platform AI-content label at upload (YouTube altered or synthetic content, TikTok AI-generated, Instagram AI info)."),
        },
        "beats": beats,
    }
    for k, v in (overrides or {}).items():
        if k != "beats":
            plan[k] = v
    problems = L.validate_plan(plan, root)
    plan["warnings"] = [problems_warn] if problems_warn else []
    plan["problems"] = problems
    return plan


def self_test() -> int:
    import subprocess
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "VID-2026-01-fixture"
        make_fixture(root)
        out = root / "edit/short-edit-plan.json"
        ov = root / "overrides.json"
        ov.write_text(json.dumps({"beats": {"B2": {"inserts": [{"after_text": "Listen to this.", "path": "samples/s.wav",
                                                                 "start": 0.0, "end": 1.0, "label": "SAMPLE", "text": "sample words",
                                                                 "split_at": 0.9}]}}}))
        r = subprocess.run([sys.executable, __file__, "--project", str(root), "--out", str(out), "--overrides", str(ov), "--no-whisper"],
                           capture_output=True, text=True)
        plan = json.loads(out.read_text())
        b = {x["id"]: x for x in plan["beats"]}
        checks = {
            "exit 0": r.returncode == 0,
            "B1 full, caption none (art in band)": b["B1"]["layout"] == "full" and b["B1"]["caption"] == "none",
            "B1 narration matched by text": b["B1"]["audio"][0]["path"].endswith("narration-v2/b1.mp3"),
            "B2 compare with sample": b["B2"]["layout"] == "compare" and [p["kind"] for p in b["B2"]["audio"]] == ["narration", "sample", "narration"],
            "B2 split at 0.9": b["B2"]["audio"][0]["end"] == 0.9 and b["B2"]["audio"][2]["start"] == 0.9,
            "B2 caption low": b["B2"]["caption"] == "low",
            "B3 split with twin": b["B3"]["layout"] == "split" and b["B3"]["twin"] == ["assets/presenter/twin-v1/line001.mp4"],
            "disclosure note": bool(plan["disclosure"]["note"]) and plan["disclosure"]["synthetic_avatar"],
            "draft warning": bool(plan["warnings"]),
        }
        for k, v in checks.items():
            print(("PASS " if v else "FAIL ") + k)
        if not all(checks.values()):
            print(r.stdout, r.stderr)
        return 0 if all(checks.values()) else 1


def make_fixture(root: Path):
    """Tiny project: B1 full page (art in caption band), B2 page with a played sample, B3 split with a twin clip."""
    def ff(*a):
        L.run(["ffmpeg", "-v", "error", "-y", *a])
    paper = "0xFBF8F1"
    for b, (h, band) in {"b1": (1920, True), "b2": (1920, False), "b3": (960, False)}.items():
        d = root / "assets/motion/v2" / b / "renders"
        d.mkdir(parents=True)
        box = "drawbox=x=200:y=1400:w=600:h=120:c=black:t=fill" if band else "drawbox=x=200:y=300:w=600:h=300:c=black:t=fill"
        if h == 960:
            box = "drawbox=x=200:y=300:w=600:h=300:c=black:t=fill"
        ff("-f", "lavfi", "-i", f"color=c={paper}:s=1080x{h}:r=30:d=1.5", "-vf", box, "-pix_fmt", "yuv420p", d / f"{b}-picture.mp4")
        ff("-f", "lavfi", "-i", "sine=f=880:d=1.5:sample_rate=48000", "-af", "volume=-20dB", d / f"{b}-sfx.wav")
    n = root / "assets/audio/narration-v2"
    n.mkdir(parents=True)
    ff("-f", "lavfi", "-i", "sine=f=220:d=1.8:sample_rate=48000", n / "b1.mp3")
    ff("-f", "lavfi", "-i", "sine=f=330:d=2.0:sample_rate=48000", n / "b2.mp3")
    (n / "lines.tsv").write_text("b1\tFirst beat says this.\nb2\tListen to this. That was it.\n")
    s = root / "samples"
    s.mkdir()
    ff("-f", "lavfi", "-i", "sine=f=500:d=1.2:sample_rate=48000", s / "s.wav")
    t = root / "assets/presenter/twin-v1"
    t.mkdir(parents=True)
    ff("-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=2", "-f", "lavfi", "-i", "sine=f=440:d=2:sample_rate=48000",
       "-shortest", "-pix_fmt", "yuv420p", t / "line001.mp4")
    (t / "receipt.json").write_text(json.dumps({"clips": [{"n": 1, "source_audio": "x/1-B3.mp3", "status": "completed"}]}))
    (root / "short-script.json").write_text(json.dumps({"project_id": root.name, "status": "draft", "beats": [
        {"id": "B1", "text": "First beat says this.", "visual_intent": "screen"},
        {"id": "B2", "text": "Listen to this. That was it.", "visual_intent": "graphic"},
        {"id": "B3", "text": "Third beat on the twin.", "visual_intent": "split"}]}))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--script", type=Path, help="default <project>/short-script.json")
    ap.add_argument("--visual-plan", type=Path, help="default <project>/short-visual-plan.json when present")
    ap.add_argument("--overrides", type=Path, help="JSON: {beats: {B3: {inserts: [...], caption: ..., ...}}, top-level keys}")
    ap.add_argument("--real-voice", action="store_true", help="narration is Sid's own recording (no synthetic voice)")
    ap.add_argument("--auto-frame", action="store_true",
                    help="(the default since 2026-10-21) twin beats get twin_crop \"auto\": the crop follows the face (lib/reframe.py)")
    ap.add_argument("--fixed-crop", action="store_true",
                    help="twin beats keep the constant DEFAULT_TWIN_CROP instead of the face-tracked crop")
    ap.add_argument("--no-whisper", action="store_true", help="(self-test) inserts must carry split_at")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not (a.project and a.out):
        ap.error("--project and --out are required")
    script = a.script or a.project / "short-script.json"
    visual = a.visual_plan or (a.project / "short-visual-plan.json")
    overrides = json.loads(a.overrides.read_text()) if a.overrides else {}
    if a.no_whisper:
        for b in overrides.get("beats", {}).values():
            for ins in b.get("inserts", []):
                if "split_at" not in ins:
                    raise SystemExit("--no-whisper needs split_at on every insert")
        L.whisper_words = lambda *x, **k: []  # split_at is used instead
    with tempfile.TemporaryDirectory() as tmp:
        plan = build(a.project, script, visual if visual.is_file() else None, overrides, a.real_voice, Path(tmp),
                     not a.fixed_crop)  # auto-framing is the default (Sid, 2026-10-21)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(plan, indent=1) + "\n")
    print(json.dumps({"plan": str(a.out), "beats": [(b["id"], b["layout"], b["caption"]) for b in plan["beats"]],
                      "warnings": plan["warnings"], "problems": plan["problems"]}, indent=1))
    return 2 if plan["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
