#!/usr/bin/env python3
"""Studio's Inbox feed and Agent view, agent side (#43, #46, #48, #51, #56; spec #36 stories 18, 28, 30, 32, 34, 41).

Everything the agent wants Sid to see in Studio that isn't a post or a cut: machine cards for the Inbox, the Agent
view's data, what each video cost, and the trial-reel tests. It builds documents from the records in git and sends
them through Studio's API; it never posts, spends or approves anything.

  W=tools/workspace/with-secrets.sh; F="python3 -m tools.planning.calendar.studio_feed"
  $F build [--json]                 # what would be sent, from this checkout (no network)
  $W $F sync                        # build against Studio's own inbox and send (writer agent-feed)
  $W $F weekly [--date YYYY-MM-DD]  # the Sunday summary as one Inbox card (the Sunday routine, after --write)
  $W $F apply-requests [--dry-run]  # Sid's taps on these cards and in the Agent view, applied to the records

`studio_api sync` carries the same documents in its own batch, so the daily check and the Mac's hourly sync keep
them current; `sync` here is for a run that only changed these.

Documents (the card contract is in content-studio-cloudflare DESIGN.md, "Inbox cards"):
  inbox/daily-<date>       the 09:00 decided-for-you card: what the agent decided by itself yesterday (types at
                           report), each with an undo. Written only when something was decided.
  inbox/promote-<type>     a decision type earned a promotion (10 yeses in a row): "decide and tell me" or keep asking
  inbox/learn-<id>         a rule the improver inferred from numbers, Sid's to decide (learnings decide)
  inbox/trial-<card>       trial_loop's records: share the winner, post the winner elsewhere, pick a re-edit hook line
  inbox/weekly-<sunday>    the Sunday 18:00 summary, in its own words (sunday_summary.render), part by part
  meta/agent               decided in the last 7 days, the level of each decision type, promotions, the improver's
                           week, the routines, questions asked
  meta/agent-mac           the Mac's own health check (routines installed, runs, connections); the Mac's runs only
  meta/costs               the spend ledger by video: dollars, units by provider, per post
  meta/usage               cost and time per video: model tokens at list price, paid calls, hours, days to first post
  meta/tests               each trial-reel or hook test: variants, winner, lesson

A card is never deleted while it matters: one that stops applying gets `resolved_at`, and Studio hides it. A card
resolved or expired for two weeks is removed. Nothing here uses a `replace` list, so a run that lacks a source (a
cloud clone has no `.state`) leaves the other runs' documents alone.

Sid's taps are `requests` documents (his own collection in Studio; a service token can't write one):
  undo-<decision id>   {kind: undo, decision}          -> decisions.log undo (a git revert; in the cloud only)
  autonomy-<type>      {kind: autonomy, type, level}   -> autonomy set; hard rules stay at ask, whatever was tapped
  learning-<id>        {kind: learning, learning, verdict}   -> learnings decide, with the button he tapped
  trial-<card>         {kind: trial-answer, trial, pick}     -> trial_loop answer (records only; it posts nothing)
  seen-<card>          {kind: seen}                    -> the card is cleared
`apply-requests` applies each, then deletes it; one it can't apply is marked failed with the reason, and Studio shows
that as a card with Try again. "Send it" for a trial winner is not among them: posting is approved only through
Studio's Post now / Schedule taps (the approval ledger, #40), so that card opens the posts instead.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import creator_profile, resolve_layout


def _root_dir() -> Path:
    layout = resolve_layout()
    return layout.workspace_root if layout.mode == "split" else engine_root()


def _creator_tz() -> ZoneInfo:
    return ZoneInfo(creator_profile()["timezone"])


def __getattr__(name: str):
    if name == "ROOT":
        return _root_dir()
    if name == "PT":
        return _creator_tz()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
WRITER = "agent-feed"
MAX_SILENCE_S = 15 * 86400          # the Sunday card alone keeps this writer alive
DAILY_HOUR = 9
KEEP_DAYS = 14                      # a resolved or expired card stays in Studio's store this long
MINE = ("daily-", "promote-", "learn-", "trial-", "weekly-")
PROVIDER_WORDS = {"voice": "Voice (ElevenLabs)", "twin": "Twin (HeyGen)", "image": "Images", "video": "Video generation",
                  "transcription": "Transcription",
                  "treg": "Data pulls", "music": "Music", "analysis": "Analysis"}
LEVEL_WORDS = {"ask": "Ask me", "report": "Decide and tell me", "log": "Decide and just log it"}
DECLINE_DAYS = 30                   # "Keep asking" holds a promotion card back this long
REQUEST_KINDS = ("undo", "autonomy", "learning", "trial-answer", "seen")


def now_pt() -> datetime:
    return datetime.now(_creator_tz())


def iso(t: datetime) -> str:
    return t.isoformat(timespec="seconds")


def parse_at(at: str | None) -> datetime | None:
    try:
        d = datetime.fromisoformat((at or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def pt_day(at: str | None) -> str | None:
    d = parse_at(at)
    return d.astimezone(_creator_tz()).date().isoformat() if d else None


def day_words(d: str) -> str:
    x = date.fromisoformat(d)
    return f"{x:%a} {x.day} {x:%b}"


def humanize(slug: str | None) -> str:
    words = re.sub(r"^(VID|PROJ|COD)-\d{4}-\d{2}-", "", slug or "").replace("-", " ").replace("_", " ").strip()
    return words[:1].upper() + words[1:] if words else (slug or "")


def is_cloud() -> bool:
    return os.environ.get("CLAUDE_CODE_REMOTE", "").lower() in ("1", "true", "yes")


def req(doc_id: str, **body) -> dict:
    """Where a button writes: one of Sid's `requests` documents, waiting for apply-requests."""
    return {"collection": "requests", "doc_id": doc_id, "body": {**body, "status": "requested"}}


# ---------- sources ----------

def sources(root: Path | None = None, today: date | None = None) -> dict:
    """The records the feed reads, each loaded once. A missing source is an empty one."""
    from tools.analytics import sunday_summary as ss
    from tools.workspace.decisions import autonomy
    root = root or Path(os.environ.get("STUDIO_FEED_ROOT") or ss.main_checkout(_root_dir()))   # the env is for the fixtures
    out: dict = {"root": root, "entries": ss.decision_entries(root), "autonomy": autonomy.load()}
    items = ss.calendar_items(root)
    out["titles"] = ss.titles_by_video(items)
    out["posted"] = Counter(i.get("video") for i in items if i.get("status") == "posted" and i.get("video"))
    try:
        from tools.analytics.checkpoints import trial_loop
        out["trial_cards"] = trial_loop.cards()
    except Exception:  # noqa: BLE001 - a broken source never stops the rest of the feed
        out["trial_cards"] = []
    out["nights"] = night_rows(root, today=today)
    try:
        from tools.analytics import learnings
        out["learnings"] = {i["learning"]: i.get("status") for i in learnings.state()[1]}
    except Exception:  # noqa: BLE001
        out["learnings"] = {}
    try:
        from tools.shared import spend_gate
        out["spend"] = spend_gate.spend_rows(None if os.environ.get("CONTENT_GATE_DIR") else root / ss.LEDGERS_REL)
    except Exception:  # noqa: BLE001
        out["spend"] = []
    return out


def night_rows(root: Path, days: int = 7, today: date | None = None) -> dict:
    """The improver's night files for the last `days` nights: each proposal once, with its latest status."""
    from tools.analytics import sunday_summary as ss
    folder = root / ss.PROPOSALS_DIR_REL
    cutoff = ((today or now_pt().date()) - timedelta(days=days)).isoformat()
    rows: dict = {}
    mode = None
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        if f.stem < cutoff:
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        mode = d.get("mode") or mode
        for p in d.get("proposals") or []:
            if p.get("id"):
                rows[p["id"]] = {**p, "night": f.stem}
    return {"mode": mode, "rows": list(rows.values())}


def title_of(src: dict, vid: str | None) -> str:
    return (src.get("titles") or {}).get(vid) or humanize(vid)


# ---------- Inbox cards ----------

def daily_card(src: dict, now: datetime) -> tuple[str, dict] | None:
    """Yesterday's own decisions (types at report), each with its undo. None when the agent decided nothing."""
    if now.hour < DAILY_HOUR:
        return None
    day = (now.date() - timedelta(days=1)).isoformat()
    entries = src["entries"]
    undone = {e.get("of") for e in entries if e.get("kind") == "undo"}
    decided = [e for e in entries if e.get("kind") == "decided" and e.get("level") == "report" and pt_day(e.get("at")) == day]
    if not decided:
        return None
    types = src["autonomy"]["types"]
    items = []
    for e in decided:
        can = (e.get("undo") or {}).get("kind") == "git_revert"
        it = {"title": e.get("words") or humanize(e.get("decision_type")),
              "what": " · ".join(x for x in ((types.get(e.get("decision_type")) or {}).get("what"), e.get("why")) if x),
              "undone": e["id"] in undone}
        if can and not it["undone"]:
            it["undo"] = req(f"undo-{e['id']}", kind="undo", decision=e["id"])
        items.append(it)
    n = len(decided)
    cid = f"daily-{day}"
    seen = req(f"seen-{cid}", kind="seen")
    expires = datetime.combine(date.fromisoformat(day) + timedelta(days=2), datetime.min.time(), _creator_tz()).replace(hour=DAILY_HOUR)
    return cid, {"kind": "decided", "title": f"Decided for you: {n} thing{'s' if n != 1 else ''} {day_words(day)}",
                 "what": "Each one can be undone", "items": items,
                 "others": [{"label": "Looks good", **seen, "done": "Cleared."}],
                 "answered_by": {"collection": "requests", "doc_id": seen["doc_id"]},
                 "created_at": iso(now), "expires_at": iso(expires), "resolved_at": None}


def promotion_rows(src: dict, now: datetime) -> list[dict]:
    """Promotions a streak earned, minus any Sid answered "Keep asking" to in the last DECLINE_DAYS."""
    from tools.workspace.decisions import autonomy
    data = src["autonomy"]
    out = []
    for p in autonomy.proposals(src["entries"], data):
        declined = [h for h in data["types"][p["type"]].get("history", []) if h.get("to") == "ask" and h.get("why") == "sid"
                    and (parse_at(h.get("at")) or now) > now - timedelta(days=DECLINE_DAYS)]
        if not declined:
            out.append({**p, "what": data["types"][p["type"]]["what"]})
    return out


def promotion_cards(src: dict, now: datetime) -> list[tuple[str, dict]]:
    out = []
    for p in promotion_rows(src, now):
        t = p["type"]
        yes = req(f"autonomy-{t}", kind="autonomy", type=t, level="report")
        no = req(f"autonomy-{t}", kind="autonomy", type=t, level="ask")
        out.append((f"promote-{t}", {
            "kind": "ask", "title": f"Let the agent decide this by itself? {p['what']}",
            "what": f"You said yes {p['streak']} times in a row",
            "detail": "It would decide, tell you on the 9:00 card and keep an undo. One undo or correction from you "
                      "puts it back to asking, and you can change it any time in Agent.",
            "action": {"label": "Decide and tell me", **yes, "done": "Saved. It changes at the next hourly check."},
            "others": [{"label": "Keep asking", **no, "done": "Kept. It keeps asking."}],
            "created_at": iso(now), "expires_at": later(None, 30, now), "resolved_at": None}))
    return out


def learning_of(p: dict) -> str | None:
    for e in p.get("evidence") or []:
        if e.get("source") == "learnings" and e.get("ref"):
            return e["ref"]
    return None


def proposal_rows(src: dict) -> list[dict]:
    """The improver's proposals this week, in plain words, with the request a Yes or No writes when Sid can answer
    in Studio (a rule from numbers); anything else is answered in a session."""
    out = []
    for p in src["nights"]["rows"]:
        if p.get("status") != "proposed":
            continue
        slug = learning_of(p) if p.get("kind") == "taste_from_numbers" else None
        state = (src.get("learnings") or {}).get(slug) if slug else None
        row = {"id": p["id"], "kind": p.get("kind"), "night": p.get("night"), "area": p.get("area"),
               "area_words": humanize(p.get("area")), "why": p.get("why"), "class_why": p.get("class_why"),
               "title": "Make this a rule?" if slug else (p.get("title") or "A proposal"),
               "evidence": [f"{e.get('words') or e.get('ref')}"[:300] for e in (p.get("evidence") or [])[:4]
                            if (e.get("words") or e.get("ref")) and e.get("words") != p.get("why")],
               "answered": {"approved": "yes", "applied": "yes", "rejected": "no"}.get(state)}
        if slug and state in (None, "proposed"):
            row["decide"] = {"collection": "requests", "doc_id": f"learning-{p['id']}",
                             "body": {"kind": "learning", "learning": slug, "proposal": p["id"]},
                             "options": [{"label": "Yes, make it a rule", "value": "approve"}, {"label": "No", "value": "reject"}]}
        out.append(row)
    return out


def learning_cards(src: dict, now: datetime) -> list[tuple[str, dict]]:
    out = []
    for r in proposal_rows(src):
        d = r.get("decide")
        if not d:
            continue
        yes, no = ({"label": o["label"], "collection": d["collection"], "doc_id": d["doc_id"],
                    "body": {**d["body"], "verdict": o["value"], "status": "requested"}} for o in d["options"])
        out.append((f"learn-{r['id']}", {
            "kind": "ask", "title": "Make this a rule?", "what": f"From your numbers · {r['area_words']}", "detail": r["why"],
            "action": {**yes, "done": "Saved. Recorded at the next hourly check."},
            "others": [{**no, "done": "Passed."}],
            "created_at": iso(now), "expires_at": later(r.get("night"), 30, now), "resolved_at": None}))
    return out


def trial_cards(src: dict, now: datetime, pieces: list[dict] | None = None) -> list[tuple[str, dict]]:
    """trial_loop's open records as cards."""
    out = []
    for c in src["trial_cards"]:
        cid = f"trial-{c['card']}"
        if c.get("status") != "open":
            continue   # closed anywhere (answered in chat, shared on Instagram): settled() resolves its card
        name = title_of(src, c.get("vid"))
        answer = lambda pick: {"label": pick, **req(cid, kind="trial-answer", trial=c["card"], pick=pick)}  # noqa: E731
        base = {"kind": "trial-winner", "detail": c.get("body"), "created_at": c.get("logged_at"), "expires_at": later(c.get("logged_at"), 21, now),
                "resolved_at": None, "answered_by": {"collection": "requests", "doc_id": cid}}
        if c["kind"] == "share-trial":
            out.append((cid, {**base, "title": f"Share the winning trial reel: {name}",
                              "what": f"Hook {c.get('label')} beat your usual at 48 hours",
                              "open": {"url": c.get("url"), "label": "Open the reel"},
                              "others": [{**answer("I shared it"), "done": "Marked shared."},
                                         {**answer("Not this one"), "done": "Left as a trial."}]}))
        elif c["kind"] == "post-winner":
            waiting = c.get("waiting_send_it") or []
            if not waiting:
                continue   # every platform's post is already held and goes out by itself: nothing for Sid
            ids = [p["id"] for p in pieces or [] if p.get("project") == c.get("vid") and p.get("status") != "posted"
                   and (p.get("platform") or "").split("-")[0] in waiting and p.get("post_spec")]
            out.append((cid, {**base, "title": f"Post the winner to {_and([PLATFORM_WORDS.get(p, p) for p in waiting])}: {name}",
                              "what": f"Hook {c.get('label')} won the trial",
                              "open": {"pieces": ids, "label": "Review and post"} if ids else {"route": "calendar", "label": "Open the calendar"},
                              "others": [{**answer("Not now"), "done": "Left for now."}]}))
        elif c["kind"] == "reedit-hook-pick":
            out.append((cid, {**base, "title": f"Pick a hook line for the re-edit: {name}",
                              "what": f"Hook {c.get('label')} " + (f"lost to {c['winner']}" if c.get("winner") else "was below your usual"),
                              "choose": {"label": "Pick a line", "hint": "Your script's own lines. The agent changes only visuals, cover, caption, music and trims.",
                                         **req(cid, kind="trial-answer", trial=c["card"]), "field": "pick",
                                         "options": [{"label": o, "value": o} for o in c.get("options") or []],
                                         "done": "Saved."}}))
    return out


PLATFORM_WORDS = {"youtube": "YouTube Shorts", "tiktok": "TikTok", "linkedin": "LinkedIn", "instagram": "Instagram", "x": "X",
                  "facebook": "Facebook"}


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


def summary_sections(text: str) -> tuple[str, list[dict]]:
    """sunday_summary.render's text as (title, parts): the same words, one part per heading."""
    title, parts, cur = "Your week", [], {"title": "Questions I asked you", "lines": []}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            if cur["lines"]:
                parts.append(cur)
            cur = {"title": line[3:].strip(), "lines": []}
        else:
            cur["lines"].append(re.sub(r"\*\*(.+?)\*\*", r"\1", line[2:] if line.startswith("- ") else line))
    if cur["lines"]:
        parts.append(cur)
    return title, parts


def weekly_card(sunday: date, summary: dict | None = None, text: str | None = None, now: datetime | None = None) -> tuple[str, dict]:
    from tools.analytics import sunday_summary as ss
    summary = summary or ss.build(sunday)
    title, parts = summary_sections(text if text is not None else ss.render(summary))
    q, sl = summary.get("questions") or {}, summary.get("slate") or {}
    needs = len(sl.get("needs_you") or [])
    bits = [f"{q.get('asked', 0)} question{'s' if q.get('asked') != 1 else ''} asked"]
    if needs:
        bits.append(f"{needs} post{'s' if needs != 1 else ''} need your send it")
    cid = f"weekly-{sunday.isoformat()}"
    seen = req(f"seen-{cid}", kind="seen")
    expires = datetime.combine(sunday + timedelta(days=7), datetime.min.time(), _creator_tz()).replace(hour=18)
    return cid, {"kind": "weekly", "title": title, "what": " · ".join(bits), "sections": parts,
                 "others": [{"label": "Done", **seen, "done": "Cleared."}],
                 "answered_by": {"collection": "requests", "doc_id": seen["doc_id"]},
                 "created_at": iso(now or now_pt()), "expires_at": iso(expires), "resolved_at": None}


def later(at: str | None, days: int, now: datetime) -> str:
    return iso((parse_at(at) or now) + timedelta(days=days))


def cards(src: dict, now: datetime, pieces: list[dict] | None = None) -> list[tuple[str, dict]]:
    out = []
    d = daily_card(src, now)
    if d:
        out.append(d)
    return out + promotion_cards(src, now) + learning_cards(src, now) + trial_cards(src, now, pieces)


def settled(src: dict, now: datetime) -> set[str]:
    """Cards these records say are done: a trial record closed anywhere, a rule decided, a type no longer at ask or
    whose promotion Sid declined. Only what the records show: a source this run doesn't have settles nothing, so a
    cloud clone and the Mac never clear each other's cards."""
    from tools.workspace.decisions import autonomy
    data = src["autonomy"]
    done = {f"trial-{c['card']}" for c in src["trial_cards"] if c.get("status") != "open"}
    for p in src["nights"]["rows"]:
        slug = learning_of(p)
        if p.get("status") != "proposed" or (slug and (src.get("learnings") or {}).get(slug) in ("approved", "rejected", "applied")):
            done.add(f"learn-{p['id']}")
    open_promos = {p["type"] for p in promotion_rows(src, now)}
    for t, row in data["types"].items():
        declined = any(h.get("to") == "ask" and h.get("why") == "sid" for h in row.get("history", []))
        if t not in open_promos and (autonomy.level(t, data) != "ask" or declined):
            done.add(f"promote-{t}")
    return done


def merge(new: list[tuple[str, dict]], existing: dict[str, dict] | None, now: datetime, done: set[str] | None = None) -> list[dict]:
    """Writes for the inbox collection. A card Studio already has keeps its created_at and, once resolved, stays
    resolved; one the records say is done is resolved; one resolved or expired for KEEP_DAYS is deleted."""
    existing = existing or {}
    writes, ids = [], set()
    for cid, body in new:
        ids.add(cid)
        old = existing.get(cid) or {}
        if old.get("created_at"):
            body = {**body, "created_at": old["created_at"], "expires_at": old.get("expires_at") if cid.startswith("promote-") else body.get("expires_at")}
        if old.get("resolved_at") and not body.get("resolved_at"):
            body = {**body, "resolved_at": old["resolved_at"]}
        if body != old:
            writes.append({"op": "set", "collection": "inbox", "doc_id": cid, "body": body})
    cutoff = now - timedelta(days=KEEP_DAYS)
    for cid, old in existing.items():
        if cid in ids or not cid.startswith(MINE):
            continue
        ended = parse_at(old.get("resolved_at")) or parse_at(old.get("expires_at"))
        if ended and ended < cutoff:
            writes.append({"op": "delete", "collection": "inbox", "doc_id": cid})
        elif not old.get("resolved_at") and cid in (done or ()):
            # answered in a session, shared on Instagram, a level changed in chat: no longer a question for Sid
            writes.append({"op": "set", "collection": "inbox", "doc_id": cid, "body": {**old, "resolved_at": iso(now)}})
    return writes


# ---------- the Agent view ----------

def cron_words(r: dict) -> str:
    """A routine's schedule in plain words (its cron is local time)."""
    if r.get("fire_at"):
        return f"Once, {r['fire_at'][:16].replace('T', ' ')}"
    f = (r.get("cron") or "").split()
    if len(f) != 5:
        return r.get("cron") or ""
    m, h, _dom, _mon, dow = f

    def clock(hh: str) -> str:
        x = int(hh)
        return f"{(x % 12) or 12}{':' + m.zfill(2) if m != '0' else ''} {'am' if x < 12 else 'pm'}"

    days = {"*": "Every day", "0": "Sundays", "7": "Sundays", "1,4": "Mondays and Thursdays", "1-5": "Weekdays"}.get(dow)
    if days is None:
        names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        try:
            days = _and([names[int(d)] for d in dow.split(",")])
        except (ValueError, IndexError):
            return r["cron"]
    try:
        if h == "*":
            return f"{'Hourly' if dow == '*' else days + ', hourly'} at :{m.zfill(2)}"
        if "-" in h and "," not in h:
            a, b = h.split("-")
            return f"{'Hourly' if dow == '*' else days + ', hourly'}, {clock(a)} to {clock(b)}"
        return f"{days} at {clock(h)}"
    except ValueError:
        return r["cron"]


def routine_rows() -> list[dict]:
    try:
        from tools.workspace import routines
    except (ImportError, ModuleNotFoundError):
        return []
    try:
        rows = routines.load(routines.REPO)
    except BaseException:  # noqa: BLE001 - parse() exits on a file with no front matter
        return []
    return [{"id": r["id"], "title": r.get("title") or humanize(r["id"]), "runs_on": "cloud" if r.get("runs_on") == "cloud" else "mac",
             "when": cron_words(r), "enabled": bool(r.get("enabled"))}
            for r in rows if r.get("cron") and r.get("enabled") and r["cron"].split()[2:4] == ["*", "*"]]   # not the dated one-offs


def agent_doc(src: dict, now: datetime) -> dict:
    from tools.workspace.decisions import autonomy
    entries, data = src["entries"], src["autonomy"]
    undone = {e.get("of") for e in entries if e.get("kind") == "undo"}
    week_ago, two_ago = (now.date() - timedelta(days=7)).isoformat(), (now.date() - timedelta(days=14)).isoformat()
    days = [(e, pt_day(e.get("at")) or "") for e in entries]
    decided = sorted((e for e, d in days if e.get("kind") == "decided" and d > week_ago), key=lambda e: e["at"], reverse=True)
    streaks = autonomy.streaks(entries)
    levels = []
    for t, row in data["types"].items():
        if t == "other":
            continue
        last = (row.get("history") or [None])[-1]
        levels.append({"type": t, "what": row["what"], "level": autonomy.level(t, data), "hard": bool(row.get("hard")),
                       "streak": (streaks.get(t) or {}).get("streak", 0),
                       "last_change": {k: last.get(k) for k in ("at", "from", "to", "why")} if last else None})
    levels.sort(key=lambda r: r["hard"])   # what he can change first, the hard rules after
    applied = [{"id": p["id"], "title": p.get("title"), "area": p.get("area"), "area_words": humanize(p.get("area")),
                "night": day_words(p["night"]) if p.get("night") else None, "decision_id": p.get("decision_id"),
                "undone": p.get("decision_id") in undone} for p in src["nights"]["rows"] if p.get("status") == "applied"]
    asked = [d for e, d in days if e.get("kind") == "ask"]
    logged = sorted({d for _, d in days if d})
    return {
        "as_of": iso(now), "host": "cloud" if is_cloud() else "mac",
        "decided": [{"id": e["id"], "type": e.get("decision_type"), "type_words": (data["types"].get(e.get("decision_type")) or {}).get("what"),
                     "level": e.get("level"), "what": e.get("words"), "why": e.get("why"), "at": e["at"], "undone": e["id"] in undone,
                     "can_undo": (e.get("undo") or {}).get("kind") == "git_revert"} for e in decided[:40]],
        "levels": levels, "levels_confirmed": bool(data.get("confirmed_by_sid")),
        "promotions": [{k: p[k] for k in ("type", "what", "to", "streak")} for p in promotion_rows(src, now)],
        "improver": {"mode": src["nights"]["mode"], "applied": applied, "proposals": proposal_rows(src)},
        "routines": routine_rows(),
        "questions": {"week": sum(1 for d in asked if d > week_ago),
                      "last_week": sum(1 for d in asked if two_ago < d <= week_ago) if logged and logged[0] <= two_ago else None},
    }


def mac_doc(now: datetime) -> dict | None:
    """The Mac's own check: routines installed and in step, runs in the last 7 days, connections. Mac runs only."""
    if is_cloud():
        return None
    try:
        from tools.workspace.decisions.summary import health
        h = health()
    except Exception as exc:  # noqa: BLE001
        return {"as_of": iso(now), "red": [f"the health check failed: {type(exc).__name__}: {exc}"[:200]]}
    r = h.get("routines") or {}
    try:   # only what needs a hand: set-up, a connection or run check, something missing (not "pilot tested")
        from tools.workspace.studio_status import collect
        needs = [f"{c['capability']}: {str(c.get('status')).replace('_', ' ')}" for c in collect().get("capabilities", [])
                 if str(c.get("status")).startswith("needs_") or c.get("status") == "missing"]
    except Exception:  # noqa: BLE001
        needs = []
    red = []
    for x in h.get("red") or []:
        x = str(x)
        if x == "routines":
            bits = [f"{len(r.get(k) or [])} {w}" for k, w in (("missing", "missing"), ("changed", "changed by hand"), ("not_in_repo", "not in the repo"),
                                                              ("still_on_desktop", "moved to the cloud but still installed on the Mac")) if r.get(k)]
            red.append("Routines out of step: " + (", ".join(bits) or r.get("error") or "the check failed"))
        elif x.startswith("run unfinished: "):
            red.append("A run didn't finish: " + x.split(": ", 1)[1].replace("-", " "))
        else:
            red.append(f"Out of date: {x}")
    return {"as_of": iso(now),
            "routines": {k: r.get(k) for k in ("passed", "missing", "changed", "not_in_repo", "still_on_desktop", "error") if k in r},
            "runs_7d": h.get("runs_7d") or {}, "connections": {"needs_attention": needs}, "red": red}


def costs_doc(src: dict, now: datetime) -> dict:
    """The spend ledger by video. Dollars only where the provider bills dollars; credits and characters as units."""
    rows = [r for r in src["spend"] if r.get("provider")]
    month = now.strftime("%Y-%m")
    by: dict = {}
    for r in rows:
        if not r.get("video"):
            continue
        v = by.setdefault(r["video"], {"video": r["video"], "cost_usd": 0.0, "units": {}, "last_at": ""})
        u = v["units"].setdefault(r["provider"], {"provider": r["provider"], "provider_words": PROVIDER_WORDS.get(r["provider"], humanize(r["provider"])),
                                                  "unit": r.get("unit"), "units": 0.0, "cost_usd": 0.0, "calls": 0})
        u["units"] = round(u["units"] + float(r.get("units") or 0), 4)
        u["cost_usd"] = round(u["cost_usd"] + float(r.get("cost_usd") or 0), 4)
        u["calls"] += 0 if r.get("kind") == "adjustment" else 1
        v["cost_usd"] = round(v["cost_usd"] + float(r.get("cost_usd") or 0), 4)
        v["last_at"] = max(v["last_at"], r.get("at") or "")
    videos = []
    for v in by.values():
        posts = int(src["posted"].get(v["video"], 0))
        videos.append({**v, "units": sorted(v["units"].values(), key=lambda u: -u["cost_usd"]), "title": title_of(src, v["video"]),
                       "posts": posts, "per_post_usd": round(v["cost_usd"] / posts, 4) if posts and v["cost_usd"] else None})
    videos.sort(key=lambda v: (-v["cost_usd"], v["video"]))
    usd = lambda rs: round(sum(float(r.get("cost_usd") or 0) for r in rs), 4)  # noqa: E731
    return {"as_of": iso(now), "since": min((r.get("at") or "" for r in rows), default=""), "month": month,
            "month_usd": usd([r for r in rows if r.get("month") == month or (r.get("at") or "").startswith(month)]),
            "total_usd": usd(rows), "unattributed_usd": usd([r for r in rows if not r.get("video")]), "videos": videos[:40],
            "note": "Dollars count what is billed in dollars. Voice characters come out of the ElevenLabs subscription "
                    "and HeyGen credits out of the plan, so they are listed as units."}


def usage_doc(now: datetime) -> dict | None:
    """Cost and time per video (tools.analytics.video_costs): model tokens at list price, paid calls, agent and Sid
    hours, days to the first post. Built from the usage ledger in git, so the cloud and the Mac send the same thing;
    None when the ledger has no rows yet, so a run without it never blanks Studio's copy."""
    try:
        from tools.analytics import video_costs as vc
        rows = vc.ledger_rows()
        if not rows:
            return None
        report = vc.build_report(rows)
        months = vc.totals(rows, "month")
    except Exception:  # noqa: BLE001
        return None
    keep = ("title", "phase", "format", "created", "first_post", "calendar_days", "partial", "tokens_total", "token_usd",
            "paid_usd", "total_usd", "agent_hours", "sid_hours", "sid_messages", "sessions", "days_worked", "by_model_usd",
            "paid_units")
    videos = [{"video": name, **{k: v.get(k) for k in keep}} for name, v in report["videos"].items() if name != vc.WORKSPACE]
    scorecard = limits = None
    try:
        from tools.analytics import video_scorecard as vs
        cards = vs.build()
        for video in videos:
            card = cards["videos"].get(video["video"])
            if card:
                video["score"] = {k: card.get(k) for k in ("notes", "approved", "critic", "views")}
        scorecard = {"posted": cards["posted"], "trend": cards["trend"], "notes": cards["notes"]}
        limits = vc.limits()
    except Exception:  # noqa: BLE001
        pass
    videos.sort(key=lambda v: (-(v["total_usd"] or 0), v["video"]))
    work = report["videos"].get(vc.WORKSPACE) or {}
    return {"as_of": iso(now), "covered_from": report["covered_from"], "through": max(r["day"] for r in rows),
            "finished": report["finished"], "all": report["all"],
            "workspace": {k: work.get(k) for k in ("tokens_total", "token_usd", "paid_usd", "total_usd", "agent_hours", "sid_hours")},
            "months": [{"month": m, **v} for m, v in months.items()], "videos": videos[:80],
            "unpriced_models": report["unpriced_models"], "scorecard": scorecard, "limits": limits,
            "note": "Token dollars are what the same tokens cost at API list price. You pay subscriptions, so read them "
                    "as a measure of use, not a bill. Which video a request belongs to is an estimate from the project "
                    "the session last touched. Claude Code, Codex and Antigravity sessions are counted; cloud routines, Grok and Muse sessions are not."}


def tests_doc(src: dict, now: datetime) -> dict:
    try:
        from tools.analytics.checkpoints import trial_hooks as th, trial_loop as tl
        tests = list(th.tests().values())
    except Exception:  # noqa: BLE001
        return {"as_of": iso(now), "tests": []}
    out = []
    for t in sorted(tests, key=lambda t: t.get("logged_at") or "", reverse=True):
        d = t.get("decision") or {}
        ms = d.get("measures") or {}
        variants = []
        for k, v in (t.get("variants") or {}).items():
            snap = (t.get("snapshots") or {}).get(k) or {}
            variants.append({"label": k, "hook": tl.hook_text(t["vid"], v, k), "url": (t.get("posts", {}).get(k) or {}).get("url"),
                             "views": (snap.get("metrics") or {}).get("views"), "measures": ms.get(k)})
        usual = d.get("vs_usual")
        if d:
            state = f"Too close to call, {d.get('winner')} went out" if d.get("too_close") else f"Hook {d.get('winner')} won" if len(variants) > 1 else "Read at 48 hours"
        else:
            state = f"Running since {day_words(pt_day(t.get('logged_at')) or now.date().isoformat())}"
        out.append({"test": t["test"], "vid": t.get("vid"), "title": title_of(src, t.get("vid")), "opened": t.get("logged_at"),
                    "decided": bool(d), "winner": None if not d or d.get("too_close") or len(variants) < 2 else d.get("winner"),
                    "state_words": state, "variants": variants, "lesson": d.get("lesson") or d.get("reason"),
                    "vs_usual": (usual.get("detail") if isinstance(usual, dict) else usual) or None})
    return {"as_of": iso(now), "tests": out[:40]}


# ---------- build and send ----------

def build(existing: dict[str, dict] | None = None, pieces: list[dict] | None = None, now: datetime | None = None,
          root: Path | None = None, src: dict | None = None) -> list[dict]:
    """Every write of the feed. `existing` is Studio's inbox collection ({id: body}); without it no card is resolved
    or removed (a dry run, the no-network build)."""
    now = (now or now_pt()).astimezone(_creator_tz())
    src = src or sources(root, today=now.date())
    writes = merge(cards(src, now, pieces), existing, now, settled(src, now))
    meta = {"agent": agent_doc(src, now), "costs": costs_doc(src, now), "tests": tests_doc(src, now)}
    mac = mac_doc(now)
    if mac:
        meta["agent-mac"] = mac
    usage = None if src.get("no_usage") else usage_doc(now)
    if usage:
        meta["usage"] = usage
    return writes + [{"op": "set", "collection": "meta", "doc_id": k, "body": v} for k, v in meta.items()]


def existing_inbox(client) -> dict[str, dict]:
    return {d["id"]: d.get("body") or {} for d in (client.call("GET", "/api/docs/inbox") or {}).get("docs", [])}


def sync_writes(client, pieces: list[dict] | None = None, dry_run: bool = False) -> tuple[list[dict], dict]:
    """For studio_api sync: the feed's writes and a short summary."""
    existing = None if dry_run or client is None else existing_inbox(client)
    writes = build(existing, pieces)
    return writes, {"cards": sum(1 for w in writes if w["collection"] == "inbox" and w["op"] == "set"),
                    "removed": sum(1 for w in writes if w["op"] == "delete"), "meta": [w["doc_id"] for w in writes if w["collection"] == "meta"]}


def send(client, writes: list[dict]) -> list[dict]:
    return client.send_batch(WRITER, int(time.time() * 1000), writes, max_silence_s=MAX_SILENCE_S)


# ---------- Sid's taps ----------

def tapped(body: dict) -> str:
    """How a tap is recorded where the record wants Sid's words: the button he tapped, and where."""
    return f"tapped \"{body.get('answer') or body.get('pick') or body.get('kind')}\" in Studio"


def apply_one(body: dict) -> tuple[bool, str, bool]:
    """Apply one request. Returns (ok, note, records_changed)."""
    kind = body.get("kind")
    if kind == "seen":
        return True, "cleared", False
    if kind == "autonomy":
        from tools.workspace.decisions import autonomy
        t, lv = body.get("type"), body.get("level")
        try:
            data = autonomy.load()
            if autonomy.level(t, data) == lv and lv != "ask":
                return True, f"{t} is already at {lv}", False
            autonomy.set_level(t, lv, tapped({**body, "answer": body.get("answer") or LEVEL_WORDS.get(lv, lv)}), data)
        except (ValueError, KeyError) as exc:
            return False, str(exc), False
        return True, f"{t} -> {lv}", True
    if kind == "undo":
        from tools.workspace.decisions import log
        from tools.analytics import sunday_summary as ss
        did = body.get("decision")
        entries = ss.decision_entries(ss.main_checkout(_root_dir()))
        e = next((e for e in entries if e.get("id") == did and e.get("kind") == "decided"), None)
        if e is None:
            return False, f"no decision {did} in the log", False
        if (e.get("undo") or {}).get("kind") != "git_revert":
            return False, f"this change was made on the Mac and has no commit to revert; undo it in a Mac session (decisions.log undo {did})", False
        if not is_cloud() and os.environ.get("STUDIO_FEED_UNDO_HERE") != "1":
            return False, "an undo reverts a commit, which only the hourly cloud check does (a fresh clone, pushed); it is left for that run", False
        try:
            # a fresh clone has only the tracked copy; the undo reads the working log, so it needs the decision there
            # (and any earlier undo of it, which makes this one refuse)
            log.append([x for x in entries if x.get("id") == did or x.get("of") == did], None)
            res = log.undo(did, tapped({**body, "answer": "Undo"}), root=Path(os.environ.get("STUDIO_FEED_UNDO_ROOT") or _root_dir()))
        except ValueError as exc:
            return False, str(exc), False
        return True, f"undone ({res.get('type')}{', back to asking' if res.get('demoted') else ''})", True
    if kind == "learning":
        verdict, slug = body.get("verdict"), body.get("learning")
        if verdict not in ("approve", "reject") or not slug:
            return False, "a rule needs yes or no", False
        done = subprocess.run([sys.executable, "-m", "tools.analytics.learnings", "decide", slug, "--verdict", verdict,
                               "--sid-said", tapped(body)], cwd=engine_root(), capture_output=True, text=True)
        if done.returncode != 0:
            return False, (done.stderr or done.stdout).strip()[-200:], False
        return True, f"{slug}: {verdict}", True
    if kind == "trial-answer":
        card, pick = body.get("trial"), body.get("pick")
        if not card or not pick:
            return False, "a trial answer needs its card and a pick", False
        done = subprocess.run([sys.executable, "-m", "tools.analytics.checkpoints.trial_loop", "answer", card, "--pick", pick,
                               "--sid-said", tapped(body)], cwd=engine_root(), capture_output=True, text=True)
        if done.returncode != 0:
            return False, (done.stderr or done.stdout).strip()[-200:], False
        return True, f"{card}: {pick}", True
    return False, f"unknown request kind {kind}", False


def apply_requests(client, dry_run: bool = False, now: datetime | None = None) -> dict:
    from tools.planning.calendar.studio_api import ack
    docs = [d for d in (client.call("GET", "/api/docs/requests") or {}).get("docs", [])
            if (d.get("body") or {}).get("kind") in REQUEST_KINDS and (d["body"].get("status") or "requested") == "requested"]
    applied, failed, left, changed, resolve = [], [], [], False, []
    for d in sorted(docs, key=lambda d: (d["body"].get("requested_at") or d["body"].get("answered_at") or "")):
        body = d["body"]
        if dry_run:
            left.append({"id": d["id"], "kind": body.get("kind")})
            continue
        ok, note, wrote = apply_one(body)
        if not ok and "left for that run" in note:
            left.append({"id": d["id"], "kind": body.get("kind"), "why": note})
            continue
        changed = changed or wrote
        if ok:
            if body.get("card"):
                resolve.append(body["card"])
            res = ack(client, "requests", d["id"], d["version"], delete=True)
            applied.append({"id": d["id"], "kind": body.get("kind"), "note": note, "cleared": bool(res.get("ok"))})
        else:
            ack(client, "requests", d["id"], d["version"], status="failed", error=note[:300])
            failed.append({"id": d["id"], "kind": body.get("kind"), "error": note})
    out = {"ok": True, "requests": len(docs), "applied": applied, "failed": failed, "left": left, "records_changed": changed}
    if dry_run or not (applied or failed):
        return out
    # the cards those taps answered are done; then the feed again, so the Agent view shows the new levels and undos
    now = (now or now_pt()).astimezone(_creator_tz())
    existing = existing_inbox(client)
    for cid in resolve:
        if cid in existing and not existing[cid].get("resolved_at"):
            existing[cid] = {**existing[cid], "resolved_at": iso(now)}
    writes = [{"op": "set", "collection": "inbox", "doc_id": c, "body": existing[c]} for c in resolve if c in existing]
    done = {w["doc_id"] for w in writes}
    writes += [w for w in build(existing, now=now) if not (w["collection"] == "inbox" and w["doc_id"] in done and w["op"] == "set"
                                                            and not w["body"].get("resolved_at"))]
    send(client, writes)
    out["sent"] = len(writes)
    return out


# ---------- CLI ----------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", help="Studio's address (default $STUDIO_URL)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("build"); s.add_argument("--json", action="store_true")
    sp.add_parser("sync")
    s = sp.add_parser("weekly"); s.add_argument("--date", help="the Sunday (default: today, Pacific time)")
    s.add_argument("--from-file", type=Path, help="a summary .json the Sunday run saved, instead of building it again")
    s.add_argument("--dry-run", action="store_true")
    s = sp.add_parser("apply-requests"); s.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    from tools.planning.calendar.studio_api import Client, StudioError

    if a.cmd == "build":
        writes = build()
        if a.json:
            print(json.dumps(writes, indent=1, ensure_ascii=False, default=str))
        else:
            for w in writes:
                b = w.get("body") or {}
                print(f"{w['op']:6} {w['collection']}/{w['doc_id']}  {b.get('title') or ''}")
        return 0
    try:
        if a.cmd == "sync":
            client = Client(a.url)
            writes, summary = sync_writes(client)
            send(client, writes)
            print(json.dumps({"ok": True, "writes": len(writes), **summary}))
        elif a.cmd == "weekly":
            sunday = date.fromisoformat(a.date) if a.date else now_pt().date()
            summary = json.loads(a.from_file.read_text(encoding="utf-8")) if a.from_file else None
            cid, body = weekly_card(sunday, summary)
            if a.dry_run:
                print(json.dumps({"ok": True, "dry_run": True, "card": cid, "body": body}, indent=1, ensure_ascii=False))
                return 0
            client = Client(a.url)
            old = existing_inbox(client).get(cid) or {}
            if old.get("resolved_at"):
                body["resolved_at"] = old["resolved_at"]
            send(client, [{"op": "set", "collection": "inbox", "doc_id": cid, "body": body}])
            print(json.dumps({"ok": True, "card": cid, "url": f"/#/inbox?card={cid}", "title": body["title"], "what": body["what"],
                              "parts": [p["title"] for p in body["sections"]]}))
        else:
            print(json.dumps(apply_requests(Client(a.url), a.dry_run), ensure_ascii=False))
    except StudioError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
