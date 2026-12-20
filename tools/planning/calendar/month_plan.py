#!/usr/bin/env python3
"""Month plan helper for plan-content-month: gathers what a monthly content plan needs, checks a drafted plan against the
target funnel mix and the house rules, and records the slots Sid approved in the content calendar.

It reads banks and never writes them, except `record`, which calls content_calendar.py plan (Sid's words required), and
`slate --firm`, which calls content_calendar.py firm with Sid's words.

Run from the workspace root:

  P=tools.planning.calendar.month_plan
  python3 -m $P brief --month 2026-11 [--slots 16] [--limit 40]   # JSON (--limit: open ideas listed): open ideas with pillar/stage, the month's calendar, hook themes, last review, targets
  python3 -m $P check <plan.json>                        # the drafted plan against the mix, pillars and rules; exit 1 on a failure
  python3 -m $P render <plan.json> [--out FILE.md]       # the plan as markdown for Sid (default: content-calendar/plans/YYYY-MM-plan.md)
  python3 -m $P record <plan.json> --sid-said "his exact words" [--only S1 S3]   # planned slots into the calendar; skips (and lists)
                                                      # slots already recorded, so re-running is safe
  python3 -m $P tree VID-... [--launch 2026-11-10] [--carousel-act five-parts=all] [--out FILE.json]   # content tree: a long video's acts as provisional slots
  python3 -m $P slate VID-... --ranks 1 3 5 --sid-said "his picks" [--title 1="..."] [--master PATH] [--firm] [--force]
  python3 -m $P --self-test

Content tree (at script lock): `tree` reads the ## acts of the video's script.md (or script-working-draft.md before lock)
and drafts, per act, one Short (every Short platform, one master), one X post and one LinkedIn post (TOFU), plus a
carousel per act (the built ones in publish/social/carousels when they exist, MOFU), an X Article and the long video
(MOFU). Every slot is `provisional: true`, with pillar (manifest strategy), stage, hook theme, ask and a `piece` key that
groups one piece's platform slots. Dates are launch-relative (`offset`); with --launch they are real dates. It writes
<project>/publish/content-tree.json and .md for Sid. `record` (his words) puts the slots in the calendar as provisional;
after the cut, `slate` writes Sid's picks into moments.json and publish/derivatives/shorts/slate.json (read by
social-derivatives build_short_slate.py), and with --firm firms the provisional Short slots in order (his words).

plan.json: {"month": "2026-11" (or "window": {"from": "2026-10-21", "to": "2026-11-17"} for 4 weeks across a month line), "status": "draft|approved", "slots": [{"id": "S1", "date": "2026-11-03", "platform":
"instagram", "format": "short", "idea": "<idea id or null>", "title": "...", "pillar": "2", "stage": "tofu",
"hook_theme": "result", "ask": "comment-question", "variants": false, "why": "one line", "piece": "<optional: groups one
piece's platform slots>", "video": "<optional VID>", "provisional": false, "points_to": "<ig-story/yt-community-post>",
"resource": "<BOFU only>"}]}. A content tree adds "kind": "tree". Formats are lib.content_types names; `record` passes
piece, idea, video, points_to, resource, why and the plan slot (PLAN:S<n>) to the calendar, so a stand-alone post made
from the slot (standalone_post.py new --slot) fills it. A carousel or quote card with a `video` is made by
social-derivatives (owner()); every other type by its OWNERS skill.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout

from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402
from tools.planning.calendar import content_types as ct  # noqa: E402

reexec_in_workspace_venv("yaml")                  # tree and slate read manifests


def _code_root() -> Path:
    return engine_root()


def _ws_root() -> Path:
    return resolve_layout().workspace_root


def calendar_dir() -> Path:
    override = globals().get("CAL")
    if override is not None:
        return Path(override)
    env = os.environ.get("CONTENT_CALENDAR_BANK")
    if env:
        return Path(env)
    return resolve_layout().calendar_dir


def _projects_dir() -> Path:
    override = globals().get("PROJECTS")
    if override is not None:
        return Path(override)
    return resolve_layout().projects_dir


def _hooks_path() -> Path:
    return resolve_layout().banks_dir / "hook-bank/catalog.json"


def _reviews_dir() -> Path:
    return resolve_layout().banks_dir / "performance-reviews"


def _profile_path() -> Path:
    return resolve_layout().brand_dir / "audience-profile.md"


def _targets_file() -> Path:
    override = globals().get("TARGETS_FILE")
    if override is not None:
        return Path(override)
    return calendar_dir() / "targets.json"


def _idea_script() -> Path:
    return _code_root() / "tools/research/ideas/idea_bank.py"


def _cal_script() -> Path:
    return _code_root() / "tools/planning/calendar/content_calendar.py"


def __getattr__(name: str):
    if name == "ROOT":
        return _code_root()
    if name == "WS":
        return _ws_root()
    if name == "IDEA_SCRIPT":
        return _idea_script()
    if name == "PROJECTS":
        return _projects_dir()
    if name == "CAL":
        return calendar_dir()
    if name == "HOOKS":
        return _hooks_path()
    if name == "REVIEWS":
        return _reviews_dir()
    if name == "PROFILE":
        return _profile_path()
    if name == "CAL_SCRIPT":
        return _cal_script()
    if name == "TARGETS_FILE":
        return _targets_file()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

PILLARS = ["1", "2", "3", "4"]
STAGES = ["tofu", "mofu", "bofu"]
THEMES = ["problem", "belief", "question", "result", "trend"]
TARGET = {"tofu": 0.60, "mofu": 0.30, "bofu": 0.10}
TOLERANCE = 0.10                                     # each stage within 10 points of its target share
ASKS = {"tofu": {"comment-question", "follow", "thesis"}, "mofu": {"long-video", "comment-question", "thesis"}, "bofu": {"comment-resource"}}
PLATFORMS = ["youtube", "youtube-shorts", "x", "linkedin", "instagram", "tiktok", "threads"]
# One slot type per kind of content Sid makes (Sid, 2026-10-20), each with the skill that makes it. Old plans used
# post / thread / clip; normalize_format() reads them as the nearest new type (history is never rewritten).
OWNERS = {
    "long-form": "write-video-script", "short": "write-short-script", "cutdown-short": "find-short-moments",
    "x-post": "write-social-posts", "x-long-post": "write-social-posts", "x-thread": "write-social-posts",
    "x-article": "write-social-posts", "linkedin-post": "write-social-posts", "carousel": "write-social-posts",
    "quote-card": "write-social-posts", "ig-story": "social-story", "yt-community-post": "social-story",
    "trial-reel": "write-short-script",
}
FORMATS = list(OWNERS)
DERIVED = {"carousel", "quote-card"}             # with a `video`, cut from that video: social-derivatives makes it
DAY_PLANNED = {"ig-story", "yt-community-post"}   # planned by day and what they point to; social-story builds them from what went out
DEFAULT_TARGETS = {"status": "proposed", "per_week": {
    "short": 4, "x-post": 5, "x-long-post": 2, "linkedin-post": 3, "carousel": 1, "quote-card": 1, "ig-story": 5,
    "yt-community-post": 1, "x-thread": 0.5, "x-article": 0.5, "long-form": 0.5, "cutdown-short": 0, "trial-reel": 0},
    "note": "Draft from the 2026-10-18 recommendation; Sid confirms or edits. x-thread, x-article and long-form 0.5 = one every two weeks; "
            "trial-reel only on Shorts Sid turns variants on for; cutdown-short follows each long video's content tree."}
OPEN = ("make", "shortlisted", "new", "later")


def normalize_format(s: dict) -> str | None:
    """The slot's type in lib.content_types names (old post / thread / clip read by platform); a post with
    `article: true` is an X Article."""
    if s.get("article") and str(s.get("format") or "").lower() in ct.POSTLIKE | {"x-post", "x-long-post"}:
        return "x-article"
    t = ct.normalize(s.get("format"), s.get("platform"))
    return t if t in OWNERS else None


def owner(s: dict) -> str | None:
    """The skill that makes a slot: OWNERS by type, except a carousel or quote card cut from a video (social-derivatives)."""
    t = normalize_format(s)
    return "social-derivatives" if t in DERIVED and s.get("video") else OWNERS.get(t)


def weekly_targets() -> dict:
    """Sid's per-type weekly targets (content-calendar/targets.json), or the proposed defaults until he sets them."""
    t = load_json(_targets_file())
    return t if t.get("per_week") else DEFAULT_TARGETS


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def idea_state() -> list[dict]:
    """Ideas folded from the idea bank's history (idea_bank.state()), so an idea added or classified a moment ago counts
    without rebuilding the catalog. IDEA_BANK_DIR points it at a fixture."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("idea_bank", _idea_script())
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.state()[1]


def profile_status() -> str | None:
    prof = _profile_path()
    if not prof.is_file():
        return None
    m = re.search(r"^status:\s*(\S+)", prof.read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else None


def targets(slots: int) -> dict:
    """Pieces per stage for a month of `slots` pieces. BOFU only counts when a real resource exists (audience profile)."""
    t = {s: round(slots * TARGET[s]) for s in STAGES}
    t["tofu"] += slots - sum(t.values())
    return t


def c_brief(a) -> int:
    ideas = idea_state()
    cal = load_json(calendar_dir() / "catalog.json").get("items") or []
    month = a.month
    prev = (datetime.date.fromisoformat(month + "-01") - datetime.timedelta(days=1)).strftime("%Y-%m")
    in_month = [r for r in cal if (r.get("date") or "")[:7] == month]
    last = {(r.get("video") or r["id"]) for r in cal if (r.get("date") or "")[:7] == prev}
    slots = a.slots or max(len(last), 8)
    hooks = load_json(_hooks_path()).get("hooks") or []
    themes = {}
    for th in THEMES:
        out = [h for h in hooks if h.get("theme") == th and h.get("kind") == "outside" and h.get("multiple") is not None]
        themes[th] = dict(outside=len(out), median_multiple=round(statistics.median(h["multiple"] for h in out), 2) if out else None,
                          ours=sum(1 for h in hooks if h.get("theme") == th and h.get("kind") == "ours"))
    rdir = _reviews_dir()
    reviews = sorted(rdir.glob("*-weekly-review.md")) if rdir.is_dir() else []
    open_ideas = [i for i in ideas if i.get("status") in OPEN]
    rank = {"make": 0, "shortlisted": 1, "new": 2, "later": 3}
    open_ideas.sort(key=lambda i: (rank[i["status"]], -(i.get("demand") or 0)))
    brief = dict(month=month, audience_profile=dict(path=rel(_profile_path()), status=profile_status()),
                 slots=slots, slots_basis="--slots" if a.slots else f"pieces dated {prev} ({len(last)}), at least 8",
                 targets=targets(slots), target_share=TARGET, weekly_targets=weekly_targets(), owners=OWNERS,
                 owner_exceptions={"carousel or quote-card with a video": "social-derivatives"},
                 ideas=[{k: i.get(k) for k in ("idea", "title", "angle", "formats", "status", "demand", "pillar", "stage", "lane", "short_lane", "sid_said")}
                        for i in open_ideas[: a.limit]],
                 ideas_unclassified=sum(1 for i in open_ideas if not i.get("stage")),
                 already_in_month=[{k: r.get(k) for k in ("id", "date", "platform", "format", "status", "title", "pillar", "stage")} for r in in_month],
                 hook_themes=themes, latest_weekly_review=rel(reviews[-1]) if reviews else None)
    print(json.dumps(brief, indent=1, ensure_ascii=False))
    return 0


def check(plan: dict, ideas: dict | None = None) -> tuple[list[str], list[str]]:
    fails, warns = [], []
    month = plan.get("month") or ""
    slots = plan.get("slots") or []
    win = plan.get("window") or {}                    # a 4-week plan across a month line: {"from": "YYYY-MM-DD", "to": "YYYY-MM-DD"}
    if win and not all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(win.get(k))) for k in ("from", "to")):
        fails.append("window needs from and to as YYYY-MM-DD")
        win = {}
    if not win and not re.fullmatch(r"\d{4}-\d{2}", month):
        fails.append("month must be YYYY-MM")
    if not slots:
        return fails + ["plan has no slots"], warns
    ids = [s.get("id") for s in slots]
    if len(ids) != len(set(ids)):
        fails.append("slot ids repeat")
    tree = plan.get("kind") == "tree"
    for s in slots:
        sid = s.get("id")
        if tree and not s.get("date"):
            pass                                      # a tree before launch is dated relative to it (offset)
        elif tree and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(s.get("date"))):
            fails.append(f"{sid}: date {s.get('date')} is not YYYY-MM-DD")
        elif not tree and win and not (win["from"] <= str(s.get("date") or "") <= win["to"]):
            fails.append(f"{sid}: date {s.get('date')} is outside {win['from']}..{win['to']}")
        elif not tree and not win and not str(s.get("date") or "").startswith(month):
            fails.append(f"{sid}: date {s.get('date')} is outside {month}")
        if s.get("platform") not in PLATFORMS:
            fails.append(f"{sid}: platform must be one of {PLATFORMS}")
        fmt = normalize_format(s)
        if fmt is None:
            fails.append(f"{sid}: format must be one of {FORMATS}")
        elif fmt != s.get("format"):
            warns.append(f"{sid}: old format {s.get('format')!r} read as {fmt!r}")
        if fmt in DAY_PLANNED and not str(s.get("points_to") or "").strip():
            fails.append(f"{sid}: a {fmt} slot is planned by day and says what it points to (points_to: that day's Short or post)")
        if str(s.get("pillar")) not in PILLARS:
            fails.append(f"{sid}: pillar must be 1-4")
        if s.get("stage") not in STAGES:
            fails.append(f"{sid}: stage must be tofu, mofu or bofu")
        if s.get("hook_theme") not in THEMES and fmt not in DAY_PLANNED:
            fails.append(f"{sid}: hook_theme must be one of {THEMES}")
        if s.get("stage") in ASKS and s.get("ask") not in ASKS[s["stage"]]:
            warns.append(f"{sid}: a {s['stage']} piece usually asks {sorted(ASKS[s['stage']])}, not {s.get('ask')}")
        if s.get("stage") == "bofu" and not s.get("resource"):
            fails.append(f"{sid}: bofu needs a real resource or offer (resource), else plan it as mofu")
        if not str(s.get("why") or "").strip():
            warns.append(f"{sid}: no one-line why")
        if ideas is not None and s.get("idea") and s["idea"] not in ideas:
            fails.append(f"{sid}: idea {s['idea']} is not in the idea bank")
        if "—" in json.dumps(s, ensure_ascii=False):
            fails.append(f"{sid}: em dash in plan copy (house rule)")
    pieces = {}
    for s in slots:                                   # one piece posted to several platforms counts once
        if normalize_format(s) in DAY_PLANNED:        # Stories and Posts-tab posts point at other pieces; not pieces of the mix
            continue
        pieces.setdefault(piece_key(s), s.get("stage"))
    n = len(pieces)
    share = {st: sum(v == st for v in pieces.values()) / max(n, 1) for st in STAGES}
    target = dict(TARGET)
    if share["bofu"] == 0:                            # no resource or offer yet: its share is planned as MOFU (SKILL.md step 3)
        target["mofu"] += target.pop("bofu")
    for st in target:
        if abs(share[st] - target[st]) > TOLERANCE:
            warns.append(f"mix: {st} is {round(100 * share[st])}% against a {round(100 * target[st])}% target")
    used = {str(s.get("pillar")) for s in slots}
    for p in PILLARS if not tree else []:             # one video's tree has its video's pillar
        if p not in used:
            warns.append(f"pillar {p} has no piece this month")
    weeks = Counter(wk_topic for wk_topic, _ in {((datetime.date.fromisoformat(s["date"]).isocalendar()[1], s.get("idea") or s.get("title")),
                                                    s.get("piece") or s.get("idea") or s["id"])   # one Short on 5 platforms is one Short
                                                   for s in slots if ct.FAMILY.get(normalize_format(s)) == "short"   # short, cutdown-short, trial-reel
                                                   and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(s.get("date")))})
    for (wk, topic), c in weeks.items():
        if c > 2:
            fails.append(f"week {wk}: {c} Shorts on {topic!r}; no third Short on one topic inside a week "
                         "(write-short-script/references/short-form-rules.md rule 29)")
    if not tree:
        warns += type_target_warnings(slots)
    themes = Counter(s.get("hook_theme") for s in slots if s.get("hook_theme"))
    if themes and themes.most_common(1)[0][1] > 0.6 * len(slots):
        warns.append(f"hook themes: {themes.most_common(1)[0][0]} is over 60% of slots; vary them")
    return fails, warns


def type_counts_by_week(slots: list[dict]) -> dict:
    """{iso week: {type: pieces}}; one piece on several platforms counts once (a Short on 5 platforms is one Short)."""
    seen, out = set(), {}
    for s in slots:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(s.get("date"))):
            continue
        fmt = normalize_format(s) or s.get("format")
        wk = "%d-W%02d" % datetime.date.fromisoformat(s["date"]).isocalendar()[:2]
        key = (wk, fmt, piece_key(s) if fmt not in DAY_PLANNED else s["id"])
        if key in seen:
            continue
        seen.add(key)
        out.setdefault(wk, Counter())[fmt] += 1
    return out


def type_target_warnings(slots: list[dict]) -> list[str]:
    tg = weekly_targets()["per_week"]
    weeks = type_counts_by_week(slots)
    if not weeks:
        return []
    n = len(weeks)
    have = Counter()
    for c in weeks.values():
        have.update(c)
    warns = []
    for fmt, per in tg.items():
        want = per * n
        if abs(have.get(fmt, 0) - want) >= max(1, 0.34 * want):
            warns.append(f"targets: {have.get(fmt, 0)} {fmt} across {n} week(s) against {want:g} ({per:g} a week"
                         + (", proposed targets" if weekly_targets().get("status") != "set" else "") + ")")
    return warns


def piece_key(s: dict) -> str:
    return s.get("piece") or s.get("idea") or s["id"]


def c_check(a) -> int:
    plan = load_json(Path(a.plan))
    ideas = {i["idea"] for i in idea_state()} or None
    fails, warns = check(plan, ideas)
    print(json.dumps(dict(passed=not fails, failures=fails, warnings=warns), indent=1, ensure_ascii=False))
    return 0 if not fails else 1


def c_render(a) -> int:
    plan = load_json(Path(a.plan))
    win = plan.get("window") or {}
    month = plan.get("month") or f"{win.get('from')} to {win.get('to')}"
    fails, warns = check(plan)
    if plan.get("kind") == "tree":
        return render_tree(plan, Path(a.out) if a.out else None, fails, warns)
    out = Path(a.out) if a.out else calendar_dir() / "plans" / (f"{win['from']}--{win['to']}-plan.md" if win and not plan.get("month") else f"{month}-plan.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    slots = sorted(plan["slots"], key=lambda s: (s["date"], s["platform"]))
    pieces = {}
    for s in slots:
        if normalize_format(s) not in DAY_PLANNED:     # Stories and Posts-tab posts are listed, not counted in the mix (as check)
            pieces.setdefault(piece_key(s), s.get("stage"))
    mix = Counter(pieces.values())
    tgt = dict(TARGET)
    if not mix.get("bofu"):
        tgt["mofu"] += tgt.pop("bofu"); tgt["bofu"] = 0
    L = ["---", "type: content-plan", f"month: {month}", f"status: {plan.get('status', 'draft')}",
         f"description: Monthly content plan for {month}, drafted by plan-content-month. Slots enter the calendar only after Sid approves them.", "---", "",
         f"# Content plan, {month}", "",
         f"{len(pieces)} pieces in {len(slots)} slots. Mix: " + ", ".join(f"{st.upper()} {mix.get(st, 0)}" for st in STAGES)
         + f" (target {', '.join(f'{st.upper()} {round(100 * tgt[st])}%' for st in STAGES)}"
         + ("; BOFU planned as MOFU until a resource exists" if not mix.get("bofu") else "") + ")."
         + (f" Plus {len(slots) - sum(1 for s in slots if normalize_format(s) not in DAY_PLANNED)} Story and Posts-tab slots planned by day." if any(normalize_format(s) in DAY_PLANNED for s in slots) else ""), ""]
    if plan.get("summary"):
        L += [plan["summary"], ""]
    L += ["| Slot | Date | Platform | Format | Made by | Piece | Pillar | Stage | Hook theme | Ask | Why |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in slots:
        L.append(f"| {s['id']} | {s['date']} | {s['platform']} | {s['format']} | {owner(s) or ''} | {s.get('title') or s.get('idea') or ''} | {s.get('pillar')} | "
                 f"{s.get('stage')} | {s.get('hook_theme')} | {s.get('ask') or ''}{' + variants' if s.get('variants') else ''} | {s.get('why') or ''} |")
    if plan.get("sunday_rule"):
        L += ["", "## Sunday rebalance", "", plan["sunday_rule"]]
    if fails or warns:
        L += ["", "## Checks", ""] + [f"- FAIL {f}" for f in fails] + [f"- warn {w}" for w in warns]
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(json.dumps(dict(out=rel(out), failures=len(fails), warnings=len(warns))))
    return 0


def c_record(a) -> int:
    if not (a.sid_said or "").strip():
        sys.exit("recording planned slots needs Sid's exact words (--sid-said)")
    plan = load_json(Path(a.plan))
    fails, _ = check(plan)
    if fails:
        sys.exit("the plan fails its checks; fix them first: " + "; ".join(fails[:5]))
    chosen = [s for s in plan["slots"] if not a.only or s["id"] in a.only or s.get("piece") in a.only]
    undated = [s["id"] for s in chosen if not s.get("date")]
    if undated:
        sys.exit(f"{len(undated)} slot(s) have no date (a tree before launch); rebuild it with tree --launch YYYY-MM-DD first")
    cal, done, skipped = calendar(), 0, []
    plan_ref = rel(Path(a.plan).resolve())
    for s in chosen:
        fmt = normalize_format(s) or s["format"]
        title = s.get("title") or s.get("idea") or s["id"]
        have = cal.planned_match(cal.state(), s["date"], s["platform"], fmt, title)
        if have:                                      # recorded on an earlier run: re-running record is safe
            skipped.append(f"{s['id']} ({have})")
            continue
        cmd = ["plan", "--date", s["date"], "--platform", s["platform"], "--format", fmt,
               "--title", title, "--sid-said", a.sid_said, "--pillar", str(s["pillar"]), "--stage", s["stage"],
               "--plan-slot", f"{plan_ref}:{s['id']}"]
        for k in ("video", "hook_theme", "ask", "piece", "idea", "points_to", "resource", "why"):
            if s.get(k):
                cmd += ["--" + k.replace("_", "-"), str(s[k])]
        if s.get("provisional"):
            cmd.append("--provisional")
        run_calendar(cmd)
        done += 1
    if skipped:
        print(f"already recorded, skipped {len(skipped)}: " + ", ".join(skipped))
    print(f"recorded {done} planned slot(s); run content_calendar.py catalog")
    return 0


def run_calendar(args: list[str]) -> None:
    # The checkout must be importable without changing the caller's cwd.
    code_root = _code_root()
    env = os.environ.copy()
    previous = env.get("PYTHONPATH")
    env["PYTHONPATH"] = os.pathsep.join([str(code_root), previous] if previous else [str(code_root)])
    subprocess.run([sys.executable, "-m", "tools.planning.calendar.content_calendar", *args], check=True, env=env)


def calendar():
    """content_calendar.py as a module (read-only use here: state, planned_match). CONTENT_CALENDAR_BANK moves both."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("content_calendar", _cal_script())
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------- content tree
SKIP_ACTS = re.compile(r"credit|mention|source|note|outro|end screen|appendix", re.I)
SHORT_PLATFORMS = ["youtube-shorts", "instagram", "tiktok", "x", "linkedin"]   # one master with music to every platform
CAROUSEL_PLATFORMS = ["instagram", "linkedin"]   # treg posts carousels only here (as write-social-posts); X and TikTok copies go by hand or Muse
TOFU_THEMES = ["result", "trend", "belief"]           # hook-principles.md stage fit
MOFU_THEMES = ["problem", "belief", "result"]
STOP = {"the", "a", "an", "and", "of", "to", "in", "on", "for", "its", "it", "is", "agent", "agents", "ai", "gets", "got", "own"}


def rel(p: Path) -> str:
    base = _ws_root() if resolve_layout().mode == "split" else _code_root()
    return str(p.relative_to(base)) if p.is_relative_to(base) else str(p)


def project_dir(vid: str) -> Path:
    d = _projects_dir() / vid
    if not (d / "content-manifest.yaml").is_file():
        sys.exit(f"no project {vid} (looked for {rel(d)}/content-manifest.yaml)")
    return d


def manifest(d: Path) -> dict:
    try:
        import yaml
    except ImportError:                               # the workspace .venv has PyYAML; the strategy block is simple enough to read without it
        txt = (d / "content-manifest.yaml").read_text(encoding="utf-8")
        m = re.search(r"^strategy:\n((?:[ \t]+.*\n?)*)", txt, re.M)
        body = m.group(1) if m else ""
        get = lambda k: (re.search(rf"^\s+{k}:\s*\"?([^\"\n#]*)", body, re.M) or [None, None])[1]  # noqa: E731
        wt = re.search(r'^working_title:\s*"?([^"\n]+)', txt, re.M)
        return {"working_title": wt.group(1).strip() if wt else None,
                "strategy": {"pillar": (get("pillar") or "").strip() or None, "stage": (get("stage") or "").strip() or None},
                "script": {"locked": bool(re.search(r"^  locked: true", txt, re.M))}}
    return yaml.safe_load((d / "content-manifest.yaml").read_text(encoding="utf-8")) or {}


def acts(text: str) -> list[dict]:
    """## sections of a script: {n, title, body, first_line}; credits and notes sections are not acts."""
    out = []
    parts = re.split(r"^## +(.+)$", text, flags=re.M)
    for head, body in zip(parts[1::2], parts[2::2]):
        if SKIP_ACTS.search(head):
            continue
        title = re.sub(r"^(act|chapter|part)\s*\d+\s*[:.\-]\s*", "", head.strip(), flags=re.I)
        paras = [p.strip() for p in body.strip().split("\n\n") if p.strip() and not p.strip().startswith(("[", "<!--", ">", "|"))]
        first = re.split(r"(?<=[.?!])\s", paras[0])[0] if paras else ""
        out.append(dict(n=len(out) + 1, title=title, body=body, first_line=first))
    return out


def carousel_act(slug: str, acts_: list[dict]) -> int | None:
    """The act whose heading and words share the most of the carousel's name, or None (the whole video) on a tie or no match."""
    words = [w for w in slug.split("-") if w not in STOP]
    score = []
    for a in acts_:
        text = (a["title"] + " " + a["body"]).lower()
        head = a["title"].lower()
        score.append(sum(3 * (w in head) + min(text.count(w), 5) for w in words))
    best = max(score, default=0)
    return None if best < 2 or score.count(best) > 1 else score.index(best) + 1


def build_tree(vid: str, launch: str | None = None, carousel_acts: dict | None = None) -> dict:
    d = project_dir(vid)
    man = manifest(d)
    locked = (d / "script.md").is_file() and (man.get("script") or {}).get("locked")
    src = d / "script.md" if locked else d / "script-working-draft.md"
    if not src.is_file():
        src = d / "script.md"
    if not src.is_file():
        sys.exit(f"{vid}: no script.md or script-working-draft.md to read acts from")
    acts_ = acts(src.read_text(encoding="utf-8"))
    if not acts_:
        sys.exit(f"{rel(src)}: no ## acts found")
    strat = man.get("strategy") or {}
    pillar = str(strat.get("pillar") or "")
    if pillar not in PILLARS:
        sys.exit(f"{vid}: set strategy.pillar in the manifest first (audience-profile.md pillars 1-4)")
    title = man.get("working_title") or vid
    base = datetime.date.fromisoformat(launch) if launch else None
    slots, n = [], 0

    def add(piece, platforms, fmt, ttl, stage, theme, ask, offset, why, act=None, extra=None):
        nonlocal n
        for plat in platforms:
            n += 1
            slots.append(dict(id=f"T{n}", piece=piece, act=act, video=vid, platform=plat, format=fmt, title=ttl, pillar=pillar, stage=stage,
                              hook_theme=theme, ask=ask, offset=offset, date=(base + datetime.timedelta(days=offset)).isoformat() if base else None,
                              provisional=True, why=why, **(extra or {})))

    add("long-video", ["youtube"], "long-form", title, "mofu", "problem", "comment-question", 0, "the long video itself; every piece below points to it")
    add("x-article", ["x"], "x-article", f"{title} (X Article)", "mofu", "belief", "long-video", 0,
        "the whole argument in writing on launch day for X Premium readers; links the long video", extra=dict(article=True))
    # Shorts two a week (house rule), posts between them, carousels after the Shorts of their act
    for k, a in enumerate(acts_):
        day = 1 + (k // 2) * 7 + (k % 2) * 3          # L+1, L+4, L+8, L+11, ...
        add(f"short-act{a['n']}", SHORT_PLATFORMS, "short", a["title"], "tofu", TOFU_THEMES[k % 3], "thesis", day,
            f"act {a['n']} as a stand-alone Short; firmed or replaced by a real moment after the cut (find-short-moments)", act=a["n"],
            extra=dict(hook_seed=a["first_line"]))
        add(f"x-post-act{a['n']}", ["x"], "x-post", f"{a['title']} (X post)", "tofu", TOFU_THEMES[(k + 1) % 3], "comment-question", day + 1,
            f"act {a['n']}'s one idea as a text post", act=a["n"], extra=dict(hook_seed=a["first_line"]))
        add(f"linkedin-act{a['n']}", ["linkedin"], "linkedin-post", f"{a['title']} (LinkedIn)", "tofu", TOFU_THEMES[(k + 2) % 3], "comment-question", day + 2,
            f"act {a['n']} for the LinkedIn reader (PMs, builders, small businesses)", act=a["n"], extra=dict(hook_seed=a["first_line"]))
    built = sorted(p.name for p in (d / "publish/social/carousels").iterdir() if p.is_dir() and not p.name.startswith(("_", "."))) \
        if (d / "publish/social/carousels").is_dir() else []
    over = {k: (None if v in ("all", "0", "") else int(v)) for k, v in (carousel_acts or {}).items()}
    carousels = [(slug, over[slug] if slug in over else carousel_act(slug, acts_)) for slug in built] or [(re.sub(r"[^a-z0-9]+", "-", a["title"].lower()).strip("-"), a["n"]) for a in acts_]
    whole, used = 0, set()
    for slug, act in carousels:
        if act:
            k = act - 1
            day = 1 + (k // 2) * 7 + (k % 2) * 3 + 1
        else:
            day = 2 + 5 * whole                       # whole-video carousels: launch week, then about a week apart
            whole += 1
        while day in used:                            # carousels on one act spread out (same-topic pieces apart)
            day += 3
        used.add(day)
        add(f"carousel-{slug}", CAROUSEL_PLATFORMS, "carousel", slug.replace("-", " ").capitalize() + " (carousel)", "mofu", MOFU_THEMES[len(slots) % 3],
            "long-video", day, ("built" if slug in built else "to build") + (f"; act {act}" if act else "; the whole video"), act=act,
            extra=dict(built=slug in built))
    pkg = d / "publish/social/social-package.md"
    drafted = [[c.strip() for c in row.strip().strip("|").split("|")][:2] for row in (pkg.read_text(encoding="utf-8").splitlines() if pkg.is_file() else [])
               if row.startswith("| ") and not row.startswith(("| Piece", "|---"))]
    summary = (f"Pillar {pillar} for every piece, from the manifest's strategy block" + (f": {strat['reason']}" if strat.get("reason") else ".")
               + " Shorts and per-act posts carry the reach (TOFU); carousels, the X Article and the long video build trust (MOFU).")
    return dict(kind="tree", video=vid, summary=summary, drafted=[dict(piece=a, platform=b) for a, b in drafted if a], month=(base or datetime.date.today()).strftime("%Y-%m"), launch=launch, status="draft",
                source=str(rel(src)), script_locked=bool(locked), acts=[dict(n=a["n"], title=a["title"]) for a in acts_], slots=slots)


def render_tree(tree: dict, out: Path | None, fails: list[str], warns: list[str]) -> int:
    vid = tree["video"]
    out = out or _projects_dir() / vid / "publish/content-tree.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    pieces: dict = {}
    for s in tree["slots"]:
        pieces.setdefault(s["piece"], []).append(s)
    mix = Counter(v[0]["stage"] for v in pieces.values())
    when = (lambda s: s["date"]) if tree.get("launch") else (lambda s: f"L+{s['offset']}")
    L = ["---", "type: content-tree", f"video: {vid}", f"status: {tree.get('status', 'draft')}",
         f"description: Provisional content tree for {vid}, drafted by plan-content-month tree from {tree['source']}. "
         "Nothing here is in the calendar until Sid approves it; the Shorts are firmed or replaced by real moments after the cut.", "---", "",
         f"# Content tree, {vid}", "",
         f"{len(pieces)} pieces in {len(tree['slots'])} platform slots, all provisional. Mix: "
         + ", ".join(f"{st.upper()} {mix.get(st, 0)}" for st in STAGES) + ". "
         + (f"Launch {tree['launch']}." if tree.get("launch") else "Dates are days after launch (L+n); the launch date is set when the script locks."),
         "", f"Acts read from `{tree['source']}`" + ("" if tree.get("script_locked") else " (working draft: the script is not locked)") + ".", ""]
    if tree.get("summary"):
        L += [tree["summary"], ""]
    L += ["| When | Piece | Act | Format | Platforms | Pillar | Stage | Hook theme | Ask | Why |", "|---|---|---|---|---|---|---|---|---|---|"]
    for key, ss in sorted(pieces.items(), key=lambda kv: (kv[1][0]["offset"], kv[0])):
        s = ss[0]
        L.append(f"| {when(s)} | {s['title']} | {s.get('act') or 'all'} | {s['format']}{' (Article)' if s.get('article') else ''} | "
                 f"{', '.join(x['platform'] for x in ss)} | {s['pillar']} | {s['stage']} | {s['hook_theme']} | {s['ask']} | {s['why']} |")
    if tree.get("drafted"):
        L += ["", "## Already drafted (social-package.md)", "",
              "Written before the script locked. They fill the matching slots above; each becomes a `packaging.social` draft entry only after "
              "the script locks and each line is re-checked against it.", ""]
        L += [f"- {x['piece']} ({x['platform']})" for x in tree["drafted"]]
    seeds = [(s["act"], s["hook_seed"]) for s in tree["slots"] if s.get("hook_seed") and s["piece"].startswith("short-")]
    if seeds:
        L += ["", "## Hook seeds per act", "", "The act's own first line, a starting point only (write-short-script writes the three themed hooks).", ""]
        L += [f"- Act {a}: {h}" for a, h in dict.fromkeys(seeds)]
    if fails or warns:
        L += ["", "## Checks", ""] + [f"- FAIL {f}" for f in fails] + [f"- warn {w}" for w in warns]
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(json.dumps(dict(out=rel(out), pieces=len(pieces), slots=len(tree["slots"]),
                          failures=len(fails), warnings=len(warns))))
    return 0


def c_tree(a) -> int:
    tree = build_tree(a.video, a.launch, dict(x.split("=", 1) for x in a.carousel_act or []))
    out = Path(a.out) if a.out else _projects_dir() / a.video / "publish/content-tree.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(tree, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    fails, warns = check(tree)
    render_tree(tree, out.with_suffix(".md"), fails, warns)
    return 0 if not fails else 1


# ---------- slate from Sid's picks
def short_slug(n: int, title: str) -> str:
    words = [w for w in re.sub(r"[^a-z0-9 ]+", "", title.lower()).split() if w not in STOP][:3]
    return f"s{n:02d}-" + ("-".join(words) or "short")


def build_slate(d: Path, moments: dict, ranks: list[int], titles: dict, master: str | None, long_video: str | None) -> dict:
    by_rank = {m.get("rank", i + 1): m for i, m in enumerate(moments.get("ranked") or [])}
    missing = [r for r in ranks if r not in by_rank]
    if missing:
        sys.exit(f"moments.json has no rank(s) {missing}")
    inputs = moments.get("inputs") or {}
    if not master:
        found = sorted((d / "exports/master").glob("*publish-master--16x9*.mp4")) if (d / "exports/master").is_dir() else []
        master = str(found[-1].relative_to(d)) if found else None
    if not master:
        sys.exit("no exports/master/*publish-master--16x9*.mp4; pass --master (the final master the spans are on)")
    shorts = []
    for n, r in enumerate(ranks, 1):
        m = by_rank[r]
        title = titles.get(r) or " ".join(m["hook_line"].split()[:8]).rstrip(",.")
        shorts.append(dict(slug=short_slug(n, title), title=title, cut=[m["start"], m["end"]], lane=m.get("lane", "demo"), loop=False,
                           card=title, pages=list((m.get("why") or {}).get("visuals") or []), holds=[], hooks=[m["hook_line"]],
                           cta=m.get("last_line") or "", moment_rank=r))
    slate = dict(_note=f"Built by plan-content-month slate from Sid's picks in moments.json (ranks {ranks}). Hooks hold the moment's "
                       "opening line only; write-short-script adds the other two.",
                 project_id=d.name, master=master, captions_srt=inputs.get("words"), graphics_plan=inputs.get("visuals"),
                 pages_9x16="edit/graphics-9x16", style="publish/social/build/style.json", long_video=long_video or "<video link>",
                 face_x=0.5, face_zoom=1.0, hook_cards=False, shorts=shorts)
    slate["_missing"] = [k for k in ("captions_srt", "graphics_plan") if not slate[k]] + [k for k in ("pages_9x16", "style") if not (d / slate[k]).exists()]
    return slate


def c_slate(a) -> int:
    if not (a.sid_said or "").strip():
        sys.exit("Sid's picks need his exact words (--sid-said)")
    d = project_dir(a.video)
    mpath = d / "publish/derivatives/moments.json"
    moments = load_json(mpath)
    if not moments:
        sys.exit(f"no {rel(mpath)}; run find-short-moments first")
    ranks = a.ranks or [p["rank"] for p in (moments.get("picks") or {}).get("ranks", [])]
    if not ranks:
        sys.exit("no picks: pass --ranks with Sid's picks")
    out = d / "publish/derivatives/shorts/slate.json"
    if out.exists() and not a.force:
        sys.exit(f"{rel(out)} exists (it may be hand-made); pass --force to replace it")
    titles = {int(k): v for k, v in (t.split("=", 1) for t in a.title or [])}
    man = manifest(d)
    pub = man.get("publish") or {}
    slate = build_slate(d, moments, ranks, titles, a.master, pub.get("url") or pub.get("published_url") or pub.get("youtube_url"))
    moments["picks"] = dict(at=datetime.datetime.now().isoformat(timespec="seconds"), sid_said=a.sid_said,
                            ranks=[dict(rank=s["moment_rank"], slug=s["slug"], title=s["title"]) for s in slate["shorts"]])
    mpath.write_text(json.dumps(moments, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(slate, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(dict(slate=rel(out), shorts=len(slate["shorts"]), missing=slate["_missing"])))
    if a.firm:
        firm_tree(a.video, slate["shorts"], a.sid_said)
    return 0


def firm_tree(vid: str, shorts: list[dict], sid_said: str) -> None:
    """Pair Sid's picked Shorts with the video's provisional Short slots in date order (one piece = its platform slots) and
    firm them with his words; provisional Shorts left over are listed for him to keep or drop (`content_calendar.py firm --drop`)."""
    slots = provisional_shorts(calendar().state(), vid)
    for s, group in zip(shorts, slots):
        for r in group:
            run_calendar(["firm", r["id"], "--sid-said", sid_said, "--title", s["title"],
                          "--moment", s["slug"]])
    for group in slots[len(shorts):]:
        print("left provisional (ask Sid to keep or drop): " + ", ".join(r["id"] for r in group))


def provisional_shorts(st: dict, vid: str) -> list[list[dict]]:
    """The video's provisional slots in the Short family (short, cutdown-short, trial-reel), from the calendar's own
    state (not the catalog, which may be stale), grouped by piece (or date) in date order."""
    prov = [it for iid, it in st["items"].items() if iid.startswith("slot-") and it.get("video") == vid and it.get("provisional")
            and ct.family(it.get("format"), it.get("platform")) == "short"]
    groups: dict = {}
    for r in sorted(prov, key=lambda r: (r.get("date") or "", r["id"])):
        groups.setdefault(r.get("piece") or r.get("date"), []).append(r)
    return list(groups.values())


def self_test() -> int:
    good = {"month": "2026-11", "slots": []}
    days = ["2026-11-02", "2026-11-04", "2026-11-06", "2026-11-09", "2026-11-11", "2026-11-13", "2026-11-16", "2026-11-18", "2026-11-20", "2026-11-23"]
    plan_stages = ["tofu"] * 6 + ["mofu"] * 3 + ["bofu"]
    for n, (d, st) in enumerate(zip(days, plan_stages), 1):
        good["slots"].append(dict(id=f"S{n}", date=d, platform="instagram", format="short", title=f"piece {n}", pillar=str((n - 1) % 4 + 1),
                                  stage=st, hook_theme=THEMES[n % 5], ask=sorted(ASKS[st])[0], why="test",
                                  resource="workspace/x.pdf" if st == "bofu" else None))
    f_good, w_good = check(good)
    bad = json.loads(json.dumps(good))
    bad["slots"][0].update(date="2026-12-01", stage="awareness")
    bad["slots"][9]["resource"] = None
    for s in bad["slots"][1:4]:
        s.update(title="same topic", date="2026-11-03")
    f_bad, _ = check(bad)
    skew = json.loads(json.dumps(good))
    for s in skew["slots"]:
        s.update(stage="tofu", ask="follow", resource=None)
    _, w_skew = check(skew)
    checks = {
        "good_plan_passes": not f_good,
        "outside_month_fails": any("outside 2026-11" in f for f in f_bad),
        "window_spans_months": not [f for f in check({"window": {"from": "2026-10-21", "to": "2026-11-17"}, "slots": [dict(s, date=d) for s, d in
                                    zip(good["slots"][:2], ["2026-10-28", "2026-11-12"])]})[0] if "outside" in f or "month" in f],
        "bad_stage_fails": any("stage must be" in f for f in f_bad),
        "bofu_needs_resource": any("bofu needs a real resource" in f for f in f_bad),
        "third_short_same_topic_fails": any("no third Short" in f for f in f_bad),
        "skewed_mix_warns": any(w.startswith("mix: tofu") for w in w_skew),
        "targets_sum": sum(targets(16).values()) == 16 and targets(10) == {"tofu": 6, "mofu": 3, "bofu": 1},
        "legacy_post_reads_by_platform": normalize_format({"format": "post", "platform": "linkedin"}) == "linkedin-post"
                                         and normalize_format({"format": "thread"}) == "x-thread"
                                         and normalize_format({"format": "post", "platform": "x", "article": True}) == "x-article",
        "third_short_counts_short_family": any("no third Short" in f for f in check({"month": "2026-11", "slots": [
            dict(id=f"S{n}", date="2026-11-03", platform="tiktok", format=fm, title="one topic", pillar="1", stage="tofu", hook_theme="result",
                 ask="follow", why="x") for n, fm in enumerate(["short", "cutdown-short", "trial-reel"], 1)]})[0]),
        "derived_carousel_owner": owner({"format": "carousel", "video": "VID-x"}) == "social-derivatives" and owner({"format": "carousel"}) == "write-social-posts",
        "provisional_shorts_by_family": [[r["id"] for r in g] for g in provisional_shorts({"items": {
            "slot-1": dict(id="slot-1", video="V", provisional=True, format="cutdown-short", platform="tiktok", date="2099-01-02", piece="short-act1"),
            "slot-2": dict(id="slot-2", video="V", provisional=True, format="short", platform="instagram", date="2099-01-02", piece="short-act1"),
            "slot-3": dict(id="slot-3", video="V", provisional=True, format="x-post", platform="x", date="2099-01-02"),
            "slot-4": dict(id="slot-4", video="V", provisional=False, format="short", platform="x", date="2099-01-01")}}, "V")] == [["slot-1", "slot-2"]],
        "story_needs_points_to": any("points_to" in f for f in check({"month": "2026-11", "slots": [dict(id="S1", date="2026-11-02",
                                     platform="instagram", format="ig-story", pillar="2", stage="tofu", ask="follow", why="x")]})[0]),
        "story_needs_no_hook_theme": not [f for f in check({"month": "2026-11", "slots": [dict(id="S1", date="2026-11-02", platform="instagram",
                                          format="ig-story", pillar="2", stage="tofu", ask="follow", why="x", points_to="S2 Short")]})[0] if "hook_theme" in f],
        "type_targets_counted": type_counts_by_week([dict(id="a", date="2026-11-02", format="short", piece="p1", platform="instagram"),
                                                     dict(id="b", date="2026-11-02", format="short", piece="p1", platform="tiktok")]) == {"2026-W45": Counter({"short": 1})},
    }
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "plan.json"
        p.write_text(json.dumps(good), encoding="utf-8")
        out = Path(tmp) / "plan.md"
        c_render(argparse.Namespace(plan=str(p), out=str(out)))
        checks["render_writes_table"] = out.is_file() and "| S1 |" in out.read_text(encoding="utf-8")
        # content tree from a fixture project: acts become provisional slots grouped by piece
        global PROJECTS
        had_projects = "PROJECTS" in globals()
        saved = globals().get("PROJECTS")
        PROJECTS = Path(tmp) / "projects"
        proj = PROJECTS / "VID-2099-01-fixture"
        (proj / "publish/social/carousels/claude-code-bash-tool").mkdir(parents=True)
        (proj / "content-manifest.yaml").write_text('working_title: "Fixture"\nstrategy:\n  pillar: "4"\n  stage: mofu\nscript:\n  locked: false\n', encoding="utf-8")
        (proj / "script-working-draft.md").write_text("# Fixture\n\n## Act 1: You ask\n\nIs it a copy? Yes.\n\n## Act 2: Claude Code and the bash tool\n\n"
                                                     "Claude Code got a bash tool. Then more.\n\n## End credits\n\nThanks.\n", encoding="utf-8")
        try:
            tree = build_tree("VID-2099-01-fixture")
            dated = build_tree("VID-2099-01-fixture", "2099-01-05")
        finally:
            if had_projects:
                PROJECTS = saved
            else:
                globals().pop("PROJECTS", None)
        pieces_ = {s["piece"] for s in tree["slots"]}
        f_tree, _ = check(tree)
        checks["tree_acts_skip_credits"] = [x["title"] for x in tree["acts"]] == ["You ask", "Claude Code and the bash tool"]
        checks["tree_pieces"] = {"long-video", "x-article", "short-act1", "short-act2", "x-post-act1", "linkedin-act2",
                                 "carousel-claude-code-bash-tool"} <= pieces_ and len(pieces_) == 9
        checks["tree_all_provisional"] = all(s["provisional"] and s["pillar"] == "4" for s in tree["slots"])
        checks["tree_carousel_to_act"] = next(s for s in tree["slots"] if s["piece"] == "carousel-claude-code-bash-tool")["act"] == 2
        checks["tree_short_every_platform"] = sorted(s["platform"] for s in tree["slots"] if s["piece"] == "short-act1") == sorted(SHORT_PLATFORMS)
        checks["tree_checks_pass"] = not f_tree and not check(dated)[0]
        checks["tree_dates_from_launch"] = next(s for s in dated["slots"] if s["piece"] == "short-act2")["date"] == "2099-01-09"
        tree_md = Path(tmp) / "tree.md"
        render_tree(tree, tree_md, [], [])
        checks["tree_renders_by_piece"] = tree_md.read_text(encoding="utf-8").count("| L+") == len(pieces_)
        # check reads the idea history, not the catalog: an idea added a moment ago (no catalog rebuilt) is known
        bank = Path(tmp) / "ideas"
        bank.mkdir()
        (bank / "history.jsonl").write_text(json.dumps(dict(at="2099-01-01T00:00:00", event="idea", idea="fresh-idea", title="Fresh", source="sid")) + "\n", encoding="utf-8")
        old = os.environ.get("IDEA_BANK_DIR")
        os.environ["IDEA_BANK_DIR"] = str(bank)
        try:
            known = {i["idea"] for i in idea_state()}
        finally:
            os.environ.pop("IDEA_BANK_DIR") if old is None else os.environ.__setitem__("IDEA_BANK_DIR", old)
        fresh = json.loads(json.dumps(good))
        fresh["slots"][0]["idea"] = "fresh-idea"
        checks["check_reads_idea_history"] = known == {"fresh-idea"} and not any("not in the idea bank" in f for f in check(fresh, known)[0]) \
            and any("not in the idea bank" in f for f in check(fresh, {"other"})[0])
        # record twice into a temp calendar: the second run skips what the first recorded
        rp = Path(tmp) / "rec.json"
        rp.write_text(json.dumps(dict(good, slots=good["slots"][:2])), encoding="utf-8")
        old_cal = os.environ.get("CONTENT_CALENDAR_BANK")
        os.environ["CONTENT_CALENDAR_BANK"] = str(Path(tmp) / "cal")
        try:
            import contextlib, io
            with contextlib.redirect_stdout(io.StringIO()) as o1:
                c_record(argparse.Namespace(plan=str(rp), sid_said="test", only=None))
            with contextlib.redirect_stdout(io.StringIO()) as o2:
                c_record(argparse.Namespace(plan=str(rp), sid_said="test", only=None))
            hist = (Path(tmp) / "cal/history.jsonl").read_text(encoding="utf-8").splitlines()
            checks["record_rerun_safe"] = len(hist) == 2 and "skipped 2" in o2.getvalue() and "recorded 0" in o2.getvalue() \
                and json.loads(hist[0])["fields"].get("plan_slot", "").endswith(":S1")
        finally:
            os.environ.pop("CONTENT_CALENDAR_BANK") if old_cal is None else os.environ.__setitem__("CONTENT_CALENDAR_BANK", old_cal)
        # slate from Sid's picks
        mom = {"inputs": {"words": "publish/captions/x.srt", "visuals": "edit/plan.json"},
               "ranked": [dict(rank=1, start=10.0, end=60.0, hook_line="The model is not learning anything about you at all.", last_line="So context matters.",
                               lane="demo", why=dict(visuals=["p2"])), dict(rank=2, start=70.0, end=130.0, hook_line="Second one.", last_line="End.")]}
        sl = build_slate(proj, mom, [2, 1], {2: "Second short"}, "exports/master/m.mp4", None)
        checks["slate_from_picks"] = [x["slug"] for x in sl["shorts"]] == ["s01-second-short", "s02-model-not-learning"] and sl["shorts"][1]["cut"] == [10.0, 60.0] \
            and sl["hook_cards"] is False and sl["captions_srt"] == "publish/captions/x.srt"
    ok = all(checks.values())
    print(json.dumps(dict(passed=ok, checks=checks, good_plan_failures=f_good)))
    return 0 if ok else 1


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("brief"); s.add_argument("--month", required=True); s.add_argument("--slots", type=int); s.add_argument("--limit", type=int, default=40)
    s = sp.add_parser("check"); s.add_argument("plan")
    s = sp.add_parser("render"); s.add_argument("plan"); s.add_argument("--out")
    s = sp.add_parser("record"); s.add_argument("plan"); s.add_argument("--sid-said", required=True); s.add_argument("--only", nargs="+")
    s = sp.add_parser("tree"); s.add_argument("video"); s.add_argument("--launch"); s.add_argument("--out")
    s.add_argument("--carousel-act", action="append", help="SLUG=N or SLUG=all: which act a built carousel belongs to (else matched by its words)")
    s = sp.add_parser("slate"); s.add_argument("video"); s.add_argument("--ranks", type=int, nargs="+"); s.add_argument("--sid-said", required=True)
    s.add_argument("--title", action="append", help='RANK="Short title"'); s.add_argument("--master"); s.add_argument("--firm", action="store_true")
    s.add_argument("--force", action="store_true")
    a = ap.parse_args()
    return {"brief": c_brief, "check": c_check, "render": c_render, "record": c_record, "tree": c_tree, "slate": c_slate}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
