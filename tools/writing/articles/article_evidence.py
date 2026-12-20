#!/usr/bin/env python3
"""Find the true story behind an Article: Sid's own words, dated milestones and measured numbers, from his records.

    article_evidence.py --terms resolve davinci [--project VID-2026-10-demo-vlog ...] [--since 2026-10-01]
                        [--max-quotes 40] [--out evidence.json]
    article_evidence.py --self-test

Reads, read-only:
- Claude Code session transcripts for this workspace (~/.claude/projects/<workspace slug>/*.jsonl): only messages
  Sid typed (no tool output, no system text), matching any term. Each quote keeps its date in Pacific time and the
  transcript id, so a claim in post.yaml can cite it.
- Each --project's memory.md (dated lines that match a term and carry a number) and content-manifest.yaml
  (phase_history dates).
- `releases.yaml` rows for those projects (live dates and URLs).

The output is evidence for Sid to confirm, never copy for the post: quotes are verbatim (typos included) and private
details (family names, places, health, money) stay out of a public draft. Built from the first Article's research,
2026-10-21, where this was done by hand.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import repo_root
from tools.shared.workspace_layout import creator_profile, resolve_layout
from zoneinfo import ZoneInfo


def _root_dir() -> Path:
    layout = resolve_layout()
    return layout.workspace_root if layout.mode == "split" else repo_root()


def _creator_tz() -> ZoneInfo:
    return ZoneInfo(creator_profile()["timezone"])


def __getattr__(name: str):
    if name == "ROOT":
        return _root_dir()
    if name == "PT":
        return _creator_tz()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
NUMBER = re.compile(r"\b\d[\d,.:]*\b")


def transcripts_dir(root: Path, config: Path | None = None) -> Path:
    return (config or Path.home() / ".claude") / "projects" / ("-" + str(root).strip("/").replace("/", "-").replace(" ", "-"))


def transcripts_dirs(root: Path) -> list[Path]:
    """Every Claude profile's transcripts for this workspace: ~/.claude and the one CLAUDE_CONFIG_DIR names (since
    some sessions run on a secondary profile directory and keep their transcripts there)."""
    configs = [Path.home() / ".claude"] + ([Path(os.environ["CLAUDE_CONFIG_DIR"])] if os.environ.get("CLAUDE_CONFIG_DIR") else [])
    out = []
    for c in configs:
        d = transcripts_dir(root, c)
        if d.is_dir() and d.resolve() not in [x.resolve() for x in out]:
            out.append(d)
    return out


def typed_text(entry: dict) -> str | None:
    """The text Sid typed in one transcript entry, or None for tool results, system text and side chains."""
    if entry.get("type") != "user" or entry.get("isSidechain") or entry.get("isMeta"):
        return None
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, list):
        if any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
            return None
        content = " ".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
    if not isinstance(content, str):
        return None
    text = content.strip()
    if not text or text.startswith("<") or text.startswith("[Request interrupted"):
        return None
    return text


def pt_date(ts: str) -> str:
    try:
        tz = _creator_tz()
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(tz)
        label = "PT" if getattr(tz, "key", None) == "America/Los_Angeles" else dt.strftime("%Z") or "UTC"
        return dt.strftime(f"%Y-%m-%d %H:%M {label}")
    except ValueError:
        return ts


def quotes(tdir: Path, terms: list[str], since: str | None, limit: int) -> list[dict]:
    pat = re.compile("|".join(re.escape(t) for t in terms), re.I)
    seen: dict[str, dict] = {}                       # forked and resumed sessions repeat messages: keep the earliest
    for f in sorted(tdir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime):
        for line in f.open(encoding="utf-8", errors="replace"):
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            text = typed_text(entry)
            if not text or not pat.search(text):
                continue
            ts = entry.get("timestamp") or ""
            if since and ts[:10] < since:
                continue
            m = pat.search(text)
            start = max(0, m.start() - 160)
            snippet = text[start:m.end() + 220].replace("\n", " ")
            key = text[:400]
            if key not in seen or ts < seen[key]["ts"]:
                seen[key] = {"ts": ts, "at": pt_date(ts), "transcript": f.stem, "words": snippet}
    out = sorted(seen.values(), key=lambda q: q["ts"])
    for q in out:
        q.pop("ts")
    return out[:limit]


def project_lines(project: Path, terms: list[str]) -> dict:
    pat = re.compile("|".join(re.escape(t) for t in terms), re.I)
    mem, phases = [], []
    mfile = project / "memory.md"
    if mfile.is_file():
        heading = ""
        for n, line in enumerate(mfile.read_text(encoding="utf-8").splitlines(), 1):
            if line.startswith("## "):
                heading = line[3:].strip()
            elif pat.search(line) and NUMBER.search(line):
                mem.append({"line": n, "section": heading, "text": line.strip()[:300]})
    manifest = project / "content-manifest.yaml"
    if manifest.is_file():
        text = manifest.read_text(encoding="utf-8")
        for m in re.finditer(r"- from: (\S+)\s+to: (\S+)\s+at: '?([^'\n]+)'?", text):
            phases.append({"from": m.group(1), "to": m.group(2), "at": m.group(3)})
    return {"project": project.name, "memory": mem, "phases": phases}


def releases(names: list[str]) -> list[dict]:
    reg = resolve_layout().releases_path
    if not reg.is_file():
        return []
    rows, cur = [], None
    for line in reg.read_text(encoding="utf-8").splitlines():
        if line.startswith("- "):
            cur = {}
            rows.append(cur)
            line = "  " + line[2:]
        m = re.match(r"\s{2}(\w+): (.+)$", line)
        if cur is not None and m and m.group(1) in ("vid", "platform", "url", "posted_at", "status", "title"):
            cur[m.group(1)] = m.group(2).strip().strip("'\"")
    return [r for r in rows if r.get("vid") in names]


def self_test() -> int:
    checks = {
        "typed text": typed_text({"type": "user", "message": {"content": "wait are you serious???"}}) == "wait are you serious???",
        "tool result skipped": typed_text({"type": "user", "message": {"content": [{"type": "tool_result", "content": "x"}]}}) is None,
        "system text skipped": typed_text({"type": "user", "message": {"content": "<command-name>/x</command-name>"}}) is None,
        "side chain skipped": typed_text({"type": "user", "isSidechain": True, "message": {"content": "hi"}}) is None,
        "pt date": pt_date("2026-10-22T01:42:00Z") == "2026-10-21 18:42 PT",
        "transcripts dir": transcripts_dir(Path("/" + "Users/alice/Desktop/demo")).name == "-Users-alice-Desktop-demo",
    }
    print(json.dumps({"ok": all(checks.values()), "checks": checks}, indent=1))
    return 0 if all(checks.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--terms", nargs="+")
    ap.add_argument("--project", nargs="*", default=[], help="VID-/PROJ- folder names under workspace/1-Projects")
    ap.add_argument("--since", help="YYYY-MM-DD: only quotes from this date on")
    ap.add_argument("--max-quotes", type=int, default=40)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.terms:
        ap.error("--terms is required")
    layout = resolve_layout()
    root = _root_dir()
    tdirs = transcripts_dirs(root)
    found = [q for d in tdirs for q in quotes(d, a.terms, a.since, a.max_quotes)]
    report = {
        "terms": a.terms,
        "transcripts": [str(d) for d in tdirs],
        "sid_quotes": sorted(found, key=lambda q: str(q.get("at") or q.get("date") or ""))[-a.max_quotes:] if found else [],
        "projects": [project_lines(layout.projects_dir / p, a.terms) for p in a.project],
        "releases": releases(a.project),
        "note": "Evidence for Sid to confirm. Quotes are verbatim; keep private details out of a public draft.",
    }
    text = json.dumps(report, indent=1, ensure_ascii=False)
    if a.out:
        a.out.write_text(text, encoding="utf-8")
        print(json.dumps({"ok": True, "out": str(a.out), "quotes": len(report["sid_quotes"]),
                          "memory_lines": sum(len(p["memory"]) for p in report["projects"]),
                          "releases": len(report["releases"])}))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
