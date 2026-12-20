#!/usr/bin/env python3
"""Demand and gap for a topic: Google search volume and trend for its keywords, and the current top YouTube results
(title, channel, views, age) so a run can judge whether good, recent answers already exist.

Search volume is Google's, not YouTube's; it says whether people look for the topic at all, and the trend says
whether that is rising. The gap is a judgment from the YouTube results: few results, old ones, or ones that miss the
question. Runs through tools.shared.treg_client under the monthly cap (about $0.005 per topic).

    S=studio-plugin/skills/research-creator-content/scripts
    tools/workspace/with-secrets.sh python3 $S/check_demand.py --topic personal-agents --keywords "personal ai agent" "meta muse" \
        --youtube "personal ai agent explained" --out .state/treg-research/demand/personal-agents.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from typing import Any, Dict, List

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.io import atomic_write_json, iso  # noqa: E402
from tools.shared import treg_client  # noqa: E402
from tools.posting.shared.transport import active_transport  # noqa: E402

CALLER = "research-creator-content:check_demand"


def dicts(node: Any, need: tuple) -> List[Dict[str, Any]]:
    out = []
    if isinstance(node, dict):
        if all(k in node for k in need):
            return [node]
        for value in node.values():
            out += dicts(value, need)
    elif isinstance(node, list):
        for value in node:
            out += dicts(value, need)
    return out


def first(row: Dict[str, Any], *names: str) -> Any:
    return next((row[n] for n in names if row.get(n) not in (None, "")), None)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--topic", required=True)
    parser.add_argument("--keywords", nargs="+", required=True)
    parser.add_argument("--youtube", nargs="*", default=[])
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    if active_transport() == "direct":
        report: Dict[str, Any] = {
            "ok": True,
            "status": "skipped_transport_direct",
            "reason": "treg transport inactive (active_transport() == 'direct')",
            "topic": args.topic,
            "retrieved_at": iso(datetime.now(timezone.utc)),
            "volume": [],
            "trend": None,
            "youtube": {},
            "failures": [],
        }
        atomic_write_json(args.out, report, ensure_ascii=False)
        print(json.dumps({"ok": True, "status": "skipped_transport_direct", "topic": args.topic, "out": str(args.out)}))
        return 0
    report: Dict[str, Any] = {"topic": args.topic, "retrieved_at": iso(datetime.now(timezone.utc)), "volume": [], "trend": None,
                              "youtube": {}, "failures": []}
    try:
        result = treg_client.call("treg.google.keywords.volume", caller=CALLER, data={"keywords": args.keywords})
        for row in dicts(result.output, ("keyword",)):
            report["volume"].append({"keyword": row["keyword"], "monthly_searches": first(row, "volume", "search_volume", "searchVolume"),
                                     "competition": first(row, "competition", "competition_level"), "cpc": first(row, "cpc")})
    except treg_client.TregError as exc:
        report["failures"].append({"step": "volume", "error": str(exc)[:200]})
    try:
        result = treg_client.call("treg.google.keywords.trends", caller=CALLER, data={"keywords": args.keywords[:5]})
        report["trend"] = result.output
    except treg_client.TregError as exc:
        report["failures"].append({"step": "trend", "error": str(exc)[:200]})
    for query in args.youtube:
        try:
            result = treg_client.call("treg.youtube.search.videos", caller=CALLER, data={"q": query})
            videos = []
            for row in dicts(result.output, ("title",))[:12]:
                videos.append({"title": row.get("title"), "channel": first(row, "channel", "channel_title", "author", "channelTitle"),
                               "views": first(row, "views", "view_count", "viewCount"), "published": first(row, "published", "published_time", "publishedTime", "published_at"),
                               "url": first(row, "url", "link")})
            report["youtube"][query] = videos
        except treg_client.TregError as exc:
            report["failures"].append({"step": f"youtube:{query}", "error": str(exc)[:200]})
    atomic_write_json(args.out, report, ensure_ascii=False)
    print(json.dumps({"ok": True, "topic": args.topic, "keywords": len(report["volume"]), "youtube_queries": len(report["youtube"]),
                      "failures": len(report["failures"])}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
