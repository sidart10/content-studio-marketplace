#!/usr/bin/env python3
"""One read of a project's manifest for every view of it: Studio (projects, Make, calendar titles) and the board.

Sid, 2026-11-23, comparing Studio with the content board: "looking at urs i could tell several were outdated info".
Each view read the manifest its own way: Studio took the calendar's title (which kept choice notes such as
"(Sid's pick 2026-11-13 …)"), Make took `working_title`, the board stripped notes from `packaging.title` but kept a
status word ("test_planned"); Studio mapped the phase through validate_episode, the board guessed the stage from
the folder's evidence. Now all of them call `view()`, and the manifest wins:

- title: `packaging.title` (its final/selected value), cleaned of choice notes, status words and file names; else
  the YouTube title the post went out with (publish/muse/youtube-title.txt or publish/captions/youtube-title.txt);
  else `working_title`; else the folder name made readable;
- phase: the manifest's `phase:` as written (phase.py is its only writer);
- stage: that phase through validate_episode.PHASE_TO_STAGE, as Studio's columns (research, script, visuals, edit,
  packaging, publish, live). A published video whose manifest still says an earlier phase is fixed at the source,
  by `phase.py reconcile` (detect_posts.py runs it once a post is found live), never by a view guessing.

    python3 -m tools.pipeline.project_view VID-2026-11-ai-gets-a-grade   # the view, as JSON
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("yaml")
import yaml  # noqa: E402

LIVE = ("published", "measurement", "archived")
# A releases.yaml row of one of these forms is the video itself going out. A carousel or text post made from the
# same project is not: its being live says nothing about the video (Ajinomoto's carousel went out during research).
VIDEO_FORMS = ("short", "long", "reel")
# Studio's columns, in order (studio_data COLUMNS); production folds into visuals.
STAGES = ("research", "script", "visuals", "edit", "packaging", "publish", "live")
_TO_COLUMN = {"research": "research", "script": "script", "visuals": "visuals", "production": "visuals",
              "edit": "edit", "packaging": "packaging", "publish": "publish"}


def clean_title(t) -> str | None:
    """A title as a person reads it, or None when the field holds no title (empty, a status word, a note)."""
    if isinstance(t, dict):
        t = t.get("final") or t.get("selected") or t.get("working") or t.get("title")
    if not isinstance(t, str) or not t.strip() or re.fullmatch(r"[a-z_]+", t.strip()):
        return None                                   # empty, or a status word such as test_planned
    if t.strip().lower() in ("pending", "tbd", "none"):
        return None
    m = re.match(r"^(approved|picked|chosen)\b[^:]*:\s*(.+)$", t.strip(), re.IGNORECASE)   # "approved ... ('A'): Title"
    t = (m.group(2) if m else t).strip()
    if re.match(r"^(drafted|draft|pending|todo|tbd|proposed)\b", t, re.IGNORECASE):   # a status note, not a title
        q = re.search(r"['\"‘“](.{8,}?)['\"’”](?:\s*\(|\s*$)", t)   # "drafted <date>: A 'Title' (file.md)"
        return q.group(1).strip() if q else None
    t = re.sub(r"\s*\([^)]*\.md\)\s*$", "", t)
    # choice notes kept in the title field: "(Sid's pick B, 2026-10-23)", "(Sid 2026-11-13 …)", "(locked v2)", "(draft)"
    t = re.sub(r"\s*\((?:Sid's pick|Sid |picked |chosen |approved |locked|draft|working title)[^()]*(?:\([^()]*\)[^()]*)*\)", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*\((Part \d+)\)\s*$", "", t) if re.match(r"^Part \d+\b", t) else t   # "Part 1: X (Part 1)"
    return re.sub(r"\s{2,}", " ", t).strip() or None


def humanize(name: str) -> str:
    return re.sub(r"^(VID|POST)-\d{4}-\d{2}-", "", name).replace("-", " ").capitalize()


def posted_title(folder: Path | None) -> str | None:
    for f in ("publish/muse/youtube-title.txt", "publish/captions/youtube-title.txt"):
        p = folder / f if folder else None
        if p and p.is_file():
            lines = p.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            t = clean_title(lines[0]) if lines else None
            if t:
                return t
    return None


def title(manifest: dict, name: str, folder: Path | None = None) -> str:
    pk = manifest.get("packaging") if isinstance(manifest.get("packaging"), dict) else {}
    return (clean_title(pk.get("title")) or posted_title(folder) or clean_title(manifest.get("working_title"))
            or clean_title(manifest.get("title")) or humanize(name))


def stage(phase: str | None) -> str:
    from tools.pipeline.validate_episode import PHASE_TO_STAGE
    p = str(phase or "research")
    return "live" if p in LIVE else _TO_COLUMN.get(PHASE_TO_STAGE.get(p, "edit"), "edit")


def video_is_live(rows: list[dict], vid: str) -> list[dict]:
    """The live releases.yaml rows that are this video itself (not a carousel or text post made from it)."""
    return [r for r in rows if isinstance(r, dict) and r.get("vid") == vid and r.get("status") == "live"
            and r.get("form") in VIDEO_FORMS]


def view(manifest: dict, name: str, folder: Path | None = None) -> dict:
    """folder: the project's folder, for the title it was posted with (every view passes it)."""
    phase = str(manifest.get("phase") or "research")
    return {"id": name, "title": title(manifest, name, folder), "phase": phase, "stage": stage(phase),
            "short": "short" in str(manifest.get("format") or "")}


def read(project: Path) -> dict:
    try:
        manifest = yaml.safe_load((project / "content-manifest.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        manifest = {}
    return view(manifest, project.name, project)


def main(argv: list[str] | None = None) -> int:
    from tools.shared.paths import project_dir
    args = argv if argv is not None else sys.argv[1:]
    for name in args:
        cand = project_dir(name)
        hit = cand if (cand / "content-manifest.yaml").is_file() else None
        print(json.dumps(read(hit) if hit else {"id": name, "error": "no manifest"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
