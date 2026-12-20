#!/usr/bin/env python3
"""Turn a project's Short slate into cutdown packets and assemble_vertical specs. Local only, no rendering.

The slate (publish/derivatives/shorts/slate.json) lists each picked Short: its span on the final master, hook card,
hook options, closing line, lane, the pages it may show and any held page frames or flash-forward. For every Short
this writes, under publish/derivatives/shorts/<slug>/:
  short-script.json  write-short-script cutdown packet: Sid's exact sentences with master source times
  script.md          the same words, one [beat] per sentence
  spec.json          beats for assemble_vertical.py: face crop or the portrait page that was on screen at that time

Run from the project root:
  python3 build_short_slate.py --slate publish/derivatives/shorts/slate.json [--only s03-long-chats]

Slate fields (top level): master, captions_srt, graphics_plan, pages_9x16 (folder of <page>-9x16--<v>.mp4),
page_version, long_video, project_id, style, face_x, face_zoom. Per Short: slug, title, cut [a, b], card, hooks [3],
cta, lane (demo|story), pages [names], holds [[a, b, page]], flash_forward [a, b] (only with Sid's OK), loop.
loop: true (the loop-shorts experiment, write-short-script rule 39, Sid 2026-10-22): the packet gets loop.bridge (the
last sentence then the first, for Sid to read aloud) and an on-screen ask; the spec drops the end card and outro clips
and gets loop: true plus a small "full video on my channel" pointer for the 2 s before the last sentence (the same line
goes in the caption). A loop whose first and last beats have different layouts is reported (loop_error) and the run
exits 1: move the cut or the page before assembling it.
`ranges` [[a, b], ...] replaces `cut` for a Short joined from several sections; each range is whole sentences.
face_x (slate or per Short) is a 0-1 share of the width (0.5 = the old fixed centre, the fallback) or "auto":
assemble_vertical.py then frames each face beat on the measured face, per shot (lib/reframe.py).
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root

from tools.packaging.cutdowns.assemble_vertical import srt_words  # noqa: E402

PLUGIN = plugin_root()
TEMPLATE = PLUGIN / "skills/write-short-script/assets/short-script.template.json"


def sentences(words: list, a: float, b: float) -> list[tuple[float, float, str]]:
    ws = [w for w in words if a <= (w[0] + w[1]) / 2 < b]
    out, cur = [], []
    for w in ws:
        cur.append(w)
        if re.search(r"[.?!][\"')]*$", w[2]):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [(s[0][0], s[-1][1], " ".join(x[2] for x in s)) for s in out]


def page_times(plan_path: Path) -> dict[str, tuple[float, float]]:
    g = json.loads(plan_path.read_text())
    fps = g["fps"]
    return {v["name"]: (v["F"] / fps, (v["F"] + (v.get("out_frames") or v["N"])) / fps) for v in g["pages"]}


def layout_beats(span: tuple[float, float], short: dict, pages: dict, clip, root_rel: str) -> list[dict]:
    """Split a span at page edges and hold windows, so a page starts where it started in the long video."""
    a, b = span
    holds = [(float(h[0]), float(h[1]), h[2]) for h in short.get("holds", [])]
    marks = {a, b}
    for n in short.get("pages", []):
        marks |= {x for x in pages[n] if a < x < b}
    for hs, he, _ in holds:
        marks |= {x for x in (hs, he) if a < x < b}
    marks = sorted(marks)
    beats = []
    for s, e in zip(marks, marks[1:]):
        mid = (s + e) / 2
        hold = next((n for hs, he, n in holds if hs <= mid < he), None)
        page = next((n for n in short.get("pages", []) if pages[n][0] <= mid < pages[n][1]), None)
        if hold:
            beats.append({"start": round(s, 3), "end": round(e, 3), "layout": "full-graphic-page", "page_clip": root_rel + clip(hold), "hold_last": True})
        elif page:
            beats.append({"start": round(s, 3), "end": round(e, 3), "layout": "full-graphic-page", "page_clip": root_rel + clip(page),
                          "page_t0": round(pages[page][0], 4)})
        else:
            beats.append({"start": round(s, 3), "end": round(e, 3), "layout": "full-face"})
    merged = []
    for x in beats:   # slivers under 0.15 s join the beat before
        if merged and x["end"] - x["start"] < 0.15:
            merged[-1]["end"] = x["end"]
            continue
        merged.append(x)
    return merged


def build(slate_path: Path, only: str | None = None) -> list[dict]:
    root = Path.cwd()
    slate = json.loads(slate_path.read_text())
    words = srt_words(root / slate["captions_srt"])
    pages = page_times(root / slate["graphics_plan"])
    tmpl = json.loads(TEMPLATE.read_text())
    clip = lambda n: f"{slate['pages_9x16']}/{n}-9x16--{slate.get('page_version', 'v20')}.mp4"  # noqa: E731
    report = []
    for s in slate["shorts"]:
        if only and s["slug"] != only:
            continue
        d = slate_path.resolve().parent / s["slug"]
        d.mkdir(parents=True, exist_ok=True)
        depth = "../" * len(d.relative_to(root).parts)
        ff = s.get("flash_forward")
        if s.get("ranges"):   # several whole-sentence ranges joined in this order (a mash-up across sections)
            spans = [tuple(r) for r in s["ranges"]]
        else:
            spans = ([tuple(ff)] if ff else []) + [tuple(s["cut"])]

        # packet
        p = copy.deepcopy(tmpl)
        p.pop("_field_notes", None)
        p.update(project_id=slate["project_id"], title_working=s["title"], source_mode="cutdown", format="cutdown", lane=s.get("lane", "demo"),
                 target_seconds=round(sum(y - x for x, y in spans)))
        p["angle_card"] = {"path": "publish/derivatives/moments.md", "one_idea": s["title"], "result": "", "proof": "Sid's own recorded words from the published video", "stakes": ""}
        p["launch"] = {"announced_at": "", "source_sweep": [], "sid_has_tried": True}
        p["hook_options"] = [{"id": f"H{k + 1}", "type": "bold-claim" if k == 0 else "contrarian", "text": h} for k, h in enumerate(s["hooks"])]
        p["selected_hook_id"] = "H1"
        on_screen = [(x["start"], x["end"]) for sp in spans for x in layout_beats(sp, s, pages, clip, "") if x["layout"] != "full-face"]
        beats = []
        sents = [x for sp in spans for x in sentences(words, *sp)]
        for i, (x, y, t) in enumerate(sents):
            graphic = any(pa <= (x + y) / 2 < pb for pa, pb in on_screen)
            intent = "hook" if i == 0 else ("close" if i == len(sents) - 1 else "mechanism")
            beats.append({"id": f"B{i + 1}", "text": t, "intent": intent, "visual_intent": "graphic" if graphic else "face", "est_seconds": round(y - x, 2),
                          "claims": [], "source": {"recording": slate["master"], "start": round(x, 2), "end": round(y, 2), "verbatim": True}})
        if ff:
            beats[0]["note"] = "flash-forward: the Short's own payoff line played first (Sid OK'd for this Short)"
        p["beats"] = beats
        p["claims"] = []
        p["cta"] = {"type": "thesis", "text": s["cta"], "long_video": slate["long_video"], "keyword": "", "resource": ""}
        p["hook_card"] = {"text": s["card"], "style": "sketch lettering"}
        loop = bool(s.get("loop"))
        if loop:
            p["loop"] = {"experiment": "loop-shorts", "bridge": f"{beats[-1]['text']} {beats[0]['text']}"}
            p["cta"].update(placement="on-screen", on_screen_text=POINTER)
        p["flash_forward"] = ff
        p["status"] = "draft"
        p["notes"] = "Cutdown of the published long video; claims were checked for the long video. Stored under the parent project's publish/derivatives."
        (d / "short-script.json").write_text(json.dumps(p, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        src = ", ".join(f"{x:.2f}-{y:.2f}" for x, y in spans)
        md = ["---", f"title: {s['title']}", f"source: {slate['long_video']}, master {src} s, verbatim", f"hook_card: {s['card'].replace('*', '')}",
              f"end_card: {'none (loop: the pointer is on screen before the last line and in the caption)' if loop else 'full video on my channel'}",
              *([f"loop_bridge: {p['loop']['bridge']}"] if loop else []), "---", f"# {s['title']}", ""]
        md += [f"[{x['id']} {x['visual_intent']} {x['source']['start']:.2f}-{x['source']['end']:.2f}] {x['text']}" for x in beats]
        (d / "script.md").write_text("\n\n".join(md) + "\n", encoding="utf-8")

        # assembler spec
        spec_beats = [x for sp in spans for x in layout_beats(sp, s, pages, clip, depth)]
        spec = {"master": depth + slate["master"], "out": f"{s['slug']}.mp4", "style": depth + slate["style"], "captions_srt": depth + slate["captions_srt"],
                "face_x": face_x_value(s.get("face_x", slate.get("face_x", 0.5))), "face_zoom": slate.get("face_zoom", 1.0), "face_y0": 0.0, "beats": spec_beats,
                "end_card": {"text": "full video on my channel", "seconds": 2.5}}
        if slate.get("outros"):   # Sid 2026-10-12: his avatar says where the full video is, so no end card
            spec.pop("end_card", None)
            spec["outro_clips"] = {k: depth + v for k, v in slate["outros"].items()}
        loop_error = None
        if loop:
            spec.pop("end_card", None)
            spec.pop("outro_clips", None)
            spec["loop"] = True
            # Short clock of the last sentence's start (spans are joined in order)
            lx, off, until = sents[-1][0], 0.0, None
            for a_, b_ in spans:
                if a_ - 0.01 <= lx <= b_ + 0.01:
                    until = off + lx - a_
                    break
                off += b_ - a_
            if until is not None:
                spec["pointer"] = {"text": POINTER, "from_s": round(max(0.0, until - 2.0), 3), "until_s": round(until, 3)}
            if spec_beats and spec_beats[0]["layout"] != spec_beats[-1]["layout"]:
                loop_error = (f"loop Short: the first beat is {spec_beats[0]['layout']} and the last is "
                              f"{spec_beats[-1]['layout']}; a loop ends on the opening's layout (move the cut or the page)")
        if slate.get("hook_cards", True):   # Sid 2026-10-12: no opening title card; the title goes on the cover image instead
            spec["hook_card"] = {"text": s["card"], "seconds": 2.0}
        (d / "spec.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        missing = sorted({x["page_clip"] for x in spec_beats if "page_clip" in x and not (d / x["page_clip"]).exists()})
        tot = sum(y - x for x, y in spans)
        face = sum(x["end"] - x["start"] for x in spec_beats if x["layout"] == "full-face")
        report.append({"slug": s["slug"], "seconds": round(tot, 1), "sentences": len(beats), "graphics_share": round(1 - face / tot, 2),
                       "missing_pages": [os.path.basename(m) for m in missing],
                       **({"loop": True, "loop_bridge": p["loop"]["bridge"]} if loop else {}),
                       **({"loop_error": loop_error} if loop_error else {})})
    return report


POINTER = "full video on my channel"


def face_x_value(v):
    """A 0-1 share of the width, or "auto" (assemble_vertical.py tracks the face with lib/reframe.py)."""
    if v == "auto":
        return v
    v = float(v)
    if not 0.0 <= v <= 1.0:
        raise SystemExit(f"face_x must be 0-1 or \"auto\", got {v}")
    return v


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slate", required=True, type=Path)
    ap.add_argument("--only")
    a = ap.parse_args()
    rows = build(a.slate, a.only)
    for r in rows:
        print(json.dumps(r))
    return 1 if any(r.get("loop_error") for r in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
