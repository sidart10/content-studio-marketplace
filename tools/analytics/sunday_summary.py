#!/usr/bin/env python3
"""The Sunday 18:00 summary (#56, spec #36 story 41): next week's slate to approve, how last week went, what it cost,
what the nightly improver changed or proposes, and how many questions the agent asked Sid (the spec's success
measure: questions per video, from about 15-25 per Short toward 3 or fewer, and no repeated corrections).

    python3 -m tools.analytics.sunday_summary [--date YYYY-MM-DD] [--json] [--write] [--data-root PATH] [--proposals FILE]

--date is the Sunday the summary is for (default: today, Pacific time). "Last week" is the 7 days ending on it;
the slate is the 7 days after it. Prints the summary in plain words; --json prints the data instead. --write also
saves both under `<content-area>/agent/weekly-summary/<date>.md` and `.json`. Studio (#39) isn't live
yet: its Sunday card and push will read that .json (schema 1) once it is.

Reads only, from the main checkout (so a worktree run sees live data; --data-root overrides):
  - slate: the content calendar's catalog (workspace/4-Resources/content-calendar/catalog.json, track-content-calendar)
    and the post queue (post-queue.jsonl, tools.posting.post_queue)
  - results: Performance Checkpoints measured in the week (<VID>/publish/performance/*.json), hook-test decisions
    (hook-tests.jsonl), open trial cards (trial-cards.jsonl, tools.analytics.checkpoints.trial_loop), failed posts
  - spend: the spend ledger (tools.shared.spend_gate), rows in the week, per video and per run; and treg's own ledger
    for the 7 days before the run by caller tag (tools.analytics.treg_spend, read-only `treg usage`/`treg balance`; skipped with a
    custom --data-root unless TREG_SPEND_FIXTURE is set, and left out quietly when treg can't be reached)
  - improver: #49's night files (`<content-area>/agent/improver/proposals/<night>.json`, schema 1,
    merged over the week, each proposal id once with its latest status; or one file with --proposals) and the agent's
    own decisions in the decision log (each has an undo)
  - questions: `ask` entries in the decision log (tools.workspace.decisions.log), this week and the week before
  - the content graph (#137, tools.workspace.graph, rebuilt from the files): each goal's followers against 10,000 and
    the change over the week, what was made, projects that stopped moving, new ideas waiting, and the published videos
    with the most views that were never repurposed (skipped with a custom --data-root)
  - the repo series (#77, "Open Source You Should Know", series id trending-repos): its videos (content-manifest.yaml
    `series.id`), what went out (the releases registry's append-only history beside releases.yaml), comments from
    their checkpoints against Sid's other Shorts at the same window, spend per video against the caps (15 HeyGen
    credits, $5 of images) from the spend ledger, and DM sends and button taps from the comment-to-DM Worker
    (tools.posting.shared.dm_health.fetch, read-only GETs; skipped with a custom --data-root unless SERIES_DM_FIXTURE
    names a saved {"status", "offers"} file, and said plainly when the Worker can't be read). The 14-day review (or 28
    videos) is flagged when it is due.
Nothing here posts, sends, schedules or spends anything.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.shared.workspace_layout import resolve_layout  # noqa: E402
from tools.workspace.decisions.log import PT, main_checkout  # noqa: E402

def _embedded_area_rel(root: Path | None = None) -> str:
    for probe in ((root, None) if root is not None else (None,)):
        try:
            layout = resolve_layout(probe)
        except FileNotFoundError:
            continue
        if layout.mode == "embedded":
            base = layout.workspace_root.parent
            target = layout.releases_path.parent
            if target.is_relative_to(base):
                return target.relative_to(base).as_posix()
        return ""
    return ""


def _area_rels(root: Path | None = None) -> tuple[str, str, str, str, tuple[str, ...]]:
    area = _embedded_area_rel(root)
    if area:
        return (
            f"{area}/agent/weekly-summary",
            f"{area}/agent/improver/proposals",
            f"{area}/ledgers",
            f"{area}/agent/decision-log",
            (area, "history" + ".jsonl"),
        )
    return ("agent/weekly-summary", "agent/improver/proposals", "ledgers", "agent/decision-log", ("history" + ".jsonl",))


def _calendar_dir(root: Path) -> Path:
    from tools.shared.workspace_layout import is_split_mode

    if is_split_mode(root):
        return resolve_layout(root).calendar_dir
    return root / "workspace" / "4-Resources" / "content-calendar"


def __getattr__(name: str):
    if name == "CAL_REL":
        try:
            layout = resolve_layout()
            if layout.mode == "embedded":
                return layout.calendar_dir.relative_to(layout.workspace_root.parent).as_posix()
        except (FileNotFoundError, ValueError):
            pass
        return "calendar"
    out_rel, prop_rel, led_rel, log_rel, hist_rel = _area_rels()
    mapping = {
        "OUT_REL": out_rel,
        "PROPOSALS_DIR_REL": prop_rel,
        "LEDGERS_REL": led_rel,
        "TRACKED_LOG_REL": log_rel,
        "RELEASES_HISTORY": hist_rel,
    }
    if name in mapping:
        return mapping[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


SCHEMA = 1
TARGET_PER_VIDEO = 3

STATUS_WORDS = {"scheduled": "set to go out", "ready": "ready, needs your send it", "approved": "approved",
                "draft": "draft to look at", "in-production": "still being made", "planned": "planned, not made yet"}
NEEDS_YOU = ("ready", "draft")
SET = ("scheduled", "approved")
PLATFORM_WORDS = {"youtube": "YouTube", "youtube-shorts": "YouTube Shorts", "instagram": "Instagram", "tiktok": "TikTok",
                  "linkedin": "LinkedIn", "x": "X", "facebook": "Facebook", "threads": "Threads"}
TOPIC_WORDS = {"git": "commits and merges", "publish": "posting", "tooling": "tools and setup", "other": "other things",
               "narration_take": "voice takes", "post_copy": "post wording", "music_pick": "music", "spend": "spending",
               "scope": "what to make", "hook_pick": "hooks", "title": "titles", "cover": "covers", "cover_pick": "covers",
               "likeness": "photos of you", "locked_script": "locked scripts"}
WINDOW_WORDS = {"24h": "after a day", "72h": "after 3 days", "7d": "after a week", "28d": "after 4 weeks"}
SERIES_ID, SERIES_NAME = "trending-repos", "Open Source You Should Know"
def _bucket(name):
    """A spend row's bucket under its current name (rows written before 2026-12-17 carry the old one)."""
    from tools.shared import spend_gate
    return spend_gate.bucket(name)


SERIES_CAPS = {"heygen": 15.0, "images": 5.0}   # per video: HeyGen credits, dollars of images (hub "Approvals")
SERIES_REVIEW_DAYS, SERIES_REVIEW_VIDEOS = 14, 28
WORKER_RECENT = 20   # the Worker's /status lists its latest 20 sends and 20 taps


# ---------- small helpers ----------

def _read_jsonl(path: Path) -> list[dict]:
    out = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def _pt_day(at: str | None) -> str | None:
    """An ISO timestamp (or a bare date) as its Pacific date."""
    if not at:
        return None
    if len(at) == 10:
        return at
    try:
        dt = datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.date().isoformat()
    return dt.astimezone(PT).date().isoformat()


def _when(at: str | None) -> str:
    """'Mon 24 Nov, 6 pm' in Pacific time."""
    try:
        dt = datetime.fromisoformat(str(at).replace("Z", "+00:00")).astimezone(PT)
    except ValueError:
        return str(at)
    hour = dt.strftime("%I").lstrip("0")
    mins = "" if dt.minute == 0 else dt.strftime(":%M")
    return f"{dt.strftime('%a')} {dt.day} {dt.strftime('%b')}, {hour}{mins} {dt.strftime('%p').lower()}"


def _day_words(d: str) -> str:
    x = date.fromisoformat(d)
    return f"{x.strftime('%a')} {x.day} {x.strftime('%b')}"


def _platform(p: str | None) -> str:
    return PLATFORM_WORDS.get(p or "", (p or "?").replace("-", " ").title())


def _humanize_vid(vid: str | None) -> str:
    if not vid:
        return "a post"
    parts = vid.split("-")
    if vid.endswith("standalone-posts"):
        return "A stand-alone post"
    words = parts[3:] if len(parts) > 3 and parts[0] in ("VID", "POST", "PROJ") else parts
    return " ".join(words).capitalize() or vid


def _num(n) -> str:
    return f"{int(n):,}" if isinstance(n, (int, float)) else str(n)


class Week:
    def __init__(self, sunday: date):
        self.date = sunday
        self.start = sunday - timedelta(days=6)
        self.slate_start = sunday + timedelta(days=1)
        self.slate_end = sunday + timedelta(days=7)
        self.prev_start = sunday - timedelta(days=13)
        self.prev_end = sunday - timedelta(days=7)

    def last(self, d: str | None) -> bool:
        return bool(d) and self.start.isoformat() <= d <= self.date.isoformat()

    def prev(self, d: str | None) -> bool:
        return bool(d) and self.prev_start.isoformat() <= d <= self.prev_end.isoformat()

    def slate(self, d: str | None) -> bool:
        return bool(d) and self.slate_start.isoformat() <= d <= self.slate_end.isoformat()


# ---------- sources ----------

def _layout_paths(root: Path) -> tuple[Path, Path, Path, Path, tuple[Path, ...]]:
    from tools.shared.workspace_layout import is_split_mode, resolve_layout

    if is_split_mode(root):
        layout = resolve_layout(root)
        return (
            layout.calendar_dir,
            layout.ledgers_dir,
            layout.releases_path.parent / "history.jsonl",
            layout.state_dir / "decision-log/entries",
            (layout.projects_dir, layout.archive_dir),
        )
    _, _, led_rel, _, hist_rel = _area_rels(root)
    return (
        _calendar_dir(root),
        root / led_rel,
        root.joinpath(*hist_rel),
        root / ".state/decision-log/entries",
        (root / "workspace/1-Projects", root / "workspace/5-Archive"),
    )


def calendar_items(root: Path) -> list[dict]:
    cal_dir = _layout_paths(root)[0]
    try:
        return json.loads((cal_dir / "catalog.json").read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError):
        return []


def queue_state(root: Path) -> dict:
    """The post queue folded per post (same fold as tools.posting.post_queue.state)."""
    cal_dir = _layout_paths(root)[0]
    items: dict = {}
    for e in _read_jsonl(cal_dir / "post-queue.jsonl"):
        if "id" not in e:
            continue
        i = items.setdefault(e["id"], {"id": e["id"]})
        if e.get("event") == "queued":
            i.update(spec=e.get("spec") or {}, at=e.get("at"), status="queued", queued_at=e.get("logged_at"))
        else:
            i.update(status=e.get("event"), last=e, last_at=e.get("logged_at"))
    return items


def _clean_title(t: str) -> str:
    """Drop a long bracketed working note from a calendar title ("Part 4 (Sid's pick 2026-11-13, ...)")."""
    t = re.sub(r"\s*\((?=[^)]*(?:Sid|20\d\d-))[^)]*\)\s*$", "", t.strip())
    return t.strip()


def titles_by_video(items: list[dict]) -> dict:
    """The most used real title per video, the fuller one on a tie (a title that is just the project id doesn't count)."""
    seen: dict = defaultdict(Counter)
    for i in items:
        v, t = i.get("video"), i.get("title")
        if v and t and t != v:
            seen[v][_clean_title(t)] += 1
    return {v: sorted(c.items(), key=lambda x: (-x[1], -len(x[0])))[0][0] for v, c in seen.items()}


def _plain_error(err: str, platform: str | None) -> str:
    e = err.lower()
    if "quota" in e or "429" in e:
        return "the platform's daily upload limit was hit"
    if "401" in e or "authenticat" in e:
        return f"the {_platform(platform)} sign-in has expired"
    if "main connection is" in e:
        return "the wrong YouTube channel is connected"
    if "mb" in e and "cap" in e:
        return "the file is too big to send"
    return (err.split(":")[0] if len(err) > 80 else err) or "failed"


def decision_entries(root: Path) -> list[dict]:
    """Mac entries (.state, not in git) and cloud entries (tracked in git), each once."""
    folders = [Path(os.environ["DECISION_LOG_DIR"]) / "entries"] if os.environ.get("DECISION_LOG_DIR") else [
        root / ".state/decision-log/entries"]
    _, _, _, log_rel, _ = _area_rels(root)
    folders.append(Path(os.environ["DECISION_LOG_TRACKED"]) if os.environ.get("DECISION_LOG_TRACKED") else root / log_rel)
    seen, out = set(), []
    for folder in folders:
        for f in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
            for e in _read_jsonl(f):
                if e.get("id") and e["id"] not in seen:
                    seen.add(e["id"])
                    out.append(e)
    return out


# ---------- sections ----------

def slate(root: Path, week: Week, items: list[dict], queue: dict, titles: dict) -> dict:
    queued = []
    for q in queue.values():
        if q.get("status") == "queued" and week.slate(_pt_day(q.get("at"))):
            spec = q.get("spec") or {}
            queued.append({"id": q["id"], "at": q["at"], "platform": spec.get("platform"), "video": spec.get("project"),
                           "title": titles.get(spec.get("project")) or _humanize_vid(spec.get("project"))})
    queued.sort(key=lambda x: x["at"] or "")
    norm = lambda p: "youtube" if (p or "").startswith("youtube") else p  # noqa: E731
    in_queue = {(x["video"], norm(x["platform"]), _pt_day(x["at"])) for x in queued}
    needs, planned, set_ = [], [], []
    for i in items:
        if i.get("status") == "posted" or not week.slate(i.get("date")):
            continue
        if (i.get("video"), norm(i.get("platform")), i.get("date")) in in_queue:
            continue
        row = {"id": i["id"], "date": i["date"], "time": i.get("time"), "platform": i.get("platform"),
               "format": i.get("format"), "video": i.get("video"), "status": i.get("status"),
               "title": titles.get(i.get("video")) or _clean_title(i.get("title") or "") or _humanize_vid(i.get("video"))}
        st = i.get("status")
        (needs if st in NEEDS_YOU else set_ if st in SET else planned).append(row)
    for rows in (needs, planned, set_):
        rows.sort(key=lambda r: (r["date"], r["time"] or "", r["platform"] or ""))
    return {"from": week.slate_start.isoformat(), "to": week.slate_end.isoformat(),
            "queued": queued, "scheduled": set_, "needs_you": needs, "planned": planned}


def checkpoints(root: Path, week: Week, titles: dict) -> list[dict]:
    latest: dict = {}
    project_roots = _layout_paths(root)[4]
    for f in [f for b in project_roots for f in b.glob("*/publish/performance/*.json")]:
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not week.last(_pt_day(c.get("measured_at"))):
            continue
        key = c.get("release_id") or f.stem
        if key not in latest or (c.get("measured_at") or "") > (latest[key].get("measured_at") or ""):
            latest[key] = c
    rows = []
    for c in latest.values():
        m = c.get("metrics") or {}
        rows.append({"release_id": c.get("release_id"), "video": c.get("vid"), "platform": c.get("platform"),
                     "window": c.get("checkpoint"), "url": c.get("url"), "metrics": m, "missing": c.get("missing") or [],
                     "title": titles.get(c.get("vid")) or _humanize_vid(c.get("vid"))})
    rows.sort(key=lambda r: (-(r["metrics"].get("views") or -1), r["title"], r["platform"] or ""))
    return rows


def hook_tests(root: Path, week: Week) -> list[dict]:
    tests: dict = {}
    for e in _read_jsonl(_layout_paths(root)[0] / "hook-tests.jsonl"):
        if "test" not in e:
            continue
        if e.get("event") == "opened":
            tests[e["test"]] = {"test": e["test"], "video": e.get("vid"), "decision": None}
        elif e.get("event") == "decided" and e["test"] in tests:
            tests[e["test"]]["decision"] = e
    out = []
    for t in tests.values():
        d = t["decision"]
        if d and week.last(_pt_day(d.get("logged_at"))):
            out.append({"test": t["test"], "video": t["video"], "winner": d.get("winner"), "too_close": d.get("too_close"),
                        "lesson": d.get("lesson") or d.get("reason")})
    return out


def trial_cards_open(root: Path) -> list[dict]:
    cards: dict = {}
    for e in _read_jsonl(_layout_paths(root)[0] / "trial-cards.jsonl"):
        if e.get("event") == "card":
            cards[e["card"]] = dict(e, status="open")
        elif e.get("card") in cards:
            cards[e["card"]]["status"] = e.get("event")
    return [{"card": c["card"], "kind": c.get("kind"), "video": c.get("vid") or c.get("video")}
            for c in cards.values() if c["status"] == "open"]


def results(root: Path, week: Week, items: list[dict], queue: dict, titles: dict) -> dict:
    posted = [i for i in items if i.get("status") == "posted" and week.last(i.get("date"))]
    failed, stuck = [], []
    sent_later = defaultdict(str)
    for q in queue.values():
        spec = q.get("spec") or {}
        if q.get("status") == "sent":
            k = (spec.get("project"), spec.get("platform"))
            sent_later[k] = max(sent_later[k], q.get("last_at") or "")
    for q in queue.values():
        spec = q.get("spec") or {}
        row = {"id": q["id"], "platform": spec.get("platform"), "video": spec.get("project"),
               "title": titles.get(spec.get("project")) or _humanize_vid(spec.get("project"))}
        if q.get("status") == "failed" and week.last(_pt_day(q.get("last_at"))):
            if sent_later[(spec.get("project"), spec.get("platform"))] > (q.get("last_at") or ""):
                continue   # it went out on a later try
            err = ((q.get("last") or {}).get("result") or {}).get("error") or ""
            failed.append({**row, "error": err[:300], "reason": _plain_error(err, spec.get("platform"))})
        elif q.get("status") == "sending":
            stuck.append(row)
    return {"posted": len(posted), "posted_by_platform": dict(Counter(_platform(i.get("platform")) for i in posted)),
            "videos_posted": sorted({i["video"] for i in posted if i.get("video")}),
            "checkpoints": checkpoints(root, week, titles), "hook_tests": hook_tests(root, week),
            "trial_cards_open": trial_cards_open(root), "failed_posts": failed, "stuck_posts": stuck}


def spend(root: Path, week: Week, titles: dict) -> dict:
    folder = Path(os.environ["CONTENT_GATE_DIR"]) if os.environ.get("CONTENT_GATE_DIR") else _layout_paths(root)[1]
    rows = [r for r in _read_jsonl(folder / "spend.jsonl") if week.last(_pt_day(r.get("at")))]
    per_video: dict = defaultdict(lambda: {"cost_usd": 0.0, "units": defaultdict(float), "unit": {}})
    runs = set()
    for r in rows:
        v = per_video[r.get("video") or "(no video)"]
        v["cost_usd"] += float(r.get("cost_usd") or 0)
        v["units"][_bucket(r.get("provider")) or "?"] += float(r.get("units") or 0)
        v["unit"][_bucket(r.get("provider")) or "?"] = r.get("unit")
        if r.get("run"):
            runs.add(r["run"])
    videos = []
    for vid, v in per_video.items():
        videos.append({"video": vid, "title": titles.get(vid) or _humanize_vid(vid) if vid != "(no video)" else "not tied to a video",
                       "cost_usd": round(v["cost_usd"], 2),
                       "units": {p: {"units": round(u, 2), "unit": v["unit"].get(p)} for p, u in v["units"].items()}})
    videos.sort(key=lambda x: -x["cost_usd"])
    return {"rows": len(rows), "total_usd": round(sum(float(r.get("cost_usd") or 0) for r in rows), 2),
            "runs": len(runs), "per_video": videos,
            "note": "dollars count dollar providers only; HeyGen credits and ElevenLabs characters are in units"}


def treg_week(data_root: Path | None) -> dict | None:
    """treg's spend for the 7 days by caller family (tools.analytics.treg_spend), or None when it can't be read."""
    if data_root is not None and not os.environ.get("TREG_SPEND_FIXTURE"):
        return None
    try:
        from tools.analytics import treg_spend
        r = treg_spend.report(7)
    except Exception:
        return None
    return {"total_usd": round(r["total_usd"], 2), "unattributed_usd": round(r["unattributed_usd"], 2),
            "unattributed_share": r["unattributed_share"], "flag": r["flag"], "balance_usd": r["balance"].get("usd"),
            "auto_topup": r["balance"].get("auto_topup"),
            "families": [{"family": f["family"], "usd": round(f["usd"], 2)} for f in r["families"]]}


def _proposal_rows(path: Path) -> list[dict] | None:
    if not path.is_file():
        return None
    if path.suffix == ".jsonl":
        return _read_jsonl(path)
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return d if isinstance(d, list) else (d.get("proposals") or d.get("items") or [])


def _night_files(folder: Path, week: Week) -> list[tuple[str, dict]]:
    out = []
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        if not week.last(f.stem):
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict):
            out.append((d.get("night") or f.stem, d))
    return sorted(out, key=lambda x: x[0])


def _from_nights(nights: list[tuple[str, dict]]) -> tuple[list[dict], str | None]:
    """#49's night files (schema 1): the week's proposals, each id once with its latest status."""
    latest: dict = {}
    reverted_why: dict = {}
    mode = None
    for _night, d in nights:
        mode = d.get("mode") or mode
        for p in d.get("proposals") or []:
            if isinstance(p, dict) and p.get("id"):
                latest[p["id"]] = p
        for r in d.get("reverted") or []:
            if isinstance(r, dict) and r.get("id"):
                reverted_why[r["id"]] = r.get("why")
    rows = []
    for p in latest.values():
        status = str(p.get("status") or "proposed").lower()
        if status in ("skipped", "dropped"):
            continue
        rows.append({"id": p["id"], "what": str(p.get("title") or (p.get("change") or {}).get("summary") or "")[:300],
                     "why": str(reverted_why.get(p["id"]) or p.get("why") or "")[:300], "area": p.get("area"),
                     "kind": p.get("kind"), "apply_class": p.get("apply_class"), "status": status,
                     "label": (p.get("test") or {}).get("label"), "commit": p.get("commit"),
                     "undo": (p.get("undo") or {}).get("how") if (p.get("undo") or {}).get("kind") not in (None, "none") else None})
    return rows, mode


def _from_file(path: Path, week: Week) -> list[dict] | None:
    """A single proposals file (--proposals / IMPROVER_PROPOSALS): JSON lines, a list or {"proposals": [...]}."""
    raw = _proposal_rows(path)
    if raw is None:
        return None
    rows = []
    for r in raw:
        if not isinstance(r, dict):
            continue
        when = _pt_day(next((r[k] for k in ("at", "proposed_at", "created", "logged_at", "date", "first_seen") if r.get(k)), None))
        if when and not week.last(when):
            continue
        text = next((str(r[k]) for k in ("title", "summary", "what", "words", "proposal") if r.get(k)), None)
        if not text and isinstance(r.get("change"), str):
            text = r["change"]
        if not text:
            continue
        status = str(r.get("status") or r.get("action") or "proposed").lower()
        if status in ("skipped", "dropped"):
            continue
        rows.append({"id": r.get("id"), "what": text[:300], "why": str(r.get("why") or "")[:300], "area": r.get("area"),
                     "kind": r.get("kind"), "apply_class": r.get("apply_class"), "status": status,
                     "label": (r.get("test") or {}).get("label") if isinstance(r.get("test"), dict) else None,
                     "commit": r.get("commit"), "undo": None})
    return rows


def improver(root: Path, week: Week, entries: list[dict], proposals_path: Path | None) -> dict:
    """The nightly improver's week (#49): its night files under improver/proposals/<night>.json (schema 1), merged
    the way `tools.workspace.improver.run week` merges them; or one file given with --proposals / IMPROVER_PROPOSALS.
    With neither, the summary says plainly that the improver isn't running yet."""
    override = proposals_path or (Path(os.environ["IMPROVER_PROPOSALS"]) if os.environ.get("IMPROVER_PROPOSALS") else None)
    mode, nights = None, []
    if override:
        rows, source = _from_file(override, week), str(override)
    else:
        _, prop_rel, _, _, _ = _area_rels(root)
        folder = root / prop_rel
        nights = _night_files(folder, week)
        rows, mode = _from_nights(nights) if nights else (None, None)
        source = str(folder)
    rows = rows if rows is not None else None
    proposed = [r for r in rows or [] if r["status"] in ("proposed", "drafted")]
    applied = [r for r in rows or [] if r["status"] == "applied"]
    reverted = [r for r in rows or [] if "revert" in r["status"]]
    undone = {e.get("of") for e in entries if e.get("kind") == "undo"}
    decided = [{"id": e["id"], "type": e.get("decision_type"), "what": (e.get("words") or "")[:300],
                "undone": e["id"] in undone, "undo": f"python3 -m tools.workspace.decisions.log undo {e['id']}"}
               for e in entries if e.get("kind") == "decided" and week.last(_pt_day(e.get("at")))]
    return {"source": source, "has_file": rows is not None, "nights": len(nights), "mode": mode,
            "yours_to_decide": [r for r in proposed if r.get("apply_class") != "self_apply"],
            "could_self_apply": [r for r in proposed if r.get("apply_class") == "self_apply"],
            "proposed": proposed, "applied": applied, "reverted": reverted, "decided_by_agent": decided}


def questions(week: Week, entries: list[dict], videos_posted: list[str]) -> dict:
    asks = [e for e in entries if e.get("kind") == "ask" and week.last(_pt_day(e.get("at")))]
    prev = [e for e in entries if e.get("kind") == "ask" and week.prev(_pt_day(e.get("at")))]
    mine = [e for e in entries if e.get("counts_as_sid") and week.last(_pt_day(e.get("at")))]
    corrections = [e for e in mine if e.get("kind") == "correction" or (e.get("kind") == "answer" and e.get("correction"))]
    hosts = Counter(e.get("host") for e in entries if week.last(_pt_day(e.get("at"))))
    days_logged = sorted({_pt_day(e.get("at")) for e in entries if week.last(_pt_day(e.get("at")))})
    n_videos = len(videos_posted)
    return {"asked": len(asks), "last_week": len(prev) if any(week.prev(_pt_day(e.get("at"))) for e in entries) else None,
            "by_topic": [{"type": t, "count": c} for t, c in Counter(e.get("decision_type") or "other" for e in asks).most_common()],
            "videos_posted": n_videos, "per_video": round(len(asks) / n_videos, 1) if n_videos else None,
            "target_per_video": TARGET_PER_VIDEO,
            "status_pings": sum(1 for e in mine if e.get("kind") == "status_ping"),
            "corrections": len(corrections), "corrections_words": [(e.get("words") or "")[:160] for e in corrections],
            "days_logged": len(days_logged), "first_day_logged": days_logged[0] if days_logged else None,
            "mac_entries_missing": hosts.get("mac", 0) == 0 and hosts.get("cloud", 0) > 0}


def _median(xs: list) -> float | None:
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return float(xs[m]) if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def series_videos(root: Path, series: str = SERIES_ID) -> dict:
    """{project id: working title} for every project whose content-manifest.yaml says `series: id: <series>`."""
    out = {}
    pat = re.compile(r"^series:[ \t]*\n(?:[ \t]+.*\n)*?[ \t]+id:[ \t]*[\"']?" + re.escape(series) + r"[\"']?[ \t]*$", re.M)
    for folder in ("workspace/1-Projects", "workspace/5-Archive"):
        for m in sorted((root / folder).glob("*/content-manifest.yaml")):
            try:
                text = m.read_text(encoding="utf-8")
            except OSError:
                continue
            if pat.search(text):
                title = re.search(r"^working_title:[ \t]*[\"']?(.*?)[\"']?[ \t]*$", text, re.M)
                out[m.parent.name] = title.group(1) if title else None
    return out


def release_rows(root: Path) -> dict:
    """The releases registry folded from its append-only history (rows by release id, latest status)."""
    rows: dict = {}
    for e in _read_jsonl(_layout_paths(root)[2]):
        rid = e.get("release_id")
        if not rid:
            continue
        if isinstance(e.get("row"), dict):
            rows[rid] = {**rows.get(rid, {}), **e["row"]}
        elif e.get("event") == "status" and rid in rows:
            rows[rid]["status"] = e.get("status")
    return rows


def latest_checkpoints(root: Path) -> list[dict]:
    """Every release's checkpoints, the latest measurement per (release, window)."""
    latest: dict = {}
    for f in [f for b in ("1-Projects", "5-Archive") for f in (root / "workspace" / b).glob("*/publish/performance/*.json")]:
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        key = (c.get("release_id") or f.stem, c.get("checkpoint"))
        if key not in latest or (c.get("measured_at") or "") > (latest[key].get("measured_at") or ""):
            latest[key] = c
    return list(latest.values())


def series_dm(slugs: set, data_root: Path | None) -> dict:
    """DM sends and button taps per series video from the Worker's own report; never zero when it can't be read."""
    fixture = os.environ.get("SERIES_DM_FIXTURE")
    if fixture:
        try:
            d = json.loads(Path(fixture).read_text(encoding="utf-8"))
            status, offers = d.get("status") or {}, d.get("offers") or []
        except (OSError, ValueError) as exc:
            return {"read": False, "why": f"the saved Worker report couldn't be read ({exc})"}
    elif data_root is not None:
        return {"read": False, "why": "not read in a test run"}
    else:
        try:
            from tools.posting.shared import dm_health
            status, offers = dm_health.fetch()
        except Exception as exc:  # noqa: BLE001 - no token in the cloud, Worker down: said, never guessed
            return {"read": False, "why": f"the comment-to-DM Worker couldn't be read: {str(exc)[:120]}"}
    sends, taps = status.get("recent_sends") or [], status.get("recent_taps") or []
    per = {}
    for o in offers:
        if o.get("slug") not in slugs:
            continue
        legs = o.get("legs") or {}
        rules = {r.get("id") for r in legs.get("instagram") or []}
        other = [leg.get("platform") for leg in legs.get("x_youtube") or []]
        per[o["slug"]] = {"offer": o.get("id"), "status": o.get("status"), "keywords": o.get("keywords") or [],
                          "instagram_posts": len(rules), "other_legs": sorted(set(filter(None, other))),
                          "instagram_sends": sum(1 for s in sends if s.get("rule_id") in rules and s.get("dm_status") == "sent"),
                          "instagram_taps": sum(1 for x in taps if x.get("rule_id") in rules)}
    return {"read": True, "per_video": per, "sends_window_full": len(sends) >= WORKER_RECENT,
            "taps_window_full": len(taps) >= WORKER_RECENT}


def _comments(c: dict):
    n = (c.get("metrics") or {}).get("comments")
    return n if isinstance(n, (int, float)) else None


def series_review(root: Path, week: Week, data_root: Path | None, series: str = SERIES_ID) -> dict:
    """#77: the repo series since its first post: videos out, comments per video against Sid's other Shorts, DM sends
    and taps, spend per video against the caps, and whether the 14-day (28-video) review is due."""
    vids = series_videos(root, series)
    releases = [r for r in release_rows(root).values() if r.get("vid") in vids and r.get("status") in ("live", "deleted")]
    out_vids = sorted({r["vid"] for r in releases})
    first = min((_pt_day(r.get("posted_at")) for r in releases if r.get("posted_at")), default=None)
    days = (week.date - date.fromisoformat(first)).days + 1 if first else 0
    this_week = sorted({r["vid"] for r in releases if week.last(_pt_day(r.get("posted_at")))})
    # comments: each release's newest checkpoint makes the video's total; same-window medians for the comparison
    cps = [c for c in latest_checkpoints(root) if _comments(c) is not None]
    newest: dict = {}
    for c in cps:
        if c.get("vid") in vids:
            rid = c.get("release_id")
            if rid not in newest or (c.get("measured_at") or "") > (newest[rid].get("measured_at") or ""):
                newest[rid] = c
    comments: dict = {}
    for c in newest.values():
        v = comments.setdefault(c["vid"], {"total": 0, "by_platform": {}})
        v["total"] += _comments(c)
        v["by_platform"][c.get("platform")] = v["by_platform"].get(c.get("platform"), 0) + _comments(c)
    compare = []
    for platform, window in sorted({(c.get("platform") or "", c.get("checkpoint") or "") for c in cps if c.get("vid") in vids}):
        same = [c for c in cps if c.get("platform") == platform and c.get("checkpoint") == window]
        mine = [_comments(c) for c in same if c.get("vid") in vids]
        others = [_comments(c) for c in same if c.get("vid") not in vids and c.get("form") == "short"]
        compare.append({"platform": platform, "window": window, "series_median": _median(mine), "series_n": len(mine),
                        "others_median": _median(others), "others_n": len(others)})
    # spend since the series began, per video, against the caps
    _, _, led_rel, _, _ = _area_rels(root)
    folder = Path(os.environ["CONTENT_GATE_DIR"]) if os.environ.get("CONTENT_GATE_DIR") else root / led_rel
    per: dict = {}
    for r in _read_jsonl(folder / "spend.jsonl"):
        if r.get("video") not in vids and r.get("series") != series:
            continue
        v = per.setdefault(r.get("video") or "(series)", {"heygen_credits": 0.0, "images_usd": 0.0, "voice_characters": 0.0, "usd": 0.0})
        prov = _bucket(r.get("provider"))
        if prov == "twin" and r.get("unit") == "credits":
            v["heygen_credits"] += float(r.get("units") or 0)
        elif prov == "image":
            v["images_usd"] += float(r.get("cost_usd") or 0)
        elif prov == "voice":
            v["voice_characters"] += float(r.get("units") or 0)
        v["usd"] += float(r.get("cost_usd") or 0)
    spend = [{"video": vid, "title": vids.get(vid) or "not tied to one video", **{k: round(x, 2) for k, x in v.items()},
              "over": [k for k, cap in (("heygen_credits", SERIES_CAPS["heygen"]), ("images_usd", SERIES_CAPS["images"])) if v[k] > cap]}
             for vid, v in sorted(per.items())]
    due = bool(first) and (days >= SERIES_REVIEW_DAYS or len(out_vids) >= SERIES_REVIEW_VIDEOS)
    return {"series": series, "name": SERIES_NAME, "videos": [{"video": v, "title": vids[v]} for v in sorted(vids)],
            "videos_out": [{"video": v, "title": vids.get(v)} for v in out_vids], "out_this_week": this_week,
            "posts_live_by_platform": dict(Counter(r.get("platform") for r in releases if r.get("status") == "live")),
            "first_post": first, "days_since_first": days,
            "review": {"due": due, "days": SERIES_REVIEW_DAYS, "videos": SERIES_REVIEW_VIDEOS},
            "comments": [{"video": v, "title": vids.get(v), **comments[v]} for v in out_vids if v in comments],
            "no_comment_numbers": [v for v in out_vids if v not in comments],
            "compare": compare, "spend": spend, "caps": SERIES_CAPS, "dm": series_dm(set(vids), data_root)}


def build(sunday: date, data_root: Path | None = None, proposals: Path | None = None) -> dict:
    from tools.shared.workspace_layout import is_split_mode, resolve_layout

    if data_root is not None:
        root = data_root
    elif is_split_mode():
        root = resolve_layout().workspace_root
    else:
        root = main_checkout(ROOT)
    week = Week(sunday)
    items = calendar_items(root)
    queue = queue_state(root)
    titles = titles_by_video(items)
    entries = decision_entries(root)
    res = results(root, week, items, queue, titles)
    return {"schema": SCHEMA, "date": sunday.isoformat(), "week": {"from": week.start.isoformat(), "to": sunday.isoformat()},
            "generated_at": datetime.now(PT).isoformat(timespec="seconds"),
            "questions": questions(week, entries, res["videos_posted"]),
            "slate": slate(root, week, items, queue, titles), "results": res,
            "spend": {**spend(root, week, titles), "treg": treg_week(data_root)}, "improver": improver(root, week, entries, proposals),
            "series": series_review(root, week, data_root), "graph": graph_week(root, sunday, data_root)}


def graph_week(root: Path, sunday: date, data_root: Path | None) -> dict | None:
    """The content graph's week (#137): goals against 10,000 followers, what was made, new strays, what to repurpose.
    Skipped with a custom --data-root (the fixtures carry no workspace), and left out quietly if the graph can't build."""
    if data_root is not None:
        return None
    try:
        from tools.workspace import graph
        return graph.weekly(graph.build(root, today=sunday), sunday)
    except Exception as exc:  # noqa: BLE001 - the rest of the summary still goes out
        return {"error": f"{type(exc).__name__}: {exc}"}


# ---------- the readable version ----------

def _plural(n, word: str) -> str:
    return f"{_num(n)} {word}{'' if n == 1 else 's'}"


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _metric_words(m: dict) -> str:
    parts = []
    for k, word in (("views", "view"), ("likes", "like"), ("comments", "comment"), ("shares", "share"),
                    ("saved", "save"), ("saves", "save")):
        v = m.get(k)
        if isinstance(v, (int, float)) and (v or k == "views") and not (k == "saves" and "saved" in m):
            parts.append(_plural(v, word))
    return ", ".join(parts) or "no numbers yet"


def _units(u: dict) -> str:
    return ", ".join(f"{p}: {_num(v['units'])} {v.get('unit') or 'units'}" for p, v in u.items()
                     if v["units"] and (v.get("unit") or "").lower() not in ("usd", "dollars"))


def render(s: dict, limit: int = 12) -> str:
    q, sl, r, sp, im = s["questions"], s["slate"], s["results"], s["spend"], s["improver"]
    L = [f"# Your week, {_day_words(s['date'])}", ""]

    # 1. questions: the number we're bringing down
    head = f"**I asked you {q['asked']} question{'s' if q['asked'] != 1 else ''} this week**"
    if q["last_week"] is not None:
        diff, before = q["asked"] - q["last_week"], q["last_week"]
        head += (f" (down from {before} the week before)" if diff < 0 else f" (up from {before} the week before)" if diff > 0
                 else " (the same as the week before)")
    L.append(head.replace("this week**", "this week") + ".**" if "(" not in head else head + ".")
    if q["per_video"] is not None:
        L.append(f"That's about {q['per_video']:g} per video across the {q['videos_posted']} that went out; the aim is {q['target_per_video']} or fewer.")
    named = [t for t in q["by_topic"] if t["type"] != "other"][:3]
    if named:
        L.append("The most were about " + _and([f"{TOPIC_WORDS.get(t['type'], t['type'].replace('_', ' '))} ({t['count']})"
                                                for t in named]) + ".")
    extra = []
    if q["corrections"]:
        extra.append(f"you corrected me {q['corrections']} time{'s' if q['corrections'] != 1 else ''}")
    if q["status_pings"]:
        extra.append(f"you asked what was going on {q['status_pings']} time{'s' if q['status_pings'] != 1 else ''}")
    if extra:
        L.append("Also: " + " and ".join(extra) + ".")
    if q["days_logged"] and q["days_logged"] < 7:
        L.append(f"(Counting started {_day_words(q['first_day_logged'])}, so this covers {q['days_logged']} of the 7 days.)")
    if q["mac_entries_missing"]:
        L.append("(Only cloud sessions are counted here; your Mac's sessions haven't been copied over yet.)")
    L.append("")

    # 2. the slate
    L.append(f"## Next week to approve ({_day_words(sl['from'])} to {_day_words(sl['to'])})")
    if not (sl["queued"] or sl["scheduled"] or sl["needs_you"] or sl["planned"]):
        L.append("Nothing is on the calendar for next week yet.")
    if sl["queued"]:
        L.append("Already queued (goes out on its own at the time shown):")
        groups: dict = {}
        for x in sl["queued"]:
            groups.setdefault((x["at"], x["title"]), []).append(_platform(x["platform"]))
        L += [f"- {_when(at)} on {_and(ps)}: {t}" for (at, t), ps in list(groups.items())[:limit]]
    if sl["scheduled"]:
        L.append("Already set on the calendar:")
        groups = {}
        for x in sl["scheduled"]:
            groups.setdefault((x["date"], x["title"]), []).append(_platform(x["platform"]))
        rows = [f"- {_day_words(d)} on {_and(ps)}: {t}" for (d, t), ps in groups.items()]
        L += rows[:limit] + ([f"- and {len(rows) - limit} more"] if len(rows) > limit else [])
    if sl["needs_you"]:
        L.append("Needs your OK:")
        groups = {}
        for x in sl["needs_you"]:
            groups.setdefault((x["date"], x["title"], x["status"]), []).append(_platform(x["platform"]))
        rows = [f"- {_day_words(d)} on {_and(ps)}: {t} ({STATUS_WORDS.get(st, st)})" for (d, t, st), ps in groups.items()]
        L += rows[:limit]
        if len(rows) > limit:
            L.append(f"- and {len(rows) - limit} more")
    if sl["planned"]:
        by = Counter(x["status"] for x in sl["planned"])
        L.append("Planned but not made yet: " + ", ".join(f"{n} {STATUS_WORDS.get(k, k)}" for k, n in by.items()) + ".")
        shown = [x for x in sl["planned"] if x.get("video")][:limit] or sl["planned"][:limit]
        L += [f"- {_day_words(x['date'])} on {_platform(x['platform'])}: {x['title']}" for x in shown]
    L.append("")

    # 3. last week
    L.append(f"## How last week went ({_day_words(s['week']['from'])} to {_day_words(s['week']['to'])})")
    if r["posted"]:
        L.append(f"{r['posted']} post{'s' if r['posted'] != 1 else ''} went out: "
                 + ", ".join(f"{n} on {p}" for p, n in sorted(r["posted_by_platform"].items(), key=lambda x: -x[1])) + ".")
    else:
        L.append("Nothing went out.")
    if r["checkpoints"]:
        L.append("Numbers measured this week:")
        for c in r["checkpoints"][:limit]:
            L.append(f"- {c['title']} ({_platform(c['platform'])}, {WINDOW_WORDS.get(c['window'], c['window'])}): {_metric_words(c['metrics'])}")
        if len(r["checkpoints"]) > limit:
            L.append(f"- and {len(r['checkpoints']) - limit} more")
    else:
        L.append("No post numbers were measured this week.")
    for t in r["hook_tests"]:
        who = "too close to call, so the first choice went out" if t["too_close"] else f"{t['winner']} won"
        L.append(f"- Hook test on {_humanize_vid(t['video'])}: {who}." + (f" {t['lesson']}" if t.get("lesson") else ""))
    if r["trial_cards_open"]:
        L.append(f"{len(r['trial_cards_open'])} trial reel result{'s' if len(r['trial_cards_open']) != 1 else ''} waiting on you.")
    if r["failed_posts"]:
        L.append("Didn't go out (and wasn't sent again later):")
        groups = {}
        for x in r["failed_posts"]:
            groups.setdefault(x["reason"], []).append(f"{x['title']} ({_platform(x['platform'])})")
        for reason, posts in groups.items():
            L.append(f"- {reason[0].upper() + reason[1:]}: " + "; ".join(dict.fromkeys(posts)))
    if r["stuck_posts"]:
        L.append(f"{len(r['stuck_posts'])} post{'s' if len(r['stuck_posts']) != 1 else ''} stopped halfway; check the platform before re-queueing.")
    L.append("")

    # 4. spend
    L.append("## What it cost")
    if not sp["rows"]:
        L.append("Nothing paid was recorded this week.")
    else:
        L.append(f"${sp['total_usd']:.2f} in dollars across {sp['runs']} run{'s' if sp['runs'] != 1 else ''}"
                 " (voice characters and HeyGen credits are listed separately).")
        for v in sp["per_video"][:limit]:
            u = _units(v["units"])
            L.append(f"- {v['title']}: ${v['cost_usd']:.2f}" + (f" ({u})" if u else ""))
    tg = sp.get("treg")
    if tg:
        top = [f"{f['family']} ${f['usd']:.2f}" for f in tg["families"] if f["usd"] >= 0.01][:4]
        L.append(f"treg charged ${tg['total_usd']:.2f} this week" + (f" ({', '.join(top)})" if top else "")
                 + (f"; ${tg['balance_usd']:.2f} left" if tg.get("balance_usd") is not None else "") + ".")
        if tg["flag"]:
            L.append(f"{tg['unattributed_share'] * 100:.0f}% of the treg money (${tg['unattributed_usd']:.2f}) has no caller "
                     "tag, so I can't say what it was for; some path still calls treg untagged.")
    L.append("")

    # 5. the repo series (#77)
    if s.get("graph") and not s["graph"].get("error"):
        from tools.workspace import graph
        L += graph.weekly_lines(s["graph"])
    L += render_series(s["series"], limit) if s.get("series") else []

    # 6. improver
    L.append("## What the agent improved")
    if not im["has_file"] and not im["decided_by_agent"]:
        L.append("The nightly improver isn't running yet, so there's nothing to show.")
    else:
        if im["applied"]:
            L.append("Changed by itself (each can be undone):")
            L += [f"- {x['what']}" for x in im["applied"][:limit]]
        if im.get("mode") == "propose_only" and not im["applied"]:
            L.append("For now the improver only proposes; it changes nothing until you OK it.")
        if im["reverted"]:
            L.append("Undone after your corrections:")
            L += [f"- {x['what']}" + (f" ({x['why']})" if x["why"] else "") for x in im["reverted"][:limit]]
        if im["decided_by_agent"]:
            L.append(f"Decided for you without asking: {len(im['decided_by_agent'])}"
                     + (f" ({sum(1 for d in im['decided_by_agent'] if d['undone'])} undone)" if any(d["undone"] for d in im["decided_by_agent"]) else "") + ".")
            L += [f"- {d['what']}" for d in im["decided_by_agent"][:5]]
        def line(x):
            tag = " (not yet proven on the practice briefs)" if x.get("label") == "unproven" else ""
            return f"- {x['what']}{tag}" + (f". Why: {x['why']}" if x["why"] else "")
        if im["yours_to_decide"]:
            L.append("Proposed for you to decide:")
            L += [line(x) for x in im["yours_to_decide"][:limit]]
        if im["could_self_apply"]:
            L.append("Small fixes it could make by itself once you OK that:" if im.get("mode") == "propose_only"
                     else "Small fixes it plans to make by itself (each can be undone):")
            L += [line(x) for x in im["could_self_apply"][:limit]]
        if not (im["applied"] or im["reverted"] or im["proposed"] or im["decided_by_agent"]):
            L.append("No changes or proposals this week.")
    return "\n".join(L).rstrip() + "\n"


def _short_title(t: str | None) -> str:
    return (t or "an episode").split(":")[0].strip() or "an episode"


def render_series(sr: dict, limit: int = 12) -> list[str]:
    L = [f"## {sr['name']} (the repo series)"]
    out, rv = sr["videos_out"], sr["review"]
    if not out:
        making = [_short_title(v["title"]) for v in sr["videos"]]
        L.append("No episode has gone out yet" + (f"; {_plural(len(making), 'video')} in the works ({_and(making[:limit])})."
                                                   if making else ", and none is in the works."))
        L.append(f"The {rv['days']}-day review starts counting from the first post.")
    else:
        L.append(f"{_plural(len(out), 'video')} out since {_day_words(sr['first_post'])} (day {sr['days_since_first']}), "
                 f"{len(sr['out_this_week'])} this week. The plan is 2 a day: {rv['videos']} in the first {rv['days']} days.")
        if rv["due"]:
            L.append(f"**The {rv['days']}-day review is due now:** {len(out)} of {rv['videos']} videos out. The plan is to keep "
                     "going unless comments and DM taps are clearly below your other Shorts (below).")
        for c in sr["comments"][:limit]:
            if c is sr["comments"][0]:
                L.append("Comments per video (latest numbers, all platforms):")
            parts = ", ".join(f"{_platform(p)} {_num(n)}" for p, n in sorted(c["by_platform"].items()))
            L.append(f"- {_short_title(c['title'])}: {_num(c['total'])} ({parts})")
        if sr["no_comment_numbers"]:
            L.append(f"No comment numbers yet for {_plural(len(sr['no_comment_numbers']), 'video')}.")
        if sr["compare"]:
            L.append("Against your other Shorts at the same point (median comments per post):")
            for x in sr["compare"][:limit]:
                other = (f"{x['others_median']:g} across {_plural(x['others_n'], 'other Short')}" if x["others_median"] is not None
                         else "no other Shorts measured there yet")
                L.append(f"- {_platform(x['platform'])} {WINDOW_WORDS.get(x['window'], x['window'])}: "
                         f"{x['series_median']:g} on {_plural(x['series_n'], 'episode')}, against {other}")
    dm = sr["dm"]
    if not dm.get("read"):
        if out:
            L.append(f"DM sends and taps: not available this week ({dm.get('why')}).")
    elif dm["per_video"]:
        L.append("Comment to DM (Instagram sends and button taps; the tap is what sends the link):")
        for vid, d in sorted(dm["per_video"].items()):
            title = _short_title(next((v["title"] for v in sr["videos"] if v["video"] == vid), None))
            plus_s = " or more" if dm["sends_window_full"] else ""
            plus_t = " or more" if dm["taps_window_full"] else ""
            line = (f"- {title} ({', '.join(k.upper() for k in d['keywords'])}, offer {d['status']}): "
                    + (f"{d['instagram_sends']}{plus_s} sent, {d['instagram_taps']}{plus_t} tapped" if d["instagram_posts"]
                       else "no Instagram post attached yet"))
            if d["other_legs"]:
                line += f"; also on {_and([_platform(p) for p in d['other_legs']])}, which the Worker's report doesn't count yet"
            L.append(line)
        if dm["sends_window_full"] or dm["taps_window_full"]:
            L.append(f"(The Worker reports only its latest {WORKER_RECENT} sends and taps, so these are floors.)")
    elif out:
        L.append("No DM offer for these videos is on the Worker yet.")
    if sr["spend"]:
        L.append(f"Spend per video against the caps ({sr['caps']['heygen']:g} HeyGen credits, ${sr['caps']['images']:.0f} of images):")
        for v in sr["spend"][:limit]:
            voice = f", {_num(v['voice_characters'])} voice characters" if v["voice_characters"] else ""
            L.append(f"- {_short_title(v['title'])}: {v['heygen_credits']:g} credits, ${v['images_usd']:.2f} of images{voice}"
                     + (" (over the cap)" if v["over"] else ""))
    L.append("")
    return L


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="the Sunday (YYYY-MM-DD); default today, Pacific time")
    ap.add_argument("--json", action="store_true", help="print the data (what Studio reads) instead of the text")
    out_rel, prop_rel, _, _, _ = _area_rels()
    ap.add_argument("--write", action="store_true", help=f"also save <date>.md and <date>.json under {out_rel}/")
    ap.add_argument("--data-root", type=Path, help="checkout to read from (default: the main checkout)")
    ap.add_argument("--out-dir", type=Path, help=f"where --write saves (default: <this checkout>/{out_rel})")
    ap.add_argument("--proposals", type=Path, help=f"one improver proposals file instead of the night files in {prop_rel}/")
    a = ap.parse_args(argv)
    sunday = date.fromisoformat(a.date) if a.date else datetime.now(PT).date()
    s = build(sunday, a.data_root, a.proposals)
    text = render(s)
    if a.write:
        if a.out_dir is not None:
            out = a.out_dir
        else:
            from tools.shared.workspace_layout import is_split_mode

            out = (resolve_layout().workspace_root / out_rel) if is_split_mode() else (ROOT / out_rel)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{s['date']}.md").write_text(text, encoding="utf-8")
        (out / f"{s['date']}.json").write_text(json.dumps(s, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(s, indent=1, ensure_ascii=False) if a.json else text, end="" if not a.json else "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
