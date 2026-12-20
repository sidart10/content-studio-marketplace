#!/usr/bin/env python3
"""Find watchlist creators' Instagram, TikTok, X, LinkedIn and Threads accounts from the links on
their own YouTube channel, through treg.

A link the creator lists on their verified YouTube channel is a verified profile URL
(`linked_from_youtube_channel`). Nothing is guessed: a platform with no link, or with two
different links, stays a coverage gap. Existing identities are never overwritten; a
conflicting link is reported for Sid to settle. TikTok accounts also get their sec_uid, which
the collector needs, so later runs do not look it up again.

Run through tools/workspace/with-secrets.sh (needs TREG_TOKEN). Costs about $0.0009 per creator, plus
$0.00035 per TikTok account. Without --apply it only reports what it found.

    tools/workspace/with-secrets.sh python3 -m tools.research.creators.resolve_creator_handles \
        --watchlist studio-plugin/skills/research-creator-content/assets/creator-watchlist.json \
        --report .state/treg-research/2026-10-17-handles.json [--apply] [--creators chase-ai,jeff-su]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from typing import Any, Dict, List, Optional

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.io import atomic_write_json, iso  # noqa: E402
from tools.shared import treg_client  # noqa: E402
from tools.posting.shared.transport import active_transport  # noqa: E402

CALLER = "research-creator-content/resolve_creator_handles"
VERIFICATION = "linked_from_youtube_channel"
TRUSTED = {"verified_on_platform", "owner_confirmed", "verified_from_authored_post", VERIFICATION}

# platform -> regex over the channel's raw profile JSON; group 1 is the handle or slug.
LINK_PATTERNS = {
    "instagram": re.compile(r"instagram\.com/([A-Za-z0-9_.]{1,30})/?(?=[\"?#\s/]|$)"),
    "tiktok": re.compile(r"tiktok\.com/@([A-Za-z0-9_.]{2,24})"),
    "x": re.compile(r"(?:twitter|x)\.com/([A-Za-z0-9_]{1,15})/?(?=[\"?#\s/]|$)"),
    "linkedin": re.compile(r"linkedin\.com/in/([A-Za-z0-9_-]{3,100})"),
    "threads": re.compile(r"threads\.(?:net|com)/@([A-Za-z0-9_.]{1,30})"),
}
NOT_PROFILES = {
    "instagram": {"p", "reel", "reels", "explore", "stories", "accounts", "tv"},
    "x": {"home", "share", "intent", "i", "search", "hashtag", "status"},
}


def profile_url(platform: str, handle: str) -> str:
    return {
        "instagram": f"https://www.instagram.com/{handle}/",
        "tiktok": f"https://www.tiktok.com/@{handle}",
        "x": f"https://x.com/{handle}",
        "linkedin": f"https://www.linkedin.com/in/{handle}/",
        "threads": f"https://www.threads.net/@{handle}",
    }[platform]


def handle_of(platform: str, entry: Dict[str, Any]) -> Optional[str]:
    """The handle or slug an existing watchlist entry points at, normalised for comparison."""
    raw = entry.get("handle") or ""
    if not raw and entry.get("url"):
        for match in LINK_PATTERNS[platform].finditer(entry["url"]):
            raw = match.group(1)
            break
    raw = raw.strip().lstrip("@").rstrip("/")
    return raw.lower() or None


def channel_links(body: Any) -> List[str]:
    """URLs from the channel's own links list only. Handles named in the description can be
    editors, sponsors or friends, so they never count. Raises when the answer has no links list
    (another provider served it), so a missing list is never read as "no accounts"."""
    rows = (body.get("raw") or {}).get("rows") if isinstance(body, dict) and isinstance(body.get("raw"), dict) else None
    rows = [row for row in rows or [] if isinstance(row, dict) and "links" in row]
    if not rows:
        served = (body.get("_treg") or {}).get("served_by") if isinstance(body, dict) else None
        raise treg_client.TregError(f"channel profile has no links list (served by {served}); rerun later")
    urls = []
    for row in rows:
        for link in row.get("links") or []:
            if isinstance(link, dict) and isinstance(link.get("url"), str):
                urls.append(link["url"])
    return urls


def links_from_profile(body: Any) -> Dict[str, List[str]]:
    text = "\n".join(channel_links(body))
    found: Dict[str, List[str]] = {}
    for platform, pattern in LINK_PATTERNS.items():
        handles = []
        for match in pattern.finditer(text):
            handle = match.group(1).rstrip(".")
            if handle.lower() in NOT_PROFILES.get(platform, set()):
                continue
            if handle.lower() not in [h.lower() for h in handles]:
                handles.append(handle)
        if handles:
            found[platform] = handles
    return found


def plan_creator(creator: Dict[str, Any], links: Dict[str, List[str]]) -> List[Dict[str, Any]]:
    existing = creator.get("platform_handles") or {}
    actions = []
    for platform in LINK_PATTERNS:
        candidates = links.get(platform, [])
        current = existing.get(platform)
        if not candidates:
            if not current:
                actions.append({"platform": platform, "action": "gap", "reason": "no link on the YouTube channel"})
            continue
        if len(candidates) > 1:
            actions.append({"platform": platform, "action": "ambiguous", "candidates": candidates,
                            "reason": "the channel links more than one account; Sid picks"})
            continue
        handle = candidates[0]
        if current:
            same = handle_of(platform, current) == handle.lower()
            trusted = current.get("verification") in TRUSTED
            if same and trusted:
                actions.append({"platform": platform, "action": "already_verified", "handle": handle})
            elif same:
                actions.append({"platform": platform, "action": "upgrade", "handle": handle,
                                "from": current.get("verification")})
            else:
                actions.append({"platform": platform, "action": "conflict", "handle": handle,
                                "watchlist": current.get("handle") or current.get("url"),
                                "reason": "the channel links a different account than the watchlist; not changed"})
        else:
            actions.append({"platform": platform, "action": "add", "handle": handle})
    return actions


def apply_actions(creator: Dict[str, Any], actions: List[Dict[str, Any]], channel_id: str, now: str) -> int:
    handles = creator.setdefault("platform_handles", {})
    changed = 0
    for action in actions:
        if action["action"] not in {"add", "upgrade"}:
            continue
        platform, handle = action["platform"], action["handle"]
        entry = handles.get(platform, {})
        entry.update({
            "handle": handle if platform == "linkedin" else f"@{handle}",
            "url": profile_url(platform, handle),
            "verification": VERIFICATION,
            "verified_at": now,
            "verified_from": f"https://www.youtube.com/channel/{channel_id}",
        })
        if action.get("sec_uid"):
            entry["platform_creator_id"] = action["sec_uid"]
        handles[platform] = entry
        if platform == "instagram" and not creator.get("instagram_handle"):
            creator["instagram_handle"] = f"@{handle}"
        changed += 1
    return changed


def tiktok_sec_uid(handle: str) -> Optional[str]:
    result = treg_client.call("treg.tiktok.user.profile", caller=CALLER, data={"username": handle})
    output = result.output if isinstance(result.output, dict) else {}
    return output.get("sec_uid") or None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--watchlist", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--apply", action="store_true", help="write add/upgrade actions into the watchlist")
    parser.add_argument("--creators", help="comma-separated creator_ids; default every active creator")
    parser.add_argument("--profile-json", type=Path, help="offline: a {creator_id: raw profile body} file instead of calling treg")
    args = parser.parse_args(argv)
    if not args.profile_json and active_transport() == "direct":
        report: Dict[str, Any] = {
            "ok": True,
            "status": "skipped_transport_direct",
            "reason": "treg transport inactive (active_transport() == 'direct')",
            "generated_at": iso(datetime.now(timezone.utc)),
            "applied": False,
            "creators": [],
            "failures": [],
        }
        atomic_write_json(args.report, report)
        print(json.dumps({"ok": True, "status": "skipped_transport_direct", "report": str(args.report)}))
        return 0

    watchlist = json.loads(args.watchlist.read_text(encoding="utf-8"))
    wanted = set(args.creators.split(",")) if args.creators else None
    offline = json.loads(args.profile_json.read_text(encoding="utf-8")) if args.profile_json else None
    now = iso(datetime.now(timezone.utc))
    report: Dict[str, Any] = {"generated_at": now, "applied": bool(args.apply), "creators": [], "failures": []}
    changed = 0
    for creator in watchlist.get("creators", []):
        if not creator.get("active") or (wanted and creator["creator_id"] not in wanted):
            continue
        channel_id = creator.get("youtube_channel_id")
        if not channel_id:
            report["failures"].append({"creator_id": creator["creator_id"], "error": "no youtube_channel_id"})
            continue
        try:
            if offline is not None:
                body = offline.get(creator["creator_id"], {})
            else:
                body = treg_client.call("treg.youtube.channel.profile", caller=CALLER, data={"channel_id": channel_id}).body
            actions = plan_creator(creator, links_from_profile(body))
            for action in actions:
                if action["platform"] == "tiktok" and action["action"] in {"add", "upgrade"} and offline is None:
                    action["sec_uid"] = tiktok_sec_uid(action["handle"])
            if args.apply:
                changed += apply_actions(creator, actions, channel_id, now)
            report["creators"].append({"creator_id": creator["creator_id"], "display_name": creator["display_name"], "actions": actions})
        except treg_client.BudgetError:
            raise
        except treg_client.TregError as exc:
            report["failures"].append({"creator_id": creator["creator_id"], "error": str(exc), "call_id": exc.call_id})

    if args.apply and changed:
        watchlist["updated_at"] = now[:10]
        args.watchlist.write_text(json.dumps(watchlist, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report["watchlist_changes"] = changed
    atomic_write_json(args.report, report)
    counts: Dict[str, int] = {}
    for row in report["creators"]:
        for action in row["actions"]:
            counts[action["action"]] = counts.get(action["action"], 0) + 1
    print(json.dumps({"ok": not report["failures"], "report": str(args.report), "actions": counts,
                      "watchlist_changes": changed, "failures": len(report["failures"])}, sort_keys=True))
    return 0 if report["creators"] else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except treg_client.BudgetError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        sys.exit(3)
