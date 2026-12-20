"""Cleanup and caption checks for written drafts: captions, posts, replies, comments, DMs.

Adapted from humanize.py and caption.py in Jakeschincariol/instagram-agent-skill (MIT, commit d03c56b); see
THIRD_PARTY_NOTICES.md. Changes from the source:
- Only invisible characters and curly quotes/ellipsis are changed automatically. Em and en dashes are reported (the
  house rule fails them, and a blind dash-to-comma swap breaks sentences). The word list is report-only so domain
  terms can be kept and explained; the source rewrote "harness" to "use".
- Captions: hashtags disabled by default, a preview window per platform, and two source bugs fixed: the keyword-ask
  pattern no longer matches any word ("comment below"), and acronyms (AI, GPT, API) count as concrete.

    from tools.writing.posts.social_text import clean, strip_invisible, lint_caption, render_caption_lint
"""
from __future__ import annotations

import json
import re
import statistics
import textwrap
import unicodedata
from pathlib import Path

from tools.shared.paths import plugin_root
from typing import Any


def _default_lexicon() -> Path:
    bundled = Path(__file__).resolve().parents[1] / "resources" / "social-lexicon.json"
    if bundled.is_file():
        return bundled
    return plugin_root() / "references/social-lexicon.json"


LEXICON = _default_lexicon()

URL_RE = re.compile(r"https?://\S+|\bwww\.\S+|\S+@\S+\.\S+")
SENT_RE = re.compile(r"[^.!?\n]+[.!?]*")

# Characters shown before "... more" / "see more". Approximate: the real cut moves with device and line breaks.
PREVIEW = {"instagram": 125, "linkedin": 140, "x": 280, "tiktok": None, "youtube": None}
# Same limits as build_post_captions.py and post_content.py.
LIMITS = {"instagram": 2200, "linkedin": 3000, "x": 25000, "tiktok": 4000, "youtube": 5000}
# Captions are not clickable on these; on LinkedIn the link goes in the first comment (platforms.md).
DEAD_LINK_PLATFORMS = {"instagram": "captions are not clickable; say where the link is instead",
                       "tiktok": "captions are not clickable",
                       "linkedin": "put the link in the first comment"}

HASHTAG_RE = re.compile(r"(?:^|\s)(#[A-Za-z0-9_]+)")
LINK_RE = re.compile(r"https?://\S+|\bwww\.\S+|\b[a-z0-9-]+\.(?:com|co|io|net|org|ai|app)/\S*", re.IGNORECASE)
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF☀-➿←-⇿️]")
SPOKEN_NUMBERS = r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|fifty|hundred|thousand|million|billion|half|double|twice|triple"
CONCRETE_RE = re.compile(
    rf"\$\s?\d|\b\d[\d,.]*%?|\b[A-Z]{{2,}}\b|(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{{2,}}\b|\b(?:{SPOKEN_NUMBERS})\b",
    re.MULTILINE,
)
ASKS = [
    (re.compile(r"\b[Cc]omment (?:the word )?[\"']?[A-Z0-9]{2,}\b"), "comment a keyword"),
    (re.compile(r"(?i)\b(?:dm|message) me\b"), "DM me"),
    (re.compile(r"(?i)\bsave (?:this|it)\b"), "save this"),
    (re.compile(r"(?i)\bshare (?:this|it)\b"), "share this"),
    (re.compile(r"(?i)\bfollow (?:me|for|so|along)\b"), "follow"),   # "Follow so you don't miss Part 2" (Elon 2008, 2026-10-23)
    (re.compile(r"(?i)\blink in (?:my )?bio\b"), "link in bio"),
    (re.compile(r"(?i)\b(?:swipe|tap) (?:through|left|right|for|to)\b"), "swipe or tap"),
    (re.compile(r"(?i)\btell me\b|\bwhat would you\b|\bwhich one\b|\bwould you\b[^.?!\n]*\?|\bcomment below\b"
                r"|\b(?:what|which|how|where) do you (?:think|use|see|want)\b[^.?!\n]*\?"),
     "answer a question"),
]


# ---------- lexicon ----------

def load_lexicon(path: Path | str = LEXICON) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _cp(spec: str):
    if "-" in spec:
        a, b = spec.split("-")
        return int(a[2:], 16), int(b[2:], 16)
    return int(spec[2:], 16)


def _protect_urls(text: str) -> tuple[str, list[str]]:
    found: list[str] = []

    def stash(m: re.Match) -> str:
        found.append(m.group(0))
        return f"\x00URL{len(found) - 1}\x00"

    return URL_RE.sub(stash, text), found


def _restore_urls(text: str, found: list[str]) -> str:
    for i, url in enumerate(found):
        text = text.replace(f"\x00URL{i}\x00", url)
    return text


# ---------- automatic passes ----------

def strip_invisible(text: str, lex: dict[str, Any] | None = None) -> tuple[str, list[dict[str, Any]]]:
    """Delete zero-width and other format characters; turn hard spaces into plain spaces. Returns (text, hits)."""
    lex = lex or load_lexicon()
    hits = []
    for entry in lex["invisible"]:
        cp = _cp(entry["cp"])
        pattern = f"[{re.escape(chr(cp[0]))}-{re.escape(chr(cp[1]))}]" if isinstance(cp, tuple) else re.escape(chr(cp))
        n = len(re.findall(pattern, text))
        if n:
            hits.append({"name": f"{entry['cp']} {entry['name']}", "count": n, "action": entry["action"]})
            text = re.sub(pattern, "" if entry["action"] == "delete" else " ", text)
    stray = [c for c in text if unicodedata.category(c) == "Cf"]
    if stray:
        hits.append({"name": "other invisible format characters", "count": len(stray), "action": "delete"})
        text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return text, hits


def normalize_typography(text: str, lex: dict[str, Any] | None = None) -> tuple[str, list[dict[str, Any]]]:
    """Curly quotes to straight, the ellipsis character to three dots. Dashes are left for dash_report()."""
    lex = lex or load_lexicon()
    hits = []
    for entry in lex["typographic"]:
        ch = entry["from"]
        if entry["name"] in ("EM DASH", "EN DASH") or ch not in text:
            continue
        hits.append({"name": f"{ch} {entry['name']}", "count": text.count(ch), "to": entry["to"]})
        text = text.replace(ch, entry["to"])
    return text, hits


# ---------- reports (nothing changed) ----------

def dash_report(text: str) -> list[dict[str, Any]]:
    out = []
    for ch, name in (("—", "em dash"), ("–", "en dash")):
        if ch in text:
            out.append({"name": name, "count": text.count(ch), "fix": "rewrite the sentence without em/en dashes"})
    return out


def _in_scope(entry: dict[str, Any], scope: str) -> bool:
    return entry.get("scope", "any") == "any" or scope == "written"


def lexicon_report(text: str, scope: str = "written", lex: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Stock words and phrases found, with the plain suggestion. scope='spoken' skips written-only entries."""
    lex = lex or load_lexicon()
    masked, _ = _protect_urls(text)
    hits = []
    for entry in sorted(lex["phrases"] + lex["words"], key=lambda e: len(e["find"]), reverse=True):
        if not _in_scope(entry, scope):
            continue
        pattern = re.compile(r"\b" + re.escape(entry["find"]).replace(r"\ ", r"\s+") + r"\b", re.IGNORECASE)
        found = pattern.findall(masked)
        if found:
            hits.append({"find": entry["find"], "suggest": entry["replace"] or "(cut it)", "count": len(found),
                         "family": entry.get("family", "")})
            masked = pattern.sub(" ", masked)  # a phrase hit is not counted again as its words
    return hits


def structure_report(text: str, scope: str = "written", lex: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Sentence shapes worth rewriting by hand, plus uniform sentence length."""
    lex = lex or load_lexicon()
    flags = []
    for s in lex["structures"]:
        if not _in_scope(s, scope):
            continue
        try:
            n = len(re.compile(s["regex"], re.MULTILINE).findall(text))
        except re.error:
            continue
        if n:
            flags.append({"id": s["id"], "name": s["name"], "count": n, "fix": s["fix"]})
    lens = [len(s.split()) for s in SENT_RE.findall(text) if len(s.split()) > 2]
    if len(lens) >= 4:
        mean = statistics.mean(lens)
        cv = statistics.pstdev(lens) / mean if mean else 0
        if cv < 0.35:
            flags.append({"id": "uniform-length", "name": f"Uniform sentence length (variation {cv:.2f})", "count": len(lens),
                          "fix": "Break one sentence in half or let one run long."})
    return flags


def clean(text: str, scope: str = "written", lex: dict[str, Any] | None = None) -> tuple[str, dict[str, Any]]:
    """Apply the automatic passes and report the rest. Returns (cleaned text, report)."""
    lex = lex or load_lexicon()
    work, urls = _protect_urls(text)
    work, invisible = strip_invisible(work, lex)
    work, typography = normalize_typography(work, lex)
    work = _restore_urls(work, urls)
    report = {
        "invisible": invisible,
        "typography": typography,
        "dashes": dash_report(work),
        "lexicon": lexicon_report(work, scope, lex),
        "structures": structure_report(work, scope, lex),
    }
    return work, report


def render_clean_report(report: dict[str, Any]) -> str:
    lines = []
    fixed = sum(h["count"] for h in report["invisible"]) + sum(h["count"] for h in report["typography"])
    to_rewrite = len(report["dashes"]) + len(report["lexicon"]) + len(report["structures"])
    lines.append(f"CLEANUP  {fixed} character(s) fixed automatically, {to_rewrite} thing(s) to rewrite by hand")
    for h in report["invisible"]:
        lines.append(f"  fixed   {h['count']:>3}x {h['name']} -> {h['action']}")
    for h in report["typography"]:
        lines.append(f"  fixed   {h['count']:>3}x {h['name']} -> {h['to']!r}")
    for h in report["dashes"]:
        lines.append(f"  rewrite {h['count']:>3}x {h['name']}: {h['fix']}")
    for h in report["lexicon"]:
        lines.append(f"  check   {h['count']:>3}x \"{h['find']}\" (plainer: {h['suggest']})")
    for h in report["structures"]:
        lines.append(f"  rewrite {h['count']:>3}x {h['name']}: {h['fix']}")
    if not fixed and not to_rewrite:
        lines.append("  clean")
    return "\n".join(lines)


# ---------- captions ----------

def post_body(text: str) -> str:
    """The postable text of a draft file: drop YAML frontmatter, HTML comments and markdown heading lines."""
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return "\n".join(line for line in text.splitlines() if not re.match(r"#{1,6}\s", line)).strip()


def lint_caption(text: str, platform: str = "instagram", keywords: list[str] | None = None) -> dict[str, Any]:
    """Check one caption or post. Verdict FIX (a failure), REVIEW (warnings) or READY."""
    platform = platform.lower()
    if platform not in LIMITS:
        raise ValueError(f"unknown platform {platform!r}; use one of {sorted(LIMITS)}")
    body = text.strip()
    cut = PREVIEW[platform]
    limit = LIMITS[platform]
    first_line = body.split("\n", 1)[0].strip() if body else ""
    window = body if cut is None or len(body) <= cut else body[:cut]
    tags = HASHTAG_RE.findall(body)
    links = LINK_RE.findall(body)
    emoji = EMOJI_RE.findall(body)
    asks = [name for pattern, name in ASKS if pattern.search(body)]
    invisible = sum(1 for c in body if unicodedata.category(c) == "Cf")
    keywords = [k.strip() for k in (keywords or []) if k.strip()]
    checks: list[dict[str, str]] = []

    def add(name: str, status: str, detail: str) -> None:
        checks.append({"check": name, "status": status, "detail": detail})

    add("LENGTH", "FAIL" if len(body) > limit else "PASS", f"{len(body)} / {limit} characters")
    if not first_line:
        add("FIRST LINE", "FAIL", "opens on a blank line")
    elif first_line[0] in "#@":
        add("FIRST LINE", "FAIL", "opens on a hashtag or mention")
    elif cut is not None and len(first_line) > cut:
        add("FIRST LINE", "WARN", f"{len(first_line)} characters, cut at about {cut}; fine only if the cut lands on a cliff")
    else:
        add("FIRST LINE", "PASS", f"{len(first_line)} characters" + (", lands whole" if cut else ""))
    if cut is not None:
        n = len(CONCRETE_RE.findall(window))
        add("HOOK IS CONCRETE", "PASS" if n else "WARN",
            f"{n} number(s), name(s) or acronym(s) before the cut" + ("" if n else "; nothing checkable before the tap"))
    add("HASHTAGS", "FAIL" if tags else "PASS",
        f"{len(tags)} hashtag(s) {' '.join(tags)}; hashtags are disabled by default" if tags else "none")
    if links and platform in DEAD_LINK_PLATFORMS:
        add("LINKS", "WARN", f"{len(links)} link(s) in the text; {DEAD_LINK_PLATFORMS[platform]}")
    else:
        add("LINKS", "PASS", f"{len(links)} link(s)")
    if len(asks) == 1:
        add("ONE ASK", "PASS", f"one ask: {asks[0]}")
    elif not asks:
        add("ONE ASK", "WARN", "no ask; fine for a TOFU post that ends on the point, otherwise add one")
    else:
        add("ONE ASK", "WARN", f"{len(asks)} asks ({', '.join(asks)}); keep one")
    dashes = body.count("—") + body.count("–")
    add("DASHES", "FAIL" if dashes else "PASS", f"{dashes} em/en dash(es)" if dashes else "none")
    add("INVISIBLE", "FAIL" if invisible else "PASS",
        f"{invisible} invisible character(s); run social-humanize clean_text.py" if invisible else "none")
    density = len(emoji) * 100 / max(len(body), 1)
    add("EMOJI", "WARN" if density > 4 else "PASS", f"{len(emoji)} emoji, {density:.1f} per 100 characters")
    if keywords:
        low, win = body.lower(), window.lower()
        found = [k for k in keywords if k.lower() in low]
        missing = [k for k in keywords if k.lower() not in low]
        add("SEARCH TERMS", "PASS" if not missing else ("WARN" if found else "FAIL"),
            f"{len(found)}/{len(keywords)} present, {sum(1 for k in found if k.lower() in win)} before the cut"
            + (f"; missing: {', '.join(missing)}" if missing else ""))
    fails = sum(c["status"] == "FAIL" for c in checks)
    warns = sum(c["status"] == "WARN" for c in checks)
    return {"platform": platform, "characters": len(body), "limit": limit, "preview_at": cut, "visible": window,
            "truncated": cut is not None and len(body) > cut, "hashtags": tags, "links": links, "asks": asks,
            "emoji": len(emoji), "checks": checks, "verdict": "FIX" if fails else ("REVIEW" if warns else "READY")}


def render_caption_lint(result: dict[str, Any], width: int = 52) -> str:
    lines = [f"CAPTION LINT  {result['platform']}  {result['characters']}/{result['limit']} chars  "
             f"{len(result['asks'])} ask(s)"]
    if result["preview_at"]:
        lines.append("  WHAT THE FEED SHOWS")
        lines.append("  +" + "-" * (width + 2) + "+")
        wrapped = []
        for raw in result["visible"].split("\n"):
            wrapped.extend(textwrap.wrap(raw, width) or [""])
        for line in wrapped[:8]:
            lines.append(f"  | {line:<{width}} |")
        tail = "... more" if result["truncated"] else "(all of it fits)"
        lines.append("  +" + "-" * (width - len(tail)) + f" {tail} +")
    for c in result["checks"]:
        lines.append(f"  {c['status']:<6}{c['check']:<17}{c['detail']}")
    lines.append(f"  VERDICT {result['verdict']}")
    return "\n".join(lines)
