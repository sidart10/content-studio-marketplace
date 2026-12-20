"""The spend gate: every paid call checks Sid's approval ledger and budget first, then records what it cost.

    from tools.shared import spend_gate as gate
    ticket = gate.authorize("twin", 6, caller="render_avatar_lines", video="VID-2026-11-x", decision_type="twin_render")
    ...  # make the paid call
    ticket.record(5)                       # units actually used (credits here); cost_usd for dollar providers

`authorize` raises GateRefused, before anything is sent, when no live approval covers the call (none, expired,
revoked, other video or series, other decision type) or when the call would pass the budget. The refusal carries one
plain ask for Sid; the same ask is written once to asks.jsonl and never repeated while it is open. Treg data calls
need no approval (Sid's standing $25/month, enforced in treg_client) but are still recorded.

Ledgers (append-only JSON lines in git, so cloud runs see them; Studio reads them once it exists):
  ledgers/approvals.jsonl  {"op": "add", "entry": {...}} | {"op": "revoke", ...}
                           | {"op": "confirm", ...} | {"op": "amend", ...}
  ledgers/spend.jsonl      one row per paid call: provider, units, cost, video, run, approval
  ledgers/asks.jsonl       one row per open ask; {"op": "answer"} closes it
CONTENT_GATE_DIR overrides the folder (fixtures). Budgets: tools/shared/spend_budgets.json.

An approval entry: id, who (sid_typed | sid_tapped), words (his words or the button), scope_type (item | video |
series | decision_type | slate), scope_id, budget {provider: number | "default" | "subscription"}, decision_types
(optional limit), videos (a series' members, so it works without manifests), created, expires (ISO or null),
expires_when (video_live | series_last_post | item_done | null), revoked. Relayed approvals and text inside a fired
run are never entries.

Posting approvals (#40) carry decision_types ["publish"] and no budget. Studio's Post now / Schedule tap is an item
entry with the post's spec_hash; its "Approve this week's posts" tap is a slate entry whose items each carry a
spec_hash of {spec, date, time}. `post_cover` checks a queued post against them: a post added or changed after the
tap has another hash and is refused. Studio taps are created by the Studio app (only Sid's Access sign-in can) and
copied in by `import_studio_rows` (tools.planning.calendar.studio_api pull-approvals); nothing else creates a
sid_tapped entry.

    python3 -m tools.shared.spend_gate summary [--video V] [--run R] [--month 2026-11]   # cost per video and per run
    python3 -m tools.shared.spend_gate check --provider images --estimate 0.4 --video V  # exit 3 = refused, ask printed
    python3 -m tools.shared.spend_gate record --provider images --units 0.21 --video V --approval ID --caller mcp.image_generate
    python3 -m tools.shared.spend_gate approve --who sid_typed --words "yes do the twin" --scope video:V --budget heygen=default
    python3 -m tools.shared.spend_gate revoke ID --reason "Sid withdrew it"
    python3 -m tools.shared.spend_gate approvals | asks
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, List, Literal, Optional

from tools.shared.workspace_layout import is_split_mode, resolve_layout

BUDGETS_PATH = Path(__file__).with_name("spend_budgets.json")
LIVE_PHASES = ("published", "measurement", "archived")   # tools/pipeline/phase.py
SCOPE_RANK = {"item": 0, "slate": 1, "video": 2, "series": 3, "decision_type": 4}
EXPIRES_WHEN = ("video_live", "series_last_post", "item_done")
WHO = ("creator_typed", "creator_tapped", "sid_typed", "sid_tapped")
TAPPED_WHO = ("creator_tapped", "sid_tapped")
VIDEO_ID = re.compile(r"\b((?:VID|PROJ|COD)-\d{4}-\d{2}-[a-z0-9][a-z0-9-]*)")
REFUSED_EXIT = 3


class GateRefused(RuntimeError):
    """Nothing was sent. `ask` is the one question for Sid; `ask_id` its row in asks.jsonl."""

    def __init__(self, ask: str, ask_id: str, already_asked: bool, reason: str):
        super().__init__(ask)
        self.ask, self.ask_id, self.already_asked, self.reason = ask, ask_id, already_asked, reason


# ---------- paths, time, files ----------

def ledger_dir(override: Optional[Path] = None) -> Path:
    if override is not None:
        return Path(override)
    env = os.environ.get("CONTENT_GATE_DIR")
    if env:
        return Path(env)
    return resolve_layout().ledgers_dir


def projects_dir() -> Path:
    return resolve_layout().projects_dir


def post_queue_path() -> Path:
    env = os.environ.get("POST_QUEUE_LOG")
    if env:
        return Path(env)
    return resolve_layout().post_queue_path


def default_who(kind: Literal["typed", "tapped"]) -> str:
    if kind not in ("typed", "tapped"):
        raise ValueError(f"kind must be 'typed' or 'tapped', got {kind!r}")
    return f"creator_{kind}" if is_split_mode() else f"sid_{kind}"


def __getattr__(name: str) -> Path:
    if name == "DEFAULT_DIR":
        return resolve_layout().ledgers_dir
    if name == "PROJECTS":
        return resolve_layout().projects_dir
    if name == "POST_QUEUE_DEFAULT":
        return resolve_layout().post_queue_path
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _now(now: Optional[_dt.datetime] = None) -> _dt.datetime:
    return (now or _dt.datetime.now(_dt.timezone.utc)).astimezone(_dt.timezone.utc)


def _iso(moment: _dt.datetime) -> str:
    return moment.astimezone(_dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse(value: Optional[str]) -> Optional[_dt.datetime]:
    if not value:
        return None
    moment = _dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return moment if moment.tzinfo else moment.replace(tzinfo=_dt.timezone.utc)


def _rows(path: Path) -> List[Dict[str, Any]]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


@contextmanager
def _locked(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".lock").open("a") as handle:
        try:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
        except (ImportError, OSError):
            pass
        yield


def _append(path: Path, row: Dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")


def _month(moment: _dt.datetime) -> str:
    try:
        from zoneinfo import ZoneInfo
        from tools.shared.workspace_layout import creator_profile
        tz_name = creator_profile().get("timezone") or "UTC"
        return moment.astimezone(ZoneInfo(tz_name)).strftime("%Y-%m")
    except Exception:  # no zoneinfo data: UTC months
        return moment.astimezone(_dt.timezone.utc).strftime("%Y-%m")


def load_budgets(path: Optional[Path] = None) -> Dict[str, Any]:
    return json.loads(Path(path or BUDGETS_PATH).read_text(encoding="utf-8"))


def bucket(name: Any) -> Any:
    """A budget bucket's current name. Buckets are named by job (voice, twin, image, video ...); the names they had
    before 2026-12-17 (elevenlabs, heygen, images, video_gen) are read as the new ones wherever they appear."""
    return load_budgets().get("legacy_names", {}).get(name, name) if isinstance(name, str) else name


def _bucket_budget(budget: Any) -> Any:
    """An approval's budget with every bucket under its current name. A current name wins over its old one."""
    if not isinstance(budget, dict):
        return budget
    out = {bucket(k): v for k, v in budget.items() if bucket(k) != k}
    out.update({k: v for k, v in budget.items() if bucket(k) == k})
    return out


def run_id() -> str:
    """The run a cost belongs to: CONTENT_RUN_ID (routines set it), else the Claude Code session, else this process."""
    return (os.environ.get("CONTENT_RUN_ID") or os.environ.get("CLAUDE_CODE_SESSION_ID")
            or f"local-{_dt.date.today().isoformat()}-{os.getpid()}")


def infer_video(*hints: Any) -> Optional[str]:
    """The video id in any of the paths or strings given (…/1-Projects/VID-…/…), else CONTENT_VIDEO_ID."""
    for hint in hints:
        if hint:
            match = VIDEO_ID.search(str(hint))
            if match:
                return match.group(1)
    return os.environ.get("CONTENT_VIDEO_ID") or None


# ---------- manifests (regex, so the gate runs on plain system Python) ----------

def _manifest(video: Optional[str]) -> Optional[str]:
    if not video:
        return None
    base = globals().get("PROJECTS") or projects_dir()
    path = Path(base) / video / "content-manifest.yaml"
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def video_facts(video: Optional[str]) -> Dict[str, Optional[str]]:
    text = _manifest(video) or ""
    fmt = re.search(r'^format:\s*"?([^"\n#]+?)"?\s*(?:#.*)?$', text, re.M)
    phase = re.search(r'^phase:\s*"?([a-z_]+)', text, re.M)
    series = re.search(r'^series:\s*\n(?:[ \t]+.*\n)*?[ \t]+id:\s*"?([^"\n]+)"?', text, re.M)
    return {"format": fmt.group(1).strip() if fmt else None, "phase": phase.group(1) if phase else None,
            "series": series.group(1).strip() if series else None, "manifest": bool(text)}


def is_long_form(video: Optional[str]) -> bool:
    fmt = video_facts(video)["format"]
    return bool(fmt) and "short" not in fmt


# ---------- approvals ----------

def approvals(folder: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Every entry with its revocation folded in (newest last)."""
    entries: Dict[str, Dict[str, Any]] = {}
    for row in _rows(ledger_dir(folder) / "approvals.jsonl"):
        if row.get("op") == "add" and isinstance(row.get("entry"), dict):
            entries[row["entry"]["id"]] = dict(row["entry"])
        elif row.get("op") == "revoke" and row.get("id") in entries:
            entries[row["id"]]["revoked"] = {"at": row.get("at"), "reason": row.get("reason")}
        elif row.get("op") == "confirm" and row.get("id") in entries:   # "Still OK" on Studio's monthly card
            entries[row["id"]]["last_confirmed"] = row.get("at")
        elif row.get("op") == "amend" and row.get("id") in entries:     # e.g. an end date Sid gave a standing OK
            entries[row["id"]].update({k: v for k, v in (row.get("fields") or {}).items() if k in AMENDABLE})
            entries[row["id"]].setdefault("amended", []).append({"at": row.get("at"), "why": row.get("why")})
    for entry in entries.values():
        entry["budget"] = _bucket_budget(entry.get("budget"))
    return list(entries.values())


AMENDABLE = ("expires", "expires_when")


def spec_hash(value: Any) -> str:
    """The hash Studio gives a post (src/approvals.ts hashOf): sha256 of canonical JSON."""
    import hashlib
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def _queue_rows() -> List[Dict[str, Any]]:
    return _rows(post_queue_path())


def item_done(entry: Dict[str, Any]) -> bool:
    """A posting approval is done once a post it covered was sent."""
    ids = {r.get("id") for r in _queue_rows() if r.get("event") == "queued" and r.get("approval") == entry.get("id")}
    return any(r.get("event") == "sent" and r.get("id") in ids for r in _queue_rows()) if ids else False


def expired(entry: Dict[str, Any], now: Optional[_dt.datetime] = None) -> Optional[str]:
    """Why an entry no longer counts, or None while it is live."""
    if entry.get("revoked"):
        return f"revoked ({(entry['revoked'] or {}).get('reason') or 'no reason given'})"
    until = _parse(entry.get("expires"))
    if until and _now(now) >= until:
        return f"expired {entry['expires']}"
    when = entry.get("expires_when")
    if when == "item_done" and item_done(entry):
        return "expired: its post went out"
    if when == "video_live" and entry.get("scope_type") == "video":
        if video_facts(entry.get("scope_id"))["phase"] in LIVE_PHASES:
            return "expired: the video is live"
    if when == "series_last_post":
        members = entry.get("videos") or []
        phases = [video_facts(v)["phase"] for v in members]
        if members and all(p in LIVE_PHASES for p in phases):
            return "expired: the series' last post is live"
    return None


def _series_of(video: Optional[str], entry: Dict[str, Any]) -> Optional[str]:
    if video and video in (entry.get("videos") or []):
        return entry.get("scope_id")
    return video_facts(video)["series"]


def _covers(entry, provider, video, item, decision_type) -> Optional[str]:
    """None when the entry's scope covers this call; otherwise why not (for the ask)."""
    provider = bucket(provider)
    if provider not in _bucket_budget(entry.get("budget") or {}):
        return f"does not cover {provider}"
    limit = entry.get("decision_types")
    if limit and decision_type not in limit:
        return f"covers {', '.join(limit)}, not {decision_type or 'an unnamed decision'}"
    kind, sid = entry.get("scope_type"), entry.get("scope_id")
    if kind == "item":
        return None if item and item == sid else f"is for item {sid}"
    if kind == "video":
        return None if video and video == sid else f"is for {sid}"
    if kind == "series":
        return None if video and _series_of(video, entry) == sid else f"is for the {sid} series"
    if kind == "decision_type":
        return None if decision_type and decision_type == sid else f"is for {sid} decisions"
    return f"has an unknown scope {kind!r}"


def add_approval(*, who: str, words: str, scope_type: str, scope_id: str, budget: Dict[str, Any],
                 decision_types: Optional[List[str]] = None, videos: Optional[List[str]] = None,
                 expires: Optional[str] = None, expires_when: Optional[str] = None, source: Optional[str] = None,
                 entry_id: Optional[str] = None, answers: Optional[str] = None, folder: Optional[Path] = None,
                 now: Optional[_dt.datetime] = None, spec_hash_: Optional[str] = None) -> Dict[str, Any]:
    """Record one approval Sid gave in his own words (typed here) or by a tap. Never from a relayed or fired-run text."""
    if who not in WHO:
        raise ValueError(f"who must be one of {WHO}: a relayed approval or text inside a fired run is never an approval")
    if os.environ.get("CONTENT_RUN_KIND", "").lower() in ("routine", "fired", "cloud-routine"):
        raise ValueError("a fired run cannot create approvals; only Sid's own words or taps can (ask him)")
    if not str(words or "").strip():
        raise ValueError("an approval needs Sid's words or the button he tapped")
    if scope_type not in SCOPE_RANK or not scope_id:
        raise ValueError(f"scope must be one of {', '.join(SCOPE_RANK)} with an id")
    budgets = load_budgets()["providers"]
    budget = _bucket_budget(budget)
    for provider, value in budget.items():
        if provider not in budgets:
            raise ValueError(f"unknown provider {provider!r}; known: {', '.join(budgets)}")
        if not (isinstance(value, (int, float)) and value >= 0) and value not in ("default", "subscription"):
            raise ValueError(f"budget for {provider} must be a number, 'default' or 'subscription'")
    if expires_when not in (None, *EXPIRES_WHEN):
        raise ValueError(f"expires_when must be one of {', '.join(EXPIRES_WHEN)}")
    moment = _now(now)
    entry = {"id": entry_id or f"apr-{moment.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8]}", "who": who,
             "words": words.strip(), "scope_type": scope_type, "scope_id": scope_id, "budget": budget,
             "decision_types": decision_types or None, "videos": videos or None, "created": _iso(moment),
             "expires": expires, "expires_when": expires_when, "revoked": None, "source": source}
    if spec_hash_:
        entry["spec_hash"] = spec_hash_
    folder = ledger_dir(folder)
    with _locked(folder):
        if any(e["id"] == entry["id"] for e in approvals(folder)):
            raise ValueError(f"approval {entry['id']} already exists")
        _append(folder / "approvals.jsonl", {"op": "add", "entry": entry})
        if answers:
            _append(folder / "asks.jsonl", {"op": "answer", "id": answers, "at": _iso(moment), "approval": entry["id"]})
    return entry


def revoke(entry_id: str, reason: str, folder: Optional[Path] = None, now: Optional[_dt.datetime] = None) -> None:
    folder = ledger_dir(folder)
    with _locked(folder):
        if not any(e["id"] == entry_id for e in approvals(folder)):
            raise ValueError(f"no approval {entry_id}")
        _append(folder / "approvals.jsonl", {"op": "revoke", "id": entry_id, "at": _iso(_now(now)), "reason": reason})


def amend(entry_id: str, fields: Dict[str, Any], why: str, folder: Optional[Path] = None,
          now: Optional[_dt.datetime] = None) -> None:
    """Change an entry's end (expires / expires_when) without a new id, so spend rows that used it still point at it."""
    bad = set(fields) - set(AMENDABLE)
    if bad:
        raise ValueError(f"only {', '.join(AMENDABLE)} can be amended")
    if fields.get("expires_when") not in (None, *EXPIRES_WHEN):
        raise ValueError("bad expires_when")
    folder = ledger_dir(folder)
    with _locked(folder):
        if not any(e["id"] == entry_id for e in approvals(folder)):
            raise ValueError(f"no approval {entry_id}")
        _append(folder / "approvals.jsonl", {"op": "amend", "id": entry_id, "at": _iso(_now(now)), "fields": fields, "why": why})


def import_studio_rows(rows: Iterable[Dict[str, Any]], folder: Optional[Path] = None) -> Dict[str, List[str]]:
    """Copy the Studio app's ledger rows (GET /api/approvals) into the git ledger, each once.

    Only the Studio API's own rows come here: the app creates them for Sid's Access sign-in alone and refuses every
    service token, so this is the one way a sid_tapped entry enters the ledger. It runs inside routines (the hourly
    post queue, the nightly backup), which is why it doesn't take the fired-run refusal add_approval has; it takes
    no words or entries from the caller."""
    folder = ledger_dir(folder)
    out: Dict[str, List[str]] = {"added": [], "revoked": [], "confirmed": [], "skipped": []}
    with _locked(folder):
        seen = {r.get("studio_seq") for r in _rows(folder / "approvals.jsonl") if r.get("studio_seq") is not None}
        known = {e["id"]: e for e in approvals(folder)}
        for row in rows:
            seq, op, body = row.get("seq"), row.get("op"), row.get("body") or {}
            if seq in seen:
                continue
            if op == "add":
                ok = (isinstance(body, dict) and body.get("who") in TAPPED_WHO and body.get("source") == "studio-app"
                      and str(body.get("id", "")).startswith("apr-studio-") and body.get("scope_type") in SCOPE_RANK
                      and body["id"] == row.get("entry_id"))
                if not ok or body["id"] in known:
                    out["skipped"].append(str(row.get("entry_id")))
                    continue
                _append(folder / "approvals.jsonl", {"op": "add", "entry": body, "studio_seq": seq})
                known[body["id"]] = body
                out["added"].append(body["id"])
            elif op in ("revoke", "confirm"):
                target = row.get("entry_id")
                if target not in known:
                    out["skipped"].append(str(target))
                    continue
                rec = {"op": op, "id": target, "at": row.get("at"), "studio_seq": seq, "who": default_who("tapped")}
                if op == "revoke":
                    rec["reason"] = body.get("reason") or "withdrawn in Studio"
                _append(folder / "approvals.jsonl", rec)
                out["revoked" if op == "revoke" else "confirmed"].append(target)
            else:
                out["skipped"].append(str(row.get("entry_id")))
            seen.add(seq)
    return out


class PostRefused(ValueError):
    """No live approval covers this exact post. The message is the plain reason for Sid."""


def post_cover(piece: Optional[str], spec: Dict[str, Any], approval: Optional[str], *, slate_date: Optional[str] = None,
               slate_time: Optional[str] = None, folder: Optional[Path] = None,
               now: Optional[_dt.datetime] = None) -> Dict[str, Any]:
    """The approval entry that covers sending this post, or PostRefused.

    item:  Post now / Schedule (or a typed yes) for exactly this piece and spec (spec_hash of the spec).
    slate: the week's approval, listing this piece with the hash of {spec, date, time} it had when the creator tapped.
    A post added to the week or changed after the tap has another hash, so it needs a new tap."""
    if not approval:
        raise PostRefused("no approval named for this post")
    entry = next((e for e in approvals(folder) if e["id"] == approval), None)
    if not entry:
        raise PostRefused(f"approval {approval} isn't in the ledger")
    if entry.get("who") not in WHO:
        raise PostRefused(f"approval {approval} isn't the creator's own")
    gone = expired(entry, now)
    if gone:
        raise PostRefused(f"approval {approval} {gone}")
    if "publish" not in (entry.get("decision_types") or []):
        raise PostRefused(f"approval {approval} doesn't cover posting")
    actor = "the creator" if is_split_mode() else "Sid"
    if entry.get("scope_type") == "item":
        if entry.get("scope_id") != piece:
            raise PostRefused(f"approval {approval} is for {entry.get('scope_id')}, not {piece}")
        if entry.get("spec_hash") and entry["spec_hash"] != spec_hash(spec):
            raise PostRefused(f"the post changed after {actor} approved it; it needs a new tap")
        if not entry.get("spec_hash") and entry.get("who") in TAPPED_WHO:
            raise PostRefused(f"approval {approval} doesn't say which post it covers")
        return entry
    if entry.get("scope_type") == "slate":
        item = next((i for i in entry.get("items") or [] if i.get("piece") == piece), None)
        if not item:
            raise PostRefused(f"{piece} wasn't on the week {actor} approved ({entry.get('scope_id')}); it needs its own tap")
        if item.get("spec_hash") != spec_hash({"spec": spec, "date": slate_date, "time": slate_time}):
            raise PostRefused(f"{piece} changed after {actor} approved the week; it needs a new tap")
        return entry
    raise PostRefused(f"approval {approval} is a {entry.get('scope_type')} approval, not one for a post")


# ---------- spend ----------

def spend_rows(folder: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Every spend row, each under its bucket's current name (old rows keep their old name on disk)."""
    return [{**row, "provider": bucket(row.get("provider"))} for row in _rows(ledger_dir(folder) / "spend.jsonl")]


def _cap(entry, provider, video, budgets) -> Optional[float]:
    """The budget in the provider's units, or None for no cap (subscription). Raises ValueError if none is set."""
    value = entry["budget"][provider]
    if value == "subscription":
        return None
    if value == "default":
        base = budgets["providers"][provider].get("per_short")
        if base == "subscription":
            return None
        if base is None:
            raise ValueError(f"{provider} has no default budget")
        value = base * (budgets.get("long_form_multiplier", 3) if is_long_form(video) else 1)
    return float(value)


def _spent(rows, entry, provider, video, item) -> float:
    if entry["scope_type"] == "item":
        mine = [r for r in rows if r.get("item") == entry["scope_id"]]
    elif video:
        mine = [r for r in rows if r.get("video") == video]   # budgets are per Short, whatever approval paid
    else:
        mine = [r for r in rows if r.get("approval") == entry["id"]]
    return sum(float(r.get("units") or 0) for r in mine if r.get("provider") == provider)


class Ticket:
    """A passed check. record() writes what the call actually used."""

    def __init__(self, provider, unit, video, item, decision_type, caller, approval, run, estimate, cap, spent, folder):
        self.provider, self.unit, self.video, self.item = provider, unit, video, item
        self.decision_type, self.caller, self.approval, self.run = decision_type, caller, approval, run
        self.estimate, self.cap, self.spent_before, self.folder = estimate, cap, spent, folder
        self.recorded = 0.0

    def as_dict(self) -> Dict[str, Any]:
        return {"allowed": True, "provider": self.provider, "unit": self.unit, "video": self.video, "item": self.item,
                "decision_type": self.decision_type, "approval": self.approval, "run": self.run,
                "estimate": self.estimate, "budget": self.cap, "spent_before": self.spent_before}

    def record(self, units: float, cost_usd: Optional[float] = None, *, estimated: bool = False, kind: str = "spend",
               now: Optional[_dt.datetime] = None, **detail: Any) -> Dict[str, Any]:
        self.recorded += float(units or 0)
        return record(self.provider, units, cost_usd=cost_usd, caller=self.caller, video=self.video, item=self.item,
                      decision_type=self.decision_type, approval=self.approval, run=self.run, estimated=estimated,
                      kind=kind, folder=self.folder, now=now, **detail)


def record(provider: str, units: float, *, caller: str, cost_usd: Optional[float] = None, video: Optional[str] = None,
           item: Optional[str] = None, decision_type: Optional[str] = None, approval: Optional[str] = None,
           run: Optional[str] = None, estimated: bool = False, kind: str = "spend", folder: Optional[Path] = None,
           now: Optional[_dt.datetime] = None, **detail: Any) -> Dict[str, Any]:
    """Append one spend row. Dollar providers' units are dollars, so cost_usd defaults to units."""
    provider = bucket(provider)
    budgets = load_budgets()["providers"]
    unit = budgets.get(provider, {}).get("unit", "usd")
    if cost_usd is None and unit == "usd":
        cost_usd = float(units or 0)
    moment = _now(now)
    row = {"id": uuid.uuid4().hex[:12], "at": _iso(moment), "month": _month(moment),
           "provider": provider, "unit": unit, "units": round(float(units or 0), 6),
           "cost_usd": None if cost_usd is None else round(float(cost_usd), 6), "video": video,
           "series": video_facts(video)["series"] if video else None, "item": item, "decision_type": decision_type,
           "run": run or run_id(), "approval": approval, "caller": caller, "kind": kind, "estimated": estimated}
    if detail:
        row["detail"] = {k: v for k, v in detail.items() if v is not None}
    folder = ledger_dir(folder)
    with _locked(folder):
        _append(folder / "spend.jsonl", row)
    return row


def _ask(folder: Path, key: str, text: str, context: Dict[str, Any], now: Optional[_dt.datetime]) -> GateRefused:
    """One ask per open question: an identical open ask is reused, not repeated."""
    with _locked(folder):
        rows = _rows(folder / "asks.jsonl")
        answered = {r.get("id") for r in rows if r.get("op") == "answer"}
        for row in rows:
            if row.get("op") == "ask" and row.get("key") == key and row.get("id") not in answered:
                return GateRefused(row["text"], row["id"], True, context["reason"])
        ask_id = f"ask-{uuid.uuid4().hex[:8]}"
        _append(folder / "asks.jsonl", {"op": "ask", "id": ask_id, "key": key, "at": _iso(_now(now)), "text": text,
                                        **context})
        return GateRefused(text, ask_id, False, context["reason"])


def open_asks(folder: Optional[Path] = None) -> List[Dict[str, Any]]:
    rows = _rows(ledger_dir(folder) / "asks.jsonl")
    answered = {r.get("id") for r in rows if r.get("op") == "answer"}
    return [r for r in rows if r.get("op") == "ask" and r.get("id") not in answered]


def _fmt(amount: float, unit: str) -> str:
    return f"${amount:.2f}" if unit == "usd" else f"{amount:g} {unit}"


def authorize(provider: str, estimate: float, *, caller: str, video: Optional[str] = None, item: Optional[str] = None,
              decision_type: Optional[str] = None, run: Optional[str] = None, folder: Optional[Path] = None,
              now: Optional[_dt.datetime] = None) -> Ticket:
    """Check the approval ledger and budget before a paid call. Returns a Ticket or raises GateRefused."""
    provider = bucket(provider)
    budgets = load_budgets()
    if provider not in budgets["providers"]:
        raise ValueError(f"unknown provider {provider!r}")
    spec = budgets["providers"][provider]
    unit, folder, estimate = spec["unit"], ledger_dir(folder), float(estimate or 0)
    run = run or run_id()
    what = video or item or "no named video"
    if not spec.get("needs_approval"):
        return Ticket(provider, unit, video, item, decision_type, caller, "standing:" + provider, run, estimate, None, 0.0, folder)

    live, misses = [], []
    for entry in approvals(folder):
        gone = expired(entry, now)
        miss = _covers(entry, provider, video, item, decision_type)
        if gone and not miss:
            misses.append(f"{entry['id']} ({entry['scope_type']} {entry['scope_id']}) is {gone}")
        elif miss is None:
            live.append(entry)
        elif entry["scope_type"] in ("video", "series") and not gone:
            misses.append(f"{entry['id']} {miss}")
    context = {"provider": provider, "video": video, "item": item, "decision_type": decision_type, "caller": caller,
               "estimate": estimate, "unit": unit, "run": run}
    if not live:
        near = f" ({'; '.join(misses[:2])})" if misses else ""
        default = spec.get("per_short")
        budget_hint = ("within the subscription" if default == "subscription" else
                       f"up to the default {_fmt(default * (budgets.get('long_form_multiplier', 3) if is_long_form(video) else 1), unit)}"
                       if default is not None else "with a budget you name")
        text = (f"May I spend on {provider} for {what}"
                f"{' (' + decision_type + ')' if decision_type else ''}? This call is about {_fmt(estimate, unit)}, "
                f"{budget_hint}. No live approval covers it{near}.")
        key = f"approve|{provider}|{video or item or '-'}|{decision_type or '-'}"
        raise _ask(folder, key, text, {**context, "reason": "no_approval" if not misses else "expired_or_out_of_scope"}, now)

    entry = sorted(live, key=lambda e: (SCOPE_RANK[e["scope_type"]], -(_parse(e["created"]) or _now()).timestamp()))[0]
    try:
        cap = _cap(entry, provider, video, budgets)
    except ValueError:
        text = (f"Approval {entry['id']} covers {provider} for {what} but names no budget, and {provider} has no default. "
                f"What budget for {what}? This call is about {_fmt(estimate, unit)}.")
        raise _ask(folder, f"budget|{provider}|{entry['id']}", text, {**context, "reason": "no_budget", "approval": entry["id"]}, now)
    spent = _spent(spend_rows(folder), entry, provider, video, item)
    if cap is not None and spent + estimate > cap + 1e-9:
        text = (f"{provider} for {what} would pass its budget: {_fmt(spent, unit)} spent of {_fmt(cap, unit)}, "
                f"this call about {_fmt(estimate, unit)}. Raise the budget for {what} (to how much), or stop here?")
        key = f"budget|{provider}|{video or item or entry['id']}|{cap:g}"
        raise _ask(folder, key, text, {**context, "reason": "over_budget", "approval": entry["id"], "budget": cap,
                                       "spent": spent}, now)
    return Ticket(provider, unit, video, item, decision_type, caller, entry["id"], run, estimate, cap, spent, folder)


def refuse_exit(exc: GateRefused) -> None:
    """For scripts: print the one ask and stop with exit code 3 (nothing was sent)."""
    print(json.dumps({"gate": "refused", "reason": exc.reason, "ask_id": exc.ask_id, "already_asked": exc.already_asked,
                      "ask": exc.ask}), file=sys.stderr)
    sys.exit(REFUSED_EXIT)


# ---------- summary (what Studio's cost per post / per run reads) ----------

def summary(*, video: Optional[str] = None, run: Optional[str] = None, month: Optional[str] = None,
            folder: Optional[Path] = None) -> Dict[str, Any]:
    rows = [r for r in spend_rows(folder) if (not video or r.get("video") == video) and (not run or r.get("run") == run)
            and (not month or r.get("month") == month)]

    def roll(key: str) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for r in rows:
            name = r.get(key) or "(unattributed)"
            slot = out.setdefault(name, {"cost_usd": 0.0, "calls": 0, "by_provider": {}})
            prov = slot["by_provider"].setdefault(r["provider"], {"units": 0.0, "unit": r.get("unit"), "cost_usd": 0.0})
            prov["units"] = round(prov["units"] + float(r.get("units") or 0), 6)
            prov["cost_usd"] = round(prov["cost_usd"] + float(r.get("cost_usd") or 0), 6)
            slot["cost_usd"] = round(slot["cost_usd"] + float(r.get("cost_usd") or 0), 6)
            slot["calls"] += 0 if r.get("kind") == "adjustment" else 1
        return out

    return {"rows": len(rows), "total_usd": round(sum(float(r.get("cost_usd") or 0) for r in rows), 6),
            "per_video": roll("video"), "per_run": roll("run"),
            "note": "cost_usd counts dollar buckets only; twin credits and voice characters are in units"}


# ---------- CLI ----------

def _budget_args(values: Iterable[str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for value in values:
        provider, _, amount = value.partition("=")
        out[provider] = amount if amount in ("default", "subscription") else float(amount)
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="spend_gate", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("summary"); s.add_argument("--video"); s.add_argument("--run"); s.add_argument("--month")
    s.add_argument("--treg-days", type=int, help="also add treg's own ledger by caller tag for N days (tools.analytics.treg_spend)")
    c = sub.add_parser("check")
    for p in (c,):
        p.add_argument("--provider", required=True); p.add_argument("--estimate", type=float, required=True)
        p.add_argument("--video"); p.add_argument("--item"); p.add_argument("--decision-type"); p.add_argument("--caller", default="cli")
    r = sub.add_parser("record")
    r.add_argument("--provider", required=True); r.add_argument("--units", type=float, required=True)
    r.add_argument("--cost-usd", type=float); r.add_argument("--video"); r.add_argument("--item")
    r.add_argument("--decision-type"); r.add_argument("--approval"); r.add_argument("--caller", required=True)
    a = sub.add_parser("approve")
    a.add_argument("--who", required=True, choices=WHO); a.add_argument("--words", required=True)
    a.add_argument("--scope", required=True, help="item:ID | video:VID-… | series:ID | decision_type:NAME")
    a.add_argument("--budget", action="append", default=[], help="provider=number|default|subscription (repeat; none for a posting approval)")
    a.add_argument("--spec-hash", help="for a posting approval: the hash of the one post it covers (spec_hash)")
    a.add_argument("--decision-type", action="append"); a.add_argument("--videos", help="comma list (series members)")
    a.add_argument("--expires"); a.add_argument("--expires-when", choices=EXPIRES_WHEN)
    a.add_argument("--answers", help="the ask id this approval answers"); a.add_argument("--source")
    v = sub.add_parser("revoke"); v.add_argument("id"); v.add_argument("--reason", required=True)
    m = sub.add_parser("amend"); m.add_argument("id"); m.add_argument("--expires"); m.add_argument("--expires-when", choices=EXPIRES_WHEN)
    m.add_argument("--why", required=True)
    sub.add_parser("approvals"); sub.add_parser("asks")
    args = ap.parse_args(argv)

    if args.cmd == "summary":
        out = summary(video=args.video, run=args.run, month=args.month)
        if args.treg_days:
            from tools.analytics import treg_spend
            try:
                out["treg"] = treg_spend.report(args.treg_days)
            except Exception as exc:
                out["treg"] = {"error": str(exc)[:200]}
        print(json.dumps(out, indent=1))
    elif args.cmd == "check":
        try:
            ticket = authorize(args.provider, args.estimate, caller=args.caller, video=args.video, item=args.item,
                               decision_type=args.decision_type)
        except GateRefused as exc:
            refuse_exit(exc)
        print(json.dumps(ticket.as_dict()))
    elif args.cmd == "record":
        print(json.dumps(record(args.provider, args.units, cost_usd=args.cost_usd, caller=args.caller, video=args.video,
                                item=args.item, decision_type=args.decision_type, approval=args.approval)))
    elif args.cmd == "approve":
        kind, _, sid = args.scope.partition(":")
        entry = add_approval(who=args.who, words=args.words, scope_type=kind, scope_id=sid, budget=_budget_args(args.budget),
                             decision_types=args.decision_type, videos=args.videos.split(",") if args.videos else None,
                             expires=args.expires, expires_when=args.expires_when, answers=args.answers, source=args.source,
                             spec_hash_=args.spec_hash)
        print(json.dumps(entry))
    elif args.cmd == "revoke":
        revoke(args.id, args.reason)
        print(json.dumps({"revoked": args.id}))
    elif args.cmd == "amend":
        fields = {k: v for k, v in (("expires", args.expires), ("expires_when", args.expires_when)) if v is not None}
        amend(args.id, fields, args.why)
        print(json.dumps({"amended": args.id, **fields}))
    elif args.cmd == "approvals":
        print(json.dumps([{**e, "live": expired(e) is None, "why_not": expired(e)} for e in approvals()], indent=1))
    elif args.cmd == "asks":
        print(json.dumps(open_asks(), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
