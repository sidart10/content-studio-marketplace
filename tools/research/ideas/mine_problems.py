#!/usr/bin/env python3
"""Mine what people ask and struggle with: YouTube comments on a topic's top videos, and Reddit posts for a search.

Keeps the words, never the people: no usernames, avatars or profile links are stored. Each row is flagged when it
reads as a question or a problem (a question mark, "how do I", "can't", "stuck", "anyone", "worth it"...), so a run
can count distinct people asking the same thing. Runs through tools.shared.treg_client under the monthly cap
(about $0.001 per video or search); run it through tools/workspace/with-secrets.sh.

    S=studio-plugin/skills/research-creator-content/scripts
    tools/workspace/with-secrets.sh python3 $S/mine_problems.py --topic reverse-engineering --videos URL [URL ...] \
        --reddit "reverse engineer app with claude" ["..."] --out .state/treg-research/problems/<topic>.json
"""

from __future__ import annotations

import argparse
import json
import re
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

CALLER = "research-creator-content:mine_problems"
ASKING = re.compile(r"\?|\bhow (do|can|would|to)\b|\bcan(no|')t\b|\bstuck\b|\bstruggl|\bconfus|\banyone\b|\bworth it\b|"
                    r"\bdoes (it|this) work\b|\bis it (safe|legal|possible)\b|\bwhat about\b|\bproblem\b|\bissue\b|\bhelp\b|"
                    r"\bwish\b|\bplease (make|do|explain)\b|\bexplain\b|\bdoesn'?t work\b|\bfail", re.I)


def texts(node: Any, keys=("text", "textDisplay", "textOriginal", "content", "body", "title", "selftext")) -> List[Dict[str, Any]]:
    """Find comment- or post-like dicts anywhere in a provider body; return their text and likes only."""
    found = []
    if isinstance(node, dict):
        text = next((node[k] for k in keys if isinstance(node.get(k), str) and len(node[k].strip()) > 15), None)
        if text:
            likes = next((node[k] for k in ("likes", "likeCount", "like_count", "score", "ups", "votes") if isinstance(node.get(k), (int, float))), None)
            found.append({"text": re.sub(r"\s+", " ", text).strip()[:600], "likes": likes,
                          "url": node.get("url") or node.get("permalink")})
        for value in node.values():
            if isinstance(value, (dict, list)):
                found += texts(value, keys)
    elif isinstance(node, list):
        for value in node:
            found += texts(value, keys)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--topic", required=True)
    parser.add_argument("--videos", nargs="*", default=[])
    parser.add_argument("--reddit", nargs="*", default=[])
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    if active_transport() == "direct":
        report = {
            "ok": True,
            "status": "skipped_transport_direct",
            "reason": "treg transport inactive (active_transport() == 'direct')",
            "topic": args.topic,
            "retrieved_at": iso(datetime.now(timezone.utc)),
            "rows": [],
            "failures": [],
        }
        atomic_write_json(args.out, report, ensure_ascii=False)
        print(json.dumps({"ok": True, "status": "skipped_transport_direct", "topic": args.topic, "out": str(args.out)}))
        return 0
    rows, failures = [], []
    for url in args.videos:
        try:
            video_id = re.search(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})", url)
            result = treg_client.call("treg.youtube.video.comments", caller=CALLER, data={"video_id": video_id.group(1) if video_id else url})
            comments = (result.output or {}).get("comments") if isinstance(result.output, dict) else None
            for c in comments or []:
                if c.get("pinned") or not isinstance(c.get("text"), str):
                    continue  # the creator's pinned link is not an audience voice
                rows.append({"source": "youtube-comments", "from": url, "text": re.sub(r"\s+", " ", c["text"]).strip()[:600],
                             "likes": c.get("likes"), "replies": c.get("replies"), "url": c.get("url")})
        except treg_client.BudgetError:
            raise
        except treg_client.TregError as exc:
            failures.append({"from": url, "error": str(exc)[:200]})
    for query in args.reddit:
        try:
            result = treg_client.call("tikhub.x.reddit-app-fetch-dynamic-search", caller=CALLER, method="GET",
                                      query={"query": query, "search_type": "post", "sort": "RELEVANCE", "need_format": "true"})
            children = ((result.body or {}).get("data") or {}).get("children") or []
            for child in children:
                post = child.get("post") if isinstance(child, dict) else None
                if not isinstance(post, dict) or not post.get("postTitle"):
                    continue
                body = post.get("content")
                body = body.get("markdown") if isinstance(body, dict) else (body if isinstance(body, str) else "")
                text = re.sub(r"\s+", " ", f"{post['postTitle']}. {body or ''}").strip()[:600]
                rows.append({"source": "reddit", "from": query, "text": text, "likes": post.get("score"),
                             "replies": post.get("commentCount"), "created": post.get("createdAt"),
                             "community": (post.get("subreddit") or {}).get("prefixedName"),
                             "url": "https://www.reddit.com" + post["permalink"] if post.get("permalink") else None})
        except treg_client.BudgetError:
            raise
        except treg_client.TregError as exc:
            failures.append({"from": query, "error": str(exc)[:200]})
    seen, unique = set(), []
    for row in rows:
        key = row["text"][:120].lower()
        if key not in seen:
            seen.add(key)
            row["asking"] = bool(ASKING.search(row["text"]))
            unique.append(row)
    atomic_write_json(args.out, {"topic": args.topic, "retrieved_at": iso(datetime.now(timezone.utc)), "rows": unique, "failures": failures}, ensure_ascii=False)
    print(json.dumps({"ok": True, "topic": args.topic, "rows": len(unique), "asking": sum(r["asking"] for r in unique), "failures": len(failures)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
