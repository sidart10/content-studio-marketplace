#!/usr/bin/env python3
"""Title bank: every YouTube title we considered, Sid's decisions, Test & Compare results, performance checkpoints,
and a swipe file of other channels' titles with their outlier scores. Follows the bank contract
(studio-plugin/references/bank-contract.md): an append-only history.jsonl is the source of truth; catalog.md,
catalog.json and title-bank.db are generated from it.

Standard library only. Run from the workspace root:

  T=tools.packaging.title_bank
  python3 -m $T add <VID> "Title" --territory tension --proof "script.md v29 s1" [--thumbnail a] [--source agent|sid|research] [--note ...]
  python3 -m $T decide <VID> "Title" --verdict pick|maybe|reject|reserve --sid-said "his exact words"
  python3 -m $T drop <VID> "Title" --reason "evidence"            # an agent-side drop backed by data; never a Sid decision
  python3 -m $T test <VID> --name t1 --kind title --variants "Title A" "Title B" "Title C" [--constant "thumbnail a"]
  python3 -m $T result <VID> --test t1 --winner "Title A" --share 0.41 [--note ...]
  python3 -m $T checkpoint <VID> --at 24h|7d|28d --title "Title" [--ctr 0.062] [--views 1200] [--avd 0.41] [--note ...]
  python3 -m $T swipe "Title" --channel X [--views N] [--multiple 3.2] [--source youtube-search|vidiq|tsv] [--query ...] [--topic ai-memory]
  python3 -m $T swipe-tsv <file.tsv> --channel X [--topic ...]    # id<TAB>views<TAB>title rows; multiple = views / channel median
  python3 -m $T patterns [--topic ai-memory]                       # what wins: swipe multiples and our own results by pattern
  python3 -m $T status <VID>
  python3 -m $T catalog                                            # regenerate catalog.md, catalog.json, title-bank.db
"""
import argparse, datetime, json, os, re, sqlite3, statistics, sys
from pathlib import Path

from tools.shared.paths import repo_root
from tools.shared.workspace_layout import resolve_layout


def bank_dir() -> Path:
    override = globals().get("BANK")
    if override:
        return Path(override)
    env = os.environ.get("TITLE_BANK_DIR")
    if env:
        return Path(env)
    return resolve_layout().banks_dir / "title-bank"


def _history_path() -> Path:
    override = globals().get("HISTORY")
    if override:
        return Path(override)
    return bank_dir() / "history.jsonl"


def __getattr__(name: str):
    if name == "ROOT":
        layout = resolve_layout()
        return str(layout.workspace_root if layout.mode == "split" else repo_root())
    if name == "BANK":
        return str(bank_dir())
    if name == "HISTORY":
        return str(_history_path())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
TERRITORIES = ["utility", "tension", "mechanism", "curiosity", "first-person", "news", "list", "other"]

# Pattern tags are derived from the words of a title, so swipe titles and our own titles share one vocabulary.
PATTERNS = [
    ("about-you", r"\b(you|your|you're|yours)\b"),
    ("first-person", r"^(i|i'm|i've|my|we)\b|\bi (tried|tested|asked|built|spent|forced|told|called|made)\b"),
    ("named-ai", r"\b(chatgpt|chat gpt|claude|gpt[- ]?\d|gemini|grok|codex|opus|sonnet|haiku|astra|muse|openai|anthropic)\b"),
    ("ai-agent", r"\bagents?\b"),
    ("contrarian", r"\b(isn't|isnt|doesn't|doesnt|don't|dont|not|never|stop|wrong|myth|lie|lying)\b"),
    ("actually", r"\b(actually|real reason|really|truth)\b"),
    ("question", r"\?$|^(why|is|are|does|do|can|should|will|did)\b"),
    ("number", r"\b\d+\b"),
    ("stakes", r"\b(destroys?|dangerous|worse|warns?|never tell|killed?|insane|breakthrough|secret|hidden)\b"),
    ("explained", r"\b(explained|explain|guide|tutorial|course|beginners?)\b"),
    ("news", r"\b(just (launched|dropped|released|got|revealed|solved)|launched|dropped|announced|is here|are here|new)\b"),
    ("system", r"\bsystems?\b"),
]


from tools.shared.io import now_local_seconds as now  # noqa: E402


def tags(title):
    t = title.lower().replace("’", "'")
    return [name for name, rx in PATTERNS if re.search(rx, t)]


def load():
    hist = _history_path()
    if not hist.exists():
        return []
    return [json.loads(l) for l in open(hist) if l.strip()]


def append(ev):
    bdir = bank_dir()
    os.makedirs(bdir, exist_ok=True)
    ev = {"at": now(), **ev}
    with open(_history_path(), "a") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def known(video, title):
    return any(e["event"] == "candidate" and e.get("video") == video and e.get("title") == title for e in load())


def need(video, title):
    if not known(video, title):
        sys.exit(f"'{title}' is not a candidate for {video}; add it first")


# ---------- commands
def project_story(video):
    """The manifest's story block ({subject: [...], side: [...]}), or {} when there is none or PyYAML is missing."""
    layout = resolve_layout()
    for base in (layout.projects_dir, layout.archive_dir):
        m = base / video / "content-manifest.yaml"
        if m.is_file():
            try:
                import yaml
            except ImportError:
                return {}
            return (yaml.safe_load(m.read_text()) or {}).get("story") or {}
    return {}


def c_add(a):
    if known(a.video, a.title):
        sys.exit(f"already in the bank for {a.video}: {a.title}")
    if "—" in a.title:
        sys.exit("no em dashes in titles (house rule)")
    story = project_story(a.video)
    if story.get("side"):   # Sid's repeated correction (ticket #47): title the story by who it is about
        from tools.review.corrections import title_subject
        for f in title_subject(a.title, story.get("subject") or [], story.get("side") or []):
            sys.exit(f"{f['message']}\nSid: {f['sid_said']}")
    ev = append(dict(event="candidate", video=a.video, title=a.title, territory=a.territory, proof=a.proof,
                     thumbnail=a.thumbnail, source=a.source, note=a.note, chars=len(a.title), tags=tags(a.title)))
    print("added", ev["title"], ev["tags"])


def c_decide(a):
    need(a.video, a.title)
    if not a.sid_said:
        sys.exit("a decision needs Sid's exact words (--sid-said); for a data-backed drop use `drop`")
    append(dict(event="decision", video=a.video, title=a.title, verdict=a.verdict, sid_said=a.sid_said, note=a.note))
    print(a.verdict, a.title)


def c_drop(a):
    need(a.video, a.title)
    append(dict(event="drop", video=a.video, title=a.title, reason=a.reason))
    print("dropped", a.title)


def c_test(a):
    for v in a.variants:
        need(a.video, v)
    if len(a.variants) > 3:
        sys.exit("YouTube Test & Compare runs at most 3 variants")
    append(dict(event="test", video=a.video, test=a.name, kind=a.kind, variants=a.variants, constant=a.constant, status="planned", note=a.note))
    print("test", a.name, a.variants)


def c_result(a):
    tests = [e for e in load() if e["event"] == "test" and e["video"] == a.video and e["test"] == a.test]
    if not tests:
        sys.exit(f"no test {a.test} for {a.video}")
    if a.winner not in tests[-1]["variants"]:
        sys.exit("the winner must be one of the test's variants")
    append(dict(event="result", video=a.video, test=a.test, winner=a.winner, share=a.share, note=a.note))
    print("result", a.test, a.winner, a.share)


def c_checkpoint(a):
    append(dict(event="checkpoint", video=a.video, checkpoint=a.at_, title=a.title, ctr=a.ctr, views=a.views, avd=a.avd, note=a.note))
    print("checkpoint", a.at_, a.title)


def c_swipe(a):
    seen = {(e.get("title"), e.get("channel")) for e in load() if e["event"] == "swipe"}
    if (a.title, a.channel) in seen:
        print("already in swipe:", a.title); return
    append(dict(event="swipe", title=a.title, channel=a.channel, views=a.views, multiple=a.multiple, source=a.source,
                query=a.query, topic=a.topic, age=a.age, tags=tags(a.title)))
    print("swipe", a.title, tags(a.title))


def c_swipe_tsv(a):
    rows = [l.rstrip("\n").split("\t") for l in open(a.file) if l.strip()]
    rows = [(r[0], int(r[1]), r[2]) for r in rows if len(r) >= 3 and r[1].isdigit()]
    med = statistics.median([v for _, v, _ in rows])
    seen = {(e.get("title"), e.get("channel")) for e in load() if e["event"] == "swipe"}
    n = 0
    for vid, views, title in rows:
        if (title, a.channel) in seen:
            continue
        append(dict(event="swipe", title=title, channel=a.channel, views=views, multiple=round(views / med, 2), source="tsv",
                    query=os.path.basename(a.file), topic=a.topic, video_id=vid, tags=tags(title))); n += 1
    print(f"{n} swipe titles from {a.file} (channel median {med:,.0f})")


def state():
    """fold history into current state"""
    ev = load()
    cands, swipe, tests, results, checks = {}, [], [], [], []
    for e in ev:
        k = (e.get("video"), e.get("title"))
        if e.get("title"):
            e = dict(e, tags=tags(e["title"]))   # tags are recomputed from the title, so vocabulary fixes apply to all history
        if e["event"] == "candidate":
            cands[k] = dict(e, status="candidate", sid_said=None, decided_at=None)
        elif e["event"] in ("decision", "drop") and k in cands:
            c = cands[k]
            c["status"] = e.get("verdict", "dropped") if e["event"] == "decision" else "dropped"
            c["sid_said"] = e.get("sid_said"); c["why"] = e.get("reason") or e.get("note"); c["decided_at"] = e["at"]
        elif e["event"] == "swipe":
            swipe.append(e)
        elif e["event"] == "test":
            tests.append(e)
        elif e["event"] == "result":
            results.append(e)
        elif e["event"] == "checkpoint":
            checks.append(e)
    for t in tests:
        for c in cands.values():
            if c["video"] == t["video"] and c["title"] in t["variants"]:
                c.setdefault("tests", []).append(t["test"])
    for r in results:
        for c in cands.values():
            if c["video"] == r["video"] and c["title"] == r["winner"]:
                c.setdefault("won", []).append(r["test"])
    return ev, list(cands.values()), swipe, tests, results, checks


def pattern_table(swipe, cands, results, topic=None):
    rows = [s for s in swipe if s.get("multiple") is not None and (topic is None or s.get("topic") == topic)]
    out = []
    names = [n for n, _ in PATTERNS]
    allmed = statistics.median([s["multiple"] for s in rows]) if rows else None
    for n in names:
        m = [s["multiple"] for s in rows if n in s.get("tags", [])]
        wins = sum(1 for r in results for c in cands if c["video"] == r["video"] and c["title"] == r["winner"] and n in c.get("tags", []))
        tested = sum(1 for c in cands if c.get("tests") and n in c.get("tags", []))
        out.append(dict(pattern=n, swipe_n=len(m), swipe_median_multiple=round(statistics.median(m), 2) if m else None,
                        lift_vs_all=round(statistics.median(m) / allmed, 2) if m and allmed else None, our_tested=tested, our_wins=wins))
    return sorted(out, key=lambda r: -(r["lift_vs_all"] or 0)), allmed


def c_patterns(a):
    _, cands, swipe, _, results, _ = state()
    tab, allmed = pattern_table(swipe, cands, results, a.topic)
    print(f"swipe titles: {sum(1 for s in swipe if a.topic is None or s.get('topic') == a.topic)}; median multiple {allmed}")
    print(f"{'pattern':14s} {'n':>4s} {'median x':>9s} {'lift':>6s} {'ours tested':>12s} {'ours won':>9s}")
    for r in tab:
        print(f"{r['pattern']:14s} {r['swipe_n']:4d} {str(r['swipe_median_multiple']):>9s} {str(r['lift_vs_all']):>6s} {r['our_tested']:12d} {r['our_wins']:9d}")


def c_status(a):
    _, cands, _, tests, results, checks = state()
    for c in [c for c in cands if c["video"] == a.video]:
        extra = (f"  tests {','.join(c['tests'])}" if c.get("tests") else "") + (f"  WON {','.join(c['won'])}" if c.get("won") else "")
        print(f"{c['status']:9s} {c['territory'] or '':11s} {c['title']}{extra}")
    for t in [t for t in tests if t["video"] == a.video]:
        print(f"test {t['test']} ({t['kind']}, constant: {t.get('constant')}): {' | '.join(t['variants'])}")
    for r in [r for r in results if r["video"] == a.video]:
        print(f"result {r['test']}: {r['winner']} share {r['share']}")
    for k in [k for k in checks if k["video"] == a.video]:
        print(f"checkpoint {k['checkpoint']}: {k['title']} ctr {k['ctr']} views {k['views']}")


def c_catalog(a):
    ev, cands, swipe, tests, results, checks = state()
    tab, allmed = pattern_table(swipe, cands, results)
    data = dict(generated=now(), candidates=cands, tests=tests, results=results, checkpoints=checks, swipe=swipe, patterns=tab)
    bdir = str(bank_dir())
    os.makedirs(bdir, exist_ok=True)
    json.dump(data, open(os.path.join(bdir, "catalog.json"), "w"), indent=1, ensure_ascii=False)
    db = os.path.join(bdir, "title-bank.db")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE events(at TEXT, event TEXT, video TEXT, title TEXT, data TEXT)")
    con.executemany("INSERT INTO events VALUES (?,?,?,?,?)", [(e["at"], e["event"], e.get("video"), e.get("title"), json.dumps(e)) for e in ev])
    con.execute("CREATE TABLE candidates(video TEXT, title TEXT, territory TEXT, status TEXT, tags TEXT, thumbnail TEXT, proof TEXT, sid_said TEXT, tests TEXT, won TEXT)")
    con.executemany("INSERT INTO candidates VALUES (?,?,?,?,?,?,?,?,?,?)", [(c["video"], c["title"], c.get("territory"), c["status"], ",".join(c.get("tags", [])), c.get("thumbnail"), c.get("proof"), c.get("sid_said"), ",".join(c.get("tests", [])), ",".join(c.get("won", []))) for c in cands])
    con.execute("CREATE TABLE swipe(title TEXT, channel TEXT, views INTEGER, multiple REAL, source TEXT, topic TEXT, tags TEXT)")
    con.executemany("INSERT INTO swipe VALUES (?,?,?,?,?,?,?)", [(s["title"], s.get("channel"), s.get("views"), s.get("multiple"), s.get("source"), s.get("topic"), ",".join(s.get("tags", []))) for s in swipe])
    con.execute("CREATE TABLE patterns(pattern TEXT, swipe_n INTEGER, swipe_median_multiple REAL, lift_vs_all REAL, our_tested INTEGER, our_wins INTEGER)")
    con.executemany("INSERT INTO patterns VALUES (?,?,?,?,?,?)", [(r["pattern"], r["swipe_n"], r["swipe_median_multiple"], r["lift_vs_all"], r["our_tested"], r["our_wins"]) for r in tab])
    con.commit(); con.close()
    L = ["---", "type: catalog", "description: Generated by title_bank.py catalog from history.jsonl. Do not edit by hand.", "---", "",
         "# Title bank catalog", "", f"Generated {now()}. {len(cands)} candidates across {len({c['video'] for c in cands})} videos; "
         f"{len(swipe)} swipe titles; {len(tests)} tests; {len(results)} results.", "", "## What wins (patterns)", "",
         f"Swipe median multiple across all titles: {allmed}. Lift = pattern median / overall median. Ours = our titles in tests and wins.", "",
         "| Pattern | Swipe titles | Median multiple | Lift | Ours tested | Ours won |", "|---|---|---|---|---|---|"]
    L += [f"| {r['pattern']} | {r['swipe_n']} | {r['swipe_median_multiple']} | {r['lift_vs_all']} | {r['our_tested']} | {r['our_wins']} |" for r in tab]
    for vid in sorted({c["video"] for c in cands}):
        L += ["", f"## {vid}", "", "| Status | Territory | Title | Tags | Thumbnail | Tests | Sid said | Why (agent) |", "|---|---|---|---|---|---|---|---|"]
        for c in [c for c in cands if c["video"] == vid]:
            said = '"%s"' % c["sid_said"] if c.get("sid_said") else ""
            won = " (won %s)" % ",".join(c["won"]) if c.get("won") else ""
            L.append(f"| {c['status']}{won} | {c.get('territory') or ''} | {c['title']} | {', '.join(c.get('tags', []))} | {c.get('thumbnail') or ''} | {','.join(c.get('tests', []))} | {said} | {c.get('why') or ''} |")
        for t in [t for t in tests if t["video"] == vid]:
            L.append(f"\nTest **{t['test']}** ({t['kind']}, constant {t.get('constant')}, {t['status']}): " + " / ".join(t["variants"]))
        for r in [r for r in results if r["video"] == vid]:
            L.append(f"\nResult **{r['test']}**: {r['winner']} (share {r['share']}). {r.get('note') or ''}")
    L += ["", "## Swipe file: top 40 by multiple", "", "| Multiple | Views | Channel | Title | Tags | Source |", "|---|---|---|---|---|---|"]
    for s in sorted([s for s in swipe if s.get("multiple") is not None], key=lambda s: -s["multiple"])[:40]:
        L.append(f"| {s['multiple']} | {s.get('views') or ''} | {s.get('channel') or ''} | {s['title']} | {', '.join(s.get('tags', []))} | {s.get('source')} |")
    open(os.path.join(bdir, "catalog.md"), "w").write("\n".join(L) + "\n")
    print("catalog:", len(cands), "candidates,", len(swipe), "swipe,", len(tests), "tests")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("add"); s.add_argument("video"); s.add_argument("title"); s.add_argument("--territory", choices=TERRITORIES, required=True)
    s.add_argument("--proof", required=True); s.add_argument("--thumbnail"); s.add_argument("--source", default="agent", choices=["agent", "sid", "research", "history"]); s.add_argument("--note")
    s = sp.add_parser("decide"); s.add_argument("video"); s.add_argument("title"); s.add_argument("--verdict", choices=["pick", "maybe", "reject", "reserve"], required=True)
    s.add_argument("--sid-said", required=True); s.add_argument("--note")
    s = sp.add_parser("drop"); s.add_argument("video"); s.add_argument("title"); s.add_argument("--reason", required=True)
    s = sp.add_parser("test"); s.add_argument("video"); s.add_argument("--name", required=True); s.add_argument("--kind", choices=["title", "thumbnail", "pair"], required=True)
    s.add_argument("--variants", nargs="+", required=True); s.add_argument("--constant"); s.add_argument("--note")
    s = sp.add_parser("result"); s.add_argument("video"); s.add_argument("--test", required=True); s.add_argument("--winner", required=True); s.add_argument("--share", type=float); s.add_argument("--note")
    s = sp.add_parser("checkpoint"); s.add_argument("video"); s.add_argument("--at", dest="at_", choices=["24h", "7d", "28d"], required=True); s.add_argument("--title", required=True)
    s.add_argument("--ctr", type=float); s.add_argument("--views", type=int); s.add_argument("--avd", type=float); s.add_argument("--note")
    s = sp.add_parser("swipe"); s.add_argument("title"); s.add_argument("--channel", required=True); s.add_argument("--views", type=int); s.add_argument("--multiple", type=float)
    s.add_argument("--source", default="youtube-search"); s.add_argument("--query"); s.add_argument("--topic"); s.add_argument("--age")
    s = sp.add_parser("swipe-tsv"); s.add_argument("file"); s.add_argument("--channel", required=True); s.add_argument("--topic")
    s = sp.add_parser("patterns"); s.add_argument("--topic")
    s = sp.add_parser("status"); s.add_argument("video")
    sp.add_parser("catalog")
    a = p.parse_args()
    {"add": c_add, "decide": c_decide, "drop": c_drop, "test": c_test, "result": c_result, "checkpoint": c_checkpoint, "swipe": c_swipe,
     "swipe-tsv": c_swipe_tsv, "patterns": c_patterns, "status": c_status, "catalog": c_catalog}[a.cmd](a)


if __name__ == "__main__":
    main()
