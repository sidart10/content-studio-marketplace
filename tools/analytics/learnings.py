#!/usr/bin/env python3
"""Learnings bank: what the channel learned and where each lesson now lives. Follows the bank contract
(studio-plugin/references/bank-contract.md): an append-only history.jsonl is the source of truth; catalog.md,
catalog.json and learnings.db are generated from it.

Two kinds of entry, one log:
- A learning from results (a checkpoint, a Test & Compare winner, a bank pattern): proposed with its evidence, then
  approved or rejected by Sid in his exact words, then applied to the file that owns the rule. Nothing changes a rule
  until Sid approves (measure-video-performance, "No automatic application of Editorial Learnings").
- A fold: Sid corrected something, the correction was written as a memory note, and its rule was folded into the
  owning taste file or skill (AGENTS.md, "When instructions conflict"). A fold records the note and file hashes, so
  `python3 -m tools.workspace.workspace_status` `memory_drift` stops listing that pair until the note changes again. Sid's correction is
  already his decision; the note holds his words.

Standard library only. Run from the workspace root:

  L=tools.analytics.learnings
  python3 -m $L propose "Hypothesis in one sentence" --evidence <checkpoint-id|bank-event|path> [--evidence ...] \
        --target <skill-name|file path> [--applies-to write-short-script ...] [--source checkpoint|ab-result|bank-pattern|sid-note]
  python3 -m $L decide <learning> --verdict approve|reject --sid-said "his exact words" [--note ...]
  python3 -m $L apply <learning> --file <changed file> --change "what changed"        # only after approve
  python3 -m $L fold --note <memory-note.md> --file <rule file> [--file ...] --rule "the rule, one line" [--unchanged]
  python3 -m $L applicable --skill <skill-name>          # approved, applied learnings and folds a skill should read
  python3 -m $L list [--status proposed|approved|rejected|applied]
  python3 -m $L show <learning>
  python3 -m $L catalog                                  # regenerate catalog.md, catalog.json, learnings.db
  python3 -m $L --self-test
"""
import argparse, hashlib, json, os, re, shutil, sqlite3, sys, tempfile
from pathlib import Path

from tools.shared.paths import repo_root
from tools.shared.workspace_layout import resolve_layout

SOURCES = ["checkpoint", "ab-result", "bank-pattern", "sid-note"]


def _root_str() -> str:
    layout = resolve_layout()
    if layout.mode == "split":
        return str(layout.workspace_root)
    return str(repo_root())


def _bank_dir() -> str:
    override = os.environ.get("LEARNINGS_DIR")
    if override:
        return override
    return str(resolve_layout().banks_dir / "learnings")


def _memory_dir() -> str:
    override = os.environ.get("LEARNINGS_MEMORY_DIR")
    if override:
        return override
    root_s = _root_str()
    return str(Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
               / "projects" / root_s.replace("/", "-") / "memory")   # a non-default Claude profile keeps its own


def __getattr__(name: str):
    if name == "ROOT":
        return _root_str()
    if name == "BANK":
        return _bank_dir()
    if name == "MEMORY":
        return _memory_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

from tools.shared.io import now_local_seconds as now  # noqa: E402


def history():
    return os.path.join(_bank_dir(), "history.jsonl")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def rel(path):
    root_s = _root_str()
    p = os.path.realpath(path if os.path.isabs(path) else os.path.join(root_s, path))
    return os.path.relpath(p, root_s) if p.startswith(root_s + os.sep) else p


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return "-".join(s.split("-")[:8]) or "learning"


def load():
    if not os.path.exists(history()):
        return []
    return [json.loads(l) for l in open(history(), encoding="utf-8") if l.strip()]


def append(ev):
    os.makedirs(_bank_dir(), exist_ok=True)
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
    items = {}
    folds = []
    for e in ev:
        if e["event"] == "learning":
            items[e["learning"]] = dict(learning=e["learning"], hypothesis=e["hypothesis"], evidence=e["evidence"], target=e["target"],
                                       applies_to=e.get("applies_to") or [], source=e["source"], proposed=e["at"], status="proposed",
                                       sid_said=None, applied=[], notes=[])
        elif e["event"] == "decision" and e["learning"] in items:
            i = items[e["learning"]]
            i["status"] = "approved" if e["verdict"] == "approve" else "rejected"
            i["sid_said"] = e["sid_said"]
        elif e["event"] == "apply" and e["learning"] in items:
            i = items[e["learning"]]
            i["status"] = "applied"
            i["applied"].append(dict(at=e["at"], file=e["file"], sha256=e["sha256"], change=e["change"]))
        elif e["event"] == "fold":
            folds.append(e)
    return ev, list(items.values()), folds


def need(learning):
    if learning not in {i["learning"] for i in state()[1]}:
        sys.exit(f"no learning '{learning}'; `list` shows the ids")


def c_propose(a):
    no_dash(a.hypothesis)
    if not a.evidence:
        sys.exit("a learning needs evidence (--evidence: a checkpoint id, a bank event or a file)")
    lid = a.id or slug(a.hypothesis)
    if lid in {i["learning"] for i in state()[1]}:
        sys.exit(f"already proposed: {lid}")
    append(dict(event="learning", learning=lid, hypothesis=a.hypothesis, evidence=a.evidence, target=a.target,
                applies_to=a.applies_to or [], source=a.source))
    print("proposed", lid, "(stays proposed until Sid decides)")


def c_decide(a):
    need(a.learning)
    if not (a.sid_said or "").strip():
        sys.exit("a decision needs Sid's exact words (--sid-said)")
    append(dict(event="decision", learning=a.learning, verdict=a.verdict, sid_said=a.sid_said, note=a.note))
    print(a.verdict, a.learning)


def c_apply(a):
    need(a.learning)
    i = next(i for i in state()[1] if i["learning"] == a.learning)
    if i["status"] not in ("approved", "applied"):
        sys.exit(f"{a.learning} is '{i['status']}': a learning changes a rule only after Sid approves it")
    f = rel(a.file)
    full = f if os.path.isabs(f) else os.path.join(_root_str(), f)
    if not os.path.isfile(full):
        sys.exit(f"no such file: {a.file}")
    append(dict(event="apply", learning=a.learning, file=f, sha256=sha(full), change=a.change))
    print("applied", a.learning, "->", f)


def c_fold(a):
    no_dash(a.rule)
    memory = _memory_dir()
    note = os.path.join(memory, os.path.basename(a.note) + ("" if a.note.endswith(".md") else ".md"))   # the note's name or file
    if not os.path.isfile(note):
        sys.exit(f"no memory note {os.path.basename(a.note)} in {memory}")
    files = []
    for f in a.file:
        r = rel(f)
        full = os.path.join(_root_str(), r) if not os.path.isabs(r) else r
        if not os.path.isfile(full):
            sys.exit(f"no such rule file: {f}")
        files.append(dict(file=r, sha256=sha(full)))
    append(dict(event="fold", note=os.path.basename(a.note), note_sha256=sha(note), files=files, rule=a.rule, changed=not a.unchanged))
    print("fold logged:", os.path.basename(a.note), "->", ", ".join(x["file"] for x in files))


def folded_pairs():
    """{(note, file)} confirmed by a fold whose note hash is still the note's current hash."""
    out = set()
    for e in state()[2]:
        note = os.path.join(_memory_dir(), e["note"])
        if os.path.isfile(note) and sha(note) == e["note_sha256"]:
            for x in e["files"]:
                out.add((e["note"], x["file"]))
    return out


def c_applicable(a):
    _, items, folds = state()
    rows = [i for i in items if i["status"] == "applied" and (a.skill in i["applies_to"] or a.skill in i["target"])]
    for i in rows:
        print(f"learning  {i['learning']}: {i['hypothesis']}  (Sid: \"{i['sid_said']}\")")
    seen = set()
    for e in reversed(folds):
        if any(f"skills/{a.skill}/" in x["file"] or x["file"].endswith(f"/{a.skill}") for x in e["files"]) or a.skill in e["rule"]:
            if e["note"] in seen:
                continue
            seen.add(e["note"])
            print(f"fold      {e['note']}: {e['rule']}")
    if not rows and not seen:
        print(f"nothing applied to {a.skill} yet")


def c_list(a):
    for i in state()[1]:
        if a.status and i["status"] != a.status:
            continue
        print(f"{i['status']:9s} {i['learning']}  -> {i['target']}")


def c_show(a):
    need(a.learning)
    print(json.dumps(next(i for i in state()[1] if i["learning"] == a.learning), indent=1, ensure_ascii=False))


def c_catalog(a):
    ev, items, folds = state()
    bank = _bank_dir()
    os.makedirs(bank, exist_ok=True)
    json.dump(dict(generated=now(), learnings=items, folds=folds), open(os.path.join(bank, "catalog.json"), "w", encoding="utf-8"),
              indent=1, ensure_ascii=False)
    db = os.path.join(bank, "learnings.db")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE events(at TEXT, event TEXT, ref TEXT, data TEXT)")
    con.executemany("INSERT INTO events VALUES (?,?,?,?)", [(e["at"], e["event"], e.get("learning") or e.get("note"), json.dumps(e, ensure_ascii=False)) for e in ev])
    con.execute("CREATE TABLE learnings(learning TEXT PRIMARY KEY, hypothesis TEXT, target TEXT, applies_to TEXT, source TEXT, status TEXT, sid_said TEXT, proposed TEXT)")
    con.executemany("INSERT INTO learnings VALUES (?,?,?,?,?,?,?,?)", [(i["learning"], i["hypothesis"], i["target"], ",".join(i["applies_to"]), i["source"],
                                                                        i["status"], i["sid_said"], i["proposed"]) for i in items])
    con.execute("CREATE TABLE folds(at TEXT, note TEXT, file TEXT, rule TEXT, changed INTEGER)")
    con.executemany("INSERT INTO folds VALUES (?,?,?,?,?)", [(e["at"], e["note"], x["file"], e["rule"], int(e.get("changed", True))) for e in folds for x in e["files"]])
    con.commit(); con.close()
    L = ["---", "type: catalog", "description: Generated by learnings.py catalog from history.jsonl. Do not edit by hand.", "---", "",
         "# Learnings catalog", "", f"Generated {now()}. {len(items)} learnings, {len(folds)} folds.", ""]
    for status in ("proposed", "approved", "applied", "rejected"):
        rows = [i for i in items if i["status"] == status]
        if rows:
            L += [f"## {status.capitalize()}", "", "| Learning | Hypothesis | Target | Sid said |", "|---|---|---|---|"]
            for i in rows:
                said = '"%s"' % i["sid_said"] if i["sid_said"] else ""
                L.append(f"| `{i['learning']}` | {i['hypothesis']} | {i['target']} | {said} |")
            L.append("")
    if folds:
        L += ["## Corrections folded into rule files", "", "| When | Memory note | Rule | Now lives in |", "|---|---|---|---|"]
        for e in folds:
            L.append(f"| {e['at'][:10]} | {e['note']} | {e['rule']} | {', '.join('`' + x['file'] + '`' for x in e['files'])} |")
    open(os.path.join(bank, "catalog.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("catalog:", len(items), "learnings,", len(folds), "folds")


def self_test():
    tmp = tempfile.mkdtemp(prefix="learnings-selftest-")
    bank, memory = os.path.join(tmp, "bank"), os.path.join(tmp, "memory")
    os.environ["LEARNINGS_DIR"], os.environ["LEARNINGS_MEMORY_DIR"] = bank, memory
    os.makedirs(memory)
    rule = os.path.join(tmp, "rule.md"); open(rule, "w").write("rule v1\n")
    note = os.path.join(memory, "a-note.md"); open(note, "w").write("note v1\n")
    checks = {}

    def run(fn, **kw):
        try:
            fn(argparse.Namespace(**kw)); return True
        except SystemExit:
            return False
    try:
        checks["propose_needs_evidence"] = not run(c_propose, hypothesis="x", evidence=[], target="t", applies_to=None, source="checkpoint", id=None)
        checks["propose_ok"] = run(c_propose, hypothesis="Result hooks hold better", evidence=["cp-1"], target="write-short-script",
                                   applies_to=["write-short-script"], source="checkpoint", id=None)
        lid = state()[1][0]["learning"]
        checks["apply_refused_before_approval"] = not run(c_apply, learning=lid, file=rule, change="c")
        checks["decide_needs_words"] = not run(c_decide, learning=lid, verdict="approve", sid_said="  ", note=None)
        checks["decide_ok"] = run(c_decide, learning=lid, verdict="approve", sid_said="yes do that", note=None)
        checks["apply_ok"] = run(c_apply, learning=lid, file=rule, change="added rule")
        checks["fold_ok"] = run(c_fold, note="a-note.md", file=[rule], rule="the rule", unchanged=False)
        checks["fold_pair_current"] = ("a-note.md", rel(rule)) in folded_pairs()
        open(note, "w").write("note v2\n")
        checks["fold_pair_expires_when_note_changes"] = ("a-note.md", rel(rule)) not in folded_pairs()
        checks["catalog_ok"] = run(c_catalog) and os.path.isfile(os.path.join(bank, "catalog.md"))
    finally:
        os.environ.pop("LEARNINGS_DIR", None)
        os.environ.pop("LEARNINGS_MEMORY_DIR", None)
        shutil.rmtree(tmp)
    ok = all(checks.values())
    print(json.dumps({"passed": ok, "checks": checks}))
    return 0 if ok else 1


def main():
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("propose"); s.add_argument("hypothesis"); s.add_argument("--evidence", action="append", required=True)
    s.add_argument("--target", required=True); s.add_argument("--applies-to", action="append"); s.add_argument("--source", choices=SOURCES, default="checkpoint")
    s.add_argument("--id")
    s = sp.add_parser("decide"); s.add_argument("learning"); s.add_argument("--verdict", choices=["approve", "reject"], required=True)
    s.add_argument("--sid-said", required=True); s.add_argument("--note")
    s = sp.add_parser("apply"); s.add_argument("learning"); s.add_argument("--file", required=True); s.add_argument("--change", required=True)
    s = sp.add_parser("fold"); s.add_argument("--note", required=True); s.add_argument("--file", action="append", required=True)
    s.add_argument("--rule", required=True); s.add_argument("--unchanged", action="store_true", help="the file already said it; confirm only")
    s = sp.add_parser("applicable"); s.add_argument("--skill", required=True)
    s = sp.add_parser("list"); s.add_argument("--status")
    s = sp.add_parser("show"); s.add_argument("learning")
    sp.add_parser("catalog")
    a = p.parse_args()
    {"propose": c_propose, "decide": c_decide, "apply": c_apply, "fold": c_fold, "applicable": c_applicable, "list": c_list,
     "show": c_show, "catalog": c_catalog}[a.cmd](a)


if __name__ == "__main__":
    main()
