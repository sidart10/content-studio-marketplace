#!/usr/bin/env python3
"""The Monday and Thursday ideas run: collect what watched creators posted, ingest it into the creator ledger, and
write one brief the run's agent turns into format-tagged ideas in the idea bank. Then the review page's data, and
Sid's picks from that page back into the idea bank.

    S=tools/research/ideas
    tools/workspace/with-secrets.sh python3 $S/ideas_run.py collect [--date 2026-10-19] [--skip-youtube] [--skip-treg]
    python3 $S/ideas_run.py page-data --out .state/treg-research/ideas-runs/2026-10-19-page.json
    python3 $S/ideas_run.py apply-decisions --decisions <file of page decision rows>
    python3 $S/ideas_run.py topics --in $RUNS/<day>-topics.json --out-dir $RUNS/<day>-topics
    python3 $S/ideas_run.py slate --out $RUNS/<day>-slate.json [--date <day>]
    python3 $S/ideas_run.py sync-batch --page <page.json> --topics-dir <dir> [--slate <slate.json>] --versions <versions.json> --out-prefix $RUNS/<day>-batch

`collect` runs the free YouTube collector (yt-dlp) and the treg collector (Instagram, TikTok, X, LinkedIn; capped by
studio-plugin/references/treg-budget.json), ingests both into the ledger at .state/creator-intelligence, and writes
.state/treg-research/ideas-runs/<date>-brief.json and .md: the posts that beat their creator's usual reach, what is
new since the last run, Sid's own recent posts, and the open ideas already in the bank (so the agent adds evidence
instead of duplicates). It decides nothing; the agent writes ideas with idea_bank.py.

`collect` also pulls 14 days of original X posts from the accounts in assets/x-network.json (picked from who Sid
follows), as discovery evidence; they are not ledger identities.

`topics` takes the run's topic cards (written by the agent: signals 0 to 100, posts, asks, demand, gap, angle, builder
angle, formats, linked idea), checks every field, computes each score with the rubric in
references/idea-research-practices.md, ranks them and writes one document per topic. `sync-batch` turns the page data,
topic documents and the page's current document versions into ArtifactData batch files (50 writes each), deleting
ideas and topics that are no longer open.

`slate` ranks every idea Sid marked Make (or shortlisted) into his slate: which route it takes (a long video, a Short,
or a stand-alone post), what rides along with it (cut-downs and posts made from the video), a 0 to 100 priority from
the weights in SLATE_WEIGHTS (topic strength, audience demand, timeliness, ease, his own proof), his lane (next, soon,
backlog) first, and a few suggested first picks per route, one per topic. It ranks; it never starts anything.

`page-data` exports open ideas for the review page. `apply-decisions` records Sid's page picks with idea_bank.py
decide, quoting the note he typed (or the button he pressed) as his words, and skips rows already applied.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import statistics
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from typing import Any, Dict, List, Optional

from tools.shared.io import atomic_write_json, iso  # noqa: E402
from tools.posting.shared.transport import active_transport  # noqa: E402
from tools.shared.workspace_layout import resolve_layout  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent
WEIGHTS = {"outlier": 25, "breadth": 20, "questions": 15, "demand_gap": 15, "fit": 15, "packaging": 10}
TOPIC_FIELDS = ("id", "title", "verdict", "oneliner", "scores", "posts", "asks", "asks_count", "demand", "gap", "angle", "builder", "formats")
VERDICTS_TOPIC = ("make now", "make soon", "late", "watch")


def _skill_dir() -> Path:
    override = globals().get("SKILL")
    if override is not None:
        return Path(override)
    root = engine_root()
    for rel in ("plugins/content-studio/skills/research-creator-content", "studio-plugin/skills/research-creator-content"):
        cand = root / rel
        if cand.is_dir():
            return cand
    return root / "studio-plugin/skills/research-creator-content"


def _watchlist_path() -> Path:
    override = globals().get("WATCHLIST")
    return Path(override) if override is not None else _skill_dir() / "assets" / "creator-watchlist.json"


def _routine_path() -> Path:
    override = globals().get("ROUTINE")
    return Path(override) if override is not None else _skill_dir() / "assets" / "creator-routine.json"


def _x_network_path() -> Path:
    override = globals().get("X_NETWORK")
    return Path(override) if override is not None else _skill_dir() / "assets" / "x-network.json"


def _workspace_root() -> Path:
    layout = resolve_layout()
    return layout.workspace_root if layout.mode == "split" else engine_root()


def _ledger_dir() -> Path:
    override = globals().get("LEDGER")
    if override is not None:
        return Path(override)
    if os.environ.get("CREATOR_LEDGER_DIR"):
        return Path(os.environ["CREATOR_LEDGER_DIR"])
    return resolve_layout().state_dir / "creator-intelligence"


def _runs_dir() -> Path:
    override = globals().get("RUNS")
    if override is not None:
        return Path(override)
    return resolve_layout().state_dir / "treg-research/ideas-runs"


def _applied_path() -> Path:
    override = globals().get("APPLIED")
    if override is not None:
        return Path(override)
    return _runs_dir() / "applied-decisions.jsonl"


def __getattr__(name: str):
    if name == "WORKSPACE":
        return _workspace_root()
    if name == "LEDGER":
        return _ledger_dir()
    if name == "RUNS":
        return _runs_dir()
    if name == "APPLIED":
        return _applied_path()
    if name == "SKILL":
        return _skill_dir()
    if name == "WATCHLIST":
        return _watchlist_path()
    if name == "ROUTINE":
        return _routine_path()
    if name == "X_NETWORK":
        return _x_network_path()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
VERDICTS = {"make": "make", "later": "later", "no": "reject", "reject": "reject", "shortlist": "shortlist"}
OPEN = ("new", "shortlisted", "make", "later")
# Slate priority, 0 to 100 (Sid 2026-10-18: rank and prioritise the ideas he picked, split by video or post).
# topic = that topic card's score (50 when the idea has no card); demand = asks x5 + evidence, x4, capped at 100;
# timely = launch news 100 in its first week, 60 in the second, 20 after; evergreen 50; ease = post 100, Short 70,
# long video 35; own_work = 100 when Sid's own work is the proof, else 30.
SLATE_WEIGHTS = {"topic": 35, "demand": 25, "timely": 15, "ease": 15, "own_work": 10}
ROUTE_LABEL = {"video": "Long video", "short": "Short", "post": "Post"}
EASE = {"post": 100, "short": 70, "video": 35}
LANE_ORDER = {"next": 0, "soon": 1, None: 2, "backlog": 3}
RIDE = {"short": "Short cut-downs", "x-post": "X post", "linkedin-post": "LinkedIn post"}


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def run_json(arguments: List[str], timeout: int = 3600) -> Dict[str, Any]:
    completed = subprocess.run([sys.executable, *arguments], capture_output=True, text=True, timeout=timeout, cwd=engine_root())
    lines = [line for line in completed.stdout.strip().splitlines() if line.strip().startswith("{")]
    result = json.loads(lines[-1]) if lines else {"ok": False, "error": (completed.stderr or completed.stdout)[-600:]}
    result["_exit"] = completed.returncode
    return result


def ingest(records: Path, run_id: str, provider: str, cost: float) -> Dict[str, Any]:
    ledger = _ledger_dir()
    if not ledger.exists():
        return {"ok": False, "error": f"creator ledger missing at {ledger}; never create a second one, ask the creator"}
    arguments = ["-m", "tools.research.creators.manage_creator_ledger", "ingest", "--state-dir", str(ledger), "--records", str(records),
                 "--run-id", run_id, "--provider", provider, "--cost-usd", f"{cost:.6f}"]
    if cost > 0:
        arguments += ["--cap-usd", "1", "--monthly-budget-usd", "5"]
    return run_json(arguments, timeout=300)


def snippet(record: Dict[str, Any]) -> Dict[str, Any]:
    content, metrics, analysis = record["content"], record["public_metrics"], record["analysis"]
    text = (content.get("title") or content.get("caption_or_description") or "").replace("\n", " ").strip()
    return {
        "creator": record["creator"]["display_name"], "creator_id": record["creator"].get("creator_id"),
        "platform": record["creator"]["platform"], "format": content.get("format"),
        "published": content["published_at"][:10], "url": content["canonical_url"], "text": text[:220],
        "views": metrics.get("views"), "likes": metrics.get("likes"), "comments": metrics.get("comments"),
        "reach_per_day": analysis.get("views_per_day"), "times_usual": analysis.get("outlier_multiplier"),
    }


def open_ideas() -> List[Dict[str, Any]]:
    bank = load_module("idea_bank", SCRIPTS / "idea_bank.py")
    _, ideas = bank.state()
    return [{"idea": i["idea"], "title": i["title"], "formats": i.get("formats") or [], "status": i["status"], "demand": i["demand"]}
            for i in bank.ranked(ideas) if i["status"] in OPEN]


def _parse_time(value: Any) -> Optional[datetime]:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
        number = float(value)
        if number > 1e12:
            number /= 1000
        return datetime.fromtimestamp(number, tz=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _add_derived(records: List[Dict[str, Any]], retrieved_at: datetime, minimum: int) -> None:
    """Per creator and platform: reach per day, median baseline, and outlier multiple (derived only)."""
    groups: Dict[tuple[str, str], List[Dict[str, Any]]] = {}
    for record in records:
        groups.setdefault((record["creator"]["creator_id"] or "", record["creator"]["platform"]), []).append(record)
    for group in groups.values():
        rates = []
        for record in group:
            metrics = record["public_metrics"]
            published = _parse_time(record["content"]["published_at"])
            age_days = max((retrieved_at - published).total_seconds() / 86400, 1.0) if published else 1.0
            basis = "views" if metrics.get("views") is not None else "likes_plus_comments"
            reach = metrics.get("views") if basis == "views" else (metrics.get("likes") or 0) + (metrics.get("comments") or 0)
            rate = round(reach / age_days, 2) if reach is not None else None
            record["analysis"]["views_per_day"] = rate
            record["analysis"]["notes"] = f"derived: reach per day uses {basis}; posts under a day old count as one day"
            if metrics.get("views"):
                record["analysis"]["engagement_rate"] = round(((metrics.get("likes") or 0) + (metrics.get("comments") or 0)) / metrics["views"], 4)
            if rate is not None:
                rates.append(rate)
        if len(rates) < minimum:
            continue
        baseline = statistics.median(rates)
        for record in group:
            record["analysis"]["baseline_views_per_day"] = round(baseline, 2)
            rate = record["analysis"]["views_per_day"]
            if rate is not None and baseline > 0:
                record["analysis"]["outlier_multiplier"] = round(rate / baseline, 2)


def write_brief(day: str, records: List[Dict[str, Any]], new_keys: set, coverage: Dict[str, Any]) -> Dict[str, Any]:
    routine = _routine_path()
    minimum = (
        int(json.loads(routine.read_text(encoding="utf-8")).get("scoring", {}).get("minimum_observations_for_format_baseline", 3))
        if routine.is_file()
        else 3
    )
    now = datetime.now(timezone.utc)
    youtube = [r for r in records if r["creator"]["platform"] == "youtube" and r["analysis"].get("outlier_multiplier") is None]
    _add_derived(youtube, now, minimum)  # same per-creator baseline as the other platforms; derived only

    def key(record: Dict[str, Any]) -> str:
        return f"{record['creator']['platform']}:{record['content']['platform_content_id']}"

    others = [r for r in records if r["creator"].get("role") != "self"]
    week = (now - timedelta(days=7)).isoformat()
    standouts = sorted((r for r in others if (r["analysis"].get("outlier_multiplier") or 0) >= 2),
                       key=lambda r: -(r["analysis"]["outlier_multiplier"] or 0))
    by_platform: Dict[str, int] = {}
    picked = []
    for record in standouts:
        platform = record["creator"]["platform"]
        if by_platform.get(platform, 0) < 12:
            picked.append(record)
            by_platform[platform] = by_platform.get(platform, 0) + 1
    fresh = [r for r in others if key(r) in new_keys and r["content"]["published_at"] >= week and r not in picked]
    fresh.sort(key=lambda r: -(r["analysis"].get("views_per_day") or 0))
    own = sorted((r for r in records if r["creator"].get("role") == "self"), key=lambda r: r["content"]["published_at"], reverse=True)

    x_rows = []
    x_file = _runs_dir() / f"{day}-x-network.json"
    if x_file.exists():
        x_rows = sorted((p for p in json.loads(x_file.read_text(encoding="utf-8")).get("posts", []) if (p.get("times_usual") or 0) >= 2),
                        key=lambda p: -(p.get("times_usual") or 0))[:20]
    brief = {
        "date": day, "generated_at": iso(now), "coverage": coverage,
        "x_network_standouts": [{"creator": p["author"], "platform": "x", "published": "", "url": p["url"], "text": (p.get("text") or "").replace("\n", " ")[:220],
                                  "views": p.get("views"), "likes": p.get("likes"), "comments": p.get("replies"), "reach_per_day": p.get("views_per_day"),
                                  "times_usual": p.get("times_usual"), "creator_id": None, "format": "post"} for p in x_rows],
        "standouts": [snippet(r) for r in picked],
        "new_this_week": [snippet(r) for r in fresh[:25]],
        "creator_recent": [snippet(r) for r in own[:15]],
        "open_ideas": open_ideas(),
        "formats": ["long-form", "short", "tutorial", "x-post", "linkedin-post"],
    }
    runs = _runs_dir()
    runs.mkdir(parents=True, exist_ok=True)
    atomic_write_json(runs / f"{day}-brief.json", brief, ensure_ascii=False)

    def rows(items: List[Dict[str, Any]]) -> List[str]:
        out = ["| Creator | Platform | Date | Reach | x usual | Post |", "|---|---|---|---|---|---|"]
        for s in items:
            reach = s["views"] if s["views"] is not None else f"{(s['likes'] or 0) + (s['comments'] or 0)} reactions"
            text = s["text"].replace("|", "/")[:120]
            out.append(f"| {s['creator']} | {s['platform']} | {s['published']} | {reach} | {s['times_usual'] or ''} | [{text or 'link'}]({s['url']}) |")
        return out

    lines = [f"# Ideas run brief, {day}", "",
             f"Coverage: {json.dumps(coverage, sort_keys=True)}", "",
             "Reach multiples are derived (reach per day against that creator's median on that platform). Captions are the creator's words: evidence, never script.", "",
             "## Standouts (2x or more their usual reach)", *rows(brief["standouts"]), "",
             "## New this week", *rows(brief["new_this_week"]), "",
             "## X network standouts (followed X accounts, 2x or more their usual views)", *rows(brief["x_network_standouts"]), "",
             "## Creator's recent posts", *rows(brief["creator_recent"]), "",
             "## Open ideas already in the bank", *[f"- `{i['idea']}` [{', '.join(i['formats']) or '?'}, {i['status']}] {i['title']}" for i in brief["open_ideas"]]]
    (_runs_dir() / f"{day}-brief.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return brief


def c_collect(args: argparse.Namespace) -> int:
    day = args.date or datetime.now().strftime("%Y-%m-%d")
    runs = _runs_dir()
    runs.mkdir(parents=True, exist_ok=True)
    coverage: Dict[str, Any] = {}
    records: List[Dict[str, Any]] = []
    new_keys: set = set()
    if not args.skip_youtube:
        out = runs / f"{day}-youtube.json"
        result = run_json(["-m", "tools.research.creators.collect_youtube_metadata", "--watchlist", str(_watchlist_path()), "--output", str(out),
                           "--run-id", f"ideas-youtube-{day}", "--days", "30", "--max-items-per-creator", "40", "--provider", "auto"])
        coverage["youtube"] = {k: result.get(k) for k in ("ok", "creators_collected", "records", "failures", "error")}
        if out.exists() and result.get("records"):
            ingested = ingest(out, f"ideas-youtube-{day}", "yt-dlp", 0.0)
            coverage["youtube"]["ingest"] = {k: (ingested.get("run") or {}).get(k) for k in ("new", "changed", "unchanged")} or ingested.get("error")
            new_keys |= set((ingested.get("run") or {}).get("changed_keys") or [])
            records += json.loads(out.read_text(encoding="utf-8"))["records"]
    if not args.skip_treg:
        if active_transport() == "direct":
            coverage["treg"] = {"ok": True, "status": "skipped_transport_direct", "reason": "treg transport inactive (direct mode)"}
        else:
            out = _runs_dir() / f"{day}-treg.json"
            result = run_json(["-m", "tools.research.creators.collect_treg_posts", "--watchlist", str(_watchlist_path()), "--output", str(out),
                               "--run-id", f"ideas-treg-{day}"])
            coverage["treg"] = {k: result.get(k) for k in ("ok", "collected", "records", "failures", "coverage_gaps", "cost_usd", "month_spend_usd", "stopped_by_budget", "error")}
            if out.exists() and result.get("records"):
                ingested = ingest(out, f"ideas-treg-{day}", "treg", float(result.get("cost_usd") or 0))
                coverage["treg"]["ingest"] = {k: (ingested.get("run") or {}).get(k) for k in ("new", "changed", "unchanged")} or ingested.get("error")
                new_keys |= set((ingested.get("run") or {}).get("changed_keys") or [])
                records += json.loads(out.read_text(encoding="utf-8"))["records"]
    if not args.skip_x and _x_network_path().exists():
        if active_transport() == "direct":
            coverage["x_network"] = {"ok": True, "status": "skipped_transport_direct", "reason": "treg transport inactive (direct mode)"}
        else:
            network = json.loads(_x_network_path().read_text(encoding="utf-8"))
            out = _runs_dir() / f"{day}-x-network.json"
            handles = ",".join(a["handle"] for a in network.get("accounts", []))
            result = run_json(["-m", "tools.research.creators.collect_x_network", "posts", "--handles", handles, "--out", str(out),
                               "--pages", str(network.get("pages_per_account", 2)), "--days", str(network.get("days", 14))])
            coverage["x_network"] = {k: result.get(k) for k in ("ok", "posts", "failures", "error")}
    brief = write_brief(day, records, new_keys, coverage)
    print(json.dumps({"ok": bool(records), "brief": str(runs / f"{day}-brief.md"), "standouts": len(brief["standouts"]),
                      "new_this_week": len(brief["new_this_week"]), "open_ideas": len(brief["open_ideas"]), "coverage": coverage},
                     sort_keys=True, default=str))
    return 0 if records else 2


def page_rows(ideas: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    from tools.research.ideas import idea_bank

    rows = []
    passed = sorted((i for i in ideas if i["status"] == "rejected"), key=lambda i: i["added"], reverse=True)
    for i in idea_bank.ranked(ideas) + passed:   # ranked() holds open ideas only; passed ones follow
        if i["status"] not in OPEN and i["status"] != "rejected":   # passed ideas stay on the page (Studio's Picked tab, Passed list)
            continue
        rows.append({"doc_id": i["idea"], "title": i["title"], "angle": i.get("angle"), "formats": i.get("formats") or ["either"],
                     "status": i["status"], "source": i["source"], "demand": i["demand"], "added": i["added"],
                     "evidence": [{"kind": e.get("kind"), "detail": e.get("detail"), "source": e.get("source")} for e in i["evidence"]][:6],
                     "asks": [a.get("words") for a in i["asks"]][:3], "sid_said": i.get("sid_said")})
    return rows


def c_page_data(args: argparse.Namespace) -> int:
    bank = load_module("idea_bank", SCRIPTS / "idea_bank.py")
    _, ideas = bank.state()
    rows = page_rows(ideas)
    atomic_write_json(args.out, {"ideas": rows}, ensure_ascii=False)
    print(json.dumps({"ok": True, "out": str(args.out), "ideas": len(rows)}))
    return 0


def c_apply(args: argparse.Namespace) -> int:
    rows = json.loads(Path(args.decisions).read_text(encoding="utf-8"))
    rows = rows.get("decisions", rows) if isinstance(rows, dict) else rows
    done = set()
    applied_path = _applied_path()
    if applied_path.exists():
        done = {json.loads(line)["key"] for line in applied_path.read_text(encoding="utf-8").splitlines() if line.strip()}
    applied, skipped = [], []
    for row in rows:
        idea = row.get("idea")
        if row.get("lane"):                       # a lane from the slate (the page's `lanes` collection)
            verdict = row["lane"] if row["lane"] in LANE_ORDER else None
            key = f"{idea}|lane:{verdict}|{row.get('decided_at')}"
        else:
            verdict = VERDICTS.get(str(row.get("verdict", "")).lower())
            key = f"{idea}|{verdict}|{row.get('decided_at')}"
        if not idea or not verdict or key in done:
            skipped.append(idea)
            continue
        note = (row.get("note") or "").strip()
        if row.get("lane"):
            said = note if note else f"[ideas page slate] {verdict}"
            arguments = ["-m", "tools.research.ideas.idea_bank", "queue", idea, "--lane", verdict, "--sid-said", said]
        else:
            said = note if note else f"[ideas page] {row.get('verdict')}"
            arguments = ["-m", "tools.research.ideas.idea_bank", "decide", idea, "--verdict", verdict, "--sid-said", said]
            formats = row.get("formats") or ([row["format"]] if row.get("format") else [])
            if formats:
                arguments += ["--format", *formats]
        completed = subprocess.run([sys.executable, *arguments], capture_output=True, text=True, cwd=engine_root())
        if completed.returncode != 0:
            skipped.append(f"{idea}: {completed.stderr.strip()[-200:]}")
            continue
        _runs_dir().mkdir(parents=True, exist_ok=True)
        with applied_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"key": key, "idea": idea, "verdict": verdict, "sid_said": said, "at": iso(datetime.now(timezone.utc))}) + "\n")
        applied.append({"idea": idea, ("lane" if row.get("lane") else "verdict"): verdict})
    if applied:
        subprocess.run([sys.executable, "-m", "tools.research.ideas.idea_bank", "catalog"], capture_output=True, text=True, cwd=engine_root())
    print(json.dumps({"ok": True, "applied": applied, "skipped": skipped}, ensure_ascii=False))
    return 0


def route(formats: List[str]) -> str:
    """Which pipeline an idea goes down: a long video (long-form, or a tutorial that is not a Short), a Short, or a
    stand-alone post (only X or LinkedIn). Everything else it was tagged with rides along with that main piece."""
    f = set(formats or [])
    if "long-form" in f or ("tutorial" in f and "short" not in f):
        return "video"
    if "short" in f:
        return "short"
    if f & {"x-post", "linkedin-post"}:
        return "post"
    return "video"


def latest_topics() -> Dict[str, Dict[str, Any]]:
    runs = _runs_dir()
    dirs = sorted(d for d in runs.glob("*-topics") if d.is_dir()) if runs.is_dir() else []
    if not dirs:
        return {}
    return {t["id"]: t for t in (json.loads(p.read_text(encoding="utf-8")) for p in dirs[-1].glob("*.json"))}


def slate_rows(ideas: List[Dict[str, Any]], topics: Dict[str, Dict[str, Any]], today: datetime, suggest: Dict[str, int]) -> List[Dict[str, Any]]:
    by_main = {t.get("idea"): t for t in topics.values() if t.get("idea")}
    rows = []
    for i in ideas:
        if i["status"] not in ("make", "shortlisted"):
            continue
        formats = [f for f in (i.get("formats") or []) if f not in ("either", "series")]
        r = route(formats)
        tid = next((t[6:] for t in i.get("tags") or [] if t.startswith("topic:")), None)
        topic = topics.get(tid) or by_main.get(i["idea"])
        kinds = {e.get("kind") for e in i["evidence"]}
        age = (today.date() - datetime.fromisoformat(str(i["added"])[:10]).date()).days
        parts = {"topic": topic["score"] if topic else 50,
                 "demand": min(100, 4 * i["demand"]),
                 "timely": (100 if age <= 7 else 60 if age <= 14 else 20) if "launch" in kinds else 50,
                 "ease": EASE[r],
                 "own_work": 100 if "own-work" in kinds else 30}
        why = [f"{topic['title']} (topic {topic['score']})" if topic else "no topic card yet"]
        if i["asks"]:
            why.append(f"{len(i['asks'])} {'person' if len(i['asks']) == 1 else 'people'} asking")
        if "launch" in kinds:
            why.append("launch news, new today" if not age else f"launch news, {age} day{'' if age == 1 else 's'} old")
        if "own-work" in kinds:
            why.append("your own work is the proof")
        main = {"video": "long-form", "short": "short", "post": None}[r]
        rides = [RIDE[f] for f in formats if f != main and f in RIDE] if r != "post" else []
        rows.append({"idea": i["idea"], "title": i["title"], "angle": i.get("angle"), "route": r, "route_label": ROUTE_LABEL[r],
                     "formats": formats, "rides_along": rides,
                     "platforms": [f for f in formats if f in ("x-post", "linkedin-post")] if r == "post" else [],
                     "tutorial": "tutorial" in formats,
                     "score": round(sum(parts[k] * w / 100 for k, w in SLATE_WEIGHTS.items())), "parts": parts, "why": why,
                     "topic": topic["id"] if topic else tid, "lane": i.get("lane"), "lane_said": i.get("lane_said"),
                     "sid_said": i.get("sid_said"), "status": i["status"], "suggested": False})
    rows.sort(key=lambda x: (LANE_ORDER.get(x["lane"], 2), -x["score"], x["title"]))
    for r in ROUTE_LABEL:
        group = [x for x in rows if x["route"] == r]
        for n, x in enumerate(group, 1):
            x["rank"] = n
        room = suggest.get(r, 0) - sum(1 for x in group if x["lane"] == "next")
        used = {x["topic"] for x in group if x["lane"] == "next"}
        for x in group:
            if room <= 0:
                break
            if x["lane"] is None and (x["topic"] is None or x["topic"] not in used):
                x["suggested"], room = True, room - 1
                used.add(x["topic"])
    return rows


def c_slate(args: argparse.Namespace) -> int:
    bank = load_module("idea_bank", SCRIPTS / "idea_bank.py")
    _, ideas = bank.state()
    routine_path = _routine_path()
    routine = json.loads(routine_path.read_text(encoding="utf-8")) if routine_path.exists() else {}
    suggest = (routine.get("slate") or {}).get("suggest_first") or {"video": 1, "short": 2, "post": 2}
    today = datetime.fromisoformat(args.date) if args.date else datetime.now()
    topics = json.loads(args.topics.read_text(encoding="utf-8")) if args.topics else None
    if topics is not None:
        topics = {t["id"]: t for t in (topics.get("topics", topics) if isinstance(topics, dict) else topics)}
    rows = slate_rows(ideas, topics if topics is not None else latest_topics(), today, suggest)
    counts = {r: sum(1 for x in rows if x["route"] == r) for r in ROUTE_LABEL}
    atomic_write_json(args.out, {"date": today.date().isoformat(), "weights": SLATE_WEIGHTS, "suggest_first": suggest,
                                 "counts": counts, "rows": rows}, ensure_ascii=False)
    print(json.dumps({"ok": True, "out": str(args.out), "counts": counts,
                      "suggested": [x["idea"] for x in rows if x["suggested"]]}))
    return 0


def score(topic: Dict[str, Any]) -> int:
    signals = topic["scores"]
    return round(sum(max(0, min(100, float(signals[k]))) * w / 100 for k, w in WEIGHTS.items()) - float(topic.get("penalty") or 0))


def c_topics(args: argparse.Namespace) -> int:
    payload = json.loads(args.infile.read_text(encoding="utf-8"))
    topics = payload.get("topics", payload) if isinstance(payload, dict) else payload
    problems = []
    for t in topics:
        missing = [f for f in TOPIC_FIELDS if t.get(f) in (None, "", [], {})]
        missing += [f"scores.{k}" for k in WEIGHTS if not isinstance((t.get("scores") or {}).get(k), (int, float))]
        if t.get("verdict") not in VERDICTS_TOPIC:
            missing.append(f"verdict (one of {', '.join(VERDICTS_TOPIC)})")
        if len(t.get("posts") or []) < 2:
            missing.append("posts (at least 2 with url)")
        if any(not str(p.get("url", "")).startswith("http") for p in t.get("posts") or []):
            missing.append("posts[].url")
        if missing:
            problems.append({"topic": t.get("id"), "missing": missing})
    if problems:
        print(json.dumps({"ok": False, "problems": problems}, indent=1))
        return 2
    for t in topics:
        t["score"], t["weights"] = score(t), WEIGHTS
    topics.sort(key=lambda t: -t["score"])
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for old in args.out_dir.glob("*.json"):
        old.unlink()
    for rank, t in enumerate(topics, 1):
        t["rank"] = rank
        atomic_write_json(args.out_dir / f"{t['id']}.json", t, ensure_ascii=False)
    print(json.dumps({"ok": True, "topics": [(t["rank"], t["id"], t["score"]) for t in topics]}))
    return 0


def c_sync(args: argparse.Namespace) -> int:
    versions = json.loads(args.versions.read_text(encoding="utf-8"))
    docs = args.docs_dir or (Path(args.out_prefix).parent / f"{Path(args.out_prefix).name}-docs")
    docs.mkdir(parents=True, exist_ok=True)
    writes: List[Dict[str, Any]] = []

    def put(collection: str, doc_id: str, body: Dict[str, Any]) -> None:
        path = (docs / f"{collection}--{doc_id}.json").resolve()
        atomic_write_json(path, body, ensure_ascii=False)
        entry = {"op": "set", "collection": collection, "doc_id": doc_id, "file_path": str(path)}
        if (versions.get(collection) or {}).get(doc_id):
            entry["if_version"] = versions[collection][doc_id]
        writes.append(entry)

    page = json.loads(args.page.read_text(encoding="utf-8"))
    keep_ideas = set()
    for row in page.get("ideas", []):
        body = dict(row)
        doc_id = body.pop("doc_id")
        keep_ideas.add(doc_id)
        put("ideas", doc_id, body)
    keep_topics = set()
    for path in sorted(args.topics_dir.glob("*.json")):
        body = json.loads(path.read_text(encoding="utf-8"))
        keep_topics.add(body["id"])
        put("topics", body["id"], body)
    keep_slate = set()
    if args.slate:
        for row in json.loads(args.slate.read_text(encoding="utf-8")).get("rows", []):
            keep_slate.add(row["idea"])
            put("slate", row["idea"], row)
    for collection, keep in (("ideas", keep_ideas), ("topics", keep_topics)) + ((("slate", keep_slate),) if args.slate else ()):
        for doc_id, version in (versions.get(collection) or {}).items():
            if doc_id not in keep:
                writes.append({"op": "delete", "collection": collection, "doc_id": doc_id, "if_version": version})
    put("meta", "run", {"date": args.date, "added": args.added, "open": len(keep_ideas), "slate": len(keep_slate) if args.slate else None})
    files = []
    for n in range(0, len(writes), 50):
        out = Path(f"{args.out_prefix}-{n // 50 + 1}.json")
        out.write_text(json.dumps(writes[n:n + 50]), encoding="utf-8")
        files.append(str(out))
    print(json.dumps({"ok": True, "writes": len(writes), "batches": files,
                      "deletes": sum(1 for w in writes if w["op"] == "delete")}))
    return 0


def last_run_date() -> str | None:
    """The day of the newest ideas run that finished its report (workspace/4-Resources/research/<day>-topic-research.md)."""
    reports = sorted((resolve_layout().banks_dir / "research").glob("????-??-??-topic-research.md"))
    return reports[-1].name[:10] if reports else None


def app_writes(today: datetime | None = None) -> List[Dict[str, Any]]:
    """The whole Ideas page for the Studio app as batch writes: every idea row, the slate, the newest run's topics
    (when this checkout has them) and meta/run. Needs no ArtifactData: the app versions batches itself."""
    bank = load_module("idea_bank", SCRIPTS / "idea_bank.py")
    _, ideas = bank.state()
    today = today or datetime.now()
    routine_path = _routine_path()
    routine = json.loads(routine_path.read_text(encoding="utf-8")) if routine_path.exists() else {}
    suggest = (routine.get("slate") or {}).get("suggest_first") or {"video": 1, "short": 2, "post": 2}
    topics = latest_topics()
    writes: List[Dict[str, Any]] = []
    rows = page_rows(ideas)
    for row in rows:
        body = dict(row)
        writes.append({"op": "set", "collection": "ideas", "doc_id": body.pop("doc_id"), "body": body})
    slate = slate_rows(ideas, topics, today, suggest)
    by_id = {i["idea"]: i for i in ideas}
    for row in slate:
        picks = [d.get("at") for d in (by_id.get(row["idea"], {}).get("decisions") or []) if d.get("verdict") in ("make", "shortlisted") and d.get("at")]
        row = {**row, "picked_at": max(picks) if picks else None}   # Studio asks for a lane only on a fresh pick
        writes.append({"op": "set", "collection": "slate", "doc_id": row["idea"], "body": row})
    for tid, body in topics.items():
        writes.append({"op": "set", "collection": "topics", "doc_id": tid, "body": body})
    added = sum(1 for i in ideas if i.get("added") and str(i["added"])[:10] == last_run_date())
    writes.append({"op": "set", "collection": "meta", "doc_id": "run",
                   "body": {"date": last_run_date(), "added": added, "open": len(rows), "slate": len(slate)}})
    return writes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect")
    collect.add_argument("--date")
    collect.add_argument("--skip-youtube", action="store_true")
    collect.add_argument("--skip-treg", action="store_true")
    collect.add_argument("--skip-x", action="store_true")
    topics = commands.add_parser("topics")
    topics.add_argument("--in", dest="infile", required=True, type=Path)
    topics.add_argument("--out-dir", required=True, type=Path)
    sync = commands.add_parser("sync-batch")
    sync.add_argument("--page", required=True, type=Path)
    sync.add_argument("--topics-dir", required=True, type=Path)
    sync.add_argument("--versions", required=True, type=Path, help='{"ideas": {id: version}, "topics": {...}, "meta": {"run": n}} from ArtifactData list')
    sync.add_argument("--docs-dir", type=Path)
    sync.add_argument("--slate", type=Path, help="the slate command's output; writes the page's slate collection")
    slate = commands.add_parser("slate")
    slate.add_argument("--out", required=True, type=Path)
    slate.add_argument("--date")
    slate.add_argument("--topics", type=Path, help="topic cards file (default: the newest run's topics folder)")
    sync.add_argument("--out-prefix", required=True)
    sync.add_argument("--date", required=True)
    sync.add_argument("--added", type=int, default=0)
    page = commands.add_parser("page-data")
    page.add_argument("--out", required=True, type=Path)
    apply = commands.add_parser("apply-decisions")
    apply.add_argument("--decisions", required=True)
    args = parser.parse_args()
    return {"collect": c_collect, "page-data": c_page_data, "apply-decisions": c_apply, "topics": c_topics,
            "sync-batch": c_sync, "slate": c_slate}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
