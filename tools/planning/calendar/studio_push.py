#!/usr/bin/env python3
"""Notifications to the creator's phone through Studio (content-studio-cloudflare).

Writers only ask; Studio decides when a ping goes: quiet 22:00-08:00 Pacific (except a scheduled post that failed in
the hour before it was due), at most one notification per 30 minutes with the rest grouped, and a tap opens the card.
Every ping has a stable id, and Studio stores an id once, so a retry or a second sweep never pings twice.

  W=tools/workspace/with-secrets.sh
  $W python3 -m tools.planning.calendar.studio_push send --kind broke --title "The post queue failed" \\
        [--body "treg answered 500 three times"] [--url /#calendar] [--id broke:post-queue:2026-11-23]
  $W python3 -m tools.planning.calendar.studio_push post-failed --title "Part 6 X post failed" --due-at 2026-11-24T06:00:00-08:00
  $W python3 -m tools.planning.calendar.studio_push sweep [--dry-run]   # pings for what waits on Sid (below)
  $W python3 -m tools.planning.calendar.studio_push status              # devices, held pings, last notifications

What `sweep` turns into pings (each once):
  - open trial-reel cards (trial_loop: share the winner, post the winner, pick a re-edit hook)
  - open spend asks (spend_gate asks.jsonl)
  - the 09:00 decided-for-you card (decisions.summary daily), from 09:00 Pacific, when something was decided
  - the Sunday summary (sunday_summary), from 18:00 Pacific on Sundays, once its file exists
  - a routine run that started and never finished (the run lock, older than routines.STALE_MIN): something broke

Kinds: broke, decision, cut_ready, post_failed, trial, spend_ask, daily, weekly. A new cut ready (#43) and other
writers call `send` (or `notify()` from Python) with their own id.

Exit codes: 0 sent or held by Studio's rules; 2 Studio took it but no device got it (no phone subscribed yet), or
Studio can't be reached: a cloud session then sends the same title with its PushNotification tool (the spec's
fallback), as the FALLBACK line says; 1 a bad request.

Environment: STUDIO_URL, STUDIO_ACCESS_CLIENT_ID, STUDIO_ACCESS_CLIENT_SECRET (the Access service token, from the
1Password Environment "AI Agents" through with-secrets; never printed). Studio signs pushes with its own VAPID key;
the Mac never needs it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.planning.calendar.studio_api import Client, StudioError
from tools.shared.workspace_layout import creator_profile


def _creator_tz() -> ZoneInfo:
    return ZoneInfo(creator_profile()["timezone"])


def __getattr__(name: str):
    if name == "PT":
        return _creator_tz()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
KINDS = ("broke", "decision", "cut_ready", "post_failed", "trial", "spend_ask", "daily", "weekly", "test")
# Where a tap lands when the writer names no card. The sweep's trial, daily and weekly pings open their own Inbox
# card (/#/inbox?card=<id>, written by studio_feed); the old tab hashes still map in the app.
DEFAULT_URL = {"post_failed": "/#calendar", "cut_ready": "/#production", "trial": "/#published", "weekly": "/#calendar"}
TRIAL_TITLES = {
    "share-trial": "Share the winning trial reel to followers",
    "post-winner": "Trial winner ready for the other platforms",
    "reedit-hook-pick": "Pick a hook for the re-edit",
}
DAILY_HOUR = 9
WEEKLY_HOUR = 18


def stable_id(kind: str, *parts: str) -> str:
    """kind:<12 hex> from the parts, so the same event always has the same id."""
    h = hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:12]
    return f"{kind}:{h}"


def ping(kind: str, title: str, *, id: str | None = None, body: str | None = None, url: str | None = None,
         due_at: str | None = None) -> dict:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    title = " ".join(title.split())[:120]
    if not title:
        raise ValueError("a ping needs a title")
    if kind == "post_failed" and not due_at:
        raise ValueError("a failed post says when it was due (--due-at)")
    if due_at:
        due_at = datetime.fromisoformat(due_at).isoformat()
    p = {"id": id or stable_id(kind, title, datetime.now(_creator_tz()).strftime("%Y-%m-%d")), "kind": kind, "title": title}
    if body:
        p["body"] = body.strip()[:2000]
    url = url or DEFAULT_URL.get(kind)
    if url:
        p["url"] = url
    if due_at:
        p["due_at"] = due_at
    return p


def fallback_line(p: dict, why: str) -> str:
    return f"FALLBACK ({why}): send Sid this with the PushNotification tool: {p['title']}"


def send(p: dict, client: Client | None = None) -> tuple[int, dict]:
    """Asks Studio for one ping. Returns (exit code, result)."""
    client = client or Client(timeout=30)
    try:
        res = client.call("POST", "/api/push/send", p, ok=(200,))
    except StudioError as e:
        msg = str(e)
        if ": 400 " in msg or ": 403 " in msg:
            return 1, {"ok": False, "id": p["id"], "error": msg}
        return 2, {"ok": False, "id": p["id"], "error": msg, "fallback": fallback_line(p, "Studio unreachable")}
    if res.get("duplicate"):
        return 0, res   # already asked for (and, if nothing took it then, already fallen back)
    if res.get("status") == "no_device" or (res.get("status") == "sent" and not res.get("delivered")):
        return 2, {**res, "fallback": fallback_line(p, "no phone subscribed")}
    return 0, res


def notify(kind: str, title: str, **kw) -> dict:
    """For other tools: ask for a ping, never raise. Returns Studio's answer (or the fallback)."""
    try:
        return send(ping(kind, title, **kw))[1]
    except Exception as e:  # noqa: BLE001 - a ping must never break the job that asked for it
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


# ---------- sweep: what waits on Sid, from the agent's own records ----------

def _jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            if line.strip():
                out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def _vid_words(vid: str | None) -> str:
    if not vid:
        return ""
    words = vid.split("-", 3)[-1].replace("-", " ") if vid.startswith("VID-") else vid
    return words[:1].upper() + words[1:]


def trial_pings(cards_path: Path) -> list[dict]:
    out: dict[str, dict] = {}
    for e in _jsonl(cards_path):
        if e.get("event") == "card":
            out[e["card"]] = e
        elif e.get("card") in out:
            out.pop(e["card"])
    pings = []
    for c in out.values():
        title = TRIAL_TITLES.get(c.get("kind"), "A trial reel needs you")
        vid = _vid_words(c.get("vid"))
        pings.append(ping("trial", f"{title}: {vid}" if vid else title, id=f"trial:{c['card']}",
                          body=c.get("label") or None, url=f"/#/inbox?card=trial-{c['card']}"))
    return pings


def ask_pings(asks_path: Path) -> list[dict]:
    rows = _jsonl(asks_path)
    answered = {r.get("id") for r in rows if r.get("op") == "answer"}
    out = []
    for r in rows:
        if r.get("op") != "ask" or not r.get("id") or r["id"] in answered:
            continue
        what = " ".join(x for x in (r.get("provider"), r.get("decision_type")) if x) or "a paid step"
        vid = _vid_words(r.get("video"))
        title = f"OK to spend on {what}" + (f" for {vid}" if vid else "") + "?"
        out.append(ping("spend_ask", title, id=f"ask:{r['id']}", body=r.get("text")))   # no card: the body is the ask
    return out


def daily_ping(cards_dir: Path, now: datetime) -> list[dict]:
    if now.hour < DAILY_HOUR:
        return []
    day = (now.date() - timedelta(days=1)).isoformat()
    path = cards_dir / f"daily-{day}.json"
    if not path.is_file():
        return []
    card = json.loads(path.read_text(encoding="utf-8"))
    decided = [d for d in card.get("decided", []) if not d.get("undone")]
    proposals = card.get("promotions_proposed") or []
    if not decided and not proposals:
        return []   # nothing to look at: no ping
    bits = []
    if decided:
        bits.append(f"{len(decided)} decided for you")
    if proposals:
        bits.append(f"{len(proposals)} promotion{'s' if len(proposals) > 1 else ''} to confirm")
    body = "; ".join(f"{d.get('type') or 'decision'}: {d.get('what') or ''}".strip(": ") for d in decided[:5]) or None
    return [ping("daily", f"Yesterday: {', '.join(bits)}", id=f"daily:{day}", body=body,
                 url=f"/#/inbox?card=daily-{day}" if decided else "/#/inbox")]


def weekly_ping(summary_dir: Path, now: datetime) -> list[dict]:
    if now.weekday() != 6 or now.hour < WEEKLY_HOUR:
        return []
    day = now.date().isoformat()
    path = summary_dir / f"{day}.json"
    if not path.is_file():
        return []
    s = json.loads(path.read_text(encoding="utf-8"))
    needs = (s.get("slate") or {}).get("needs_you") or []   # sunday_summary: posts that need Sid's send it
    n = len(needs)
    title = f"Your week: {n} post{'s' if n != 1 else ''} on the slate need your send it" if n else "Your week in review is ready"
    return [ping("weekly", title, id=f"weekly:{day}", url=f"/#/inbox?card=weekly-{day}")]


def stuck_routine_pings(locks_dir: Path, now: datetime, stale_min: int) -> list[dict]:
    out = []
    if not locks_dir.is_dir():
        return out
    for lock in sorted(locks_dir.iterdir()):
        try:
            rec = json.loads(lock.read_text(encoding="utf-8") or "{}")
        except (OSError, json.JSONDecodeError):
            continue
        if rec.get("done") or not rec.get("at"):
            continue
        started = datetime.fromisoformat(rec["at"])
        tz = _creator_tz()
        if started.tzinfo is None:
            started = started.replace(tzinfo=tz)
        age = (now - started).total_seconds() / 60
        # Past the stale mark but within a day: older ones were already pinged (same id) or are long forgotten.
        if stale_min <= age <= 24 * 60:
            rid = rec.get("routine") or lock.name.split("@")[0]
            out.append(ping("broke", f"The {rid.replace('-', ' ')} routine didn't finish",
                            id=f"broke:routine:{lock.name}",
                            body=f"Started {started.astimezone(tz):%a %H:%M} and never marked done."))
    return out


def sources() -> dict[str, Path | None]:
    """The records sweep reads, in the main checkout (where routines and sessions write them)."""
    try:
        from tools.workspace import routines
    except (ImportError, ModuleNotFoundError):
        routines = None
    from tools.workspace.decisions.log import state_dir
    from tools.shared import spend_gate
    from tools.analytics.checkpoints import trial_loop
    from tools.analytics import sunday_summary
    return {
        "trial_cards": trial_loop.CARDS,
        "asks": spend_gate.ledger_dir() / "asks.jsonl",
        "daily_cards": state_dir() / "cards",
        "weekly": routines.TASK_ROOT / sunday_summary.OUT_REL if routines is not None else None,
        "locks": routines.STATE / "locks" if routines is not None else None,
    }


def sweep_pings(now: datetime | None = None, paths: dict[str, Path | None] | None = None, stale_min: int | None = None) -> list[dict]:
    tz = _creator_tz()
    now = (now or datetime.now(tz)).astimezone(tz)
    paths = paths or sources()
    if stale_min is None:
        try:
            from tools.workspace.routines import STALE_MIN as stale_min
        except ImportError:
            stale_min = 90
    locks = stuck_routine_pings(paths["locks"], now, stale_min) if paths.get("locks") is not None else []
    weekly = weekly_ping(paths["weekly"], now) if paths.get("weekly") is not None else []
    return [*locks, *ask_pings(paths["asks"]),
            *trial_pings(paths["trial_cards"]), *daily_ping(paths["daily_cards"], now),
            *weekly]


# ---------- CLI ----------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # dest studio_url: `send --url` is the link the ping opens, and argparse would let it overwrite Studio's address
    ap.add_argument("--studio-url", "--url", dest="studio_url", help="Studio's address (default $STUDIO_URL); before the command")
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("send")
    s.add_argument("--kind", required=True, choices=KINDS)
    for name in ("title", "id", "body", "url", "due-at"):
        s.add_argument(f"--{name}", required=name == "title")
    s = sp.add_parser("post-failed")
    s.add_argument("--title", required=True); s.add_argument("--due-at", required=True)
    s.add_argument("--id"); s.add_argument("--body"); s.add_argument("--url")
    s = sp.add_parser("sweep"); s.add_argument("--dry-run", action="store_true")
    s.add_argument("--now", help="ISO time to sweep as (tests)")
    sp.add_parser("status")
    a = ap.parse_args(argv)
    client = None if a.cmd == "sweep" and a.dry_run else Client(url=a.studio_url, timeout=30)

    if a.cmd == "status":
        try:
            print(json.dumps(client.call("GET", "/api/push/status"), indent=1))
            return 0
        except StudioError as e:
            print(json.dumps({"ok": False, "error": str(e)}), file=sys.stderr)
            return 2

    if a.cmd in ("send", "post-failed"):
        try:
            p = ping("post_failed" if a.cmd == "post-failed" else a.kind, a.title, id=a.id, body=a.body, url=a.url,
                     due_at=a.due_at)
        except ValueError as e:
            print(json.dumps({"ok": False, "error": str(e)}), file=sys.stderr)
            return 1
        rc, res = send(p, client)
        print(json.dumps(res))
        if res.get("fallback"):
            print(res["fallback"])
        return rc

    now = datetime.fromisoformat(a.now).astimezone(_creator_tz()) if a.now else None
    pings = sweep_pings(now)
    if a.dry_run:
        print(json.dumps({"would_send": pings}, indent=1))
        return 0
    results, worst = [], 0
    for p in pings:
        rc, res = send(p, client)
        results.append(res)
        worst = max(worst, rc)
    fallbacks = [r["fallback"] for r in results if r.get("fallback")]
    print(json.dumps({"pings": len(pings), "new": sum(1 for r in results if r.get("duplicate") is False),
                      "results": results}))
    for f in fallbacks[:3]:   # the cloud session sends these through its own push tool
        print(f)
    return worst


if __name__ == "__main__":
    sys.exit(main())
