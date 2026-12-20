"""DM offers, agent side: one offer per video, checked, approved in Sid's ledger and previewed per platform (#57, #64).

The master copy of an offer is the one ```json block in the video's `<project>/publish/social/dm-offer.md`
(format: docs/comment-to-dm.md). The ig-comment-dm Worker does the live work on Instagram, X and YouTube (detection,
sends, dedupe, rate limits, stops, contacts); `tools.posting.platforms.instagram.comment_dm` drives it. This module
is what the agent checks before the Worker is touched, and how it previews what would happen without sending:

    P=tools.posting.shared.dm_offer
    python3 -m $P platforms                                   # what each platform can deliver, with the evidence
    python3 -m $P check <dm-offer.md>                         # format, Sid's rules, fingerprint, ledger approval
    python3 -m $P check <dm-offer.md> --existing-offers <offers.json>  # Trending Repos template and keyword check
    python3 -m $P approve <dm-offer.md> --words "<Sid's words>" [--who sid_typed|sid_tapped]
    python3 -m $P scan <dm-offer.md> --platform x|youtube|instagram (--comments <fixture.json> | --live --post <id>)
    python3 -m $P linkedin <dm-offer.md> --out <draft.md>    # the LinkedIn fallback: a first-comment draft

`scan` only reads. It mirrors the Worker's rules (whole-word keyword in any capitals, own account skipped, direct
replies on X and top-level comments on YouTube only, one send per person per offer, silent on stops and repeats,
comments older than 7 days dropped, each platform's pace) and drafts each message. Live reads: YouTube through
comment_client (1 quota unit) and Instagram through the Worker's comment list; X is fixture-only here because each
mention read is billed, and the Worker already polls it.

Approval: an entry in the approval ledger (tools/shared/spend_gate.py) with scope video:<slug>, decision_types
["dm_offer"] and spec_hash = the offer's fingerprint, the same sha256 the Worker stores as approved_fingerprint. A
wording, link, keyword or email-step change gives a new fingerprint and needs a new OK. No standing OK covers DM
offers (AGENTS.md grants none), and a fired run cannot create one.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from tools.shared import spend_gate as gate

DECISION_TYPE = "dm_offer"
FIELDS = ("label", "link", "keywords", "wording", "ends_at", "ask_email", "email_prompt")
MAX_AGE_DAYS = 7
SERIES_TEMPLATE = "trending-repos"
GITHUB_REPO = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*/[A-Za-z0-9_.-]{1,100}")

def _who(platform: str) -> str:
    from tools.shared.workspace_layout import creator_profile
    try:
        handles = creator_profile().get("handles") or {}
    except FileNotFoundError:
        handles = {}
    return str(handles.get(platform) or f"the creator's {platform} account")


def _platforms() -> Dict[str, Dict[str, Any]]:
    # What each platform can deliver for one offer, and the evidence behind it. "worker" = the comment-to-dm Worker runs it.
    return {
        "instagram": {
            "delivery": "dm_button", "runs_on": "worker", "who": _who("instagram"),
            "trigger": "a comment with the keyword on the attached post (comment webhook + 5-minute poll)",
            "gets": "a private-reply DM with an opener and a button; the tap sends the link. Optional public reply",
            "pace": {"per_minute": 12}, "evidence": "Meta Private Replies API; ManyChat ships the same",
        },
        "x": {
            "delivery": "dm", "runs_on": "worker", "who": _who("x"),
            "trigger": "a direct reply to the attached post with the keyword (mentions timeline, every minute)",
            "gets": "one DM with the link about a minute later; optional public reply with no link",
            "pace": {"per_minute": 1, "per_15_minutes": 14},
            "evidence": "Hypefury, Tweet Hunter and Metricool ship reply-keyword DMs on the official API",
        },
        "youtube": {
            "delivery": "public_reply", "runs_on": "worker", "who": _who("youtube"),
            "trigger": "a top-level comment with the keyword (commentThreads poll, every 2-30 minutes)",
            "gets": "a public reply starting with their @handle and carrying the link (Shorts: a typed domain); "
                    "plus a pinned comment posted by hand",
            "pace": {"per_minute": 2, "per_day": 150},
            "no_dm": "YouTube has no DM API; its chats need the viewer to accept an invite (#60)",
        },
        "linkedin": {
            "delivery": "none", "runs_on": "agent", "who": "personal profile",
            "trigger": "none: the official APIs can't list comments on a personal post or auto-send messages",
            "gets": "the link in the post or a first comment sent by the creator (tools.posting.platforms.linkedin.comment)",
            "no_dm": "#62: 16 products checked; every LinkedIn auto-DM tool uses a browser extension, cookie or "
                     "password, which AGENTS.md rules out. Revisit only with a company page and Community Management access",
        },
        "tiktok": {
            "delivery": "none", "runs_on": None, "who": None,
            "trigger": "not checked yet: no TikTok keys",
            "gets": "nothing until checked (#57 'Not yet specified')",
        },
    }


def _live_platforms() -> tuple[str, ...]:
    return tuple(p for p, c in _platforms().items() if c["runs_on"] == "worker")


def __getattr__(name: str):
    if name == "PLATFORMS":
        return _platforms()
    if name == "LIVE_PLATFORMS":
        return _live_platforms()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def platform_handle(platform: str) -> Optional[str]:
    """Resolve the active creator's handle for `platform` in split mode, else the embedded metadata."""
    from tools.shared.workspace_layout import creator_profile, is_split_mode

    if is_split_mode():
        return (creator_profile().get("handles") or {}).get(platform)
    return (_platforms().get(platform) or {}).get("who")

OPT_OUT = re.compile(r"\b(reply|text|send|type)\s+[\"'“]?stop\b|\bstop\s+to\s+(opt|unsub|end|stop)|\bopt[- ]?out\b|"
                     r"\bunsubscribe\b", re.I)
LINK = re.compile(r"https?://|\bwww\.|\b[a-z0-9-]+\.(com|ai|io|co|dev|me|xyz)\b", re.I)


class OfferError(ValueError):
    pass


# --- the file ------------------------------------------------------------------------------------------------------

def load(path: str | Path) -> Dict[str, Any]:
    """The offer is the file's one ```json block (or a whole .json file); the prose around it is the record."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        offer = json.loads(text)
    else:
        blocks = re.findall(r"```json\s*\n(.*?)\n```", text, re.S)
        if len(blocks) != 1:
            raise OfferError(f"{path} needs exactly one ```json block holding the offer (found {len(blocks)}).")
        offer = json.loads(blocks[0])
    missing = [k for k in ("slug", "label", "link", "keywords") if not offer.get(k)]
    if missing:
        raise OfferError(f"{path} is missing {', '.join(missing)}.")
    return offer


def worker_wording(offer: Dict[str, Any]) -> Dict[str, Any]:
    """The wording the Worker holds: its platforms only. LinkedIn's first comment stays agent-side (the Worker refuses
    an unknown platform) and is sent only on Sid's own send it, so it is outside the fingerprint."""
    live = _live_platforms()
    return {p: w for p, w in (offer.get("wording") or {}).items() if p in live}


def approved_content(offer: Dict[str, Any]) -> Dict[str, Any]:
    """What Sid approves (the Worker's approvedContent): everything that changes what a person is promised or sent."""
    return {"link": offer.get("link"), "keywords": [str(k).strip().lower() for k in offer.get("keywords") or []],
            "wording": worker_wording(offer), "ask_email": bool(offer.get("ask_email")),
            "email_prompt": offer.get("email_prompt")}


def fingerprint(offer: Dict[str, Any]) -> str:
    """sha256 of canonical JSON: byte-for-byte the Worker's fingerprint() (src/offers.ts)."""
    return gate.spec_hash(approved_content(offer))


def _series_wording(repo_name: str, keyword: str, link: str) -> Dict[str, Any]:
    return {
        "instagram": {
            "opener": f"Hey {{username}}! I saw your {keyword} comment. Tap for the repo link.",
            "button": "Send me the repo",
            "dm": f"Here's {repo_name} on GitHub: {link}",
            "replies": ["Check your DMs", "Just sent it"],
        },
        "x": {"dm": f"here's {repo_name} on github: {link}"},
        "youtube": {
            "replies": [f"{{username}} here's {repo_name} on GitHub: {link}"],
            "short": True,
        },
    }


def _series_problems(offer: Dict[str, Any]) -> List[str]:
    if offer["template"] != SERIES_TEMPLATE:
        return [f"unknown DM offer template {offer['template']!r}"]

    prefix = f"outside the {SERIES_TEMPLATE} template: "
    repo = offer.get("repo")
    if not isinstance(repo, str) or not GITHUB_REPO.fullmatch(repo):
        return [prefix + "repo must be the selected GitHub owner/repo"]
    owner, repo_name = repo.split("/", 1)
    if len(owner) > 39 or repo_name in (".", "..") or repo_name.lower().endswith(".git"):
        return [prefix + "repo must be the selected GitHub owner/repo"]
    link = f"https://github.com/{repo}"
    if offer.get("link") != link:
        return [prefix + f"link must be exactly {link}"]

    keywords = offer.get("keywords")
    if not isinstance(keywords, list) or len(keywords) != 1:
        return [prefix + "use exactly one keyword with at least 3 letters"]
    keyword = keywords[0]
    if not isinstance(keyword, str) or not keyword.isalnum() or sum(c.isalpha() for c in keyword) < 3:
        return [prefix + "use exactly one keyword with at least 3 letters"]
    if normalize(keyword) == "stop":
        return [prefix + "STOP is reserved for opting out"]
    wording = offer.get("wording")
    if wording != _series_wording(repo_name, keyword, link) or wording["youtube"]["short"] is not True:
        return [prefix + "platform wording must match the template exactly"]
    if offer.get("ask_email") or offer.get("email_prompt") is not None:
        return [prefix + "the email step must be off"]
    return []


def _series_keyword_problems(offer: Dict[str, Any], existing_offers: List[Dict[str, Any]]) -> List[str]:
    keyword = offer["keywords"][0]
    wanted = normalize(keyword)
    now = _dt.datetime.now(_dt.timezone.utc).timestamp()
    clashes = []
    for i, older in enumerate(existing_offers):
        if not isinstance(older, dict):
            return [f"offer inventory entry {i + 1} must be an object"]
        slug, status, keywords = (older.get(k) for k in ("slug", "status", "keywords"))
        ends_at = older.get("ends_at")
        if (not isinstance(slug, str) or not slug.strip() or status not in ("active", "paused", "ended")
                or not isinstance(keywords, list) or not keywords or not all(isinstance(k, str) for k in keywords)
                or (ends_at is not None and type(ends_at) is not int)):
            return [f"offer inventory entry {i + 1} needs a slug, status, keywords and valid optional ends_at"]
        older_keywords = {normalize(k) for k in keywords}
        if "" in older_keywords:
            return [f"offer inventory entry {i + 1} contains an empty keyword"]
        if slug == offer["slug"] or status != "active" or (ends_at is not None and ends_at <= now):
            continue
        if wanted in older_keywords:
            clashes.append(f"keyword clash: {keyword!r} is already live on {slug}")
    return clashes


def problems(offer: Dict[str, Any], *, existing_offers: Optional[List[Dict[str, Any]]] = None) -> List[str]:
    """Check the offer's content and, when given an inventory, the series keyword against still-live offers."""
    out: List[str] = []
    if "template" in offer:
        out = _series_problems(offer)
        if out:
            return out
        if existing_offers is not None:
            out = _series_keyword_problems(offer, existing_offers)
    link = str(offer.get("link") or "")
    if not link.startswith("https://"):
        out.append("link must be a real https:// link (never a placeholder)")
    # A checked repo name can contain words like "todo" (for example tastejs/todomvc).
    if "template" not in offer and re.search(r"example\.|placeholder|TODO|\.\.\.", link, re.I):
        out.append(f"link {link!r} looks like a placeholder")
    for k in offer.get("keywords") or []:
        if len(re.sub(r"[^\w]", "", str(k), flags=re.U)) < 3:
            out.append(f"keyword {k!r} is shorter than 3 letters")
    wording = offer.get("wording") or {}
    platforms = _platforms()
    live = _live_platforms()
    unknown = [p for p in wording if p not in platforms]
    if unknown:
        out.append(f"unknown platform wording: {', '.join(unknown)}")
    if not any(p in wording for p in live):
        out.append("no platform the Worker delivers on is worded (instagram, x or youtube)")
    for platform, w in wording.items():
        for where, text in _texts(platform, w):
            if OPT_OUT.search(text):
                out.append(f"{platform}.{where} has an opt-out line ({text!r}): omit 'Reply STOP' from DMs; "
                           "the Worker still honours a stop quietly")
            if "—" in text or "–" in text:
                out.append(f"{platform}.{where} has a dash; rewrite it (VOICE.md)")
    ig = wording.get("instagram")
    if ig is not None:
        for field in ("opener", "button", "dm"):
            if not ig.get(field):
                out.append(f"instagram.{field} is required (always the button form)")
        if len(ig.get("opener") or "") > 640:
            out.append("instagram.opener is over 640 characters")
        if len(ig.get("button") or "") > 20:
            out.append("instagram.button is over 20 characters")
        if LINK.search(ig.get("opener") or ""):
            out.append("instagram.opener carries a link; the link goes in the on-tap dm")
        if re.search(r"👇|\bbelow\b", ig.get("dm") or "", re.I):
            out.append("instagram.dm says 👇/below, but Instagram shows the link preview above the text")
        out += _replies_problems("instagram", ig.get("replies"), allow_link=False)
    x = wording.get("x")
    if x is not None:
        if not x.get("dm"):
            out.append("x.dm is required")
        elif link and link not in x["dm"]:
            out.append("x.dm doesn't carry the offer's link (X gives no buttons, so the link goes straight in)")
        out += _replies_problems("x", x.get("replies"), allow_link=False)
        if x.get("dms_closed_reply") and LINK.search(x["dms_closed_reply"]):
            out.append("x.dms_closed_reply can't carry a link (X bills a link post at $0.20)")
    yt = wording.get("youtube")
    if yt is not None:
        replies = yt.get("replies") or []
        if not replies:
            out.append("youtube.replies needs at least one reply")
        for i, r in enumerate(replies):
            if not r.startswith("{username}"):
                out.append(f"youtube.replies[{i}] must start with {{username}} so YouTube notifies them")
            if len(r) > 1000:
                out.append(f"youtube.replies[{i}] is over 1000 characters")
        if "short" not in yt:
            out.append("youtube.short must be set (true for a Short: its comment links don't click)")
    li = wording.get("linkedin")
    if li is not None and link and link not in (li.get("first_comment") or ""):
        out.append("linkedin.first_comment must carry the offer's link")
    if offer.get("ask_email") and not offer.get("email_prompt"):
        out.append("ask_email needs email_prompt with its exact consent wording")
    return out


def _texts(platform: str, w: Dict[str, Any]) -> Iterable[tuple]:
    for k, v in (w or {}).items():
        if isinstance(v, str):
            yield k, v
        elif isinstance(v, list):
            for i, s in enumerate(v):
                if isinstance(s, str):
                    yield f"{k}[{i}]", s


def _replies_problems(platform: str, replies: Optional[List[str]], *, allow_link: bool) -> List[str]:
    out = []
    if replies and not 1 <= len(replies) <= 5:
        out.append(f"{platform}.replies should rotate 1 to 5 wordings")
    for i, r in enumerate(replies or []):
        if not allow_link and LINK.search(r):
            out.append(f"{platform}.replies[{i}] carries a link; public replies here have none")
    return out


# --- Sid's approval, in the ledger ---------------------------------------------------------------------------------

def approval_for(offer: Dict[str, Any], folder: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """The live ledger entry that approves exactly this content, or None."""
    want = fingerprint(offer)
    for entry in reversed(gate.approvals(folder)):
        if (entry.get("scope_type") == "video" and entry.get("scope_id") == offer["slug"]
                and DECISION_TYPE in (entry.get("decision_types") or []) and entry.get("spec_hash") == want
                and not gate.expired(entry)):
            return entry
    return None


def approval_state(offer: Dict[str, Any], folder: Optional[Path] = None) -> str:
    """approved | stale (an OK exists for older wording) | unapproved."""
    if approval_for(offer, folder):
        return "approved"
    older = [e for e in gate.approvals(folder) if e.get("scope_id") == offer["slug"]
             and DECISION_TYPE in (e.get("decision_types") or []) and not gate.expired(e)]
    return "stale" if older else "unapproved"


def record_approval(offer: Dict[str, Any], words: str, *, who: str = "sid_typed", source: Optional[str] = None,
                    folder: Optional[Path] = None, now: Optional[_dt.datetime] = None) -> Dict[str, Any]:
    """Write Sid's OK on this exact content. Refuses an offer that breaks his rules, and (via the gate) any relayed
    or fired-run approval."""
    bad = problems(offer)
    if bad:
        raise OfferError("not approvable until fixed: " + "; ".join(bad))
    return gate.add_approval(who=who, words=words, scope_type="video", scope_id=offer["slug"], budget={},
                             decision_types=[DECISION_TYPE], source=source or "dm-offer approval",
                             spec_hash_=fingerprint(offer), folder=folder, now=now)


def require_approval(offer: Dict[str, Any], folder: Optional[Path] = None) -> Dict[str, Any]:
    entry = approval_for(offer, folder)
    if entry is None:
        state = approval_state(offer, folder)
        why = ("Sid approved older wording; this content changed and needs his OK again" if state == "stale"
               else "Sid hasn't approved this offer")
        raise OfferError(f"{offer['slug']}: {why}. Show him every platform's wording and record his words with "
                         "`dm_offer approve` (or `comment_dm offer push --approved`).")
    return entry


# --- detection and drafts (read-only) ------------------------------------------------------------------------------

def normalize(text: str) -> str:
    """The Worker's normalizeCommentText: fold accents, drop emoji, punctuation and symbols, lower-case."""
    folds = {"đ": "d", "Đ": "D", "ð": "d", "Ð": "D", "ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "ß": "ss", "ẞ": "SS",
             "þ": "th", "Þ": "TH"}
    text = "".join(folds.get(c, c) for c in unicodedata.normalize("NFD", text or ""))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = unicodedata.normalize("NFC", text).lower()
    text = "".join(" " if unicodedata.category(c)[0] in "PS" or c in "️‍" else c for c in text)
    return re.sub(r"\s+", " ", text).strip()


def keyword_hits(text: str, keywords: Iterable[str]) -> List[str]:
    """Keywords present as a whole word, in any capitals, anywhere in the comment (@handles ignored)."""
    clean = normalize(re.sub(r"@\w+", " ", text or ""))
    hits = []
    for k in keywords:
        k = normalize(str(k))
        if k and re.search(rf"(?<![^\W_]){re.escape(k)}(?![^\W_])", clean):
            hits.append(k)
    return hits


def draft(offer: Dict[str, Any], platform: str, username: str, n: int = 0) -> Dict[str, Optional[str]]:
    """What the person would get. n rotates the public replies."""
    w = (offer.get("wording") or {}).get(platform) or {}
    fill = lambda s: s.replace("{username}", username) if s else s  # noqa: E731
    rot = lambda xs: fill(xs[n % len(xs)]) if xs else None  # noqa: E731
    if platform == "instagram":
        return {"dm": fill(w.get("opener")), "button": w.get("button"), "on_tap": fill(w.get("dm")),
                "public_reply": rot(w.get("replies"))}
    if platform == "x":
        return {"dm": fill(w.get("dm")), "public_reply": rot(w.get("replies"))}
    if platform == "youtube":
        return {"public_reply": rot(w.get("replies"))}
    return {}


def _when(value: Any) -> Optional[_dt.datetime]:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return _dt.datetime.fromtimestamp(value, _dt.timezone.utc)
    return _dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def plan(offer: Dict[str, Any], platform: str, comments: List[Dict[str, Any]], *, post_id: Optional[str] = None,
         own_ids: Iterable[str] = (), reached: Iterable[str] = (), stopped: Iterable[str] = (),
         sent_today: int = 0, now: Optional[_dt.datetime] = None) -> List[Dict[str, Any]]:
    """For each comment (oldest first): send (with the minute it would go and the drafted text) or skip, and why.

    A comment is {id, author_id, username, text, at, [in_reply_to], [top_level]}. Sends nothing.
    """
    platforms = _platforms()
    if platform not in _live_platforms():
        raise OfferError(f"{platform} has no comment-to-DM route: {platforms.get(platform, {}).get('no_dm') or 'unknown platform'}")
    if platform not in (offer.get("wording") or {}):
        raise OfferError(f"the offer has no {platform} wording, so {platform} legs send nothing")
    now = now or _dt.datetime.now(_dt.timezone.utc)
    pace = platforms[platform]["pace"]
    own, done, stops = set(own_ids), set(reached), set(stopped)
    out: List[Dict[str, Any]] = []
    slot, sends, rotation = 0, 0, 0
    for c in sorted(comments, key=lambda c: _when(c.get("at")) or now):
        who = str(c.get("author_id") or c.get("username") or "")
        row = {"comment": c.get("id"), "who": c.get("username") or who}
        at = _when(c.get("at"))
        hits = keyword_hits(c.get("text", ""), offer.get("keywords") or [])
        if who in own:
            row.update(action="skip", why="Sid's own comment")
        elif platform == "x" and post_id and str(c.get("in_reply_to")) != str(post_id):
            row.update(action="skip", why="not a direct reply to the offer's post")
        elif platform == "youtube" and c.get("top_level") is False:
            row.update(action="skip", why="a reply to a comment, not top-level")
        elif normalize(c.get("text", "")) == "stop":
            stops.add(who)
            row.update(action="stop", why="said stop: never messaged again, nothing sent back")
        elif not hits:
            row.update(action="skip", why="no keyword")
        elif who in stops:
            row.update(action="skip", why="said stop earlier (silent)")
        elif who in done:
            row.update(action="skip", why="already reached by this offer (silent)")
        elif at and (now - at).days >= MAX_AGE_DAYS:
            row.update(action="skip", why=f"older than {MAX_AGE_DAYS} days")
        elif platform == "youtube" and sent_today + sends >= pace["per_day"]:
            row.update(action="queue", why=f"over {pace['per_day']} replies today; waits for midnight Pacific",
                       draft=draft(offer, platform, c.get("username") or "", rotation))
            rotation += 1
        else:
            minute = slot // pace["per_minute"]
            if "per_15_minutes" in pace:   # X: 14 in any 15 minutes on top of one a minute
                minute = max(minute, (sends // pace["per_15_minutes"]) * 15)
            row.update(action="send", minute=minute, keywords=hits,
                       draft=draft(offer, platform, c.get("username") or "", rotation))
            slot, sends, rotation = slot + 1, sends + 1, rotation + 1
        if row["action"] in ("send", "queue"):
            done.add(who)
        out.append(row)
    return out


def read_live(platform: str, post_id: str) -> List[Dict[str, Any]]:
    """Read comments on one post without sending anything. X is fixture-only (each mention read is billed)."""
    if platform == "youtube":
        from tools.posting.platforms.youtube import comment_client as yt
        try:
            rows = yt.comments(post_id, 100)
        except yt.YouTubeError as e:
            raise OfferError(f"YouTube read failed: {e}") from None
        return [{"id": c["thread_id"], "username": c["author"], "author_id": c["author"], "text": c["text"],
                 "at": c["at"], "top_level": True} for c in rows]
    if platform == "instagram":
        from tools.posting.platforms.instagram import comment_dm
        import urllib.parse
        try:
            rows = comment_dm.call("GET", f"/comments?media_id={urllib.parse.quote(post_id)}")["comments"]
        except comment_dm.CommentDMError as e:
            raise OfferError(f"Instagram read failed: {e}") from None
        return [{"id": c.get("id"), "username": c.get("username"), "author_id": c.get("username"),
                 "text": c.get("text", ""), "at": c.get("timestamp"), **({"author_id": "@self"} if c.get("self") else {})}
                for c in rows]
    raise OfferError("X comments are read by the Worker (billed per mention); use --comments with a fixture, or "
                     "`comment_dm status` for what the X leg saw")


def linkedin_draft(offer: Dict[str, Any]) -> str:
    """The LinkedIn fallback: the first comment Sid sends under his post, carrying the link. No keyword DMs."""
    li = (offer.get("wording") or {}).get("linkedin") or {}
    text = li.get("first_comment")
    if not text:
        raise OfferError("the offer has no wording.linkedin.first_comment; LinkedIn gets the link in the post or a "
                         "first comment instead of keyword DMs (#62)")
    return text


# --- CLI -----------------------------------------------------------------------------------------------------------

def _load_offer_inventory(path: str) -> List[Dict[str, Any]]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise OfferError(f"could not read the offer inventory {path}: {e}") from e
    if not isinstance(data, dict) or not isinstance(data.get("offers"), list):
        raise OfferError("offer inventory must be a JSON object with an 'offers' list")
    return data["offers"]


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="dm_offer", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("platforms")
    check = sub.add_parser("check")
    check.add_argument("file")
    check.add_argument("--existing-offers", help="local JSON offer inventory, required for the series keyword check")
    a_ = sub.add_parser("approve")
    a_.add_argument("file")
    a_.add_argument("--words", required=True, help="Sid's OK in his words")
    a_.add_argument("--who", default="sid_typed", choices=gate.WHO)
    a_.add_argument("--source")
    s = sub.add_parser("scan")
    s.add_argument("file")
    s.add_argument("--platform", required=True, choices=sorted(_platforms()))
    s.add_argument("--comments", help="fixture JSON: a list of comments, or {comments, own_ids, reached, stopped}")
    s.add_argument("--live", action="store_true", help="read the post's comments (read-only)")
    s.add_argument("--post", help="the post id on that platform")
    li = sub.add_parser("linkedin")
    li.add_argument("file")
    li.add_argument("--out", help="write the first-comment draft here")
    a = p.parse_args(argv)
    try:
        if a.cmd == "platforms":
            print(json.dumps(_platforms(), indent=2, ensure_ascii=False))
            return 0
        offer = load(a.file)
        if a.cmd == "check":
            existing_offers = _load_offer_inventory(a.existing_offers) if a.existing_offers else None
            bad = problems(offer, existing_offers=existing_offers)
            if offer.get("template") == SERIES_TEMPLATE and existing_offers is None:
                bad.append("series keyword check requires --existing-offers <offers.json>")
            entry = approval_for(offer)
            platforms = _platforms()
            print(json.dumps({"slug": offer["slug"], "fingerprint": fingerprint(offer), "problems": bad,
                              "approval": approval_state(offer), "approval_entry": entry and entry["id"],
                              "platforms": {pl: platforms[pl]["delivery"] for pl in offer.get("wording") or {}
                                            if pl in platforms}}, indent=2, ensure_ascii=False))
            return 1 if bad else 0
        if a.cmd == "approve":
            entry = record_approval(offer, a.words, who=a.who, source=a.source)
            print(f"recorded {entry['id']}: {offer['slug']} approved ({fingerprint(offer)[:12]})")
            return 0
        if a.cmd == "scan":
            extra: Dict[str, Any] = {}
            if a.live:
                if not a.post:
                    raise OfferError("--live needs --post")
                comments = read_live(a.platform, a.post)
                extra["own_ids"] = ["@self"]
            elif a.comments:
                data = json.loads(Path(a.comments).read_text(encoding="utf-8"))
                comments = data if isinstance(data, list) else data.get("comments", [])
                if isinstance(data, dict):
                    extra = {k: data[k] for k in ("own_ids", "reached", "stopped", "sent_today") if k in data}
            else:
                raise OfferError("scan needs --comments <fixture.json> or --live --post <id>")
            rows = plan(offer, a.platform, comments, post_id=a.post, **extra)
            print(json.dumps({"dry_run": True, "platform": a.platform, "rows": rows}, indent=2, ensure_ascii=False))
            return 0
        if a.cmd == "linkedin":
            text = linkedin_draft(offer)
            if a.out:
                Path(a.out).write_text(text + "\n", encoding="utf-8")
                print(f"wrote {a.out}. Send it under the post only on Sid's send it:\n"
                      f"  python3 -m tools.posting.platforms.linkedin.comment plan --platform linkedin --on <post> "
                      f"--text-file {a.out}")
            else:
                print(text)
            return 0
    except (OfferError, ValueError) as e:
        print(f"dm_offer: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
