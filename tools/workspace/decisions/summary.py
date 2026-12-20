#!/usr/bin/env python3
"""The 09:00 decided-for-you card, the health summary and the Agent tab data file (#48).

    python3 -m tools.workspace.decisions.summary daily [--date YYYY-MM-DD] [--json]   # yesterday (PT) by default
    python3 -m tools.workspace.decisions.summary health [--json]
    python3 -m tools.workspace.decisions.summary agent-tab [--json]

Studio (#39) isn't built, so these are data files plus a terminal view: `daily` writes
`.state/decision-log/cards/daily-<date>.json` (the card's content) and `agent-tab` writes
`.state/decision-log/agent-tab.json` (what was decided for Sid, autonomy levels with their history, promotion
proposals, health). Studio's Agent tab and its 09:00 card read the same shapes later; the undo button calls
`python3 -m tools.workspace.decisions.log undo <id>` and an override calls `autonomy set` or `demote`.

The health summary reuses the routines check (`tools.workspace.routines.health`), the run log the run lock writes,
the capability report (`tools.workspace.studio_status.collect`, local only, no network) and the freshness of each
writer's file. Read-only apart from the two data files.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from tools.workspace.decisions import autonomy  # noqa: E402
from tools.workspace.decisions.log import PT, main_checkout, read_day, read_entries, state_dir  # noqa: E402

# writer -> (file under the main checkout, hours before it counts as stale)
FRESHNESS = {
    "decision log": (".state/decision-log/entries", 26),
    "routine runs": (".state/routines/runs.jsonl", 26),
    "recall catalog": (".state/okf/catalog.jsonl", 72),
    "post queue": (".state/posting/post-queue.lock", 72),
}


def _yesterday() -> str:
    return (datetime.now(PT).date() - timedelta(days=1)).isoformat()


def daily(day: str | None = None, base: Path | None = None) -> dict:
    day = day or _yesterday()
    rows = read_day(day, base)
    undone = {e.get("of") for e in read_entries(base=base) if e.get("kind") == "undo"}
    decided = [{"id": e["id"], "type": e.get("decision_type"), "level": e.get("level"), "what": e.get("words"),
                "why": e.get("why"), "at": e["at"], "undone": e["id"] in undone,
                "undo": f"python3 -m tools.workspace.decisions.log undo {e['id']}"}
               for e in rows if e.get("kind") == "decided" and e.get("level") == "report"]
    sid = [e for e in rows if e.get("counts_as_sid")]
    answers = [e for e in sid if e.get("kind") == "answer"]
    kinds = Counter(e["kind"] for e in rows)
    card = {
        "schema": 1, "date": day, "title": "Decided for you",
        "decided": decided,
        "logged_only": sum(1 for e in rows if e.get("kind") == "decided" and e.get("level") == "log"),
        "asks": kinds.get("ask", 0),
        "answers": len(answers),
        "approvals": sum(1 for e in answers if e.get("approval")),
        "fatigue_suspect": [{"at": e["at"], "type": e.get("decision_type"), "words": e.get("words"),
                             "asks_in_30min": e.get("asks_in_30min")} for e in answers if e.get("fatigue_suspect")],
        "corrections": [{"at": e["at"], "type": e.get("decision_type"), "words": e.get("words")}
                        for e in sid if e.get("kind") == "correction" or (e.get("kind") == "answer" and e.get("correction"))],
        "blocks": Counter(e.get("blocker") for e in rows if e.get("kind") == "block"),
        "status_pings": kinds.get("status_ping", 0),
        "relayed_not_counted": kinds.get("relayed", 0),
        "asks_by_type": Counter(e.get("decision_type") for e in rows if e.get("kind") == "ask"),
        "promotions_proposed": autonomy.proposals(read_entries(base=base)),
    }
    return card


def _age_hours(path: Path) -> float | None:
    try:
        if path.is_dir():
            mt = max((p.stat().st_mtime for p in path.iterdir()), default=None)
        else:
            mt = path.stat().st_mtime
    except OSError:
        return None
    return None if mt is None else round((datetime.now().timestamp() - mt) / 3600, 1)


def health(root: Path | None = None) -> dict:
    root = root or main_checkout()
    out: dict = {"checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    try:
        from tools.workspace.routines import health as routines_health
    except (ImportError, ModuleNotFoundError) as exc:  # noqa: BLE001 - report, never break the summary
        out["routines"] = {"passed": False, "error": str(exc)}
    else:
        try:
            out["routines"] = routines_health()
        except Exception as exc:  # noqa: BLE001 - report, never break the summary
            out["routines"] = {"passed": False, "error": str(exc)}
    runs: dict[str, dict] = {}
    try:
        cutoff = (datetime.now() - timedelta(days=7)).isoformat()
        for line in (root / ".state/routines/runs.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("at", "") < cutoff[:19]:
                continue
            row = runs.setdefault(r["routine"], {"started": 0, "done": 0, "skipped": 0, "last": None})
            res = r.get("result")
            row["started" if res == "started" else "done" if res == "done" else "skipped"] += 1
            row["last"] = r.get("at")
        for row in runs.values():
            row["unfinished"] = max(0, row["started"] - row["done"])
    except OSError:
        pass
    out["runs_7d"] = runs
    try:
        from tools.workspace.studio_status import collect
        caps = collect().get("capabilities", [])
        out["connections"] = {"by_status": Counter(c.get("status") for c in caps),
                              "needs_attention": [c["capability"] for c in caps
                                                  if c.get("status") not in ("configured", "retired", "fixture_tested")]}
    except Exception as exc:  # noqa: BLE001
        out["connections"] = {"error": str(exc)}
    fresh = {}
    for name, (rel, limit) in FRESHNESS.items():
        age = _age_hours(root / rel)
        fresh[name] = {"age_hours": age, "stale_after_hours": limit,
                       "state": "missing" if age is None else "stale" if age > limit else "fresh"}
    out["freshness"] = fresh
    out["red"] = [n for n, f in fresh.items() if f["state"] != "fresh"] + \
                 (["routines"] if not out["routines"].get("passed") else []) + \
                 [f"run unfinished: {r}" for r, row in runs.items() if row.get("unfinished")]
    return out


def agent_tab(base: Path | None = None, with_health: bool = True) -> dict:
    data = autonomy.load()
    entries = read_entries(days=7, base=base)
    undone = {e.get("of") for e in entries if e.get("kind") == "undo"}
    return {
        "schema": 1, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "decided_7d": [{"id": e["id"], "type": e.get("decision_type"), "level": e.get("level"), "what": e.get("words"),
                        "at": e["at"], "undone": e["id"] in undone} for e in entries if e.get("kind") == "decided"],
        "levels": {t: {"level": autonomy.level(t, data), "hard": row["hard"], "what": row["what"],
                       "history": row["history"][-5:]} for t, row in data["types"].items()},
        "levels_confirmed_by_sid": data.get("confirmed_by_sid"),
        "streaks": autonomy.streaks(read_entries(base=base)),
        "proposals": autonomy.proposals(read_entries(base=base), data),
        "health": health() if with_health else None,
    }


def _write(name: str, payload: dict, base: Path | None = None) -> Path:
    path = (base or state_dir()) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1, default=dict) + "\n", encoding="utf-8")
    return path


def print_daily(card: dict) -> None:
    print(f"Decided for you, {card['date']}")
    if not card["decided"]:
        print("  Nothing decided on its own (every type is still at ask).")
    for d in card["decided"]:
        print(f"  {'(undone) ' if d['undone'] else ''}{d['type']}: {d['what']}  [undo: {d['undo']}]")
    print(f"Asks {card['asks']}, answers {card['answers']} ({card['approvals']} yes), "
          f"fatigue-suspect {len(card['fatigue_suspect'])}, corrections {len(card['corrections'])}, "
          f"status pings {card['status_pings']}, blocks {sum(card['blocks'].values())}, "
          f"relayed (not counted) {card['relayed_not_counted']}")
    for p in card["promotions_proposed"]:
        print(f"  Proposal: {p['type']} -> {p['to']} after {p['streak']} yeses in a row")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("daily")
    s.add_argument("--date")
    s.add_argument("--json", action="store_true")
    for name in ("health", "agent-tab"):
        sub.add_parser(name).add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "daily":
        card = daily(a.date)
        path = _write(f"cards/daily-{card['date']}.json", card)
        if a.json:
            print(json.dumps(card, indent=1, default=dict))
        else:
            print_daily(card)
            print(f"(card data: {path})")
    elif a.cmd == "health":
        h = health()
        if a.json:
            print(json.dumps(h, indent=1, default=dict))
        else:
            print("RED: " + ", ".join(h["red"]) if h["red"] else "All writers fresh, routines in step.")
            for n, f in h["freshness"].items():
                print(f"  {n:15} {f['state']:8} {f['age_hours']} h")
            print(f"  connections: {dict(h['connections'].get('by_status', {}))}")
    else:
        tab = agent_tab()
        path = _write("agent-tab.json", tab)
        print(json.dumps(tab, indent=1, default=dict) if a.json else f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
