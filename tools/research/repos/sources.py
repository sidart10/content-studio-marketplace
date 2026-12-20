"""Read a repo and its public conversation: GitHub (read-only `gh api`), Hacker News, Reddit, and X by import.

Every reader takes an injectable fetch so the fixture replays recorded answers with no network. Nothing here posts,
stars, comments or calls a paid provider. X search is paid (treg `anyapi.x.search.posts`) and is left as an
interface: pass posts collected elsewhere, with Sid's OK, through `--x-posts`.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

UA = "content-agent-repo-research/1"
MANIFESTS = ("package.json", "pyproject.toml", "setup.py", "requirements.txt", "Cargo.toml", "go.mod", "Package.swift")
REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+$")
MAX_TARBALL_BYTES = 150 * 1024**2


# ---------------------------------------------------------------- GitHub (read-only gh api)

def gh_api(path: str, accept: str = "application/vnd.github+json", binary: bool = False):
    """GET only: no -X, -f or -F is ever passed, so gh cannot write."""
    if path.startswith("-") or " " in path:
        raise ValueError(f"refusing odd gh api path {path!r}")
    proc = subprocess.run(["gh", "api", "-H", f"Accept: {accept}", path], capture_output=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"gh api {path}: {proc.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return proc.stdout if binary else proc.stdout.decode("utf-8", "replace")


@dataclass
class RepoFacts:
    repo: str
    meta: dict = field(default_factory=dict)
    readme: str = ""
    licence: dict = field(default_factory=dict)
    releases: list = field(default_factory=list)
    issues: list = field(default_factory=list)
    contributors: list = field(default_factory=list)
    commit: dict = field(default_factory=dict)
    tree: list = field(default_factory=list)
    files: dict = field(default_factory=dict)
    advisories: list | None = None
    errors: list = field(default_factory=list)
    calls: int = 0


def read_github(repo: str, api: Callable = gh_api) -> RepoFacts:
    if not REPO_RE.match(repo):
        raise ValueError(f"not an owner/name repo: {repo!r}")
    facts = RepoFacts(repo)

    def get(path, **kw):
        facts.calls += 1
        try:
            value = api(path, **kw)
            return json.loads(value) if isinstance(value, str) and kw.get("accept") is None else value
        except (RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
            facts.errors.append({"path": path, "error": str(exc)[:200]})
            return None

    facts.meta = get(f"repos/{repo}") or {}
    branch = facts.meta.get("default_branch") or "main"
    facts.readme = get(f"repos/{repo}/readme", accept="application/vnd.github.raw+json") or ""
    facts.licence = get(f"repos/{repo}/license") or {}
    facts.licence.pop("content", None)
    facts.releases = get(f"repos/{repo}/releases?per_page=20") or []
    facts.issues = get(f"repos/{repo}/issues?state=all&per_page=100&sort=comments&direction=desc") or []
    facts.contributors = get(f"repos/{repo}/contributors?per_page=10") or []
    commit = get(f"repos/{repo}/commits/{branch}") or {}
    facts.commit = {"sha": commit.get("sha", ""), "date": ((commit.get("commit") or {}).get("committer") or {}).get("date", "")}
    tree = get(f"repos/{repo}/git/trees/{facts.commit['sha'] or branch}?recursive=1") or {}
    facts.tree = [t["path"] for t in tree.get("tree", []) if t.get("type") == "blob"][:20000]
    for name in MANIFESTS:
        if name in facts.tree:
            body = get(f"repos/{repo}/contents/{name}?ref={facts.commit['sha'] or branch}",
                       accept="application/vnd.github.raw+json")
            if isinstance(body, str):
                facts.files[name] = body[:200_000]
    advisories = get(f"repos/{repo}/security-advisories")
    facts.advisories = advisories if isinstance(advisories, list) else None
    return facts


def download_tarball(repo: str, sha: str, size_kb: int, api: Callable = gh_api) -> bytes:
    if size_kb * 1024 > MAX_TARBALL_BYTES:
        raise RuntimeError(f"repo is {size_kb // 1024} MB, over the {MAX_TARBALL_BYTES // 1024**2} MB download cap")
    body = api(f"repos/{repo}/tarball/{sha}", accept="application/vnd.github+json", binary=True)
    if len(body) > MAX_TARBALL_BYTES:
        raise RuntimeError("tarball over the download cap")
    return body


# ---------------------------------------------------------------- public web (free, no keys)

def http_json(url: str, timeout: int = 20):
    request = Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read(5_000_000).decode("utf-8", "replace"))


def _text(value: str | None) -> str:
    value = re.sub(r"<p>", "\n", value or "")
    return html.unescape(re.sub(r"<[^>]+>", "", value)).strip()


def _iso(ts: float | int | None) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if ts else ""


@dataclass
class SourceResult:
    source: str
    status: str                # read, not_reachable, not_checked, imported
    items: list = field(default_factory=list)
    note: str = ""
    calls: int = 0


def hacker_news(repo: str, fetch: Callable = http_json, max_threads: int = 3) -> SourceResult:
    out = SourceResult("hacker_news", "read")
    base = "https://hn.algolia.com/api/v1"
    stories: dict[str, dict] = {}
    try:
        for params in ({"query": f"github.com/{repo}", "restrictSearchableAttributes": "url", "tags": "story"},
                       {"query": f'"{repo}"', "tags": "story"}):
            out.calls += 1
            for hit in (fetch(f"{base}/search?{urlencode(params)}") or {}).get("hits", []):
                stories[str(hit.get("objectID"))] = hit
        out.calls += 1
        quoted = urlencode({"query": f'"{repo}"', "tags": "comment"})
        comments = (fetch(f"{base}/search?{quoted}") or {}).get("hits", [])
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return SourceResult("hacker_news", "not_reachable", note=str(exc)[:200], calls=out.calls)
    for hit in sorted(stories.values(), key=lambda h: -(h.get("points") or 0)):
        sid = str(hit.get("objectID"))
        link = hit.get("url") or ""
        out.items.append({"source": "hacker_news", "kind": "story", "id": sid, "author": hit.get("author") or "",
                          "text": hit.get("title") or "", "points": hit.get("points") or 0, "link": link,
                          "links_repo": f"github.com/{repo}".lower() in link.lower(),
                          "comments": hit.get("num_comments") or 0, "created": hit.get("created_at") or "",
                          "url": f"https://news.ycombinator.com/item?id={sid}"})
    for hit in list(sorted(stories.values(), key=lambda h: -(h.get("points") or 0)))[:max_threads]:
        try:
            out.calls += 1
            thread = fetch(f"{base}/items/{hit.get('objectID')}") or {}
        except (HTTPError, URLError, TimeoutError, ValueError):
            continue
        stack = list(thread.get("children") or [])
        while stack:
            node = stack.pop()
            stack.extend(node.get("children") or [])
            if node.get("text"):
                out.items.append({"source": "hacker_news", "kind": "comment", "id": str(node.get("id")),
                                  "author": node.get("author") or "", "text": _text(node.get("text"))[:2000],
                                  "created": node.get("created_at") or "", "parent_story": str(hit.get("objectID")),
                                  "url": f"https://news.ycombinator.com/item?id={node.get('id')}"})
    seen = {i["id"] for i in out.items}
    for hit in comments:
        if str(hit.get("objectID")) not in seen:
            out.items.append({"source": "hacker_news", "kind": "comment", "id": str(hit.get("objectID")),
                              "author": hit.get("author") or "", "text": _text(hit.get("comment_text"))[:2000],
                              "created": hit.get("created_at") or "",
                              "url": f"https://news.ycombinator.com/item?id={hit.get('objectID')}"})
    return out


def reddit(repo: str, fetch: Callable = http_json, max_threads: int = 2) -> SourceResult:
    out = SourceResult("reddit", "read")
    posts: dict[str, dict] = {}
    try:
        for q in (f"url:github.com/{repo}", f'"{repo}"'):
            out.calls += 1
            body = fetch(f"https://www.reddit.com/search.json?{urlencode({'q': q, 'sort': 'relevance', 'limit': 50, 't': 'year'})}")
            for child in ((body or {}).get("data") or {}).get("children", []):
                d = child.get("data") or {}
                posts[d.get("id", "")] = d
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return SourceResult("reddit", "not_reachable", note=f"public JSON refused: {str(exc)[:160]}", calls=out.calls)
    for d in sorted(posts.values(), key=lambda d: -(d.get("score") or 0)):
        out.items.append({"source": "reddit", "kind": "post", "id": d.get("id"), "author": d.get("author") or "",
                          "subreddit": d.get("subreddit") or "", "text": f"{d.get('title') or ''}\n{d.get('selftext') or ''}".strip()[:2000],
                          "points": d.get("score") or 0, "comments": d.get("num_comments") or 0,
                          "created": _iso(d.get("created_utc")), "url": "https://www.reddit.com" + (d.get("permalink") or "")})
    for d in list(sorted(posts.values(), key=lambda d: -(d.get("num_comments") or 0)))[:max_threads]:
        if not d.get("num_comments"):
            continue
        try:
            out.calls += 1
            body = fetch(f"https://www.reddit.com/comments/{quote(d.get('id', ''))}.json?limit=50&depth=2")
        except (HTTPError, URLError, TimeoutError, ValueError):
            continue
        listing = body[1] if isinstance(body, list) and len(body) > 1 else {}
        stack = list((listing.get("data") or {}).get("children", []))
        while stack:
            c = (stack.pop().get("data") or {})
            replies = c.get("replies")
            if isinstance(replies, dict):
                stack.extend((replies.get("data") or {}).get("children", []))
            if c.get("body"):
                out.items.append({"source": "reddit", "kind": "comment", "id": c.get("id"), "author": c.get("author") or "",
                                  "subreddit": d.get("subreddit") or "", "text": c["body"][:2000], "points": c.get("score") or 0,
                                  "created": _iso(c.get("created_utc")), "url": "https://www.reddit.com" + (c.get("permalink") or "")})
    return out


def github_issues(facts: RepoFacts) -> SourceResult:
    maintainers = {(c.get("login") or "").lower() for c in facts.contributors[:5]}
    maintainers.add(facts.repo.split("/")[0].lower())
    out = SourceResult("github_issues", "read" if facts.issues or not facts.errors else "not_reachable")
    for issue in facts.issues:
        if "pull_request" in issue:
            continue
        author = (issue.get("user") or {}).get("login") or ""
        out.items.append({"source": "github_issues", "kind": "issue", "id": str(issue.get("number")), "author": author,
                          "maintainer": author.lower() in maintainers, "state": issue.get("state"),
                          "labels": [l.get("name") for l in issue.get("labels") or []],
                          "text": f"{issue.get('title') or ''}\n{(issue.get('body') or '')[:1500]}".strip(),
                          "comments": issue.get("comments") or 0, "created": issue.get("created_at") or "",
                          "url": issue.get("html_url") or ""})
    return out


class XSearch:
    """Interface for X search. The only working route in this repo is treg `anyapi.x.search.posts`, which is billed
    per call: it needs Sid's OK and `tools.shared.spend_gate` before it is wired here. Until then, `search` refuses."""

    paid = True
    endpoint = "anyapi.x.search.posts"

    def search(self, query: str) -> SourceResult:  # pragma: no cover - deliberately unwired
        raise PermissionError("X search is a paid treg call; collect posts with Sid's OK and pass --x-posts")


def x_from_file(rows: list[dict]) -> SourceResult:
    """Posts collected elsewhere (for example treg `anyapi.x.search.posts` run with Sid's OK)."""
    out = SourceResult("x", "imported", note="imported from a file; not collected by this step")
    for row in rows:
        author = (row.get("author") or row.get("handle") or row.get("username") or "").lstrip("@")
        created = row.get("created") or row.get("created_at") or row.get("createdUtc") or ""
        if isinstance(created, (int, float)) or str(created).isdigit():
            created = _iso(float(created))
        out.items.append({"source": "x", "kind": "post", "id": str(row.get("id") or ""), "author": author,
                          "text": row.get("text") or "", "points": row.get("likes") or 0,
                          "followers": row.get("followers"), "created": created,
                          "url": row.get("url") or (f"https://x.com/{author}/status/{row.get('id')}" if row.get("id") else "")})
    return out


def politely(fetch: Callable, pause: float = 1.0) -> Callable:
    def wrapped(url: str):
        time.sleep(pause)
        return fetch(url)
    return wrapped
