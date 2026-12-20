"""Comment to DM health: what on Sid's ig-comment-dm Worker needs him, in plain words, so a broken login is seen the
same day instead of four days later (YouTube's refresh token died 2026-11-20 and nobody noticed until 11-23).

    python3 -m tools.posting.shared.dm_health            # print problems (exit 1 when there are any)
    python3 -m tools.posting.shared.dm_health --cache    # also write .state/comment-dm/health.json for the brief

The session-start brief (tools.workspace.session_brief) reads the cache and refreshes it in the background when it is
older than CACHE_HOURS, so a session never waits on the network. Counts and platform states only: no handles or ids.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / ".state/comment-dm/health.json"
CACHE_HOURS = 6
# A live leg with no send this long after it attached is worth a look (nobody asked, or the leg is deaf).
QUIET_LEG_DAYS = 3


def problems(status: dict, offers: list[dict], now: float | None = None) -> list[str]:
    """Plain-language problems from the Worker's /status and /offers answers. Pure, so it is tested offline."""
    now = now or time.time()
    out: list[str] = []
    for acc in status.get("accounts") or []:
        if acc.get("needs_reconnect"):
            out.append(f"Instagram @{acc.get('username', '?')} needs reconnecting on the Worker's admin page "
                       "(link in 1Password); no Instagram offer sends until then.")
        exp = acc.get("token_expires_at")
        if exp and exp - now < 7 * 86400:
            out.append(f"Instagram @{acc.get('username', '?')}'s token expires within 7 days and hasn't refreshed.")
    yt = status.get("youtube") or {}
    if yt.get("configured") and yt.get("token_error"):
        out.append("YouTube: Google refused the Worker's login, so no YouTube replies go out. At the Mac, run "
                   "`tools/workspace/with-secrets.sh python3 -m tools.posting.platforms.youtube.comment_client "
                   "login --for worker` (it hands the new login straight to the Worker).")
    elif yt.get("configured"):
        errs = [l for l in yt.get("legs") or [] if l.get("last_error")]
        if errs:
            out.append(f"YouTube: {len(errs)} leg(s) failing their comment read: {errs[0]['last_error'][:140]}")
    if (yt.get("quota") or {}).get("held_until"):
        out.append("YouTube: calls are held until the daily quota resets (midnight Pacific).")
    x = status.get("x") or {}
    for key, what in (("paused_until", "every X call"), ("dm_paused_until", "X DMs")):
        if x.get(key) and x[key] > now:
            out.append(f"X: {what} held until {datetime.fromtimestamp(x[key]).astimezone():%b %d %H:%M} "
                       "(X refused the app's login or rate-limited it).")
    for o in offers:
        if o.get("status") == "paused" and o.get("status_note") and "daily check" in o["status_note"]:
            out.append(f"Offer #{o['id']} ({o.get('label')}) was paused by the Worker: {o['status_note']}")
        if o.get("status") == "active" and o.get("approval") != "approved":
            out.append(f"Offer #{o['id']} is live but its content no longer matches Sid's approval.")
    return out


def fetch() -> tuple[dict, list[dict]]:
    from tools.posting.platforms.instagram.comment_dm import call
    return call("GET", "/status"), call("GET", "/offers").get("offers", [])


def check(write_cache: bool = False) -> list[str]:
    try:
        found = problems(*fetch())
    except Exception as e:  # noqa: BLE001 - an unreachable Worker is itself the problem to report
        found = [f"Couldn't reach the comment-to-DM Worker: {str(e)[:160]}"]
    if write_cache:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp = CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "problems": found}), encoding="utf-8")
        tmp.replace(CACHE)
    return found


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dm_health", description=__doc__.split("\n\n")[0])
    p.add_argument("--cache", action="store_true", help="also write the cache the session brief reads")
    a = p.parse_args(argv)
    found = check(a.cache)
    print("\n".join(found) if found else "comment-to-DM: nothing needs Sid")
    return 1 if found else 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    raise SystemExit(main())
