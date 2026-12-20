#!/usr/bin/env python3
"""Turn a software tutorial's frames into a time-ordered UI action log (which panel, which value, which key).

Built for the Waqas Qazi colour-grading study (2026-10-19): Sid wanted the button-level detail of screen
tutorials (panels, node labels, slider values, shortcuts), not just what was said. Reads the outputs of
edit_forensics.py (videos/<id>.json, ocr/<id>.json, optional vectors/gemma/<id>.npz) plus a transcript
(YouTube VTT with word timings, a whisper VTT, or a "[MM:SS] text" txt) and writes actions/<id>.md:

  time | what he says (first words of the line, trimmed) | what the screen shows | inferred action

Inferences are rules over OCR changes between consecutive OCR frames: a panel or tool name that appears,
a labelled number that changes (label=value pairs read off the same row), node numbers that appear or
disappear in the node graph, file names (.cube, .dctl, .drx), menu items and keyboard-shortcut overlays.
They are leads for an analyst, not facts: check a row against its frame (frames/<id>/NNNNNN.jpg) before
quoting it. OCR needs >=1280px frames from a 1080p source (edit_forensics extract --width 1280, ocr --accurate).

  tutorial_actions.py --out <study>/forensics --transcripts <study>/subs <study>/txt [--only ID ...]
  tutorial_actions.py --out ... --vocab my_app_vocab.json      # other software: {"panels": [...], ...}

Writes actions/<id>.md and actions/<id>.json (the rows), and actions/summary.json (counts per video).
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

RESOLVE = {
    "pages": ["Media", "Cut", "Edit", "Fusion", "Color", "Fairlight", "Deliver"],
    "panels": [
        "Primaries - Color Wheels", "Primaries - Color Bars", "Primaries - Log Wheels", "Log Wheels", "HDR",
        "HDR Palette", "Curves - Custom", "Hue vs Hue", "Hue vs Sat", "Hue vs Lum", "Lum vs Sat", "Sat vs Sat",
        "Sat vs Lum", "Color Warper", "Chroma Warp", "Hue - Saturation", "Qualifier", "Window", "Tracker",
        "Magic Mask", "Blur", "Key", "Sizing", "RGB Mixer", "Motion Effects", "Keyframes", "Film Look Creator",
        "Color Space Transform", "Color Slice", "DCTL", "Gallery", "LUTs", "Lightbox", "Node Graph", "Scopes",
        "Parade", "Waveform", "Vectorscope", "Histogram", "CIE Chromaticity", "Project Settings",
        "Color Management", "Render Settings", "PowerGrade", "PowerGrades", "Memories", "Stills",
        "Film Grain", "Halation", "Glow", "Texture Pop", "Contrast Pop", "Dehaze", "Face Refinement", "Relight",
        "Depth Map", "Color Compressor", "Gamut Mapping", "Gamut Limiter", "Noise Reduction", "Sharpen",
        "Shot Match", "Color Match", "Auto Color", "Lens Blur", "Defocus", "Color Stabilizer", "Astra",
        "Group Pre-Clip", "Group Post-Clip", "Pre-Clip", "Post-Clip", "Timeline", "Clips", "Effects",
        "OpenFX", "ResolveFX", "Library", "Inspector", "Metadata", "Lightbox", "Split Screen", "Wipe",
        "Info", "Smart Bins", "Color Groups", "Groups", "Versions", "Local Versions", "Layer Mixer",
        "Parallel Mixer", "Splitter", "Combiner", "Shared Node", "Compound Node", "Camera Raw",
        "Neutralizer", "Skin Tone", "Printer Lights", "Offset", "Exposure",
    ],
    "settings": [
        "Input Color Space", "Output Color Space", "Input Gamma", "Output Gamma", "Timeline color space",
        "Output color space", "Timeline Color Space", "Output Color Space", "Color science", "Color Science",
        "DaVinci Wide Gamut", "DaVinci Intermediate", "Rec.709", "Rec.709-A", "Rec.2020", "Gamma 2.4",
        "Gamma 2.2", "sRGB", "ACEScct", "ACES", "DaVinci YRGB", "DaVinci YRGB Color Managed", "Data Levels",
        "Tone Mapping", "Tone Mapping Method", "Gamut Mapping Method", "Saturation Compression",
        "Apply Forward OOTF", "Apply Inverse OOTF", "Use White Point Adaptation", "Arri LogC3", "Arri LogC4",
        "S-Log3", "S-Gamut3.Cine", "Canon Log", "Blackmagic Design Film", "Apple Log", "V-Log", "N-Log",
        "Cineon Film Log", "Linear", "Rec.709 (Scene)", "Color Space Aware", "Mac display color profiles",
    ],
    "menu": [
        "Add Node", "Add Serial", "Add Parallel", "Add Layer", "Add Outside", "Add Splitter/Combiner",
        "Add Alpha Output", "Add Source", "Node Label", "Node Cache", "Grab Still", "Apply Grade",
        "Append Node Graph", "Apply Grade from Still", "Generate LUT", "Export", "Import", "Reset",
        "Reset All Grades and Nodes", "Bypass", "Copy", "Paste", "Paste Attributes", "Render Cache",
        "Add to Render Queue", "Render", "Save As New Preset", "Color Group", "Assign to Group",
        "Add into a New Group", "Remove from Group", "Show Group Grades", "Shared Node", "Save as Shared Node",
        "Lock Node", "Clip Color", "Flags", "Compound Node", "Create Compound Node", "Show Compound Node",
        "Display LUT", "Update LUT List", "Open LUT Folder", "Export PowerGrade", "Import PowerGrade",
        "Stills Album", "Add PowerGrade Album", "Export Grade", "Import Grade", "Smart Filter",
    ],
    "params": [
        "Lift", "Gamma", "Gain", "Offset", "Contrast", "Pivot", "Saturation", "Sat", "Hue", "Lum Mix",
        "Temp", "Tint", "Mid/Detail", "MD", "Color Boost", "CB", "Shadows", "Highlights", "Black Point",
        "White Point", "Exposure", "Falloff", "Midtones", "Whites", "Blacks", "Dark", "Light", "Specular",
        "Global", "Amount", "Strength", "Radius", "Blend", "Key Output", "Gain", "Mix", "Density", "Grain",
        "Size", "Softness", "Opacity", "Undertones", "Mid Contrast",
    ],
}

SHORTCUT = re.compile(r"(?:\b(?:Alt|Opt(?:ion)?|Cmd|Command|Ctrl|Control|Shift)\b|[⌘⌥⇧⌃])\s*[+\-]?\s*"
                      r"(?:(?:Alt|Opt(?:ion)?|Cmd|Command|Ctrl|Control|Shift)\s*[+\-]\s*)?[A-Z0-9]\b", re.I)
FILENAME = re.compile(r"[\w\-. ]+\.(?:cube|dctl|drx|dpx|3dl|lut)\b", re.I)
NUMBER = re.compile(r"^[-+]?\d{1,5}(?:[.,]\d{1,4})?%?$")
NODE_NUM = re.compile(r"^0[1-9]$|^[1-3][0-9]$")
NODE_NUM_LOOSE = re.compile(r"^(0[1-9]|[1-3][0-9])(?:\s+\S{1,2})?$")  # "01 M": number plus an fx/HDR icon read as text
NODE_WORDS = {"idt", "odt", "bal", "balance", "look", "adj", "adjustment", "exp", "sat", "consat", "skin", "win", "iso",
              "cst", "grain", "halation", "glow", "nr", "sharpen", "texture", "charts", "contrast", "sky", "vignette",
              "neutral", "denoise", "expbal", "lookdna", "film", "printer", "matte", "key", "temp", "window"}


IGNORE_BIG = {"rode", "rde", "subscribe", "subscribed"}  # mic brand in a facecam, channel furniture


def norm(s):
    return re.sub(r"\s+", " ", s.strip())


def key(s):
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def build_vocab(extra=None):
    v = {k: list(vals) for k, vals in RESOLVE.items()}
    for k, vals in (extra or {}).items():
        v.setdefault(k, []).extend(vals)
    return {k: {key(x): x for x in vals if len(key(x)) >= 2} for k, vals in v.items()}


# ---------------------------------------------------------------- transcripts

TS = re.compile(r"(\d+):(\d\d):(\d\d)[.,](\d{3})\s*-->\s*(\d+):(\d\d):(\d\d)[.,](\d{3})")


def secs(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def read_vtt(path):
    """[(start, end, text)]: auto-caption VTTs keep only the newly spoken (word-tagged) line per cue."""
    lines, cues, cur = path.read_text(errors="ignore").splitlines(), [], None
    for ln in lines:
        m = TS.search(ln)
        if m:
            cur = [secs(*m.groups()[:4]), secs(*m.groups()[4:]), []]; cues.append(cur)
        elif cur is not None and ln.strip():
            cur[2].append(ln)
    tagged = any("<c>" in l for c in cues for l in c[2])
    out = []
    for s, e, ls in cues:
        if tagged:
            ls = [l for l in ls if "<c>" in l or re.search(r"<\d\d:", l)]
        txt = norm(re.sub(r"<[^>]+>", "", " ".join(ls)))
        if txt:
            out.append((s, e, txt))
    return out


def read_txt(path):
    out, rows = [], re.findall(r"\[(\d+):(\d\d)(?::(\d\d))?\]\s*(.*?)(?=\n\s*\[\d+:\d\d|\Z)", path.read_text(), re.S)
    for a, b, c, txt in rows:
        t = int(a) * 3600 + int(b) * 60 + int(c) if c else int(a) * 60 + int(b)
        words = txt.split()
        step = 30 / max(1, len(words))  # 30-second blocks: spread words evenly
        for i in range(0, len(words), 10):
            out.append((t + i * step, t + (i + 10) * step, " ".join(words[i:i + 10])))
    return out


def find_transcript(vid, dirs):
    raw = vid[3:] if vid.startswith("ig_") else vid
    for d in dirs:
        for name in (f"{raw}.en-orig.vtt", f"{raw}.en.vtt", f"{raw}.whisper.vtt"):
            if (d / name).exists():
                return read_vtt(d / name)
    for d in dirs:
        p = d / f"{raw}.txt"
        if p.exists():
            txt = p.read_text()
            if re.search(r"\[\d+:\d\d", txt):
                return read_txt(p)
            return [(-1.0, -1.0, ln) for ln in (norm(x) for x in txt.splitlines()) if ln]  # untimed: spread later
    return []


def said_at(cues, t, span=2.0, max_words=14):
    words = []
    for s, e, txt in cues:
        if e >= t - 0.5 and s <= t + span:
            words += txt.split()
    if not words:
        return ""
    w = words[:max_words]
    return " ".join(w) + (" ..." if len(words) > max_words else "")


# ---------------------------------------------------------------- per-frame reading

def read_frame(boxes, vocab):
    boxes = [b for b in boxes if b.get("conf", 1) >= 0.3 and b["text"].strip()]
    seen = {k: set() for k in ("pages", "panels", "settings", "menu")}
    for b in boxes:
        k = key(b["text"])
        for cat in seen:
            if k in vocab[cat]:
                seen[cat].add(vocab[cat][k])
            elif cat in ("panels", "settings", "menu") and len(k) >= 8:
                for vk, name in vocab[cat].items():
                    if len(vk) >= 8 and vk in k:
                        seen[cat].add(name)
    # label=value pairs on one row: label box, then a number box to its right
    labels = [b for b in boxes if re.search(r"[A-Za-z]{2,}", b["text"]) and len(b["text"]) <= 32
              and not NUMBER.match(b["text"].strip())]
    nums = [b for b in boxes if NUMBER.match(b["text"].strip())]
    pairs = {}
    for lb in labels:
        cy = lb["y"] + lb["h"] / 2
        best = None
        for nb in nums:
            ncy = nb["y"] + nb["h"] / 2
            dx = nb["x"] - (lb["x"] + lb["w"])
            if abs(ncy - cy) <= max(lb["h"], nb["h"]) * 0.7 and -0.005 <= dx <= 0.25:
                if best is None or dx < best[0]:
                    best = (dx, nb)
        if best:
            pairs[norm(lb["text"])] = best[1]["text"].strip().replace(",", ".")
    nodes = sorted({b["text"].strip() for b in boxes if NODE_NUM.match(b["text"].strip()) and b["h"] < 0.03})
    files = sorted({m.group(0).strip() for b in boxes for m in FILENAME.finditer(b["text"])})
    keys = sorted({m.group(0).strip() for b in boxes for m in SHORTCUT.finditer(b["text"])})
    words = {key(b["text"]) for b in boxes}
    # editor callouts and big titles (the creator's own labels, e.g. "Input Device Transform"): tall text boxes
    big = {norm(b["text"]) for b in boxes if b["h"] >= 0.028 and len(re.sub(r"[^A-Za-z]", "", b["text"])) >= 3
           and key(b["text"]) not in IGNORE_BIG}
    return {"pages": seen["pages"], "panels": seen["panels"], "settings": seen["settings"], "menu": seen["menu"],
            "pairs": pairs, "nodes": nodes, "files": files, "keys": keys, "words": words, "big": big, "n": len(boxes)}


def is_param(label, vocab):
    k = key(label)
    return any(k == p or k.startswith(p) for p in vocab["params"]) or len(k) <= 20


AMBIENT = {"Scopes", "Waveform", "Vectorscope", "Parade", "Histogram", "Timeline", "Library", "Lightbox", "Effects",
           "ResolveFX", "OpenFX", "Clips", "Gallery", "Node Graph", "Info", "Metadata", "Inspector", "Offset",
           "Exposure", "Keyframes"}  # always-open panes: shown, never an "opens" event
WINDOW = 8  # OCR frames of history for debouncing (16 s at one OCR frame per 2 s)


def diff(prev, cur, before, vocab, node_change=None):
    """Events between two consecutive OCR frames; `before` = union of the last WINDOW frames (debounces flicker)."""
    ev, shown = [], []
    new_panels = sorted(cur["panels"] - before["panels"] - AMBIENT)
    if new_panels:
        ev.append("opens " + ", ".join(new_panels))
    new_pages = sorted(cur["pages"] - prev["pages"])
    if new_pages and len(cur["pages"]) <= 2 and not (cur["pages"] & before["pages"]):
        ev.append("page " + ", ".join(new_pages))
    new_set = sorted(cur["settings"] - before["settings"])
    if new_set:
        ev.append("colour setting shown: " + ", ".join(new_set[:6]))
    new_menu = sorted(cur["menu"] - before["menu"])
    if new_menu:
        ev.append("menu: " + ", ".join(new_menu[:6]))
    changed = []
    for lab, val in cur["pairs"].items():
        old = prev["pairs"].get(lab)
        if old is not None and old != val and is_param(lab, vocab):
            changed.append(f"{lab} {old}->{val}")
    if changed:
        ev.append("sets " + "; ".join(changed[:8]))
    if node_change:
        a_, b_, ids = node_change
        ev.append(f"node graph {'grows' if b_ > a_ else 'shrinks'} {a_}->{b_} (node numbers {' '.join(ids)})")
    new_big = sorted(b for b in cur["big"] if key(b) not in {key(x) for x in before["big"]})
    if new_big:
        ev.append("on-screen label: " + " / ".join(f'"{b}"' for b in new_big[:4]))
    new_files = sorted(set(cur["files"]) - set(before["files"]))
    if new_files:
        ev.append("file: " + ", ".join(new_files[:4]))
    new_keys = sorted(set(cur["keys"]) - set(before["keys"]))
    if new_keys:
        ev.append("shortcut on screen: " + ", ".join(new_keys[:4]))
    tools = sorted(cur["panels"] - AMBIENT)
    if tools:
        shown.append("tools: " + ", ".join(tools[:6]))
    if cur["nodes"]:
        shown.append(f"nodes {len(cur['nodes'])} ({' '.join(cur['nodes'][:12])})")
    vals = [f"{k}={v}" for k, v in cur["pairs"].items() if is_param(k, vocab)]
    if vals:
        shown.append("; ".join(vals[:10]))
    if cur["settings"]:
        shown.append("settings: " + ", ".join(sorted(cur["settings"])[:5]))
    return ev, shown


def node_layout(boxes):
    """Node graph read off one frame: node numbers with the small label just above each, grouped into columns
    by x (nodes sharing a column are parallel or layered branches). Returns [] when fewer than 2 nodes show."""
    nums = [dict(b, text=m.group(1)) for b in boxes if b["h"] < 0.03 and (m := NODE_NUM_LOOSE.match(b["text"].strip()))]
    small = [b for b in boxes if b["h"] < 0.025 and re.search(r"[A-Za-z]", b["text"]) and len(b["text"]) <= 18]
    nodes = []
    for n in nums:
        nx = n["x"] + n["w"] / 2
        lab = [b for b in small if n["y"] - 0.07 <= b["y"] <= n["y"] - 0.005 and abs(b["x"] + b["w"] / 2 - nx) < 0.035]
        lab = min(lab, key=lambda b: n["y"] - b["y"], default=None)
        nodes.append({"n": n["text"].strip(), "label": norm(lab["text"]) if lab else "", "x": n["x"], "y": n["y"]})
    if len({d["n"] for d in nodes}) < len(nodes):
        nodes = []  # duplicate numbers = clip thumbnails strip, not a node graph
    # node labels OCR read without their number (tiny numbers are often missed): known node-label words
    used = {d["label"] for d in nodes}
    for b in small:
        t = b["text"].strip()  # unnumbered labels: lowercase only (panel captions like "Temp", "Exp" are capitalised)
        if key(t) in NODE_WORDS and t == t.lower() and norm(t) not in used and b["h"] < 0.02:
            nodes.append({"n": "?", "label": norm(b["text"]), "x": b["x"], "y": b["y"]})
    if len(nodes) < 2:
        return []
    cols = []
    for d in sorted(nodes, key=lambda d: d["x"]):
        if cols and abs(cols[-1][0]["x"] - d["x"]) < 0.02:
            cols[-1].append(d)
        else:
            cols.append([d])
    return cols


def layout_str(cols):
    out = []
    for c in cols:
        parts = [(d["label"] or d["n"]) if d["n"] == "?" or not d["label"] else f"{d['n']} {d['label']}"
                 for d in sorted(c, key=lambda d: d["y"])]
        out.append(parts[0] if len(parts) == 1 else "[" + " | ".join(parts) + "]")
    return " > ".join(out)


def node_trees(out, vid, frames_raw, fps):
    """Distinct labelled node layouts seen in a video, with first time, frames held and a frame reference."""
    seen = {}
    for f in frames_raw:
        cols = node_layout([b for b in f["boxes"] if b.get("conf", 1) >= 0.3])
        if not cols or sum(1 for c in cols for d in c if d["label"]) < 2:
            continue
        k = layout_str(cols)
        if k not in seen:
            seen[k] = {"layout": k, "first_t": f["t"], "frames": 0, "nodes": sum(len(c) for c in cols),
                       "parallel": any(len(c) > 1 for c in cols),
                       "frame": f"frames/{vid}/{int(round(f['t'] * fps)):06d}.jpg"}
        seen[k]["frames"] += 1
    return sorted((v for v in seen.values() if v["frames"] >= 2), key=lambda v: v["first_t"])


def fmt_t(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{int(t % 60):02d}" if t >= 3600 else f"{int(t // 60)}:{int(t % 60):02d}"


def cell(s):
    return s.replace("|", "/").replace("\n", " ")


def build(out, vid, tdirs, vocab, meta):
    rec = json.loads((out / "videos" / f"{vid}.json").read_text())
    ocr = json.loads((out / "ocr" / f"{vid}.json").read_text())
    fps = rec["frame_fps"]
    cues = find_transcript(vid, tdirs)
    if cues and cues[0][0] < 0:  # untimed transcript (reel): spread lines over the duration by word count
        total = sum(len(c[2].split()) for c in cues) or 1
        t, timed = 0.0, []
        for _, _, ln in cues:
            d = rec["duration"] * len(ln.split()) / total
            timed.append((t, t + d, ln)); t += d
        cues = timed
    frames = [(f["t"], read_frame(f["boxes"], vocab)) for f in ocr["frames"]]
    rows, hist = [], []
    empty = read_frame([], vocab)
    stable, run = 0, []  # node count: report only after it holds for 3 OCR frames (OCR misses small numbers)
    for i, (t, cur) in enumerate(frames):
        run = (run + [len(cur["nodes"])])[-3:]
        node_change = None
        if len(run) == 3 and run[0] == run[1] == run[2] and run[2] != stable and run[2] >= 1:
            node_change = (stable, run[2], cur["nodes"]); stable = run[2]
        prev = frames[i - 1][1] if i else empty
        before = {k: set().union(*[h[k] for h in hist]) if hist else set() for k in
                  ("panels", "pages", "settings", "menu")}
        before["files"] = set().union(*[set(h["files"]) for h in hist]) if hist else set()
        before["big"] = set().union(*[h["big"] for h in hist]) if hist else set()
        before["keys"] = set().union(*[set(h["keys"]) for h in hist]) if hist else set()
        ev, shown = diff(prev, cur, before, vocab, node_change)
        hist = (hist + [cur])[-WINDOW:]
        if ev:
            rows.append({"t": t, "frame": f"frames/{vid}/{int(round(t * fps)):06d}.jpg", "says": said_at(cues, t),
                         "screen": " / ".join(shown), "action": "; ".join(ev)})
    title = meta.get(vid, "")
    panel_counts = {}
    for _, f in frames:
        for p in f["panels"]:
            panel_counts[p] = panel_counts.get(p, 0) + 1
    md = [f"# UI action log: {vid}", "", f"{title}" if title else "",
          f"Duration {fmt_t(rec['duration'])}, {len(frames)} OCR frames (every {round(ocr['every'] / fps, 1)} s), "
          f"{len(rows)} action rows, transcript {'yes' if cues else 'none'}. Rows are machine leads from OCR "
          "changes; check the frame before quoting. 'Says' is the first words of the line at that time (reels without timed captions: estimated by word count).", "",
          "Panels on screen (OCR frames): " + ", ".join(f"{k} {v}" for k, v in
                                                       sorted(panel_counts.items(), key=lambda x: -x[1])[:15]), "",
          "| time | says | screen shows | inferred action | frame |", "|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {fmt_t(r['t'])} | {cell(r['says'])} | {cell(r['screen'])[:240]} | {cell(r['action'])[:300]} | "
                  f"{Path(r['frame']).name} |")
    trees = node_trees(out, vid, ocr["frames"], fps)
    if trees:
        md += ["", "## Labelled node layouts read off the node graph (OCR; held for 2+ OCR frames)", "",
               "| first seen | frames | nodes | layout (number label, [..|..] = same column) | frame |", "|---|---|---|---|---|"]
        md += [f"| {fmt_t(t['first_t'])} | {t['frames']} | {t['nodes']} | {cell(t['layout'])} | {Path(t['frame']).name} |"
               for t in trees]
    (out / "actions").mkdir(exist_ok=True)
    (out / "actions" / f"{vid}.md").write_text("\n".join(md) + "\n")
    (out / "actions" / f"{vid}.json").write_text(json.dumps({"id": vid, "rows": rows, "panels": panel_counts,
                                                                    "node_trees": trees}, indent=0))
    return {"id": vid, "title": title, "duration_s": round(rec["duration"]), "ocr_frames": len(frames),
            "rows": len(rows), "node_layouts": len(trees), "transcript": bool(cues), "top_panels": sorted(panel_counts, key=lambda k: -panel_counts[k])[:6]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True, help="edit_forensics output folder")
    ap.add_argument("--transcripts", type=Path, nargs="*", default=[])
    ap.add_argument("--titles", type=Path, help="tab/pipe file or JSON {id: title}")
    ap.add_argument("--vocab", type=Path, help="extra vocabulary JSON {category: [terms]}")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    vocab = build_vocab(json.loads(a.vocab.read_text()) if a.vocab else None)
    meta = {}
    if a.titles and a.titles.exists():
        txt = a.titles.read_text()
        if txt.lstrip().startswith("{"):
            meta = json.loads(txt)
        else:
            for ln in txt.splitlines():
                parts = re.split(r"[|\t]", ln)
                if len(parts) >= 3:
                    meta[parts[1]] = parts[2]
    ids = sorted(p.stem for p in (a.out / "ocr").glob("*.json"))
    summary = [build(a.out, v, a.transcripts, vocab, meta) for v in ids if not a.only or v in a.only]
    (a.out / "actions").mkdir(exist_ok=True)
    (a.out / "actions" / "summary.json").write_text(json.dumps(summary, indent=1))
    for s in summary:
        print(f"{s['id']}: {s['ocr_frames']} ocr frames, {s['rows']} rows, panels {', '.join(s['top_panels'])}")


if __name__ == "__main__":
    main()
