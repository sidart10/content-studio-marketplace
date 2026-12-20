#!/usr/bin/env python3
"""One scorecard per video, to see whether the videos are getting better to make and to watch.

Four numbers, all from records the workspace already keeps:

  notes per round   Sid's notes in edit/notes-ledger.json divided by the review versions he left notes on
  rounds            how many review versions he left notes on (and the version he approved, from the manifest)
  critic agreement  when Sid chose between styleframes, did the motion critic prefer the same one
                    (assets/motion/*/critic.jsonl; picks he handed to the critic and picks with nothing to
                    choose between are counted apart, never as agreement)
  views vs usual    each post's views over the median of the same platform and form (studio_data.analytics)

    python3 -m tools.analytics.video_scorecard report [--json] [--video VID]
    python3 -m tools.analytics.video_scorecard save       # write ledgers/video-numbers.json (the nightly backup runs it)

`save` keeps one line of facts per video (cost and time from tools.analytics.video_costs, plus the scorecard) in
`ledgers/video-numbers.json`. The board's project cards and anything else that
wants a video's numbers read that file, so the cloud sees the same numbers as the Mac.

The trend compares the earlier half of the posted videos with the later half, by first post date. A video
with no record for a number shows none, never a zero.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.analytics import video_costs as vc  # noqa: E402
from tools.shared.workspace_layout import resolve_layout  # noqa: E402

VERSION = re.compile(r"v(\d+)")
APPROVED = re.compile(r"^\s+rough_cut:\s*[\"']?approved (\d{4}-\d{2}-\d{2})(.*)$", re.M)
HANDED_OVER = re.compile(r"critic'?s? picks?", re.I)


def workspace() -> Path:
    override = os.environ.get("SCORECARD_WORKSPACE")
    return Path(override) if override else resolve_layout().workspace_root


def project_folders() -> Dict[str, Path]:
    out: Dict[str, Path] = {}
    ws = workspace()
    for bucket in ("5-Archive", "archive", "1-Projects", "projects"):            # a live folder wins over an archived one
        folder = ws / bucket
        if folder.is_dir():
            out.update({p.name: p for p in folder.iterdir() if p.is_dir()})
    return out


def _number(version: Any) -> Optional[int]:
    found = VERSION.search(str(version or ""))
    return int(found.group(1)) if found else None


def notes(folder: Path) -> Optional[dict]:
    path = folder / "edit/notes-ledger.json"
    if not path.is_file():
        return None
    try:
        ledger = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    items = ledger.get("notes") or []
    noted = sorted({n.get("version") for n in items if n.get("version")})
    numbers = [_number(v) for v in list(ledger.get("versions") or {}) + noted + [n.get("fixed_in") for n in items]]
    numbers = [n for n in numbers if n is not None]
    by_status: Dict[str, int] = {}
    for note in items:
        by_status[note.get("status") or "open"] = by_status.get(note.get("status") or "open", 0) + 1
    return {"notes": len(items), "rounds": len(noted), "noted_versions": noted,
            "notes_per_round": round(len(items) / len(noted), 1) if noted else None,
            "open": by_status.get("open", 0), "last_version": max(numbers) if numbers else None}


def approval(folder: Path) -> Optional[dict]:
    path = folder / "content-manifest.yaml"
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    found = APPROVED.search(text)
    if not found:
        return None
    versions = [int(v) for v in VERSION.findall(found.group(2)[:160])]
    return {"date": found.group(1), "version": max(versions) if versions else None}


def critic(folder: Path) -> Optional[dict]:
    agreed = disagreed = handed = no_choice = unmatched = 0
    files = sorted((folder / "assets/motion").glob("*/critic.jsonl")) if (folder / "assets/motion").is_dir() else []
    for path in files:
        events = []
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
        judged = [e for e in events if e.get("event") == "judgement" and e.get("preference_id")]
        for pick in (e for e in events if e.get("event") == "sid_pick"):
            if not pick.get("over"):
                no_choice += 1
                continue
            if HANDED_OVER.search(pick.get("sid_said") or ""):
                handed += 1
                continue
            field = {pick.get("pick"), *pick["over"]}
            latest: Dict[frozenset, dict] = {}
            for event in judged:                       # the last judgement of each pair before he chose
                ids = {o.get("id") for o in (event.get("options") or {}).values()}
                if pick.get("pick") in ids and ids <= field and str(event.get("at")) <= str(pick.get("at")):
                    latest[frozenset(ids)] = event
            if not latest:
                unmatched += 1
            elif all(e["preference_id"] == pick.get("pick") for e in latest.values()):
                agreed += 1
            else:
                disagreed += 1
    if not (agreed or disagreed or handed or no_choice or unmatched):
        return None
    real = agreed + disagreed
    return {"picks": real, "agreed": agreed, "agreement": round(agreed / real, 2) if real else None,
            "handed_to_critic": handed, "no_choice": no_choice, "no_judgement": unmatched}


def views_by_video() -> Dict[str, dict]:
    try:
        from tools.planning.calendar import studio_data
        posts = studio_data.analytics({}).get("posts") or []
    except Exception as error:                              # the scorecard still shows notes and picks
        print(f"video_scorecard: view numbers unreadable ({error})", file=sys.stderr)
        return {}
    out: Dict[str, dict] = {}
    for post in posts:
        if not post.get("vid") or post.get("views") is None:
            continue
        item = out.setdefault(post["vid"], {"views": 0, "posts": 0, "ratios": []})
        item["views"] += post["views"]
        item["posts"] += 1
        if post.get("x_usual") is not None:
            item["ratios"].append(post["x_usual"])
    return {vid: {"views": v["views"], "posts": v["posts"],
                  "x_usual": round(statistics.median(v["ratios"]), 2) if v["ratios"] else None,
                  "best_x_usual": max(v["ratios"]) if v["ratios"] else None} for vid, v in out.items()}


def _mid(values: Iterable[Optional[float]]) -> Optional[float]:
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 2) if values else None


def _summary(cards: List[dict]) -> dict:
    picks = sum((c.get("critic") or {}).get("picks", 0) for c in cards)
    agreed = sum((c.get("critic") or {}).get("agreed", 0) for c in cards)
    return {"videos": len(cards),
            "notes_per_round": _mid((c.get("notes") or {}).get("notes_per_round") for c in cards),
            "rounds": _mid((c.get("notes") or {}).get("rounds") for c in cards),
            "notes": _mid((c.get("notes") or {}).get("notes") for c in cards),
            "critic_picks": picks, "critic_agreement": round(agreed / picks, 2) if picks else None,
            "x_usual": _mid((c.get("views") or {}).get("x_usual") for c in cards)}


def build(views: Optional[Dict[str, dict]] = None, posts: Optional[Dict[str, str]] = None) -> dict:
    views = views_by_video() if views is None else views
    posts = vc.first_posts() if posts is None else posts
    cards: Dict[str, dict] = {}
    for name, folder in sorted(project_folders().items()):
        card = {"notes": notes(folder), "approved": approval(folder), "critic": critic(folder), "views": views.get(name)}
        if not any(card.values()):
            continue
        posted = posts.get(name)
        card.update({"title": vc.manifest_facts(folder)["title"], "first_post": posted[:10] if posted else None})
        cards[name] = card
    posted = sorted((c for c in cards.values() if c["first_post"]), key=lambda c: c["first_post"])
    half = len(posted) // 2
    trend = None
    if half >= 3:
        trend = {"earlier": {**_summary(posted[:half]), "from": posted[0]["first_post"], "to": posted[half - 1]["first_post"]},
                 "later": {**_summary(posted[half:]), "from": posted[half]["first_post"], "to": posted[-1]["first_post"]}}
    return {"videos": cards, "posted": _summary(posted), "trend": trend,
            "notes": ["Fewer notes per round and fewer rounds mean the cut needed less fixing.",
                      "Critic agreement counts only picks Sid made himself between two or more styleframes.",
                      "Views vs usual is the median over the video's posts of views divided by the usual for that "
                      "platform and form; 1.0 is a usual post."]}


def numbers_path() -> Path:
    return vc.ledger_path().with_name("video-numbers.json")


def snapshot(today: Optional[str] = None) -> dict:
    """Cost, time and scorecard per video, flat, from the usage ledger and the records (no transcript reading)."""
    import datetime
    cards = build()
    costs = vc.build_report(vc.ledger_rows())["videos"]
    videos: Dict[str, dict] = {}
    for name in sorted((set(cards["videos"]) | set(costs)) - {vc.WORKSPACE}):
        cost, card = costs.get(name) or {}, cards["videos"].get(name) or {}
        n, c, v, a = card.get("notes") or {}, card.get("critic") or {}, card.get("views") or {}, card.get("approved") or {}
        row = {"title": card.get("title") or cost.get("title"), "first_post": card.get("first_post") or cost.get("first_post"),
               "total_usd": cost.get("total_usd"), "token_usd": cost.get("token_usd"), "paid_usd": cost.get("paid_usd"),
               "tokens": cost.get("tokens_total"), "agent_hours": cost.get("agent_hours"), "sid_hours": cost.get("sid_hours"),
               "sid_messages": cost.get("sid_messages"), "calendar_days": cost.get("calendar_days"),
               "partial": cost.get("partial"), "notes": n.get("notes"), "rounds": n.get("rounds"),
               "notes_per_round": n.get("notes_per_round"), "open_notes": n.get("open"),
               "approved_version": a.get("version"), "approved_on": a.get("date"),
               "critic_picks": c.get("picks"), "critic_agreed": c.get("agreed"),
               "views": v.get("views"), "x_usual": v.get("x_usual")}
        videos[name] = {k: val for k, val in row.items() if val is not None}
    return {"as_of": today or datetime.date.today().isoformat(), "videos": videos, "posted": cards["posted"],
            "trend": cards["trend"],
            "about": "Written by tools.analytics.video_scorecard save. Dollars are API list price for the tokens used, "
                     "not a bill. Never hand-edit."}


def save() -> Path:
    path = numbers_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snapshot(), indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    return path


def saved() -> dict:
    try:
        return json.loads(numbers_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def line(numbers: Optional[dict]) -> Optional[str]:
    """One plain line of a video's numbers, for a board card or a status note. None when nothing is recorded."""
    if not numbers:
        return None
    bits = []
    if numbers.get("total_usd"):
        bits.append(f"about ${round(numbers['total_usd'])} of model use")
    if numbers.get("agent_hours"):
        bits.append(f"{round(numbers['agent_hours'])} h agent")
    if numbers.get("sid_hours"):
        bits.append(f"{numbers['sid_hours']} h Sid")
    if numbers.get("rounds"):
        bits.append(f"{numbers['notes']} note{'' if numbers['notes'] == 1 else 's'} in {numbers['rounds']} review round{'' if numbers['rounds'] == 1 else 's'}")
    if numbers.get("approved_version"):
        bits.append(f"approved at v{numbers['approved_version']:02d}")
    if numbers.get("x_usual") is not None:
        bits.append(f"{numbers['x_usual']}x usual views")
    return " · ".join(bits) or None


def _show(value: Any, suffix: str = "") -> str:
    return "-" if value is None else f"{value}{suffix}"


def print_report(report: dict, only: Optional[str]) -> None:
    print(f"{'first post':<11} {'notes':>5} {'rounds':>6} {'per round':>9} {'open':>4} {'approved':>8} {'critic':>8} {'views':>7}  video")
    rows = sorted(report["videos"].items(), key=lambda kv: (kv[1]["first_post"] or "9999", kv[0]))
    for name, card in rows:
        if only and only not in name:
            continue
        n, c, v, a = card["notes"] or {}, card["critic"] or {}, card["views"] or {}, card["approved"] or {}
        agreement = f"{c['agreed']}/{c['picks']}" if c.get("picks") else "-"
        approved = f"v{a['version']:02d}" if a.get("version") else ("yes" if a else "-")
        print(f"{card['first_post'] or 'not posted':<11} {_show(n.get('notes')):>5} {_show(n.get('rounds')):>6} "
              f"{_show(n.get('notes_per_round')):>9} {_show(n.get('open')):>4} {approved:>8} {agreement:>8} "
              f"{_show(v.get('x_usual'), 'x'):>7}  {card['title'] or name}")
    trend = report["trend"]
    if trend and not only:
        print("\nTrend, posted videos by first post date")
        for label in ("earlier", "later"):
            half = trend[label]
            agreement = _show(None if half["critic_agreement"] is None else round(half["critic_agreement"] * 100), "%")
            print(f"  {label:<8} {half['from']} to {half['to']}  {half['videos']} videos  notes per round "
                  f"{_show(half['notes_per_round'])}  rounds {_show(half['rounds'])}  critic agreed {agreement} of "
                  f"{half['critic_picks']} picks  views {_show(half['x_usual'], 'x usual')}")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    report = sub.add_parser("report", help="the scorecard per video and the trend")
    report.add_argument("--json", action="store_true")
    report.add_argument("--video")
    sub.add_parser("save", help="write ledgers/video-numbers.json")
    args = parser.parse_args(argv)
    if args.command == "save":
        path = save()
        print(json.dumps({"wrote": str(path), "videos": len(saved().get("videos") or {})}))
        return 0
    data = build()
    if args.json:
        if args.video:
            data = {k: v for k, v in data["videos"].items() if args.video in k}
        print(json.dumps(data, indent=1, ensure_ascii=False))
    else:
        print_report(data, args.video)
    return 0


if __name__ == "__main__":
    sys.exit(main())
