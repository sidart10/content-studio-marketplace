#!/usr/bin/env python3
"""Series autonomy gate (#73): when one named series may post without a per-video send it. OFF for every series.

    S=tools.workspace.decisions.series_autonomy
    python3 -m $S status [--series trending-repos] [--json]
    python3 -m $S approve <VID> --outcome clean|changed --sid-said "<his words>"   # Sid approved a video (in a Sid session)
    python3 -m $S reject <VID> --why "<his words or the reason>"                  # rejection: drop back
    python3 -m $S pull <VID> --why "..."                                           # pulled video: drop back
    python3 -m $S review <VID> --verdict PASS|FAIL --reviewer <agent> --maker <agent> [--master exports/master/x.mp4 --project VID] [--report PATH]
    python3 -m $S open --sid-said "<his words>"                                    # Sid opens the gate (5 clean in a row first)
    python3 -m $S close --why "..."                                                # anyone may close it
    python3 -m $S stop <VID> --why "..." [--who sid_typed|sid_tapped|agent]        # cancels the held post; drop back
    python3 -m $S picks [--day YYYY-MM-DD]                                         # today's repos: Sid's picks, else the 11:00 PT fallback

The record: an append-only JSON-lines file beside the approval ledger,
ledgers/series-autonomy.jsonl (CONTENT_GATE_DIR moves it with the ledger for
fixtures; the nightly records backup commits ledgers/). Each row is {"at", "series", "op", ...}; the state is folded
from it, so nothing is ever edited.

The rules (series design: `<content-area>/series/trending-repos.md`, "Approvals"):
- Off by default: a series with no rows is closed with a count of 0. Only a series in ALLOWED can ever open.
- Count: consecutive videos Sid approved with no changes (`approve --outcome clean`). `changed` resets it to 0. At
  GRADUATE_AT (5) the series is eligible; the gate still opens only on Sid's own `open --sid-said`.
- Sid only: `approve` (clean or changed) and `open` need his words and are refused in a fired run
  (CONTENT_RUN_KIND routine / fired / cloud-routine, the same rule as spend_gate.add_approval) or for anyone who is
  not sid_typed / sid_tapped. A routine can never raise the count or open the gate.
- Drop back: a rejection, a pulled video or a stop resets the count to 0 and closes the gate. Anyone (Sid, a check,
  a routine) may record these: they only take autonomy away.
- Each video needs an independent reviewer's PASS (reviewer named, not the agent that made it, not Sid) on the master
  it will post (its sha256, when given) before it can be queued. A FAIL goes to Sid; it does not queue.
- Opening the gate records state only. Posting also needs the standing OK, written into AGENTS.md and the approval
  ledger by hand, quoting Sid: a live series-scope entry for this series with decision type "publish"
  (spend_gate.approvals). Without it nothing queues and nothing sends.
- Hold: an autonomous post is queued HOLD (3 hours) ahead at the earliest. The post sender
  (tools/posting/post_queue.py run-due) calls `send_block` before each such post: it waits out the hold, cancels a
  stopped video and refuses one whose gate closed, whose review is no longer PASS for that master, or whose standing
  OK lapsed.
- Stop: `stop` (here), `post_queue cancel` on a held post, or Studio's stop tap (`studio_api apply-stops`, collection
  `seriesstops`) all write the same stop row; run-due honours it.
- No pick by 11:00 PT: `picks` returns Sid's picks for the day; with none by 11:00 PT and the gate open, the
  shortlist's top two. Closed, no pick means no video. It returns ids only and never creates a project.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.shared import spend_gate

try:
    from zoneinfo import ZoneInfo
    PT = ZoneInfo("America/Los_Angeles")
except Exception:  # noqa: BLE001 - no tz database: fixed offset
    PT = _dt.timezone(_dt.timedelta(hours=-8))

ALLOWED = ("trending-repos",)      # the only series that may ever open; any other stays at hand approval
DEFAULT_SERIES = "trending-repos"
GRADUATE_AT = 5
HOLD = _dt.timedelta(hours=3)
PICK_DEADLINE = _dt.time(11, 0)    # PT
FALLBACK_PICKS = 2
FIRED = ("routine", "fired", "cloud-routine")   # spend_gate.add_approval's fired-run kinds
VERDICTS = ("PASS", "FAIL")
RECORD_NAME = "series-autonomy.jsonl"


class Refused(ValueError):
    """The record was not changed. The message is the plain reason."""


# ---------- record ----------

def record_path(folder: Optional[Path] = None) -> Path:
    return spend_gate.ledger_dir(folder) / RECORD_NAME


def _now(now: Optional[_dt.datetime] = None) -> _dt.datetime:
    return (now or _dt.datetime.now(_dt.timezone.utc)).astimezone(_dt.timezone.utc)


def _iso(moment: _dt.datetime) -> str:
    return moment.astimezone(_dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse(value: Optional[str]) -> Optional[_dt.datetime]:
    if not value:
        return None
    moment = _dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return moment if moment.tzinfo else moment.replace(tzinfo=_dt.timezone.utc)


def rows(series: Optional[str] = None, folder: Optional[Path] = None) -> List[Dict[str, Any]]:
    out = []
    path = record_path(folder)
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if series is None or row.get("series") == series:
            out.append(row)
    return out


def _append(series: str, op: str, folder: Optional[Path], now: Optional[_dt.datetime], **fields) -> Dict[str, Any]:
    row = {"at": _iso(_now(now)), "series": series, "op": op, "run": spend_gate.run_id(),
           **({"run_kind": os.environ["CONTENT_RUN_KIND"]} if os.environ.get("CONTENT_RUN_KIND") else {}),
           **{k: v for k, v in fields.items() if v is not None}}
    folder = spend_gate.ledger_dir(folder)
    with spend_gate._locked(folder):   # the approval ledger's lock: one writer at a time in this folder
        with record_path(folder).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
    return row


def fired() -> bool:
    return os.environ.get("CONTENT_RUN_KIND", "").lower() in FIRED


def _need_sid(who: str, words: str, what: str) -> None:
    if who not in spend_gate.WHO:
        raise Refused(f"{what} needs Sid himself (sid_typed or sid_tapped), not {who!r}: a relayed yes never counts")
    if fired():
        raise Refused(f"a fired run cannot {what}; only Sid's own words or taps can (ask him)")
    if not str(words or "").strip():
        raise Refused(f"{what} needs Sid's words")


# ---------- state ----------

def state(series: str = DEFAULT_SERIES, folder: Optional[Path] = None) -> Dict[str, Any]:
    """The series folded from its rows: count, gate, and per video its latest review, hold and stop."""
    st: Dict[str, Any] = {"series": series, "allowed": series in ALLOWED, "count": 0, "open": False, "opened": None,
                          "closed": None, "videos": {}}
    for r in rows(series, folder):
        op, vid = r.get("op"), r.get("video")
        v = st["videos"].setdefault(vid, {"review": None, "holds": {}, "stopped": None, "outcome": None}) if vid else None
        if op == "approve":
            v["outcome"] = r.get("outcome")
            st["count"] = st["count"] + 1 if r.get("outcome") == "clean" else 0
        elif op in ("reject", "pull", "stop"):
            if v is not None:
                v["outcome"] = {"reject": "rejected", "pull": "pulled", "stop": "stopped"}[op]
                if op == "stop":
                    v["stopped"] = {"at": r["at"], "who": r.get("who"), "why": r.get("why")}
            st["count"] = 0
            if st["open"]:
                st["closed"] = {"at": r["at"], "why": f"{op} {vid}: {r.get('why') or ''}".strip()}
            st["open"] = False
        elif op == "review":
            v["review"] = {k: r.get(k) for k in ("at", "verdict", "reviewer", "maker", "master", "master_sha256", "report")}
        elif op == "queued":
            v["holds"][r.get("queue_id") or ""] = r.get("hold_until")
        elif op == "open":
            st["open"], st["opened"], st["closed"] = True, {"at": r["at"], "who": r.get("who"), "words": r.get("words")}, None
        elif op == "close":
            st["open"], st["closed"] = False, {"at": r["at"], "why": r.get("why")}
    st["eligible"] = st["allowed"] and st["count"] >= GRADUATE_AT
    return st


def standing_ok(series: str, video: Optional[str], folder: Optional[Path] = None,
                now: Optional[_dt.datetime] = None) -> Optional[Dict[str, Any]]:
    """The live series-scope publish entry in the approval ledger (written by hand when the gate opens), else None."""
    for e in reversed(spend_gate.approvals(folder)):
        if e.get("scope_type") != "series" or e.get("scope_id") != series or e.get("who") not in spend_gate.WHO:
            continue
        if "publish" not in (e.get("decision_types") or []) or spend_gate.expired(e, now):
            continue
        members = e.get("videos")
        if members and video not in members and spend_gate.video_facts(video)["series"] != series:
            continue
        return e
    return None


# ---------- changes ----------

def approve(series: str, video: str, outcome: str, *, who: str, words: str, folder=None, now=None) -> Dict[str, Any]:
    if outcome not in ("clean", "changed"):
        raise Refused("outcome is clean (approved with no changes) or changed")
    _need_sid(who, words, "record Sid's approval")
    return _append(series, "approve", folder, now, video=video, outcome=outcome, who=who, words=words.strip())


def drop_back(series: str, video: str, op: str, *, why: str, who: str = "agent", queue_id: Optional[str] = None,
              folder=None, now=None) -> Dict[str, Any]:
    """A rejection, a pulled video or a stop: the count goes to 0 and the gate closes. Anyone may record one."""
    if op not in ("reject", "pull", "stop"):
        raise Refused("drop back is reject, pull or stop")
    if not str(why or "").strip():
        raise Refused(f"{op} needs a reason (Sid's words when they are his)")
    return _append(series, op, folder, now, video=video, who=who, why=why.strip(), queue_id=queue_id)


def stop(series: str, video: str, *, why: str, who: str = "agent", queue_id: Optional[str] = None,
         folder=None, now=None) -> Dict[str, Any]:
    """The stop button: the sender cancels the video's held post, and the series drops back to hand approval."""
    return drop_back(series, video, "stop", why=why, who=who, queue_id=queue_id, folder=folder, now=now)


def review(series: str, video: str, verdict: str, *, reviewer: str, maker: str, master: Optional[str] = None,
           master_sha256: Optional[str] = None, report: Optional[str] = None, folder=None, now=None) -> Dict[str, Any]:
    verdict = str(verdict or "").upper()
    if verdict not in VERDICTS:
        raise Refused("verdict is PASS or FAIL")
    reviewer, maker = str(reviewer or "").strip(), str(maker or "").strip()
    if not reviewer or not maker:
        raise Refused("name the reviewer and the agent that made the video")
    if reviewer.lower() == maker.lower():
        raise Refused("the reviewer must be independent: it can't be the agent that made the video")
    if reviewer.lower() in ("sid", *spend_gate.WHO):
        raise Refused("Sid's own approval is `approve`, not a reviewer verdict")
    return _append(series, "review", folder, now, video=video, verdict=verdict, reviewer=reviewer, maker=maker,
                   master=master, master_sha256=master_sha256, report=report)


def open_gate(series: str, *, who: str, words: str, folder=None, now=None) -> Dict[str, Any]:
    """Records that Sid opened the gate. It writes no approval: the standing OKs go into AGENTS.md and the ledger by hand."""
    _need_sid(who, words, "open the series gate")
    st = state(series, folder)
    if not st["allowed"]:
        raise Refused(f"{series} isn't a series that may post on its own ({', '.join(ALLOWED)})")
    if st["open"]:
        raise Refused(f"{series} is already open")
    if st["count"] < GRADUATE_AT:
        raise Refused(f"{series} has {st['count']} clean approvals in a row; it opens at {GRADUATE_AT}")
    return _append(series, "open", folder, now, who=who, words=words.strip(), count=st["count"])


def close_gate(series: str, *, why: str, who: str = "agent", folder=None, now=None) -> Dict[str, Any]:
    if not str(why or "").strip():
        raise Refused("close needs a reason")
    return _append(series, "close", folder, now, who=who, why=why.strip())


# ---------- the sender's checks ----------

def queue_refusal(series: str, video: str, master_sha256: Optional[str] = None, folder=None, now=None) -> Optional[str]:
    """None when this video may be queued to post on its own; otherwise why not (it goes to Sid)."""
    st = state(series, folder)
    if not st["allowed"]:
        return f"{series} never posts on its own"
    if not st["open"]:
        return f"the {series} gate is closed ({st['count']}/{GRADUATE_AT} clean approvals); Sid sends it"
    v = st["videos"].get(video) or {}
    if v.get("outcome") in ("rejected", "pulled", "stopped"):
        return f"{video} was {v['outcome']}"
    rv = v.get("review")
    if not rv:
        return f"{video} has no independent review"
    if rv["verdict"] != "PASS":
        return f"the reviewer ({rv['reviewer']}) failed {video}"
    if rv.get("master_sha256") and master_sha256 and rv["master_sha256"] != master_sha256:
        return f"{video}'s master changed after its review"
    if not standing_ok(series, video, folder, now):
        return f"no standing publish OK for {series} in the approval ledger (written by hand, quoting Sid)"
    return None


def queue(series: str, video: str, *, queue_id: Optional[str] = None, master_sha256: Optional[str] = None,
          folder=None, now=None) -> Dict[str, Any]:
    """Record the hold for a video about to be queued; returns the row with hold_until (now + 3 hours)."""
    why = queue_refusal(series, video, master_sha256, folder, now)
    if why:
        raise Refused(why)
    return _append(series, "queued", folder, now, video=video, queue_id=queue_id, hold_until=_iso(_now(now) + HOLD))


def send_block(series: str, video: str, queue_id: Optional[str], master_sha256: Optional[str] = None, folder=None,
               now=None) -> Optional[Dict[str, str]]:
    """What the post sender must do instead of sending queued post `queue_id`, or None to send.
    {"action": "cancel"} a stopped video; {"action": "wait"} inside the hold; {"action": "refuse"} anything else,
    including a queue line with no hold of its own on record (one not queued through the gate)."""
    st = state(series, folder)
    v = st["videos"].get(video) or {}
    if v.get("stopped") or v.get("outcome") in ("rejected", "pulled", "stopped"):
        s = v.get("stopped") or {}
        return {"action": "cancel", "reason": f"{video} was {v.get('outcome')}" + (f" by {s.get('who')}: {s.get('why')}" if s else "")}
    hold_until = (v.get("holds") or {}).get(queue_id or "")
    if not queue_id or not hold_until:
        return {"action": "refuse", "reason": f"{queue_id} has no hold on record for {video}; an autonomous post is queued through the gate"}
    why = queue_refusal(series, video, master_sha256, folder, now)
    if why:
        return {"action": "refuse", "reason": why}
    if _now(now) < _parse(hold_until):
        return {"action": "wait", "reason": f"held until {hold_until}"}
    return None


# ---------- the 11:00 PT fallback ----------

def picks(ideas: List[Dict[str, Any]], *, series: str = DEFAULT_SERIES, now: Optional[_dt.datetime] = None,
          folder: Optional[Path] = None, gate_open: Optional[bool] = None) -> Dict[str, Any]:
    """The day's repos to make. Sid's picks (idea status make / in-project) when he made any; with none by 11:00 PT
    and the gate open, the shortlist's top two (the order repo_shortlist wrote them). Ids only: never creates a project.
    `ideas` is idea_bank.state()[1]."""
    at = _now(now).astimezone(PT)
    day = at.date().isoformat()
    todays = [i for i in ideas if series in (i.get("tags") or []) and str(i.get("added", ""))[:10] == day]
    mine = [i["idea"] for i in todays if i.get("status") in ("make", "in-project")]
    if mine:
        return {"day": day, "source": "sid", "picks": mine, "why": "Sid's picks"}
    if at.time() < PICK_DEADLINE:
        return {"day": day, "source": "none", "picks": [], "why": "waiting for Sid's pick until 11:00 PT"}
    is_open = state(series, folder)["open"] if gate_open is None else gate_open
    if not is_open:
        return {"day": day, "source": "none", "picks": [], "why": "no pick and the gate is closed: no video today"}
    open_ = [i["idea"] for i in todays if i.get("status") in ("new", "shortlisted")]   # never one Sid said later or no to
    if not open_:
        return {"day": day, "source": "none", "picks": [], "why": "no shortlist today"}
    return {"day": day, "source": "fallback", "picks": open_[:FALLBACK_PICKS],
            "why": f"no pick by 11:00 PT: the shortlist's top {FALLBACK_PICKS}"}


# ---------- CLI ----------

def _who() -> str:
    """A command typed in a Sid session is sid_typed; a fired run is not Sid."""
    return "routine" if fired() else "sid_typed"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--series", default=DEFAULT_SERIES)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("status"); s.add_argument("--json", action="store_true")
    s = sp.add_parser("approve"); s.add_argument("video"); s.add_argument("--outcome", required=True, choices=["clean", "changed"])
    s.add_argument("--sid-said", required=True)
    for name in ("reject", "pull"):
        s = sp.add_parser(name); s.add_argument("video"); s.add_argument("--why", required=True)
        s.add_argument("--who", default=None, help="sid_typed when these are Sid's words (default), agent for a check")
    s = sp.add_parser("stop"); s.add_argument("video"); s.add_argument("--why", required=True)
    s.add_argument("--who", default=None); s.add_argument("--queue-id")
    s = sp.add_parser("review"); s.add_argument("video"); s.add_argument("--verdict", required=True)
    s.add_argument("--reviewer", required=True); s.add_argument("--maker", required=True)
    s.add_argument("--master", help="the master it reviewed, relative to the project"); s.add_argument("--project")
    s.add_argument("--report")
    s = sp.add_parser("open"); s.add_argument("--sid-said", required=True)
    s = sp.add_parser("close"); s.add_argument("--why", required=True)
    s = sp.add_parser("picks"); s.add_argument("--day", help="YYYY-MM-DD (PT); default now")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "status":
            st = state(a.series)
            st["standing_ok"] = (standing_ok(a.series, None) or {}).get("id")
            if a.json:
                print(json.dumps(st, indent=1, ensure_ascii=False))
            else:
                print(f"{a.series}: gate {'OPEN' if st['open'] else 'closed'}, {st['count']}/{GRADUATE_AT} clean in a row"
                      f"{' (eligible: Sid can open it)' if st['eligible'] and not st['open'] else ''}"
                      f"{'' if st['allowed'] else ' (not a series that may post on its own)'}; "
                      f"standing OK in ledger: {st['standing_ok'] or 'none'}")
            return 0
        if a.cmd == "approve":
            out = approve(a.series, a.video, a.outcome, who=_who(), words=a.sid_said)
        elif a.cmd in ("reject", "pull", "stop"):
            who = a.who or ("agent" if fired() else "sid_typed")
            out = drop_back(a.series, a.video, a.cmd, why=a.why, who=who) if a.cmd != "stop" else \
                stop(a.series, a.video, why=a.why, who=who, queue_id=a.queue_id)
        elif a.cmd == "review":
            sha = None
            if a.master:
                from tools.posting import cloud_posting
                sha = cloud_posting.master_sha(spend_gate.PROJECTS / (a.project or a.video), a.master)
            out = review(a.series, a.video, a.verdict, reviewer=a.reviewer, maker=a.maker, master=a.master,
                         master_sha256=sha, report=a.report)
        elif a.cmd == "open":
            out = open_gate(a.series, who=_who(), words=a.sid_said)
        elif a.cmd == "close":
            out = close_gate(a.series, why=a.why, who="agent" if fired() else "sid_typed")
        else:
            from tools.research.ideas import idea_bank
            now = _dt.datetime.combine(_dt.date.fromisoformat(a.day), _dt.time(23, 59), PT) if a.day else None
            out = picks(idea_bank.state()[1], series=a.series, now=now)
    except Refused as exc:
        print(json.dumps({"ok": False, "refused": str(exc)}))
        return spend_gate.REFUSED_EXIT
    print(json.dumps({"ok": True, **out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
