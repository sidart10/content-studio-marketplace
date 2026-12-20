#!/usr/bin/env python3
"""Check a written post against its format guide (studio-plugin/references/post-formats/) before Sid sees it.

Every check names the rule it comes from. FAIL blocks `standalone_post.py status ... ready`; WARN goes to Sid with the
draft; PASS is quiet. The checks are mechanical stand-ins for the guides, not the guides themselves: a post can pass and
still be weak, so the writer still reads the guide.

  V=tools.writing.posts.validate_post
  python3 -m $V <POST id | post folder> [--platform x] [--json]     # a stand-alone post: post.yaml, every piece, its export
  python3 -m $V text <draft.md> --format x-thread --platform x [--stage tofu] [--ask thesis]   # any draft, e.g. a video's copy
  python3 -m $V slides <slides.json> --platform instagram [--stage mofu]   # a carousel copy spec
  python3 -m $V card <card.json> --caption <caption.md> --platform linkedin
  python3 -m $V --self-test

Formats: x-post, x-long-post, x-thread, x-article, linkedin-post, carousel, quote-card. Asks for written posts:
tofu thesis|comment-question (no follow line; that ask is for Shorts), mofu thesis|long-video|comment-question, bofu
comment-resource (needs a real resource). Exit 1 when anything FAILs.

What it does not check (the writer and Sid do): whether a post knocks a product or a person, whether a claim is true
(it only sees that numbers and "who shipped" words have a claim with a source), quotes and other claim types it can't
spot, and whether the post argues the idea's own point.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root
from tools.shared.workspace_layout import resolve_layout
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402
from tools.writing.posts.social_text import clean, lint_caption, post_body, strip_invisible  # noqa: E402
from tools.writing.articles.article_scrub import scan as private_scan  # noqa: E402

reexec_in_workspace_venv("yaml")
import yaml  # noqa: E402


def standalone_project() -> Path:
    override = globals().get("PROJECT")
    if override is not None:
        return Path(override)
    env = os.environ.get("STANDALONE_POSTS_PROJECT")
    if env:
        return Path(env)
    layout = resolve_layout()
    if layout.mode == "split":
        return layout.projects_dir / "standalone-posts"
    return layout.projects_dir / "PROJ-2026-10-standalone-posts"


def hook_bank_catalog() -> Path:
    override = globals().get("HOOK_BANK")
    if override is not None:
        return Path(override)
    env = os.environ.get("HOOK_BANK_CATALOG")
    if env:
        return Path(env)
    return resolve_layout().banks_dir / "hook-bank/catalog.json"


def __getattr__(name: str):
    if name == "PLUGIN":
        return plugin_root()
    if name == "ROOT":
        return plugin_root().parent
    if name == "PROJECT":
        return standalone_project()
    if name == "HOOK_BANK":
        return hook_bank_catalog()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

FORMATS = ["x-post", "x-long-post", "x-thread", "x-article", "linkedin-post", "carousel", "quote-card"]
THEMES = ["result", "problem", "belief", "trend", "question"]
ASKS = {"tofu": {"thesis", "comment-question"},   # written posts close on the point or a question, no follow line (HP§10)
        "mofu": {"thesis", "long-video", "comment-question"},
        "bofu": {"comment-resource"}}
LIMITS = {"x": 25000, "linkedin": 3000, "instagram": 2200}
SLIDE_CAP = {"instagram": 10}   # post_content.py posts 2-10 Instagram images; a LinkedIn document has no such cap (carousel.md)
LINKEDIN_BAND = (600, 1200)   # linkedin-post.md: roughly 600-1,200 characters of short lines

# Group callouts: "If you're a PM...", "Founders:", "Hey builders". Naming a situation ("If you've ever...") is fine.
CALLOUT = re.compile(
    r"^\s*(?:(?:if|when)\s+you(?:'re|\s+are)\s+an?\s+\w+|are\s+you\s+an?\s+\w+|hey\s+\w+|attention\s+\w+|calling\s+all|dear\s+\w+|"
    r"to\s+(?:all|every)\s+\w+|(?:pms?|founders?|builders?|engineers?|developers?|devs|marketers?|creators?|product\s+managers?|"
    r"small[-\s]business\s+owners?|business\s+owners?|recruiters?|designers?|leaders?)\s*[,:!]|"
    r"as\s+an?\s+(?!(?:result|rule|matter|whole|reminder|bonus|side|first|last|start|kid|child|teen|test|treat|joke)\b)\w+(?:\s+\w+)?\s*,)", re.I)


def straight(text: str) -> str:
    """Curly quotes to straight ones, so "If you’re a PM" meets the same patterns as "If you're a PM"."""
    return text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')


def is_callout(line: str):
    return CALLOUT.search(straight(line))
STAGED = re.compile(r"here'?s the thing|^honestly\?|let that sink in|buckle up|let'?s dive in|i'?m (?:thrilled|excited) to announce", re.I | re.M)
HYPE = re.compile(r"game[-\s]?changer|in today'?s fast[-\s]paced|\bunlock\b|\bleverage\b", re.I)   # a quoted or negated use can be fine
SERIES = re.compile(r"\bpart \d+ of \d+\b|\bfollow (?:me )?for more\b|\bfollow and repost\b|\bagree\?\s*$", re.I | re.M)
POINTER_END = re.compile(r"(?:here'?s (?:why|how|what)|why that happens|let me explain|a thread|thread\s*:?|below|read on|👇|⬇️|↓|:)\s*$", re.I)
NUMBERED = re.compile(r"^\s*\(?\d+\s*/\s*\d*\)?\s", re.M)
NUMBER = re.compile(r"\$\s?\d[\d,.]*[kKmMbB]?|\b\d[\d,.]*\s?(?:%|x\b|k\b|m\b)?")
SHIPPED = re.compile(r"\b(?:first|invented|shipped|launched|released|introduced|announced)\b", re.I)
# Names from inside Sid's setup (SKILL.md 'What Sid picks' 5): warn, since some ("a check") have plain uses too.
# Phase names (script_locked, rough_cut...) are caught as snake_case words in check_punchy.
INSIDER = re.compile(r"\b(?:checks|a check|the check|gates?|the script|validator|manifest)\b", re.I)
LINK = re.compile(r"https?://\S+|\bwww\.\S+", re.I)
CLOSE_HEADING = re.compile(r"tl;?dr|what (?:you|to) (?:should )?(?:actually )?do|takeaway|what i'?d do|bottom line|where to start", re.I)


class Report:
    def __init__(self, label: str):
        self.label, self.checks = label, []

    def add(self, check: str, status: str, detail: str, rule: str = "") -> None:
        self.checks.append({"check": check, "status": status, "detail": detail, "rule": rule})

    def fail(self, check, detail, rule=""):
        self.add(check, "FAIL", detail, rule)

    def warn(self, check, detail, rule=""):
        self.add(check, "WARN", detail, rule)

    def ok(self, check, detail="", rule=""):
        self.add(check, "PASS", detail, rule)

    @property
    def verdict(self) -> str:
        st = {c["status"] for c in self.checks}
        return "FIX" if "FAIL" in st else "REVIEW" if "WARN" in st else "READY"

    def as_dict(self) -> dict:
        return {"piece": self.label, "verdict": self.verdict, "checks": self.checks}


# ---------- shared text checks ----------

def first_line(text: str) -> str:
    return next((ln.strip() for ln in text.strip().splitlines() if ln.strip()), "")


def paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s+", " ", s.lower())).strip()


def check_opening(r: Report, line: str, what: str = "first line") -> None:
    if is_callout(line):
        r.fail("NO CALLOUT", f"{what} calls the audience out: {line[:80]!r}; name their situation instead", "README rule 4, HP§3")
    else:
        r.ok("NO CALLOUT")
    first_sentence = re.split(r"(?<=[.!?])\s", line, maxsplit=1)[0]
    if first_sentence.rstrip().endswith("?"):
        r.warn("NOT A QUESTION", f"{what} opens on a question (3% of top X first lines, 2% on LinkedIn); a claim usually beats it",
               "README rule 3")


def check_hygiene(r: Report, body: str, platform: str, where: str = "", length: bool = True) -> None:
    """Hashtags, dashes, invisible characters, length, emoji, staged and series lines, stock words. `where` prefixes the
    detail (a thread's post, the slides); length=False for text that isn't the post body (slides, card)."""
    pre = f"{where}: " if where else ""
    lint = lint_caption(body, platform)
    for c in lint["checks"]:
        if c["check"] in ("HASHTAGS", "DASHES", "INVISIBLE", "EMOJI") + (("LENGTH",) if length else ()) and c["status"] != "PASS":
            r.add(c["check"], c["status"], pre + c["detail"], "README rule 10, CODE")
    if STAGED.search(body):
        r.fail("NO STAGED LINES", f"{pre}staged or hype phrase {STAGED.search(body).group(0)!r}", "VOICE.md Never, ai-tells 4")
    if HYPE.search(body):
        r.warn("NO HYPE", f"{pre}{HYPE.search(body).group(0)!r}; fine only when quoted or negated", "VOICE.md Never")
    if SERIES.search(body):
        r.fail("NO SERIES TEMPLATE", f"{pre}{SERIES.search(body).group(0)!r} (in 4 of Sid's 5 weakest LinkedIn posts)", "README rule 9")
    _, rep = clean(body)
    if rep["lexicon"]:
        r.warn("PLAIN WORDS", pre + ", ".join(f"{h['find']} -> {h['suggest']}" for h in rep["lexicon"][:5]), "social-humanize")
    for s in rep["structures"]:
        r.warn("AI SHAPES", f"{pre}{s['name']}: {s['fix']}", "ai-tells")


def hook_bank_lines(own: str | None = None) -> list[str]:
    """Our hooks that went out or that Sid picked (status picked counts), minus this post's own (video == its id)."""
    try:
        hooks = json.loads(hook_bank_catalog().read_text(encoding="utf-8")).get("hooks", [])
    except (OSError, ValueError):
        return []
    return [h["text"] for h in hooks if h.get("kind") == "ours" and h.get("text") and not (own and h.get("video") == own)
            and (h.get("results") or h.get("status") in ("picked", "used", "posted", "live", "published", "approved"))]


def check_repeat(r: Report, line: str | None, own: str | None = None) -> None:
    if not line:
        return
    for old in hook_bank_lines(own):
        if difflib.SequenceMatcher(None, norm(line), norm(old)).ratio() >= 0.8:
            r.warn("NEW HOOK", f"first line is close to a used hook: {old[:80]!r} (repeats scored 0.5-0.7x)", "README rule 8")
            return


def check_ask(r: Report, body: str, stage: str | None, ask: str | None, resource: str | None, platform: str) -> None:
    if not stage:
        r.warn("STAGE", "no funnel stage; set stage tofu|mofu|bofu so the ask can be checked", "audience-profile")
        return
    if ask not in ASKS[stage]:
        r.fail("ASK FITS STAGE", f"ask {ask!r} doesn't fit {stage.upper()} ({', '.join(sorted(ASKS[stage]))})", "README stage table")
        return
    r.ok("ASK FITS STAGE", f"{ask} at {stage}")
    last = paragraphs(body)[-1] if paragraphs(body) else ""
    asks = lint_caption(body, platform)["asks"]
    if ask == "comment-resource":
        if not resource:
            r.fail("REAL RESOURCE", "BOFU needs the real resource (post.yaml resource); with none it is MOFU", "audience-profile")
        if not re.search(r"\bcomment\b[^.\n]*\b[A-Z]{3,}\b", body):
            r.fail("KEYWORD ASK", "a comment-resource close names the keyword in capitals (comment CHECKLIST ...)", "carousel.md")
    elif ask == "comment-question":
        if "?" not in last:
            r.warn("ASK IN CLOSE", "ask is comment-question but the last paragraph has no question", "post guides")
        elif platform == "linkedin":
            r.warn("CLOSING QUESTION", "a closing question gives no comment lift on LinkedIn (1.00x); Sid decides per post", "linkedin-post.md")
    elif ask == "long-video":
        if not re.search(r"\b(?:video|youtube|watch)\b", body, re.I):
            r.warn("ASK IN CLOSE", "ask is long-video but the post never says where the video is", "post guides")
    elif ask == "thesis" and asks:
        r.warn("ENDS ON THE POINT", f"ask is thesis (end on the point) but the text asks: {', '.join(asks)}", "post guides")
    if len(asks) > 1:
        r.warn("ONE ASK", f"{len(asks)} asks ({', '.join(asks)}); keep one", "reel-caption.md, README rule 9")


def check_claims(r: Report, body: str, claims: list[dict] | None) -> None:
    claims = claims or []
    bad = [c.get("id") or c.get("text", "?")[:30] for c in claims if not (c.get("text") and c.get("source"))]
    if bad:
        r.fail("CLAIMS SOURCED", f"claims with no text or source: {', '.join(map(str, bad))}", "README rule 7")
    unlisted = re.sub(r"(?m)^\s*\d{1,2}[.)]\s", " ", body)            # "1. " list markers are not figures
    nums = sorted({n.strip().rstrip(".") for n in NUMBER.findall(unlisted) if re.search(r"\d", n) and n.strip().rstrip(".")})
    joined = " ".join(c.get("text", "") for c in claims)
    if nums and not claims:
        r.fail("CLAIMS SOURCED", f"{len(nums)} number(s) in the post ({', '.join(nums[:5])}) and no claims list", "README rule 7")
    else:
        missing = [n for n in nums if norm(n) and norm(n) not in norm(joined)]
        if missing:
            r.warn("NUMBERS SOURCED", f"number(s) not in any claim: {', '.join(missing[:6])}", "README rule 7")
        elif not bad:
            r.ok("CLAIMS SOURCED", f"{len(claims)} claim(s)")
    unrecorded = [c.get("id") or c["text"][:30] for c in claims if c.get("kind") == "sid"
                  and not re.search(r"\.(md|json|yaml|jsonl|txt)\b|/|\"", str(c.get("source") or ""))]
    if unrecorded:
        r.fail("SID ON RECORD", f"claim(s) about Sid's own setup with no record as source: {', '.join(map(str, unrecorded))}; "
                                 "cite the memory note, manifest or his quoted words, or cut the claim", "SKILL.md 'What Sid picks' 6")
    sid = [c.get("id") or c["text"][:30] for c in claims if c.get("kind") == "sid"]
    if sid:
        r.warn("SID CONFIRMS", f"claim(s) from Sid's own experience, not in a source: {', '.join(map(str, sid))}; he confirms", "README rule 5")
    if SHIPPED.search(body) and not any(SHIPPED.search(c.get("text", "")) for c in claims):
        r.warn("WHO SHIPPED", f"{SHIPPED.search(body).group(0)!r} in the post; check who shipped what against a primary source "
                               "and list it as a claim", "README rule 7")


def check_hooks(r: Report, piece: dict, opener: str) -> None:
    opts = piece.get("hook_options") or []
    if len(opts) != 3:
        r.fail("THREE HOOKS", f"{len(opts)} hook option(s); write three, each with theme, curiosity and identification", "HP§10")
        return
    for n, o in enumerate(opts, 1):
        missing = [k for k in ("theme", "line", "curiosity", "identification") if not str(o.get(k) or "").strip()]
        if missing:
            r.fail("THREE HOOKS", f"hook {n} is missing {', '.join(missing)}", "HP§3, HP§10")
        elif o["theme"] not in THEMES:
            r.fail("THREE HOOKS", f"hook {n} theme {o['theme']!r} is not one of {', '.join(THEMES)}", "HP§2")
        elif is_callout(o["line"]):
            r.fail("NO CALLOUT", f"hook {n} calls the audience out: {o['line'][:70]!r}", "HP§3")
    if len({o.get("theme") for o in opts}) < 2:
        r.warn("THREE HOOKS", "all three hooks share one theme; vary them so Sid has a real choice", "HP§2")
    chosen = piece.get("hook")
    if chosen not in (1, 2, 3):
        r.warn("HOOK CHOSEN", "no hook chosen yet (post.yaml hook: 1-3)", "HP§10")
    elif norm(opts[chosen - 1].get("line", "")) not in norm(opener) and norm(opener) not in norm(opts[chosen - 1].get("line", "")):
        r.warn("HOOK CHOSEN", f"the draft opens {opener[:60]!r}, not hook {chosen}", "HP§10")
    else:
        r.ok("THREE HOOKS", f"hook {chosen} leads")


# ---------- per format ----------

SENTENCE = re.compile(r"[^.!?\n]+[.!?]*")


def check_punchy(r: Report, body: str, fmt: str) -> None:
    """Sid's rule (README rule 13, 2026-10-18): full content in short punchy lines; no sentence over 20 words."""
    sents = [s.strip() for s in SENTENCE.findall(re.sub(r"`[^`]*`", "x", body)) if len(s.split()) > 0]
    lens = [len(s.split()) for s in sents]
    long = [s for s in sents if len(s.split()) > 20]
    if long:
        r.warn("SHORT SENTENCES", f"{len(long)} sentence(s) over 20 words, e.g. {long[0][:70]!r}; split unless this post needs the longer line", "README rule 13")
    elif lens and sum(lens) / len(lens) > 12:
        r.warn("SHORT SENTENCES", f"sentences average {sum(lens) / len(lens):.0f} words (aim about 12)", "README rule 13")
    else:
        r.ok("SHORT SENTENCES")
    inside = re.findall(r"`[^`]+`|\b[a-z]+_[a-z_]+\b|\b\w+\.(?:py|md|yaml|json)\b", body)
    inside += [m.group(0).lower() for m in INSIDER.finditer(re.sub(r"`[^`]*`", " ", body))]
    if inside:
        r.warn("PLAIN WORDS FOR OUTSIDERS", f"insider terms {sorted(set(inside))[:4]}; say what they do in everyday words (Sid 2026-10-18: 'too technical')",
               "SKILL.md 'What Sid picks' 5")
    if fmt == "x-thread":
        r.warn("NO THREAD", "a thread only when Sid asks or an approved plan slot says x-thread; otherwise make it an X long post", "README rule 13")


X_ARROWS = re.compile(r"(?m)^\s*(?:→|->)\s*\S")
PAYOUT = re.compile(r"\b(payouts?|get paid|monetiz\w*|creator (?:revenue|payments?)|earn(?:ings)?)\b", re.I)


def check_x_style(r: Report, body: str) -> None:
    """Arrow lists are LinkedIn's (Sid 2026-11-14, again 2026-11-18). A warning: his words name LinkedIn's arrows, not
    a ban on X lists, so a numbered list on X is fine."""
    if X_ARROWS.search(body):
        r.warn("X PLAIN LINES", "arrow-list lines are LinkedIn's style; on X use a numbered list or short lines "
               "(Sid 2026-11-14 'use things like > on linkedin', 2026-11-18 'posts should be differnet for linkedin and X')",
               "x-long-post.md")


# Sid 2026-11-30, on "the us is behind" in the countries post: "i know it's lower case but US should be capitalized or
# any acronyms in most cases because now it reads us and can be confusing". Lowercase X copy keeps acronyms in capitals.
X_ACRONYMS = re.compile(r"\b(ai|uae|uk|usa|eu|api|apis|llm|llms|gpu|gpus|cpu|ceo|ceos|cto|ipo|mcp|sdk|pdf|ui|ux|nyc|gdp|"
                        r"agi|nasa|ibm|aws|gpt|tsmc|sf)\b")
X_THE_US = re.compile(r"\b(?:the|in the|of the) us\b")


def check_x_acronyms(r: Report, body: str) -> None:
    """X copy is lowercase, but acronyms stay in capitals (US, UAE, AI, API). 'us' counts only after 'the'."""
    hits = sorted({m.group(0) for m in X_ACRONYMS.finditer(body)}
                  | {"us" for _ in X_THE_US.finditer(body)})
    if hits:
        r.fail("ACRONYMS IN CAPITALS", f"lowercase acronym(s) {', '.join(repr(h) for h in hits)}; write {', '.join(h.upper() for h in hits)} "
               "(Sid 2026-11-30: 'now it reads us and can be confusing')", "x-post.md")


def post_section(text: str) -> str:
    """A copy file (publish/social/copy/<platform>.md) keeps notes, a hook table and a checks list around a '## Post'
    section; only that section is the post. Files without one are the post as they are."""
    m = re.search(r"(?m)^##\s+Post\s*$", text)
    if not m:
        return text
    rest = text[m.end():]
    end = re.search(r"(?m)^(#{1,3}\s|\*\*Pairs with)", rest)
    return rest[:end.start()] if end else rest


def check_pair(r: Report, x_body: str, li_body: str) -> None:
    """The X post must not be the LinkedIn post reflowed. Word-sequence similarity: approved pairs written after
    Sid's 2026-11-14 rule run 0.02-0.71; identical pairs (1.00) went out before it."""
    import difflib
    a = re.findall(r"[a-z0-9']+", x_body.lower())
    b = re.findall(r"[a-z0-9']+", li_body.lower())
    if not a or not b:
        return
    ratio = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
    if ratio >= 0.80:
        r.fail("NOT THE LINKEDIN POST", f"{ratio:.2f} of the words match the LinkedIn post in order: write X for X "
               "(plain lines, its own opener), don't reflow LinkedIn (Sid 2026-11-14 and 2026-11-18)", "x-long-post.md")
    elif ratio >= 0.60:
        r.warn("NOT THE LINKEDIN POST", f"{ratio:.2f} of the words match the LinkedIn post in order; make X read like X",
               "x-long-post.md")
    else:
        r.ok("NOT THE LINKEDIN POST", f"{ratio:.2f} overlap with LinkedIn")


def sibling_linkedin(path: Path) -> Path | None:
    for name in ("linkedin.md", "linkedin.txt"):
        q = path.parent / name
        if q.is_file() and q != path:
            return q
    return None


def check_x_post(r: Report, body: str) -> None:
    check_x_style(r, body)
    n = len(body)
    (r.fail if n > 280 else r.ok)("LENGTH 280", f"{n} characters" + ("; over 280 is an x-long-post" if n > 280 else ""), "x-post.md")
    if len(paragraphs(body)) > 2:
        r.warn("ONE BEAT", f"{len(paragraphs(body))} paragraphs; the format is the claim plus one or two lines of support", "x-post.md")
    if LINK.search(body):
        r.warn("LINK IN REPLY", "link in the body; it goes in a self-reply (post.yaml reply)", "x-post.md")


def check_x_long(r: Report, body: str) -> None:
    check_x_style(r, body)
    paras = paragraphs(body)
    if len(body) <= 280:
        r.warn("LONG POST", f"{len(body)} characters; at this length it is an x-post", "x-long-post.md")
    if paras and "\n" in paras[0]:
        r.fail("LINE 1 OWN PARAGRAPH", "the first paragraph runs over several lines; line 1 stands alone (96-98% of long posts)", "x-long-post.md")
    else:
        r.ok("LINE 1 OWN PARAGRAPH")
    fl = first_line(body)
    if len(fl) > 110:
        r.warn("SHORT FIRST LINE", f"{len(fl)} characters (top median 77); the fold comes after about 4 lines", "x-long-post.md")
    if re.match(r"(?i)^(?:every time you|\w+ is (?:a|an|the|when)\b|what is\b)", fl):
        r.warn("RESULT, NOT DEFINITION", "opens on a definition (Sid's definition opener scored 0.6x)", "x-long-post.md")
    if LINK.search(body):
        r.warn("LINK IN REPLY", "link in the body; it goes in a self-reply (post.yaml reply)", "x-long-post.md")


def split_thread(text: str) -> list[str]:
    return [post_body(x) for x in re.split(r"(?m)^---\s*$", text) if post_body(x)]


def check_thread(r: Report, posts: list[str]) -> None:
    n = len(posts)
    if n < 2:
        r.fail("THREAD LENGTH", f"{n} post(s); separate posts with a line holding only ---, or make it a long post", "x-thread.md")
        return
    (r.warn if not 3 <= n <= 5 else r.ok)("THREAD LENGTH", f"{n} posts (most of the best threads have 3-5)", "x-thread.md")
    head = posts[0]
    if POINTER_END.search(head.strip()):
        r.fail("POST 1 STANDS ALONE", f"post 1 ends pointing onward ({head.strip()[-40:]!r}); Sid's pointer heads scored 0.3x", "x-thread.md")
    elif not NUMBER.search(head) and len(head) < 200:
        r.warn("POST 1 STANDS ALONE", "post 1 has no number and is short; it carries the claim and the key number", "x-thread.md")
    else:
        r.ok("POST 1 STANDS ALONE")
    if any(NUMBERED.search(p) for p in posts):
        r.fail("NO NUMBERING", "a post starts with 1/ style numbering; the numbered recaps sit at 0.9-1.0x", "x-thread.md")
    for i, p in enumerate(posts[1:], 2):
        if len(paragraphs(p)) > 3 or len(p) > 900:
            r.warn("ONE BEAT PER POST", f"post {i} carries {len(paragraphs(p))} paragraphs / {len(p)} characters; one beat each", "x-thread.md")
    linked = [i for i, p in enumerate(posts, 1) if LINK.search(p)]
    if linked and linked != [n]:
        r.warn("LINK LAST", f"link(s) in post(s) {linked}; the link goes in the last post", "x-thread.md")
    check_opening(r, first_line(head), "post 1")


FENCE = re.compile(r"(?ms)^```.*?^```[ \t]*$")
GUIDE_TITLE = re.compile(r"\bhow (?:i|to)\b|\bsetup\b|\bset up\b|\bguide\b|\binstall", re.I)
PREREQ_HEADING = re.compile(r"what you need|before you start|prerequisites|requirements|you'?ll need", re.I)
PAYLOAD_HEADING = re.compile(r"copy this|the whole setup|full prompt|the template|copy[- ]paste", re.I)
STEP_HEADING = re.compile(r"^(?:step\s*\d+|\d+[.):])", re.I)
MID_PLUG = re.compile(r"newsletter|substack|telegram|discord|subscribe|join (?:my|the) (?:community|group)|read part \d|part \d of \d", re.I)


def is_guide(text: str, piece: dict | None = None) -> bool:
    """A setup-guide Article (x-article-guide.md): set `article_type: guide` on the piece, or a how-to title with code."""
    if piece and piece.get("article_type"):
        return piece["article_type"] == "guide"
    title = text.strip().splitlines()[0] if text.strip() else ""
    return bool(GUIDE_TITLE.search(title)) and len(FENCE.findall(text)) >= 2


def check_guide(r: Report, text: str, heads: list[str]) -> None:
    """The setup-guide rules (x-article-guide.md, approved 2026-10-21)."""
    blocks = len(FENCE.findall(text))
    if blocks == 0:
        r.fail("PASTE BLOCKS", "a setup guide has real copy blocks; a how-to without them reaches less than half as far", "x-article-guide.md")
    elif blocks < 2:
        r.warn("PASTE BLOCKS", f"{blocks} code block (the median guide has 9-10)", "x-article-guide.md")
    else:
        r.ok("PASTE BLOCKS", f"{blocks} code blocks")
    if not any(PREREQ_HEADING.search(h) for h in heads[:3]):
        r.warn("WHAT YOU NEED", "no 'What you need' section near the top; accounts, keys and costs go before step 1", "x-article-guide.md")
    if not any(PAYLOAD_HEADING.search(h) for h in heads[-3:]):
        r.warn("PAYLOAD", "no payload section near the end ('The whole setup (copy this)')", "x-article-guide.md")
    steps = [h for h in heads if STEP_HEADING.search(h)]
    if steps and not 5 <= len(steps) <= 12:
        r.warn("STEPS", f"{len(steps)} numbered steps (the guides run 5-12)", "x-article-guide.md")
    prose = FENCE.sub("", text)
    parts = prose.split("\n## ")
    plugs = [m.group(0) for p in parts[:-1] for m in MID_PLUG.finditer(p)]
    if plugs:
        r.warn("NO MID PLUGS", f"plug before the last section: {', '.join(plugs[:3])}; one ask, at the end", "x-article-guide.md")


# Field guide (x-article-guide.md "Field guide", Sid 2026-10-22, after the @N01ennn "Turn Opus 5.5 Into a Studio" study:
# 823k views, 1,476 bookmarks at 8.4k followers): trending words tied into one idea, numbered parts each with Sid's own
# practice as proof, a setup to copy, sources.
PART_HEADING = re.compile(r"^(?:part\s*\d+|\d+[.):]\s)", re.I)
SOURCES_HEADING = re.compile(r"^(?:sources?|references|further reading|what i read)\b", re.I)
FIELD_PAYLOAD = re.compile(r"copy this|a setup you can copy|the whole setup|copy[- ]paste|set it up this week", re.I)
FIRST_PERSON = re.compile(r"\b(?:i|i'm|i've|i'd|my|we|our|us)\b", re.I)
IMAGE_SLOT = re.compile(r"(?m)^\[IMAGE \d+")
WORDS_PER_FIGURE = 400


def sections(text: str) -> list[tuple[str, str]]:
    """[(heading, prose)] for every '## ' section, code blocks removed."""
    out, cur, buf = [], None, []
    for ln in FENCE.sub("", text).splitlines():
        if ln.startswith("## "):
            if cur is not None:
                out.append((cur, "\n".join(buf)))
            cur, buf = ln[3:].strip(), []
        elif cur is not None:
            buf.append(ln)
    if cur is not None:
        out.append((cur, "\n".join(buf)))
    return out


def check_duplicates(r: Report, text: str) -> None:
    """A paragraph pasted twice (the viral field guide repeated a whole section and nobody caught it)."""
    seen, dup = set(), []
    for p in paragraphs(FENCE.sub("", text)):
        key = " ".join(re.findall(r"[a-z0-9']+", p.lower()))
        if len(key) < 120:
            continue
        if key in seen:
            dup.append(p[:60])
        seen.add(key)
    if dup:
        r.warn("DUPLICATE TEXT", f"{len(dup)} paragraph(s) appear twice, e.g. {dup[0]!r}...", "x-article-guide.md")


def check_field_guide(r: Report, text: str, heads: list[str], piece: dict | None) -> None:
    """The field-guide rules (x-article-guide.md, Field guide)."""
    piece = piece or {}
    body = FENCE.sub("", text)
    opening = body.split("\n## ", 1)[0]
    idea = str(piece.get("one_idea") or "").strip()
    norm = lambda x: " ".join(re.findall(r"[a-z0-9']+", x.lower()))  # noqa: E731
    if not idea:
        r.fail("ONE IDEA", "set one_idea on the piece: the line that ties the trending words together "
                           "(\"they look like three trends; they're one stack\")", "x-article-guide.md")
    elif norm(idea) not in norm(opening):
        r.fail("ONE IDEA", f"the one idea ({idea[:60]!r}) is not in the opening, before the first section", "x-article-guide.md")
    else:
        r.ok("ONE IDEA")
    secs = sections(text)
    parts = [(h, p) for h, p in secs if PART_HEADING.search(h)]
    if len(parts) < 3:
        r.fail("PARTS", f"{len(parts)} numbered parts ('Part 1: ...'); a field guide has 3-6", "x-article-guide.md")
    else:
        if len(parts) > 6:
            r.warn("PARTS", f"{len(parts)} parts; 3-6 keeps it one idea", "x-article-guide.md")
        own = [h for h, p in parts if FIRST_PERSON.search(p)]
        if len(own) * 2 < len(parts):
            r.fail("OWN PROOF", f"Sid's own practice shows in {len(own)} of {len(parts)} parts; at least half carry what he "
                                "runs (a summary of other people's work is not proof)", "x-article-guide.md")
        else:
            r.ok("OWN PROOF", f"{len(own)} of {len(parts)} parts")
            bare = [h for h, p in parts if not FIRST_PERSON.search(p)]
            if bare:
                r.warn("OWN PROOF", f"no first-hand line in: {', '.join(b[:40] for b in bare[:3])}", "x-article-guide.md")
    src = next((p for h, p in secs if SOURCES_HEADING.search(h)), None)
    if src is None:
        r.fail("SOURCES", "no 'Sources' section: name, title and link for every source the piece leans on", "x-article-guide.md")
    elif len(LINK.findall(src)) < 2:
        r.fail("SOURCES", "the Sources section has fewer than 2 links", "x-article-guide.md")
    else:
        r.ok("SOURCES", f"{len(LINK.findall(src))} links")
    if not any(FIELD_PAYLOAD.search(h) for h in heads):
        r.fail("COPY THIS", "no 'A setup you can copy' section: the reader leaves with steps or a block to paste", "x-article-guide.md")
    terms = [str(t).strip() for t in piece.get("wave_terms") or [] if str(t).strip()]
    title = text.strip().splitlines()[0] if text.strip() else ""
    if not terms:
        r.warn("WAVE CHECK", "no wave_terms on the piece: run the wave check (the top AI Articles of the last 14 days) "
                             "and lead the title with the hot word", "x-article-guide.md")
    elif not any(t.lower() in title.lower() for t in terms):
        r.warn("WAVE CHECK", f"the title has none of the wave terms ({', '.join(terms[:4])})", "x-article-guide.md")
    words = len(re.findall(r"\b[\w'’]+\b", body))
    figs = len(IMAGE_SLOT.findall(text))
    if figs == 0 or words / figs > WORDS_PER_FIGURE:
        r.warn("FIGURES", f"{figs} figure slot(s) for {words} words; a field guide carries about one numbered summary card "
                          f"per {WORDS_PER_FIGURE - 100}-{WORDS_PER_FIGURE} words ([IMAGE n: FIG. n ...])", "x-article-guide.md")


def check_article(r: Report, text: str, guide: bool = False, piece: dict | None = None) -> None:
    code_free = FENCE.sub("", text)                  # code blocks are not prose: keep them out of words and paragraphs
    lines = [ln for ln in code_free.strip().splitlines()]
    title = lines[0][2:].strip() if lines and lines[0].startswith("# ") else ""
    if not title:
        r.fail("TITLE", "an Article draft starts with '# Title'", "x-article.md")
    else:
        if len(title) > 100:
            r.warn("TITLE", f"title is {len(title)} characters; the card shows a short claim, build report or how-to", "x-article.md")
        if title.endswith("?"):
            r.warn("TITLE", "question title; the top titles are a flat claim, a build report or a how-to", "x-article.md")
        check_opening(r, title, "title")
    heads = [ln[3:].strip() for ln in lines if ln.startswith("## ")]
    top = 20 if guide else 16                        # a guide adds what-you-need, mistakes, limits and payload to 5-12 steps
    if len(heads) < 3:
        r.fail("SECTIONS", f"{len(heads)} section heading(s); an Article runs 5-16 claim or question headings", "x-article.md")
    elif not 5 <= len(heads) <= top:
        r.warn("SECTIONS", f"{len(heads)} sections (the sample runs 5-{top})", "x-article.md")
    else:
        r.ok("SECTIONS", f"{len(heads)} sections")
    body = "\n".join(ln for ln in lines[1:] if not ln.startswith("#"))
    words = len(re.findall(r"\b[\w'’]+\b", body))
    if words < 800:
        r.fail("ARTICLE LENGTH", f"{words} words; an Article is 1,000+ words (or it's a long post)", "x-article.md")
    elif words < 1000 or words > 5000:
        r.warn("ARTICLE LENGTH", f"{words} words (the sample runs 1,000-4,900)", "x-article.md")
    else:
        r.ok("ARTICLE LENGTH", f"{words} words")
    first = next((p for p in paragraphs(body)), "")
    if len(first) > 320:
        r.warn("OPENING", f"first paragraph is {len(first)} characters; the card previews about 170, so the frustration or scene comes first", "x-article.md")
    field = bool(piece and piece.get("article_type") == "field-guide")
    if heads and not CLOSE_HEADING.search(heads[-1]) and not (guide and PAYLOAD_HEADING.search(heads[-1])) \
            and not (field and SOURCES_HEADING.search(heads[-1])):
        r.warn("CLOSE", f"last section {heads[-1]!r}; the top Articles close on a TLDR or 'what you should actually do'"
               + (" (a guide may close on its payload)" if guide else ""), "x-article.md")
    if re.search(r"share your (?:own )?stor", body, re.I):
        r.fail("CLOSE", "ends on 'share your story' with no claim (gregisenberg 0.6x)", "x-article.md")
    long_paras = sum(1 for p in paragraphs(body) if len(p) > 500)
    if long_paras > 2:
        r.warn("PARAGRAPHS", f"{long_paras} paragraphs over 500 characters (the sample runs 120-320)", "x-article.md")
    check_duplicates(r, text)
    if guide:
        check_guide(r, text, heads)
    if field:
        check_field_guide(r, text, heads, piece)


def check_linkedin(r: Report, body: str) -> None:
    fl = first_line(body)
    (r.warn if len(fl) > 140 else r.ok)("PREVIEW 140", f"first line {len(fl)} characters (top posts fit it in 140)", "linkedin-post.md")
    head = body[:140]
    if "\n" not in head and len(body) > 140:
        r.warn("BREAK IN PREVIEW", "no line break inside the first 140 characters (76-77% of top posts have one)", "linkedin-post.md")
    if not re.search(r"[.!?:]", head):
        r.warn("SENTENCE IN PREVIEW", "no complete sentence inside the 140-character preview", "linkedin-post.md")
    n = len(body)
    lo, hi = LINKEDIN_BAND
    if n < lo or n > hi:
        r.warn("LENGTH", f"{n} characters; full content in short lines runs about 600-1,200", "linkedin-post.md, README rule 13")
    else:
        r.ok("LENGTH", f"{n} characters")
    if LINK.search(body):
        r.fail("NO LINK IN BODY", "links in the body score 0.69x; put it in the first comment (post.yaml first_comment) and say so", "linkedin-post.md")
    if re.search(r"(?m)^\s*[-*•]\s+\S", body):
        r.warn("ARROW LISTS", "LinkedIn lists use → lines, not - or * bullets (Sid 2026-11-14)", "linkedin-post.md")
    if re.search(r"\bpart\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(of|in)\b|\bfollow (me )?for (more|the rest)\b", body, re.I):
        r.fail("SERIES TEMPLATE", "no 'Part N of 8' or 'follow for more' on LinkedIn: 4 of Sid's 5 weakest posts used it (0.6x)", "linkedin-post.md")


def check_caption(r: Report, body: str, platform: str) -> None:
    fl = first_line(body)
    if platform == "instagram":
        (r.warn if len(fl) > 125 else r.ok)("PREVIEW 125", f"first line {len(fl)} characters (top carousels median 52)", "carousel.md")
        if LINK.search(body):
            r.warn("LINK IN BIO", "Instagram captions aren't clickable; say where the link is", "platforms.md")
    elif platform == "linkedin":
        (r.warn if len(fl) > 140 else r.ok)("PREVIEW 140", f"first line {len(fl)} characters", "linkedin-post.md")
        if LINK.search(body):
            r.fail("NO LINK IN BODY", "put the link in the first comment", "linkedin-post.md")


def check_slides(r: Report, spec: dict, platform: str, stage: str | None, resource: str | None) -> None:
    cover, slides, close = spec.get("cover") or {}, spec.get("slides") or [], spec.get("close") or {}
    claim = (cover.get("claim") or "").strip()
    if not claim:
        r.fail("COVER CLAIM", "slides.json has no cover.claim", "carousel.md")
    else:
        words = len(claim.split())
        (r.warn if words > 14 else r.ok)("COVER CLAIM", f"{words} words: {claim[:70]!r}", "carousel.md")
        check_opening(r, claim, "cover")
        if cover.get("key") and cover["key"].lower() not in claim.lower():
            r.fail("COVER KEY WORDS", f"cover.key {cover['key']!r} isn't in the claim", "carousel.md")
    total = 1 + len(slides) + (1 if close else 0)
    cap = SLIDE_CAP.get(platform)
    if cap and total > cap:
        r.fail("SLIDE COUNT", f"{total} slides; post_content.py takes 2-{cap} on {platform} (keep to {cap})", "carousel.md, CODE")
    elif total < 3:
        r.fail("SLIDE COUNT", f"{total} slides; cover, at least one point and a close", "carousel.md")
    else:
        r.ok("SLIDE COUNT", f"{total} slides")
    dense_ok = bool(str(spec.get("allow_dense") or "").strip())
    for i, s in enumerate(slides, 2):
        title = (s.get("title") or "").strip()
        if not title:
            r.fail("SLIDE TITLE", f"slide {i} has no title (the point, 3-5 words)", "carousel.md")
        elif len(title.split()) > 7:
            r.warn("SLIDE TITLE", f"slide {i} title is {len(title.split())} words (the top tip slides use 3-5)", "carousel.md")
        pieces = len(s.get("lines") or []) + (1 if s.get("example") else 0)
        if pieces > 3 and not dense_ok:
            r.fail("3 LINES PER SLIDE", f"slide {i} carries {pieces} lines (example counts as one); dense slides need Sid's OK in allow_dense", "carousel.md")
        for ln in s.get("lines") or []:
            if len(ln) > 90:
                r.warn("SHORT LINES", f"slide {i} line is {len(ln)} characters: {ln[:50]!r}", "carousel.md")
    with_example = sum(1 for s in slides if (s.get("example") or "").strip())
    if slides and with_example * 2 < len(slides):
        r.warn("SHOW THE REAL THING", f"{with_example} of {len(slides)} point slides carry a worked example (the code, command or file line); "
                                      "the carousel with an example on every slide won Sid's blind pick", "SKILL.md 'What Sid picks' 3")
    if not (close.get("line") or "").strip():
        r.fail("CLOSING SLIDE", "slides.json has no close.line (the takeaway, or the keyword at BOFU)", "carousel.md")
    if stage == "bofu" and not (close.get("keyword") and resource):
        r.fail("KEYWORD CLOSE", "a BOFU carousel closes on the comment keyword for a real resource (close.keyword, post.yaml resource)", "carousel.md")
    if platform == "instagram":
        alts = spec.get("alt") or []
        if len(alts) < total:
            r.fail("ALT TEXT", f"{len(alts)} alt text(s) for {total} images; one plain sentence each", "platforms.md")


def check_card(r: Report, card: dict, caption: str, platform: str, own: str | None = None) -> None:
    text = (card.get("text") or "").strip()
    if not text and not card.get("image"):
        r.fail("CARD TEXT", "card.json has no text (or proof image)", "quote-card.md")
        return
    words = len(text.split())
    if words > 40:
        r.fail("CARD LENGTH", f"{words} words; one line or one short list, read at a glance", "quote-card.md")
    elif words > 25:
        r.warn("CARD LENGTH", f"{words} words; one line or one short list", "quote-card.md")
    else:
        r.ok("CARD LENGTH", f"{words} words")
    if text and norm(text) in norm(caption):
        r.fail("CAPTION ADDS", "the caption repeats the card's words; it says why it's true or where it came from", "quote-card.md")
    if len(caption) > 150:
        r.warn("SHORT CAPTION", f"caption {len(caption)} characters (the proxies run 120-150 or fewer)", "quote-card.md")
    if platform == "instagram" and not card.get("alt"):
        r.fail("ALT TEXT", "card.json needs alt (one plain sentence)", "platforms.md")
    if text:
        check_opening(r, text, "card")
        check_repeat(r, text, own)


# ---------- entry points ----------

def check_text(text: str, fmt: str, platform: str, stage: str | None = None, ask: str | None = None,
               piece: dict | None = None, claims: list | None = None, resource: str | None = None,
               spec: dict | None = None, label: str | None = None, post_id: str | None = None) -> Report:
    r = Report(label or f"{platform} {fmt}")
    text = strip_invisible(text)[0]
    # any open marker, with or without a note inside and with a straight or curly apostrophe ("[Sid's take? the ROI line]")
    open_takes = len(re.findall(r"\[Sid[\u2019']s take\?[^\]]*\]", text))
    if open_takes:                                    # a line that states his view without a record; never goes out like this
        r.fail("SID TAKE OPEN", f"{open_takes} line(s) marked [Sid's take?]; Sid confirms or rewrites them, then re-export", "SKILL.md step 3")
    found = private_scan(text)                        # home paths, drives, emails, keys, private names (article_scrub.py)
    bad = [f"{f['kind']} '{f['match']}' (line {f['line']})" for f in found if f["level"] == "FAIL"]
    if bad:
        r.fail("PRIVATE", "; ".join(bad[:4]) + ("; ..." if len(bad) > 4 else "") + " (article_scrub.py --fix for paths)", "AGENTS.md rule 12")
    soft = [f"{f['kind']} '{f['match']}'" for f in found if f["level"] == "WARN"]
    if soft:
        r.warn("INTERNAL NAMES", "; ".join(soft[:3]) + "; readers don't know these", "posts-plain-for-outsiders")
    if fmt == "x-thread":
        posts = split_thread(text)
        body = "\n\n".join(posts)
        for i, p in enumerate(posts, 1):
            check_hygiene(r, p, "x", f"post {i}")
        opener = first_line(posts[0]) if posts else ""
        check_thread(r, posts)
        check_punchy(r, body, fmt)
    elif fmt == "x-article":
        body = re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()
        opener = body.splitlines()[0][2:] if body.startswith("# ") else first_line(body)
        check_hygiene(r, re.sub(r"(?m)^#{1,6}\s+", "", body), "x")   # heading markers only; a real #tag still fails
        check_article(r, body, is_guide(body, piece), piece)
    else:
        body = post_body(post_section(text))
        opener = first_line(body)
        check_hygiene(r, body, platform)
        if PAYOUT.search(body):   # Sid 2026-10-21: "I honestly don't care about payment, bro."
            r.warn("REACH, NOT PAYOUT", f"{PAYOUT.search(body).group(0)!r}: a support ask is about reach, never payouts",
                   "batch-notes 2026-10-21")
        if fmt not in ("carousel", "quote-card"):
            check_opening(r, opener)
            check_punchy(r, body, fmt)
        if fmt == "x-post":
            check_x_post(r, body)
        elif fmt == "x-long-post":
            check_x_long(r, body)
        elif fmt == "linkedin-post":
            check_linkedin(r, body)
        else:
            check_caption(r, body, platform)
    if fmt not in ("quote-card",):
        check_repeat(r, (spec or {}).get("cover", {}).get("claim") if fmt == "carousel" and spec else opener, post_id)
    if fmt == "carousel" and spec is not None:
        check_slides(r, spec, platform, stage, resource)
        opener = (spec.get("cover") or {}).get("claim") or opener
        body_all = body + "\n" + "\n".join([opener] + [" ".join([s.get("title", ""), *s.get("lines", []), s.get("example") or ""])
                                                       for s in spec.get("slides") or []] + [(spec.get("close") or {}).get("line", "")])
    else:
        body_all = body
    if platform == "x":
        check_x_acronyms(r, body)
    if fmt == "quote-card" and spec is not None:
        check_card(r, spec, body, platform, post_id)
        opener = spec.get("text") or opener
        body_all = body + "\n" + (spec.get("text") or "")
    if fmt in ("carousel", "quote-card") and spec is not None:
        spec_text = body_all[len(body):].strip()
        if spec_text:
            check_hygiene(r, spec_text, platform, "slides" if fmt == "carousel" else "card", length=False)
    if stage or ask:
        check_ask(r, body_all if fmt != "carousel" else body_all, stage, ask, resource, platform)
    if claims is not None:
        check_claims(r, body_all, claims)
    if piece is not None:
        check_hooks(r, piece, opener)
    return r


def check_post(folder: Path, only: str | None = None) -> list[Report]:
    data = yaml.safe_load((folder / "post.yaml").read_text(encoding="utf-8")) or {}
    out = []
    top = Report(f"{data.get('id', folder.name)} post.yaml")
    if data.get("stage") not in ASKS:
        top.fail("STAGE", f"stage {data.get('stage')!r}; set tofu, mofu or bofu", "audience-profile")
    if str(data.get("pillar")) not in ("1", "2", "3", "4"):
        top.warn("PILLAR", f"pillar {data.get('pillar')!r}; set 1-4 (audience-profile)", "audience-profile")
    if not str(data.get("point") or "").strip():
        top.fail("THE POINT", "post.yaml has no point: one sentence of the idea's own point that every piece argues", "SKILL.md 'What Sid picks' 1")
    if not data.get("claims") and data.get("claims") != []:
        top.fail("CLAIMS", "post.yaml has no claims list", "README rule 7")
    if top.checks:
        out.append(top)
    project = folder.parent.parent
    for p, v in (data.get("platforms") or {}).items():
        if only and p != only:
            continue
        fmt = v.get("format")
        if fmt not in FORMATS:
            r = Report(f"{p}")
            r.fail("FORMAT", f"format {fmt!r} is not one of {', '.join(FORMATS)}")
            out.append(r)
            continue
        draft = folder / v.get("draft", f"{p}.md")
        if not draft.is_file():
            r = Report(f"{p} {fmt}")
            r.fail("DRAFT", f"no draft {draft.name}")
            out.append(r)
            continue
        spec = None
        key = "slides" if fmt == "carousel" else "card" if fmt == "quote-card" else None
        if key:
            sp = folder / (v.get(key) or "")
            spec = json.loads(sp.read_text(encoding="utf-8")) if sp.is_file() else {}
        if not v.get("hook_options"):   # a carousel or card on two platforms shares one set of hooks
            twin = next((w for q, w in (data.get("platforms") or {}).items() if q != p and w.get("format") == fmt and w.get("hook_options")), None)
            v = {**v, **({"hook_options": twin["hook_options"], "hook": twin.get("hook")} if twin else {})}
        r = check_text(draft.read_text(encoding="utf-8"), fmt, p, data.get("stage"), v.get("ask"), v, data.get("claims") or [],
                       data.get("resource"), spec, f"{p} {fmt}", data.get("id") or folder.name)
        if key and not spec:
            r.fail("COPY SPEC", f"no {v.get(key)} for the {fmt}", f"{fmt}.md")
        if p == "linkedin" and fmt == "linkedin-post" and re.search(r"link in the comments|first comment", draft.read_text(encoding="utf-8"), re.I) \
                and not v.get("first_comment"):
            r.warn("FIRST COMMENT", "the post says the link is in the comments; put the link in post.yaml first_comment", "linkedin-post.md")
        body = project / v["body"] if v.get("body") else None
        if not body or not body.is_file():
            (r.fail if v.get("status") == "ready" else r.warn)("EXPORTED", "no posting-clean body yet; run standalone_post.py export", "Phase D")
        else:
            import hashlib
            if hashlib.sha256(body.read_bytes()).hexdigest() != v.get("body_sha256"):
                r.fail("EXPORTED", f"{v['body']} changed since export; re-export", "Phase D")
            elif fmt not in ("x-thread", "x-article") and post_body(strip_invisible(draft.read_text(encoding='utf-8'))[0]).strip() != body.read_text(encoding="utf-8").strip():
                r.fail("EXPORTED", f"the draft changed after export; run standalone_post.py export {data.get('id')}", "Phase D")
            elif re.match(r"\A---\n", body.read_text(encoding="utf-8")):
                r.fail("EXPORTED", "the body file starts with frontmatter", "Phase D")
            else:
                r.ok("EXPORTED", v["body"])
        out.append(r)
    plats = data.get("platforms") or {}
    if "x" in plats and "linkedin" in plats and (not only or only == "x"):
        xd, ld = folder / plats["x"].get("draft", "x.md"), folder / plats["linkedin"].get("draft", "linkedin.md")
        xr = next((q for q in out if q.label.startswith("x ")), None)
        if xd.is_file() and ld.is_file() and xr is not None and plats["x"].get("format") in ("x-post", "x-long-post"):
            check_pair(xr, post_body(post_section(xd.read_text(encoding="utf-8"))), post_body(post_section(ld.read_text(encoding="utf-8"))))
    return out


def render(reports: list[Report]) -> str:
    lines = []
    for r in reports:
        lines.append(f"{r.label}: {r.verdict}")
        for c in r.checks:
            if c["status"] != "PASS":
                lines.append(f"  {c['status']:<5} {c['check']:<20} {c['detail']}" + (f"  [{c['rule']}]" if c["rule"] else ""))
    return "\n".join(lines)


def resolve(target: str) -> Path:
    p = Path(target)
    if (p / "post.yaml").is_file():
        return p
    q = standalone_project() / "posts" / target
    if (q / "post.yaml").is_file():
        return q
    sys.exit(f"no post {target} (a POST id or a folder with post.yaml)")


# ---------- self-test ----------

GOOD = {
    "x-post": "\"Harness\" sounds fancy, but it's basically the app around the AI model.\n\nChatGPT, the Claude app, Grok: all harnesses.",
    "x-long-post": ("I've talked to Claude every day for 3 years.\n\nLast week I opened the page where it stores what it has learned "
                    "about me. One page, not even full.\n\nSo the model isn't learning about me. The app writes a few notes and "
                    "reads them back.\n\nThree habits that fixed it for me:\n1. Keep a project file.\n2. Correct it once, in the file.\n"
                    "3. Read the file every month.\n\nYour agent remembers what gets written down."),
    "x-thread": ("Claude Code can run with a second model watching it. In auto mode a classifier reviews every action, and after 3 "
                 "blocks in a row control comes back to you.\n---\nThe prompt it uses is short and you can read it.\n---\n"
                 "The full walkthrough is on my channel: https://youtu.be/example"),
    "linkedin-post": ("I've talked to Claude every day for 3 years.\n\nLast week I opened the page where it stores everything it "
                      "knows about me. One page. Not even full.\n\n" + ("So the model is frozen. What changes is the file the app keeps, "
                      "and that file is something you can open and edit yourself. " * 8).strip() + "\n\nThe model didn't change. The files did."),
}
ARTICLE = ("# I run my content studio with 40 agents. Here is the setup\n\nEvery new chat starts with re-explaining yourself.\n\n"
           + "".join(f"## Claim {n} about the setup\n\n" + ("The studio keeps one manifest per video, and every agent reads it before it "
                     "does anything, so nothing depends on what a chat remembers. " * 9) + "\n\n" for n in range(1, 6))
           + "## What you should actually do\n\nStart with one file per project.\n")
SLIDES = {"cover": {"claim": "Five symbols change how ChatGPT reads your prompt", "key": "Five symbols"},
          "slides": [{"title": "Give it a heading", "lines": ["A # tells it where a section starts."], "example": "# Role"}],
          "close": {"line": "Try one on your next prompt."}, "alt": ["Cover", "Slide two", "Closing slide"]}
HOOKS = [{"theme": "result", "line": "I've talked to Claude every day for 3 years.", "curiosity": "what it stored", "identification": "daily users"},
         {"theme": "belief", "line": "Your AI isn't learning about you.", "curiosity": "then what", "identification": "people who think it is"},
         {"theme": "problem", "line": "Every chat starts with re-explaining yourself.", "curiosity": "why", "identification": "that chore"}]


def self_test() -> int:
    global HOOK_BANK
    had_bank = "HOOK_BANK" in globals()
    saved_bank, results = globals().get("HOOK_BANK"), {}
    fixture_dir = tempfile.TemporaryDirectory()          # never the real hook bank: an empty one, then a fixture below
    HOOK_BANK = Path(fixture_dir.name) / "none.json"

    def fails(r: Report) -> set:
        return {c["check"] for c in r.checks if c["status"] == "FAIL"}

    for fmt, text in GOOD.items():
        plat = "linkedin" if fmt.startswith("linkedin") else "x"
        r = check_text(text, fmt, plat, "tofu", "thesis" if fmt != "x-thread" else "thesis")
        results[f"good {fmt}"] = not fails(r) or fails(r)
    r = check_text(ARTICLE, "x-article", "x", "mofu", "thesis")
    results["good x-article"] = not fails(r) or fails(r)
    r = check_text("Swipe through the five.\n\nEach one is a habit I use daily.", "carousel", "instagram", "mofu", "thesis", spec=SLIDES)
    results["good carousel"] = not fails(r) or fails(r)
    r = check_text("Why skills are memory of how, from my studio.", "quote-card", "linkedin", "tofu", "thesis",
                   spec={"text": "Agent skills are memory too.", "alt": "card"})
    results["good quote-card"] = not fails(r) or fails(r)

    bad = {
        "callout": (check_text("If you're a PM, read this.\n\nIt matters.", "x-post", "x"), "NO CALLOUT"),
        "hashtag": (check_text("Agents need logs. #AI", "x-post", "x"), "HASHTAGS"),
        "em dash": (check_text("Agents need logs — always.", "x-post", "x"), "DASHES"),
        "x-post over 280": (check_text("word " * 80, "x-post", "x"), "LENGTH 280"),
        "long post line 1": (check_text("Line one\nline two of para one\n\n" + "more " * 80, "x-long-post", "x"), "LINE 1 OWN PARAGRAPH"),
        "thread pointer head": (check_text("Before your message reaches the model, here's why:\n---\nBecause.\n---\nLink.", "x-thread", "x"),
                                "POST 1 STANDS ALONE"),
        "thread numbering": (check_text("1/ Agents need logs with 3 fields.\n---\n2/ More.\n---\n3/ End.", "x-thread", "x"), "NO NUMBERING"),
        "thread single post": (check_text("Just one post.", "x-thread", "x"), "THREAD LENGTH"),
        "article no title": (check_text(ARTICLE.split("\n", 1)[1], "x-article", "x"), "TITLE"),
        "article short": (check_text("# Title\n\n## A\n\nshort.\n## B\n\nx\n## C\n\ny", "x-article", "x"), "ARTICLE LENGTH"),
        "linkedin link": (check_text(GOOD["linkedin-post"] + "\n\nhttps://example.com", "linkedin-post", "linkedin"), "NO LINK IN BODY"),
        "series template": (check_text("Part 1 of 8: memory.\n\nFollow for more.", "linkedin-post", "linkedin"), "NO SERIES TEMPLATE"),
        "staged opener": (check_text("Here's the thing. Agents forget.", "x-post", "x"), "NO STAGED LINES"),
        "carousel 4 lines": (check_text("cap", "carousel", "instagram", spec={**SLIDES, "slides": [{"title": "T", "lines": ["a", "b", "c", "d"]}]}),
                             "3 LINES PER SLIDE"),
        "carousel 11 slides": (check_text("cap", "carousel", "instagram", spec={**SLIDES, "slides": [{"title": "T", "lines": ["a"]}] * 9}),
                               "SLIDE COUNT"),
        "carousel no cover": (check_text("cap", "carousel", "instagram", spec={**SLIDES, "cover": {}}), "COVER CLAIM"),
        "carousel alt": (check_text("cap", "carousel", "instagram", spec={**SLIDES, "alt": []}), "ALT TEXT"),
        "card too long": (check_text("cap", "quote-card", "linkedin", spec={"text": "word " * 45}), "CARD LENGTH"),
        "card repeated": (check_text("Agent skills are memory too. More.", "quote-card", "linkedin", spec={"text": "Agent skills are memory too."}),
                          "CAPTION ADDS"),
        "ask off stage": (check_text("Agents need logs.", "x-post", "x", "tofu", "comment-resource"), "ASK FITS STAGE"),
        "bofu no resource": (check_text("Comment CHECKLIST and I'll send it.", "x-post", "x", "bofu", "comment-resource"), "REAL RESOURCE"),
        "unsourced number": (check_text("Haiku costs 2% of the price.", "x-post", "x", claims=[]), "CLAIMS SOURCED"),
        "claim no source": (check_text("Logs help.", "x-post", "x", claims=[{"id": "C1", "text": "logs help"}]), "CLAIMS SOURCED"),
        "sid claim inferred": (check_text("I gate every email.", "x-post", "x", claims=[{"id": "C1", "text": "gate every email", "source": "how the workspace is built", "kind": "sid"}]),
                               "SID ON RECORD"),
        "two hooks": (check_text("Logs help.", "x-post", "x", piece={"hook_options": HOOKS[:2], "hook": 1}), "THREE HOOKS"),
        "callout hook": (check_text("Logs help.", "x-post", "x", piece={"hook_options": [HOOKS[0], HOOKS[1], {**HOOKS[2], "line": "Founders: read this."}],
                                                                      "hook": 1}), "NO CALLOUT"),
        "thread staged line": (check_text("Agents need logs with 3 fields.\n---\nHere's the thing. Nobody reads them.\n---\nEnd.", "x-thread", "x"),
                               "NO STAGED LINES"),
        "article hashtag": (check_text(ARTICLE.replace("Start with one file per project.", "Start with one file per project. #AI"), "x-article", "x"),
                            "HASHTAGS"),
        "slides em dash": (check_text("cap", "carousel", "instagram", spec={**SLIDES, "slides": [{"title": "T", "lines": ["one — two"]}]}), "DASHES"),
        "card em dash": (check_text("Where it came from.", "quote-card", "linkedin", spec={"text": "Skills are memory — of how."}), "DASHES"),
        "curly callout": (check_text("If you\u2019re a PM, read this.", "x-post", "x"), "NO CALLOUT"),
        "as-a callout": (check_text("As a founder, you need logs.", "x-post", "x"), "NO CALLOUT"),
        "tofu follow ask": (check_text("Agents need logs.", "x-post", "x", "tofu", "follow"), "ASK FITS STAGE"),
        "x lowercase acronym": (check_text("the us is behind. the uae uses more ai.", "x-post", "x"), "ACRONYMS IN CAPITALS"),
    }
    for name, (r, expect) in bad.items():
        results[f"rejects {name}"] = expect in fails(r) or sorted(fails(r))

    def warns(r: Report) -> set:
        return {c["check"] for c in r.checks if c["status"] == "WARN"}

    para = "The studio keeps one manifest per video, and every agent reads it before it does anything. " * 4
    guide = ("# How I set up my studio (full setup)\n\nEvery new chat starts with re-explaining yourself.\n\n## What you need\n\n"
             + para + "\n\n" + "".join(f"## Step {n}: Do thing {n}\n\n{para}\n\n{para}\n\n```bash\nrun step {n}\n```\n\n{para}\n\n"
                                       for n in range(1, 6))
             + "## The whole setup (copy this)\n\n```text\n1. one\n2. two\n```\n")
    g = check_text(guide, "x-article", "x", "mofu", "thesis")
    results["good guide: no fails, payload close accepted"] = (not fails(g) and "CLOSE" not in warns(g)
                                                              and "PASTE BLOCKS" not in warns(g)) or sorted(fails(g) | warns(g))
    no_code = check_text(FENCE.sub("", guide), "x-article", "x", piece={"article_type": "guide"})
    results["guide without code blocks fails"] = "PASTE BLOCKS" in fails(no_code) or sorted(fails(no_code))
    plug = check_text(guide.replace("## Step 2", "Subscribe to my newsletter.\n\n## Step 2"), "x-article", "x")
    results["guide mid-article plug warns"] = "NO MID PLUGS" in warns(plug)
    leaky = check_text(guide.replace("run step 2", "cd /" + "Users/alice/Movies && export API_KEY=abcdefghijklmnop1234"), "x-article", "x")
    results["home path and key in a copy block fail"] = "PRIVATE" in fails(leaky) or sorted(fails(leaky))
    essay = check_text(ARTICLE, "x-article", "x")
    results["essay is not judged as a guide"] = "PASTE BLOCKS" not in fails(essay) | warns(essay)
    # field guide: one idea in the opening, 3-6 parts with the creator's own proof, a setup to copy, sources
    fpara = "My studio runs this every day, and I check the result before anything ships to the channel. " * 5
    field = ("# Opus 5.5: motion design, harnesses and loops are one stack (full guide)\n\n"
             "Everyone posted Opus 5.5 launch films this week.\n\nThey look like three trends. They're one stack.\n\n"
             + "".join(f"## Part {n}: Thing {n}\n\nIn part {n}, first: {fpara}\n\n[IMAGE {n}: FIG. {n}]\n\n"
                       f"In part {n}, then: {fpara}\n\n" for n in range(1, 6))
             + "## A setup you can copy\n\n```text\n1. one\n2. two\n```\n\n"
             + "## Sources\n\nAnthropic, launch post: https://www.anthropic.com/x\n\nThoughtworks, harnesses: https://martinfowler.com/y\n")
    hooks3 = [{"theme": t, "line": f"Hook {i}", "curiosity": "c", "identification": "i"}
              for i, t in enumerate(("result", "problem", "belief"), 1)]
    fpiece = {"article_type": "field-guide", "one_idea": "They look like three trends. They're one stack.",
              "wave_terms": ["Opus 5.5"], "hook_options": hooks3}
    fg = check_text(field, "x-article", "x", "mofu", "thesis", piece=fpiece)
    results["good field guide: no fails"] = not fails(fg) or sorted(fails(fg))
    results["field guide may close on its sources"] = "CLOSE" not in warns(fg) or sorted(warns(fg))
    no_src = check_text(field.split("## Sources")[0], "x-article", "x", piece=fpiece)
    results["field guide without sources fails"] = "SOURCES" in fails(no_src)
    summary = check_text(field.replace(fpara, "The paper says agents need guides and sensors, and the blog agrees with it. " * 5),
                         "x-article", "x", piece=fpiece)
    results["field guide of summaries only fails own proof"] = "OWN PROOF" in fails(summary)
    no_idea = check_text(field, "x-article", "x", piece={**fpiece, "one_idea": ""})
    results["field guide needs its one idea"] = "ONE IDEA" in fails(no_idea)
    off_wave = check_text(field, "x-article", "x", piece={**fpiece, "wave_terms": ["Gemini 4"]})
    results["title off the wave warns"] = "WAVE CHECK" in warns(off_wave)
    dup = check_text(field.replace("## Part 2", "Again: " + fpara + "\n\nAgain: " + fpara + "\n\n## Part 2"), "x-article", "x", piece=fpiece)
    results["a paragraph pasted twice warns"] = "DUPLICATE TEXT" in warns(dup) and "DUPLICATE TEXT" not in warns(fg)
    results["'as a result' is not a callout"] = "NO CALLOUT" not in fails(check_text("As a result, my agents stopped forgetting.", "x-post", "x"))
    li_carousel = check_text("cap", "carousel", "linkedin", spec={**SLIDES, "slides": [{"title": "T", "lines": ["a"], "example": "x"}] * 11})
    results["linkedin document has no 10-slide cap"] = "SLIDE COUNT" not in fails(li_carousel) or sorted(fails(li_carousel))
    short_li = "I've talked to Claude every day for 3 years.\n\n" + "The app keeps a file. " * 24
    long_li = "I've talked to Claude every day for 3 years.\n\n" + "The app keeps a file. " * 58
    results["linkedin under 600 warns"] = 500 <= len(short_li) < 600 and "LENGTH" in warns(check_text(short_li, "linkedin-post", "linkedin"))
    results["linkedin over 1,200 warns"] = 1200 < len(long_li) <= 1500 and "LENGTH" in warns(check_text(long_li, "linkedin-post", "linkedin"))
    insider = check_text("My checks caught it before the gate.\n\nThe script stopped.", "x-post", "x")
    results["insider words warn"] = "PLAIN WORDS FOR OUTSIDERS" in warns(insider) and "PLAIN WORDS FOR OUTSIDERS" not in fails(insider)
    HOOK_BANK = Path(fixture_dir.name) / "catalog.json"     # a fixture bank: a hook Sid picked counts as used, a candidate doesn't
    HOOK_BANK.write_text(json.dumps({"hooks": [
        {"kind": "ours", "text": "Your AI agent isn't learning anything about you.", "status": "picked"},
        {"kind": "ours", "text": "Agents forget everything between chats.", "status": "candidate"},
        {"kind": "ours", "text": "Logs beat prompts for agents.", "status": "picked", "video": "POST-2099-01-own"}]}), encoding="utf-8")
    results["picked hook counts as used"] = "NEW HOOK" in warns(check_text("Your AI agent isn't learning anything about you.\n\nMore.", "x-post", "x"))
    results["a post's own picked hook is not a repeat"] = "NEW HOOK" not in warns(check_text("Logs beat prompts for agents.", "x-post", "x", post_id="POST-2099-01-own"))
    results["candidate hook is not used"] = "NEW HOOK" not in warns(check_text("Agents forget everything between chats.", "x-post", "x"))
    HOOK_BANK = Path(fixture_dir.name) / "none.json"
    passed_hooks = check_text(GOOD["x-long-post"], "x-long-post", "x", "tofu", "thesis", piece={"hook_options": HOOKS, "hook": 1},
                              claims=[{"id": "C1", "text": "3 years, daily; three habits 1. 2. 3.", "source": "memory/three-years.md", "kind": "sid"}])
    results["good hooks and claims"] = not fails(passed_hooks) or fails(passed_hooks)

    # a whole stand-alone post: post.yaml, draft, export freshness
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "PROJ-fixture"
        folder = proj / "posts/POST-2026-10-fixture"
        (proj / "publish/social/POST-2026-10-fixture").mkdir(parents=True)
        folder.mkdir(parents=True)
        (folder / "x.md").write_text(GOOD["x-long-post"] + "\n", encoding="utf-8")
        body = proj / "publish/social/POST-2026-10-fixture/post-2026-10-fixture-x.txt"
        body.write_text(GOOD["x-long-post"] + "\n", encoding="utf-8")
        import hashlib
        data = {"id": "POST-2026-10-fixture", "stage": "tofu", "pillar": "2", "point": "The model doesn't learn about you; the app keeps notes.",
                "claims": [{"id": "C1", "text": "3 years; habits 1. 2. 3.", "source": "memory/three-years.md", "kind": "sid"}],
                "platforms": {"x": {"format": "x-long-post", "draft": "x.md", "status": "draft", "ask": "thesis", "hook_options": HOOKS,
                                    "hook": 1, "body": str(body.relative_to(proj)), "body_sha256": hashlib.sha256(body.read_bytes()).hexdigest()}}}
        (folder / "post.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
        reps = check_post(folder)
        results["post folder passes"] = not any(fails(r) for r in reps) or [sorted(fails(r)) for r in reps]
        (folder / "x.md").write_text(GOOD["x-long-post"] + "\n\nOne more line.\n", encoding="utf-8")
        reps = check_post(folder)
        results["stale export fails"] = any("EXPORTED" in fails(r) for r in reps) or [sorted(fails(r)) for r in reps]
    if had_bank:
        HOOK_BANK = saved_bank
    else:
        globals().pop("HOOK_BANK", None)
    fixture_dir.cleanup()
    ok = all(v is True for v in results.values())
    print(json.dumps({"passed": ok, "checks": results}, indent=1, default=list))
    return 0 if ok else 1


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    if len(sys.argv) > 1 and sys.argv[1] in ("text", "slides", "card"):
        ap = argparse.ArgumentParser()
        ap.add_argument("mode"); ap.add_argument("file")
        ap.add_argument("--format", choices=FORMATS); ap.add_argument("--platform", required=True, choices=list(LIMITS))
        ap.add_argument("--stage", choices=list(ASKS)); ap.add_argument("--ask"); ap.add_argument("--caption"); ap.add_argument("--json", action="store_true")
        a = ap.parse_args()
        f = Path(a.file)
        if a.mode == "text":
            if not a.format:
                sys.exit("text needs --format")
            r = check_text(f.read_text(encoding="utf-8"), a.format, a.platform, a.stage, a.ask, label=f"{f.name} {a.format}")
            li = sibling_linkedin(f) if a.platform == "x" and a.format in ("x-post", "x-long-post") else None
            if li:   # a video's copy folder keeps x.md beside linkedin.md
                check_pair(r, post_body(post_section(f.read_text(encoding="utf-8"))), post_body(post_section(li.read_text(encoding="utf-8"))))
        else:
            spec = json.loads(f.read_text(encoding="utf-8"))
            cap = Path(a.caption).read_text(encoding="utf-8") if a.caption else ""
            r = check_text(cap, "carousel" if a.mode == "slides" else "quote-card", a.platform, a.stage, a.ask, spec=spec, label=f.name)
        reports = [r]
    else:
        ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        ap.add_argument("post"); ap.add_argument("--platform"); ap.add_argument("--json", action="store_true")
        a = ap.parse_args()
        reports = check_post(resolve(a.post), a.platform)
    if a.json:
        print(json.dumps([r.as_dict() for r in reports], indent=1, ensure_ascii=False))
    else:
        print(render(reports))
    return 1 if any(r.verdict == "FIX" for r in reports) else 0


if __name__ == "__main__":
    sys.exit(main())
