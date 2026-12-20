#!/usr/bin/env python3
"""Content graph: every project, what it is about, what it came from and what it made, rebuilt from the files.

Design: docs/adr/0003-content-graph-rebuilt-from-files.md (issue 137). Projects are the main dots, connected to
topics, series, people and companies; ideas, assets, posts and experiments hang off projects; memory notes, taste
files and skills are a second layer.

The hierarchy, top to bottom (each dot carries `level` and `parent`):
  goal (10,000 followers on a platform)      goals/*.md; a post on the goal's account counts toward it
  topic group (Agents, The AI industry ...)  the `group` field of the topic notes
  topic                                      topics/*.md
  project                                    under the first topic its manifest lists
  idea, asset, post                          under their project (an idea with no project, under its first topic)
People, companies and series are side labels that cut across the tree. Each level rolls up the projects, posts and
views below it, and each goal shows its latest follower count and which topic groups its views came from. Nothing is kept by hand and no connection is guessed: every edge comes from a
manifest field, a bank's generated catalog, releases, the learnings log, a memory link or a name in a skill's text.
Everything here reads; the only file written is .state/graph/graph.json. The lists report and never block.

  G=tools.workspace.graph
  python3 -m $G build                    # write .state/graph/graph.json (same input, same output)
  python3 -m $G find "<words>"           # matching dots with where each is saved; run before making something new
  python3 -m $G around <id or words>     # what a dot connects to
  python3 -m $G strays [--list NAME]     # the seven stray lists with counts (NAME prints one in full)
  python3 -m $G unused [--list NAME]     # not reused: templates, cleared B-roll, published videos never repurposed
  python3 -m $G tree [--goal G] [--depth N]   # the hierarchy with projects, posts and views per branch
  python3 -m $G goals                    # each goal: followers now, target, progress, views by topic group
  python3 -m $G status                   # JSON for workspace_status: untagged, unknown names, counts
  python3 -m $G --self-test

find, around, strays, unused and status rebuild first when the graph file is missing; pass --fresh to rebuild anyway.
CONTENT_GRAPH_ROOT and CONTENT_GRAPH_MEMORY override the checkout and the memory folder (tests).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("yaml")

try:
    import yaml  # noqa: E402
except ImportError:   # imported by the session brief under the system Python: brief_line reads the built file only
    yaml = None

STALL_DAYS = 30
LIST_CAP = 12
def _embedded_area_rel() -> str:
    from tools.shared.workspace_layout import resolve_layout
    try:
        layout = resolve_layout()
        if layout.mode == "embedded":
            return layout.releases_path.parent.relative_to(layout.workspace_root.parent).as_posix()
    except FileNotFoundError:
        pass
    return "workspace" + "/2-Areas/content-creation"


AREA = _embedded_area_rel()
BANKS = "workspace/4-Resources"
LEVELS = {"goal": 0, "group": 1, "topic": 2, "project": 3, "idea": 4, "asset": 4, "post": 4}
TASTE_FILES = ("VOICE.md", "edit-profile.md", "shorts-profile.md", "DESIGN.md", "DIRECTOR.md")
WRITTEN = ("carousel", "text-post", "thread", "linkedin-post", "x-post", "x-long-post", "x-article", "x-thread", "post",
           "cards", "quote-card", "image")
STRAY_NAMES = {
    "undecided_ideas": "Ideas with no decision from Sid, or marked make with no project",
    "stalled_projects": f"Unpublished projects with no phase change in {STALL_DAYS} days",
    "unused_assets": "Graphics that were cut or rejected, and assets made for a project that was never published",
    "unrecorded_media": "Media files in the workspace that no log records",
    "unmatched_posts": "Live posts not matched to a project",
    "loose_memory_notes": "Memory notes with no links, or a link to a note that does not exist",
    "unfolded_rules": "Feedback notes whose rule has no fold record in a taste file or skill",
}
UNUSED_NAMES = {
    "templates": "Graphics templates used once or never",
    "cleared_broll": "B-roll cleared for reuse and never reused",
    "not_repurposed": "Published videos still missing a carousel, a written post or a Hinglish version",
}


def root() -> Path:
    if os.environ.get("CONTENT_GRAPH_ROOT"):
        return Path(os.environ["CONTENT_GRAPH_ROOT"])
    from tools.shared.workspace_layout import resolve_layout

    layout = resolve_layout()
    return layout.workspace_root if layout.mode == "split" else layout.workspace_root.parent


def _graph_layout(base: Path) -> dict:
    if (base / "creator.json").is_file():
        from tools.shared.workspace_layout import resolve_layout

        saved = os.environ.pop("CONTENT_STUDIO_WORKSPACE", None)
        try:
            layout = resolve_layout(base)
        finally:
            if saved is not None:
                os.environ["CONTENT_STUDIO_WORKSPACE"] = saved
        return {
            "mode": "split",
            "area": layout.workspace_root,
            "banks": layout.banks_dir,
            "brand": layout.brand_dir,
            "state": layout.state_dir,
            "buckets": ((layout.projects_dir, False), (layout.archive_dir, True)),
        }
    return {
        "mode": "embedded",
        "area": base / AREA,
        "banks": base / BANKS,
        "brand": base / BANKS / "design-systems",
        "state": base / ".state",
        "buckets": ((base / "workspace/1-Projects", False), (base / "workspace/5-Archive", True)),
    }


def memory_dir(base: Path) -> Path:
    if os.environ.get("CONTENT_GRAPH_MEMORY"):
        return Path(os.environ["CONTENT_GRAPH_MEMORY"])
    return Path.home() / ".claude/projects" / str(base).replace("/", "-") / "memory"


def graph_path(base: Path) -> Path:
    return _graph_layout(base)["state"] / "graph/graph.json"


def _json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _frontmatter(path: Path) -> tuple[dict, str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}, ""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    try:
        fm = yaml.safe_load(text[3:end]) or {}
    except yaml.YAMLError:
        fm = {}
    return (fm if isinstance(fm, dict) else {}), text[end + 4:]


def _list(value) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [str(v) for v in value or [] if str(v).strip()]


def _day(value) -> date | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
    except (TypeError, ValueError):
        return None


class Graph:
    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.edges: set[tuple[str, str, str]] = set()

    def node(self, kind: str, key: str, title: str, path: str | None = None, **labels) -> str:
        nid = f"{kind}:{key}"
        new = {"id": nid, "kind": kind, "title": title or key, **({"path": path} if path else {}),
               **{k: v for k, v in labels.items() if v not in (None, "", [], {})}}
        self.nodes[nid] = {**self.nodes.get(nid, {}), **new}
        return nid

    def edge(self, src: str, rel: str, dst: str) -> None:
        self.edges.add((src, rel, dst))


def build(base: Path | None = None, today: date | None = None) -> dict:
    base = base or root()
    today = today or date.today()
    gl = _graph_layout(base)
    area_dir: Path = gl["area"]
    banks_dir: Path = gl["banks"]
    area_label = str(area_dir.relative_to(base)) if area_dir.is_relative_to(base) else str(area_dir)
    banks_label = str(banks_dir.relative_to(base)) if banks_dir.is_relative_to(base) else str(banks_dir)
    g = Graph()
    unknown: dict[str, set] = defaultdict(set)
    unreadable: list[str] = []
    strays: dict[str, list] = {k: [] for k in STRAY_NAMES}
    unused: dict[str, list] = {k: [] for k in UNUSED_NAMES}

    # --- the vocabulary: topic, person, company and series notes -------------------------------------------------
    for folder, kind in (("topics", "topic"), ("people", "person"), ("companies", "company"), ("series", "series")):
        for note in sorted((area_dir / folder).glob("*.md")):
            fm, _ = _frontmatter(note)
            if note.name == "index.md":
                continue
            if fm.get("type") != kind:
                if folder != "series":   # a note here that does not read as one (a colon in a value breaks the header)
                    unreadable.append(str(note.relative_to(base)))
                continue
            g.node(kind, note.stem, str(fm.get("title") or note.stem), str(note.relative_to(base)),
                   description=fm.get("description"), group=fm.get("group"), aliases=_list(fm.get("aliases")),
                   status=str(fm.get("status") or "").split(";")[0][:40])

    # --- the top of the hierarchy: goals, and topic groups from the topic notes -----------------------------------
    def handle(a) -> str:
        return str(a or "").strip().lower().lstrip("@")
    goal_accounts: dict[tuple[str, str], str] = {}
    for note in sorted((area_dir / "goals").glob("*.md")):
        fm, _ = _frontmatter(note)
        if note.name == "index.md":
            continue
        if fm.get("type") != "goal":
            unreadable.append(str(note.relative_to(base)))
            continue
        gid = g.node("goal", note.stem, str(fm.get("title") or note.stem), str(note.relative_to(base)),
                     description=fm.get("description"), platform=fm.get("platform"), metric=fm.get("metric"),
                     target=fm.get("target"), deadline=fm.get("deadline"), accounts=_list(fm.get("accounts")),
                     status=str(fm.get("status") or ""))
        for a in _list(fm.get("accounts")):
            goal_accounts[(str(fm.get("platform")), handle(a))] = gid
    followers: dict[str, dict] = {}
    readings: dict[str, dict] = defaultdict(dict)   # every reading per goal, by day (the last one that day wins)
    history = area_dir / "history.jsonl"
    for line in history.read_text(encoding="utf-8").splitlines() if history.is_file() else []:
        if '"followers"' not in line:
            continue
        try:
            e = json.loads(line)
        except ValueError:
            continue
        gid = goal_accounts.get((str(e.get("platform")), handle(e.get("account"))))
        if e.get("event") == "followers" and gid and str(e.get("measured_at")) >= followers.get(gid, {}).get("measured_at", ""):
            followers[gid] = {"count": e.get("count"), "measured_at": str(e.get("measured_at")), "account": e.get("account")}
        if e.get("event") == "followers" and gid and isinstance(e.get("count"), int) and e.get("measured_at"):
            day = str(e["measured_at"])[:10]
            if str(e["measured_at"]) >= readings[gid].get(day, ("", 0))[0]:
                readings[gid][day] = (str(e["measured_at"]), e["count"])
    for nid in [n for n in g.nodes if n.startswith("topic:")]:
        group = g.nodes[nid].get("group")
        if group:
            grp = g.node("group", re.sub(r"[^a-z0-9]+", "-", str(group).lower()).strip("-"), str(group))
            g.edge(nid, "part_of", grp)
            g.nodes[nid]["parent"] = grp

    def about(src: str, kind: str, slugs, where: str) -> None:
        for slug in _list(slugs):
            nid = f"{kind}:{slug}"
            if nid not in g.nodes:
                unknown[kind].add(f"{slug} (named in {where})")
                continue
            g.edge(src, "about", nid)

    # --- projects -------------------------------------------------------------------------------------------------
    projects: dict[str, dict] = {}
    untagged_projects = []
    for bucket_dir, archived in gl["buckets"]:
        for folder in sorted(bucket_dir.glob("*/")) if bucket_dir.is_dir() else []:
            name = folder.name
            if not re.match(r"^(VID|PROJ|COD)-", name):
                continue
            manifest_path = folder / "content-manifest.yaml"
            m = {}
            if manifest_path.is_file():
                try:
                    m = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
                except yaml.YAMLError:
                    m = {}
            else:
                m, _ = _frontmatter(folder / "AGENTS.md")
            strategy = m.get("strategy") if isinstance(m.get("strategy"), dict) else {}
            history = [h for h in m.get("phase_history") or [] if isinstance(h, dict)]
            last = max((d for d in (_day(h.get("at")) for h in history) if d), default=_day(m.get("created")))
            born = _day(m.get("created")) or min((d for d in (_day(h.get("at")) for h in history) if d), default=None)
            languages = sorted(k for k in (m.get("languages") or {})) if isinstance(m.get("languages"), dict) else []
            title = str(m.get("working_title") or m.get("title") or m.get("description") or name)
            nid = g.node("project", name, title, str(folder.relative_to(base)), phase=m.get("phase") or m.get("status"),
                         format=m.get("format") or m.get("project-type"), pillar=strategy.get("pillar"),
                         stage=strategy.get("stage"), archived=archived or None, languages=languages,
                         last_change=last.isoformat() if last else None,
                         created=born.isoformat() if born else None)
            projects[name] = {"id": nid, "phase": m.get("phase"), "archived": archived, "last": last, "languages": languages,
                              "has_manifest": manifest_path.is_file()}
            about(nid, "topic", m.get("topics"), name)
            first = next((f"topic:{t}" for t in _list(m.get("topics")) if f"topic:{t}" in g.nodes), None)
            if first:
                g.nodes[nid]["parent"] = first
            about(nid, "person", m.get("people"), name)
            about(nid, "company", m.get("companies"), name)
            if not _list(m.get("topics")) and manifest_path.is_file():   # folders without a manifest tag by choice
                untagged_projects.append(name)
            series = m.get("series")
            if isinstance(series, dict) and series.get("id"):
                sid = f"series:{series['id']}"
                if sid not in g.nodes:
                    g.node("series", str(series["id"]), str(series.get("title") or series["id"]))
                g.edge(nid, "part_of", sid)
                g.nodes[nid]["series_part"] = series.get("part")
            if (m.get("phase") != "published" and not archived and manifest_path.is_file() and last
                    and (today - last).days > STALL_DAYS):
                strays["stalled_projects"].append({"id": nid, "title": title, "phase": m.get("phase"),
                                                   "days": (today - last).days, "path": str(folder.relative_to(base))})

    def project_id(name) -> str | None:
        return projects.get(str(name), {}).get("id")

    published = {n for n, p in projects.items() if p["phase"] == "published"}
    counts: dict[str, Counter] = defaultdict(Counter)

    # --- ideas ----------------------------------------------------------------------------------------------------
    untagged_ideas = []
    for i in _json(banks_dir / "idea-bank/catalog.json", {}).get("ideas", []):
        key = str(i.get("idea"))
        nid = g.node("idea", key, str(i.get("title") or key), f"{banks_label}/idea-bank (idea_bank show {key})",
                     status=i.get("status"), format=i.get("format"), pillar=i.get("pillar"), stage=i.get("stage"),
                     description=(i.get("angle") or "")[:200], added=str(i.get("added") or "")[:10] or None)
        about(nid, "topic", i.get("topics"), f"idea {key}")
        open_idea = i.get("status") not in ("rejected", "dropped", "merged", "published")
        if not i.get("topics") and open_idea:
            untagged_ideas.append(key)
        if i.get("video") and project_id(i["video"]):
            g.edge(project_id(i["video"]), "came_from", nid)
            g.nodes[nid]["parent"] = project_id(i["video"])
        elif any(f"topic:{t}" in g.nodes for t in _list(i.get("topics"))):
            g.nodes[nid]["parent"] = next(f"topic:{t}" for t in _list(i.get("topics")) if f"topic:{t}" in g.nodes)
        if i.get("status") in ("new", "shortlisted") and not i.get("decisions"):
            strays["undecided_ideas"].append({"id": nid, "title": i.get("title"), "why": "no decision"})
        elif i.get("status") == "make" and not i.get("video") and not i.get("post"):
            strays["undecided_ideas"].append({"id": nid, "title": i.get("title"), "why": "make, no project"})

    # --- assets: graphics, B-roll, thumbnails; hooks and titles as counts -----------------------------------------
    graphics = _json(banks_dir / "graphics-bank/catalog.json", {})
    for it in graphics.get("items", []):
        video, key = str(it.get("video")), f"{it.get('video')}/{it.get('item')}"
        nid = g.node("asset", f"graphic/{key}", str(it.get("item")), (it.get("source") or None), asset="graphic",
                     status=it.get("status"), form=it.get("form"), description=(it.get("beat") or "")[:160])
        counts[video]["graphics"] += 1
        if project_id(video):
            g.edge(project_id(video), "made", nid)
            g.nodes[nid]["parent"] = project_id(video)
        for use in it.get("reuse") or []:
            if isinstance(use, dict) and project_id(use.get("in_video")):
                g.edge(project_id(use["in_video"]), "reused", nid)
        never_out = video in projects and video not in published and (projects[video]["archived"] or it.get("status") == "made"
                                                                      and any(s["id"] == project_id(video) for s in strays["stalled_projects"]))
        if it.get("status") in ("cut", "rejected") or never_out:
            strays["unused_assets"].append({"id": nid, "title": it.get("item"), "project": video,
                                            "why": it.get("status") if it.get("status") in ("cut", "rejected") else "project not published"})
    for t in graphics.get("templates", []):
        if t.get("status") == "active" and len(t.get("uses") or []) <= 1:
            unused["templates"].append({"title": f"{t.get('template')} {t.get('name')}", "uses": len(t.get("uses") or []),
                                        "use_for": t.get("use_for")})
    for it in _json(banks_dir / "broll-bank/catalog.json", {}).get("items", []):
        video = str(it.get("episode"))
        nid = g.node("asset", f"broll/{it.get('key')}", str(it.get("id")), it.get("path"), asset="broll", kind_of=it.get("kind"),
                     rights=it.get("rights"), description=(it.get("notes") or "")[:160])
        counts[video]["broll"] += 1
        if project_id(video):
            g.edge(project_id(video), "made", nid)
            g.nodes[nid]["parent"] = project_id(video)
        for use in it.get("reuses") or []:
            into = use.get("into") if isinstance(use, dict) else None
            if project_id(into):
                g.edge(project_id(into), "reused", nid)
        if it.get("present") and it.get("rights") == "cleared" and not it.get("reuses"):
            unused["cleared_broll"].append({"id": nid, "title": it.get("id"), "project": video, "path": it.get("path")})
        if it.get("present") and video in projects and video not in published and projects[video]["archived"]:
            strays["unused_assets"].append({"id": nid, "title": it.get("id"), "project": video, "why": "project not published"})
    thumbs = _json(banks_dir / "thumbnail-studio/catalog.json", {}).get("videos", {})
    for video, t in (thumbs.items() if isinstance(thumbs, dict) else []):
        counts[video]["thumbnails"] += len(t.get("latest_renders") or {}) if isinstance(t, dict) else 0
    for h in _json(banks_dir / "hook-bank/catalog.json", {}).get("hooks", []):
        if h.get("video"):
            counts[str(h["video"])]["hooks"] += 1
    for t in _json(banks_dir / "title-bank/catalog.json", {}).get("candidates", []):
        if t.get("video"):
            counts[str(t["video"])]["titles"] += 1

    # --- posts and experiments -----------------------------------------------------------------------------------
    releases = _json(area_dir / "catalog.json", {})
    forms: dict[str, set] = defaultdict(set)
    experiments = _json(area_dir / "experiments.json", {}).get("experiments", {})
    for key, e in (experiments.items() if isinstance(experiments, dict) else []):
        g.node("experiment", key, key, f"{area_label}/experiments.json", status=e.get("status"), description=(e.get("arm") or "")[:160])
    for v in releases.get("videos", []):
        for platform, rows in (v.get("platforms") or {}).items():
            for r in rows:
                vid = str(r.get("vid") or v.get("vid"))
                views = (r.get("metrics") or {}).get("views") if isinstance(r.get("metrics"), dict) else None
                nid = g.node("post", str(r.get("release_id")), f"{platform} {r.get('form') or ''} {r.get('posted_date') or ''}".strip(),
                             r.get("url"), platform=platform, form=r.get("form"), language=r.get("language"), status=r.get("status"),
                             account=r.get("account"), views=views if isinstance(views, int) else None,
                             posted=str(r.get("posted_date") or r.get("posted_at") or "")[:10] or None)
                gid = goal_accounts.get((platform, handle(r.get("account"))))
                if gid and r.get("status") in (None, "live"):
                    g.edge(nid, "counts_toward", gid)
                counts[vid]["posts"] += 1
                forms[vid].add(str(r.get("form") or ""))
                if platform in ("x", "linkedin") and str(r.get("form") or "").startswith(("carousel", "cards")):
                    forms[vid].add("written:" + platform)   # its own text went out with the slides: that is a written post too
                if r.get("language") and r.get("language") != "en":
                    forms[vid].add("lang:" + str(r["language"]))
                if project_id(vid):
                    g.edge(project_id(vid), "became", nid)
                    g.nodes[nid]["parent"] = project_id(vid)
                    if r.get("experiment") and f"experiment:{r['experiment']}" in g.nodes:
                        g.edge(project_id(vid), "tested_in", f"experiment:{r['experiment']}")
    for r in releases.get("unmatched", []):
        if r.get("status") not in (None, "unmatched"):
            continue   # a deleted or broken post is not waiting for a match
        strays["unmatched_posts"].append({"title": f"{r.get('platform')} {r.get('form') or 'post'} {r.get('posted_date') or ''}".strip(),
                                          "url": r.get("url"), "account": r.get("account"),
                                          "posted": str(r.get("posted_date") or r.get("posted_at") or "")[:10] or None})
    for it in _json(banks_dir / "content-calendar/catalog.json", {}).get("items", []):
        if it.get("video") and it.get("status") == "posted":
            forms[str(it["video"])].add(str(it.get("format") or ""))
    for name in sorted(published):
        have = forms.get(name, set())
        missing = []
        if not any(f.startswith("carousel") or f.startswith("cards") for f in have):
            missing.append("carousel")
        if not any((f in WRITTEN and not f.startswith(("carousel", "cards"))) or f.startswith("written:") for f in have):
            missing.append("written post")
        if "hinglish" not in projects[name]["languages"] and not any(f.startswith("lang:") for f in have):
            missing.append("Hinglish version")
        if missing:
            unused["not_repurposed"].append({"id": projects[name]["id"], "title": g.nodes[projects[name]["id"]]["title"], "missing": missing})
    for name, p in projects.items():
        if counts.get(name):
            g.nodes[p["id"]]["counts"] = dict(sorted(counts[name].items()))

    # --- notes that name a project (from the workspace catalog) ---------------------------------------------------
    notes = Counter()
    catalog = gl["state"] / "okf/catalog.jsonl"
    if catalog.is_file():
        for line in catalog.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("project") and not row.get("parked"):
                notes[str(row["project"])] += 1
    for name, n in notes.items():
        if project_id(name):
            g.nodes[project_id(name)].setdefault("counts", {})["notes"] = n

    # --- second layer: memory notes, taste files, skills ----------------------------------------------------------
    mem = memory_dir(base)
    memory_checked = mem.is_dir()
    taste: dict[str, str] = {}
    brand_dir: Path = gl["brand"]
    for name in TASTE_FILES:
        brand_hits = list(brand_dir.glob(name)) + list(brand_dir.glob(f"*/{name}")) if brand_dir.is_dir() else []
        hits = sorted(p for p in list(base.glob(name)) + brand_hits if p.is_file() and not p.is_symlink())
        if hits:
            taste[name] = g.node("taste", name, name, str(hits[0].relative_to(base)))
    skills_dir = base / "studio-plugin/skills"
    if not skills_dir.is_dir() and gl["mode"] == "split":
        try:
            from tools.shared.paths import engine_root

            cand = engine_root() / "studio-plugin/skills"
            if cand.is_dir():
                skills_dir = cand
        except FileNotFoundError:
            pass
    skill_text = {}
    for skill in sorted(skills_dir.glob("*/SKILL.md")) if skills_dir.is_dir() else []:
        fm, body = _frontmatter(skill)
        skill_path = str(skill.relative_to(base)) if skill.is_relative_to(base) else str(skill)
        g.node("skill", skill.parent.name, skill.parent.name, skill_path, description=str(fm.get("description") or "")[:200])
        skill_text[skill.parent.name] = body
    for name, body in skill_text.items():
        for tname, tid in taste.items():
            if tname in body:
                g.edge(f"skill:{name}", "reads", tid)
        for other in skill_text:
            if other != name and re.search(rf"(?<![\w-]){re.escape(other)}(?![\w-])", body):
                g.edge(f"skill:{name}", "hands_off_to", f"skill:{other}")
    folded = defaultdict(set)
    learnings_hist = banks_dir / "learnings/history.jsonl"
    for line in learnings_hist.read_text(encoding="utf-8").splitlines() if learnings_hist.is_file() else []:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("event") == "fold" and e.get("note"):
            for f in e.get("files") or []:
                folded[str(e["note"])].add(str(f.get("file") if isinstance(f, dict) else f))
    if memory_checked:
        links: dict[str, set] = {}
        meta = {}
        for note in sorted(mem.glob("*.md")):
            if note.name == "MEMORY.md":
                continue
            fm, body = _frontmatter(note)
            kind = (fm.get("metadata") or {}).get("type") if isinstance(fm.get("metadata"), dict) else fm.get("type")
            meta[note.stem] = kind
            links[note.stem] = set(re.findall(r"\[\[([^\]|#]+)", body))
            g.node("memory", note.stem, str(fm.get("name") or note.stem), None, description=str(fm.get("description") or "")[:200], type=kind)
        linked_to = {t for ts in links.values() for t in ts}
        for name, targets in links.items():
            dead = sorted(t for t in targets if t not in links)
            for t in targets - set(dead):
                g.edge(f"memory:{name}", "links_to", f"memory:{t}")
            if dead:
                strays["loose_memory_notes"].append({"id": f"memory:{name}", "title": name, "why": "link to missing note: " + ", ".join(dead)})
            elif not targets and name not in linked_to:
                strays["loose_memory_notes"].append({"id": f"memory:{name}", "title": name, "why": "no links"})
            files = folded.get(name + ".md", set())
            for f in sorted(files):
                fname = Path(f).name
                parts = Path(f).parts
                if fname in taste:
                    g.edge(f"memory:{name}", "changed", taste[fname])
                elif "skills" in parts and parts.index("skills") + 1 < len(parts) and f"skill:{parts[parts.index('skills') + 1]}" in g.nodes:
                    g.edge(f"memory:{name}", "changed", f"skill:{parts[parts.index('skills') + 1]}")
            if meta[name] == "feedback" and not files:
                strays["unfolded_rules"].append({"id": f"memory:{name}", "title": name, "why": "no fold record"})

    # --- unrecorded media (the status tool's existing check, which lists the first files of each kind) ------------
    media_more = 0
    if not os.environ.get("CONTENT_GRAPH_ROOT"):
        try:
            from tools.workspace.workspace_status import generated_media_status
            media = generated_media_status()
            for key in ("staging_older_than_2_days", "unlogged_src_images"):
                for f in media.get(key, {}).get("files", []):
                    strays["unrecorded_media"].append({"title": f.get("path") if isinstance(f, dict) else f, "why": key.replace("_", " ")})
                media_more += max(0, media.get(key, {}).get("count", 0) - len(media.get(key, {}).get("files", [])))
        except Exception as error:  # noqa: BLE001 - a report, never a failure
            strays["unrecorded_media"].append({"title": "check did not run", "why": str(error)[:120]})

    # --- the hierarchy: levels, and what each branch rolls up ------------------------------------------------------
    for n in g.nodes.values():
        if n["kind"] in LEVELS:
            n["level"] = LEVELS[n["kind"]]
    about_topics: dict[str, list[str]] = defaultdict(list)
    for src, rel, dst in g.edges:
        if rel == "about" and dst.startswith("topic:") and src.startswith("project:"):
            about_topics[src].append(dst)
    goal_of = {src: dst for src, rel, dst in g.edges if rel == "counts_toward"}
    posts_of: dict[str, list[str]] = defaultdict(list)
    for src, rel, dst in g.edges:
        if rel == "became":
            posts_of[src].append(dst)
    def roll(project_ids, goal=None) -> dict:
        posts = [p for pid in project_ids for p in posts_of.get(pid, []) if goal is None or goal_of.get(p) == goal]
        return {"projects": len({pid for pid in project_ids if goal is None or any(goal_of.get(p) == goal for p in posts_of.get(pid, []))}),
                "posts": len(posts), "views": sum(g.nodes[p].get("views") or 0 for p in posts)}
    topic_projects: dict[str, set] = defaultdict(set)
    for pid, ts in about_topics.items():
        for t in ts:
            topic_projects[t].add(pid)
    group_projects: dict[str, set] = defaultdict(set)
    for t, pids in topic_projects.items():
        if g.nodes[t].get("parent"):
            group_projects[g.nodes[t]["parent"]] |= pids
    for nid, n in g.nodes.items():
        if n["kind"] == "project":
            n["rollup"] = roll([nid])
        elif n["kind"] == "topic":
            n["rollup"] = roll(sorted(topic_projects.get(nid, ())))
        elif n["kind"] == "group":
            n["rollup"] = roll(sorted(group_projects.get(nid, ())))
    for nid, n in g.nodes.items():
        if n["kind"] != "goal":
            continue
        reading = followers.get(nid, {})
        target = n.get("target") if isinstance(n.get("target"), int) else None
        n["followers"] = reading.get("count")
        n["measured_at"] = reading.get("measured_at")
        n["readings"] = [[day, c] for day, (_, c) in sorted(readings.get(nid, {}).items())][-26:]
        n["progress"] = round(reading["count"] / target, 4) if reading.get("count") is not None and target else None
        n["rollup"] = roll(sorted(p for p in g.nodes if p.startswith("project:")), goal=nid)
        n["by_group"] = {g.nodes[grp]["title"]: roll(sorted(pids), goal=nid) for grp, pids in sorted(group_projects.items())}
        n["untagged_views"] = sum(g.nodes[p].get("views") or 0 for p, gl in goal_of.items() if gl == nid
                                  and not about_topics.get(g.nodes[p].get("parent", "")))

    nodes = sorted(g.nodes.values(), key=lambda n: n["id"])
    edges = sorted(e for e in g.edges if e[0] in g.nodes and e[2] in g.nodes)
    for lists in (strays, unused):
        for key in lists:
            lists[key].sort(key=lambda r: json.dumps(r, sort_keys=True, ensure_ascii=False))
    return {
        "schema": 1, "as_of": today.isoformat(),
        "counts": {"nodes": dict(sorted(Counter(n["kind"] for n in nodes).items())), "edges": dict(sorted(Counter(e[1] for e in edges).items()))},
        "nodes": nodes, "edges": [list(e) for e in edges],
        "strays": {k: {"what": STRAY_NAMES[k], "count": len(v) + (media_more if k == "unrecorded_media" else 0), "items": v}
                   for k, v in strays.items()},
        "unused": {k: {"what": UNUSED_NAMES[k], "count": len(v), "items": v} for k, v in unused.items()},
        "tagging": {"untagged_projects": sorted(untagged_projects), "untagged_ideas": sorted(untagged_ideas),
                    "unknown_names": {k: sorted(v) for k, v in sorted(unknown.items())}, "unreadable_notes": sorted(unreadable),
                    "new_topics": sorted(n["id"] for n in nodes if n["kind"] == "topic" and n.get("status") == "new")},
        "memory_layer": memory_checked,
    }


def write(base: Path | None = None) -> dict:
    base = base or root()
    data = build(base)
    out = graph_path(base)
    out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if not out.is_file() or out.read_text(encoding="utf-8") != text:
        tmp = out.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(out)
    return data


def load(base: Path | None = None, fresh: bool = False) -> dict:
    base = base or root()
    if fresh or not graph_path(base).is_file():
        return write(base)
    return _json(graph_path(base), None) or write(base)


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 1]


def find(data: dict, query: str, kinds: list[str] | None = None, limit: int = 15) -> list[dict]:
    want = _words(query)
    out = []
    for n in data["nodes"]:
        if kinds and n["kind"] not in kinds:
            continue
        title = " ".join(_words(n["title"] + " " + n["id"].split(":", 1)[1] + " " + " ".join(n.get("aliases") or [])))
        rest = " ".join(_words(str(n.get("description") or "") + " " + str(n.get("group") or "")))
        score = sum(3 if re.search(rf"\b{re.escape(w)}", title) else 1 if re.search(rf"\b{re.escape(w)}", rest) else 0 for w in want)
        hit = sum(1 for w in want if re.search(rf"\b{re.escape(w)}", title + " " + rest))
        if want and hit == len(want):
            out.append((score + (2 if n["kind"] in ("project", "topic", "series") else 0), n))
    out.sort(key=lambda x: (-x[0], x[1]["id"]))
    return [n for _, n in out[:limit]]


def around(data: dict, thing: str) -> tuple[dict | None, dict[str, list[dict]]]:
    by_id = {n["id"]: n for n in data["nodes"]}
    node = by_id.get(thing) or next((by_id[k] for k in by_id if k.split(":", 1)[1] == thing), None)
    if node is None:
        hits = find(data, thing, limit=1)
        node = hits[0] if hits else None
    if node is None:
        return None, {}
    groups: dict[str, list[dict]] = defaultdict(list)
    for src, rel, dst in data["edges"]:
        if src == node["id"]:
            groups[rel].append(by_id[dst])
        elif dst == node["id"]:
            groups[f"{rel} (from)"].append(by_id[src])
    return node, dict(sorted(groups.items()))


def children(data: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for n in data["nodes"]:
        if n.get("parent"):
            out[n["parent"]].append(n)
    return out


def tree_lines(data: dict, goal: str | None = None, depth: int = 3) -> list[str]:
    """The content tree: topic groups, topics, projects (and below them their ideas, assets and posts at depth 4).
    With a goal, only projects that posted on its accounts, with that goal's posts and views."""
    by_id = {n["id"]: n for n in data["nodes"]}
    kids = children(data)
    goal_id = None
    if goal:
        goal_id = next((n["id"] for n in data["nodes"] if n["kind"] == "goal" and (goal in n["id"] or goal == n.get("platform"))), None)
        if goal_id is None:
            return [f"no goal matches {goal!r}; goals: " + ", ".join(n["id"] for n in data["nodes"] if n["kind"] == "goal")]
    counts_toward = {s: d for s, rel, d in data["edges"] if rel == "counts_toward"}
    def stat(n, posts=None):
        if goal_id is None:
            r = n.get("rollup") or {}
            return f"{r.get('projects', 0)} projects, {r.get('posts', 0)} posts, {r.get('views', 0):,} views"
        r = posts
        return f"{r['projects']} projects, {r['posts']} posts, {r['views']:,} views"
    lines = []
    if goal_id:
        gnode = by_id[goal_id]
        lines.append(f"{gnode['title']}: {(f"{gnode['followers']:,}" if gnode.get('followers') is not None else '?')} now ({(gnode.get('progress') or 0):.1%}); "
                     f"{gnode['rollup']['posts']} posts, {gnode['rollup']['views']:,} views")
    def goal_roll(pids):
        posts = [p for pid in pids for p in kids.get(pid, []) if p["kind"] == "post" and counts_toward.get(p["id"]) == goal_id]
        return {"projects": len({p["parent"] for p in posts}), "posts": len(posts), "views": sum(p.get("views") or 0 for p in posts)}
    topic_projects = defaultdict(set)
    for s, rel, d in data["edges"]:
        if rel == "about" and s.startswith("project:") and d.startswith("topic:"):
            topic_projects[d].add(s)
    groups = sorted((n for n in data["nodes"] if n["kind"] == "group"), key=lambda n: -(n.get("rollup") or {}).get("views", 0))
    for grp in groups:
        topics = [t for t in kids.get(grp["id"], []) if t["kind"] == "topic"]
        gpids = set().union(*(topic_projects.get(t["id"], set()) for t in topics)) if topics else set()
        gr = goal_roll(gpids) if goal_id else None
        if goal_id and not gr["posts"]:
            continue
        lines.append(f"{grp['title']}  ({stat(grp, gr)})")
        if depth < 2:
            continue
        def tkey(t):
            return -(goal_roll(topic_projects.get(t["id"], set()))["views"] if goal_id else (t.get("rollup") or {}).get("views", 0))
        for t in sorted(topics, key=tkey):
            tr = goal_roll(topic_projects.get(t["id"], set())) if goal_id else None
            if goal_id and not tr["posts"]:
                continue
            lines.append(f"  {t['title']}  ({stat(t, tr)})")
            if depth < 3:
                continue
            projects = [p for p in kids.get(t["id"], []) if p["kind"] == "project"]
            for p in sorted(projects, key=lambda p: -((goal_roll({p['id']}) if goal_id else p.get('rollup') or {}).get('views', 0))):
                pr = goal_roll({p["id"]}) if goal_id else None
                if goal_id and not pr["posts"]:
                    continue
                lines.append(f"    {p['title']}  [{p.get('phase') or ''}]  ({stat(p, pr)})")
                if depth >= 4:
                    below = Counter(c.get("asset") or c["kind"] for c in kids.get(p["id"], []))
                    if below:
                        lines.append("      " + ", ".join(f"{v} {k}" for k, v in sorted(below.items())))
    loose = [n for n in data["nodes"] if n["kind"] == "project" and not n.get("parent")]
    if loose and not goal_id:
        lines.append(f"(no topic: {', '.join(n['title'] for n in loose)})")
    return lines


def goal_lines(data: dict) -> list[str]:
    lines = []
    for n in (n for n in data["nodes"] if n["kind"] == "goal"):
        now = n.get("followers")
        lines.append(f"{n['title']}: {f'{now:,}' if now is not None else 'no reading yet'}"
                     + (f" of {n['target']:,} ({n['progress']:.1%}), measured {str(n.get('measured_at'))[:10]}" if now is not None else "")
                     + f"; {n['rollup']['posts']} posts, {n['rollup']['views']:,} views")
        for grp, r in sorted(n.get("by_group", {}).items(), key=lambda x: -x[1]["views"]):
            if r["posts"]:
                lines.append(f"  {grp}: {r['posts']} posts, {r['views']:,} views")
        if n.get("untagged_views"):
            lines.append(f"  (no topic: {n['untagged_views']:,} views)")
    return lines or ["no goal notes in <content-area>/goals/"]


def _line(n: dict) -> str:
    extra = [str(n[k]) for k in ("phase", "status", "format") if n.get(k)]
    return f"  {n['id']}  {n['title']}" + (f"  [{', '.join(extra)}]" if extra else "") + (f"\n      saved: {n['path']}" if n.get("path") else "")


def _print_lists(section: dict, only: str | None) -> None:
    for key, block in section.items():
        if only and key != only:
            continue
        print(f"{key}: {block['count']}  ({block['what']})")
        if block["count"] > len(block["items"]):
            print(f"  (the first {len(block['items'])} are listed; python3 -m tools.workspace.workspace_status has the rest)")
        for item in block["items"][: None if only else LIST_CAP]:
            detail = "; ".join(f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in item.items() if k not in ("id", "title") and v not in (None, ""))
            print(f"  - {item.get('title')}" + (f"  ({detail})" if detail else ""))
        if not only and len(block["items"]) > LIST_CAP:
            print(f"  ... {len(block['items']) - LIST_CAP} more: --list {key}")


def status(data: dict) -> dict:
    t = data["tagging"]
    return {"checked": True, "report_only": True, "as_of": data["as_of"],
            "untagged_projects": {"count": len(t["untagged_projects"]), "projects": t["untagged_projects"][:LIST_CAP]},
            "untagged_ideas": {"count": len(t["untagged_ideas"]), "ideas": t["untagged_ideas"][:LIST_CAP]},
            "unknown_names": t["unknown_names"], "unreadable_notes": t.get("unreadable_notes", []), "new_topics": t["new_topics"],
            "goals": {n["id"]: {"followers": n.get("followers"), "target": n.get("target"), "progress": n.get("progress")}
                      for n in data["nodes"] if n["kind"] == "goal"},
            "strays": {k: v["count"] for k, v in data["strays"].items()},
            "not_reused": {k: v["count"] for k, v in data["unused"].items()},
            "fix": "python3 -m tools.workspace.graph strays | unused; tag a project in its manifest (topics, people, companies) and an idea with idea_bank classify --topic"}


def brief_line(base: Path | None = None) -> str | None:
    """One line for the session brief, from the graph file as it stands (no rebuild here: SessionStart stays fast)."""
    data = _json(graph_path(base or root()), None)
    if not data:
        return None
    s, t = data["strays"], data["tagging"]
    parts = [f"{s['undecided_ideas']['count']} undecided ideas", f"{s['stalled_projects']['count']} stalled projects",
             f"{s['unmatched_posts']['count']} unmatched posts", f"{data['unused']['not_repurposed']['count']} published videos missing a carousel, written post or Hinglish version"]
    tag = []
    if t["untagged_projects"]:
        tag.append(f"{len(t['untagged_projects'])} projects with no topic")
    if t["untagged_ideas"]:
        tag.append(f"{len(t['untagged_ideas'])} open ideas with no topic")
    if t["unknown_names"]:
        tag.append(f"{sum(map(len, t['unknown_names'].values()))} unknown topic, person or company names")
    if t.get("unreadable_notes"):
        tag.append(f"{len(t['unreadable_notes'])} topic, person or company notes that do not read")
    goals = [n for n in data["nodes"] if n["kind"] == "goal" and n.get("followers") is not None]
    goal_text = ("Goals (graph goals): " + ", ".join(f"{n.get('platform', n['title'])} {n['followers']:,}/{n['target']:,}" for n in goals) + ".\n"
                 if goals else "")
    return (goal_text + "Content graph (python3 -m tools.workspace.graph strays | unused | find | tree): " + ", ".join(parts)
            + ("; tagging: " + ", ".join(tag) if tag else "") + ".")


# ---------- The weekly summary (step 4): one part of the Sunday summary, worked out from dates in the data -----------
# Stateless on purpose: the Sunday run is a fresh cloud session that keeps no files, so "this week" comes from the dates
# the graph already carries (a project's created day, an idea's added day, a post's posted day, each follower reading).
PLATFORM_WORDS = {"instagram": "Instagram", "x": "X", "youtube": "YouTube", "tiktok": "TikTok", "linkedin": "LinkedIn"}


def weekly(data: dict, today: date | None = None, limit: int = 3) -> dict:
    today = today or date.today()
    start = today - timedelta(days=6)
    in_week = lambda d: bool(d) and start.isoformat() <= str(d)[:10] <= today.isoformat()   # noqa: E731
    by_id = {n["id"]: n for n in data["nodes"]}
    goals = []
    for n in sorted((n for n in data["nodes"] if n["kind"] == "goal"), key=lambda n: -(n.get("followers") or 0)):
        rd = n.get("readings") or []
        before = next((c for d, c in reversed(rd) if d <= (today - timedelta(days=7)).isoformat()), None)
        last_day = rd[-1][0] if rd else None
        goals.append({"platform": n.get("platform"), "followers": n.get("followers"), "target": n.get("target"),
                      "progress": n.get("progress"), "last_day": last_day, "fresh": in_week(last_day),
                      "change": (n["followers"] - before) if n.get("followers") is not None and before is not None and in_week(last_day) else None})
    made = {k: [n for n in data["nodes"] if n["kind"] == k and in_week(n.get(f))]
            for k, f in (("project", "created"), ("idea", "added"), ("post", "posted"))}
    groups = Counter()
    for p in made["post"]:
        top = p
        while top and top["kind"] != "group" and top.get("parent"):
            top = by_id.get(top["parent"])
        groups[top["title"] if top and top["kind"] == "group" else "no topic yet"] += 1
    st, un = data["strays"], data["unused"]
    stalled_new = [i for i in st["stalled_projects"]["items"] if STALL_DAYS < (i.get("days") or 0) <= STALL_DAYS + 7]
    ideas_new = [i for i in st["undecided_ideas"]["items"] if in_week((by_id.get(i["id"]) or {}).get("added"))]
    unmatched_new = [i for i in st["unmatched_posts"]["items"] if in_week(i.get("posted"))]
    repurpose = sorted((by_id[i["id"]] for i in un["not_repurposed"]["items"] if i.get("id") in by_id),
                       key=lambda n: -((n.get("rollup") or {}).get("views") or 0))
    missing = {i["id"]: i.get("missing") or [] for i in un["not_repurposed"]["items"]}
    return {"from": start.isoformat(), "to": today.isoformat(), "goals": goals,
            "made": {k: {"count": len(v), "titles": [n["title"] for n in v][:limit]} for k, v in made.items()},
            "posts_by_group": dict(groups.most_common()),
            "new_strays": {"stalled_projects": [i["title"] for i in stalled_new], "undecided_ideas": len(ideas_new),
                           "unmatched_posts": len(unmatched_new)},
            "totals": {k: v["count"] for k, v in {**st, **un}.items()},
            "repurpose_next": [{"title": n["title"], "views": (n.get("rollup") or {}).get("views") or 0, "missing": missing.get(n["id"], [])}
                               for n in repurpose[:limit]],
            "new_topics": list((data.get("tagging") or {}).get("new_topics") or []),
            "untagged_ideas": len((data.get("tagging") or {}).get("untagged_ideas") or [])}


def weekly_lines(w: dict) -> list[str]:
    """The Sunday summary's part about the graph, in plain words (markdown: one heading, then lines)."""
    n = lambda x, word, many=None: f"{x:,} {word if x == 1 else (many or word + 's')}"   # noqa: E731
    L = ["## Your goals and the content graph"]
    for g in w["goals"]:
        name = PLATFORM_WORDS.get(g["platform"], g["platform"])
        if g["followers"] is None:
            L.append(f"- {name}: no follower count yet.")
            continue
        head = f"- {name}: {g['followers']:,} of {g['target']:,} ({(g['progress'] or 0):.1%})"
        if g["change"] is not None:
            head += f", {'up' if g['change'] > 0 else 'down'} {abs(g['change']):,} this week" if g["change"] else ", no change this week"
        elif g["last_day"]:
            head += f", no new count since {date.fromisoformat(g['last_day']).strftime('%b %-d')}"
        L.append(head + ".")
    m = w["made"]
    L.append(f"Made this week: {n(m['project']['count'], 'new project')}, {n(m['idea']['count'], 'new idea')} and {n(m['post']['count'], 'post')}"
             + (f" ({', '.join(f'{c} {k}' for k, c in w['posts_by_group'].items())})" if w["posts_by_group"] else "") + ".")
    ns, t = w["new_strays"], w["totals"]
    if ns["stalled_projects"]:
        L.append(f"Stopped moving this week ({STALL_DAYS} days with no change): {', '.join(ns['stalled_projects'][:5])}.")
    L.append(f"Ideas waiting for a decision: {t.get('undecided_ideas', 0):,}" + (f", {ns['undecided_ideas']} of them new this week" if ns["undecided_ideas"] else "") + ".")
    if t.get("unmatched_posts"):
        L.append(f"Posts not tied to a project: {t['unmatched_posts']:,}" + (f", {ns['unmatched_posts']} from this week" if ns["unmatched_posts"] else "") + ".")
    if w["repurpose_next"]:
        L.append(f"Published videos still missing a carousel, a written post or a Hinglish version: {t.get('not_repurposed', 0):,}. "
                 "The ones with the most views: " + "; ".join(
                     f"{r['title']} ({r['views']:,} views, no {' or '.join(r.get('missing') or ['other form'])})" for r in w["repurpose_next"]) + ".")
    if w["new_topics"]:
        L.append(f"New topics for you to keep, rename or merge: {', '.join(w['new_topics'])}.")
    if w["untagged_ideas"]:
        L.append(f"{n(w['untagged_ideas'], 'idea')} still {'has' if w['untagged_ideas'] == 1 else 'have'} no topic.")
    L.append("")
    return L


# ---------- Studio's Graph view (step 4): the graph as a few documents in the `graph` collection ----------
STUDIO_COLLECTION = "graph"
STUDIO_DOC_BYTES = 800_000          # under Studio's 900 KB document limit (content-studio src/store.ts MAX_DOC_BYTES)
STUDIO_LIST_ITEMS = 80              # items kept per stray or not-reused list; the count is always the full one
_STUDIO_KEEP = ("platform", "account", "views", "status", "phase", "format", "form", "asset", "kind_of", "rights",
                "group", "type", "last_change", "language", "aliases")


def _studio_node(n: dict) -> list:
    """[id, kind, title, parent, level, extra]: what the app draws and searches. Memory notes send their title,
    one-line summary and links only (the spec); paths and long descriptions stay on the Mac."""
    extra = {k: n[k] for k in _STUDIO_KEEP if n.get(k) not in (None, "", [])}
    if n.get("description") and n["kind"] != "asset":
        extra["d"] = str(n["description"])[:160]
    if n.get("rollup"):
        extra["r"] = [n["rollup"].get("projects", 0), n["rollup"].get("posts", 0), n["rollup"].get("views", 0)]
    if n["kind"] == "post" and str(n.get("path") or "").startswith("http"):
        extra["url"] = n["path"]
    return [n["id"], n["kind"], n["title"], n.get("parent"), n.get("level"), extra]


def studio_writes(data: dict) -> list[dict]:
    """The writes for Studio's batch: graph/summary (goals, groups, topics, lists, counts), then the dots and the
    connections in parts that each stay under the document limit. The sync replaces the whole collection, so a part
    left over from a bigger graph is deleted."""
    goals = [{k: n.get(k) for k in ("id", "title", "platform", "accounts", "target", "followers", "measured_at",
                                     "progress", "rollup", "by_group", "untagged_views")} for n in data["nodes"] if n["kind"] == "goal"]
    trim = lambda section: {k: {"what": v.get("what"), "count": v.get("count", len(v.get("items") or [])),
                                "items": [{x: i.get(x) for x in ("id", "title", "why", "days", "phase", "project", "status") if i.get(x) is not None}
                                          for i in (v.get("items") or [])[:STUDIO_LIST_ITEMS]]}
                            for k, v in (section or {}).items()}
    summary = {"as_of": data.get("as_of"), "schema": data.get("schema"), "counts": data.get("counts"),
               "goals": sorted(goals, key=lambda g: -(g.get("followers") or 0)),
               "strays": trim(data.get("strays")), "unused": trim(data.get("unused")),
               "tagging": {k: (v if isinstance(v, list) else v) for k, v in (data.get("tagging") or {}).items()},
               "memory_layer": data.get("memory_layer")}
    writes = []
    def parts(prefix: str, rows: list) -> None:
        chunk, size, n = [], 2, 0
        for row in rows:
            b = len(json.dumps(row, ensure_ascii=False, separators=(",", ":"))) + 1
            if chunk and size + b > STUDIO_DOC_BYTES:
                writes.append({"op": "set", "collection": STUDIO_COLLECTION, "doc_id": f"{prefix}-{n}", "body": {"rows": chunk}})
                chunk, size, n = [], 2, n + 1
            chunk.append(row); size += b
        writes.append({"op": "set", "collection": STUDIO_COLLECTION, "doc_id": f"{prefix}-{n}", "body": {"rows": chunk}})
        summary.setdefault("parts", {})[prefix] = n + 1
    parts("nodes", [_studio_node(n) for n in data["nodes"]])
    parts("edges", [list(e) for e in data["edges"]])
    # summary last, so the app never reads a summary that names parts not yet sent
    writes.append({"op": "set", "collection": STUDIO_COLLECTION, "doc_id": "summary", "body": summary})
    return writes


def self_test() -> int:
    checks = {}
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        def put(rel, text):
            p = base / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        put(f"{AREA}/topics/how-agents-are-built.md", "---\ntype: topic\ntitle: How agents are built\ndescription: Tools and skills.\ngroup: Agents\nstatus: approved\n---\n")
        put(f"{AREA}/people/ada-example.md", "---\ntype: person\ntitle: Ada Example\ndescription: A researcher.\nstatus: approved\n---\n")
        put(f"{AREA}/companies/acme.md", "---\ntype: company\ntitle: Acme\ndescription: A lab.\naliases: [Acme AI]\nstatus: approved\n---\n")
        put(f"{AREA}/goals/youtube-10k.md", "---\ntype: goal\ntitle: 10,000 on YouTube\nplatform: youtube\naccounts: ['@chan', '@old-chan']\nmetric: followers\ntarget: 10000\nstatus: approved\n---\n")
        put(f"{AREA}/history.jsonl", "\n".join(json.dumps(e) for e in [
            {"event": "followers", "platform": "youtube", "account": "@old-chan", "count": 100, "measured_at": "2026-01-01T00:00:00Z"},
            {"event": "followers", "platform": "youtube", "account": "chan", "count": 250, "measured_at": "2026-02-01T00:00:00Z"},
            {"event": "followers", "platform": "x", "account": "@chan", "count": 9, "measured_at": "2026-02-02T00:00:00Z"}]) + "\n")
        put(f"{AREA}/series/demo-series.md", "---\ntype: series\ndescription: A demo series.\n---\n# Demo series\n")
        put("workspace/1-Projects/VID-2026-01-one/content-manifest.yaml",
            'project: "VID-2026-01-one"\nworking_title: "What is a subagent"\nformat: youtube-short\nphase: published\n'
            "phase_history:\n- from: research\n  to: published\n  at: '2026-01-05T10:00:00-08:00'\n"
            "series:\n  id: demo-series\n  title: Demo\n  part: 1\ntopics: [how-agents-are-built]\npeople: [ada-example]\ncompanies: [acme, nobody-inc]\n")
        put("workspace/1-Projects/VID-2026-01-two/content-manifest.yaml",
            'project: "VID-2026-01-two"\nworking_title: "Stalled idea"\nformat: youtube-short\nphase: research\ncreated: "2026-01-02"\n')
        put(f"{BANKS}/idea-bank/catalog.json", json.dumps({"ideas": [
            {"idea": "sub", "title": "Subagents explained", "status": "in-project", "video": "VID-2026-01-one", "topics": ["how-agents-are-built"], "decisions": [{}]},
            {"idea": "loose", "title": "An idea nobody decided", "status": "new", "topics": [], "decisions": []},
            {"idea": "pick", "title": "Picked, no project", "status": "make", "topics": ["how-agents-are-built"], "decisions": [{}]}]}))
        put(f"{BANKS}/graphics-bank/catalog.json", json.dumps({"items": [
            {"video": "VID-2026-01-one", "item": "title-card", "status": "approved", "reuse": [{"in_video": "VID-2026-01-two"}]},
            {"video": "VID-2026-01-one", "item": "dropped-card", "status": "cut", "reuse": []}],
            "templates": [{"template": "G01", "name": "Teaser", "status": "active", "uses": []}, {"template": "G02", "name": "Busy", "status": "active", "uses": [1, 2]}]}))
        put(f"{BANKS}/broll-bank/catalog.json", json.dumps({"items": [
            {"key": "VID-2026-01-one/clip", "id": "clip", "episode": "VID-2026-01-one", "present": True, "rights": "cleared", "reuses": []}]}))
        put(f"{AREA}/catalog.json", json.dumps({"videos": [{"vid": "VID-2026-01-one", "platforms": {"youtube": [
            {"release_id": "youtube-abc", "vid": "VID-2026-01-one", "form": "short", "language": "en", "url": "https://example.com/abc", "posted_date": "2026-01-06",
             "account": "@chan", "status": "live", "metrics": {"views": 1200}}]}}],
            "unmatched": [{"platform": "x", "form": "thread", "url": "https://example.com/x", "posted_date": "2026-01-07"}]}))
        put("studio-plugin/skills/write-short-script/SKILL.md", "---\nname: write-short-script\ndescription: Write a Short.\n---\nRead VOICE.md, then hand off to plan-short-visuals.\n")
        put("studio-plugin/skills/plan-short-visuals/SKILL.md", "---\nname: plan-short-visuals\ndescription: Plan a Short.\n---\nPlan.\n")
        put("VOICE.md", "# Voice\n")
        put(f"{BANKS}/learnings/history.jsonl", json.dumps({"event": "fold", "note": "folded.md", "files": [{"file": "VOICE.md"}]}) + "\n")
        mem = base / "memory"
        put("memory/folded.md", "---\nname: folded\ndescription: A rule that reached VOICE.md\nmetadata:\n  type: feedback\n---\nSee [[other]].\n")
        put("memory/other.md", "---\nname: other\ndescription: Context\nmetadata:\n  type: project\n---\nBody.\n")
        put("memory/alone.md", "---\nname: alone\ndescription: A rule nobody folded\nmetadata:\n  type: feedback\n---\nSee [[gone]].\n")
        os.environ["CONTENT_GRAPH_ROOT"], os.environ["CONTENT_GRAPH_MEMORY"] = str(base), str(mem)
        day = date(2026, 3, 1)
        d = build(base, day)
        edges = {tuple(e) for e in d["edges"]}
        ids = {n["id"] for n in d["nodes"]}
        one = "project:VID-2026-01-one"
        checks["project_about_topic_person_company"] = {(one, "about", "topic:how-agents-are-built"), (one, "about", "person:ada-example"), (one, "about", "company:acme")} <= edges
        checks["unknown_name_reported_not_linked"] = "company:nobody-inc" not in ids and any("nobody-inc" in x for x in d["tagging"]["unknown_names"].get("company", []))
        checks["series_and_idea_edges"] = {(one, "part_of", "series:demo-series"), (one, "came_from", "idea:sub")} <= edges
        checks["asset_made_and_reused"] = {(one, "made", "asset:graphic/VID-2026-01-one/title-card"), ("project:VID-2026-01-two", "reused", "asset:graphic/VID-2026-01-one/title-card")} <= edges
        checks["post_edge_and_counts"] = (one, "became", "post:youtube-abc") in edges and next(n for n in d["nodes"] if n["id"] == one)["counts"] == {"broll": 1, "graphics": 2, "posts": 1}
        checks["second_layer"] = {("skill:write-short-script", "reads", "taste:VOICE.md"), ("skill:write-short-script", "hands_off_to", "skill:plan-short-visuals"),
                                  ("memory:folded", "links_to", "memory:other"), ("memory:folded", "changed", "taste:VOICE.md")} <= edges
        s = {k: {i.get("title") for i in v["items"]} for k, v in d["strays"].items()}
        checks["stray_undecided_ideas"] = s["undecided_ideas"] == {"An idea nobody decided", "Picked, no project"}
        checks["stray_stalled_project"] = s["stalled_projects"] == {"Stalled idea"}
        checks["stray_unused_asset"] = s["unused_assets"] == {"dropped-card"}
        checks["stray_unmatched_post"] = d["strays"]["unmatched_posts"]["count"] == 1
        checks["stray_loose_and_unfolded"] = s["loose_memory_notes"] == {"alone"} and s["unfolded_rules"] == {"alone"}
        u = d["unused"]
        checks["unused_lists"] = ([i["title"] for i in u["templates"]["items"]] == ["G01 Teaser"] and u["cleared_broll"]["count"] == 1
                                  and u["not_repurposed"]["items"][0]["missing"] == ["carousel", "written post", "Hinglish version"])
        checks["untagged"] = d["tagging"]["untagged_projects"] == ["VID-2026-01-two"] and d["tagging"]["untagged_ideas"] == ["loose"]
        checks["same_input_same_output"] = json.dumps(build(base, day), sort_keys=True) == json.dumps(d, sort_keys=True)
        checks["find_ranks_title_first"] = [n["id"] for n in find(d, "subagent")][:1] == [one] and find(d, "acme ai")[0]["id"] == "company:acme"
        node, groups = around(d, "how-agents-are-built")
        checks["around_topic_lists_projects_and_ideas"] = node["id"] == "topic:how-agents-are-built" and {n["id"] for n in groups["about (from)"]} == {one, "idea:sub", "idea:pick"}
        write(base)
        first = graph_path(base).stat().st_mtime_ns
        write(base)
        checks["unchanged_graph_not_rewritten"] = graph_path(base).stat().st_mtime_ns == first
        checks["brief_line"] = ("2 undecided ideas" in (brief_line(base) or "") and "1 projects with no topic" in brief_line(base)
                                and brief_line(base).startswith("Goals (graph goals): youtube 250/10,000"))
        by = {n["id"]: n for n in d["nodes"]}
        goal = by["goal:youtube-10k"]
        checks["goal_latest_reading_across_old_handle"] = goal["followers"] == 250 and goal["progress"] == 0.025
        checks["post_counts_toward_goal"] = ("post:youtube-abc", "counts_toward", "goal:youtube-10k") in edges and goal["rollup"] == {"projects": 1, "posts": 1, "views": 1200}
        checks["levels_and_parents"] = (by["topic:how-agents-are-built"]["parent"] == "group:agents" and by["group:agents"]["level"] == 1
                                        and by[one]["parent"] == "topic:how-agents-are-built" and by["post:youtube-abc"]["parent"] == one
                                        and by["idea:pick"]["parent"] == "topic:how-agents-are-built" and by["idea:sub"]["parent"] == one)
        checks["rollup_up_the_tree"] = by["group:agents"]["rollup"]["views"] == 1200 and goal["by_group"]["Agents"]["views"] == 1200
        t = tree_lines(d, "youtube")
        checks["tree_for_a_goal"] = t[0].startswith("10,000 on YouTube: 250") and any("What is a subagent" in x and "1,200 views" in x for x in t)
        wk = weekly(d, date(2026, 2, 3))
        yt = next(g for g in wk["goals"] if g["platform"] == "youtube")
        checks["weekly_goal_change_and_lines"] = (yt["followers"] == 250 and yt["change"] == 150
                                                  and any(x.startswith("- YouTube: 250 of 10,000") for x in weekly_lines(wk))
                                                  and weekly_lines(wk)[0].startswith("## "))
        sw = studio_writes(d)
        checks["studio_writes"] = (sw[-1]["doc_id"] == "summary" and sw[-1]["body"]["parts"]["nodes"] >= 1
                                   and all(len(json.dumps(w["body"])) < STUDIO_DOC_BYTES + 1000 for w in sw)
                                   and any(r[1] == "goal" for w in sw if w["doc_id"].startswith("nodes") for r in w["body"]["rows"]))
        checks["goal_lines"] = goal_lines(d)[0].startswith("10,000 on YouTube: 250 of 10,000 (2.5%)")
        checks["status_shape"] = status(d)["strays"]["stalled_projects"] == 1 and status(d)["report_only"] is True
    failed = [k for k, v in checks.items() if not v]
    print(json.dumps({"passed": not failed, "checks": checks, "failed": failed}))
    return 1 if failed else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m tools.workspace.graph", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="cmd")
    b = sub.add_parser("build"); b.add_argument("--quiet", action="store_true")
    f = sub.add_parser("find"); f.add_argument("words"); f.add_argument("--kind", nargs="+"); f.add_argument("--limit", type=int, default=15)
    a = sub.add_parser("around"); a.add_argument("thing")
    for name in ("strays", "unused"):
        p = sub.add_parser(name); p.add_argument("--list", dest="only")
    sub.add_parser("status")
    tr = sub.add_parser("tree"); tr.add_argument("--goal"); tr.add_argument("--depth", type=int, default=3)
    sub.add_parser("goals")
    for p in (f, a, sub.choices["strays"], sub.choices["unused"], sub.choices["status"], tr, sub.choices["goals"]):
        p.add_argument("--fresh", action="store_true", help="rebuild the graph first")
        p.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if args.cmd == "build":
        data = write()
        if not args.quiet:
            print(f"graph: {sum(data['counts']['nodes'].values())} dots, {len(data['edges'])} connections -> {graph_path(root()).relative_to(root())}")
            print("  dots: " + ", ".join(f"{k} {v}" for k, v in data["counts"]["nodes"].items()))
            if not data["memory_layer"]:
                print("  memory notes are not on this machine; the second layer has skills and taste files only")
        return 0
    if not args.cmd:
        parser.print_help()
        return 2
    data = load(fresh=args.fresh)
    if args.cmd == "find":
        hits = find(data, args.words, args.kind, args.limit)
        if args.json:
            print(json.dumps(hits, ensure_ascii=False, indent=1))
        else:
            print("\n".join(_line(n) for n in hits) if hits else f"nothing matches {args.words!r}")
        return 0 if hits else 1
    if args.cmd == "around":
        node, groups = around(data, args.thing)
        if node is None:
            print(f"nothing matches {args.thing!r}")
            return 1
        if args.json:
            print(json.dumps({"node": node, "connections": groups}, ensure_ascii=False, indent=1))
            return 0
        print(_line(node).strip())
        if node.get("description"):
            print(f"  {node['description']}")
        if node.get("counts"):
            print("  has: " + ", ".join(f"{v} {k}" for k, v in node["counts"].items()))
        for rel, items in groups.items():
            if rel in ("made", "became") and len(items) > LIST_CAP:
                print(f"{rel}: {len(items)} ({', '.join(f'{v} {k}' for k, v in Counter(n.get('asset') or n.get('platform') or n['kind'] for n in items).items())})")
                continue
            print(f"{rel}: {len(items)}")
            for n in items:
                print(_line(n))
        return 0
    if args.cmd == "tree":
        print("\n".join(tree_lines(data, args.goal, args.depth)))
        return 0
    if args.cmd == "goals":
        print("\n".join(goal_lines(data)))
        return 0
    if args.cmd in ("strays", "unused"):
        section = data[args.cmd]
        if args.only and args.only not in section:
            print(f"no list {args.only!r}; lists: {', '.join(section)}")
            return 2
        if args.json:
            print(json.dumps(section if not args.only else section[args.only], ensure_ascii=False, indent=1))
        else:
            _print_lists(section, args.only)
        return 0
    print(json.dumps(status(data), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
