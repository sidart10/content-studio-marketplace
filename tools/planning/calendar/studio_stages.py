#!/usr/bin/env python3
"""What a video's Research and Visuals stages produced, shaped for Studio's video page.

Sid, 2026-12-19, on a video's Visuals page ("The storyboard is not in Studio yet"): "why is this page empty … let's get
the storyboard on here carefully", and "same goes with research as well". Both pages only ever showed a placeholder.

One `stages/<project>` document per video, sent with the Make collections by `studio_make` (which calls `build`):

- `research`: the angle (from the Short script's angle card and the manifest's approval), Sid's own take, the claims
  with their sources, and the research files in the project folder as readable text.
- `visuals`: the storyboard. One row per beat of the visual plan (`short-visual-plan.json`): its words, the picture
  sentence, layout, and one or two frames taken from the newest review cut, when that cut is on the plan's clock.
  A video with no cut yet shows the plan in words; nothing is generated and no picture is invented.

    python3 -m tools.planning.calendar.studio_stages show <project>     # the document, frames named but not sent

Frames are small JPEGs under `.state/studio/storyboard/` (git-ignored), remade only when the cut's copy changes.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

DOC_MAX = 30_000          # characters of one research file sent to Studio
DOCS_MAX = 120_000        # and of all of a stage's files together
CLOCK_SLACK_S = 1.5       # a cut this close to the plan's runtime is on the plan's clock
TWO_FRAMES_FROM_S = 3.0   # a beat this long gets a frame near its start and one near its end
FRAME_WIDTH = 300
RESEARCH_SKIP = {"index.md"}
UNFILLED = "Who is this specifically for?"      # the blank content-brief template


def read_json(path: Path) -> dict:
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def text_of(v) -> str | None:
    s = str(v).strip() if v is not None else ""
    return s or None


def md_doc(path: Path, project: Path, budget: int) -> dict | None:
    """One markdown file as a titled block, front matter dropped, cut to what Studio should carry."""
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    front = re.match(r"^---\n(.*?)\n---\n", raw, re.S)
    body = raw[front.end():] if front else raw
    if not body.strip() or budget <= 0:
        return None
    title = None
    if front:
        m = re.search(r'^title:\s*"?(.+?)"?\s*$', front.group(1), re.M)
        title = m.group(1) if m else None
    if not title:
        m = re.search(r"^#\s+(.+)$", body, re.M)
        title = m.group(1).strip() if m else path.stem.replace("-", " ")
    limit = min(DOC_MAX, budget)
    return {"title": title, "path": str(path.relative_to(project)), "text": body[:limit].rstrip(), "cut": len(body) > limit}


def docs_of(project: Path, files: list[Path]) -> list[dict]:
    out, left = [], DOCS_MAX
    for f in files:
        d = md_doc(f, project, left) if f.is_file() else None
        if d:
            out.append(d)
            left -= len(d["text"])
    return out


def approval(value) -> tuple[str | None, str | None]:
    """A manifest approval ('pending', 'approved 2026-11-11 by Sid: "…"', or a block) as (status, his words)."""
    if isinstance(value, dict):
        return text_of(value.get("status")), text_of(value.get("sid_said") or value.get("note"))
    s = text_of(value)
    if not s:
        return None, None
    said = re.search(r'["“](.+?)["”]', s, re.S)
    return ("approved" if s.lower().startswith("approved") else s.split()[0].lower()), (said.group(1) if said else None)


FILE_LABEL = {"angle-brief.md": "Angle brief", "content-brief.md": "The idea it came from", "brief.md": "Research brief",
              "evidence-brief.md": "Evidence brief", "sources.md": "Sources"}


def plain_md(text: str) -> str:
    """Markdown to one plain line: links keep their words, bold and code marks go."""
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_`]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def proposal(raw: str) -> str | None:
    """The angle an agent recommends, from its angle brief, in a few plain sentences. Briefs differ by agent, so it looks
    for, in order: a "Recommended angle" heading or bold lead, the one_idea/result lines, a "choice for Sid" section."""
    body = re.sub(r"^---\n.*?\n---\n", "", raw, flags=re.S)
    paras = [x.strip() for x in re.split(r"\n\s*\n", body) if x.strip()]
    for i, para in enumerate(paras):
        if re.match(r"#+\s*recommended angle", para, re.I):
            for nxt in paras[i + 1:i + 3]:
                if not nxt.startswith("#"):
                    m = re.match(r"\*\*[^*]*angle[^*]*:\*\*\s*(.+)", nxt, re.I | re.S)
                    return plain_md(m.group(1) if m else nxt)[:700]
        m = re.match(r"\*\*recommended angle[^*]*\*\*\s*[—:-]*\s*(.+)", para, re.I | re.S)
        if m:
            return plain_md(m.group(1))[:700]
    lines = dict(re.findall(r"^-\s*(one_idea|result|stakes):\s*(.+)$", body, re.M))
    if lines.get("one_idea"):
        return plain_md(" ".join(x for x in (lines.get("one_idea"), lines.get("result") and "Result: " + lines["result"]) if x))[:700]
    for i, para in enumerate(paras):
        if re.match(r"#+\s*the choice for sid", para, re.I) and i + 1 < len(paras):
            return plain_md(paras[i + 1])[:700]
    return None


def research(project: Path, manifest: dict) -> dict | None:
    script = read_json(project / "short-script.json")
    card = script.get("angle_card") if isinstance(script.get("angle_card"), dict) else {}
    status, said = approval((manifest.get("approvals") or {}).get("topic_and_angle"))
    angle = None
    if any(text_of(card.get(k)) for k in ("one_idea", "result", "proof")):
        angle = {"one_idea": text_of(card.get("one_idea")), "result": text_of(card.get("result")), "proof": text_of(card.get("proof")),
                 "status": status, "said": said}
    take = [{"question": text_of(a.get("question")), "said": text_of(a.get("sid_said"))}
            for a in ((script.get("sid_take") or {}).get("answers") or []) if isinstance(a, dict) and text_of(a.get("sid_said"))]
    link = lambda u: u if isinstance(u, str) and u.startswith("https://") else None   # noqa: E731
    claims = [{"id": text_of(c.get("id")), "text": text_of(c.get("text")), "url": link(c.get("source_url")), "tested": bool(c.get("tested_by_sid"))}
              for c in script.get("claims") or [] if isinstance(c, dict) and text_of(c.get("text"))]
    background = [{"text": text_of(c.get("text")), "url": link(c.get("source_url"))}
                  for c in script.get("background_sources") or [] if isinstance(c, dict) and text_of(c.get("text"))]
    files = [project / "angle-brief.md"]
    folder = project / "research"
    if folder.is_dir():
        first = ("brief.md", "evidence-brief.md", "part-research.md", "sources.md")
        rest = sorted(f for f in folder.glob("*.md") if f.name not in RESEARCH_SKIP and f.name not in first)
        files += [folder / n for n in first] + rest
    brief = project / "content-brief.md"
    if brief.is_file() and UNFILLED not in brief.read_text(encoding="utf-8", errors="replace"):
        files.append(brief)
    docs = docs_of(project, files)
    for d in docs:
        d["title"] = FILE_LABEL.get(Path(d["path"]).name, d["title"])
    if not (angle or take or claims or background or docs):
        return None
    if angle is None and status:
        angle = {"one_idea": None, "result": None, "proof": None, "status": status, "said": said}
    if angle is not None and (project / "angle-brief.md").is_file():
        angle["proposal"] = proposal((project / "angle-brief.md").read_text(encoding="utf-8", errors="replace"))
    return {"angle": angle, "take": take, "claims": claims, "background": background, "docs": docs}


def frame(video: Path, at: float, out: Path) -> Path | None:
    """One small still from the cut's review copy. Kept beside the others in .state; remade when the copy is newer."""
    if out.is_file() and out.stat().st_mtime >= video.stat().st_mtime:
        return out
    if not shutil.which("ffmpeg"):
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{max(0.0, at):.2f}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={FRAME_WIDTH}:-2", "-q:v", "7", str(out)], check=True, timeout=60, stdin=subprocess.DEVNULL)
    except (subprocess.SubprocessError, OSError):
        return None
    return out if out.is_file() and out.stat().st_size else None


def frame_times(start: float, end: float) -> list[float]:
    span = end - start
    if span <= 0:
        return []
    return [start + span * 0.25, start + span * 0.85] if span >= TWO_FRAMES_FROM_S else [start + span * 0.6]


def num(v) -> float | None:
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


def visuals(project: Path, cut: dict | None, state: Path, upload=None) -> dict | None:
    """`cut` is the newest review cut ({version, duration, video: Path}) or None. `upload(path) -> url | None` sends a frame."""
    plan = read_json(project / "short-visual-plan.json")
    beats_in = [b for b in plan.get("beats") or [] if isinstance(b, dict)]
    docs = docs_of(project, [project / "visual-plan.md", project / "visual-plan-draft.md"])
    video = cut.get("video") if cut else None
    built = [b for b in (cut.get("beats") or []) if isinstance(b, dict)] if video and video.is_file() else []
    if not beats_in and not docs and not built:
        return None
    runtime = num(plan.get("runtime_s"))
    on_clock = bool(video and video.is_file() and runtime and cut.get("duration") is not None
                    and abs(float(cut["duration"]) - runtime) <= CLOCK_SLACK_S)
    as_built = bool(built and not (beats_in and on_clock))
    if as_built:
        # No written plan, or the cut was re-timed after it: the storyboard follows the cut's own beats (its clock, its
        # words), and a beat that names its plan beat keeps that beat's picture sentence and tags.
        by_id = {str(b.get("beat_id")): b for b in beats_in}
        rows = []
        for c in built:
            src = by_id.get(str(c.get("plan_beat"))) or {}
            rows.append({**src, "beat_id": c.get("n") or c.get("id"), "start_s": c.get("start"), "end_s": c.get("end"),
                         "words": c.get("text") or src.get("words"), "layout": src.get("layout") or c.get("form")})
        beats_in, on_clock = rows, True
    beats, shown = [], False
    for b in beats_in:
        idea = b.get("visual_idea") if isinstance(b.get("visual_idea"), dict) else {}
        start, end = num(b.get("start_s")), num(b.get("end_s"))
        layout = text_of(b.get("layout"))
        urls = []
        if on_clock and upload and start is not None and end is not None:
            bid = re.sub(r"[^A-Za-z0-9._-]", "-", str(b.get("beat_id") or len(beats)))
            for n, at in enumerate(frame_times(start, end)):
                still = frame(video, at, state / "storyboard" / project.name / f"{cut['version']}-{bid}-{n}.jpg")
                url = upload(still) if still else None
                if url:
                    urls.append(url)
        shown = shown or bool(urls)
        beats.append({"id": text_of(b.get("beat_id")), "start": start, "end": end, "words": text_of(b.get("words")),
                      "picture": text_of(idea.get("picture_sentence")) or text_of(b.get("description")),
                      "layout": layout.replace("-", " ") if layout else None, "device": text_of(idea.get("device")),
                      "hero": bool(idea.get("hero")), "face": bool(layout and ("face" in layout or "presenter" in layout or "twin" in layout)),
                      "frames": urls})
    appr = plan.get("approval") if isinstance(plan.get("approval"), dict) else {}
    if shown and as_built:
        line = f"Cut {cut['version']} as it was built, beat by beat" + ("" if plan.get("beats") else " (no written visual plan)")
    elif shown:
        line = f"Pictures from cut {cut['version']}"
    elif not beats_in:
        line = None
    elif not video:
        line = "No cut yet: the plan in words"
    elif not on_clock:
        line = f"Cut {cut['version']} runs on a different timing than this plan, so its pictures are left out"
    else:
        line = f"Pictures from cut {cut['version']} could not be read"
    return {"style": text_of(plan.get("visual_style")), "style_note": text_of(plan.get("style_pack")), "lane": text_of(plan.get("lane")),
            "runtime_s": runtime, "approval": {"status": text_of(appr.get("status")), "at": text_of(appr.get("approved_at"))} if appr else None,
            "frames_from": cut["version"] if shown else None, "frames_line": line, "beats": beats, "docs": docs}


def build(project: Path, manifest: dict, cut: dict | None, state: Path, as_of: str, upload=None) -> dict | None:
    """The stages document for one video, or None when neither stage has anything to show. Never raises: a project
    with a broken file still gets its other stage."""
    out = {}
    for name, make in (("research", lambda: research(project, manifest)), ("visuals", lambda: visuals(project, cut, state, upload))):
        try:
            out[name] = make()
        except Exception as exc:  # noqa: BLE001 - one odd project file must not stop the whole Studio sync
            print(f"studio_stages: {project.name} {name}: {type(exc).__name__}: {exc}", file=sys.stderr)
            out[name] = None
    if not (out["research"] or out["visuals"]):
        return None
    return {"id": project.name, "project": project.name, "as_of": as_of, **out}


def main(argv=None) -> int:
    from tools.planning.calendar import studio_make as M
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("show"); s.add_argument("project")
    a = ap.parse_args(argv)
    project = M.projects().get(a.project)
    if not project:
        sys.exit(f"no project {a.project}")
    cut = M.newest_cut(a.project)
    doc = build(project, M.load_yaml(project / "content-manifest.yaml"), cut, M.paths()["state"], M.now_iso(), upload=lambda p: f"(would send) {p.name}")
    print(json.dumps(doc, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
