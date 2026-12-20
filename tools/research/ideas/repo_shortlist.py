#!/usr/bin/env python3
"""Rank and vet public GitHub repos for Studio's Ideas tab. Preview is the default.

Run with --write --out-batch PATH to record the shortlist and prepare an additive
Studio Ideas batch. This command reads public GitHub and never sends the batch.
"""
from __future__ import annotations

import argparse
import fcntl
import html
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from tools.research.ideas import idea_bank, ideas_run
from tools.shared.io import atomic_write_json, parse_utc
from tools.shared.paths import engine_root
from tools.shared.venv import reexec_in_workspace_venv
from tools.shared.workspace_layout import creator_profile, resolve_layout

reexec_in_workspace_venv("yaml")
import yaml  # noqa: E402


def _creator_tz() -> ZoneInfo:
    return ZoneInfo(creator_profile()["timezone"])


def __getattr__(name: str):
    if name == "PT":
        return _creator_tz()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
GITHUB = "https://github.com"
API = "https://api.github.com"
JSON = "application/vnd.github+json"
RAW = "application/vnd.github.raw+json"
README_BYTES = 16_384
TARGET = 6
SEARCH_TOPICS = ("llm", "artificial-intelligence")
SERIES = "trending-repos"
# The two episode projects in the original series design predate its cloud clone.
PILOT_REPOS = {"frigadehq/yogurt", "mvanhorn/last30days-skill"}

REPO = re.compile(r"[a-z0-9][a-z0-9-]*/[a-z0-9_.-]+", re.I)
AI = re.compile(
    r"\b(?:ai|llms?|mcp|gpt|chatgpt|deepseek|claude|codex|whisper|qwen\d*|copilot|agentic|"
    r"machine learning|deep learning|language models?|neural networks?|diffusion models?|"
    r"model inference|text to speech|coding agents?|multi agent)\b"
)
POLICY = {
    "paid_plan_bypass": re.compile(
        r"\b(?:bypass|evad\w*|circumvent\w*|unlock\w*|remove\w*|unlimit\w*|get around)"
        r"\b[^.\n]{0,60}\b(?:rate limits?|rate limiter|usage caps?|quotas?|paywalls?|paid plans?|"
        r"subscriptions?|premium features?|free trials?)\b|"
        r"\b(?:rate limit|quota|paywall|subscription|paid plan)\s+(?:bypass|circumvention|unlocker)\b|"
        r"\b(?:premium access for free|free premium accounts|account rotation|"
        r"free\s+(?:chatgpt plus|claude max|cursor pro))\b"
    ),
    "piracy_or_game_recompilation": re.compile(
        r"\b(?:pirac\w*|pirated|warez|drm (?:bypass|remov\w*)|cracked (?:games?|software)|rom downloads?)\b|"
        r"\b(?:recompil\w*|decompil\w*)\b[^.\n]{0,55}\b(?:games?|roms?|n64|nintendo|playstation)\b|"
        r"\b(?:games?|roms?|n64|nintendo|playstation)\b[^.\n]{0,55}\b(?:recompil\w*|decompil\w*)\b"
    ),
    "security_bypass": re.compile(
        r"\b(?:credential (?:harvest\w*|dump\w*|steal\w*|stuff\w*)|infostealer|password crack\w*|"
        r"(?:steal\w*|extract\w*|dump\w*)[^.\n]{0,32}(?:session cookies|access tokens|credentials)|"
        r"(?:session cookie|session token|credential) (?:stealer|extractor|dumper)|"
        r"(?:auth(?:entication|orization)?|security|captcha|mfa|2fa|antivirus|jailbreak detection) bypass|"
        r"bypass\w*[^.\n]{0,32}(?:authentication|authorization|security controls?|captcha|mfa|2fa)|"
        r"bug hunt\w*|pentest\w*|penetration test\w*|red team(?:ing)?|exploit (?:development|framework))\b"
    ),
}
LICENCES = {
    "0BSD", "Apache-1.1", "Apache-2.0", "Artistic-2.0", "BSD-2-Clause", "BSD-3-Clause",
    "CC0-1.0", "ECL-2.0", "EPL-1.0", "EPL-2.0", "ISC", "MIT", "MIT-0", "MPL-2.0",
    "PostgreSQL", "Python-2.0", "Unlicense", "Zlib",
    *(f"{family}-{version}{suffix}" for family, versions in
      (("AGPL", ("3.0",)), ("GPL", ("2.0", "3.0")), ("LGPL", ("2.0", "2.1", "3.0")))
      for version in versions for suffix in ("", "-only", "-or-later")),
}
ISSUES = {
    "paid_plan_bypass": "Gets around a paid plan, quota or rate limit.",
    "piracy_or_game_recompilation": "Promotes piracy or recompiles a game.",
    "security_bypass": "Is a credential, security bypass or offensive security tool.",
    "covered": "Already has an episode project.",
    "not_ai": "No clear AI use in the repository metadata.",
    "no_licence": "GitHub did not identify a licence.",
    "licence_unverified": "The licence could not be verified as open source.",
    "suspicious_stars": "Unusual star activity within its first week.",
    "verification_unavailable": "Repository metadata or README was unavailable.",
    "inactive": "GitHub marks the repo as archived, disabled or a fork.",
    "no_description": "No clear description to put on an Ideas card.",
    "already_in_ideas": "This repo already has an Ideas record.",
    "below_cutoff": "Passed vetting but ranked below today's shortlist.",
}


def fetch_public(url: str, accept: str) -> str:
    request = Request(url, headers={"Accept": accept, "User-Agent": "content-agent-repo-shortlist"})
    limit = README_BYTES if accept == RAW else 2_000_000
    with urlopen(request, timeout=15) as response:
        body = response.read(limit + 1)
    if accept != RAW and len(body) > limit:
        raise ValueError("GitHub response exceeded the size limit")
    return body[:limit].decode("utf-8", errors="replace")


def trending_rows(page: str) -> dict[str, int]:
    rows = {}
    for article in re.findall(r'<article\b[^>]*class="[^"]*\bBox-row\b[^"]*"[^>]*>(.*?)</article>', page, re.S):
        heading = re.search(r'<h2\b[^>]*>.*?href="/([^"?#]+)"', article, re.S)
        if heading and REPO.fullmatch(heading[1]):
            stars = re.search(r"([\d,]+)\s+stars? today\b", article)
            rows[heading[1]] = int(stars[1].replace(",", "")) if stars else 0
    if not rows:
        raise ValueError("GitHub Trending had no readable daily rows")
    return rows


def repo_ref(value: str | None) -> str | None:
    text = (value or "").strip().removeprefix(GITHUB + "/")
    slug = "/".join(re.split(r"[/#?]", text)[:2]).removesuffix(".git")
    return slug.lower() if REPO.fullmatch(slug) else None


def covered_repos(root: Path, ideas: list[dict]) -> tuple[set[str], set[str]]:
    covered = set(PILOT_REPOS)
    legacy_names = set()
    by_id = {idea["idea"]: idea.get("source_ref") for idea in ideas}
    layout = resolve_layout()
    if layout.mode == "split" and root.resolve() == layout.workspace_root.resolve():
        hub = layout.workspace_root / "series/trending-repos.md"
        buckets = (layout.projects_dir, layout.archive_dir)
    else:
        ws = root / "workspace"
        hub = ws / "2-Areas/content-creation/series/trending-repos.md"
        buckets = (ws / "1-Projects", ws / "5-Archive")
    if hub.is_file():
        for line in hub.read_text(encoding="utf-8").splitlines():
            cells = line.strip().split("|")
            if len(cells) > 3 and "VID-" in cells[3]:
                repo = repo_ref(cells[2].strip().strip("`"))
                if repo:
                    covered.add(repo)

    for bucket in buckets:
        for path in bucket.glob("VID-*/content-manifest.yaml"):
            manifest = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            series = manifest.get("series") or {}
            idea_id = (manifest.get("editorial_intelligence") or {}).get("idea_id")
            explicit = [manifest.get("repo_url"), by_id.get(idea_id)]
            if series.get("id") == SERIES:
                explicit.extend([series.get("repo"), series.get("repo_url")])
            refs = {repo_ref(value) for value in explicit if isinstance(value, str)} - {None}
            covered.update(refs)
            if not refs and series.get("id") == SERIES and "-repo-" in path.parent.name:
                # Earlier episode manifests recorded the repo name only in the project id.
                legacy_names.add(path.parent.name.split("-repo-", 1)[1].lower())
    return covered, legacy_names


def discover(fetch, day: date) -> tuple[list[dict], list[dict], dict]:
    errors, omitted = {}, []
    recent = {}
    for topic in SEARCH_TOPICS:
        query = urlencode({"q": f"created:{day - timedelta(days=30)}..{day} stars:>=30 archived:false fork:false topic:{topic}",
                           "sort": "stars", "per_page": 15})
        try:
            answer = json.loads(fetch(f"{API}/search/repositories?{query}", JSON))
            items = answer.get("items")
            if not isinstance(items, list):
                raise ValueError("GitHub search had no results array")
            if answer.get("incomplete_results"):
                errors[f"search:{topic}"] = "GitHub reported incomplete results"
            for metadata in items:
                recent[metadata["id"]] = metadata
        except (OSError, ValueError, KeyError) as exc:
            errors[f"search:{topic}"] = str(exc)

    ranked_new = sorted(recent.values(), key=lambda row: (-row["stargazers_count"], row["full_name"].lower()))
    rows = {metadata["id"]: {"metadata": metadata, "new_rank": rank}
            for rank, metadata in enumerate(ranked_new, 1)}
    recent_by_name = {metadata["full_name"].lower(): metadata for metadata in ranked_new}
    try:
        daily = trending_rows(fetch(f"{GITHUB}/trending?since=daily", "text/html"))
    except (OSError, ValueError) as exc:
        daily = {}
        errors["trending"] = str(exc)

    for rank, (slug, stars) in enumerate(daily.items(), 1):
        try:
            metadata = recent_by_name.get(slug.lower()) or json.loads(fetch(f"{API}/repos/{slug}", JSON))
            if not isinstance(metadata, dict) or not REPO.fullmatch(metadata.get("full_name") or ""):
                raise ValueError("Missing canonical repository name")
            rows.setdefault(metadata["id"], {"metadata": metadata}).update(trend_rank=rank, stars_today=stars)
        except (OSError, ValueError, KeyError) as exc:
            omitted.append(exclusion(slug, "verification_unavailable"))
            errors.setdefault("trending:metadata", str(exc))
    return list(rows.values()), omitted, errors


def exclusion(repo: str, reason: str) -> dict:
    return {"repo": repo, "reason": reason, "detail": ISSUES[reason]}


def normalized(text: str) -> str:
    return re.sub(r"[-_–—]+", " ", text.lower())


def policy_reason(text: str) -> str | None:
    return next((reason for reason, pattern in POLICY.items() if pattern.search(normalized(text))), None)


def vet(row: dict, fetch, at: datetime) -> tuple[str | None, str | None]:
    metadata = row["metadata"]
    slug = metadata["full_name"]
    if metadata.get("archived") or metadata.get("disabled") or metadata.get("fork"):
        return "inactive", None
    description = html.unescape(metadata.get("description") or "")
    summary = " ".join(re.sub(r"<[^>]+>|https?://[^\s)]+", "", description).replace("|", "/").split()).strip(" .")
    topics = " ".join(metadata.get("topics") or [])
    text = f"{slug}\n{description}\n{topics}"
    if reason := policy_reason(text):
        return reason, None
    if not AI.search(normalized(text)):
        return "not_ai", None
    licence = (metadata.get("license") or {}).get("spdx_id")
    if not licence:
        return "no_licence", None
    if licence not in LICENCES:
        return "licence_unverified", None
    stars = metadata["stargazers_count"]
    age = at - parse_utc(metadata["created_at"])
    today = row.get("stars_today", 0)
    if age <= timedelta(days=7) and ((today >= 250 and today >= stars * 0.4)
                                    or (stars >= 1000 and metadata["forks_count"] < stars * 0.02)):
        return "suspicious_stars", None
    if not summary:
        return "no_description", None

    try:
        # The default README can be read without using the API's shared-IP quota.
        # GitHub's README endpoint still handles alternate names or locations.
        try:
            readme = fetch(f"https://raw.githubusercontent.com/{slug}/HEAD/README.md", RAW)
        except HTTPError as exc:
            if exc.code != 404:
                raise
            readme = fetch(f"{API}/repos/{slug}/readme", RAW)
        if not readme.strip():
            raise ValueError("Empty README")
    except (OSError, ValueError):
        return "verification_unavailable", None
    if reason := policy_reason(readme):
        return reason, None

    signal = f"{today:,} stars today" if today else f"{stars:,} stars"
    summary = summary.replace("—", "-")
    if len(summary) > 180:
        summary = summary[:177].rsplit(" ", 1)[0] + "…"
    punctuation = "" if summary.endswith((".", "!", "?", "。", "！", "？", "…")) else "."
    return None, f"{summary}{punctuation} It passed with a verified {licence} licence and {signal}."


def rank(row: dict) -> tuple:
    # Reciprocal ranks put both sources on the same scale and reward a repo seen on both.
    score = sum(1 / (10 + row[key]) for key in ("trend_rank", "new_rank") if key in row)
    return -score, -row["metadata"]["stargazers_count"], row["metadata"]["full_name"].lower()


def select(rows: list[dict], fetch, root: Path, at: datetime, write: bool) -> tuple[list[dict], list[dict], list[str], list[dict]]:
    day = at.date().isoformat()
    _, ideas = idea_bank.state()
    covered, legacy_names = covered_repos(root, ideas)
    existing = {idea["idea"]: idea for idea in ideas}
    refs = {repo_ref(idea.get("source_ref")) for idea in ideas}
    today = {idea["idea"] for idea in ideas if SERIES in idea["tags"] and idea["added"][:10] == day}
    slots = max(0, TARGET - len(today))
    cards, omitted, added = [], [], []
    for row in sorted(rows, key=rank):
        metadata = row["metadata"]
        slug = metadata["full_name"]
        idea_id = f"repo-shortlist-{metadata['id']}"
        if slug.lower() in covered or slug.lower().split("/", 1)[1] in legacy_names:
            omitted.append(exclusion(slug, "covered"))
            continue
        if idea_id not in today and (idea_id in existing or slug.lower() in refs):
            omitted.append(exclusion(slug, "already_in_ideas"))
            continue
        reason, line = vet(row, fetch, at)
        if reason:
            omitted.append(exclusion(slug, reason))
            continue
        if idea_id not in today and not slots:
            omitted.append(exclusion(slug, "below_cutoff"))
            continue

        sources = [name for key, name in (("trend_rank", "trending"), ("new_rank", "new-by-stars")) if key in row]
        cards.append({"repo": slug, "id": idea_id,
                      "line": existing[idea_id]["angle"] if idea_id in today else line, "sources": sources})
        if idea_id in today:
            continue
        slots -= 1
        if write:
            url = f"{GITHUB}/{slug}"
            idea_bank.append({"event": "idea", "idea": idea_id, "title": slug, "angle": line, "formats": ["short"],
                              "source": "research", "source_ref": url, "tags": [SERIES], "at": at.isoformat(timespec="seconds"),
                              "evidence": [{"kind": "outlier", "detail": "GitHub trend and repository metadata", "source": url}]})
            added.append(idea_id)

    # Use the existing Ideas page projection for the same body shape and pick states.
    writes = []
    if write:
        selected = {card["id"] for card in cards}
        _, ideas = idea_bank.state()
        page = {row["doc_id"]: row for row in ideas_run.page_rows(ideas) if row["doc_id"] in selected}
        for card in cards:
            doc_id = card["id"]
            if doc_id in page:
                data = {key: value for key, value in page[doc_id].items() if key != "doc_id"}
                writes.append({"op": "set", "collection": "ideas", "doc_id": doc_id, "data": data})
    return cards, omitted, added, writes


def run(fetch, root: Path, at: datetime, *, write: bool) -> tuple[dict, list[dict]]:
    at = at.astimezone(_creator_tz())
    rows, omitted, errors = discover(fetch, at.date())
    if write and rows:
        history = Path(idea_bank.HISTORY)
        history.parent.mkdir(parents=True, exist_ok=True)
        # Serialize same-checkout runs around the read and append, including when launched manually.
        with history.open("a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            cards, rejected, added, writes = select(rows, fetch, root, at, write=True)
    else:
        cards, rejected, added, writes = select(rows, fetch, root, at, write=False)
    return {"ok": bool(rows) or not errors, "day": at.date().isoformat(), "shortlist": cards, "added": added,
            "excluded": omitted + rejected, "source_errors": errors}, writes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="add vetted cards to the idea bank")
    parser.add_argument("--out-batch", type=Path, help="prepare an additive Studio Ideas batch (requires --write)")
    args = parser.parse_args()
    if args.out_batch and not args.write:
        parser.error("--out-batch requires --write")
    layout = resolve_layout()
    root = layout.workspace_root if layout.mode == "split" else engine_root()
    report, writes = run(fetch_public, root, datetime.now(_creator_tz()), write=args.write)
    if args.out_batch and report["ok"]:
        atomic_write_json(args.out_batch, writes, ensure_ascii=False)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
