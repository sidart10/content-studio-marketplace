#!/usr/bin/env python3
"""Hook bank: every opening line we wrote (Shorts, long-form cold opens, written posts), which one Sid picked in his words, how it
held viewers, and outside hooks with how they did against their channel's usual. Follows the bank contract
(studio-plugin/references/bank-contract.md): an append-only history.jsonl is the source of truth; catalog.md,
catalog.json and hook-bank.db are generated from it.

Writers read `patterns` before drafting hooks (write-short-script, write-video-script). measure-video-performance
writes `result` at 7d and 28d. Tags are computed from the text the same way for our hooks and outside ones, so
"what wins elsewhere" and "what won for us" line up.

Standard library only. Run from the workspace root:

  H=tools.writing.scripts.hook_bank
  python3 -m $H add <VID> --text "the hook" --type <type> [--option H2] [--format short|long|post|x|linkedin] [--source <path>]
                       [--theme problem|belief|question|result|trend] [--stage tofu|mofu|bofu] [--pillar <n>]
  python3 -m $H swipe --text "outside hook" --creator <name> --source <url-or-path> --multiple 4.7 [--type news-break] [--theme ...] [--stage ...]
  python3 -m $H tag <hook-id> [--theme ...] [--stage ...] [--pillar <n>] --evidence "why"   # agent-side backfill, never a Sid decision
  python3 -m $H decide <hook-id> --verdict pick|reject --sid-said "his exact words"
  python3 -m $H result <hook-id> --at 7d|28d|trial [--hold-3s 0.71] [--retention-30s 0.55] [--views N] [--reach N] [--avg-watch S] [--note ...]
  python3 -m $H drop <hook-id> --reason "evidence"
  python3 -m $H patterns [--format short|long|post|x|linkedin]   # read this before writing hooks
  python3 -m $H seed                                  # import every project's hooks and the Shorts corpus (idempotent)
  python3 -m $H show <hook-id> | list | catalog
  python3 -m $H --self-test
"""
import argparse, csv, json, os, re, shutil, sqlite3, statistics, sys, tempfile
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
    env = os.environ.get("HOOK_BANK_DIR")
    if env:
        return Path(env)
    return resolve_layout().banks_dir / "hook-bank"


def _corpus_dir() -> Path:
    return resolve_layout().banks_dir / "research/youtube-channels/shorts"


def _projects_dir() -> Path:
    return resolve_layout().projects_dir


def __getattr__(name: str):
    if name == "ROOT":
        return str(_root_dir())
    if name == "BANK":
        return str(bank_dir())
    if name == "CORPUS":
        return str(_corpus_dir())
    if name == "PROJECTS":
        return str(_projects_dir())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
CHECKPOINTS = ["7d", "28d", "trial"]   # trial: a hook test on Instagram Trial Reels (tools.analytics.checkpoints.trial_hooks)
# Hook formats: a Short, a long-form cold open, or a written post's first line (post, or the platform it went out on).
HOOK_FORMATS = ["short", "long", "post", "x", "linkedin"]
# Hook themes and funnel stages: studio-plugin/references/hook-principles.md. Pillars: audience-profile.md (1-4).
THEMES = ["problem", "belief", "question", "result", "trend"]
STAGES = ["tofu", "mofu", "bofu"]

from tools.shared.io import now_local_seconds as now  # noqa: E402

# Computed tags (the same regexes run on our hooks and on outside hooks).
TAGS = {
    "number": r"\d|\b(one|two|three|four|five|ten|hundred|thousand|million|billion|percent)\b",
    "price": r"\$|\bfree\b|\bprice\b|\bcost|\bcheap|\bpercent of the price|\b% of the price",
    "named-product": r"\b(Claude|Anthropic|OpenAI|ChatGPT|GPT|Gemini|Google|Meta|Muse|Codex|Cursor|Haiku|Opus|Sonnet|Hugging Face|DeepSeek|Grok|Llama|Astra)\b",
    "question": r"\?\s*$",
    "first-person": r"^(i|i'm|i've|my|we)\b|\b(i built|i tried|i made|i cloned|i ran)\b",
    "launch": r"\b(just|launched|released|announced|shipped|dropped|new)\b",
    "contrast": r"\b(but|not|never|instead|actually|wrong|stop)\b",
    "callout": r"^(if you|if you're|you need|for anyone|developers|creators)\b",
}


def tags(text):
    t = text.strip()
    return [k for k, rx in TAGS.items() if re.search(rx, t, re.I)]


def history():
    return os.path.join(str(bank_dir()), "history.jsonl")


def load():
    if not os.path.exists(history()):
        return []
    return [json.loads(l) for l in open(history(), encoding="utf-8") if l.strip()]


def append(ev):
    os.makedirs(bank_dir(), exist_ok=True)
    ev = {"at": now(), **ev}
    with open(history(), "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def no_dash(*texts):
    for t in texts:
        if t and "—" in t:
            sys.exit("no em dashes (house rule)")


def state():
    ev = load()
    hooks = {}
    for e in ev:
        if e["event"] in ("hook", "swipe"):
            hooks[e["hook"]] = dict(hook=e["hook"], kind="ours" if e["event"] == "hook" else "outside", text=e["text"],
                                    type=e.get("type"), tags=tags(e["text"]), video=e.get("video"), format=e.get("format"),
                                    creator=e.get("creator"), multiple=e.get("multiple"), source=e.get("source"),
                                    theme=e.get("theme"), stage=e.get("stage"), pillar=e.get("pillar"),
                                    status="candidate" if e["event"] == "hook" else "swipe", sid_said=None, results=[], added=e["at"])
        elif e.get("hook") in hooks:
            h = hooks[e["hook"]]
            if e["event"] == "tag":
                for k in ("theme", "stage", "pillar"):
                    if e.get(k):
                        h[k] = e[k]
            elif e["event"] == "decision":
                h["status"], h["sid_said"] = ("picked" if e["verdict"] == "pick" else "rejected"), e["sid_said"]
            elif e["event"] == "result":
                h["results"].append({k: e.get(k) for k in ("at", "checkpoint", "hold_3s", "retention_30s", "views", "reach", "avg_watch_s", "note")})
            elif e["event"] == "drop":
                h["status"] = "dropped"
    return ev, list(hooks.values())


def need(hook):
    if hook not in {h["hook"] for h in state()[1]}:
        sys.exit(f"no hook '{hook}'; `list` shows the ids")


def c_add(a, quiet=False):
    no_dash(a.text)
    hid = f"{a.video}:{a.option}" if a.option else f"{a.video}:{re.sub(r'[^a-z0-9]+', '-', a.text.lower())[:40].strip('-')}"
    if hid in {h["hook"] for h in state()[1]}:
        return None if quiet else sys.exit(f"already in the bank: {hid}")
    append(dict(event="hook", hook=hid, video=a.video, text=a.text, type=a.type, format=a.format, source=a.source, **labels(a)))
    quiet or print("added", hid)
    return hid


def c_swipe(a, quiet=False):
    hid = f"swipe:{a.id or re.sub(r'[^a-z0-9]+', '-', a.text.lower())[:40].strip('-')}"
    if hid in {h["hook"] for h in state()[1]}:
        return None if quiet else sys.exit(f"already in the bank: {hid}")
    if a.multiple is None:
        sys.exit("an outside hook needs its multiple against the channel's usual (--multiple)")
    append(dict(event="swipe", hook=hid, text=a.text.replace("—", "-"), type=a.type, creator=a.creator, source=a.source, multiple=a.multiple, **labels(a)))
    quiet or print("swipe", hid)
    return hid


def labels(a):
    """theme / stage / pillar from the args, only when given (old events stay label-free)."""
    out = {k: getattr(a, k, None) for k in ("theme", "stage", "pillar")}
    return {k: v for k, v in out.items() if v}


def c_tag(a):
    need(a.hook)
    lab = labels(a)
    if not lab:
        sys.exit("tag needs at least one of --theme, --stage, --pillar")
    if not (a.evidence or "").strip():
        sys.exit("a tag is agent-side and needs its evidence (--evidence)")
    append(dict(event="tag", hook=a.hook, evidence=a.evidence, **lab))
    print("tagged", a.hook, lab)


def c_decide(a):
    need(a.hook)
    if not (a.sid_said or "").strip():
        sys.exit("a decision needs Sid's exact words (--sid-said); a data-backed drop is `drop`")
    append(dict(event="decision", hook=a.hook, verdict=a.verdict, sid_said=a.sid_said, source=getattr(a, "source", None)))
    print(a.verdict, a.hook)


def c_result(a):
    need(a.hook)
    extra = {k: v for k, v in (("reach", getattr(a, "reach", None)), ("avg_watch_s", getattr(a, "avg_watch", None)),
                               ("skip_rate", getattr(a, "skip_rate", None)), ("watch_share", getattr(a, "watch_share", None)),
                               ("ss_per_reach", getattr(a, "ss_per_reach", None))) if v is not None}
    append(dict(event="result", hook=a.hook, checkpoint=a.at_, hold_3s=a.hold_3s, retention_30s=a.retention_30s, views=a.views, note=a.note, **extra))
    print("result", a.at_, a.hook)


def c_drop(a):
    need(a.hook)
    append(dict(event="drop", hook=a.hook, reason=a.reason))
    print("dropped", a.hook)


def pattern_rows(hooks, fmt=None):
    rows = []
    keys = sorted({("type", h["type"]) for h in hooks if h["type"]} | {("tag", t) for h in hooks for t in h["tags"]}
                  | {(k, h.get(k)) for h in hooks for k in ("theme", "stage") if h.get(k)})
    for kind, key in keys:
        match = [h for h in hooks if (key in h["tags"] if kind == "tag" else h.get(kind) == key) and (not fmt or h["kind"] == "outside" or h.get("format") == fmt)]
        outside = [h["multiple"] for h in match if h["kind"] == "outside" and h.get("multiple") is not None]
        ours = [h for h in match if h["kind"] == "ours"]
        held = [r["hold_3s"] for h in ours for r in h["results"] if r.get("hold_3s") is not None]
        rows.append(dict(kind=kind, key=key, outside=len(outside), outside_median=round(statistics.median(outside), 2) if outside else None,
                         outside_2x=sum(m >= 2 for m in outside), ours=len(ours), picked=sum(h["status"] == "picked" for h in ours),
                         rejected=sum(h["status"] == "rejected" for h in ours), our_hold_3s=round(statistics.median(held), 2) if held else None))
    return sorted(rows, key=lambda r: (-(r["outside_median"] or 0), -r["picked"]))


def c_patterns(a):
    _, hooks = state()
    print("Hook patterns. Outside = other creators' Shorts (multiple = views against that channel's usual); ours = hooks we wrote.")
    print(f"{'pattern':26s} {'outside':>7s} {'median x':>8s} {'>=2x':>5s} {'ours':>5s} {'picked':>6s} {'rejected':>8s} {'our 3s hold':>11s}")
    for r in pattern_rows(hooks, a.format):
        print(f"{r['kind'] + ':' + r['key']:26s} {r['outside']:7d} {str(r['outside_median'] or '-'):>8s} {r['outside_2x']:5d} {r['ours']:5d} "
              f"{r['picked']:6d} {r['rejected']:8d} {str(r['our_hold_3s'] or '-'):>11s}")
    picked = [h for h in hooks if h["status"] == "picked"]
    if picked:
        print("\nHooks Sid picked:")
        for h in picked[-8:]:
            print(f'  {h["video"]}: "{h["text"]}"  (Sid: "{h["sid_said"]}")')
    print("\nNo result yet means the 7d check hasn't written one; the outside medians are the only performance signal until then.")


def first_sentence(words, n):
    text = " ".join(w["w"] for w in words[: max(1, n)])
    return re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0].strip()


COLD_OPEN_HEAD = re.compile(r"cold open|hook|opening|intro", re.I)
NOT_SCRIPT_HEAD = re.compile(r"contract|notes?\b|how to read|status|editorial|sources|changelog", re.I)


def cold_open(script_text, manifest_text=""):
    """The first spoken line of a long-form script.md, or None. Skips footage vlogs (paper edits, not spoken scripts),
    the status and revision notes above the first section, and contract or notes sections; prefers a section headed
    cold open / hook / opening, and reads quoted recording lines (> ...) as spoken words."""
    if re.search(r"^video_format:\s*footage-vlog", manifest_text, re.M):
        return None
    body = re.sub(r"\A---.*?---\s*", "", script_text, flags=re.S)
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    sections, head, cur = [], None, []
    for line in body.splitlines():
        if line.startswith("## "):
            sections.append((head, cur)); head, cur = line[3:].strip(), []
        else:
            cur.append(line)
    sections.append((head, cur))
    titled = [(h, ls) for h, ls in sections if h]
    preamble = sections[0][1]
    hook_label = next((i for i, l in enumerate(preamble) if re.match(r"^\*\*[^*]*\b(hook|cold open|opening)\b[^*]*\*\*\s*$", l.strip(), re.I)), None)
    if hook_label is not None:              # a bold "**1. Hook**" label above the first section (no H2 cold open)
        lines = preamble[hook_label + 1:]
    elif titled:
        pick = [s for s in titled if COLD_OPEN_HEAD.search(s[0])] or [s for s in titled if not NOT_SCRIPT_HEAD.search(s[0])]
        lines = pick[0][1] if pick else []
    else:
        lines = preamble
    for line in lines:
        s = line.strip()
        if s.startswith(">"):
            s = s.lstrip("> ").strip()
        if not s or s.startswith(("#", "**", "[", "|", "-", "*", "```", "`")) or re.match(r"^\d+[.)]\s*$", s):
            continue
        return first_sentence([{"w": w} for w in s.split()], 40).replace("—", "-")
    return None


def c_seed(a):
    n = 0
    root = str(_root_dir())
    projects = _projects_dir()
    corpus = _corpus_dir()
    # our Shorts: every hook option, the selected one, and Sid's recorded words on it
    for packet in sorted(projects.glob("VID-*/short-script.json")):
        vid = packet.parent.name
        d = json.loads(packet.read_text(encoding="utf-8"))
        approval = (d.get("approvals") or {}).get("hook") or {}
        for o in d.get("hook_options") or []:
            hid = c_add(argparse.Namespace(video=vid, text=o["text"].replace("—", "-"), type=o.get("type"), option=o["id"], format="short",
                                           source=os.path.relpath(packet, root)), quiet=True)
            n += bool(hid)
        sel = d.get("selected_hook_id")
        selected_text = approval.get("selected")
        if selected_text and selected_text not in [o["text"] for o in d.get("hook_options") or []]:
            sel = "approved"
            hid = c_add(argparse.Namespace(video=vid, text=selected_text.replace("—", "-"), type=None, option="approved", format="short",
                                           source=os.path.relpath(packet, root)), quiet=True)
            n += bool(hid)
        if sel and approval.get("sid_said"):
            hid = f"{vid}:{sel}"
            if not any(e["event"] == "decision" and e["hook"] == hid for e in load()):
                append(dict(event="decision", hook=hid, verdict="pick", sid_said=approval["sid_said"],
                            source=f"{os.path.relpath(packet, root)} approvals.hook ({approval.get('at')})"))
    # long-form cold opens: the first spoken line of each locked script.md
    for script in sorted(projects.glob("VID-*/script.md")):
        vid = script.parent.name
        manifest = (script.parent / "content-manifest.yaml").read_text(encoding="utf-8") if (script.parent / "content-manifest.yaml").is_file() else ""
        if re.search(r'^format:\s*"?youtube-short', manifest, re.M):
            continue
        text = cold_open(script.read_text(encoding="utf-8"), manifest)
        if not text:
            continue
        hid = c_add(argparse.Namespace(video=vid, text=text, type="cold-open", option="cold-open", format="long",
                                       source=os.path.relpath(script, root)), quiet=True)
        n += bool(hid)
    # outside: the Shorts corpus (hand-labelled hook types, views against each channel's usual)
    index = corpus / "corpus-index.csv"
    files = {p.stem: p for p in corpus.rglob("*.json")}
    m = 0
    if index.is_file():
        for row in csv.DictReader(open(index, encoding="utf-8")):
            f = files.get(row["id"])
            if not f or not row.get("norm_views"):
                continue
            words = json.loads(f.read_text(encoding="utf-8")).get("words") or []
            text = first_sentence(words, int(float(row.get("hook_words") or 18)))
            if not text:
                continue
            hid = c_swipe(argparse.Namespace(text=text, type=row.get("hook_type") or None, creator=row["creator"], multiple=float(row["norm_views"]),
                                             source=f"{os.path.relpath(index, root)}#{row['id']}", id=row["id"].lower()), quiet=True)
            m += bool(hid)
    print(f"seeded {n} of our hooks and {m} outside hooks")


def c_list(a):
    for h in state()[1]:
        print(f"{h['status']:9s} {h['hook']}  {h['text'][:80]}")


def c_show(a):
    need(a.hook)
    print(json.dumps(next(h for h in state()[1] if h["hook"] == a.hook), indent=1, ensure_ascii=False))


def c_catalog(a):
    ev, hooks = state()
    bdir = str(bank_dir())
    os.makedirs(bdir, exist_ok=True)
    rows = pattern_rows(hooks)
    json.dump(dict(generated=now(), hooks=hooks, patterns=rows), open(os.path.join(bdir, "catalog.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    db = os.path.join(bdir, "hook-bank.db")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE events(at TEXT, event TEXT, hook TEXT, data TEXT)")
    con.executemany("INSERT INTO events VALUES (?,?,?,?)", [(e["at"], e["event"], e.get("hook"), json.dumps(e, ensure_ascii=False)) for e in ev])
    con.execute("CREATE TABLE hooks(hook TEXT PRIMARY KEY, kind TEXT, text TEXT, type TEXT, tags TEXT, video TEXT, format TEXT, creator TEXT, multiple REAL, status TEXT, sid_said TEXT,"
                " theme TEXT, stage TEXT, pillar TEXT)")
    con.executemany("INSERT INTO hooks VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [(h["hook"], h["kind"], h["text"], h["type"], ",".join(h["tags"]), h["video"], h["format"],
                                                                        h["creator"], h["multiple"], h["status"], h["sid_said"], h.get("theme"), h.get("stage"),
                                                                        h.get("pillar")) for h in hooks])
    con.execute("CREATE TABLE results(hook TEXT, checkpoint TEXT, hold_3s REAL, retention_30s REAL, views INTEGER, at TEXT)")
    con.executemany("INSERT INTO results VALUES (?,?,?,?,?,?)", [(h["hook"], r["checkpoint"], r.get("hold_3s"), r.get("retention_30s"), r.get("views"), r["at"]) for h in hooks for r in h["results"]])
    con.commit(); con.close()
    ours, outside = [h for h in hooks if h["kind"] == "ours"], [h for h in hooks if h["kind"] == "outside"]
    L = ["---", "type: catalog", "description: Generated by hook_bank.py catalog from history.jsonl. Do not edit by hand.", "---", "",
         "# Hook bank catalog", "", f"Generated {now()}. {len(ours)} of our hooks across {len({h['video'] for h in ours})} videos, {len(outside)} outside hooks.", "",
         "## Patterns", "", "Outside multiple = views against that channel's usual (the Shorts corpus). Our 3 s hold comes from measure-video-performance.", "",
         "| Pattern | Outside | Median x | 2x or more | Ours | Picked | Rejected | Our 3 s hold |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['kind']}: {r['key']} | {r['outside']} | {r['outside_median'] or ''} | {r['outside_2x']} | {r['ours']} | {r['picked']} | {r['rejected']} | {r['our_hold_3s'] or ''} |")
    L += ["", "## Hook catalog by theme", "",
          "The five themes and the curiosity + identification test are in studio-plugin/references/hook-principles.md. "
          "Best outside examples first (by multiple), then ours. Untagged hooks are counted at the end.", ""]
    for th in THEMES:
        group = [h for h in hooks if h.get("theme") == th]
        L.append(f"### {th} ({len(group)})")
        L.append("")
        if not group:
            L += ["None tagged yet.", ""]
            continue
        L += ["| Hook | Who | Stage | Multiple or status |", "|---|---|---|---|"]
        best = sorted([h for h in group if h["kind"] == "outside"], key=lambda h: -(h["multiple"] or 0))[:6] + [h for h in group if h["kind"] == "ours"][:6]
        for h in best:
            who = h["creator"] if h["kind"] == "outside" else h["video"]
            L.append(f"| {h['text']} | {who} | {h.get('stage') or ''} | {h['multiple'] if h['kind'] == 'outside' else h['status']} |")
        L.append("")
    L.append(f"Untagged: {sum(1 for h in hooks if not h.get('theme'))} of {len(hooks)}.")
    L += ["", "## Our hooks", "", "| Video | Hook | Type | Theme | Stage | Status | Sid said |", "|---|---|---|---|---|---|---|"]
    for h in ours:
        said = '"%s"' % h["sid_said"] if h["sid_said"] else ""
        L.append(f"| {h['video']} | {h['text']} | {h['type'] or ''} | {h.get('theme') or ''} | {h.get('stage') or ''} | {h['status']} | {said} |")
    L += ["", "## Top outside hooks", "", "| Creator | Hook | Type | Multiple |", "|---|---|---|---|"]
    for h in sorted(outside, key=lambda h: -(h["multiple"] or 0))[:20]:
        L.append(f"| {h['creator']} | {h['text']} | {h['type'] or ''} | {h['multiple']} |")
    open(os.path.join(bdir, "catalog.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("catalog:", len(ours), "ours,", len(outside), "outside")


def self_test():
    global BANK
    tmp = tempfile.mkdtemp(prefix="hookbank-selftest-")
    BANK = tmp
    checks = {}

    def ok(fn, **kw):
        try:
            fn(argparse.Namespace(**kw)); return True
        except SystemExit:
            return False
    checks["add"] = ok(c_add, video="VID-2099-01-x", text="Claude just got 90% cheaper.", type="number-shock", option="H1", format="short", source=None)
    checks["add_duplicate_refused"] = not ok(c_add, video="VID-2099-01-x", text="Claude just got 90% cheaper.", type=None, option="H1", format="short", source=None)
    checks["tags_computed"] = set(tags("Claude just got 90% cheaper.")) >= {"number", "named-product", "launch"}
    checks["swipe_needs_multiple"] = not ok(c_swipe, text="x", type=None, creator="c", source="s", multiple=None, id="a")
    checks["swipe"] = ok(c_swipe, text="Meet Dots.", type="news-break", creator="chase", source="s", multiple=4.2, id="b")
    checks["decide_needs_words"] = not ok(c_decide, hook="VID-2099-01-x:H1", verdict="pick", sid_said=" ")
    checks["decide"] = ok(c_decide, hook="VID-2099-01-x:H1", verdict="pick", sid_said="that one")
    checks["result"] = ok(c_result, hook="VID-2099-01-x:H1", at_="7d", hold_3s=0.7, retention_30s=0.5, views=100, note=None)
    checks["result_trial"] = ok(c_result, hook="VID-2099-01-x:H1", at_="trial", hold_3s=None, retention_30s=None, views=300, note="won",
                                reach=250, avg_watch=6.4) and next(h for h in state()[1] if h["hook"] == "VID-2099-01-x:H1")["results"][-1]["reach"] == 250
    rows = {r["key"]: r for r in pattern_rows(state()[1])}
    checks["patterns_join"] = rows["number-shock"]["picked"] == 1 and rows["number-shock"]["our_hold_3s"] == 0.7 and rows["news-break"]["outside_median"] == 4.2
    checks["tag_needs_evidence"] = not ok(c_tag, hook="swipe:b", theme="trend", stage=None, pillar=None, evidence=" ")
    checks["tag_needs_label"] = not ok(c_tag, hook="swipe:b", theme=None, stage=None, pillar=None, evidence="x")
    checks["tag"] = ok(c_tag, hook="swipe:b", theme="trend", stage="tofu", pillar=None, evidence="launch news")
    checks["add_with_theme"] = ok(c_add, video="VID-2099-01-x", text="Your agent is not learning about you.", type="contrarian", option="H2",
                                  format="short", source=None, theme="belief", stage="mofu", pillar="4")
    checks["add_post_format"] = ok(c_add, video="POST-2099-01-x", text="I've talked to Claude every day for 3 years.", type=None, option="x",
                                   format="post", source=None, theme="result")
    checks["post_format_kept"] = next(h for h in state()[1] if h["hook"] == "POST-2099-01-x:x")["format"] == "post" \
        and [r for r in pattern_rows(state()[1], "post") if r["ours"]] != []
    rows = {(r["kind"], r["key"]): r for r in pattern_rows(state()[1])}
    checks["theme_patterns"] = rows[("theme", "trend")]["outside"] == 1 and rows[("theme", "belief")]["ours"] == 1 and ("stage", "tofu") in rows
    md_notes = "# Title\nLocked revision v9, Sid approved.\n## Editorial contract\n- keep the caveat\n## 1. Cold open\n> You open a new chat and it knows you.\n"
    md_label = "# T\n**1. Hook**\nIs AI going to kill us all? It started this summer.\n## Fact notes\nsource list\n"
    checks["cold_open_skips_notes"] = cold_open(md_notes) == "You open a new chat and it knows you."
    checks["cold_open_bold_label"] = cold_open(md_label) == "Is AI going to kill us all?"
    checks["cold_open_skips_vlog"] = cold_open(md_notes, "video_format: footage-vlog\n") is None
    checks["catalog"] = ok(c_catalog) and os.path.isfile(os.path.join(tmp, "catalog.md"))
    checks["catalog_by_theme"] = "### trend (1)" in open(os.path.join(tmp, "catalog.md"), encoding="utf-8").read()
    shutil.rmtree(tmp)
    passed = all(checks.values())
    print(json.dumps({"passed": passed, "checks": checks}))
    return 0 if passed else 1


def label_args(s):
    s.add_argument("--theme", choices=THEMES); s.add_argument("--stage", choices=STAGES); s.add_argument("--pillar", choices=["1", "2", "3", "4"])


def main():
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("add"); s.add_argument("video"); s.add_argument("--text", required=True); s.add_argument("--type"); s.add_argument("--option")
    s.add_argument("--format", choices=HOOK_FORMATS, default="short"); s.add_argument("--source"); label_args(s)
    s = sp.add_parser("swipe"); s.add_argument("--text", required=True); s.add_argument("--creator", required=True); s.add_argument("--source", required=True)
    s.add_argument("--multiple", type=float, required=True); s.add_argument("--type"); s.add_argument("--id"); label_args(s)
    s = sp.add_parser("tag"); s.add_argument("hook"); label_args(s); s.add_argument("--evidence", required=True)
    s = sp.add_parser("decide"); s.add_argument("hook"); s.add_argument("--verdict", choices=["pick", "reject"], required=True); s.add_argument("--sid-said", required=True)
    s = sp.add_parser("result"); s.add_argument("hook"); s.add_argument("--at", dest="at_", choices=CHECKPOINTS, required=True)
    s.add_argument("--hold-3s", type=float); s.add_argument("--retention-30s", type=float); s.add_argument("--views", type=int); s.add_argument("--note")
    s.add_argument("--reach", type=int); s.add_argument("--avg-watch", type=float, help="average watch time, seconds (trial)")
    s.add_argument("--skip-rate", type=float, help="trial: %% of views skipped in the first 3 s")
    s.add_argument("--watch-share", type=float, help="trial: average watch time / length, 0-1")
    s.add_argument("--ss-per-reach", type=float, help="trial: (shares + saves) / reach")
    s = sp.add_parser("drop"); s.add_argument("hook"); s.add_argument("--reason", required=True)
    s = sp.add_parser("patterns"); s.add_argument("--format", choices=HOOK_FORMATS)
    sp.add_parser("seed"); sp.add_parser("list"); sp.add_parser("catalog")
    s = sp.add_parser("show"); s.add_argument("hook")
    a = p.parse_args()
    {"add": c_add, "swipe": c_swipe, "tag": c_tag, "decide": c_decide, "result": c_result, "drop": c_drop, "patterns": c_patterns, "seed": c_seed,
     "list": c_list, "show": c_show, "catalog": c_catalog}[a.cmd](a)


if __name__ == "__main__":
    main()
