#!/usr/bin/env python3
"""Validate a Short script packet (short-script.json) and its rendered script.md.

  python3 validate_short_script.py --packet short-script.json [--script script.md] [--voice VOICE.md]
  python3 validate_short_script.py --self-test

Deterministic checks only: word budget, hook shape, sentence length, beat timing, claim
attribution, caveat placement, close, lane coverage and VOICE lint. Prints a human summary
to stderr and one JSON line to stdout. Exit 1 when any failure exists; warnings never fail.
Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import re
import sys
from pathlib import Path

from tools.shared.paths import repo_root, plugin_root
from tools.shared.workspace_layout import resolve_layout
from typing import Any

def _skill_dir() -> Path:
    return plugin_root() / "skills/write-short-script"


def _fixtures_dir() -> Path:
    bundled = Path(__file__).resolve().parents[1] / "resources/short-script-fixtures"
    if bundled.is_dir():
        return bundled
    return _skill_dir() / "assets/fixtures"


def _repo_practice_dir() -> Path:
    return plugin_root() / "evals/repo-episode-script"


HERE = Path(__file__).resolve().parent


def default_voice() -> Path:
    return resolve_layout().brand_dir / "VOICE.md"


def __getattr__(name: str) -> Any:
    if name == "DEFAULT_VOICE":
        return default_voice()
    if name == "SKILL":
        return _skill_dir()
    if name == "FIXTURES":
        return _fixtures_dir()
    if name == "REPO_PRACTICE":
        return _repo_practice_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

WPS = 3.4
BUDGET_TOLERANCE = 0.10
LANES = {"demo", "story"}
FORMATS = {"launch", "demo", "opinion", "story", "cutdown"}
from tools.motion import styles  # noqa: E402
try:
    from tools.workspace.moved_paths import current  # noqa: E402
except ImportError:  # clean public export without private archive move history
    def current(path: str | Path, root: Path) -> Path:
        p = Path(path)
        return p if p.is_absolute() else root / p

# The style words come from the style packs (lib/styles.py): a Short may use any live style with a 9:16 pack.
VISUAL_STYLES = styles.allowed("9:16")
INTENTS = {"hook", "mechanism", "proof", "turn", "caveat", "stakes", "close"}
VISUALS = {"face", "screen", "graphic", "broll", "split"}
CTA_TYPES = {"thesis", "long-video", "comment-resource", "comment-question", "follow"}
# A loop Short (the loop-shorts experiment, Sid 2026-10-22): its last line flows into its first on auto-replay, so the
# spoken ask cannot be the last sentence; it sits before the final line or on screen (and in the caption).
CTA_PLACEMENTS = {"last-line", "before-final-line", "on-screen"}
LOOP_CONNECTIVES = {"because", "why", "that", "so", "and", "until", "is", "the", "when", "which", "how", "but", "to",
                    "of", "if", "where", "what"}
ASK_TYPES = {"comment-question", "follow", "comment-resource"}  # a spoken ask after the thesis line
STATUSES = {"draft", "review", "locked"}
# Funnel and hook labels (studio-plugin/references/hook-principles.md, <brand>/audience-profile.md).
# Optional and checked only on unlocked packets, so locked and published Shorts keep passing.
PILLARS = {"1", "2", "3", "4"}
STAGES = {"tofu", "mofu", "bofu"}
THEMES = {"problem", "belief", "question", "result", "trend"}
STAGE_CLOSES = {"tofu": {"comment-question", "follow", "thesis"}, "mofu": {"long-video", "comment-question", "thesis"},
                "bofu": {"comment-resource"}}
COPY_NGRAM = 6   # an adapted Short may not share a 6-word run with its source transcript


def straight(text: str) -> str:
    """Curly quotes to straight ones, so "If you’re a PM" meets the same patterns as "If you're a PM"."""
    return text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')


BANNED_OPENERS = [
    (r"^if you'?re an? ", "audience_callout"),
    (r"^if you are an? ", "audience_callout"),
    (r"^i don'?t know who needs to hear this", "audience_callout"),
    (r"^so\b", "so_opener"),
    (r"^(hey|hi|hello|what'?s up)\b[ ,]*(guys|everyone|everybody|folks|friends)?", "greeting"),
    (r"^welcome back", "greeting"),
    (r"^in today'?s ", "throat_clearing"),
    (r"^in this (video|short)", "throat_clearing"),
]
NUM_WORDS = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty)"
LIST_PROMISE = re.compile(
    rf"^(here are|here's|these are)( my| the)?( top)? {NUM_WORDS}\b|^top {NUM_WORDS}\b|"
    rf"^{NUM_WORDS} (steps|ways|tips|things|tools|reasons|hacks|prompts)\b|\b{NUM_WORDS}[- ]step (process|plan|system|framework)\b"
)
RESULT_CUES = re.compile(
    r"\b(just|built|shipped|launched|released|solved|made|ran|got|found|broke|beat|replaced|"
    r"works|worked|did|showed|turned|cut|saved|remembered|wrote|beats|costs?|now)\b|\d"
)
HYPE = re.compile(r"\b(insane|crazy|unbelievable|mind-?blowing|wild)\b", re.I)
ATTRIBUTION = re.compile(
    r"\b(says?|said|according to|claims?|claimed|announced|reports?|reported|states?|stated|"
    r"per|their (docs|post|blog|demo|announcement|page)|in (the|their) (docs|demo|announcement|post|blog)|"
    r"what \w+ (called|calls)|(called|calls) it)\b",   # "what Elon called the worst year of his life" (Elon 2008, 2026-10-26)
    re.I,
)
FIRST_PERSON = re.compile(r"\b(i|i'm|i've|i'd|i'll|me|my|mine)\b", re.I)
NUMBER_IN_SENTENCE = re.compile(
    r"\d|\b(hundred|thousand|million|billion|percent|half|double|twice|triple|"
    r"two|three|four|five|six|seven|eight|nine|ten)\b",
    re.I,
)
# A beat is concrete when it says a number, a price, an acronym (AI, GPT) or a name mid-sentence. Three abstract beats
# in a row is where viewers drift (adapted from beats.py, Jakeschincariol/instagram-agent-skill, MIT; warning only).
CONCRETE_IN_BEAT = re.compile(r"\$\s?\d|\b[A-Z]{2,}\b|(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{2,}\b")
DASHES = [("\u2014", "em dash"), ("\u2013", "en dash"), (" -- ", "double hyphen dash")]
BUILTIN_BANNED = [
    "unlock", "game-changer", "game changer", "leverage", "in today's fast-paced world",
    "fast-paced world", "hey guys", "welcome back", "i need to be careful",
    "i'm not going to manufacture", "100% automated", "stuff",
]


# ---------- text helpers ----------

def words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9$%][A-Za-z0-9$%'.,]*[A-Za-z0-9%]|[A-Za-z0-9$%]", text.replace("’", "'"))


def norm_words(text: str) -> list[str]:
    return [w.strip(".,").lower() for w in words(text)]


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.replace("’", "'").strip())
    return [p.strip() for p in parts if words(p)]


def first_sentence(text: str) -> str:
    found = sentences(text)
    return found[0] if found else ""


def jaccard(a: str, b: str) -> float:
    sa, sb = set(norm_words(a)), set(norm_words(b))
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


def voice_banned_terms(voice_path: Path | None) -> tuple[list[str], str]:
    terms = list(BUILTIN_BANNED)
    source = "builtin"
    if voice_path and voice_path.is_file():
        for line in voice_path.read_text(encoding="utf-8").splitlines():
            low = line.lower()
            if "guru language" in low or "generic creator greetings" in low:
                for quoted in re.findall(r"\"([^\"]+)\"", line.replace("“", '"').replace("”", '"')):
                    term = quoted.lower().strip(" .,…")
                    if term and term not in terms and len(term) < 40:
                        terms.append(term)
                source = str(voice_path)
    return terms, source


def spoken_from_script_md(text: str) -> str:
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    kept = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", ">", "|", "- [", "```")):
            continue
        stripped = re.sub(r"\[[^\]]*\]", "", stripped).strip()
        if stripped:
            kept.append(stripped)
    return " ".join(kept)


# ---------- validation ----------

class Report:
    def __init__(self) -> None:
        self.failures: list[dict[str, Any]] = []
        self.warnings: list[dict[str, Any]] = []
        self.metrics: dict[str, Any] = {}

    def fail(self, code: str, detail: str, **extra: Any) -> None:
        self.failures.append({"code": code, "detail": detail, **extra})

    def warn(self, code: str, detail: str, **extra: Any) -> None:
        self.warnings.append({"code": code, "detail": detail, **extra})

    def soft(self, strict: bool, code: str, detail: str, **extra: Any) -> None:
        (self.fail if strict else self.warn)(code, detail, **extra)


def check_schema(p: dict[str, Any], r: Report) -> bool:
    ok = True
    for key in ("lane", "format", "target_seconds", "hook_options", "selected_hook_id", "beats", "claims", "cta", "status", "approvals"):
        if p.get(key) in (None, "", []) and key != "claims":
            r.fail("schema_missing_field", f"packet.{key} is missing or empty")
            ok = False
    if p.get("lane") not in LANES:
        r.fail("schema_bad_lane", f"lane must be one of {sorted(LANES)}")
    if p.get("format") not in FORMATS:
        r.fail("schema_bad_format", f"format must be one of {sorted(FORMATS)}")
    if p.get("status") not in STATUSES:
        r.fail("schema_bad_status", f"status must be one of {sorted(STATUSES)}")
    # Sid 2026-10-13: two approved Short styles, plus collage on trial since 2026-10-22; the visual plan confirms the choice.
    style = p.get("visual_style")
    if style in (None, ""):
        r.warn("visual_style_missing", "visual_style is not set; suggest one from the story's shape (lib/styles.py list)")
    elif style not in VISUAL_STYLES:
        alias = styles.resolve(style) if isinstance(style, str) else None
        hint = f" ({style!r} is the {alias} style: write visual_style: {alias})" if alias in VISUAL_STYLES else ""
        r.fail("schema_bad_visual_style", f"visual_style must be one of {sorted(VISUAL_STYLES)}{hint}")
    target = p.get("target_seconds")
    # Past 180 s only with Sid's recorded OK (length_waiver.sid_said): it won't post as a YouTube Short
    # (Sid, 2026-11-15, How the AI race started Parts 3-4: "the leangyh is fine").
    waiver = p.get("length_waiver") if isinstance(p.get("length_waiver"), dict) else {}
    cap = 360 if str(waiver.get("sid_said") or "").strip() else 180
    if not isinstance(target, (int, float)) or not 15 <= target <= cap:
        r.fail("schema_bad_target_seconds", "target_seconds must be a number from 15 to 180 "
               "(up to 360 with length_waiver.sid_said, Sid's words)")
    elif target > 180:
        r.warn("over_youtube_short_limit", f"{target:.0f} s is over YouTube's 3:00 Short limit; Reels and TikTok only, or a regular YouTube video")
        ok = False
    hooks = p.get("hook_options") or []
    if len(hooks) != 3 or any(not str(h.get("text", "")).strip() for h in hooks):
        r.fail("hook_options_not_three", "provide exactly three filled hook options")
    if hooks and p.get("selected_hook_id") not in {h.get("id") for h in hooks}:
        r.fail("selected_hook_unknown", "selected_hook_id does not name a hook option")
    claim_ids = [c.get("id") for c in p.get("claims") or []]
    if len(claim_ids) != len(set(claim_ids)):
        r.fail("claim_ids_not_unique", "claim ids repeat")
    beat_ids = []
    for b in p.get("beats") or []:
        beat_ids.append(b.get("id"))
        if b.get("intent") not in INTENTS:
            r.fail("beat_bad_intent", f"{b.get('id')}: intent must be one of {sorted(INTENTS)}")
            ok = False
        if b.get("visual_intent") not in VISUALS:
            r.fail("beat_bad_visual_intent", f"{b.get('id')}: visual_intent must be one of {sorted(VISUALS)}")
            ok = False
        if not isinstance(b.get("est_seconds"), (int, float)) or b.get("est_seconds") <= 0:
            r.fail("beat_bad_est_seconds", f"{b.get('id')}: est_seconds must be a positive number")
            ok = False
        if not str(b.get("text", "")).strip():
            r.fail("beat_empty_text", f"{b.get('id')}: text is empty")
        for cid in b.get("claims") or []:
            if cid not in claim_ids:
                r.fail("beat_unknown_claim", f"{b.get('id')} references unknown claim {cid}")
    if len(beat_ids) != len(set(beat_ids)):
        r.fail("beat_ids_not_unique", "beat ids repeat")
    if (p.get("cta") or {}).get("type") not in CTA_TYPES:
        r.fail("cta_bad_type", f"cta.type must be one of {sorted(CTA_TYPES)}")
    return ok


def check_budget(p: dict[str, Any], beats: list[dict], strict: bool, r: Report) -> None:
    target = float(p["target_seconds"])
    total_words = sum(len(words(b["text"])) for b in beats)
    # A packet may name its voice's natural rate (Sid 2026-11-24: narration plays as read, never sped up;
    # story-lively reads about 2.9 words/s). Default stays 3.4.
    wps = float(p.get("narration_wps") or WPS)
    low, high = wps * target * (1 - BUDGET_TOLERANCE), wps * target * (1 + BUDGET_TOLERANCE)
    r.metrics.update(total_words=total_words, word_budget=[round(low), round(high)], words_per_second=round(total_words / target, 2))
    if not low <= total_words <= high:
        # A warning only (Sid 2026-11-13 "time never justifies cuts", 2026-11-14 "it can be longer"): change
        # target_seconds to fit the script; never cut or split a line to meet the budget.
        r.warn("word_budget", f"{total_words} words for {target:g} s; budget is {low:.0f} to {high:.0f} ({wps:g} words/s, "
               "+/-10%): set target_seconds to the script, don't cut a line to fit")
    est = sum(float(b["est_seconds"]) for b in beats)
    r.metrics["est_seconds_total"] = round(est, 1)
    if abs(est - target) > 0.15 * target:
        r.warn("est_seconds_off_target", f"beat est_seconds sum to {est:g} s against target {target:g} s")
    for b in beats:
        n = len(words(b["text"]))
        if n / float(b["est_seconds"]) > 3.9:
            r.warn("beat_overpacked", f"{b['id']}: {n} words in {b['est_seconds']} s is over 3.9 words/s; cut words, don't speed up")


def check_hook(p: dict[str, Any], beats: list[dict], strict: bool, r: Report) -> None:
    if beats[0]["intent"] != "hook":
        r.fail("first_beat_not_hook", "the first beat must have intent hook")
    hook_sentence = first_sentence(beats[0]["text"])
    n = len(words(hook_sentence))
    r.metrics["hook_words"] = n
    if n > 15:
        r.soft(strict, "hook_too_long", f"hook sentence is {n} words; keep it to 12, never over 15: {hook_sentence!r}")
    elif n > 12:
        r.warn("hook_long", f"hook sentence is {n} words; 12 or fewer lands the result inside 3 s")
    low = straight(hook_sentence.lower())
    for pattern, code in BANNED_OPENERS:
        if re.search(pattern, low):
            r.soft(strict, f"hook_banned_opener_{code}", f"hook opens with a banned pattern ({code}): {hook_sentence!r}")
    if LIST_PROMISE.search(re.sub(r"^(so|okay|ok|alright|now|and)[, ]+", "", low)):
        r.soft(strict, "hook_list_promise", f"hook is a list or step promise; open on the result instead: {hook_sentence!r}")
    if not RESULT_CUES.search(low) and not re.search(r"\b\w{3,}ed\b", low):
        r.warn("hook_result_unclear", "hook has no result cue (built, shipped, solved, a number); check it states a result, not a promise")
    tested = any(c.get("tested_by_sid") for c in p.get("claims") or [])
    if HYPE.search(hook_sentence) and not tested:
        r.warn("hook_hype_untested", "hype word in the hook with no claim Sid has tested")
    selected = {h.get("id"): h for h in p.get("hook_options") or []}.get(p.get("selected_hook_id"))
    if selected and jaccard(selected.get("text", ""), hook_sentence) < 0.6:
        r.warn("hook_differs_from_selected", "the first beat's opening sentence does not match the selected hook option")
    for h in p.get("hook_options") or []:
        if h.get("id") == p.get("selected_hook_id"):
            continue
        text = straight(first_sentence(str(h.get("text", ""))).lower())
        if any(re.search(pat, text) for pat, _ in BANNED_OPENERS) or LIST_PROMISE.search(text):
            r.warn("hook_option_banned_pattern", f"hook option {h.get('id')} uses a banned opener or list promise")
    if not p.get("hook_sources"):
        r.warn("hook_sources_missing", "hook_sources is empty: read hook_bank.py patterns (and title_bank.py patterns, "
               "learnings.py applicable) before writing hooks, and list the pattern keys or hook ids the options lean on")


# Sid 2026-10-18, from the Haiku Short: every generic draft got good once his view came in ("i dont care just about
# haiku's release", "say something that is actually useful and meaningful"), a bare number needed "what does it mean?",
# and the abstract close "doesn't make sense to me".


def check_take(p: dict[str, Any], r: Report) -> None:
    """Sid's take in his words before hooks are written. schema_version 2 packets fail without it (or a reason
    he gave for skipping); older packets get a warning."""
    take = p.get("sid_take") if isinstance(p.get("sid_take"), dict) else {}
    if str(take.get("skipped_reason") or "").strip():
        return
    answers = [a for a in take.get("answers") or [] if isinstance(a, dict) and str(a.get("sid_said") or "").strip()]
    hard = int(p.get("schema_version") or 0) >= 2
    if not answers or not str(take.get("take") or "").strip():
        (r.fail if hard else r.warn)("sid_take_missing", "sid_take has no answers in Sid's words or no one-line take: "
                                     "ask him the take questions (SKILL.md step 1b) before writing hooks")
    elif not str(take.get("evidence_check") or "").strip():
        r.warn("sid_take_evidence_check_missing", "sid_take.evidence_check is empty: say where the research supports "
               "his take and where it stops")


SPOKEN_CREDIT = re.compile(r"\b([A-Z][\w.]*(?:\s[A-Z][\w.]*)?)('s)?\s(says|said|claims|reports|announced)\b")
FALSE_REVEAL = re.compile(r"here'?s the catch|the (part|thing) (most )?people miss|plot twist|here'?s the twist", re.I)
NUM = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d+)"
BARE_PART = re.compile(rf"\bpart {NUM} of {NUM}\s*(?:[.,!?;]|$|\s(?:so|and)\b)", re.I)
ANALOGY = re.compile(r"\b(it'?s like|think of (it|this) (as|like)|imagine|picture this|is like a|like a \w+ (who|that))\b", re.I)
REJECTED_EXAMPLES = {  # analogies and examples Sid rejected as not fitting (scripts audit, 2026-11-18)
    r"\bSATs?\b": "the SAT (Sid 2026-11-12: 'the SAT?? thats not a practide it doenst fit')",
    r"\bred ink\b": "red ink (Sid 2026-11-12: 'never the RED INK??? wat does that even mena?')",
    r"\bUSB-?C\b": "USB-C as an analogy (Sid 2026-10-18)",
}


def manifest_series(base: Path | None) -> dict[str, Any]:
    """The project manifest's series block (part, of), for packets that don't carry one. Read with a regex so the
    validator keeps running without PyYAML."""
    m = (base / "content-manifest.yaml") if base else None
    if not m or not m.is_file():
        return {}
    block = re.search(r"^series:\s*\n((?:[ \t]+.*\n?)*)", m.read_text(encoding="utf-8"), re.M)
    if not block:
        return {}
    out = {}
    for k in ("id", "part", "of"):
        v = re.search(rf"^\s+{k}:\s*\"?([^\"#\n]+)", block.group(1), re.M)
        if v:
            out[k] = v.group(1).strip()
    return out


def check_said_lines(p: dict[str, Any], beats: list[dict], strict: bool, r: Report, base: Path | None = None) -> None:
    """Sid's repeated script notes (ticket #47 follow-up, 2026-11-18)."""
    quotes = {c.get("id") for c in p.get("claims") or [] if c.get("quote")}
    for b in beats:
        if SPOKEN_CREDIT.search(b["text"]) and not (set(b.get("claims") or []) & quotes):
            r.warn("spoken_credit_on_fact", f"{b['id']}: {SPOKEN_CREDIT.search(b['text']).group(0)!r}: say a how-it-works "
                   "fact plainly and credit it on screen; mark the claim quote: true only when the words are the point "
                   "(Sid 2026-11-13: 'stop saying things like anthropic says')")
        for pat, why in REJECTED_EXAMPLES.items():
            if re.search(pat, b["text"]):
                r.soft(strict, "rejected_example", f"{b['id']} uses {why}")
        m = ANALOGY.search(b["text"])
        if m and not b.get("analogy_ok"):
            r.warn("analogy_check", f"{b['id']}: analogy {m.group(0)!r}: does it fit and did Sid ask for one? Read it "
                   "cold; set analogy_ok on the beat once he has (Sid rejected 7+ that didn't fit)")
    series = p.get("series") if isinstance(p.get("series"), dict) else manifest_series(base)
    part = int(series.get("part") or 0) if str(series.get("part") or "").isdigit() else 0
    for b in beats:
        m = FALSE_REVEAL.search(b["text"])
        if m and part > 1:   # a warning: it can be new in a later part (How AI learns Part 5's catch was approved)
            r.warn("false_reveal", f"{b['id']}: {m.group(0)!r} in part {part}: check it against parts 1-{part - 1}; if "
                   "they taught it, state it as what the series built to (Sid 2026-11-13: 'that's not a catch anymore')")
        elif m:
            r.warn("false_reveal", f"{b['id']}: {m.group(0)!r}: only if it is new to the viewer")
    close = [b for b in beats if b.get("intent") == "close"]
    if close and series:
        m = BARE_PART.search(close[-1]["text"])
        if m:
            r.soft(strict, "series_close_bare", f"{close[-1]['id']}: {m.group(0).strip()!r} doesn't say part of what: name "
                   "the series and its arc ('part six of eight on how AI learns, from reading the internet to learning "
                   "on the job. Follow for the rest.'; Sid 2026-11-12: 'part 6 of 8 of wahtt?')")


def check_meaning(beats: list[dict], r: Report) -> None:
    """The close speaks to the viewer (numbers are covered by number_consequence_check)."""
    close = [b for b in beats if b.get("intent") == "close"]
    if close and not re.search(r"\b(you|your|you're|you'll)\b", close[-1]["text"], re.I):
        r.warn("close_no_viewer_takeaway", "the close never says what this means for the viewer (\"and for you, it means...\")")


def check_sentences(beats: list[dict], strict: bool, r: Report) -> None:
    lens = [len(words(s)) for b in beats for s in sentences(b["text"])]
    if not lens:
        return
    avg = sum(lens) / len(lens)
    r.metrics.update(sentence_count=len(lens), sentence_avg_words=round(avg, 1), sentence_max_words=max(lens))
    if avg > 16:
        r.soft(strict, "sentence_avg_high", f"average sentence is {avg:.1f} words; keep it 10 to 16")
    elif avg < 10:
        r.warn("sentence_avg_low", f"average sentence is {avg:.1f} words; fine for demo talk, check it doesn't read as fragments")
    for b in beats:
        for s in sentences(b["text"]):
            if len(words(s)) > 25:
                r.warn("sentence_too_long", f"{b['id']}: {len(words(s))} words, over 25: {s!r} (check it reads "
                       "aloud; don't split it into fragments)")


def starts(beats: list[dict]) -> dict[str, float]:
    total = sum(float(b["est_seconds"]) for b in beats)
    elapsed, result = 0.0, {}
    for b in beats:
        result[b["id"]] = elapsed / total if total else 0.0
        elapsed += float(b["est_seconds"])
    return result


def check_structure(p: dict[str, Any], beats: list[dict], strict: bool, r: Report) -> None:
    pos = starts(beats)
    turns = [b for b in beats if b["intent"] == "turn"]
    if not turns:
        r.warn("turn_missing", "no turn beat; a turn (an objection, a 'but') between 35% and 55% often helps. In a "
               "later series part, state what the series taught as the payoff, never as a catch or reveal")
    else:
        best = min(turns, key=lambda b: abs(pos[b["id"]] - 0.45))
        at = pos[best["id"]]
        r.metrics["turn_at"] = round(at, 2)
        if not 0.30 <= at <= 0.60:
            r.warn("turn_out_of_window", f"turn {best['id']} starts at {at:.0%}; place it between 35% and 55%")
        elif not 0.35 <= at <= 0.55:
            r.warn("turn_near_window_edge", f"turn {best['id']} starts at {at:.0%}; target 35% to 55%")
    mechs = [b for b in beats if b["intent"] == "mechanism"]
    needs_mech = p.get("format") in {"launch", "demo"}
    if not mechs:
        if needs_mech:
            r.soft(strict, "mechanism_missing", "launch and demo Shorts name the mechanism (real term, then plain words) by about 25%")
        else:
            r.warn("mechanism_missing", "no mechanism beat; fine for a pure story, otherwise name how it works by about 25%")
    else:
        at = pos[mechs[0]["id"]]
        r.metrics["mechanism_at"] = round(at, 2)
        if at > 0.30:
            r.warn("mechanism_late", f"mechanism starts at {at:.0%}; aim for about 25%")
    # caveat beside the claim it qualifies
    for i, b in enumerate(beats):
        if b["intent"] != "caveat":
            continue
        neighbours = [beats[j] for j in (i - 1, i + 1) if 0 <= j < len(beats)]
        if not b.get("claims") and not any(n.get("claims") for n in neighbours):
            r.soft(strict, "caveat_not_beside_claim", f"caveat {b['id']} is not next to a beat that carries a claim")
    # close
    last = beats[-1]
    if last["intent"] != "close":
        r.soft(strict, "close_missing", "the last beat must have intent close (thesis line or long-video pointer)")
    hook_sentence = first_sentence(beats[0]["text"])
    loop = loop_of(p)
    for s in sentences(last["text"]):
        if jaccard(s, hook_sentence) >= 0.6 or (len(words(hook_sentence)) > 3 and " ".join(norm_words(hook_sentence)) in " ".join(norm_words(last["text"]))):
            if loop:  # replayed, the hook would be said twice back to back: the 0.51x loop-back pattern (rule 21)
                r.warn("loop_echoes_hook", f"the last line echoes the hook ({s!r}); on replay it is heard twice in a "
                       "row. End on a line that leads into the hook instead")
            else:
                r.soft(strict, "close_repeats_hook", f"close repeats the hook: {s!r}; land a thesis instead of a loop-back")
            break
    if loop:
        check_loop_bridge(loop, beats, r)
    cta = p.get("cta") or {}
    if cta.get("type") == "long-video":
        if not str(cta.get("long_video", "")).strip():
            r.warn("cta_long_video_unnamed", "cta.long_video should name the VID project or URL being pointed to")
        if not re.search(r"\b(video|full|deep dive|breakdown|walkthrough|episode)\b", last["text"], re.I):
            r.warn("cta_long_video_not_said", "cta is long-video but the close never points to the longer video")
    ctype, ask = cta.get("type"), str(cta.get("text", "")).strip()
    if ctype and ctype not in CTA_TYPES:
        r.fail("cta_bad_type", f"cta.type must be one of {sorted(CTA_TYPES)}, got {ctype!r}")
    # Sid 2026-10-13: Shorts end with a one-line ask by default (comment or follow); a video without one says why.
    if ctype in (None, "", "thesis") and not str(cta.get("no_ask_reason", "")).strip():
        r.warn("cta_no_ask", "no ask after the thesis; add a comment-question or follow line, or set cta.no_ask_reason (Sid's call)")
    placement = cta.get("placement") or ("on-screen" if loop and not ask and cta.get("on_screen_text") else
                                         "before-final-line" if loop else "last-line")
    if placement not in CTA_PLACEMENTS:
        r.fail("cta_bad_placement", f"cta.placement must be one of {sorted(CTA_PLACEMENTS)}, got {placement!r}")
    if ctype in ASK_TYPES and loop:
        check_loop_ask(cta, ask, placement, last, r)
    elif ctype in ASK_TYPES:
        last_sentence = (sentences(last["text"]) or [""])[-1]
        if not ask:
            r.fail("cta_ask_missing", f"cta.type {ctype} needs cta.text, the spoken ask")
        elif " ".join(norm_words(ask)) != " ".join(norm_words(last_sentence)):
            r.fail("cta_ask_not_last", f"the ask must be the close's last sentence (it is {last_sentence!r})")
    if ctype in ASK_TYPES:
        if ask and len(words(ask)) > 14:
            r.soft(strict, "cta_ask_long", f"the ask is {len(words(ask))} words; keep it to one short sentence (14 or fewer)")
        if re.search(r"\byoutube\b", ask, re.I):
            r.warn("cta_says_youtube", "the voice clone says 'YouTube' badly; put the word on screen instead")
        if re.search(r"link in (my |the )?bio", ask, re.I):
            r.fail("cta_link_in_bio", "no 'link in bio' asks on original Shorts (rule 20)")
    if ctype == "comment-question" and ask and not ("?" in ask or re.search(r"\bcomment", ask, re.I)):
        r.fail("cta_question_no_ask", "a comment-question ask needs a question for the viewer or the word comment")
    if ctype == "follow" and ask and not re.search(r"\bfollow", ask, re.I):
        r.fail("cta_follow_not_said", "a follow ask has to say follow")
    if cta.get("type") == "comment-resource":
        # Sid 2026-10-12: allowed only when a real free resource exists to send.
        if not str(cta.get("keyword", "")).strip():
            r.fail("cta_comment_no_keyword", "comment-resource cta needs cta.keyword")
        if not str(cta.get("resource", "")).strip():
            r.fail("cta_comment_no_resource", "comment-resource cta needs cta.resource: the real file, repo or guide that gets sent")


def loop_of(p: dict[str, Any]) -> dict | None:
    """The packet's loop block ({bridge, experiment}), or None. `loop_experiment: true` (the 2026-10-12 s01 packet)
    reads as a loop without a bridge."""
    lp = p.get("loop")
    if isinstance(lp, dict):
        return lp
    if lp is True or p.get("loop_experiment"):
        return {"experiment": "loop-shorts", "legacy": True}
    return None


def check_loop_bridge(loop: dict, beats: list[dict], r: Report) -> None:
    """A loop Short's last sentence plays straight into its first: loop.bridge must be exactly those two sentences, so
    Sid reads the join as it will be heard (his lines are his; the bridge is shown, never rewritten)."""
    last_s = (sentences(beats[-1]["text"]) or [""])[-1]
    first_s = first_sentence(beats[0]["text"])
    joined = f"{last_s} {first_s}".strip()
    bridge = str(loop.get("bridge") or "").strip()
    r.metrics["loop_bridge"] = bridge or joined
    if not bridge:  # the 2026-10-12 packets (loop_experiment: true) predate the bridge: a warning, not a failure
        (r.warn if loop.get("legacy") else r.fail)("loop_bridge_missing", f"a loop Short needs loop.bridge, the join as "
                                                   f"heard: {joined!r}; read it aloud with Sid before lock")
    elif norm_words(bridge) != norm_words(last_s) + norm_words(first_s):
        r.fail("loop_bridge_mismatch", f"loop.bridge must be the last sentence then the first ({joined!r}), got {bridge!r}")
    tail = norm_words(last_s)[-1:] or [""]
    if re.search(r"[.!?]['\")\]]*$", last_s.strip()) and tail[0] not in LOOP_CONNECTIVES:
        r.warn("loop_bridge_closed", f"the last line ends on a full stop ({last_s!r}); the replay starts a new thought "
               "instead of finishing this one. Fine if the join reads as one idea; otherwise end on a lead-in "
               "(\"...and that's why\")")


def check_loop_ask(cta: dict, ask: str, placement: str, last: dict, r: Report) -> None:
    """Loop Shorts keep the ask but never as the last sentence: before the final line, or on screen (and in the
    caption) with no spoken ask at the end."""
    close_sents = sentences(last["text"])
    last_sentence = (close_sents or [""])[-1]
    if ask and " ".join(norm_words(ask)) == " ".join(norm_words(last_sentence)):
        r.fail("loop_ask_last", "a loop Short cannot end on the ask: it sits between the last line and the replay. Move "
                                "it before the final line (cta.placement before-final-line) or on screen")
        return
    if placement == "before-final-line":
        if not ask or " ".join(norm_words(ask)) not in [" ".join(norm_words(x)) for x in close_sents[:-1]]:
            r.fail("loop_ask_missing", "cta.placement before-final-line needs cta.text to be a sentence of the close "
                                       "before its last line")
    elif placement == "on-screen":
        shown = str(cta.get("on_screen_text") or "").strip()
        if not shown:
            r.fail("loop_ask_missing", "cta.placement on-screen needs cta.on_screen_text (8 words or fewer), also used "
                                       "in the caption")
        elif len(words(shown)) > 8:
            r.fail("loop_ask_long", f"the on-screen ask is {len(words(shown))} words; 8 or fewer")
    else:
        r.fail("loop_ask_missing", "a loop Short's ask goes before the final line or on screen (cta.placement)")


def check_claims(p: dict[str, Any], beats: list[dict], strict: bool, r: Report, base: Path | None = None) -> None:
    claims = {c.get("id"): c for c in p.get("claims") or []}
    referenced = {cid for b in beats for cid in b.get("claims") or []}
    tested = [c for c in claims.values() if c.get("tested_by_sid")]
    for cid, c in claims.items():
        if cid not in referenced:
            r.warn("claim_unused", f"claim {cid} is not carried by any beat")
        if c.get("tested_by_sid"):
            if not str(c.get("test_evidence", "")).strip() and not str(c.get("source_url", "")).strip():
                r.warn("tested_claim_no_evidence", f"claim {cid} is marked tested by Sid but test_evidence is empty")
            continue
        if str(c.get("verified_from", "")).strip():
            # First-party fact about Sid's own work, proven by a workspace file (pilot finding 2026-10-12).
            # No spoken credit needed; the file must exist.
            vf = Path(str(c["verified_from"]).split("#")[0])
            layout = resolve_layout()
            root = layout.workspace_root if layout.mode == "split" else repo_root()
            if not current(vf, root).exists():  # follows tools.workspace.moved_paths; the ledger keeps its old path
                r.fail("claim_verified_from_missing", f"claim {cid} verified_from does not exist: {c['verified_from']}")
            continue
        if not str(c.get("source_url", "")).strip():
            r.fail("claim_unsourced", f"claim {cid} is untested and has no source_url")
        if c.get("credited_on_screen"):
            # Rule 32 (Sid 2026-10-18): keep sources off camera. An untested claim may be credited by the company's own
            # screenshot on screen instead of a spoken "X says"; the registered file must exist.
            sc = str(c.get("screen_credit") or "").strip()
            sp = Path(sc).expanduser() if sc else None
            if sp is not None and not sp.is_absolute() and base is not None:
                sp = base / sp
            if not sc:
                r.fail("claim_screen_credit_missing", f"claim {cid} is credited_on_screen but names no screen_credit file")
            elif sp is not None and base is not None and not sp.exists():
                r.fail("claim_screen_credit_missing", f"claim {cid} screen_credit file not found: {sc}")
            continue
        # Untested and not credited on screen. Sid 2026-11-13 (no-x-says-plain-facts): say how-it-works facts plainly
        # and credit them on screen (credited_on_screen + screen_credit); "X says" out loud only when the quote is the
        # point. A spoken credit still counts (approved scripts use it), but the fix offered is the screen credit, and
        # spoken_credit_on_fact warns on "X says" in a line.
        if not (c.get("attribution_in_script") or c.get("quote")):
            r.soft(strict, "claim_unattributed", f"claim {cid} is untested and not credited: credit it on screen "
                   "(credited_on_screen + screen_credit); say 'X says' only when the quote is the point")
        for b in beats:
            if cid in (b.get("claims") or []) and c.get("attribution_in_script") and not ATTRIBUTION.search(b["text"]):
                r.soft(strict, "claim_attribution_not_in_text", f"{b['id']} carries untested claim {cid} marked as credited "
                       "in the script, but the line doesn't credit it: credit it on screen instead (credited_on_screen)")
    total_words = sum(len(words(b["text"])) for b in beats) or 1
    fp = sum(len(FIRST_PERSON.findall(b["text"])) for b in beats)
    r.metrics["first_person_per_100"] = round(100 * fp / total_words, 2)
    if tested:
        proof_lines = [b for b in beats if b["intent"] in {"proof", "hook"} and FIRST_PERSON.search(b["text"])]
        if not proof_lines:
            r.soft(strict, "first_person_proof_missing", "Sid tested a claim but no hook or proof beat says so in first person")
        if 100 * fp / total_words < 2:
            r.warn("first_person_low", f"{100 * fp / total_words:.1f} first-person words per 100; top Shorts run about 3")
    elif p.get("format") == "demo":
        r.soft(strict, "demo_without_tested_claim", "demo format needs at least one claim Sid has tested")
    launch = p.get("launch") or {}
    if p.get("format") == "launch":
        if not any(str(c.get("source_url", "")).strip() for c in claims.values()):
            r.fail("launch_no_source", "launch Short has no claim tied to the official source")
        if launch.get("sid_has_tried") and not tested:
            r.fail("launch_tried_but_no_tested_claim", "launch.sid_has_tried is true but no claim is marked tested_by_sid")
        if not launch.get("sid_has_tried") and not tested:
            r.warn("launch_no_first_person", "no first-person line yet; add one if Sid tries it before lock")
    for b in beats:
        for s in sentences(b["text"]):
            if NUMBER_IN_SENTENCE.search(s):
                r.warn("number_consequence_check", f"{b['id']}: confirm this number carries a consequence for the viewer: {s!r}")


# ---------- repo-episode mode (series trending-repos, "Open Source You Should Know"; issue #69) ----------
# The approved shape is the Yogurt pilot, locked v4 (VID-2026-11-repo-yogurt), and the series hub
# <content-area>/series/trending-repos.md. Only packets with script_mode: repo-episode are checked;
# every other Short is untouched. Rules: skill reference references/repo-episode.md.

REPO_MODE = "repo-episode"
REPO_SERIES_ID = "trending-repos"
REPO_SERIES_NAME = "Open Source You Should Know"
REPO_TAKE_QUOTE = "my take isnt always needed"   # Sid, 2026-11-23, the agreed exception to the take step
REPO_CHECKLIST = ("hook", "problem", "who_for", "what_you_get", "what_you_need", "how_it_works", "what_people_say",
                  "honest_limit", "close")
# Same owner/repo shape as tools.posting.shared.dm_offer.GITHUB_REPO (the DM template's link rule).
GITHUB_REPO_URL = re.compile(r"https://github\.com/([A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)/([A-Za-z0-9_.-]{1,100})")
KEYWORD_WORD = re.compile(r"[A-Za-z]{3,}")
DM_PROMISE = re.compile(r"\bDMs?\b|\bdirect messages?\b|\binbox\b", re.I)
KILL_SHOT = re.compile(r"\b(is|are|just got|it'?s)\s+(dead|over|finished|done for|cooked|obsolete)\b|\bRIP\b|\bR\.I\.P\b|"
                       r"\bkill(s|ed|er)?\b|\bgoodbye\b|\bcancel (your|that)\b|\bdelete (your|that)\b|"
                       r"\byou (don'?t|no longer) need\b|\bnever pay for\b", re.I)
DEFINES_TERM = re.compile(r"\b(a|the|this)\s+(github\s+)?(repo|repository)\s+(just\s+|basically\s+|simply\s+)?means\b|"
                          r"\b(a|the|this)\s+(github\s+)?(repo|repository)\s+is\s+(a|an|just|basically|like|where|"
                          r"the place|short)\b|\bstars?\b[^.?!]{0,40}\bwhich is how\b|\b(repo|repository)\s+(is\s+)?short for\b|\bthink of (a|the) (repo|repository)\b|"
                          r"\b(github\s+)?stars?\s+(are|is)\s+(like|basically|just|how|a way|github'?s)\b|\bstars?\s+means?\b|"
                          r"\b(a|each|every)\s+star\s+(is|means)\b|\bwhat (a repo|stars) (is|are|mean)\b", re.I)
SERIES_AD = re.compile(r"\bpart\s+\w+\s+of\b|\bthis series\b|\bthe series\b|\bepisode\s+\w+\b|\bday\s+\d+\s+of\b|"
                       r"\bfollow for the rest\b|\bnext (episode|part)\b", re.I)
INVENTED_TEST = re.compile(r"\bI\s+(tried|tested|ran|installed|used|set up|downloaded|played with)\b|"
                           r"\bI'?ve\s+(tried|tested|run|installed|used|been using|set up)\b|\bin my (test|tests|testing)\b",
                           re.I)
HEDGES = re.compile(r"\bto be fair\b|\bthat said\b|\bin fairness\b|\badmittedly\b|\bto be honest\b|\bkeep in mind\b|"
                    r"\bworth (noting|mentioning)\b|\bdisclaimer\b|\bcaveat\b|\bgrain of salt\b|\bmileage may vary\b|"
                    r"\bnot perfect\b", re.I)


def is_repo_mode(p: dict[str, Any]) -> bool:
    return p.get("script_mode") == REPO_MODE


def _same_sentence(a: str, b: str) -> bool:
    return bool(norm_words(a)) and norm_words(a) == norm_words(b)


def _keyword_at(text: str, keyword: str) -> int:
    m = re.search(rf"(?<![A-Za-z]){re.escape(keyword)}(?![A-Za-z])", text, re.I)
    return m.start() if m else -1


def _repo_beat_ids(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(v) for v in value if str(v).strip()]
    return []


def check_repo_episode(p: dict[str, Any], beats: list[dict], r: Report, base: Path | None) -> None:
    """Repo-episode mode: an agent-drafted series Short on one GitHub repo, built from the research brief with no take
    step. Mechanical checks of the approved shape only; flow, fairness and the hook's truth stay with the plain read,
    the independent editorial review and Sid."""
    r.metrics["script_mode"] = REPO_MODE
    series = p.get("series") if isinstance(p.get("series"), dict) else {}
    if series.get("id") != REPO_SERIES_ID:
        r.fail("repo_series_id", f"script_mode {REPO_MODE} needs series.id {REPO_SERIES_ID!r}")
    if series.get("spoken") is not False:
        r.fail("repo_series_spoken", "series.spoken must be false: the series name sits on the cover, title and caption, "
               "never said as an ad (Sid 2026-11-23: 'lets not have like a series ad')")
    spoken = " ".join(b["text"] for b in beats)
    name = str(series.get("name") or REPO_SERIES_NAME)
    for pat in (re.compile(re.escape(name), re.I), SERIES_AD):
        m = pat.search(spoken)
        if m:
            r.fail("repo_series_spoken", f"{m.group(0)!r} is said out loud: no series plug, part number or 'follow for the "
                   "rest' (the name goes on the cover, title and caption)")

    # Take: the agreed exception, with Sid's words as the reason.
    take = p.get("sid_take") if isinstance(p.get("sid_take"), dict) else {}
    answers = [a for a in take.get("answers") or [] if isinstance(a, dict) and str(a.get("sid_said") or "").strip()]
    if not answers and REPO_TAKE_QUOTE not in straight(str(take.get("skipped_reason") or "")).lower():
        r.fail("repo_take_reason_missing", "repo episodes skip the take step; put Sid's words in sid_take.skipped_reason: "
               "\"why do u need my take just my take isnt always needed\" (2026-11-23)")
    if (p.get("variants") or {}).get("enabled"):
        r.fail("repo_hook_variants_on", "no hook trial reels in this series (hub, 'The day'); set variants.enabled false")
    if not str(p.get("argument") or "").strip():
        r.fail("repo_argument_missing", "write packet.argument first: the whole story as one plain paragraph where each "
               "sentence answers 'so what?' for the one before (rule 30; the nine parts are a checklist, not blocks)")

    # The repo and its link.
    repo = p.get("repo") if isinstance(p.get("repo"), dict) else {}
    cta = p.get("cta") or {}
    link = str(cta.get("resource") or "").strip()
    m = GITHUB_REPO_URL.fullmatch(link)
    repo_name = ""
    if not m or m.group(2).lower().endswith(".git") or m.group(2) in (".", ".."):
        r.fail("repo_link_not_github", f"cta.resource must be the repo's own page, https://github.com/<owner>/<repo>, "
               f"exactly (got {link!r}); the DM template sends only that link")
    else:
        repo_name = m.group(2)
        full = f"{m.group(1)}/{m.group(2)}"
        if repo.get("full_name") and str(repo["full_name"]).lower() != full.lower():
            r.fail("repo_link_mismatch", f"cta.resource is {full} but repo.full_name is {repo['full_name']}")
        if repo.get("url") and str(repo["url"]).rstrip("/") != link:
            r.fail("repo_link_mismatch", f"repo.url {repo['url']} differs from cta.resource {link}")
    brief = str(repo.get("brief") or "").strip()
    if not brief:
        r.fail("repo_brief_missing", "repo.brief must name the research brief the draft was written from")
    elif base is not None:
        bp = Path(brief).expanduser()
        if not (bp if bp.is_absolute() else base / bp).is_file():
            r.fail("repo_brief_missing", f"repo.brief not found: {brief}")

    # Keyword: a common word the clone says right, not the repo's name by default (Sid 2026-11-24, YOGURT -> PRIVATE).
    keyword = str(cta.get("keyword") or "").strip()
    if not keyword:
        r.fail("repo_keyword_missing", "cta.keyword is empty: one common word, 3+ letters, that fits the repo's pitch")
    elif not KEYWORD_WORD.fullmatch(keyword):
        r.fail("repo_keyword_not_word", f"keyword {keyword!r} must be one plain word of 3+ letters (no digits, spaces "
               "or symbols): the clone has to say it and viewers have to type it")
    elif keyword.lower() == "stop":
        r.fail("repo_keyword_not_word", "STOP is reserved for opting out")
    if keyword and repo_name:
        parts = {re.sub(r"[^a-z]", "", t) for t in re.split(r"[-_.]", repo_name.lower())} | {re.sub(r"[^a-z0-9]", "", repo_name.lower())}
        if keyword.lower() in parts and not str(cta.get("keyword_name_ok") or "").strip():
            r.fail("repo_keyword_is_repo_name", f"keyword {keyword!r} is the repo's name; pick a common word that fits the "
                   "pitch (an unusual name may not be said right; Sid 2026-11-24 on YOGURT), or record his OK in "
                   "cta.keyword_name_ok")
    if keyword and not str(cta.get("keyword_why") or "").strip():
        r.warn("repo_keyword_why_missing", "cta.keyword_why: one line on why the word fits the pitch; check the clone says "
               "it right in the read before building on it")

    # Close: link said, keyword inside the DM promise, the video ends on the follow ask for more repos.
    last = beats[-1]
    close_sents = sentences(last["text"])
    ask = str(cta.get("resource_ask") or "").strip()
    if cta.get("type") != "follow":
        r.fail("repo_close_not_follow", "cta.type must be follow: the video ends on 'follow for more open-source repos "
               "like this', after the keyword ask (Sid 2026-11-24)")
    elif not re.search(r"\b(repos?|repositories|open[- ]source|tools?)\b", str(cta.get("text") or ""), re.I) and not (
            re.search(r"\bnext one\b", str(cta.get("text") or ""), re.I) and re.search(r"\brepo\b", ask, re.I)):
        # "the next one" counts right after "I'll send the repo" (Sid, 2026-12-16, sleepytoken and nanolize closes)
        # "tool" counts: Sid approved "And follow me for the next tool worth your time." (2026-12-15, ste80)
        r.fail("repo_follow_not_repos", "the follow ask says what they follow for: the next repo or tool, not just 'more'")
    if not ask:
        r.fail("repo_resource_ask_missing", "cta.resource_ask is empty: the spoken keyword line, e.g. \"Just comment the "
               "word PRIVATE, and I'll send it straight to your DMs.\"")
    else:
        idx = next((i for i, s in enumerate(close_sents) if _same_sentence(s, ask)), -1)
        if idx < 0:
            r.fail("repo_resource_ask_not_in_close", f"cta.resource_ask is not a sentence of the close {last['id']}")
        elif idx == len(close_sents) - 1:
            r.fail("repo_ends_on_keyword", "the keyword line is the last sentence; end on the follow ask instead")
        if not re.search(r"\bcomment\b", ask, re.I):
            r.fail("repo_keyword_not_in_dm_promise", "the keyword line must say 'comment' plainly")
        k_at, dm = (_keyword_at(ask, keyword) if keyword else -1), DM_PROMISE.search(ask)
        if k_at < 0 or not dm or k_at > dm.start():
            r.fail("repo_keyword_not_in_dm_promise", f"the keyword sits inside the DM promise: comment the word, then "
                   f"where it arrives (\"Just comment the word {keyword or 'X'}, and I'll send it straight to your DMs.\"); "
                   f"got {ask!r}")
    words_close = norm_words(last["text"])
    if keyword and words_close and words_close[-1] == keyword.lower():
        r.fail("repo_ends_on_keyword", "the video ends on the bare keyword; end on the follow ask")
    if not re.search(r"\blink\b", last["text"], re.I) and not re.search(r"\bsend\b.*\brepo\b", ask, re.I):
        r.fail("repo_close_link_unsaid", "the close never says what they get: the repo or its link, by DM")
    shown = str(cta.get("on_screen_text") or "")
    if not shown or (keyword and _keyword_at(shown, keyword) < 0) or not DM_PROMISE.search(shown):
        r.fail("repo_on_screen_ask", "cta.on_screen_text needs the word and where the link arrives, big and plain "
               "(e.g. 'Comment PRIVATE → repo link in your DMs')")

    # Hook, register and claims.
    hook = first_sentence(beats[0]["text"])
    m = KILL_SHOT.search(hook)
    if m:
        r.fail("repo_kill_shot_hook", f"hook {hook!r} uses {m.group(0)!r}: a plain, true claim that sets the usual way "
               "against this repo, never a kill-shot at a product (Sid 2026-11-23, hook correction)")
    for h in p.get("hook_options") or []:
        if h.get("id") != p.get("selected_hook_id") and KILL_SHOT.search(str(h.get("text") or "")):
            r.warn("repo_kill_shot_option", f"hook option {h.get('id')} is a kill-shot; the series dropped that register")
    for b in beats:
        md = DEFINES_TERM.search(b["text"])
        if md:
            r.fail("repo_defines_term", f"{b['id']}: {md.group(0)!r}: don't define 'repo' or 'stars'; the viewer knows")
    if not any(c.get("tested_by_sid") for c in p.get("claims") or []):
        for b in beats:
            mt = INVENTED_TEST.search(b["text"])
            if mt:
                r.fail("repo_invented_test", f"{b['id']}: {mt.group(0)!r} claims a test Sid didn't run; report what the "
                       "brief shows, credit the run to nobody, or mark the claim tested_by_sid with his words")

    # The nine-part checklist, one honest limit, and the people who used it.
    checklist = p.get("repo_checklist") if isinstance(p.get("repo_checklist"), dict) else {}
    ids = {b["id"]: b for b in beats}
    covered: set[str] = set()
    missing = []
    for part in REPO_CHECKLIST:
        got = _repo_beat_ids(checklist.get(part))
        unknown = [x for x in got if x not in ids]
        if not got or unknown:
            missing.append(part if not unknown else f"{part} (unknown {', '.join(unknown)})")
        covered.update(got)
    if missing:
        r.fail("repo_checklist_incomplete", f"repo_checklist must map every part to its beat ids: {', '.join(missing)}")
    off = [b["id"] for b in beats if b["id"] not in covered]
    if checklist and off:
        r.warn("repo_beat_off_checklist", f"{', '.join(off)} cover no checklist part; cut them or say which part they serve")
    caveats = [b["id"] for b in beats if b["intent"] == "caveat"]
    if len(caveats) != 1:
        r.fail("repo_limit_count", f"one honest limit, said once: exactly one caveat beat (found {len(caveats)}: "
               f"{', '.join(caveats) or 'none'}); other caveats go on screen")
    elif _repo_beat_ids(checklist.get("honest_limit")) and caveats[0] not in _repo_beat_ids(checklist.get("honest_limit")):
        r.fail("repo_limit_count", f"repo_checklist.honest_limit must point at the caveat beat {caveats[0]}")
    hedges = [(b["id"], mh.group(0)) for b in beats if b["intent"] != "caveat" for mh in HEDGES.finditer(b["text"])]
    if hedges:
        r.warn("repo_hedge_stack", "hedges outside the one limit beat (" + "; ".join(f"{i}: {t!r}" for i, t in hedges)
               + "); the first rejected draft stacked three. Keep one limit, put the rest on screen")
    claims = {c.get("id"): c for c in p.get("claims") or []}
    people = _repo_beat_ids(checklist.get("what_people_say"))
    def by_others(c: dict) -> bool:   # the research step's ledger rows say evidence: said_by_others (tools.research.repos.brief)
        return bool(c.get("said_by_others") or c.get("evidence") == "said_by_others") and bool(str(c.get("source_url") or "").strip())
    if people and not any(by_others(claims.get(cid, {})) for bid in people for cid in (ids.get(bid) or {}).get("claims") or []):
        r.fail("repo_people_say_unsourced", "the what-people-say beat must carry a claim said by others (evidence: "
               "said_by_others, or said_by_others: true) with its source_url: a real person who used it, not the repo's "
               "own pitch or a launch promo wave")

    # Length follows the explanation (about 70 to 100 s); never a word cap.
    est = sum(float(b["est_seconds"]) for b in beats)
    if est < 70:
        r.warn("repo_short_on_explanation", f"{est:g} s: Sid rejected the short cut ('we arent explaing anything'); "
               "answer why they'd use it before how, about 70 to 100 s")
    elif est > 125:
        r.warn("repo_long", f"{est:g} s is past the series' usual 70 to 100 s (the pilot ran about 107 s); check every "
               "beat earns it")


def check_abstract_run(beats: list[dict], r: Report, run_at: int = 3) -> None:
    """Warn on 3+ beats in a row with nothing checkable in them (no number, price, acronym or name)."""
    run: list[str] = []
    runs: list[list[str]] = []
    for b in beats:
        text = b.get("text") or ""
        if NUMBER_IN_SENTENCE.search(text) or CONCRETE_IN_BEAT.search(text):
            if len(run) >= run_at:
                runs.append(run)
            run = []
        else:
            run.append(b.get("id"))
    if len(run) >= run_at:
        runs.append(run)
    for ids in runs:
        r.warn("abstract_run", f"{len(ids)} beats in a row with no number, name or product ({', '.join(map(str, ids))}); "
                               "put one concrete thing in the middle one")


def check_lane(p: dict[str, Any], beats: list[dict], strict: bool, r: Report) -> None:
    total = sum(float(b["est_seconds"]) for b in beats) or 1
    off = sum(float(b["est_seconds"]) * (0.5 if b["visual_intent"] == "split" else 0 if b["visual_intent"] == "face" else 1) for b in beats)
    share = off / total
    r.metrics["off_face_share"] = round(share, 2)
    if p.get("lane") == "demo" and share < 0.70:
        r.soft(strict, "demo_lane_under_70", f"demo lane is {share:.0%} off-face; it needs at least 70% screen, graphic or B-roll")
    if p.get("lane") == "story":
        if share >= 0.70:
            r.warn("story_lane_reads_as_demo", f"story lane is {share:.0%} off-face; consider declaring the demo lane")
        elif share >= 0.40:
            r.warn("lane_half_and_half", f"story lane is {share:.0%} off-face; half-and-half Shorts never reached 2x in the corpus, and plan-short-visuals fails 40-60% without Sid's override")


def check_voice(text_by_label: list[tuple[str, str]], banned: list[str], strict: bool, r: Report) -> None:
    for label, text in text_by_label:
        for char, name in DASHES:
            if char in text:
                r.soft(strict, "voice_dash", f"{label}: contains an {name}; use a full stop or comma")
        low = text.lower().replace("’", "'")
        for term in banned:
            if re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", low):
                r.soft(strict, "voice_banned_term", f"{label}: uses {term!r} (VOICE.md never list)")


def check_cutdown(p: dict[str, Any], beats: list[dict], r: Report) -> None:
    for b in beats:
        src = b.get("source") or {}
        if not src.get("recording") or src.get("start") is None or src.get("end") is None:
            r.fail("cutdown_source_missing", f"{b['id']}: cut-down beats need source.recording, start and end")
        if src.get("verbatim") is not True:
            r.fail("cutdown_not_verbatim", f"{b['id']}: cut-down words must be Sid's verbatim recording (source.verbatim true)")


def check_funnel(p: dict[str, Any], r: Report) -> None:
    """pillar, stage, hook theme, curiosity + identification (hook-principles.md). Unlocked packets only: missing labels
    warn, wrong values fail."""
    if p.get("status") == "locked":
        return
    pillar, stage = p.get("pillar"), p.get("stage")
    if pillar in (None, ""):
        r.warn("pillar_missing", "pillar is not set; pick 1-4 from audience-profile.md")
    elif str(pillar) not in PILLARS:
        r.fail("schema_bad_pillar", f"pillar must be one of {sorted(PILLARS)}")
    if stage in (None, ""):
        r.warn("stage_missing", "stage is not set; pick tofu, mofu or bofu (hook-principles.md, stage fit)")
    elif stage not in STAGES:
        r.fail("schema_bad_stage", f"stage must be one of {sorted(STAGES)}")
    elif ((p.get("cta") or {}).get("type") not in STAGE_CLOSES[stage] and not (p.get("cta") or {}).get("no_ask_reason")
          and not is_repo_mode(p)):   # repo episodes close on the keyword ask then a follow (Sid 2026-11-24)
        r.warn("close_stage_mismatch", f"a {stage} Short usually closes with {sorted(STAGE_CLOSES[stage])}; cta.type is "
               f"{(p.get('cta') or {}).get('type')}")
    for h in p.get("hook_options") or []:
        hid = h.get("id")
        if h.get("theme") in (None, ""):
            r.warn("hook_theme_missing", f"hook option {hid}: no theme (problem, belief, question, result, trend)")
        elif h["theme"] not in THEMES:
            r.fail("schema_bad_hook_theme", f"hook option {hid}: theme must be one of {sorted(THEMES)}")
        for k in ("curiosity", "identification"):
            if not str(h.get(k) or "").strip():
                r.warn(f"hook_{k}_missing", f"hook option {hid}: say in one line what makes it pass the {k} test")
    themes = [h.get("theme") for h in p.get("hook_options") or [] if h.get("theme")]
    if len(themes) == 3 and len(set(themes)) == 1:
        r.warn("hook_options_same_theme", "all three hook options use the same theme; vary at least one")


def check_variants(p: dict[str, Any], beats: list[dict], strict: bool, r: Report) -> None:
    """Hook variants for trial-reel hook tests (opt-in per Short since 2026-10-18; on by default for series Shorts since
    2026-11-17): one to three alternative hook-beat texts on one locked body, so the test has two to four hooks."""
    v = p.get("variants") or {}
    if not v.get("enabled"):
        return
    hooks = v.get("hooks") or []
    if not 1 <= len(hooks) <= 3 or any(not str(h.get("text", "")).strip() for h in hooks):
        r.fail("variants_count", "variants.enabled needs one to three filled variants.hooks")
        return
    base = beats[0]["text"]
    seen = [first_sentence(base)]
    for h in hooks:
        sent = first_sentence(h["text"])
        n = len(words(sent))
        if n > 15:
            r.soft(strict, "variant_hook_too_long", f"variant {h.get('id')}: hook sentence is {n} words; never over 15")
        low = sent.lower().replace("’", "'")
        if any(re.search(pat, low) for pat, _ in BANNED_OPENERS) or LIST_PROMISE.search(low):
            r.soft(strict, "variant_banned_opener", f"variant {h.get('id')} uses a banned opener or list promise")
        if any(jaccard(sent, s) >= 0.8 for s in seen):
            r.fail("variant_too_similar", f"variant {h.get('id')} is nearly the same as another hook; change the opening line")
        seen.append(sent)
        bw, vw = len(words(base)), len(words(h["text"]))
        if bw and abs(vw - bw) / bw > 0.35:
            r.warn("variant_length_drift", f"variant {h.get('id')} is {vw} words against the hook beat's {bw}; keep timing close")
        if h.get("theme") and h["theme"] not in THEMES:
            r.fail("schema_bad_hook_theme", f"variant {h.get('id')}: theme must be one of {sorted(THEMES)}")
    if p.get("status") == "locked" and not v.get("approved"):
        r.warn("variants_not_approved", "variants are on but Sid has not approved them (variants.approved)")


def ngrams(text: str, n: int) -> set[tuple[str, ...]]:
    w = norm_words(text)
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def check_adapted(p: dict[str, Any], beats: list[dict], r: Report, base: Path | None) -> None:
    """Adapt mode: an original script built from an outlier. Records why it worked and never reuses its phrasing."""
    a = p.get("adapted_from") or {}
    if not a:
        return
    if not str(a.get("source") or "").strip():
        r.fail("adapted_source_missing", "adapted_from.source must name the outlier (URL or bank id)")
    if not str(a.get("why_it_worked") or "").strip():
        r.fail("adapted_why_missing", "adapted_from.why_it_worked must say what made the source work (topic, hook, structure)")
    path = a.get("transcript")
    if not path:
        r.warn("adapted_transcript_missing", "adapted_from.transcript not given; phrasing overlap was not checked")
        return
    tp = Path(path).expanduser()
    if not tp.is_absolute() and base is not None:
        tp = base / tp
    if not tp.is_file():
        r.warn("adapted_transcript_unreadable", f"adapted_from.transcript {path} not found; phrasing overlap was not checked")
        return
    shared = ngrams(" ".join(b["text"] for b in beats), COPY_NGRAM) & ngrams(tp.read_text(encoding="utf-8", errors="replace"), COPY_NGRAM)
    if shared:
        r.fail("adapted_copies_phrasing", f"{len(shared)} run(s) of {COPY_NGRAM}+ words copied from the source, e.g. "
               f"{' '.join(next(iter(shared)))!r}; rewrite in Sid's words")


def _accepted_approvers() -> set[str]:
    from tools.shared.workspace_layout import creator_profile

    profile = creator_profile()
    out: set[str] = set()
    for key in ("creator_id", "name", "brand_id", "brand_name"):
        val = profile.get(key)
        if isinstance(val, str) and val.strip():
            out.add(val.strip().lower())
    if profile["mode"] == "embedded":
        out.add("sid")
    return out


def check_lock(p: dict[str, Any], script_text: str | None, r: Report) -> None:
    lock = (p.get("approvals") or {}).get("script_lock") or {}
    if p.get("status") != "locked":
        if lock.get("status") == "approved":
            r.warn("lock_approved_status_not_locked", "script_lock is approved but status is not locked")
        return
    approver = str(lock.get("approved_by", "")).strip()
    accepted = _accepted_approvers()
    ok_approver = bool(approver) and approver.lower() in accepted
    if lock.get("status") != "approved" or not ok_approver:
        r.fail("locked_without_sid_approval", "status is locked but approvals.script_lock is not approved by the creator")
    if script_text is None:
        r.warn("lock_hash_unchecked", "pass --script to check the locked hash")
    elif lock.get("script_sha256") != hashlib.sha256(script_text.encode("utf-8")).hexdigest():
        r.fail("lock_hash_mismatch", "script.md changed after lock (sha256 differs from approvals.script_lock.script_sha256)")


def validate(packet: dict[str, Any], script_text: str | None = None, voice_path: Path | None = None,
             base: Path | None = None) -> Report:
    if voice_path is None:
        voice_path = default_voice()
    r = Report()
    if not check_schema(packet, r):
        return r
    beats = packet["beats"]
    cutdown = packet.get("source_mode") == "cutdown" or packet.get("format") == "cutdown"
    strict = not cutdown  # Sid's recorded words are verbatim: shape problems become warnings, pick other moments instead
    if packet.get("format") == "cutdown" and packet.get("source_mode") != "cutdown":
        r.fail("cutdown_mode_mismatch", "format cutdown needs source_mode cutdown")
    if cutdown:
        check_cutdown(packet, beats, r)
    check_budget(packet, beats, strict, r)
    check_hook(packet, beats, strict, r)
    check_sentences(beats, strict, r)
    check_structure(packet, beats, strict, r)
    check_claims(packet, beats, strict, r, base)
    check_lane(packet, beats, True, r)
    check_funnel(packet, r)
    if not cutdown:
        check_take(packet, r)
    check_meaning(beats, r)
    check_said_lines(packet, beats, strict, r, base)
    check_abstract_run(beats, r)
    check_variants(packet, beats, strict, r)
    check_adapted(packet, beats, r, base)
    if is_repo_mode(packet):
        check_repo_episode(packet, beats, r, base)
    elif (packet.get("series") or {}).get("id") == REPO_SERIES_ID and packet.get("status") != "locked":
        r.warn("repo_mode_unset", f"a {REPO_SERIES_ID} episode: set script_mode {REPO_MODE!r} to run the repo-episode checks")
    banned, source = voice_banned_terms(voice_path)
    r.metrics["voice_terms_source"] = source
    texts = [(b["id"], b["text"]) for b in beats]
    texts += [(f"hook option {h.get('id')}", str(h.get("text", ""))) for h in packet.get("hook_options") or []]
    texts += [(f"variant {h.get('id')}", str(h.get("text", ""))) for h in (packet.get("variants") or {}).get("hooks") or []]
    check_voice(texts, banned, strict, r)
    if script_text is not None:
        check_voice([("script.md", script_text)], banned, strict, r)
        spoken = norm_words(spoken_from_script_md(script_text))
        expected = norm_words(" ".join(b["text"] for b in beats))
        if spoken != expected:
            idx = next((i for i, (a, b) in enumerate(zip(spoken, expected)) if a != b), min(len(spoken), len(expected)))
            r.fail("script_md_out_of_sync", f"script.md spoken words differ from the packet beats at word {idx + 1}",
                   script_md=" ".join(spoken[idx:idx + 8]), packet=" ".join(expected[idx:idx + 8]))
    check_lock(packet, script_text, r)
    return r


def result_payload(r: Report, packet_path: str) -> dict[str, Any]:
    return {"passed": not r.failures, "packet": packet_path, "failures": r.failures, "warnings": r.warnings, "metrics": r.metrics}


def summary(payload: dict[str, Any]) -> str:
    m = payload["metrics"]
    lines = [f"{'PASS' if payload['passed'] else 'FAIL'}: {payload['packet']}"]
    if m:
        lines.append(
            "  words {total_words} (budget {wb}), hook {hook_words} words, sentences avg {sa} max {sm}, "
            "turn at {turn}, off-face {off}".format(
                total_words=m.get("total_words"), wb=m.get("word_budget"), hook_words=m.get("hook_words"),
                sa=m.get("sentence_avg_words"), sm=m.get("sentence_max_words"), turn=m.get("turn_at"), off=m.get("off_face_share"),
            )
        )
    for f in payload["failures"]:
        lines.append(f"  FAIL {f['code']}: {f['detail']}")
    for w in payload["warnings"]:
        lines.append(f"  warn {w['code']}: {w['detail']}")
    return "\n".join(lines)


def _abstract_codes(texts: list[str]) -> int:
    r = Report()
    check_abstract_run([{"id": f"B{i}", "text": t} for i, t in enumerate(texts, 1)], r)
    return sum(w["code"] == "abstract_run" for w in r.warnings)


def repo_self_test(voice: Path | None) -> dict[str, bool]:
    """Repo-episode mode on the practice packet (studio-plugin/evals/repo-episode-script): it passes, and each Sid rule
    broken on a copy fails with its own code."""
    base = _repo_practice_dir()
    good = json.loads((base / "short-script.json").read_text(encoding="utf-8"))
    md = (base / "script.md").read_text(encoding="utf-8")

    def run(mutate=None, script=None):
        g = json.loads(json.dumps(good))
        if mutate:
            mutate(g)
        return validate(g, script, voice, base)

    def codes(r, kind="failures"):
        return {x["code"] for x in getattr(r, kind)}

    def close(spoken, **cta):
        def m(g):
            g["beats"][-1]["text"] = spoken
            g["cta"].update(cta)
        return m

    def beat(i, text):
        def m(g):
            g["beats"][i]["text"] = text
        return m

    def both(*ms):
        def m(g):
            for f in ms:
                f(g)
        return m

    ok_close = good["beats"][-1]["text"]
    plain = run(script=md)
    as_buzz = run(close(ok_close.replace("OFFLINE", "BUZZ"), keyword="BUZZ", on_screen_text="Comment BUZZ → repo link in your DMs",
                        resource_ask=good["cta"]["resource_ask"].replace("OFFLINE", "BUZZ")))
    buzz_ok = run(both(close(ok_close.replace("OFFLINE", "BUZZ"), keyword="BUZZ", on_screen_text="Comment BUZZ → link in your DMs",
                             resource_ask=good["cta"]["resource_ask"].replace("OFFLINE", "BUZZ")),
                       lambda g: g["cta"].update(keyword_name_ok="Sid: 'buzz is fine, the clone says it'")))
    digits = run(lambda g: g["cta"].update(keyword="GPT4"))
    bare_end = run(close("But if you want your recordings turned into text, it's worth a try. Want the link? Just comment the word OFFLINE.",
                         type="comment-resource", text="Just comment the word OFFLINE.", resource_ask="Just comment the word OFFLINE."))
    dm_first = run(close("Want the link? I'll send it straight to your DMs if you comment OFFLINE. And follow for more open-source repos like this.",
                         resource_ask="I'll send it straight to your DMs if you comment OFFLINE."))
    no_link = run(close("Just comment the word OFFLINE, and I'll send it straight to your DMs. And follow for more open-source repos like this."))
    vague_follow = run(close(ok_close.replace("open-source repos like this", "like this"), text="And follow for more like this."))
    site = run(lambda g: g["cta"].update(resource="https://buzz.example.com"))
    subpage = run(lambda g: g["cta"].update(resource="https://github.com/chidiwilliams/buzz/releases"))
    other_repo = run(lambda g: g["cta"].update(resource="https://github.com/openai/whisper"))
    said_series = run(beat(0, good["beats"][0]["text"] + " This is Open Source You Should Know."))
    part_n = run(beat(6, good["beats"][6]["text"] + " This is part three of the series."))
    spoken_flag = run(lambda g: g["series"].update(spoken=True))
    kill = run(both(beat(0, "Otter is dead because of this repo."),
                    lambda g: g["hook_options"][0].update(text="Otter is dead because of this repo.")))
    define = run(beat(3, good["beats"][3]["text"] + " A repo just means its code is public on GitHub."))
    stars = run(beat(5, good["beats"][5]["text"] + " Stars are basically how developers bookmark a project."))
    two_limits = run(lambda g: g["beats"][2].update(intent="caveat"))
    hedge = run(beat(2, "To be fair, that's fine for a lot of things. But for a client interview, you might want the audio to stay on your laptop."))
    no_take = run(lambda g: g["sid_take"].update(skipped_reason=""))
    tested = run(beat(5, "And people use it for real things. I tried it on my lecture notes and it was great."))
    no_checklist = run(lambda g: g["repo_checklist"].pop("what_people_say"))
    unsourced_people = run(lambda g: [c.update(said_by_others=False, evidence="stated_by_docs") for c in g["claims"]])
    variants = run(lambda g: g["variants"].update(enabled=True, hooks=[{"id": "V1", "text": "Free transcripts on your laptop.", "theme": "result"}]))
    no_brief = run(lambda g: g["repo"].update(brief="no-such-brief.md"))
    short = run(lambda g: [b.update(est_seconds=6) for b in g["beats"]])
    no_mode = run(lambda g: g.pop("script_mode"))
    return {
        "repo_practice_passes": not plain.failures,
        "repo_series_name_unset_warns_only": not [c for c in codes(no_mode) if c.startswith("repo_")]
                                             and "repo_mode_unset" in codes(no_mode, "warnings"),
        "repo_keyword_repo_name_fails": "repo_keyword_is_repo_name" in codes(as_buzz),
        "repo_keyword_name_ok_with_sid_words": "repo_keyword_is_repo_name" not in codes(buzz_ok),
        "repo_keyword_must_be_a_word": "repo_keyword_not_word" in codes(digits),
        "repo_bare_keyword_ending_fails": {"repo_ends_on_keyword", "repo_close_not_follow"} <= codes(bare_end),
        "repo_keyword_inside_dm_promise": "repo_keyword_not_in_dm_promise" in codes(dm_first),
        "repo_close_says_link": "repo_close_link_unsaid" in codes(no_link),
        "repo_follow_names_repos": "repo_follow_not_repos" in codes(vague_follow),
        "repo_link_github_only": all("repo_link_not_github" in codes(x) for x in (site, subpage)),
        "repo_link_matches_repo": "repo_link_mismatch" in codes(other_repo),
        "repo_series_never_spoken": all("repo_series_spoken" in codes(x) for x in (said_series, part_n, spoken_flag)),
        "repo_kill_shot_hook_fails": "repo_kill_shot_hook" in codes(kill),
        "repo_no_defining_terms": all("repo_defines_term" in codes(x) for x in (define, stars)),
        "repo_one_limit_only": "repo_limit_count" in codes(two_limits),
        "repo_hedge_outside_limit_warns": "repo_hedge_stack" in codes(hedge, "warnings") and not hedge.failures,
        "repo_take_quote_required": "repo_take_reason_missing" in codes(no_take),
        "repo_no_invented_test": "repo_invented_test" in codes(tested),
        "repo_checklist_complete": "repo_checklist_incomplete" in codes(no_checklist),
        "repo_people_say_sourced": "repo_people_say_unsourced" in codes(unsourced_people),
        "repo_no_hook_variants": "repo_hook_variants_on" in codes(variants),
        "repo_brief_must_exist": "repo_brief_missing" in codes(no_brief),
        "repo_short_warns_not_fails": "repo_short_on_explanation" in codes(short, "warnings"),
    }


def self_test() -> int:
    dv = default_voice()
    voice = dv if dv.is_file() else None
    fixtures = _fixtures_dir()
    good = json.loads((fixtures / "pass.short-script.json").read_text(encoding="utf-8"))
    good_md = (fixtures / "pass.script.md").read_text(encoding="utf-8")
    bad = json.loads((fixtures / "fail.short-script.json").read_text(encoding="utf-8"))
    r_good = validate(good, good_md, voice)
    r_bad = validate(bad, None, voice)
    expected_bad = {
        "hook_too_long", "hook_banned_opener_so_opener", "hook_list_promise",
        "caveat_not_beside_claim", "close_repeats_hook", "claim_unattributed",
        "demo_lane_under_70", "voice_dash", "voice_banned_term",
    }
    got_bad = {f["code"] for f in r_bad.failures}
    missing = sorted(expected_bad - got_bad)
    # a drifted script.md and a lock without approval must also fail
    drift = validate(good, good_md.replace("loads them", "reloads them"), voice)
    locked = dict(good, status="locked")
    r_lock = validate(locked, good_md, voice)
    no_style = validate({k: v for k, v in good.items() if k != "visual_style"}, good_md, voice)
    bad_style = validate(dict(good, visual_style="watercolor"), good_md, voice)
    def with_close(text, cta):
        g = json.loads(json.dumps(good)); g["beats"][-1]["text"] = g["beats"][-1]["text"].rstrip() + " " + text; g["cta"] = cta
        return validate(g, None, voice)
    q_ok = with_close("Is Meta too late to catch up? Tell me in the comments.", {"type": "comment-question", "text": "Tell me in the comments."})
    q_missing = with_close("", {"type": "comment-question", "text": "Would you switch? Comment below."})
    f_bad = with_close("Thanks for watching.", {"type": "follow", "text": "Thanks for watching."})
    def variant(**changes):
        g = json.loads(json.dumps(good)); g.update(changes)
        return validate(g, None, voice)
    hook_text = good["beats"][0]["text"]
    three = [{"id": "V1", "text": "Claude now remembers your project between chats.", "theme": "result"},
             {"id": "V2", "text": "Your AI forgets everything? Not anymore.", "theme": "problem"},
             {"id": "V3", "text": "The model never learned about you. The app did.", "theme": "belief"}]
    v_ok = variant(variants={"enabled": True, "hooks": three})
    v_dup = variant(variants={"enabled": True, "hooks": [three[0], dict(three[0], id="V2"), three[2]]})
    labels_bad = variant(stage="awareness", pillar="9")
    curly_option = variant(hook_options=(good.get("hook_options") or []) + [{"id": "H9", "text": "If you’re a PM, read this.", "type": "callout"}])
    curly_hook = json.loads(json.dumps(good)); curly_hook["beats"][0]["text"] = "If you’re a founder, this matters. " + curly_hook["beats"][0]["text"]
    curly_hook = validate(curly_hook, None, voice)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as tf:
        tf.write("intro words then " + hook_text + " and more")
    a_copy = variant(adapted_from={"source": "swipe:x", "why_it_worked": "result in the first line", "transcript": tf.name})
    a_nowhy = variant(adapted_from={"source": "swipe:x"})
    os.unlink(tf.name)
    on_screen = json.loads(json.dumps(good))
    for c in on_screen["claims"]:
        if not c.get("tested_by_sid"):
            c.update(attribution_in_script=False, credited_on_screen=True, screen_credit="assets/shot.png")
    for b in on_screen["beats"]:
        b["text"] = b["text"].replace("Acme's docs say", "The docs show").replace("Acme says", "It looks like")
    r_screen = validate(on_screen, None, voice)                               # no base: the file can't be checked, credit accepted
    r_screen_missing = validate(on_screen, None, voice, Path(tempfile.gettempdir()) / "no-such-project")
    take_ok = variant(schema_version=2, sid_take={"answers": [{"question": "What does it mean?", "sid_said": "AI is helping build AI"}],
                                                  "take": "AI is now helping build the next AI", "evidence_check": "shown for code, not for Haiku"})
    take_none = variant(schema_version=2, sid_take={"answers": [], "take": ""})
    take_skip = variant(schema_version=2, sid_take={"skipped_reason": "Sid: just write it"})
    def looped(close_extra, cta, bridge=True, **loop_extra):
        g = json.loads(json.dumps(good))
        if close_extra:
            g["beats"][-1]["text"] = close_extra + " " + g["beats"][-1]["text"]
        g["cta"] = cta
        last_s = sentences(g["beats"][-1]["text"])[-1]
        g["loop"] = {"experiment": "loop-shorts", **({"bridge": f"{last_s} {first_sentence(g['beats'][0]['text'])}"}
                                                   if bridge is True else {"bridge": bridge} if bridge else {}), **loop_extra}
        return validate(g, None, voice)
    lp_ok = looped("Tell me in the comments: would you trust it?", {"type": "comment-question",
                   "text": "Tell me in the comments: would you trust it?", "placement": "before-final-line"})
    lp_screen = looped("", {"type": "follow", "text": "", "placement": "on-screen", "on_screen_text": "Follow for more"})
    lp_last = json.loads(json.dumps(good))
    lp_last["beats"][-1]["text"] += " Follow for more."
    lp_last["cta"] = {"type": "follow", "text": "Follow for more."}
    lp_last["loop"] = {"bridge": "Follow for more. " + first_sentence(good["beats"][0]["text"])}
    lp_last = validate(lp_last, None, voice)
    lp_nobridge = looped("", {"type": "thesis", "text": "", "no_ask_reason": "test"}, bridge=None)
    lp_badbridge = looped("", {"type": "thesis", "text": "", "no_ask_reason": "test"}, bridge="Something else entirely.")
    lp_echo = json.loads(json.dumps(good))
    lp_echo["beats"][-1]["text"] = good["beats"][0]["text"]
    lp_echo["loop"] = {"bridge": f"{good['beats'][0]['text']} {good['beats'][0]['text']}"}
    lp_echo["cta"] = {"type": "thesis", "no_ask_reason": "test"}
    lp_echo = validate(lp_echo, None, voice)
    checks = {
        "loop_with_ask_before_final_line_passes": not [f for f in lp_ok.failures if f["code"].startswith(("loop_", "cta_"))],
        "loop_with_on_screen_ask_passes": not [f for f in lp_screen.failures if f["code"].startswith(("loop_", "cta_"))],
        "loop_ending_on_the_ask_fails": any(f["code"] == "loop_ask_last" for f in lp_last.failures),
        "loop_without_bridge_fails": any(f["code"] == "loop_bridge_missing" for f in lp_nobridge.failures),
        "loop_wrong_bridge_fails": any(f["code"] == "loop_bridge_mismatch" for f in lp_badbridge.failures),
        "loop_echo_warns_not_fails": any(w["code"] == "loop_echoes_hook" for w in lp_echo.warnings)
                                     and not any(f["code"] == "close_repeats_hook" for f in lp_echo.failures),
        "take_in_his_words_passes": not [f for f in take_ok.failures if f["code"].startswith("sid_take")],
        "missing_take_fails_on_v2": any(f["code"] == "sid_take_missing" for f in take_none.failures),
        "skipped_take_with_reason_passes": not [f for f in take_skip.failures if f["code"].startswith("sid_take")],
        "missing_take_warns_on_v1": any(w["code"] == "sid_take_missing" for w in r_good.warnings),
        "screen_credit_counts_as_credit": not [f for f in r_screen.failures if f["code"].startswith("claim_")],
        "screen_credit_file_must_exist": any(f["code"] == "claim_screen_credit_missing" for f in r_screen_missing.failures),
        "funnel_labels_missing_warn_only": not [f for f in r_good.failures if f["code"].startswith(("schema_bad_pillar", "schema_bad_stage"))]
                                          and any(w["code"] == "stage_missing" for w in r_good.warnings),
        "curly_callout_option_warns": any(w["code"] == "hook_option_banned_pattern" for w in curly_option.warnings),
        "curly_callout_hook_caught": any(c["code"] == "hook_banned_opener_audience_callout" for c in curly_hook.failures + curly_hook.warnings),
        "bad_funnel_labels_fail": {"schema_bad_stage", "schema_bad_pillar"} <= {f["code"] for f in labels_bad.failures},
        "abstract_run_warns": _abstract_codes(["It is really good.", "It helps a lot.", "It just works.", "Try it."]) == 1,
        "acronym_breaks_abstract_run": _abstract_codes(["It is really good.", "The AI helps a lot.", "It just works."]) == 0,
        "three_variants_pass": not [f for f in v_ok.failures if f["code"].startswith("variant")],
        "duplicate_variant_fails": any(f["code"] == "variant_too_similar" for f in v_dup.failures),
        "adapted_copy_fails": any(f["code"] == "adapted_copies_phrasing" for f in a_copy.failures),
        "adapted_needs_why": any(f["code"] == "adapted_why_missing" for f in a_nowhy.failures),
        "pass_fixture_passes": not r_good.failures,
        "thesis_without_reason_warns": any(w["code"] == "cta_no_ask" for w in r_good.warnings),
        "comment_question_last_sentence_passes": not [f for f in q_ok.failures if f["code"].startswith("cta_")],
        "ask_not_in_close_fails": any(f["code"] == "cta_ask_not_last" for f in q_missing.failures),
        "follow_must_say_follow": any(f["code"] == "cta_follow_not_said" for f in f_bad.failures),
        "missing_visual_style_warns_only": not no_style.failures and any(w["code"] == "visual_style_missing" for w in no_style.warnings),
        "unknown_visual_style_fails": any(f["code"] == "schema_bad_visual_style" for f in bad_style.failures),
        "fail_fixture_fails_with_expected_codes": not missing,
        "drifted_script_md_fails": any(f["code"] == "script_md_out_of_sync" for f in drift.failures),
        "unapproved_lock_fails": any(f["code"] == "locked_without_sid_approval" for f in r_lock.failures),
        "repo_mode_not_applied_to_other_shorts": not [c for c in r_good.failures + r_good.warnings if c["code"].startswith("repo_")],
    }
    checks.update(repo_self_test(voice))
    ok = all(checks.values())
    if not checks["pass_fixture_passes"]:
        print(summary(result_payload(r_good, "pass fixture")), file=sys.stderr)
    print(json.dumps({"passed": ok, "self_test": checks, "missing_fail_codes": missing,
                      "pass_fixture_warnings": [w["code"] for w in r_good.warnings]}, sort_keys=True))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packet", type=Path)
    ap.add_argument("--script", type=Path, help="rendered script.md to check against the packet")
    ap.add_argument("--voice", type=Path, default=None, help="VOICE.md for the banned-term list")
    ap.add_argument("--mode", choices=[REPO_MODE], help="fail unless the packet's script_mode is this mode (for routines "
                    "that must only ever validate a repo episode)")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if not args.packet:
        ap.error("--packet is required unless --self-test")
    try:
        packet = json.loads(args.packet.expanduser().read_text(encoding="utf-8"))
        script_text = args.script.expanduser().read_text(encoding="utf-8") if args.script else None
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"passed": False, "failures": [{"code": "unreadable_input", "detail": str(exc)}]}))
        return 1
    report = validate(packet, script_text, args.voice, args.packet.expanduser().resolve().parent)
    if args.mode and packet.get("script_mode") != args.mode:
        report.fail("mode_mismatch", f"--mode {args.mode} but the packet's script_mode is {packet.get('script_mode')!r}")
    payload = result_payload(report, str(args.packet))
    print(summary(payload), file=sys.stderr)
    print(json.dumps(payload, sort_keys=True))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
