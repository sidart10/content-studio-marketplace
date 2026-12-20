"""Write the repo evidence brief and its claim ledger.

Claim ledger rows use the field names of `short-script.json` `claims` (write-short-script, validated by
`tools.writing.scripts.validate_short_script`), so the scriptwriter can copy a row and add its beat. Each row adds
`evidence`, one of:

- seen_running   - observed in this step's sandbox run (an agent's run, never Sid's: tested_by_sid stays false);
- stated_by_docs - the repo's README, licence or GitHub's own metadata says so;
- said_by_others - a named third party said it (Hacker News, Reddit, X, an issue).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

EVIDENCE = ("seen_running", "stated_by_docs", "said_by_others")
TAG = {"seen_running": "SEEN RUNNING", "stated_by_docs": "STATED BY DOCS", "said_by_others": "SAID BY OTHERS"}
BADGE = re.compile(r"^\s*(\[!\[|!\[|<img|<p|<div|<a |<h\d|</|\||<br|<picture|<source)", re.I)
INSTALL = re.compile(r"^\s*\$?\s*((?:pip|pipx|uv|uvx) (?:tool )?install \S+|npm (?:i|install) (?:-g )?\S+|npx \S+|"
                     r"brew install \S+|cargo install \S+|go install \S+)", re.M)


def claim(cid: str, text: str, evidence: str, source_url: str, basis: str, brief_ids: list[str] | None = None,
          extra: dict | None = None) -> dict:
    assert evidence in EVIDENCE, evidence
    row = {
        "id": cid, "text": text, "evidence": evidence, "basis": basis, "source_url": source_url,
        "tested_by_sid": False, "test_evidence": "", "verified_from": "", "attribution_in_script": False,
        "credited_on_screen": False, "screen_credit": "",
        "evidence_brief_ids": brief_ids or [cid], "evidence_brief": "research/evidence-brief.md",
    }
    row.update(extra or {})
    return row


def tagline(readme: str) -> str:
    for block in re.split(r"\n\s*\n", readme):
        line = " ".join(block.split())
        if not line or line.startswith("#") or BADGE.match(block) or line.startswith(("```", ">", "-", "*")):
            continue
        clean = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)
        clean = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", clean)
        clean = re.sub(r"<[^>]+>", "", clean).strip()
        if len(clean) > 30:
            return clean[:400]
    return ""


def _days(since: str, now: datetime) -> int | None:
    try:
        return (now - datetime.fromisoformat(since.replace("Z", "+00:00"))).days
    except ValueError:
        return None


def _quote(text: str, n: int = 220) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def build_claims(data: dict) -> list[dict]:
    facts, run, convo = data["github"], data["run"], data["conversation"]
    repo, meta, now = data["repo"], facts["meta"], datetime.fromisoformat(data["checked_at"].replace("Z", "+00:00"))
    url = f"https://github.com/{repo}"
    readme_url = f"{url}#readme"
    claims: list[dict] = []
    if meta.get("description"):
        claims.append(claim("W1", f"GitHub description: \"{meta['description']}\"", "stated_by_docs", url, "github_api"))
    line = tagline(facts.get("readme", ""))
    if line:
        claims.append(claim("W2", f"README opening: \"{_quote(line, 300)}\"", "stated_by_docs", readme_url, "readme"))
    age = _days(meta.get("created_at", ""), now)
    stats = (f"{meta.get('stargazers_count', 0):,} stars and {meta.get('forks_count', 0):,} forks on "
             f"{data['checked_at'][:10]}; created {meta.get('created_at', '')[:10]}"
             + (f" ({age} days old)" if age is not None else "") + f"; main language {meta.get('language') or 'not stated'}.")
    claims.append(claim("W3", stats, "stated_by_docs", url, "github_api"))
    spdx = ((facts.get("licence") or {}).get("license") or {}).get("spdx_id") or (meta.get("license") or {}).get("spdx_id")
    if spdx and spdx != "NOASSERTION":
        claims.append(claim("W4", f"Licence: {spdx}.", "stated_by_docs",
                            (facts.get("licence") or {}).get("html_url") or url, "licence"))
    installs = INSTALL.findall(facts.get("readme", ""))
    if installs:
        claims.append(claim("W5", f"README install line: `{installs[0].strip()}`.", "stated_by_docs", readme_url, "readme"))
    releases = facts.get("releases") or []
    if releases:
        latest = releases[0]
        claims.append(claim("W6", f"Latest release {latest.get('tag_name')} on {str(latest.get('published_at'))[:10]}; "
                            f"{len(releases)}{'+' if len(releases) >= 20 else ''} releases listed.",
                            "stated_by_docs", latest.get("html_url") or f"{url}/releases", "github_api"))
    owner = (meta.get("owner") or {})
    people = ", ".join(f"{c.get('login')} ({c.get('contributions')} commit{'' if c.get('contributions') == 1 else 's'})"
                       for c in (facts.get("contributors") or [])[:3])
    if people:
        claims.append(claim("S1", f"Owner {owner.get('login')} ({owner.get('type', 'account').lower()}); top contributors: {people}.",
                            "stated_by_docs", f"{url}/graphs/contributors", "github_api"))
    n = 0
    if run["outcome"] == "ran":
        for step in run["steps"]:
            if not step.get("ok") or step["name"] == "venv":
                continue
            n += 1
            seen = _quote(step.get("first_output", ""), 200)
            size = step.get("stdout_bytes") or 0
            printed = ""
            if seen:
                printed = f" and printed {size:,} bytes starting: \"{seen}\"" if size > 400 else f" and printed: \"{seen}\""
            text = f"In the sandbox, `{step['display']}` finished in {step['seconds']} s{printed}."
            claims.append(claim(f"R{n}", text, "seen_running", url, "sandbox_log",
                                extra={"sandbox_step": step["name"], "commit": facts.get("commit", {}).get("sha", "")[:12]}))
        blocked = run.get("network", {}).get("blocked") or []
        if [h for h in blocked if h != "example.com"]:
            n += 1
            claims.append(claim(f"R{n}", "During the run it tried to reach " + ", ".join(h for h in blocked if h != "example.com")
                                + " (blocked: the sandbox allows package registries only).", "seen_running", url, "sandbox_log"))
    used = [i for i in convo["items"] if i.get("label") == "used_it" and i.get("source") != "github_issues"]
    used.sort(key=lambda i: -(i.get("points") or 0))
    for k, item in enumerate(used[:6], 1):
        who = {"hacker_news": "HN user", "reddit": "Reddit user", "x": "X user"}.get(item["source"], "")
        claims.append(claim(f"P{k}", f"{who} {item.get('author')}, {str(item.get('created'))[:10]}: \"{_quote(item.get('text', ''))}\"",
                            "said_by_others", item.get("url", ""), item["source"], extra={"quote": True}))
    issues = [i for i in convo["items"] if i.get("source") == "github_issues" and i.get("label") == "used_it"]
    issues.sort(key=lambda i: -(i.get("comments") or 0))
    for k, item in enumerate(issues[:6], 1):
        title = item.get("text", "").split("\n", 1)[0]
        claims.append(claim(f"C{k}", f"Issue #{item['id']} ({item.get('state')}, {item.get('comments')} comments) by {item.get('author')}: \"{_quote(title, 160)}\"",
                            "said_by_others", item.get("url", ""), "github_issues"))
    stories = [i for i in convo["items"] if i.get("source") == "hacker_news" and i.get("kind") == "story" and i.get("links_repo")]
    if stories:
        top = stories[0]
        claims.append(claim("S2", f"Hacker News post linking the repo: \"{top.get('text')}\" by {top.get('author')}, {top.get('points')} points, "
                            f"{top.get('comments')} comments, {str(top.get('created'))[:10]}.", "said_by_others",
                            top.get("url", ""), "hacker_news"))
    return claims


def _table(rows: list[dict]) -> list[str]:
    out = ["| ID | Claim | Tag | Source |", "|---|---|---|---|"]
    for r in rows:
        text = r["text"].replace("|", "\\|").replace("\n", " ")
        out.append(f"| {r['id']} | {text} | {TAG[r['evidence']]}{' (API)' if r['basis'] == 'github_api' else ''} | {r['source_url']} |")
    return out


def render_brief(data: dict, claims: list[dict]) -> str:
    repo, run, convo, facts = data["repo"], data["run"], data["conversation"], data["github"]
    meta, day = facts["meta"], local_day(data["checked_at"])
    sha = facts.get("commit", {}).get("sha", "")[:7]
    by = lambda prefix: [c for c in claims if c["id"].startswith(prefix)]  # noqa: E731
    lines = [
        "---", "type: research",
        f"description: Evidence brief for a repo-series episode on {repo} - what it is, whether it ran in the sandbox, what people say, each claim tagged seen running, stated by docs or said by others.",
        f"tags: [research, evidence-brief, trending-repos, github, shorts, {repo.split('/')[1].lower()}]",
        f"created: {day}", f"checked: {day}",
        "status: generated by tools.research.repos.repo_research; the researcher adds the mechanism, risks and wording before the script",
        "---", "", f"# Evidence brief: {repo}", "",
        f"Checked {data['checked_at']} against `{facts.get('commit', {}).get('sha', '')[:12] or 'unknown'}` "
        f"({facts.get('commit', {}).get('date', '')}). Repo: https://github.com/{repo}", "",
        "**Claim tags.** SEEN RUNNING = observed in this step's sandbox run (an agent's run, not Sid's). "
        "STATED BY DOCS = the README, licence or GitHub's metadata (API) says so. SAID BY OTHERS = a named third party said it. "
        "Machine-readable ledger: `claim-ledger.json` beside this file.", "",
        "## Run in the sandbox", "",
        f"**Outcome: {run['outcome']}.** {run['summary']}", "",
    ]
    if run.get("reasons"):
        lines += [f"- {r}" for r in run["reasons"]] + [""]
    if run["outcome"] != "ran":
        lines += ["Nothing in this brief comes from watching it work. Script it from the docs and state nothing unconfirmed as fact.", ""]
    if run.get("steps"):
        lines += ["| Step | Command | Exit | Seconds | Note |", "|---|---|---|---|---|"]
        for s in run["steps"]:
            lines.append(f"| {s['name']} | `{s['display']}` | {s['exit_code']} | {s['seconds']} | {s.get('note', '').replace('|', '/')} |")
        lines.append("")
    sb = run.get("sandbox") or {}
    if sb:
        net = sb.get("network") or {}
        clean = sb.get("cleanup") or {}
        lines += [f"Sandbox: {sb.get('backend')}, cap {sb.get('cap_seconds', 0) // 60} min, disk cap {sb.get('disk_cap_mb')} MB; "
                  f"containment probe {'passed' if sb.get('probe') and all(v.get('contained', True) for v in sb['probe'].values()) else 'not passed'}; "
                  f"registry hosts reached: {', '.join(net.get('allowed') or []) or 'none'}; blocked: {', '.join(h for h in net.get('blocked') or [] if h != 'example.com') or 'none'}; "
                  f"cleanup: work folder removed {clean.get('workdir_removed')}, leftover processes {len(clean.get('leftover_processes') or [])}.", ""]
    lines += ["## 1. What it is", ""] + _table(by("W")) + ["", "## 2. Mechanism", "",
              "Not covered by this step: read the source at the commit above and write the five-stage chain here. "
              "Entry points and top-level layout:", ""]
    if run.get("entry_points"):
        lines.append("- Entry points: " + ", ".join(f"`{e}`" for e in run["entry_points"]))
    top = sorted({p.split("/")[0] + ("/" if "/" in p else "") for p in facts.get("tree", [])})[:25]
    lines += ["- Top level: " + ", ".join(f"`{t}`" for t in top), ""]
    if by("R"):
        lines += ["### Seen running", ""] + _table(by("R")) + [""]
    lines += ["## 3. Who made it", ""] + _table(by("S1")) + [""]
    lines += ["## 4. What people are saying", ""]
    lines += ["| Source | Status | Items | Note |", "|---|---|---|---|"]
    for s in convo["sources"]:
        lines.append(f"| {s['source']} | {s['status']} | {s['items']} | {s.get('note', '')} |")
    counts = convo["summary"]["counts"]
    lines += ["", "Labels: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + ". "
              "used_it = reports trying it (or filed an issue); promo_wave = near-identical copy across accounts; "
              "recap = restates the pitch or hype with nothing first-hand.", ""]
    lines += ["### People who used it", ""] + (_table(by("P")) if by("P") else ["None found outside the issue tracker."]) + [""]
    if by("S2"):
        lines += ["### Hacker News", ""] + _table(by("S2")) + [""]
    lines += ["### Complaints and limits (issues)", ""] + (_table(by("C")) if by("C") else ["No issues from non-maintainers."]) + [""]
    waves = convo["summary"]["waves"]
    lines += ["### Promo waves (not reactions)", ""]
    if waves:
        for w in waves:
            lines.append(f"- Wave {w['wave'] + 1}: {w['posts']} posts by {w['authors']} accounts on {', '.join(w['sources'])}, "
                         f"{w['from']} to {w['to']}; {w['reporting_use']} report using it. Sample: \"{_quote(w['sample'], 160)}\". "
                         + " ".join(w["urls"][:3]))
    else:
        lines.append("None detected in what was collected.")
    lines += ["", "## 5. Risks", ""]
    risks = []
    if not ((facts.get("licence") or {}).get("license") or meta.get("license")):
        risks.append("No licence found: do not call it open source.")
    age = (meta.get("created_at") or "")[:10]
    if age:
        risks.append(f"Created {age}; open issues {meta.get('open_issues_count', 0)} (includes pull requests).")
    if facts.get("advisories") is None:
        risks.append("Security advisories could not be read.")
    elif facts["advisories"]:
        risks.append(f"{len(facts['advisories'])} published security advisories.")
    risks += [f"Run note: {n}" for n in run.get("notes", [])]
    lines += [f"- {r}" for r in risks] + ["- The researcher adds privacy, licence-of-models, consent and company-motive risks from the source.", ""]
    lines += ["## Wording to avoid", ""]
    avoid = ["\"Trending on GitHub today\" or a stars-today number unless the Trending page was checked that day."]
    if run["outcome"] != "ran":
        avoid.append("\"I ran it\", \"it works\", or any speed, quality or resource claim: it was not run.")
    else:
        avoid.append("Anything beyond the steps in the run table: only those commands were seen working, by an agent, in a sandbox without keys or network beyond package registries.")
    if waves:
        avoid.append("Quoting promo-wave posts as reactions.")
    lines += [f"- {a}" for a in avoid] + [""]
    lines += ["## Unresolved", ""]
    unresolved = [f"{s['source']}: {s['status']}" + (f" ({s['note']})" if s.get("note") else "")
                  for s in convo["sources"] if s["status"] in ("not_reachable", "not_checked")]
    unresolved.append("Mechanism, contradictions and supported wording: to be written by the researcher.")
    lines += [f"{i}. {u}" for i, u in enumerate(unresolved, 1)] + [""]
    lines += ["## Access and cost log", "",
              f"- GitHub: {facts.get('calls', 0)} read-only `gh api` calls" + (f"; {len(facts.get('errors', []))} failed" if facts.get("errors") else "") + ".",
              *[f"- {s['source']}: {s['calls']} free calls, {s['status']}." for s in convo["sources"] if s["source"] != "github_issues"],
              "- Paid providers: none called.", ""]
    return "\n".join(lines)


def ledger(data: dict, claims: list[dict]) -> dict:
    return {"schema": "repo-claim-ledger/1", "repo": data["repo"], "checked_at": data["checked_at"],
            "commit": data["github"].get("commit", {}).get("sha", ""), "run_outcome": data["run"]["outcome"],
            "evidence_values": list(EVIDENCE),
            "note": "Rows use short-script.json claim fields. seen_running is an agent's sandbox run: tested_by_sid stays false.",
            "claims": claims}


def local_day(stamp: str) -> str:
    """Sid's calendar day (America/Los_Angeles) for a UTC stamp."""
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()


def now_z() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
