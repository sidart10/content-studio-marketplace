#!/usr/bin/env python3
"""Find what must not go public in a post or a resource: home paths, drive names, emails, keys, private names.

    article_scrub.py FILE_OR_DIR [...] [--fix] [--terms .state/private-terms.txt]
    article_scrub.py --self-test

Checks every line (prose and copy blocks alike), and every text file under a folder (a repo about to go public).
FAIL: a home path, a mounted drive, an email address, a key or token, or a
private term. WARN: an internal project id (VID-/PROJ-/COD-...) or a local network address.
--fix rewrites only what has a safe stand-in (a home path becomes ~/, a drive becomes /<drive>) and reports
the rest for a hand edit. Private terms (family names, a business label, a drive's name) live one per line in
.state/private-terms.txt, which is git-ignored, so the names themselves never enter the plugin. validate_post.py runs
the same scan on every draft. Built after the first Article, 2026-10-21, where this was done by hand.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.workspace_layout import resolve_layout


def _default_terms() -> Path:
    return resolve_layout().state_dir / "private-terms.txt"


def __getattr__(name: str):
    if name == "ROOT":
        return resolve_layout().workspace_root
    if name == "TERMS":
        return _default_terms()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
TEXT_EXT = {".md", ".txt", ".py", ".js", ".json", ".yaml", ".yml", ".toml", ".sh", ".html", ".css", ".cfg", ".ini", ""}

_VOL = "/" + "Volumes"
_USR = "/" + "Users"
_HOM = "/" + "home"
FAILS = [
    ("home path", re.compile(r"/(?:Users|home)/(?!<|\[)[A-Za-z0-9._-]+(?=/|\b)")),
    ("drive", re.compile(_VOL + r"/(?!<)[^/\s'\"`]+")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("key", re.compile(r"\b(?:sk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|"
                       r"AKIA[0-9A-Z]{16}|xox[abpr]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{30,})")),
    ("key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|Bearer\s+[A-Za-z0-9._-]{24,}")),
    ("key", re.compile(r"(?i)\b(?:api[_-]?key|secret|token|password)\b\s*[:=]\s*['\"]?[A-Za-z0-9/+_.-]{12,}")),
]
WARNS = [
    ("project id", re.compile(r"\b(?:VID|PROJ|COD)-\d{4}-\d{2}-[a-z0-9-]+")),
    ("local address", re.compile(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")),
]
SAFE_EMAIL = re.compile(r"noreply@|@example\.(?:com|org)|@users\.noreply\.github\.com", re.I)


def load_terms(path: Path | None = None) -> list[str]:
    path = _default_terms() if path is None else path
    if not path.is_file():
        return []
    return [t.strip() for t in path.read_text(encoding="utf-8").splitlines() if t.strip() and not t.startswith("#")]


def scan(text: str, terms: list[str] | None = None) -> list[dict]:
    terms = load_terms() if terms is None else terms
    term_re = re.compile(r"\b(?:" + "|".join(re.escape(t) for t in terms) + r")\b", re.I) if terms else None
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        for kind, pat in FAILS:
            for m in pat.finditer(line):
                if kind == "email" and SAFE_EMAIL.search(m.group(0)):
                    continue
                out.append({"level": "FAIL", "kind": kind, "line": n, "match": m.group(0)[:60]})
        if term_re:
            for m in term_re.finditer(line):
                out.append({"level": "FAIL", "kind": "private term", "line": n, "match": m.group(0)})
        for kind, pat in WARNS:
            for m in pat.finditer(line):
                out.append({"level": "WARN", "kind": kind, "line": n, "match": m.group(0)[:60]})
    return out


def fix(text: str) -> str:
    text = re.sub(r"/(?:Users|home)/(?!<|\[)[A-Za-z0-9._-]+/", "~/", text)
    return re.sub(_VOL + r"/(?!<)[^/\s'\"`]+", _VOL + "/<drive>", text)


def files(paths: list[Path]) -> list[Path]:
    out = []
    for p in paths:
        if p.is_dir():
            out += [f for f in sorted(p.rglob("*")) if f.is_file() and ".git" not in f.parts
                    and "__pycache__" not in f.parts and f.suffix.lower() in TEXT_EXT]
        elif p.is_file():
            out.append(p)
    return out


def self_test() -> int:
    t = (f"cd {_USR}/alice/Movies/x\nopen {_VOL}/my-ssd/Footage\nmail " + "bob" + "@" + "acme.io or " + "noreply" + "@" + "anthropic.com\n"
         "key " + "sk-ant-" + "api03-abcdefghijklmnopqrstuvwxyz\nsee VID-2026-10-some-vlog\nmy sister Priya\n"
         f"fine: ~/.claude/settings.json and /Applications/DaVinci Resolve/x and {_VOL}/<drive>\n")
    found = scan(t, ["Priya"])
    kinds = {(f["level"], f["kind"]) for f in found}
    checks = {
        "home path": ("FAIL", "home path") in kinds,
        "drive": ("FAIL", "drive") in kinds,
        "email (noreply ignored)": sum(f["kind"] == "email" for f in found) == 1,
        "key": ("FAIL", "key") in kinds,
        "private term": ("FAIL", "private term") in kinds,
        "project id warns": ("WARN", "project id") in kinds,
        "safe lines pass": not [f for f in found if f["line"] == 7],
        "fix": fix(f"cd {_USR}/alice/Movies and {_VOL}/my-ssd/a") == f"cd ~/Movies and {_VOL}/<drive>/a",
    }
    print(json.dumps({"ok": all(checks.values()), "checks": checks}, indent=1))
    return 0 if all(checks.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*", type=Path)
    ap.add_argument("--fix", action="store_true")
    ap.add_argument("--terms", type=Path, default=None)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    terms, report, failed = load_terms(a.terms), {}, False
    for f in files(a.paths):
        text = f.read_text(encoding="utf-8", errors="replace")
        if a.fix:
            fixed = fix(text)
            if fixed != text:
                f.write_text(fixed, encoding="utf-8")
                text = fixed
        found = scan(text, terms)
        if found:
            report[str(f)] = found
            failed |= any(x["level"] == "FAIL" for x in found)
    print(json.dumps({"ok": not failed, "files": len(files(a.paths)), "terms_file": str(a.terms) if a.terms.is_file() else None,
                      "findings": report}, indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
