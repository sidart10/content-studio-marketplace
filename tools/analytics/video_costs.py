#!/usr/bin/env python3
"""Cost and time per video: model tokens from the agents' own session transcripts, joined with the spend ledger.

    python3 -m tools.analytics.video_costs collect                  # read new transcript lines, add closed days to the ledger
    python3 -m tools.analytics.video_costs report [--published] [--video V] [--json] [--no-collect]
    python3 -m tools.analytics.video_costs totals [--by month|model|source|project]
    python3 -m tools.analytics.video_costs reconcile [--start YYYY-MM-DD --end YYYY-MM-DD] [--grok] [--workflows] [--json]
    python3 -m tools.analytics.video_costs limits                   # plan allowance used, where a tool records it

What is counted
  Model tokens   Claude Code (every ~/.claude*/projects folder of this checkout and its worktrees, subagents included),
                 Codex (~/.codex sessions started in this checkout) and Antigravity (its own CLI's sessions and the
                 ones T3 Code runs, where the session's workspace is this checkout). Each model request's input, cache-write,
                 cache-read and output tokens, priced with tools/analytics/model_prices.json. Sid pays subscriptions,
                 so the dollars are what the same tokens would cost at API list price, not a bill.
  Paid calls     ledgers/spend.jsonl (tools.shared.spend_gate): treg, images, video
                 in dollars; voice characters and twin credits in units.
  Time           Calendar days from the manifest's `created` to the first post in releases.yaml; hours the agent was
                 working (gaps between transcript events, capped) and hours Sid was at the keyboard (the gap before a
                 message he typed, when it is under 10 minutes), plus how many messages he typed.

Which video a request belongs to (an estimate, stated as one)
  A request goes to the project the session last touched: a project id or workspace/1-Projects/<id> path in a tool
  call the agent made or in a message Sid typed. A tool call naming more than three projects (a sweep) changes nothing.
  The up-to-15 requests before a session's first project go to that project; after 25 requests in a row with no
  project named, the session is back to "workspace" (agent and system work, like tickets and tools). A subagent with
  no project of its own takes its parent's at that moment.

Limits: `limits` prints how much of each plan's allowance is used, where the tool records it. Today that is Codex
only (percent of the weekly window, when it resets, credit balance); Claude Code and Antigravity write no such number
to disk.

Not counted in the ledger: Claude cloud routines (their transcripts are not on this Mac), Grok and Muse sessions,
and any transcript deleted before `collect` ran. The separate reconcile command can inspect Grok turns with --grok.
Claude Code deletes transcripts after about
30 days, so `collect` writes each finished day once to
ledgers/model-usage.jsonl (append-only; today's usage is read live from the
transcripts). Per-file parse cache: .state/usage/cache.json. VIDEO_COSTS_HOME overrides the home folder,
VIDEO_COSTS_STATE the cache folder and VIDEO_COSTS_PROJECTS the known project names (fixtures); CONTENT_GATE_DIR the
ledger folder, as for the spend gate.
"""
from __future__ import annotations

import argparse
import bisect
import datetime as dt
import json
import os
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
TZ = ZoneInfo("America/Los_Angeles")
PRICES_PATH = Path(__file__).with_name("model_prices.json")
LEDGER_NAME = "model-usage.jsonl"
PROJECT_ID = re.compile(r"\b((?:VID|PROJ|POST|COD)-\d{4}-\d{2}-[a-z0-9][a-z0-9-]*)")
PHASE_STEP = re.compile(r"- from: (\w+)\n\s+to: (\w+)\n\s+at: '([^']+)'")
TOKEN_FIELDS = ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")
SWEEP = 3            # a tool call naming more projects than this is a sweep, not work on one video
BACKFILL = 15        # requests before a session's first project that go to it
DECAY = 25           # requests with no project named before the session is workspace work again
AGENT_GAP = 600      # a gap before model output counts as agent work up to 10 minutes
TOOL_GAP = 1800      # a gap before a tool result counts up to 30 minutes (renders)
SID_GAP = 600        # a gap before a typed message counts as Sid's time only under 10 minutes
WORKSPACE = "(workspace)"


# ---------- paths ----------

def home() -> Path:
    return Path(os.environ.get("VIDEO_COSTS_HOME") or Path.home())


def state_dir() -> Path:
    from tools.shared.workspace_layout import resolve_layout

    override = os.environ.get("VIDEO_COSTS_STATE")
    if override:
        return Path(override)
    layout = resolve_layout()
    return (layout.state_dir if layout.mode == "split" else ROOT / ".state") / "usage"


def ledger_path() -> Path:
    from tools.shared.workspace_layout import resolve_layout

    override = os.environ.get("CONTENT_GATE_DIR")
    folder = Path(override) if override else resolve_layout().ledgers_dir
    return folder / LEDGER_NAME


def known_projects() -> set[str]:
    from tools.shared.workspace_layout import resolve_layout

    if os.environ.get("VIDEO_COSTS_PROJECTS"):            # fixtures
        return set(os.environ["VIDEO_COSTS_PROJECTS"].split(","))
    layout = resolve_layout()
    names = set()
    for folder in (layout.projects_dir, layout.archive_dir):
        if folder.is_dir():
            names.update(p.name for p in folder.iterdir() if p.is_dir())
    return names


def transcript_files() -> List[Tuple[str, str, Path]]:
    """(source, profile, path) for every transcript that belongs to this checkout or one of its worktrees."""
    found: List[Tuple[str, str, Path]] = []
    for profile in sorted(home().glob(".claude*")):
        projects = profile / "projects"
        if not projects.is_dir():
            continue
        for folder in sorted(projects.iterdir()):
            if folder.is_dir() and ROOT.name in folder.name:
                found.extend(("claude", profile.name.lstrip("."), p) for p in sorted(folder.rglob("*.jsonl")))
    codex = home() / ".codex"
    for sub in ("sessions", "archived_sessions"):
        if (codex / sub).is_dir():
            found.extend(("codex", "codex", p) for p in sorted((codex / sub).rglob("*.jsonl")))
    for base in antigravity_roots():
        for conversation, subagent in antigravity_sessions(base).items():
            log = base / "brain" / conversation / ".system_generated/logs/transcript_full.jsonl"
            if log.is_file():
                found.append(("antigravity-sub" if subagent else "antigravity", "antigravity", log))
    return found


def antigravity_roots() -> List[Path]:
    """Antigravity's own CLI folder, and the copy T3 Code runs it from (one per T3 provider instance)."""
    roots = [home() / ".gemini/antigravity-cli"]
    roots += sorted((home() / ".t3/userdata/providers/antigravity").glob("*/antigravity-acp"))
    return [r for r in roots if (r / "brain").is_dir()]


def antigravity_sessions(base: Path) -> Dict[str, bool]:
    """conversation id -> is it a subagent, for sessions whose workspace is this checkout (from Antigravity's index)."""
    import sqlite3
    index = base / "conversation_summaries.db"
    if not index.is_file():
        return {}
    try:
        with sqlite3.connect(f"file:{index}?mode=ro", uri=True, timeout=5) as db:
            rows = db.execute("select conversation_id, workspace_uris, parent_conversation_id from conversation_summaries").fetchall()
    except sqlite3.Error:
        return {}
    return {cid: bool(parent) for cid, uris, parent in rows if f"/{ROOT.name}" in (uris or "")}


# ---------- parsing ----------

def _ts(text: Any) -> Optional[dt.datetime]:
    if not isinstance(text, str):
        return None
    try:
        return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def _mentions(text: str, known: set[str]) -> List[str]:
    out: List[str] = []
    for raw in PROJECT_ID.findall(text):
        name = raw
        while name not in known and "-" in name:      # a trailing "-v2" or "--short" after the id
            name = name.rsplit("-", 1)[0]
        if name in known and name not in out:
            out.append(name)
    return out


def _typed(content: Any) -> str:
    """The text Sid typed in a user record; tool results and harness notes are not his."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def parse_claude(path: Path, known: set[str], *, audit: bool = False) -> Tuple[List[dict], bool]:
    """Events in file order: {ts, kind: model|tool|sid, mentions, model, usage}. Second value: a subagent file."""
    events: List[dict] = []
    seen: set[Any] = set()
    sidechain = "subagents" in path.parts
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not audit and '"type":"assistant"' not in line and '"type":"user"' not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict) or rec.get("type") not in ("assistant", "user"):
                continue
            ts = _ts(rec.get("timestamp"))
            message = rec.get("message")
            if ts is None or not isinstance(message, dict):
                continue
            sidechain = sidechain or bool(rec.get("isSidechain"))
            if rec.get("type") == "assistant":
                content = message.get("content") if isinstance(message.get("content"), list) else []
                called = " ".join(json.dumps(b.get("input")) for b in content
                                  if isinstance(b, dict) and b.get("type") == "tool_use")
                event = {"ts": ts, "kind": "model", "mentions": _mentions(called, known) if called else []}
                usage, mid = message.get("usage"), message.get("id")
                model = message.get("model") or ""
                rid = rec.get("requestId")
                if isinstance(usage, dict) and model != "<synthetic>" and (audit or mid not in seen):
                    identity = mid
                    split = usage.get("cache_creation") or {}
                    write = int(usage.get("cache_creation_input_tokens") or 0)
                    hour = int(split.get("ephemeral_1h_input_tokens") or 0)
                    event["model"] = model
                    event["usage"] = {
                        "input": int(usage.get("input_tokens") or 0), "cache_write_1h": hour,
                        "cache_write_5m": max(write - hour, 0),
                        "cache_read": int(usage.get("cache_read_input_tokens") or 0),
                        "output": int(usage.get("output_tokens") or 0)}
                    if audit:
                        # A retry can reuse the message ID. Check all token fields
                        # before suppressing subsequent blocks in this file.
                        if rid or mid:
                            event["request"] = ("request", rid) if rid else ("message", mid)
                        identity = (event.get("request", ("line", len(events))), model,
                                    tuple(event["usage"].values()))
                    if identity in seen:
                        del event["usage"]
                    seen.add(identity)
                events.append(event)
            elif rec.get("type") == "user":
                text = _typed(message.get("content")).strip()
                typed = bool(text) and not text.startswith("<") and not rec.get("isMeta") \
                    and not rec.get("isCompactSummary") and not rec.get("isSidechain") and not sidechain
                events.append({"ts": ts, "kind": "sid" if typed else "tool",
                               "mentions": _mentions(text, known) if text and not rec.get("isCompactSummary") else []})
    return events, sidechain


def parse_codex(path: Path, known: set[str], *, audit: bool = False) -> Tuple[List[dict], bool]:
    events: List[dict] = []
    model, here, last = "", False, None
    session = None
    last_at = None
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            payload = rec.get("payload") if isinstance(rec.get("payload"), dict) else {}
            kind = rec.get("type")
            if kind == "session_meta":
                session = payload.get("id")
                here = ROOT.name in str(payload.get("cwd") or "")
                if not here:
                    return [], False
                continue
            if kind == "turn_context":
                model = payload.get("model") or model
                continue
            ts = _ts(rec.get("timestamp"))
            if ts is None:
                continue
            inner = payload.get("type")
            if kind == "event_msg" and inner == "token_count":
                total = (payload.get("info") or {}).get("total_token_usage") or {}
                if audit and not total:
                    continue  # quota-only events do not reset the running counter
                if audit and last_at and ts < last_at:
                    raise ValueError("out-of-order cumulative snapshots")
                last_at = ts
                now = {k: int(total.get(k) or 0) for k in ("input_tokens", "cached_input_tokens", "output_tokens")}
                step = {k: now[k] - (last or {}).get(k, 0) for k in now}
                reset = last is not None and any(v < 0 for v in step.values())
                if reset:
                    step = now                          # the running total restarted
                last = now
                if any(step.values()):
                    cached = step["cached_input_tokens"]
                    if audit and cached > step["input_tokens"]:
                        raise ValueError("cached tokens exceed the input delta")
                    events.append({"ts": ts, "kind": "model", "mentions": [], "model": model or "codex",
                                   "counter": (session, now), "reset": reset,
                                   "usage": {"input": max(step["input_tokens"] - cached, 0), "cache_write_5m": 0,
                                             "cache_write_1h": 0, "cache_read": cached, "output": step["output_tokens"]}})
            elif kind == "event_msg" and inner == "user_message":
                text = str(payload.get("message") or "")
                events.append({"ts": ts, "kind": "sid", "mentions": _mentions(text, known)})
            elif kind == "response_item" and inner and inner.endswith("_call"):
                events.append({"ts": ts, "kind": "model", "mentions": _mentions(json.dumps(payload), known)})
            elif kind == "response_item" and inner and inner.endswith("_output"):
                events.append({"ts": ts, "kind": "tool", "mentions": []})
    return (events if here else []), False


def parse_antigravity(path: Path, known: set[str]) -> Tuple[List[dict], bool]:
    """One line per step: Sid's input, a model step with its token counts and tool calls, or a tool result."""
    events: List[dict] = []
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            ts = _ts(rec.get("created_at"))
            if ts is None:
                continue
            if rec.get("type") == "USER_INPUT":
                events.append({"ts": ts, "kind": "sid", "mentions": _mentions(str(rec.get("content") or ""), known)})
            elif "input_tokens" in rec:
                cached = int(rec.get("cache_read_tokens") or 0)
                calls = json.dumps(rec.get("tool_calls")) if rec.get("tool_calls") else ""
                events.append({"ts": ts, "kind": "model", "mentions": _mentions(calls, known) if calls else [],
                               "request": ("request", rec["request_id"]) if rec.get("request_id") else None,
                               "model": rec.get("model") or "antigravity",
                               "usage": {"input": max(int(rec.get("input_tokens") or 0) - cached, 0), "cache_write_5m": 0,
                                         "cache_write_1h": 0, "cache_read": cached,
                                         "output": int(rec.get("output_tokens") or 0)}})
            else:
                events.append({"ts": ts, "kind": "tool", "mentions": []})
    return events, False


def attribute(events: List[dict], parent: Optional[List[list]] = None) -> List[list]:
    """Set event["project"] for every event; return the session's timeline [[iso, project], ...] of changes."""
    current: Optional[str] = None
    quiet = 0
    started = False
    timeline: List[list] = []
    stamps = [t for t, _ in parent] if parent else []
    for index, event in enumerate(events):
        picked = None
        names = event["mentions"]
        if names and len(names) <= SWEEP:
            picked = current if current in names else names[0]
        if picked:
            if not started:
                requests = 0
                for earlier in reversed(events[:index]):
                    earlier["project"] = picked
                    requests += 1 if earlier.get("usage") else 0
                    if requests >= BACKFILL:
                        break
            started, quiet = True, 0
            if picked != current:
                current = picked
                timeline.append([event["ts"].isoformat(), current])
        elif event.get("usage"):
            quiet += 1
            if current and quiet >= DECAY:
                current = None
                timeline.append([event["ts"].isoformat(), None])
        project = current
        if project is None and parent and not started:
            at = bisect.bisect_right(stamps, event["ts"].isoformat()) - 1
            project = parent[at][1] if at >= 0 else None
        event["project"] = project
    return timeline


def roll(events: List[dict], subagent: bool) -> List[dict]:
    """Rows per (day, project, model) with tokens, requests, working seconds and Sid's messages."""
    rows: Dict[Tuple[str, str, str], dict] = {}

    def slot(event: dict, model: str = "") -> dict:
        day = event["ts"].astimezone(TZ).date().isoformat()
        key = (day, event.get("project") or WORKSPACE, model)
        return rows.setdefault(key, {"day": day, "project": key[1], "model": model, "requests": 0,
                                     **{f: 0 for f in TOKEN_FIELDS}, "agent_s": 0, "sid_s": 0, "sid_msgs": 0})

    previous = None
    for event in events:
        if event.get("usage"):
            row = slot(event, event["model"])
            row["requests"] += 1
            for field in TOKEN_FIELDS:
                row[field] += event["usage"][field]
        if not subagent:                               # a subagent's wall-clock is already the parent's tool wait
            gap = (event["ts"] - previous).total_seconds() if previous else 0
            if event["kind"] == "sid":
                row = slot(event)
                row["sid_msgs"] += 1
                row["sid_s"] += int(gap) if 0 < gap <= SID_GAP else 0
            elif gap > 0:
                slot(event)["agent_s"] += int(min(gap, TOOL_GAP if event["kind"] == "tool" else AGENT_GAP))
        previous = event["ts"]
    return [r for r in rows.values() if r["requests"] or r["agent_s"] or r["sid_s"] or r["sid_msgs"]]


# ---------- collect ----------

def _load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def ledger_rows() -> List[dict]:
    path = ledger_path()
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def collect(quiet: bool = False) -> dict:
    """Parse changed transcripts, append every finished (file, day) the ledger lacks, return all rows incl. today's."""
    known = known_projects()
    cache_path = state_dir() / "cache.json"
    cache = _load_json(cache_path, {})
    if cache.get("version") != 1:
        cache = {"version": 1, "files": {}}
    files = transcript_files()
    files.sort(key=lambda item: "subagents" in item[2].parts)       # parents first: subagents need their timeline
    parsed = 0
    for source, profile, path in files:
        stat = path.stat()
        key = str(path)
        entry = cache["files"].get(key)
        if entry and entry["size"] == stat.st_size and entry["mtime"] == int(stat.st_mtime):
            continue
        if source.startswith("antigravity"):
            events, subagent = parse_antigravity(path, known)[0], source == "antigravity-sub"
            source = "antigravity"
        else:
            events, subagent = (parse_codex if source == "codex" else parse_claude)(path, known)
        parent = None
        if subagent and path.parent.name == "subagents":
            session_file = path.parent.parent.with_suffix(".jsonl")
            parent = (cache["files"].get(str(session_file)) or {}).get("timeline")
        timeline = attribute(events, parent)
        if source == "antigravity":
            session = path.parents[2].name
            name = f"{profile}/{session}"
        else:
            session = path.parent.parent.name if path.parent.name == "subagents" else path.stem
            name = f"{profile}/{session}" + (f"/{path.stem}" if subagent else "")
        cache["files"][key] = {"size": stat.st_size, "mtime": int(stat.st_mtime), "timeline": timeline,
                               "rows": [{"file": name, "source": source, "profile": profile, "session": session,
                                         "subagent": subagent, **row} for row in roll(events, subagent)]}
        parsed += 1
        if not quiet and parsed % 200 == 0:
            print(f"  read {parsed} transcripts", file=sys.stderr)
    live = {key: entry for key, entry in cache["files"].items() if Path(key).exists()}
    gone = len(cache["files"]) - len(live)
    cache["files"] = live
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache), encoding="utf-8")

    today = dt.datetime.now(TZ).date().isoformat()
    kept = ledger_rows()
    have = {(row["file"], row["day"]) for row in kept}
    fresh = [row for entry in live.values() for row in entry["rows"]]
    closed = sorted((row for row in fresh if row["day"] < today and (row["file"], row["day"]) not in have),
                    key=lambda r: (r["day"], r["file"], r["project"], r["model"]))
    if closed:
        ledger_path().parent.mkdir(parents=True, exist_ok=True)
        with ledger_path().open("a", encoding="utf-8") as handle:
            for row in closed:
                handle.write(json.dumps(row, sort_keys=True) + "\n")
    open_rows = [row for row in fresh if row["day"] >= today]
    seen = limits(saved=False)
    if seen["codex"]:
        limits_path().parent.mkdir(parents=True, exist_ok=True)
        limits_path().write_text(json.dumps(seen, indent=1) + "\n", encoding="utf-8")
    return {"rows": kept + closed + open_rows, "parsed": parsed, "transcripts": len(files), "appended": len(closed),
            "dropped_from_cache": gone}


def all_rows(run_collect: bool) -> List[dict]:
    return collect(quiet=True)["rows"] if run_collect else ledger_rows()


# ---------- limits ----------

def limits_path() -> Path:
    return ledger_path().with_name("usage-limits.json")


def limits(saved: bool = True) -> dict:
    """How much of each plan's allowance is used, where the tool writes it down. Codex records it with every reply.
    With no reading on this machine (the cloud), the one `collect` last saved in the ledgers folder is returned."""
    out: Dict[str, Any] = {"claude": None, "antigravity": None, "codex": None,
                           "note": "Claude Code and Antigravity write no allowance figure to disk; only Codex does."}
    files: List[Path] = []
    for sub_folder in ("sessions", "archived_sessions"):
        folder = home() / ".codex" / sub_folder
        if folder.is_dir():
            files.extend(folder.rglob("*.jsonl"))
    for path in sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)[:60]:
        found = None
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if '"rate_limits"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                rate = (rec.get("payload") or {}).get("rate_limits")
                if isinstance(rate, dict) and rate.get("primary"):
                    found = (rec.get("timestamp"), rate)
        if found:
            at, rate = found
            primary, credits = rate.get("primary") or {}, rate.get("credits") or {}
            resets = primary.get("resets_at")
            out["codex"] = {
                "as_of": at, "plan": rate.get("plan_type"), "used_percent": primary.get("used_percent"),
                "window_days": round((primary.get("window_minutes") or 0) / 1440, 1) or None,
                "resets_at": dt.datetime.fromtimestamp(resets, TZ).isoformat() if isinstance(resets, (int, float)) else None,
                "credits_balance": round(float(credits["balance"]), 2) if credits.get("balance") not in (None, "") else None,
                "limit_reached": bool(rate.get("rate_limit_reached_type"))}
            break
    if saved and not out["codex"]:
        kept = _load_json(limits_path(), None)
        if isinstance(kept, dict) and kept.get("codex"):
            return kept
    return out


# ---------- prices ----------

def load_prices() -> dict:
    return _load_json(PRICES_PATH, {"models": {}})


def rate_for(model: str, prices: dict) -> Optional[dict]:
    table = prices.get("models") or {}
    if model in table:
        return table[model]
    best = max((name for name in table if model.startswith(name)), key=len, default=None)
    return table[best] if best else None


def token_cost(row: dict, prices: dict) -> Optional[float]:
    rate = rate_for(row["model"], prices)
    if not row["model"] or rate is None:
        return None
    return sum(row[field] * float(rate.get(field) or 0) for field in TOKEN_FIELDS) / 1_000_000


# ---------- report ----------

def manifest_facts(folder: Path) -> dict:
    path = folder / "content-manifest.yaml"
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""

    def top(key: str) -> Optional[str]:
        found = re.search(rf"^{key}:[ \t]*(.+?)[ \t]*$", text, re.M)
        if not found:
            return None
        value = found.group(1)
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1].replace('\\"', '"').replace("''", "'") if value[0] == "'" else value[1:-1].replace('\\"', '"')
        return value or None

    return {"title": top("working_title"), "format": top("format"), "created": top("created"), "phase": top("phase"),
            "steps": [(a, b, at) for a, b, at in PHASE_STEP.findall(text)]}


def first_posts() -> Dict[str, str]:
    """vid -> earliest posted_at in releases.yaml (read with a pattern, so no YAML reader is needed)."""
    from tools.shared.workspace_layout import resolve_layout

    path = resolve_layout().releases_path
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    out: Dict[str, str] = {}
    for block in re.split(r"^- release_id:", text, flags=re.M)[1:]:
        vid = re.search(r"^\s+vid: '?([^'\s]+)", block, re.M)
        posted = re.search(r"^\s+posted_at: '?([^'\s]+)", block, re.M)
        if vid and posted and vid.group(1) != "null" and (vid.group(1) not in out or posted.group(1) < out[vid.group(1)]):
            out[vid.group(1)] = posted.group(1)
    return out


def paid_by_video() -> Dict[str, dict]:
    try:
        from tools.shared import spend_gate
        return spend_gate.summary()["per_video"]
    except Exception as error:                          # the report still shows tokens and time
        print(f"video_costs: spend ledger unreadable ({error})", file=sys.stderr)
        return {}


def build_report(rows: List[dict]) -> dict:
    prices = load_prices()
    posts = first_posts()
    paid = paid_by_video()
    videos: Dict[str, dict] = {}
    unpriced: Dict[str, int] = defaultdict(int)
    for row in rows:
        video = videos.setdefault(row["project"], {
            "requests": 0, "tokens": {f: 0 for f in TOKEN_FIELDS}, "token_usd": 0.0, "agent_s": 0, "sid_s": 0,
            "sid_msgs": 0, "sessions": set(), "days": set(), "by_model": defaultdict(float)})
        video["requests"] += row["requests"]
        for field in TOKEN_FIELDS:
            video["tokens"][field] += row[field]
        cost = token_cost(row, prices)
        if cost is None and row["model"]:
            unpriced[row["model"]] += sum(row[f] for f in TOKEN_FIELDS)
        video["token_usd"] += cost or 0.0
        if row["model"]:
            video["by_model"][row["model"]] += cost or 0.0
        video["agent_s"] += row["agent_s"]
        video["sid_s"] += row["sid_s"]
        video["sid_msgs"] += row["sid_msgs"]
        video["sessions"].add(row["file"].split("/agent-")[0])
        video["days"].add(row["day"])
    covered_from = min((row["day"] for row in rows), default=None)
    out: Dict[str, dict] = {}
    for name in sorted(set(videos) | {k for k in paid if k != "(unattributed)"}):
        video = videos.get(name) or {"requests": 0, "tokens": {f: 0 for f in TOKEN_FIELDS}, "token_usd": 0.0,
                                     "agent_s": 0, "sid_s": 0, "sid_msgs": 0, "sessions": set(), "days": set(),
                                     "by_model": {}}
        spend = paid.get("(unattributed)" if name == WORKSPACE else name) or {}
        item = {"requests": video["requests"], "tokens": video["tokens"],
                "tokens_total": sum(video["tokens"].values()), "token_usd": round(video["token_usd"], 2),
                "by_model_usd": {m: round(v, 2) for m, v in sorted(video["by_model"].items(), key=lambda kv: -kv[1])},
                "paid_usd": round(float(spend.get("cost_usd") or 0), 2),
                "paid_units": {p: {"units": v["units"], "unit": v["unit"]} for p, v in (spend.get("by_provider") or {}).items()
                               if v.get("unit") != "usd"},
                "agent_hours": round(video["agent_s"] / 3600, 1), "sid_hours": round(video["sid_s"] / 3600, 1),
                "sid_messages": video["sid_msgs"], "sessions": len(video["sessions"]), "days_worked": len(video["days"])}
        item["total_usd"] = round(item["token_usd"] + item["paid_usd"], 2)
        if name != WORKSPACE:
            from tools.shared.workspace_layout import resolve_layout

            layout = resolve_layout()
            folder = next((b / name for b in (layout.projects_dir, layout.archive_dir)
                           if (b / name).is_dir()), layout.projects_dir / name)
            facts = manifest_facts(folder)
            posted = posts.get(name)
            item.update({"title": facts["title"], "format": facts["format"], "phase": facts["phase"],
                         "created": facts["created"], "first_post": posted[:10] if posted else None})
            if facts["created"] and posted:
                try:
                    item["calendar_days"] = (dt.date.fromisoformat(posted[:10]) - dt.date.fromisoformat(facts["created"][:10])).days
                except ValueError:
                    pass
            item["partial"] = bool(covered_from and facts["created"] and facts["created"][:10] < covered_from)
        out[name] = item
    finished = [v for k, v in out.items() if k != WORKSPACE and v.get("first_post")]
    whole = [v for v in finished if not v.get("partial")]

    def mid(values: Iterable[float]) -> Optional[float]:
        values = [v for v in values if v is not None]
        return round(statistics.median(values), 2) if values else None

    every = sum(v["total_usd"] for v in out.values())
    return {
        "covered_from": covered_from, "videos": out,
        "finished": {"count": len(finished), "fully_covered": len(whole),
                     "median_total_usd": mid(v["total_usd"] for v in whole),
                     "median_token_usd": mid(v["token_usd"] for v in whole),
                     "median_agent_hours": mid(v["agent_hours"] for v in whole),
                     "median_sid_hours": mid(v["sid_hours"] for v in whole),
                     "median_sid_messages": mid(v["sid_messages"] for v in whole),
                     "median_calendar_days": mid(v.get("calendar_days") for v in whole)},
        "all": {"total_usd": round(every, 2),
                "videos_usd": round(every - (out.get(WORKSPACE) or {}).get("total_usd", 0), 2),
                "workspace_usd": (out.get(WORKSPACE) or {}).get("total_usd", 0)},
        "unpriced_models": dict(unpriced),
        "notes": ["Token dollars are API list price for the same tokens; Sid pays subscriptions, so this is a measure of "
                  "use, not a bill.",
                  "Which video a request belongs to is an estimate from the project the session last touched.",
                  "Claude Code, Codex and Antigravity sessions are counted; cloud routines, Grok and Muse sessions are not.",
                  "partial = the project was created before the oldest transcript still on this Mac."]}


def _short(number: float) -> str:
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if number >= size:
            return f"{number / size:.1f}{unit}"
    return str(int(number))


def print_report(report: dict, published: bool, only: Optional[str]) -> None:
    rows = [(k, v) for k, v in report["videos"].items() if k != WORKSPACE and (not only or k == only)
            and (not published or v.get("first_post"))]
    rows.sort(key=lambda kv: -kv[1]["total_usd"])
    print(f"Transcripts cover {report['covered_from']} onward. Dollars for tokens are API list price, not a bill.\n")
    print(f"{'video':46} {'phase':10} {'tokens':>7} {'tok $':>8} {'paid $':>7} {'total $':>8} {'agent h':>7} {'Sid h':>6} {'msgs':>5} {'days':>5}")
    for name, v in rows:
        label = (v.get("title") or name)[:44] + (" *" if v.get("partial") else "")
        days = v.get("calendar_days")
        print(f"{label:46} {(v.get('phase') or '')[:10]:10} {_short(v['tokens_total']):>7} {v['token_usd']:>8.2f} "
              f"{v['paid_usd']:>7.2f} {v['total_usd']:>8.2f} {v['agent_hours']:>7.1f} {v['sid_hours']:>6.1f} "
              f"{v['sid_messages']:>5} {'' if days is None else days:>5}")
    if only:
        for name, v in rows:
            print(json.dumps({k: v[k] for k in ("tokens", "by_model_usd", "paid_units", "sessions", "days_worked",
                                                "created", "first_post")}, indent=1))
        return
    f, a = report["finished"], report["all"]
    print(f"\n* partial: created before {report['covered_from']}, so earlier work is missing.")
    print(f"\nFinished videos: {f['count']} posted, {f['fully_covered']} with all their work in the transcripts. For those, "
          f"the median is ${f['median_total_usd']} (${f['median_token_usd']} of it tokens), {f['median_agent_hours']} agent "
          f"hours, {f['median_sid_hours']} hours and {f['median_sid_messages']} messages from Sid, "
          f"{f['median_calendar_days']} calendar days from created to first post.")
    print(f"Everything counted: ${a['total_usd']} (${a['videos_usd']} on videos, ${a['workspace_usd']} on workspace "
          f"work: tools, tickets, posts and sessions that named no project).")
    if report["unpriced_models"]:
        print("No price on file, tokens counted but $0: "
              + ", ".join(f"{m} ({_short(t)})" for m, t in report["unpriced_models"].items()))


def totals(rows: List[dict], by: str) -> Dict[str, dict]:
    prices = load_prices()
    out: Dict[str, dict] = {}
    for row in rows:
        key = {"month": row["day"][:7], "model": row["model"] or "(time only)", "source": f"{row['source']}:{row['profile']}",
               "project": row["project"]}[by]
        slot = out.setdefault(key, {"requests": 0, "tokens": 0, "usd": 0.0, "agent_hours": 0.0})
        slot["requests"] += row["requests"]
        slot["tokens"] += sum(row[f] for f in TOKEN_FIELDS)
        slot["usd"] = round(slot["usd"] + (token_cost(row, prices) or 0), 2)
        slot["agent_hours"] = round(slot["agent_hours"] + row["agent_s"] / 3600, 2)
    return dict(sorted(out.items()))


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="video_costs", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("collect")
    rep = sub.add_parser("report")
    rep.add_argument("--video"); rep.add_argument("--published", action="store_true")
    rep.add_argument("--json", action="store_true"); rep.add_argument("--no-collect", action="store_true")
    tot = sub.add_parser("totals")
    tot.add_argument("--by", choices=("month", "model", "source", "project"), default="month")
    tot.add_argument("--no-collect", action="store_true")
    sub.add_parser("limits")
    audit = sub.add_parser("reconcile", help="Compare private usage receipts with the unchanged ledger (inclusive PT dates)")
    audit.add_argument("--start", type=dt.date.fromisoformat)
    audit.add_argument("--end", type=dt.date.fromisoformat)
    audit.add_argument("--json", action="store_true")
    audit.add_argument("--grok", action="store_true", help="Also read local Grok usage summaries, outside request totals")
    audit.add_argument("--workflows", action="store_true", help="Attribute counted requests to observed delegated work")
    args = ap.parse_args(argv)
    if args.cmd == "reconcile":
        from tools.analytics import usage_reconciliation
        return usage_reconciliation.run(args, ap)
    if args.cmd == "limits":
        print(json.dumps(limits(), indent=1))
        return 0
    if args.cmd == "collect":
        done = collect()
        print(json.dumps({k: v for k, v in done.items() if k != "rows"} | {"ledger": str(ledger_path())}))
        return 0
    rows = all_rows(not args.no_collect)
    if args.cmd == "totals":
        print(json.dumps(totals(rows, args.by), indent=1))
        return 0
    report = build_report(rows)
    if args.json:
        print(json.dumps(report if not args.video else report["videos"].get(args.video), indent=1))
    else:
        print_report(report, args.published, args.video)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
