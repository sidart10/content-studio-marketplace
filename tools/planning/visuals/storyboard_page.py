#!/usr/bin/env python3
"""Lay out one video's page on the Video storyboards canvas (stdlib only).

Reads a script packet with a `beats` list (short-script.json, or any JSON with
beats that carry id, text, intent, est_seconds, visual_intent) and the board's
current project/canvas.json (read from the artifact first, never a stale copy).
Writes, under --root:

  project/canvas.json                         the index with the new page added
  project/<page-id>/B<nn>-<Frame>.dc.html     one blank key frame per beat and frame

Each beat is one row: a note with the beat's exact script line, then Start,
Change and End frames. The frames are blank (a dashed picture box, a caption
pill, the grey A-roll figure on face beats); the picture is drawn afterwards,
one beat at a time. Existing pages, boards and notes are never changed.

Usage:
  storyboard_page.py PACKET.json --canvas CANVAS.json --root DIR
                     [--page-id ID] [--name NAME] [--aspect 9x16|16x9]
                     [--frames Start,Change,End] [--status "Script: draft"]
  storyboard_page.py --self-test

Prints a JSON summary with the files to publish. Exit 1 on a refused layout.
Geometry mirrors references/storyboard-board.md; change both together.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import tempfile
from pathlib import Path

SIZES = {"9x16": (360, 640), "16x9": (640, 360)}
NOTE_W = 320
FRAME_X0 = 400
GAP_X = 80
GAP_Y = 120
MAX_FILES = 512
WARN_FILES = 450
PAGE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")

HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&display=swap" rel="stylesheet">
<style>
body{{margin:0}}
</style>
</helmet>
<div style="width: {w}px; height: {h}px; box-sizing: border-box; position: relative; overflow: hidden; background: {bg}; color: #191714; font-family: Inter, system-ui, sans-serif">
"""

TAIL = """</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{{"$preview":{{"width":{w},"height":{h}}}}}'>
class Component extends DCLogic {{
renderVals() {{
return {{}};
}}
}}
</script>
</body>
</html>
"""


def page_id_for(project: str) -> str:
    slug = re.sub(r"^(VID|PROJ|COD)-\d{4}-\d{2}-", "", project.strip())
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", slug).strip("-").lower()
    return slug[:40]


def beat_stem(beat_id: str) -> str:
    """B3 -> B03, B3.1 -> B03-1."""
    m = re.match(r"^[A-Za-z]*(\d+)(?:\.(\d+))?$", beat_id.strip())
    if not m:
        return re.sub(r"[^A-Za-z0-9_-]+", "-", beat_id).strip("-") or "B00"
    stem = f"B{int(m.group(1)):02d}"
    return f"{stem}-{m.group(2)}" if m.group(2) else stem


def frame_html(title: str, w: int, h: int, face: bool) -> str:
    cap_top = round(h * 0.747)
    bg = "#CFCAC0" if face else "#FAFAF8"
    parts = [HEAD.format(title=html.escape(title), w=w, h=h, bg=bg)]
    if face:
        head_w = round(min(w, h) * 0.36)
        head_h = round(head_w * 1.15)
        head_top = round(h * 0.27)
        sh_w = round(min(w, h * 0.9) * 0.78)
        sh_top = head_top + head_h + round(h * 0.03)
        parts.append(
            f'<div style="position: absolute; left: {(w - head_w) // 2}px; top: {head_top}px; width: {head_w}px; '
            f'height: {head_h}px; background: #A8A195; border-radius: {head_w // 2}px"></div>\n'
            f'<div style="position: absolute; left: {(w - sh_w) // 2}px; top: {sh_top}px; width: {sh_w}px; '
            f'height: {h - sh_top + 20}px; background: #A8A195; border-radius: {sh_w // 2 - 20}px {sh_w // 2 - 20}px 0 0"></div>\n'
            '<div style="position: absolute; left: 20px; top: 24px; box-sizing: border-box; padding: 6px 10px; '
            'background: #191714; color: #FAFAF8; border-radius: 6px; font-size: 11px; font-weight: 600">'
            "A-ROLL · Sid on camera</div>\n"
        )
    else:
        box_top = 72 if h > w else 24
        box_h = cap_top - box_top - 26
        parts.append(
            f'<div style="position: absolute; left: 24px; top: {box_top}px; width: {w - 48}px; height: {box_h}px; '
            'box-sizing: border-box; border: 2px dashed #5B8CFF; border-radius: 8px"></div>\n'
            f'<div style="position: absolute; left: 40px; top: {box_top + box_h // 2 - 10}px; width: {w - 80}px; '
            'text-align: center; font-size: 14px; font-weight: 800">Picture to draw</div>\n'
        )
    parts.append(
        f'<div style="position: absolute; left: 0; top: {cap_top}px; width: {w}px; text-align: center">'
        '<span style="display: inline-block; background: #191714; color: #FAFAF8; font-size: 15px; font-weight: 600; '
        'padding: 6px 12px; border-radius: 10px">caption</span></div>\n'
    )
    parts.append(TAIL.format(w=w, h=h))
    return "".join(parts)


def build(packet: dict, canvas: dict, root: Path, page_id: str | None, name: str | None, aspect: str,
          frames: list[str], status: str | None) -> dict:
    beats = packet.get("beats") or []
    if not beats:
        raise SystemExit("refused: the packet has no beats")
    if aspect not in SIZES:
        raise SystemExit(f"refused: aspect must be one of {sorted(SIZES)}")
    w, h = SIZES[aspect]
    project = packet.get("project_id") or packet.get("project") or ""
    pid = page_id or page_id_for(project)
    if not PAGE_ID_RE.match(pid or ""):
        raise SystemExit(f"refused: page id {pid!r} must match [A-Za-z0-9_-]{{1,40}}; pass --page-id")
    pages = canvas.setdefault("pages", [])
    if any(p.get("id") == pid for p in pages):
        raise SystemExit(f"refused: page {pid!r} is already on the board; edit its frames instead of laying it out again")
    if len(pages) >= 40:
        raise SystemExit("refused: the board already has 40 pages; retire a released video's page first")
    boards = canvas.setdefault("boards", {})
    order = canvas.setdefault("order", [])
    notes = canvas.setdefault("notes", {})

    title = name or packet.get("title_working") or packet.get("working_title") or pid
    pages.append({"id": pid, "name": title[:60]})

    if status is None:
        locked = (packet.get("approvals", {}).get("script_lock", {}) or {}).get("status") == "approved"
        status = "Script: locked." if locked else "Script: draft, not locked. Lines can still change; the frames follow them."
    notes[f"{pid}-title"] = {"page": pid, "x": 0, "y": -340, "text": f"{title}: beat by beat", "kind": "title1",
                             "maxW": FRAME_X0 + len(frames) * (w + GAP_X) - GAP_X}
    notes[f"{pid}-status"] = {"page": pid, "x": -460, "y": 0, "w": 380, "fill": "orange", "text": f"STATUS\n{status}"}

    files = []
    seen = set()
    for row, beat in enumerate(beats):
        bid = str(beat.get("id") or f"B{row + 1}")
        stem = beat_stem(bid)
        if stem in seen:
            raise SystemExit(f"refused: two beats map to {stem}")
        seen.add(stem)
        y = row * (h + GAP_Y)
        secs = beat.get("est_seconds")
        head = " · ".join(x for x in [bid, str(beat.get("intent") or ""), f"about {secs} s" if secs else ""] if x)
        notes[f"{pid}-{stem.lower()}"] = {"page": pid, "x": 0, "y": y, "w": NOTE_W,
                                          "text": f"{head}\nSCRIPT: {beat.get('text', '').strip()}\nPICTURE: \nASSETS: "}
        face = (beat.get("visual_intent") or "") == "face"
        for col, frame in enumerate(frames):
            rel = f"{pid}/{stem}-{frame.replace(' ', '')}.dc.html"
            if rel in boards:
                raise SystemExit(f"refused: {rel} is already on the board")
            boards[rel] = {"x": FRAME_X0 + col * (w + GAP_X), "y": y, "w": w, "h": h, "title": f"{bid} {frame}",
                           "page": pid}
            order.append(rel)
            path = root / "project" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(frame_html(f"{bid} {frame}", w, h, face), encoding="utf-8")
            files.append(f"project/{rel}")

    total = len(boards) + 1
    if total > MAX_FILES:
        raise SystemExit(f"refused: {total} files would pass the board's limit of {MAX_FILES}; retire a released video's page first")
    index = root / "project" / "canvas.json"
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text(json.dumps(canvas, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"page_id": pid, "page_name": title, "beats": len(beats), "frames": len(files), "aspect": aspect,
            "index": "project/canvas.json", "files": files, "board_files_total": total,
            "warning": (f"the board holds {total} of {MAX_FILES} files; retire released videos' pages soon"
                        if total >= WARN_FILES else None)}


def self_test() -> int:
    packet = {"project_id": "VID-2026-11-test-short", "title_working": "Test short",
              "beats": [{"id": "B1", "text": "First line.", "intent": "hook", "est_seconds": 4, "visual_intent": "screen"},
                        {"id": "B2.1", "text": "Second line.", "intent": "close", "est_seconds": 6, "visual_intent": "face"}]}
    base = {"v": 3, "title": "Video storyboards", "pages": [{"id": "kit", "name": "How it works"}],
            "boards": {"Main.dc.html": {"x": 0, "y": 0, "w": 360, "h": 640}}, "order": ["Main.dc.html"],
            "notes": {"kit-how": {"x": 0, "y": 0, "text": "keep"}}}
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        out = build(packet, json.loads(json.dumps(base)), root, None, None, "9x16", ["Start", "Change", "End"], None)
        canvas = json.loads((root / "project/canvas.json").read_text())
        if out["page_id"] != "test-short" or out["frames"] != 6:
            fails.append("page id or frame count")
        if canvas["boards"]["Main.dc.html"] != base["boards"]["Main.dc.html"] or canvas["notes"]["kit-how"]["text"] != "keep":
            fails.append("existing entries changed")
        b = canvas["boards"].get("test-short/B02-1-End.dc.html")
        if not b or (b["x"], b["y"], b["title"], b["page"]) != (1280, 760, "B2.1 End", "test-short"):
            fails.append("frame geometry")
        if "SCRIPT: Second line." not in canvas["notes"]["test-short-b02-1"]["text"]:
            fails.append("beat note text")
        face = (root / "project/test-short/B02-1-Start.dc.html").read_text()
        plain = (root / "project/test-short/B01-Start.dc.html").read_text()
        if "A-ROLL" not in face or "A-ROLL" in plain or '<script src="./support.js"></script>' not in plain:
            fails.append("frame markup")
        if len(canvas["order"]) != 7 or set(canvas["order"]) != set(canvas["boards"]):
            fails.append("order")
        try:
            build(packet, canvas, root, None, None, "9x16", ["Start", "Change", "End"], None)
            fails.append("a second layout of the same page was not refused")
        except SystemExit:
            pass
        wide = build(packet, json.loads(json.dumps(base)), root, "wide", None, "16x9", ["Start", "End"], "Script: locked.")
        if wide["frames"] != 4:
            fails.append("16x9 layout")
    print(json.dumps({"self_test": "pass" if not fails else "fail", "fails": fails}))
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("packet", nargs="?")
    ap.add_argument("--canvas")
    ap.add_argument("--root")
    ap.add_argument("--page-id")
    ap.add_argument("--name")
    ap.add_argument("--aspect", default="9x16")
    ap.add_argument("--frames", default="Start,Change,End")
    ap.add_argument("--status")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if not (args.packet and args.canvas and args.root):
        ap.error("PACKET, --canvas and --root are required")
    packet = json.loads(Path(args.packet).read_text(encoding="utf-8"))
    canvas = json.loads(Path(args.canvas).read_text(encoding="utf-8"))
    frames = [f.strip() for f in args.frames.split(",") if f.strip()]
    out = build(packet, canvas, Path(args.root), args.page_id, args.name, args.aspect, frames, args.status)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
