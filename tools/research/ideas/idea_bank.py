#!/usr/bin/env python3
"""Idea bank: every video and post idea Sid might make (long-form, Short, tutorial, X post, LinkedIn post), where it came from, the audience asks and evidence behind it, Sid's
decisions in his words, which video it became, and how that video did. Follows the bank contract
(studio-plugin/references/bank-contract.md): an append-only history.jsonl is the source of truth; catalog.md,
catalog.json and idea-bank.db are generated from it.

An idea is not a commitment. A video project exists only after Sid picks an idea and new-video-project scaffolds it;
`promote` then links the two.

Standard library only. Run from the workspace root:

  I=tools.research.ideas.idea_bank
  python3 -m $I add "Title" --angle "one-line angle" --source comment|research|short-topics|launch|sid|agent|ledger \
        [--format F [F ...]: any lib.content_types type (long-form short x-post x-long-post x-thread carousel ...) or tutorial series either] [--source-ref URL-or-path] [--words "viewer's exact words"] [--tag trust ...] [--topic slug ...] [--note ...]
  python3 -m $I ask <idea> --words "exact words" [--platform youtube] [--url ...] [--note ...]   # one more audience request
  python3 -m $I evidence <idea> --kind search|comments|outlier|gap|launch|own-work --detail "..." [--metric N] [--source URL-or-path]
  python3 -m $I decide <idea> --verdict shortlist|make|later|reject --sid-said "his exact words" [--format F [F ...]] [--note ...]
  python3 -m $I formats <idea> --format F [F ...] --reason "..."   # agent-side retag; an idea can serve several formats
  python3 -m $I retitle <idea> --title "clearer name" [--angle "..."] --reason "why"   # agent-side rename
  python3 -m $I drop <idea> --reason "evidence"            # agent-side drop backed by data; never a Sid decision
  python3 -m $I merge <idea> --into <idea-or-VID> --reason "..."
  python3 -m $I queue <idea> --lane next|soon|backlog --sid-said "his words"   # where a picked idea sits in Sid's slate
  python3 -m $I promote <idea> --video VID-YYYY-MM-slug     # after new-video-project created the project
  python3 -m $I promote <idea> --post <post id>             # a stand-alone post, after write-social-posts standalone_post.py new
  python3 -m $I promote <idea> --post <post id> --slot PLAN.json:S5   # an idea not yet picked, in a slot of a plan Sid approved
  python3 -m $I outcome <idea> --video VID-... --at 24h|7d|28d [--views N] [--ctr 0.05] [--avd 0.4] [--note ...]
  python3 -m $I note <idea> --text "..."
  python3 -m $I classify <idea> [--pillar 1-4] [--stage tofu|mofu|bofu] [--topic slug ...] --evidence "why"   # agent-side; pillars from audience-profile.md; topics are the content graph's notes (<content-area>/topics/)
  python3 -m $I import-shortlist workspace/0-Inbox/short-topics/<date>-candidates.json   # research-short-topics output
  python3 -m $I import-ledger <creator-intelligence>/state/ideas.json                    # the old creator ledger's ideas
  python3 -m $I list [--status new|shortlisted|make|later|in-project|published|rejected|dropped|merged] [--source ...]
  python3 -m $I next [--n 10]                               # Sid's picks first, then by demand
  python3 -m $I find "<topic>" [--semantic] [--status ...]  # ideas about this; --semantic ranks by meaning (add lists the 3 closest)
  python3 -m $I show <idea>
  python3 -m $I catalog                                     # regenerate catalog.md, catalog.json, idea-bank.db
"""
import argparse, json, os, re, sqlite3, sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import repo_root
from tools.shared.workspace_layout import resolve_layout


def _root_dir() -> Path:
    layout = resolve_layout()
    return layout.workspace_root if layout.mode == "split" else repo_root()


def bank_dir() -> Path:
    override = globals().get("BANK")
    if override:
        return Path(override)
    env = os.environ.get("IDEA_BANK_DIR")
    if env:
        return Path(env)
    return resolve_layout().banks_dir / "idea-bank"


def _history_path() -> Path:
    override = globals().get("HISTORY")
    if override:
        return Path(override)
    return bank_dir() / "history.jsonl"


def _posts_dir() -> Path:
    override = globals().get("POSTS_DIR")
    if override:
        return Path(override)
    env = os.environ.get("STANDALONE_POSTS_PROJECT")
    if env:
        return Path(env) / "posts"
    layout = resolve_layout()
    name_dir = "standalone-posts" if layout.mode == "split" else "PROJ-2026-10-standalone-posts"
    return layout.projects_dir / name_dir / "posts"


def _topics_dir() -> Path:
    layout = resolve_layout()
    if layout.mode == "split":
        return layout.workspace_root / "topics"
    return layout.workspace_root / "2-Areas/content-creation/topics"


def __getattr__(name: str):
    if name == "ROOT":
        return str(_root_dir())
    if name == "BANK":
        return str(bank_dir())
    if name == "HISTORY":
        return str(_history_path())
    if name == "POSTS_DIR":
        return str(_posts_dir())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

SOURCES = ["comment", "research", "short-topics", "launch", "sid", "agent", "ledger"]
VERDICTS = ["shortlist", "make", "later", "reject"]
LANES = ["next", "soon", "backlog"]   # Sid's order for picked ideas; the slate ranks within a lane by score
EVIDENCE = ["search", "comments", "outlier", "gap", "launch", "own-work"]
CHECKPOINTS = ["24h", "7d", "28d"]
# Audience pillars (1-4) and funnel stages: <brand>/audience-profile.md
PILLARS = ["1", "2", "3", "4"]
STAGES = ["tofu", "mofu", "bofu"]
OPEN = ("new", "shortlisted", "make", "later")
# Demand score for ordering open ideas (a first guess; tune once outcomes exist): each audience ask counts 5,
# each piece of evidence (often just a cited source) 1; an idea Sid shortlisted jumps ahead of all unreviewed ones.
ASK_W, EVIDENCE_W = 5, 1
VID_RX = re.compile(r"^VID-\d{4}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*$")
POST_RX = re.compile(r"^POST-\d{4}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*$")

from tools.shared.io import now_local_seconds as now  # noqa: E402
try:
    from tools.shared import semantic  # noqa: E402
except (ImportError, ModuleNotFoundError):
    semantic = None
_SEMANTIC_UNAVAILABLE = "semantic search unavailable (optional local embedding module not installed); using keyword search"
from tools.planning.calendar import content_types as ct  # noqa: E402

FORMATS = ct.TYPES + ["tutorial", "series", "either"]   # every content type, plus the idea-only tags


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower().replace("’", "'").replace("'", "")).strip("-")
    return "-".join(s.split("-")[:8]) or "idea"


def load():
    hist = _history_path()
    if not hist.exists():
        return []
    return [json.loads(l) for l in open(hist, encoding="utf-8") if l.strip()]


def append(ev):
    os.makedirs(bank_dir(), exist_ok=True)
    ev = {"at": now(), **ev}
    with open(_history_path(), "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def ids():
    return {e["idea"] for e in load() if e["event"] == "idea"}


def need(idea):
    if idea not in ids():
        sys.exit(f"no idea '{idea}' in the bank; `list` shows the ids")


def no_dash(*texts):
    for t in texts:
        if t and "—" in t:
            sys.exit("no em dashes (house rule)")


# ---------- state
def state():
    """fold history into one record per idea"""
    ev = load()
    ideas = {}
    for e in ev:
        k = e.get("idea")
        if e["event"] == "idea":
            fm = e.get("formats") or ([e["format"]] if e.get("format") else [])
            ideas[k] = dict(idea=k, title=e["title"], angle=e.get("angle"), format=fm[0] if fm else None, formats=fm, source=e["source"],
                            source_ref=e.get("source_ref"), tags=e.get("tags") or [], added=e["at"], status="new",
                            asks=[], evidence=[{"at": e["at"], **item} for item in e.get("evidence") or []],
                            decisions=[], notes=[], video=None, merged_into=None, why=None, outcomes=[],
                            sid_said=None, lane=None, lane_said=None, post=None,
                            pillar=None, stage=None, topics=[], short_lane=e.get("short_lane"))
            if e.get("words"):
                ideas[k]["asks"].append(dict(at=e["at"], words=e["words"], platform=e.get("platform"), url=e.get("source_ref")))
            if e.get("note"):
                ideas[k]["notes"].append(dict(at=e["at"], text=e["note"]))
            continue
        i = ideas.get(k)
        if i is None:
            continue
        if e["event"] == "ask":
            i["asks"].append(dict(at=e["at"], words=e["words"], platform=e.get("platform"), url=e.get("url"), note=e.get("note")))
        elif e["event"] == "evidence":
            i["evidence"].append(dict(at=e["at"], kind=e["kind"], detail=e["detail"], metric=e.get("metric"), source=e.get("source")))
        elif e["event"] == "decision":
            i["decisions"].append(dict(at=e["at"], verdict=e["verdict"], sid_said=e["sid_said"], note=e.get("note")))
            i["sid_said"] = e["sid_said"]
            fm = e.get("formats") or ([e["format"]] if e.get("format") else [])
            if fm:
                i["format"], i["formats"] = fm[0], fm
            if i["status"] not in ("in-project", "published"):
                i["status"] = {"shortlist": "shortlisted", "make": "make", "later": "later", "reject": "rejected"}[e["verdict"]]
        elif e["event"] == "formats":
            i["format"], i["formats"] = e["formats"][0], e["formats"]
        elif e["event"] == "retitle":
            i["title"] = e["title"]
            if e.get("angle"):
                i["angle"] = e["angle"]
        elif e["event"] == "drop":
            i["status"], i["why"] = "dropped", e["reason"]
        elif e["event"] == "merge":
            i["status"], i["merged_into"], i["why"] = "merged", e["into"], e.get("reason")
        elif e["event"] == "queue":
            i["lane"], i["lane_said"] = e["lane"], e["sid_said"]
        elif e["event"] == "promote":
            i["status"] = "in-project"
            if e.get("post"):
                i["post"] = e["post"]
            else:
                i["video"] = e["video"]
        elif e["event"] == "outcome":
            i["outcomes"].append({k2: e.get(k2) for k2 in ("at", "video", "checkpoint", "views", "ctr", "avd", "note")})
            i["status"], i["video"] = "published", e["video"]
        elif e["event"] == "note":
            i["notes"].append(dict(at=e["at"], text=e["text"]))
        elif e["event"] == "classify":
            for k2 in ("pillar", "stage"):
                if e.get(k2):
                    i[k2] = e[k2]
            if e.get("topics") is not None:  # the latest topic list replaces the earlier one
                i["topics"] = list(e["topics"])
    for i in ideas.values():
        i["demand"] = ASK_W * len(i["asks"]) + EVIDENCE_W * len(i["evidence"])
    return ev, list(ideas.values())


def ranked(ideas):
    order = {"make": 0, "shortlisted": 1, "new": 2, "later": 3}
    live = [i for i in ideas if i["status"] in OPEN]
    return sorted(live, key=lambda i: (order[i["status"]], -i["demand"], i["added"]))


def idea_text(i):
    """What meaning search reads for an idea: title, angle, the audience's own words, evidence and tags."""
    return " ".join([i["title"], i.get("angle") or "", " ".join(x["words"] for x in i["asks"]),
                     " ".join(x["detail"] for x in i["evidence"]), " ".join(i["tags"])])


def similar(text, ideas, limit):
    """[(score, idea)] by meaning, or None when meaning search can't run."""
    if semantic is None:
        return None
    ranked = semantic.rank(text, [(i["idea"], idea_text(i)) for i in ideas], "idea-bank")
    if ranked is None:
        return None
    by_id = {i["idea"]: i for i in ideas}
    return [(score, by_id[k]) for k, score in ranked[:limit]]


# ---------- commands
def c_add(a):
    no_dash(a.title, a.angle)
    idea = a.id or slug(a.title)
    if idea in ids():
        sys.exit(f"already in the bank: {idea} (use `ask` or `evidence` to add to it)")
    if a.source == "comment" and not a.words:
        sys.exit("an idea from a comment needs the viewer's exact words (--words)")
    fm = a.format or []
    check_topics(a.topic)
    append(dict(event="idea", idea=idea, title=a.title, angle=a.angle, format=fm[0] if fm else None, formats=fm, source=a.source,
                source_ref=a.source_ref, words=a.words, platform=a.platform, tags=a.tag or [], note=a.note))
    if a.topic:
        append(dict(event="classify", idea=idea, topics=a.topic, evidence="tagged when the idea was logged"))
    print("added", idea, " ".join(a.topic or []))
    if not a.no_similar:  # a warning, never a block: maybe `ask`/`evidence`/`merge` into one of these instead
        _, ideas = state()
        near = similar(" ".join(filter(None, [a.title, a.angle, a.words])), [i for i in ideas if i["idea"] != idea], 3)
        for score, i in near or []:
            print(f"  similar {score:.3f}  {line(i)}  {i['title']}")


def c_ask(a):
    need(a.idea)
    append(dict(event="ask", idea=a.idea, words=a.words, platform=a.platform, url=a.url, note=a.note))
    print("ask logged for", a.idea)


def c_evidence(a):
    need(a.idea)
    append(dict(event="evidence", idea=a.idea, kind=a.kind, detail=a.detail, metric=a.metric, source=a.source))
    print("evidence logged for", a.idea)


def c_decide(a):
    need(a.idea)
    if not a.sid_said or not a.sid_said.strip():
        sys.exit("a decision needs Sid's exact words (--sid-said); for a data-backed drop use `drop`")
    fm = a.format or []
    append(dict(event="decision", idea=a.idea, verdict=a.verdict, sid_said=a.sid_said, format=fm[0] if fm else None, formats=fm, note=a.note))
    print(a.verdict, a.idea)


def c_formats(a):
    need(a.idea)
    append(dict(event="formats", idea=a.idea, formats=a.format, reason=a.reason))
    print("formats", a.idea, ", ".join(a.format))


def c_retitle(a):
    """Agent-side: a clearer name (and angle) for an idea, e.g. a post's real title in place of its id. Never Sid's words."""
    need(a.idea)
    append(dict(event="retitle", idea=a.idea, title=a.title, angle=a.angle, reason=a.reason))
    print("retitled", a.idea, a.title)


def c_drop(a):
    need(a.idea)
    append(dict(event="drop", idea=a.idea, reason=a.reason))
    print("dropped", a.idea)


def c_merge(a):
    need(a.idea)
    if a.into == a.idea:
        sys.exit("an idea cannot merge into itself")
    if not VID_RX.match(a.into):
        need(a.into)
    append(dict(event="merge", idea=a.idea, into=a.into, reason=a.reason))
    print("merged", a.idea, "->", a.into)


def c_queue(a):
    need(a.idea)
    if not a.sid_said or not a.sid_said.strip():
        sys.exit("a lane is Sid's call: --sid-said needs his words (or the page button he pressed)")
    i = next(i for i in state()[1] if i["idea"] == a.idea)
    if i["status"] not in ("make", "shortlisted"):
        sys.exit(f"{a.idea} is '{i['status']}'; only an idea Sid picked goes in a lane")
    append(dict(event="queue", idea=a.idea, lane=a.lane, sid_said=a.sid_said))
    print(a.lane, a.idea)


def plan_slot(spec, idea):
    """PLAN.json:S5 -> {plan, id, sid_said} when the plan is approved and the slot is for this idea (or open)"""
    plan, _, sid = spec.rpartition(":")
    if not plan or not os.path.isfile(plan):
        sys.exit(f"--slot needs PLAN.json:S<n>; no plan file '{plan}'")
    data = json.load(open(plan, encoding="utf-8"))
    slot = next((s for s in data.get("slots", []) if s.get("id") == sid), None)
    if not slot:
        sys.exit(f"no slot {sid} in {plan}")
    if data.get("status") != "approved":
        sys.exit(f"{plan} is '{data.get('status')}'; only a slot in a plan Sid approved counts as his pick")
    if slot.get("idea") not in (None, idea):
        sys.exit(f"slot {sid} is for idea {slot.get('idea')}, not {idea}")
    root = str(_root_dir())
    path = os.path.realpath(plan)
    return dict(plan=os.path.relpath(path, root) if path.startswith(root + os.sep) else path, id=sid,
                sid_said=(data.get("approved") or {}).get("sid_said"), approved_at=(data.get("approved") or {}).get("at"))


def c_promote(a):
    need(a.idea)
    if bool(a.video) == bool(a.post):
        sys.exit("give one of --video VID-... (a video project) or --post POST-... (a stand-alone post)")
    if a.video and not VID_RX.match(a.video):
        sys.exit("--video must be a VID-YYYY-MM-slug project name")
    if a.post and not POST_RX.match(a.post):
        sys.exit("--post must be a POST-YYYY-MM-slug id")
    where = str(resolve_layout().projects_dir / a.video) if a.video else os.path.join(str(_posts_dir()), a.post, "post.yaml")
    if not os.path.exists(where) and not a.allow_missing:
        sys.exit(f"no {where}; scaffold it first ({'new-video-project' if a.video else 'write-social-posts scripts/standalone_post.py new'})")
    i = next(i for i in state()[1] if i["idea"] == a.idea)
    slot = plan_slot(a.slot, a.idea) if a.slot else None
    if i["status"] not in ("make", "shortlisted") and not slot and not a.force:
        sys.exit(f"{a.idea} is '{i['status']}'; only an idea Sid chose (make or shortlist) or a slot in a plan he approved (--slot) "
                 "becomes a project. --force overrides with a reason in --note")
    ev = dict(event="promote", idea=a.idea, video=a.video, post=a.post, note=a.note)
    if slot:
        ev["slot"] = slot
    append(ev)
    print("promoted", a.idea, "->", a.video or a.post)


def c_outcome(a):
    need(a.idea)
    append(dict(event="outcome", idea=a.idea, video=a.video, checkpoint=a.at_, views=a.views, ctr=a.ctr, avd=a.avd, note=a.note))
    print("outcome", a.at_, a.idea)


def c_note(a):
    need(a.idea)
    append(dict(event="note", idea=a.idea, text=a.text))
    print("note added to", a.idea)


def check_topics(topics):
    tdir = str(_topics_dir())
    for t in topics or []:
        if not os.path.exists(os.path.join(tdir, t + ".md")):
            sys.exit(f"no topic note {t}.md in {tdir}; python3 -m tools.workspace.graph find --kind topic lists them, "
                     "and a new topic is a note with status: new for Sid's weekly look")


def c_classify(a):
    need(a.idea)
    if not (a.pillar or a.stage or a.topic):
        sys.exit("classify needs --pillar, --stage and/or --topic")
    check_topics(a.topic)
    if not (a.evidence or "").strip():
        sys.exit("a classification is agent-side and needs its evidence (--evidence); it is never a Sid decision")
    append(dict(event="classify", idea=a.idea, **{k: v for k, v in (("pillar", a.pillar), ("stage", a.stage), ("topics", a.topic)) if v}, evidence=a.evidence))
    print("classified", a.idea, a.pillar or "", a.stage or "", " ".join(a.topic or []))


def c_import_shortlist(a):
    data = json.load(open(a.file, encoding="utf-8"))
    rel = os.path.relpath(os.path.realpath(a.file), str(_root_dir()))
    have = ids()
    n = 0
    for c in data.get("candidates", []):
        title = c.get("topic")
        if not title:
            continue
        idea = slug(title)
        if idea in have:
            continue
        angle = c.get("one_idea") or c.get("hook_idea")
        append(dict(event="idea", idea=idea, title=title.replace("—", "-"), angle=(angle or "").replace("—", "-") or None,
                    format="short", source="short-topics", source_ref=f"{rel}#{c.get('id')}", tags=[c.get("source_type")] if c.get("source_type") else [],
                    short_lane=c.get("lane") or None,
                    note=" | ".join(x for x in [f"why now: {c['why_now']}" if c.get("why_now") else "", f"hook: {c['hook_idea']}" if c.get("hook_idea") else ""] if x) or None))
        for s in c.get("sources") or []:
            if s.get("url"):
                kind = "launch" if s.get("kind") == "official" else ("own-work" if s.get("kind") == "own-work" else "outlier")
                append(dict(event="evidence", idea=idea, kind=kind, detail=s.get("note") or s.get("kind") or "source", source=s["url"]))
        have.add(idea); n += 1
    print(f"{n} ideas imported from {rel}")


def c_import_ledger(a):
    data = json.load(open(a.file, encoding="utf-8"))
    rel = os.path.realpath(a.file)
    have = ids()
    n = 0
    for c in data.get("ideas", []):
        idea = slug(c.get("idea_id") or c["title"])
        if idea in have:
            continue
        append(dict(event="idea", idea=idea, title=c["title"].replace("—", "-"), angle=c.get("proposed_angle"), format=None, source="ledger",
                    source_ref=f"{rel}#{c.get('idea_id')}", tags=[c["video_category"]] if c.get("video_category") else [],
                    note=" | ".join(x for x in [f"tension: {c.get('audience_tension')}" if c.get("audience_tension") else "",
                                                 f"why now: {c.get('why_now')}" if c.get("why_now") else ""] if x) or None))
        for u in c.get("source_urls") or []:
            append(dict(event="evidence", idea=idea, kind="outlier", detail="creator-ledger source", source=u))
        have.add(idea); n += 1
    print(f"{n} ideas imported from the creator ledger")


def line(i):
    extra = f" -> {i['video']}" if i.get("video") else (f" -> {i['merged_into']}" if i.get("merged_into") else "")
    return f"{i['status']:11s} {i['demand']:3d}  {i['idea']}  [{i['source']}, {', '.join(i.get('formats') or []) or '?'}]{extra}"


def c_list(a):
    _, ideas = state()
    for i in sorted(ideas, key=lambda i: i["added"]):
        if (a.status and i["status"] != a.status) or (a.source and i["source"] != a.source):
            continue
        print(line(i))


def c_find(a):
    """Ideas about this, by meaning with --semantic (EmbeddingGemma 2), else every word must match."""
    _, ideas = state()
    pool = [i for i in ideas if not a.status or i["status"] == a.status]
    hits = similar(a.text, pool, a.limit) if a.semantic else None
    if a.semantic and hits is None:
        print(semantic.NOTE if semantic is not None else _SEMANTIC_UNAVAILABLE)
    if hits is None:
        words = a.text.lower().split()
        hits = [(None, i) for i in pool if all(w in idea_text(i).lower() for w in words)][:a.limit]
    for score, i in hits:
        print((f"{score:.3f} " if score is not None else "") + line(i) + f"  {i['title']}")
    print(f"{len(hits)} shown")


def c_next(a):
    _, ideas = state()
    for i in ranked(ideas)[: a.n]:
        print(line(i))
        print(f"            {i['title']}" + (f": {i['angle']}" if i.get("angle") else ""))
        if i.get("sid_said"):
            print(f'            Sid: "{i["sid_said"]}"')


def c_show(a):
    need(a.idea)
    i = next(i for i in state()[1] if i["idea"] == a.idea)
    print(json.dumps(i, indent=1, ensure_ascii=False))


def mix_table(open_ideas):
    """Up next mix: open ideas by audience pillar x funnel stage (agent-side classify events)."""
    tgt = ("TOFU 60%, MOFU 30%, BOFU 10%" if any(i.get("resource") for i in open_ideas)
           else "TOFU 60%, MOFU 40%, BOFU 0% (BOFU folded into MOFU until a real resource exists, as month_plan.py check)")
    L = ["", "## Up next mix", "", f"Open ideas by pillar (audience-profile.md) and funnel stage. Target per month: {tgt}.", "",
         "| Pillar | TOFU | MOFU | BOFU | No stage | Total |", "|---|---|---|---|---|---|"]
    for p in PILLARS + [None]:
        row = [i for i in open_ideas if i.get("pillar") == p]
        if not row:
            continue
        c = [sum(i.get("stage") == s for i in row) for s in STAGES] + [sum(not i.get("stage") for i in row)]
        L.append(f"| {p or 'unclassified'} | " + " | ".join(map(str, c)) + f" | {len(row)} |")
    staged = [i for i in open_ideas if i.get("stage")]
    if staged:
        L += ["", "Share of staged open ideas: " + ", ".join(f"{s.upper()} {round(100 * sum(i['stage'] == s for i in staged) / len(staged))}%" for s in STAGES) + "."]
    return L


def c_catalog(a):
    ev, ideas = state()
    data = dict(generated=now(), ideas=ideas, next=[i["idea"] for i in ranked(ideas)])
    bdir = str(bank_dir())
    os.makedirs(bdir, exist_ok=True)
    json.dump(data, open(os.path.join(bdir, "catalog.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    db = os.path.join(bdir, "idea-bank.db")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE events(at TEXT, event TEXT, idea TEXT, data TEXT)")
    con.executemany("INSERT INTO events VALUES (?,?,?,?)", [(e["at"], e["event"], e.get("idea"), json.dumps(e, ensure_ascii=False)) for e in ev])
    con.execute("CREATE TABLE ideas(idea TEXT PRIMARY KEY, title TEXT, angle TEXT, format TEXT, source TEXT, source_ref TEXT, tags TEXT, status TEXT, "
                "demand INTEGER, asks INTEGER, evidence INTEGER, sid_said TEXT, video TEXT, merged_into TEXT, why TEXT, added TEXT, pillar TEXT, stage TEXT, short_lane TEXT)")
    con.executemany("INSERT INTO ideas VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(i["idea"], i["title"], i.get("angle"), ",".join(i.get("formats") or []), i["source"], i.get("source_ref"), ",".join(i["tags"]), i["status"],
                      i["demand"], len(i["asks"]), len(i["evidence"]), i.get("sid_said"), i.get("video"), i.get("merged_into"), i.get("why"), i["added"],
                      i.get("pillar"), i.get("stage"), i.get("short_lane"))
                     for i in ideas])
    con.execute("CREATE TABLE asks(idea TEXT, at TEXT, words TEXT, platform TEXT, url TEXT)")
    con.executemany("INSERT INTO asks VALUES (?,?,?,?,?)", [(i["idea"], x["at"], x["words"], x.get("platform"), x.get("url")) for i in ideas for x in i["asks"]])
    con.execute("CREATE TABLE evidence(idea TEXT, at TEXT, kind TEXT, detail TEXT, metric REAL, source TEXT)")
    con.executemany("INSERT INTO evidence VALUES (?,?,?,?,?,?)", [(i["idea"], x["at"], x["kind"], x["detail"], x.get("metric"), x.get("source")) for i in ideas for x in i["evidence"]])
    con.execute("CREATE TABLE outcomes(idea TEXT, video TEXT, checkpoint TEXT, views INTEGER, ctr REAL, avd REAL, at TEXT)")
    con.executemany("INSERT INTO outcomes VALUES (?,?,?,?,?,?,?)", [(i["idea"], o["video"], o["checkpoint"], o.get("views"), o.get("ctr"), o.get("avd"), o["at"]) for i in ideas for o in i["outcomes"]])
    con.commit(); con.close()

    counts = {}
    for i in ideas:
        counts[i["status"]] = counts.get(i["status"], 0) + 1
    L = ["---", "type: catalog", "description: Generated by idea_bank.py catalog from history.jsonl. Do not edit by hand.", "---", "",
         "# Idea bank catalog", "", f"Generated {now()}. {len(ideas)} ideas: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())) + ".", "",
         "## Up next", "", "Sid's picks first (make, then shortlisted), then unreviewed ideas by demand "
         f"({ASK_W} per audience ask, {EVIDENCE_W} per piece of evidence).", "",
         "| # | Status | Demand | Idea | Angle | Format | Pillar | Stage | Source | Sid said |", "|---|---|---|---|---|---|---|---|---|---|"]
    for n, i in enumerate(ranked(ideas), 1):
        said = '"%s"' % i["sid_said"] if i.get("sid_said") else ""
        L.append(f"| {n} | {i['status']} | {i['demand']} | **{i['title']}** (`{i['idea']}`) | {i.get('angle') or ''} | {', '.join(i.get('formats') or [])} | "
                 f"{i.get('pillar') or ''} | {i.get('stage') or ''} | {i['source']} | {said} |")
    L += mix_table(ranked(ideas))
    asked = [i for i in ideas if i["asks"]]
    if asked:
        L += ["", "## What the audience asked for", ""]
        for i in sorted(asked, key=lambda i: -len(i["asks"])):
            L.append(f"- **{i['title']}** ({len(i['asks'])}):")
            for x in i["asks"]:
                L.append(f"  - \"{x['words']}\" ({x.get('platform') or 'unknown platform'}, {x['at'][:10]})")
    made = [i for i in ideas if i["status"] in ("in-project", "published")]
    if made:
        L += ["", "## Became videos", "", "| Idea | Video | Status | Latest checkpoint |", "|---|---|---|---|"]
        for i in made:
            o = i["outcomes"][-1] if i["outcomes"] else None
            cp = f"{o['checkpoint']}: {o.get('views')} views, ctr {o.get('ctr')}" if o else ""
            L.append(f"| {i['title']} | {i['video']} | {i['status']} | {cp} |")
    closed = [i for i in ideas if i["status"] in ("rejected", "dropped", "merged")]
    if closed:
        L += ["", "## Closed", "", "| Idea | Status | Why |", "|---|---|---|"]
        for i in closed:
            why = '"%s"' % i["sid_said"] if i["status"] == "rejected" else (i.get("why") or "") + (f" (into {i['merged_into']})" if i.get("merged_into") else "")
            L.append(f"| {i['title']} | {i['status']} | {why} |")
    open(os.path.join(bdir, "catalog.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("catalog:", len(ideas), "ideas")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("add"); s.add_argument("title"); s.add_argument("--angle"); s.add_argument("--source", choices=SOURCES, required=True)
    s.add_argument("--format", choices=FORMATS, nargs="+"); s.add_argument("--source-ref"); s.add_argument("--words"); s.add_argument("--platform")
    s.add_argument("--tag", action="append"); s.add_argument("--id"); s.add_argument("--note")
    s.add_argument("--topic", nargs="+", help="topic note slugs (the content graph); tag the idea as it is logged")
    s.add_argument("--no-similar", action="store_true", help="skip listing the closest existing ideas by meaning")
    s = sp.add_parser("ask"); s.add_argument("idea"); s.add_argument("--words", required=True); s.add_argument("--platform"); s.add_argument("--url"); s.add_argument("--note")
    s = sp.add_parser("evidence"); s.add_argument("idea"); s.add_argument("--kind", choices=EVIDENCE, required=True); s.add_argument("--detail", required=True)
    s.add_argument("--metric", type=float); s.add_argument("--source")
    s = sp.add_parser("decide"); s.add_argument("idea"); s.add_argument("--verdict", choices=VERDICTS, required=True); s.add_argument("--sid-said", required=True)
    s.add_argument("--format", choices=FORMATS, nargs="+"); s.add_argument("--note")
    s = sp.add_parser("formats"); s.add_argument("idea"); s.add_argument("--format", choices=FORMATS, nargs="+", required=True); s.add_argument("--reason", required=True)
    s = sp.add_parser("retitle"); s.add_argument("idea"); s.add_argument("--title", required=True); s.add_argument("--angle"); s.add_argument("--reason", required=True)
    s = sp.add_parser("drop"); s.add_argument("idea"); s.add_argument("--reason", required=True)
    s = sp.add_parser("merge"); s.add_argument("idea"); s.add_argument("--into", required=True); s.add_argument("--reason", required=True)
    s = sp.add_parser("queue"); s.add_argument("idea"); s.add_argument("--lane", choices=LANES, required=True); s.add_argument("--sid-said", required=True)
    s = sp.add_parser("promote"); s.add_argument("idea"); s.add_argument("--video"); s.add_argument("--post"); s.add_argument("--note")
    s.add_argument("--slot", help="PLAN.json:S5, a slot in a plan Sid approved (plan-content-month); counts as his pick")
    s.add_argument("--force", action="store_true"); s.add_argument("--allow-missing", action="store_true", help=argparse.SUPPRESS)
    s = sp.add_parser("outcome"); s.add_argument("idea"); s.add_argument("--video", required=True); s.add_argument("--at", dest="at_", choices=CHECKPOINTS, required=True)
    s.add_argument("--views", type=int); s.add_argument("--ctr", type=float); s.add_argument("--avd", type=float); s.add_argument("--note")
    s = sp.add_parser("note"); s.add_argument("idea"); s.add_argument("--text", required=True)
    s = sp.add_parser("classify"); s.add_argument("idea"); s.add_argument("--pillar", choices=PILLARS); s.add_argument("--stage", choices=STAGES)
    s.add_argument("--topic", nargs="+", help="topic note slugs (the content graph); replaces the idea's earlier topics")
    s.add_argument("--evidence", required=True)
    s = sp.add_parser("import-shortlist"); s.add_argument("file")
    s = sp.add_parser("import-ledger"); s.add_argument("file")
    s = sp.add_parser("list"); s.add_argument("--status"); s.add_argument("--source", choices=SOURCES)
    s = sp.add_parser("find"); s.add_argument("text"); s.add_argument("--semantic", action="store_true"); s.add_argument("--status")
    s.add_argument("--limit", type=int, default=10)
    s = sp.add_parser("next"); s.add_argument("--n", type=int, default=10)
    s = sp.add_parser("show"); s.add_argument("idea")
    sp.add_parser("catalog")
    a = p.parse_args()
    {"add": c_add, "ask": c_ask, "evidence": c_evidence, "decide": c_decide, "drop": c_drop, "merge": c_merge, "promote": c_promote, "queue": c_queue,
     "outcome": c_outcome, "note": c_note, "classify": c_classify, "formats": c_formats, "retitle": c_retitle, "import-shortlist": c_import_shortlist, "import-ledger": c_import_ledger, "list": c_list,
     "next": c_next, "find": c_find, "show": c_show, "catalog": c_catalog}[a.cmd](a)


if __name__ == "__main__":
    main()
