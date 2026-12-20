"""Check GitHub repos linked by attached, active DM offers (#75).

Run from the checkout with tools/workspace/with-secrets.sh python3 -m tools.posting.repo_watch.
The watcher pauses offers and asks Studio for a ping. It never touches a post or sends an offer.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from functools import cache
from pathlib import Path
from typing import Callable, Iterator
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from tools.planning.calendar import studio_push
from tools.posting.platforms.instagram import comment_dm
from tools.posting.shared import dm_offer
from tools.shared.io import atomic_write_json, now_utc_z
from tools.shared.paths import workspace_root

GITHUB = "https://api.github.com"
STATE = "2-Areas/content-creation/ledgers/repo-watch.json"
OFFER_FILES = ("1-Projects/*/publish/social/dm-offer.md", "5-Archive/*/publish/social/dm-offer.md")
NOT_A_REPO = {"advisories", "apps", "collections", "features", "marketplace", "orgs", "settings",
              "sponsors", "topics", "users"}
PAUSE_NOTE = re.compile(r"repo watch #75 \[(broke:[0-9a-f]{12})\] (.+)")
LINK_CHECK_NOTE = re.compile(r"paused: the link failed its daily check \(failing (404|410)\)")
REPO_PATH = re.compile(r"/([a-z0-9-]+)/([a-z0-9_.-]+)(?:/.*)?", re.I)
GHSA_ID = re.compile(r"GHSA-[\da-z]{4}-[\da-z]{4}-[\da-z]{4}", re.I)


class WatchError(RuntimeError):
    pass


def github_repo(url: str) -> str | None:
    parts = urlsplit(url)
    if (parts.scheme, parts.netloc.lower()) not in (("https", "github.com"), ("https", "www.github.com")):
        return None
    match = REPO_PATH.fullmatch(parts.path)
    if match and match[1].lower() not in NOT_A_REPO:
        name = match[2].lower().removesuffix(".git")
        if name and name not in (".", ".."):
            return f"{match[1].lower()}/{name}"
    return None


def github_get(url: str) -> tuple[dict | list, str]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "content-agent-repo-watch",
               "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(Request(url, headers=headers), timeout=20) as response:
            return json.load(response), response.headers.get("Link", "")
    except HTTPError as exc:
        exc.close()
        raise


def github_items(path: str, **query: str) -> Iterator[dict]:
    url = f"{GITHUB}{path}?{urlencode({**query, 'per_page': 100})}"
    while url:
        items, links = github_get(url)
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise WatchError(f"GitHub returned an unexpected response for {path}")
        yield from items
        next_link = re.search(r'<([^>]+)>;\s*rel="next"', links)
        url = next_link[1] if next_link else ""
        if url and (urlsplit(url).scheme, urlsplit(url).netloc) != ("https", "api.github.com"):
            raise WatchError(f"GitHub returned an unexpected pagination link for {path}")


def evidence_id(advisory: dict) -> str | None:
    value = advisory.get("ghsa_id") or ""
    if GHSA_ID.fullmatch(value) and not advisory.get("withdrawn_at"):
        return value
    return None


def repository_advisory(repo: str) -> str | None:
    for advisory in github_items(f"/repos/{repo}/security-advisories", state="published"):
        if advisory.get("state") == "published" and (identifier := evidence_id(advisory)):
            return f"GitHub security advisory {identifier}"
    return None


def repository_malware(repo: str) -> str | None:
    for issue in github_items(f"/repos/{repo}/issues", state="open", labels="malware"):
        # The issues endpoint also returns pull requests.
        if "pull_request" not in issue and isinstance(issue.get("number"), int):
            return f"There's a malware report in GitHub issue #{issue['number']}"
    return None


def package_malware(repo: str) -> str | None:
    names = {repo, f"github.com/{repo}"}
    for advisory in github_items("/advisories", type="malware", affects=",".join(sorted(names))):
        identifier = evidence_id(advisory)
        if advisory.get("type") != "malware" or not identifier:
            continue
        source = advisory.get("source_code_location")
        packages = {v["package"]["name"].lower() for v in advisory.get("vulnerabilities", []) if v.get("package")}
        if github_repo(source or "") == repo or (not source and names & packages):
            return f"GitHub malware report {identifier}"
    return None


def recent_malware() -> tuple[dict[str, str], str | None]:
    """Index recent official reports by source repo, including packages with unrelated names."""
    since = (datetime.now(timezone.utc).date() - timedelta(days=7)).isoformat()
    reports = {}
    try:
        for advisory in github_items("/advisories", type="malware", updated=f">={since}"):
            repo = github_repo(advisory.get("source_code_location") or "")
            identifier = evidence_id(advisory)
            if repo and identifier and advisory.get("type") == "malware":
                reports.setdefault(repo, f"GitHub malware report {identifier}")
    except (OSError, ValueError, WatchError) as exc:
        return reports, f"recent GitHub malware reports: {exc}"
    return reports, None


def inspect(
    repo: str, licences: dict, recent_reports: Callable[[], tuple[dict[str, str], str | None]]
) -> tuple[list[str], list[str]]:
    try:
        data, _ = github_get(f"{GITHUB}/repos/{repo}")
    except HTTPError as exc:
        if exc.code in (404, 410):
            return [f"GitHub returned HTTP {exc.code} for the repository"], []
        raise
    if not isinstance(data, dict) or not isinstance(data.get("archived"), bool) or "license" not in data:
        raise WatchError("GitHub repository response is missing archive or licence metadata")
    if data["archived"]:
        return ["GitHub marks the repository archived"], []
    # GitHub follows repository moves. Use the current location for the advisory endpoints.
    canonical = github_repo("https://github.com/" + data.get("full_name", "")) or repo
    licence = data["license"]
    current = licence.get("spdx_id") if isinstance(licence, dict) else None
    if licence is not None and (not isinstance(current, str) or not current.strip()):
        raise WatchError("GitHub repository response did not identify the licence")
    previous = licences.get(repo)
    if not current:
        reason = "GitHub no longer reports a licence" if previous else "GitHub reports no licence"
        return [reason], []
    if previous and previous != current:
        return [f"The licence changed from {previous} to {current}"], []
    licences.setdefault(repo, current)

    reports, error = recent_reports()
    malware = reports.get(canonical) or reports.get(repo)
    reasons, errors = ([malware] if malware else []), ([error] if error else [])
    checks = [repository_advisory]
    if not malware:
        checks.append(package_malware)
    if data.get("has_issues") is not False:
        checks.append(repository_malware)
    for check in checks:
        try:
            reason = check(canonical)
        except (OSError, ValueError, WatchError) as exc:
            errors.append(f"{check.__name__}: {exc}")
        else:
            if reason:
                reasons.append(reason)
    return reasons, errors


def has_post(offer: dict) -> bool:
    legs = offer.get("legs") or {}
    return any(leg.get("active") and leg.get(key)
               for platform, key in (("instagram", "media_id"), ("x_youtube", "post_id"))
               for leg in legs.get(platform, []))


def record_pause(path: Path, repo: str, event: str, reason: str) -> None:
    if f"({event})" in path.read_text(encoding="utf-8"):
        return
    reason = " ".join(reason.split())
    with path.open("a", encoding="utf-8") as out:
        out.write(f"\n- {now_utc_z()[:10]}: Repo watch flagged `{repo}` for a pause. {reason}. ({event})\n")


def alert(path: Path, repo: str, offer: dict, event: str, reason: str, notified: dict, report: dict) -> None:
    key = str(offer["id"])
    if notified.get(key) == event:
        return
    record_pause(path, repo, event, reason)
    ping = studio_push.ping("broke", f"DM offer paused for {repo}", id=event, url="/#/published",
                            body=f"The offer for {repo} is paused. {reason}. Deleting the post is your call.")
    _, response = studio_push.send(ping)
    if not response.get("ok"):
        raise WatchError(f"Studio ping failed: {response.get('error', 'no acknowledgement')}")
    notified[key] = event
    report["pinged"] += not response.get("duplicate")
    if response.get("fallback"):
        report["warnings"].append(f"{repo}: Studio accepted the ping but no phone received it")


def event_id(repo: str, offer: dict) -> str:
    return studio_push.stable_id("broke", "repo-watch", repo, str(offer["id"]), str(offer["updated_at"]))


def pause_and_alert(path: Path, repo: str, offer: dict, reason: str, notified: dict, report: dict) -> None:
    current = comment_dm.call("GET", f"/offers/{offer['id']}")["offer"]
    if github_repo(current["link"]) != repo or not has_post(current):
        raise WatchError("offer changed during the check; no pause sent")
    if current["status"] == "paused" and LINK_CHECK_NOTE.fullmatch(current.get("status_note") or ""):
        alert(path, repo, current, event_id(repo, current), reason, notified, report)
        return
    if current["status"] != "active" or current["updated_at"] != offer["updated_at"]:
        raise WatchError("offer changed during the check; no pause sent")

    event = event_id(repo, current)
    record_pause(path, repo, event, reason)
    paused = comment_dm.pause_offer(current["id"], f"repo watch #75 [{event}] {reason}")
    if paused.get("status") != "paused":
        raise WatchError("Worker did not confirm the pause")
    report["paused"] += 1
    alert(path, repo, paused, event, reason, notified, report)


def run(workspace: Path) -> dict:
    report = {"checked": 0, "paused": 0, "pinged": 0, "errors": [], "warnings": []}
    candidates = {}
    for path in sorted(p for pattern in OFFER_FILES for p in workspace.glob(pattern)):
        try:
            if not path.resolve().is_relative_to(workspace.resolve()):
                raise WatchError("offer file points outside the workspace")
            offer = dm_offer.load(path)
            repo = github_repo(offer["link"])
        except (OSError, ValueError, WatchError) as exc:
            report["errors"].append(f"{path}: {exc}")
            continue
        if repo:
            candidates[offer["slug"]] = (path, repo)
    if not candidates:
        report["skipped"] = "no GitHub repo offer files"
        return report

    state_path = workspace / STATE
    try:
        state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
        offers = comment_dm.call("GET", "/offers")["offers"]
    except (OSError, ValueError, comment_dm.CommentDMError) as exc:
        report["errors"].append(str(exc))
        return report

    before = json.dumps(state, sort_keys=True)
    licences, notified = state.setdefault("licences", {}), state.setdefault("notified", {})
    recent_reports = cache(recent_malware)
    checks = {}
    for offer in offers:
        pair = candidates.get(offer["slug"])
        if pair is None:
            continue
        path, repo = pair
        status, note = offer["status"], offer.get("status_note") or ""
        watch_note = PAUSE_NOTE.fullmatch(note) if status == "paused" else None
        link_note = LINK_CHECK_NOTE.fullmatch(note) if status == "paused" else None
        if status != "active" and not (watch_note or link_note):
            continue
        if not watch_note and not has_post(offer):
            continue
        try:
            if github_repo(offer["link"]) != repo:
                raise WatchError("the Worker link and the offer file name different repositories")
            if watch_note:
                alert(path, repo, offer, watch_note[1], watch_note[2], notified, report)
                continue
            if link_note and notified.get(str(offer["id"])) == event_id(repo, offer):
                continue
            if repo not in checks:
                try:
                    checks[repo] = inspect(repo, licences, recent_reports)
                except (OSError, ValueError, WatchError) as exc:
                    checks[repo] = ([], [str(exc)])
                report["checked"] += 1
                report["errors"].extend(f"{repo}: {error}" for error in checks[repo][1])
            reasons, _ = checks[repo]
            if reasons:
                reason = ". ".join(reasons)
                if link_note:
                    alert(path, repo, offer, event_id(repo, offer), reason, notified, report)
                else:
                    pause_and_alert(path, repo, offer, reason, notified, report)
        except (OSError, ValueError, WatchError, comment_dm.CommentDMError) as exc:
            report["errors"].append(f"{repo}, offer #{offer['id']}: {exc}")

    if before != json.dumps(state, sort_keys=True) and (licences or notified):
        try:
            atomic_write_json(state_path, state)
        except OSError as exc:
            report["errors"].append(f"could not save repo watch records: {exc}")
    if not checks and not report["pinged"] and not report["errors"]:
        report["skipped"] = "no active posted repo offers or pending alerts"
    return report


def main() -> int:
    try:
        comment_dm.token()
    except comment_dm.CommentDMError:
        # Pausing an offer needs the DM Worker's token, which lives only in the Mac's Keychain. A cloud run has none
        # (2026-11-27), so it skips; the Mac's hourly post queue runs this watch.
        print(json.dumps({"skipped": "no DM Worker token here; the Mac's hourly post queue runs the repo watch",
                          "errors": []}))
        return 0
    report = run(workspace_root())
    print(json.dumps(report))
    return int(bool(report["errors"]))


if __name__ == "__main__":
    sys.exit(main())
