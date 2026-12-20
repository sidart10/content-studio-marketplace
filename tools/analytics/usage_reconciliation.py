"""Local comparison of request receipts and the append-only model ledger.

Only normalized facts enter the private SQLite index. A source can disappear
during transcript rotation. Keep its receipts and mark it absent, never fall
back to adding a daily aggregate on top of partially recovered requests.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import datetime as dt
import hashlib
from itertools import groupby
import json
from pathlib import Path
import re
import sqlite3
import subprocess
from typing import Any

from tools.analytics import video_costs as vc

SCHEMA = 2
UTC = dt.timezone.utc


def opaque(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:32]


def open_index() -> sqlite3.Connection:
    directory = vc.state_dir() / "reconciliation"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / "receipts.sqlite"
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS sources (
            ref TEXT PRIMARY KEY, signature TEXT, host TEXT, profile TEXT, session TEXT,
            captured TEXT, timeline TEXT
        );
        CREATE TABLE IF NOT EXISTS observations (
            source TEXT, position INTEGER, identity TEXT, basis TEXT, at TEXT, day TEXT,
            model TEXT, project TEXT, tokens TEXT, reset INTEGER, first_seen TEXT,
            PRIMARY KEY (source, position)
        );
        CREATE INDEX IF NOT EXISTS by_identity ON observations(identity);
        CREATE INDEX IF NOT EXISTS by_day ON observations(day);
        CREATE TABLE IF NOT EXISTS scans (started TEXT PRIMARY KEY);
    """)
    return db


def _identity(event: dict, host: str, ref: str, position: int) -> tuple[str, str]:
    if event.get("request"):
        basis, value = event["request"]
        return opaque(host, basis, value), basis
    if "counter" in event:
        session, counts = event["counter"]
        if session:
            # Totals alone can recur after a reset. Require the same original
            # session, timestamp and snapshot before folding an archived copy.
            return opaque(host, session, event["ts"].isoformat(), counts), "snapshot"
    return opaque(host, ref, position), "source_only"


def _signature(path: Path) -> tuple[int, int]:
    stat = path.stat()
    return stat.st_size, stat.st_mtime_ns


def refresh(db: sqlite3.Connection, cutoff: str) -> dict:
    known = vc.known_projects()
    catalog = opaque(SCHEMA, sorted(known))
    files = sorted(vc.transcript_files(), key=lambda item: "subagents" in item[2].parts)
    present, issues = set(), Counter()
    for source, profile, path in files:
        host = "antigravity" if source == "antigravity-sub" else source
        ref = opaque(host, str(path))
        present.add(ref)
        parent = None
        if path.parent.name == "subagents":
            parent_ref = opaque(host, str(path.parent.parent.with_suffix(".jsonl")))
            row = db.execute("SELECT timeline FROM sources WHERE ref=?", (parent_ref,)).fetchone()
            if row:
                parent = json.loads(row[0])
        try:
            stamp = _signature(path)
            signature = opaque(catalog, stamp, parent)
            if host == "codex":
                signature = opaque(signature, "ordered-counters")
            row = db.execute("SELECT signature FROM sources WHERE ref=?", (ref,)).fetchone()
            if row and row[0] == signature:
                continue
            if host == "claude":
                events, _ = vc.parse_claude(path, known, audit=True)
            elif host == "codex":
                events, _ = vc.parse_codex(path, known, audit=True)
            else:
                events, _ = vc.parse_antigravity(path, known)
            if stamp != _signature(path):
                issues["changed_while_reading"] += 1
                continue
            if not events and not row:
                continue
            timeline = vc.attribute(events, parent)
            old = {r["identity"]: r["first_seen"] for r in db.execute(
                "SELECT identity, first_seen FROM observations WHERE source=?", (ref,))}
            observations = []
            for pos, event in enumerate(events):
                if not event.get("usage"):
                    continue
                identity, basis = _identity(event, host, ref, pos)
                ts = event["ts"]
                if ts.tzinfo is None or any(n < 0 for n in event["usage"].values()):
                    raise ValueError("invalid usage receipt")
                observations.append((ref, pos, identity, basis, ts.astimezone(UTC).isoformat(),
                                     ts.astimezone(vc.TZ).date().isoformat(), event["model"],
                                     event.get("project") or vc.WORKSPACE, json.dumps(event["usage"], sort_keys=True),
                                     int(event.get("reset", False)), old.get(identity, cutoff)))
            if old.keys() - {r[2] for r in observations}:
                # A rewritten or truncated source is not proof that a charge vanished.
                issues["source_rewritten"] += 1
                continue
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            issues["unreadable_source"] += 1
            continue
        session = (path.parents[2].name if host == "antigravity" else
                   path.parent.parent.name if path.parent.name == "subagents" else path.stem)
        db.execute("INSERT OR REPLACE INTO sources VALUES (?,?,?,?,?,?,?)",
                   (ref, signature, host, opaque(profile), opaque(session), cutoff, json.dumps(timeline)))
        db.execute("DELETE FROM observations WHERE source=?", (ref,))
        db.executemany("INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?)", observations)
    db.execute("INSERT OR IGNORE INTO scans VALUES (?)", (cutoff,))
    absent = {row[0] for row in db.execute("SELECT ref FROM sources")} - present
    return {"issues": dict(issues), "retained_sources": len(absent)}


def _observations(db, start, end):
    # Gather all copies even when the same request spans midnight. Its earliest
    # observation owns the charge, regardless of the requested report window.
    return db.execute("""
        SELECT o.*, s.host, s.profile, s.session FROM observations o
        JOIN sources s ON s.ref=o.source
        WHERE identity IN (SELECT identity FROM observations WHERE day BETWEEN ? AND ?)
        ORDER BY identity, at, source, position
    """, (start, end))


def report(db, start: str, end: str, coverage: dict, *, workflows=None) -> dict:
    """Compare three layers at the same prices. Group before rounding."""
    prices = vc.load_prices()
    groups = {key: defaultdict(Counter) for key in ("host", "day", "model", "project")}
    total = Counter()
    identities, evidence = Counter(), []
    sessions, profiles = defaultdict(set), defaultdict(set)
    scans = [r[0] for r in db.execute("SELECT started FROM scans ORDER BY started")]
    # Compare each receipt with the last cutoff *before it appeared*. Using
    # today's cutoff instead would eventually mark every receipt as late.
    previous_cutoff = dict(zip(scans[1:], scans))
    last_event = {}

    def add(row, bucket, count=1):
        usd = vc.token_cost(row, prices)
        values = Counter({bucket: count})
        values[bucket + "_usd"] = usd or 0
        if usd is None:
            values[bucket + "_unpriced"] = count
        if bucket == "counted":
            for key in vc.TOKEN_FIELDS:
                values[key] = row[key]
            if usd is None:
                values["unpriced_tokens"] = sum(row[key] for key in vc.TOKEN_FIELDS)
        total.update(values)
        for key in groups:
            groups[key][row[key]].update(values)

    for row in vc.ledger_rows():
        if start <= row["day"] <= end and row["requests"]:
            add(dict(row, host=row["source"]), "ledger", row["requests"])

    for identity, batch in groupby(_observations(db, start, end), lambda r: r["identity"]):
        copies = list(batch)
        conflict = len({(r["model"], r["tokens"]) for r in copies}) > 1
        projects = {r["project"] for r in copies}
        if conflict or len(copies) > 1:
            evidence.append({"receipt": identity, "copies": len(copies),
                             "sources": sorted({r["source"] for r in copies}),
                             "status": "conflict" if conflict else "replay"})
        for i, obs in enumerate(copies):
            if not start <= obs["day"] <= end:
                continue
            row = dict(obs)
            row.update(json.loads(obs["tokens"]))
            host = row["host"]
            last_event[host] = max(last_event.get(host, ""), row["at"])
            sessions[host].add(row["session"])
            profiles[host].add(row["profile"])
            add(row, "observed")
            if conflict:
                add(row, "quarantined")
            elif i:
                add(row, "replays")
            else:
                if len(projects) > 1:
                    add(row, "moved_out")
                    row["project"] = "(ambiguous)"
                    add(row, "moved_in")
                add(row, "counted")
                if workflows is not None:
                    workflows.record(row, copies, prices)
                first_seen = min(r["first_seen"] for r in copies)
                if row["at"] < previous_cutoff.get(first_seen, ""):
                    add(row, "late")
                identities[row["basis"]] += 1
                total["counter_resets"] += row["reset"]

    def finish(counts):
        for key in ("ledger", "observed", "counted", "replays", "quarantined"):
            counts.setdefault(key, 0)
            counts.setdefault(key + "_usd", 0.0)
            counts.setdefault(key + "_unpriced", 0)
        counts["source_delta"] = counts["observed"] - counts["ledger"]
        counts["source_delta_usd"] = counts["observed_usd"] - counts["ledger_usd"]
        return {k: round(v, 9) if k.endswith("_usd") else v for k, v in sorted(counts.items())}

    by = {key: {name: finish(group) for name, group in sorted(values.items())}
          for key, values in groups.items()}
    for name, group in by["host"].items():
        group.update(sessions=len(sessions[name]), profiles=len(profiles[name]),
                     last_observed_at=last_event.get(name))
    components = Counter()
    for model, group in by["model"].items():
        rate = vc.rate_for(model, prices)
        if rate and model and group["counted"]:
            for field in vc.TOKEN_FIELDS:
                components[field] += group[field] * float(rate.get(field) or 0) / 1_000_000
    return {"schema": SCHEMA, "start": start, "end": end, "timezone": vc.TZ.key,
            "price_version": prices.get("version"), "price_fingerprint": opaque(prices),
            "price_notes": prices.get("open"), "basis": "partial API list-price estimate",
            "outside_request_totals": ["Grok", "Muse", "Claude cloud routines"],
            "baseline_scan": scans[0] if scans else None,
            "priced_components_usd": {k: round(v, 9) for k, v in components.items()},
            "coverage": coverage, "identity_basis": dict(identities),
            "totals": finish(total), "by": by, "exceptions": evidence}


def reconcile(start: dt.date, end: dt.date, *, workflows=False) -> dict:
    attribution = None
    if workflows:
        from tools.analytics.workflow_costs import Attribution
        attribution = Attribution()
    cutoff = dt.datetime.now(UTC).isoformat()
    db = open_index()
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            coverage = refresh(db, cutoff)
            result = report(db, start.isoformat(), end.isoformat(), coverage, workflows=attribution)
            result["scan_started_at"] = cutoff
    finally:
        db.close()
    if attribution is not None:
        result["workflows"] = attribution.finish(result["totals"])
    return result


def grok_turns(start: str, end: str) -> dict:
    """Read only this checkout's local session history. Never query plan quota.

    Turns have end times but not individual request IDs. Keep their native
    counters separate until their pricing and overlap semantics are verified.
    """
    def local(*args):
        return subprocess.run(["grok", *args], cwd=vc.ROOT, check=True, timeout=10,
                              capture_output=True, text=True).stdout

    result = {"scope": "up to 100 local sessions, grouped by turn end date", "receipts": [],
              "errors": 0, "session_totals_only": 0}
    try:
        listing = local("sessions", "list", "-n", "100")
    except (OSError, subprocess.SubprocessError):
        return {**result, "errors": 1, "status": "unavailable"}
    ids = sorted(set(re.findall(r"^([0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})\b", listing, re.M)))
    result["sessions_found"] = len(ids)
    fields = ("modelCalls", "inputTokens", "outputTokens", "cachedReadTokens", "cacheCreationTokens",
              "reasoningTokens", "totalTokens", "costUsdTicks")
    for sid in ids:
        try:
            data = json.loads(local("usage", sid))
            if data["sessionId"] != sid:
                raise ValueError("session mismatch")
            turns = data.get("turns") or []
            if not turns:
                result["session_totals_only"] += 1
                continue
            numbers = set()
            batch = []
            for turn in turns:
                at = vc._ts(turn["endedAt"])
                number = turn["turnNumber"]
                if not at or not at.tzinfo or number in numbers:
                    raise ValueError("ambiguous turn")
                numbers.add(number)
                day = at.astimezone(vc.TZ).date().isoformat()
                if start <= day <= end:
                    batch.append({"session": opaque(sid), "turn": number, "day": day,
                                  "primary_model": turn.get("primaryModelId"),
                                  **{field: turn.get(field) for field in fields}})
            result["receipts"].extend(batch)
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError, KeyError):
            result["errors"] += 1
    result["status"] = "partial" if not ids or len(ids) >= 100 or result["errors"] or result["session_totals_only"] else "read"
    return result


def summary(result: dict) -> str:
    t = result["totals"]
    lines = [f"Local usage · {result['start']} through {result['end']} PT (inclusive)",
             "Partial API list prices. Excludes unpriced usage, Grok, Muse and cloud routines.",
             "                         Records   Priced subtotal    Unpriced"]
    for key, label in [("ledger", "Original ledger"), ("observed", "Indexed observations"),
                       ("replays", "Repeated copies"), ("quarantined", "Conflicting records"),
                       ("counted", "Reconciled")]:
        lines.append(f"{label:22} {t[key]:9,}   ${t[key+'_usd']:14,.2f} {t[key+'_unpriced']:11,}")
    lines.append("")
    for name, g in result["by"]["host"].items():
        priced = f"${g['counted_usd']:,.2f} priced" if g["counted"] > g["counted_unpriced"] else "no price"
        lines.append(f"{name:16} {g['counted']:8,} records, {g['counted_unpriced']:,} unpriced, "
                     f"{priced} · {g['sessions']} sessions")
    if "grok" in result:
        g = result["grok"]
        lines.append(f"Grok separately: {len(g['receipts'])} turns in range, {g['errors']} errors ({g['status']}).")
    if t.get("late"):
        lines.append(f"Missing at a prior scan cutoff: {t['late']:,} older receipts.")
    if t["source_delta"] or t["source_delta_usd"]:
        lines.append(f"Indexed minus ledger, before replay removal: {t['source_delta']:+,} records, "
                     f"${t['source_delta_usd']:+,.2f}. Check coverage and late arrivals.")
    lines.append(f"Identity evidence: {result['identity_basis']}. Source-only records may overlap.")
    lines.append(f"Scan issues: {result['coverage']['issues'] or 'none'}. "
                 f"Retained absent sources: {result['coverage']['retained_sources']}.")
    lines.append("Project assignments are estimates. Report corrections are not cash savings.")
    if "workflows" in result:
        w = result["workflows"]
        lines.append("\nRecurring delegated work · provisional API equivalents, not approved-output costs")
        for group in w["shortlist"]:
            lines.append(f"  {group['workflow']:32} ${group['usd']:9,.2f}   {group['jobs']:4} jobs")
        for group in w["excluded"]:
            subtotal = "no price" if group["records"] == group["unpriced"] else f"${group['usd']:,.2f} priced"
            lines.append(f"  Outside ranking: {group['workflow']} · {subtotal}, "
                         f"{group['unpriced']:,} unpriced records")
        lines.append("First place is unverified. Direct sessions, mixed work and missing prices can change the order.")
    return "\n".join(lines)


def run(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    today = dt.datetime.now(vc.TZ).date()
    end = args.end or today - dt.timedelta(days=today.weekday() + 1)
    start = args.start or end - dt.timedelta(days=27)
    if end < start or end >= today:
        parser.error("choose an inclusive date range of completed PT days")
    result = reconcile(start, end, workflows=args.workflows)
    if args.grok:
        result["grok"] = grok_turns(result["start"], result["end"])
    print(json.dumps(result, indent=2, sort_keys=True) if args.json else summary(result))
    return 0
