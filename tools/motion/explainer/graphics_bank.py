#!/usr/bin/env python3
"""Graphics bank: every motion page, pop, overlay and end screen made for a video, each version, Sid's notes in his
own words, where it landed in the edit, what was cut, what got reused or promoted to the shared media library, and how
retention moved while it was on screen. Follows the bank contract (studio-plugin/references/bank-contract.md):
history.jsonl is the source of truth; catalog.md, catalog.json and graphics-bank.db are generated from it.

Motion-system pieces (a route map, a title card, a styleframe board) also carry their form, style pack and the files
behind them: the motion spec, the code that draws it and the contact sheet Sid judged. `verdict` records Sid's decision
on a piece in his exact words; `find --form --style` returns those files and the latest verdict, approved pieces first,
so the next piece of the same form starts from an approved example and knows the rejects.

Standard library only. Run from the workspace root:

  G=tools/motion/explainer/graphics_bank.py
  python3 $G add <VID> <item> --kind page|pop|overlay|end-screen|diagram|capture|proof|graphic --beat "what's said" --source <dir> [--tags a,b] [--note ...]
                 [--form route-map] [--style vlog-family-v1-16x9] [--spec <spec.json>] [--code <file>] [--sheet <contact sheet>]
  python3 $G version <VID> <item> --render <file> [--note "what changed"] [--from-history <folder>] [--spec ...] [--code ...] [--sheet ...]
  python3 $G feedback <VID> <item> --verdict approve|revise|reject|note --sid-said "his exact words" [--at-time 2:56]
  python3 $G verdict <VID> <item> --verdict approved|rejected|revise --sid-said "his exact words" [--version N] [--note ...]   # or <VID>/<item>
  python3 $G note <VID> <item> --text "agent observation" --source <file or check>      # never Sid's words
  python3 $G place <VID> <item> --timeline "EDIT v21" --start 394.66 --dur 5.1 [--master <file>]
  python3 $G cut <VID> <item> --reason "..." [--sid-said "..."]
  python3 $G reuse <VID> <item> --in <other VID> [--note ...]
  python3 $G promote <VID> <item> --library-id ytlib-motion-... --sid-said "his exact words"
  python3 $G retention <VID> <item> --checkpoint 7d|28d --delta -0.03 [--note "retention change across the item's window"]
  python3 $G swipe <ref-id> --title "..." --source <url or file> --tags a,b [--note ...]   # outside style references; tag form:<form> for motion

  The library (numbered reusable templates) and pitches (ideas only, from the gap scan; nothing is built before Sid picks):
  python3 $G template --name "Proof card" --use-for "when a claim needs its receipt on screen" --from <VID>/<item>[,<VID>/<item>]
                 [--form ...] [--style ...] [--props label,value] [--preview <poster or loop>] [--from-pitch P001] --sid-said "his exact words"
  python3 $G retire G03 --sid-said "his exact words"                                      # numbers are never reused
  python3 $G library [--all] [--json]
  python3 $G add <VID> <item> ... --template G03                                          # a piece made from a template: counts as a use
  python3 $G pitch <VID> --cut v21 --from-json pitches.json [--source <graphics-gaps-v21.md>]   # written by make-motion-graphics' gap_scan.py
  python3 $G pitch library-audit --cut audit-2026-10-18 --kind audit --from-json candidates.json   # library candidates (name, idea, reuse, from_items, why_new)
  python3 $G decide P001 --verdict approve|pass|note --sid-said "his note, or the button he pressed"
  python3 $G pitches [--video <VID>] [--status pitched|approved|passed|built] [--json]
  python3 $G find "<beat>" --library [--semantic] [--json]                                # active templates only

  python3 $G patterns
  python3 $G find ["<beat or idea>"] [--form route-map] [--style <pack>] [--semantic] [--limit 10] [--json]
  python3 $G status <VID>
  python3 $G catalog
  python3 $G --self-test                                                                  # temp bank, never the real one

feedback vs verdict: `feedback` is a note on a piece at a point in the video (approve, revise, reject, note). `verdict` is
Sid's decision on a motion-system piece or one of its versions (approved, rejected, revise); it sets the item's status,
orders `find`, and is what the motion critic's agreement is measured against. Both need his exact words.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout

import argparse, contextlib, hashlib, io, json, os, re, shutil, sqlite3, statistics, sys, tempfile
from pathlib import Path

ROOT = os.fspath(engine_root())
BANK: str | None = None  # optional override for tests and callers; None resolves dynamically via workspace_layout
KINDS = ["page", "pop", "overlay", "end-screen", "diagram", "capture", "proof", "graphic"]
VERDICTS = ["approved", "rejected", "revise"]
FILES = ("spec", "code", "sheet")
FORM_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TEMPLATE_RE = re.compile(r"^G\d{2,}$")
PITCH_RE = re.compile(r"^P\d{3,}$")
DECISIONS = ["approve", "pass", "note"]
PITCH_FIELDS = ("name", "line", "line_at", "idea", "reuse", "closest", "why_new")
AUDIT_FIELDS = ("name", "idea", "reuse", "from_items", "why_new")  # library-audit candidates: pieces we keep rebuilding


_PLUGIN_DIR = os.path.join(ROOT, "studio-plugin")
if os.path.isdir(_PLUGIN_DIR):
    sys.path.insert(0, _PLUGIN_DIR)  # studio-plugin root, for lib/ when present
sys.path.insert(0, str(ROOT))
from tools.shared.io import now_local_seconds as now  # noqa: E402
try:
    from tools.shared import semantic  # noqa: E402
except (ImportError, ModuleNotFoundError):
    semantic = None
_SEMANTIC_UNAVAILABLE = "semantic search unavailable (optional local embedding module not installed); using keyword search"


def _bank_dir() -> str:
    if BANK is not None:
        return os.fspath(BANK)
    return os.environ.get("GRAPHICS_BANK_DIR") or os.fspath(resolve_layout().banks_dir / "graphics-bank")


def _styles_dir() -> str:
    return os.fspath(resolve_layout().brand_dir / "styles")


def history():
    return os.path.join(_bank_dir(), "history.jsonl")


def sha(path):
    p = path if os.path.isabs(path) else os.path.join(ROOT, path)
    if not os.path.isfile(p):
        return None
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load():
    return [json.loads(l) for l in open(history()) if l.strip()] if os.path.exists(history()) else []


def append(ev):
    os.makedirs(_bank_dir(), exist_ok=True)
    ev = {"at": now(), **ev}
    with open(history(), "a") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def items():
    return {(e["video"], e["item"]) for e in load() if e["event"] == "item"}


def need(video, item):
    if (video, item) not in items():
        sys.exit(f"{item} is not in the bank for {video}; add it first")


def record(path, flag):
    """A spec, code or sheet file: it must exist. Kept workspace-relative when it sits in the workspace, with a checksum."""
    cands = [path] if os.path.isabs(path) else [os.path.join(ROOT, path), os.path.abspath(path)]
    p = next((c for c in cands if os.path.isfile(c)), None)
    if not p:
        sys.exit(f"{flag} {path}: no such file (paths are relative to the workspace root)")
    p = os.path.realpath(p)
    return (os.path.relpath(p, ROOT) if p.startswith(ROOT + os.sep) else p), sha(p)


def motion_fields(a):
    """Optional form, style pack and spec/code/sheet files, checked before anything is written."""
    out = {}
    form = getattr(a, "form", None)
    if form:
        if not FORM_RE.match(form):
            sys.exit(f"--form {form}: use the recipe name in lower-case kebab form, e.g. route-map, kinetic-number")
        out["form"] = form
    style = getattr(a, "style", None)
    if style:
        styles_dir = _styles_dir()
        if style.startswith("_") or not os.path.isdir(os.path.join(styles_dir, style)):
            sys.exit(f"--style {style}: no style pack at {os.path.join(styles_dir, style)}")
        out["style"] = style
    for k in FILES:
        v = getattr(a, k, None)
        if v:
            out[k], out[k + "_sha256"] = record(v, "--" + k)
    return out


def split_id(video, item):
    if item:
        return video, item
    if "/" in video:
        return tuple(video.split("/", 1))
    sys.exit("give <VID> <item> or <VID>/<item>")


# ---------- commands
def c_add(a):
    if (a.video, a.item) in items():
        sys.exit(f"already in the bank: {a.video} {a.item}")
    extra = motion_fields(a)
    tpl = getattr(a, "template", None)
    if tpl:
        if tpl not in active_templates():
            sys.exit(f"--template {tpl}: not an active template in the library (see `library`)")
        extra["template"] = tpl
    append(dict(event="item", video=a.video, item=a.item, kind=a.kind, beat=a.beat, source=a.source,
                tags=[t.strip() for t in (a.tags or "").split(",") if t.strip()], note=a.note, **extra))
    print("added", a.video, a.item)


def c_version(a):
    need(a.video, a.item)
    extra = motion_fields(a)
    n = sum(1 for e in load() if e["event"] == "version" and e["video"] == a.video and e["item"] == a.item) + 1
    append(dict(event="version", video=a.video, item=a.item, n=n, render=a.render, sha256=sha(a.render) if a.render else None,
                from_history=a.from_history, note=a.note, **extra))
    print("version", n, a.item)


def c_feedback(a):
    need(a.video, a.item)
    if not a.sid_said:
        sys.exit("feedback needs Sid's exact words (--sid-said); use `note` for agent observations")
    append(dict(event="feedback", video=a.video, item=a.item, verdict=a.verdict, sid_said=a.sid_said, at_time=a.at_time))
    print("feedback", a.verdict, a.item)


def c_verdict(a):
    video, item = split_id(a.video, a.item)
    need(video, item)
    said = (a.sid_said or "").strip()
    if not said:
        sys.exit("a verdict needs Sid's exact words (--sid-said); use `note` for agent observations")
    if a.version is not None:
        n = sum(1 for e in load() if e["event"] == "version" and e["video"] == video and e["item"] == item)
        if not 1 <= a.version <= n:
            sys.exit(f"{item} has {n} logged version(s); log it with `version` first, or drop --version")
    append(dict(event="verdict", video=video, item=item, verdict=a.verdict, sid_said=said, version=a.version, note=a.note))
    print("verdict", a.verdict, item + (f" v{a.version}" if a.version else ""))


def c_note(a):
    need(a.video, a.item)
    append(dict(event="note", video=a.video, item=a.item, text=a.text, source=a.source))
    print("note", a.item)


def c_place(a):
    need(a.video, a.item)
    append(dict(event="placement", video=a.video, item=a.item, timeline=a.timeline, start=a.start, dur=a.dur, master=a.master))
    print("placed", a.item, a.timeline, a.start)


def c_cut(a):
    need(a.video, a.item)
    append(dict(event="cut", video=a.video, item=a.item, reason=a.reason, sid_said=a.sid_said))
    print("cut", a.item)


def c_reuse(a):
    need(a.video, a.item)
    append(dict(event="reuse", video=a.video, item=a.item, in_video=a.in_, note=a.note))
    print("reuse", a.item, "->", a.in_)


def c_promote(a):
    need(a.video, a.item)
    if not a.sid_said:
        sys.exit("promotion to the shared library needs Sid's exact words (--sid-said)")
    append(dict(event="promote", video=a.video, item=a.item, library_id=a.library_id, sid_said=a.sid_said))
    print("promote", a.item, "->", a.library_id, "(copy the master with produce-video-assets' manage_media_library.py)")


def c_retention(a):
    need(a.video, a.item)
    append(dict(event="retention", video=a.video, item=a.item, checkpoint=a.checkpoint, delta=a.delta, note=a.note))
    print("retention", a.item, a.checkpoint, a.delta)


def c_swipe(a):
    if any(e["event"] == "swipe" and e["ref"] == a.ref for e in load()):
        print("already in swipe:", a.ref); return
    append(dict(event="swipe", ref=a.ref, title=a.title, source=a.source, tags=[t.strip() for t in a.tags.split(",") if t.strip()], note=a.note))
    print("swipe", a.ref)


# ---------- the library (numbered templates) and pitches
def templates():
    """Template id -> its event, with `retired` set; in number order."""
    out = {}
    for e in load():
        if e["event"] == "template":
            out[e["template"]] = dict(e, retired=None)
        elif e["event"] == "template-retire" and e["template"] in out:
            out[e["template"]]["retired"] = e
    return dict(sorted(out.items(), key=lambda kv: int(kv[0][1:])))


def active_templates():
    return {k: t for k, t in templates().items() if not t["retired"]}


def pitch_ids():
    return [e["pitch"] for e in load() if e["event"] == "pitch"]


def c_template(a):
    said = (a.sid_said or "").strip()
    if not said:
        sys.exit("a template joins the library only on Sid's say-so (--sid-said, his exact words)")
    if not a.use_for.strip():
        sys.exit("--use-for: one line on when to use it")
    have = items()
    src = [s.strip() for s in a.from_.split(",") if s.strip()]
    for s in src:
        if "/" not in s or tuple(s.split("/", 1)) not in have:
            sys.exit(f"--from {s}: not an item in the bank (give <VID>/<item>)")
    if a.from_pitch:
        if a.from_pitch not in pitch_ids():
            sys.exit(f"--from-pitch {a.from_pitch}: no such pitch")
        if any(t.get("from_pitch") == a.from_pitch for t in templates().values()):
            sys.exit(f"{a.from_pitch} is already built as a template")
    extra = motion_fields(a)
    if a.preview:
        extra["preview"], extra["preview_sha256"] = record(a.preview, "--preview")
    n = max([int(k[1:]) for k in templates()] or [0]) + 1  # never reuse a number, retired ones included
    tid = f"G{n:02d}"
    append(dict(event="template", template=tid, name=a.name.strip(), use_for=a.use_for.strip(), from_items=src,
                props=[p.strip() for p in (a.props or "").split(",") if p.strip()], from_pitch=a.from_pitch, sid_said=said, **extra))
    print(tid, a.name)


def c_retire(a):
    t = templates().get(a.template)
    if not t:
        sys.exit(f"{a.template}: no such template")
    if t["retired"]:
        sys.exit(f"{a.template} is already retired")
    if not (a.sid_said or "").strip():
        sys.exit("retiring a template needs Sid's exact words (--sid-said)")
    append(dict(event="template-retire", template=a.template, sid_said=a.sid_said.strip()))
    print("retired", a.template, "(its number is never reused)")


def check_candidate(p, have):
    """One library-audit candidate: a reusable piece we keep rebuilding, named from real bank items."""
    miss = [k for k in AUDIT_FIELDS if k not in p]
    if miss:
        return f"missing {', '.join(miss)}"
    for k in ("name", "idea", "reuse", "why_new"):
        if not isinstance(p[k], str) or not p[k].strip():
            return f"{k} must be non-empty text"
    if not isinstance(p["from_items"], list) or not p["from_items"]:
        return "from_items: list the <VID>/<item> pieces it is made from"
    bad = [s for s in p["from_items"] if not isinstance(s, str) or "/" not in s or tuple(s.split("/", 1)) not in have]
    return f"from_items not in the bank: {', '.join(map(str, bad))}" if bad else None


def check_pitch(p, active):
    """One pitch from the gap scan: every field present, the line quoted, closest templates named with why they fall short."""
    miss = [k for k in PITCH_FIELDS if k not in p]
    if miss:
        return f"missing {', '.join(miss)}"
    for k in ("name", "line", "idea", "reuse", "why_new"):
        if not isinstance(p[k], str) or not p[k].strip():
            return f"{k} must be non-empty text"
    if not isinstance(p["line_at"], (int, float)) or p["line_at"] < 0:
        return "line_at must be the line's start in seconds on the cut"
    if not isinstance(p["closest"], list):
        return "closest must be a list of {template, falls_short}"
    if active and not p["closest"]:
        return "name the closest template(s) in the library and why each falls short"
    for c in p["closest"]:
        if not isinstance(c, dict) or c.get("template") not in active or not (c.get("falls_short") or "").strip():
            return f"closest entry {c!r}: needs an active template id and why it falls short"
    return None


def c_pitch(a):
    try:
        data = json.load(open(a.from_json))
    except (OSError, ValueError) as e:
        sys.exit(f"--from-json {a.from_json}: {e}")
    data = data.get("pitches", data) if isinstance(data, dict) else data
    if not isinstance(data, list) or not data:
        sys.exit("--from-json: give a list of pitches (or {\"pitches\": [...]})")
    kind = getattr(a, "kind", None) or "gap"
    active, have = active_templates(), items()
    check, fields = (lambda p: check_candidate(p, have), AUDIT_FIELDS) if kind == "audit" else (lambda p: check_pitch(p, active), PITCH_FIELDS)
    errs = [f"pitch {i + 1} ({p.get('name', '?') if isinstance(p, dict) else '?'}): {err}"
            for i, p in enumerate(data) for err in [check(p) if isinstance(p, dict) else "not an object"] if err]
    if errs:
        sys.exit("refused, nothing written:\n  " + "\n  ".join(errs))
    n = max([int(i[1:]) for i in pitch_ids()] or [0])
    for p in data:
        n += 1
        append(dict(event="pitch", pitch=f"P{n:03d}", kind=kind, video=a.video, cut=a.cut, source=a.source,
                    **{k: (p[k].strip() if isinstance(p[k], str) else p[k]) for k in fields},
                    **{k: p[k] for k in ("form", "style", "props") if p.get(k)}))
        print(f"P{n:03d}", p["name"])


def c_decide(a):
    if a.pitch not in pitch_ids():
        sys.exit(f"{a.pitch}: no such pitch")
    said = (a.sid_said or "").strip()
    if not said:
        sys.exit("a decision needs Sid's exact words, or the button he pressed (--sid-said)")
    append(dict(event="pitch-decision", pitch=a.pitch, verdict=a.verdict, sid_said=said, rev=a.rev))
    print("decision", a.verdict, a.pitch)


def pitch_state(ev=None):
    """Pitches with their decisions and status: pitched, approved or passed (Sid's latest approve/pass), built (Gnn)."""
    ev = ev if ev is not None else load()
    ps = {}
    for e in ev:
        if e["event"] == "pitch":
            ps[e["pitch"]] = dict(e, decisions=[], built=None)
        elif e["event"] == "pitch-decision" and e["pitch"] in ps:
            ps[e["pitch"]]["decisions"].append(e)
        elif e["event"] == "template" and e.get("from_pitch") in ps:
            ps[e["from_pitch"]]["built"] = e["template"]
    for p in ps.values():
        d = [x for x in p["decisions"] if x["verdict"] in ("approve", "pass")]
        p["status"] = f"built ({p['built']})" if p["built"] else {"approve": "approved", "pass": "passed"}[d[-1]["verdict"]] if d else "pitched"
    return list(ps.values())


def template_state(its=None):
    """Templates with their uses: pieces added with --template, plus reuse events on the pieces they came from."""
    its = its if its is not None else state()[1]
    out = []
    for tid, t in templates().items():
        uses = [f"{c['video']}/{c['item']}" for c in its if c.get("template") == tid]
        uses += [f"{r['in_video']} (reuse of {c['item']})" for c in its if f"{c['video']}/{c['item']}" in t["from_items"] for r in c["reuse"]]
        out.append(dict(t, uses=uses, status="retired" if t["retired"] else "active"))
    return out


def c_library(a):
    rows = [t for t in template_state() if a.all or t["status"] == "active"]
    if a.json:
        print(json.dumps(rows, indent=1, ensure_ascii=False)); return
    if not rows:
        print("the library is empty: templates join with `template ... --sid-said`"); return
    for t in rows:
        print(f"{t['template']:5s} {t['name']:28s} {t['status']:7s} uses:{len(t['uses']):<3d} {t['use_for'][:70]}")


def c_pitches(a):
    rows = [p for p in pitch_state() if (not a.video or p["video"] == a.video) and (not a.status or p["status"].split()[0] == a.status)]
    if a.json:
        print(json.dumps(rows, indent=1, ensure_ascii=False)); return
    for p in rows:
        where = f"@{when(p)}  \"{p['line'][:60]}\"" if p.get("kind", "gap") == "gap" else f"from {', '.join(p['from_items'][:3])}"
        print(f"{p['pitch']} {p.get('kind', 'gap'):5s} {p['status']:12s} {p['video']} {p.get('cut') or ''} {p['name']}  {where}")
    print(len(rows), "pitch(es)")


def paths(c):
    """The spec, code and sheet behind an item: the latest version that names one, else the item's own."""
    out = {}
    for k in FILES:
        v = next((e for e in reversed(c["versions"]) if e.get(k)), None)
        out[k] = v[k] if v else c.get(k)
    return out


def state():
    ev = load()
    it, swipe = {}, []
    for e in ev:
        if e["event"] == "swipe":
            swipe.append(e); continue
        k = (e.get("video"), e.get("item"))
        if e["event"] == "item":
            it[k] = dict(e, versions=[], feedback=[], verdicts=[], notes=[], placements=[], cut=None, reuse=[], promoted=None, retention=[],
                         last_sid_said=None)
            continue
        if k not in it:
            continue
        c = it[k]
        {"version": lambda: c["versions"].append(e), "feedback": lambda: c["feedback"].append(e), "note": lambda: c["notes"].append(e),
         "verdict": lambda: c["verdicts"].append(e),
         "placement": lambda: c["placements"].append(e), "cut": lambda: c.__setitem__("cut", e), "reuse": lambda: c["reuse"].append(e),
         "promote": lambda: c.__setitem__("promoted", e), "retention": lambda: c["retention"].append(e)}.get(e["event"], lambda: None)()
        if e["event"] in ("feedback", "verdict") and e.get("sid_said"):
            c["last_sid_said"] = e["sid_said"]
        if e["event"] == "verdict" or (e["event"] == "feedback" and e["verdict"] == "reject"):
            c["_decision"] = e  # in log order: a later verdict outranks an earlier rejection, and the reverse
    for c in it.values():
        last_place = c["placements"][-1]["at"] if c["placements"] else ""
        d = c.pop("_decision", None)
        if c["promoted"]:
            c["status"] = "promoted"
        elif c["cut"] and c["cut"]["at"] > last_place:
            c["status"] = "cut"
        elif c["placements"]:
            c["status"] = "in-edit"
        elif d and d["event"] == "verdict":
            c["status"] = {"approved": "approved", "rejected": "rejected", "revise": "revising"}[d["verdict"]]
        elif d:
            c["status"] = "rejected"
        else:
            c["status"] = "made"
        c["revisions_asked"] = sum(1 for f in c["feedback"] if f["verdict"] == "revise") + sum(1 for v in c["verdicts"] if v["verdict"] == "revise")
        c["latest_verdict"] = c["verdicts"][-1] if c["verdicts"] else None
        c["paths"] = paths(c)
    return ev, list(it.values()), swipe


def labels(c):
    """Tags plus the computed kind:, form: and style: labels the patterns table groups by."""
    return set(c["tags"]) | {"kind:" + c["kind"]} | {f"{k}:{c[k]}" for k in ("form", "style") if c.get(k)}


def pattern_rows(its):
    rows = []
    for t in sorted({t for c in its for t in labels(c)}):
        g = [c for c in its if t in labels(c)]
        ret = [r["delta"] for c in g for r in c["retention"] if r.get("delta") is not None]
        rows.append(dict(tag=t, items=len(g), in_edit=sum(c["status"] in ("in-edit", "promoted") for c in g),
                         cut=sum(c["status"] == "cut" for c in g), avg_versions=round(statistics.mean([len(c["versions"]) for c in g]), 1),
                         revisions_asked=sum(c["revisions_asked"] for c in g), reused=sum(len(c["reuse"]) for c in g),
                         promoted=sum(1 for c in g if c["promoted"]), retention_median=round(statistics.median(ret), 3) if ret else None))
    return rows


def c_patterns(a):
    _, its, _ = state()
    print(f"{'tag':22s} {'items':>5s} {'in edit':>7s} {'cut':>4s} {'avg ver':>7s} {'revise':>6s} {'reused':>6s} {'retention':>9s}")
    for r in pattern_rows(its):
        print(f"{r['tag']:22s} {r['items']:5d} {r['in_edit']:7d} {r['cut']:4d} {r['avg_versions']:7} {r['revisions_asked']:6d} {r['reused']:6d} {str(r['retention_median']):>9s}")


def tier(key, rec):
    """find order: approved pieces first, rejected last (kept, as references to avoid); everything else between."""
    v = None if key.startswith("swipe/") else rec.get("latest_verdict")
    return {"approved": 0, "rejected": 2}.get(v["verdict"], 1) if v else 1


def c_find(a):
    """Past graphics (and swipe references) for a beat, form or style: by meaning with --semantic, else every word must match."""
    text, form, style = (a.text or "").strip(), (a.form or "").lower(), (a.style or "").lower()
    if not (text or form or style):
        sys.exit("give a beat or idea, --form or --style")
    if getattr(a, "library", False):
        return find_library(a, text, form, style)
    _, its, swipe = state()

    def keep_item(c):
        return (not form or (c.get("form") or "").lower() == form) and (not style or (c.get("style") or "").lower() == style)

    def keep_swipe(w):
        tags = {t.lower() for t in w.get("tags") or []}
        return (not form or form in tags or "form:" + form in tags) and (not style or style in tags or "style:" + style in tags)

    docs = {f"{c['video']}/{c['item']}": (" ".join([c.get("beat") or "", c["kind"], " ".join(c["tags"]), c.get("note") or ""]
                                                   + [c[k] for k in ("form", "style") if c.get(k)]), c)
            for c in its if keep_item(c)}
    docs.update({f"swipe/{w['ref']}": (" ".join([w.get("title") or "", " ".join(w.get("tags") or []), w.get("note") or ""]), w)
                 for w in swipe if keep_swipe(w)})
    ranked = semantic.rank(text, [(k, t) for k, (t, _) in docs.items()], "graphics-bank") if a.semantic and text and semantic is not None else None
    if a.semantic and text and ranked is None:
        print(semantic.NOTE if semantic is not None else _SEMANTIC_UNAVAILABLE, file=sys.stderr if a.json else sys.stdout)
    if ranked is None:
        words = text.lower().split()
        ranked = [(k, None) for k, (t, _) in docs.items() if all(w in t.lower() for w in words)]
    if ranked and ranked[0][1] is not None:  # by meaning: rank() scores every doc, so cut to the relevant ones first
        ranked = ranked[:max(3 * a.limit, 10)]
    ranked = sorted(ranked, key=lambda ks: tier(ks[0], docs[ks[0]][1]))  # stable: keeps meaning/keyword order within a tier
    mode = "by meaning" if ranked and ranked[0][1] is not None else "keyword"
    if a.json:
        out = []
        for key, score in ranked[:a.limit]:
            rec = docs[key][1]
            if key.startswith("swipe/"):
                out.append(dict(key=key, type="swipe", ref=rec["ref"], title=rec.get("title"), tags=rec.get("tags") or [],
                                source=rec.get("source"), note=rec.get("note"), score=score))
                continue
            v = rec["latest_verdict"]
            out.append(dict(key=key, type="item", video=rec["video"], item=rec["item"], kind=rec["kind"], status=rec["status"],
                            beat=rec.get("beat"), form=rec.get("form"), style=rec.get("style"), tags=rec["tags"], **rec["paths"],
                            versions=len(rec["versions"]), latest_render=rec["versions"][-1]["render"] if rec["versions"] else None,
                            latest_verdict=dict(verdict=v["verdict"], sid_said=v["sid_said"], version=v.get("version"), at=v["at"]) if v else None,
                            sid_said=rec["last_sid_said"], note=rec.get("note"), score=score))
        print(json.dumps(dict(matched=len(ranked), shown=len(out), mode=mode, results=out), indent=1, ensure_ascii=False))
        return
    for key, score in ranked[:a.limit]:
        text_, rec = docs[key]
        head = f"{score:.3f} " if score is not None else ""
        if key.startswith("swipe/"):
            print(f"{head}swipe     {key[6:]:36s} {rec.get('title')}  [{', '.join(rec.get('tags') or [])}]")
            continue
        said, v = rec["last_sid_said"] or "", rec["latest_verdict"]
        lines = [f"{head}{rec['status']:9s} {rec['kind']:10s} {key:36s} {(rec.get('beat') or '')[:70]}"]
        facts = [f"form: {rec['form']}" if rec.get("form") else "", f"style: {rec['style']}" if rec.get("style") else "",
                 (f"verdict: {v['verdict']}" + (f" v{v['version']}" if v.get("version") else "") + f" ({v['at'][:10]})") if v else ""]
        if any(facts):
            lines.append(f"{'':10s}" + "  ".join(f for f in facts if f))
        lines += [f"{'':10s}{k}: {p}" for k, p in rec["paths"].items() if p]
        if said:
            lines.append(f"{'':10s}Sid: {said[:120]}")
        print("\n".join(lines))
    print(f"{min(len(ranked), a.limit)} shown ({mode})")


def find_library(a, text, form, style):
    """Active templates only, closest first: what the gap scan checks a line against."""
    rows = [t for t in template_state() if t["status"] == "active" and (not form or (t.get("form") or "").lower() == form)
            and (not style or (t.get("style") or "").lower() == style)]
    docs = {t["template"]: (" ".join([t["name"], t["use_for"], t.get("form") or "", t.get("style") or "", " ".join(t["props"])]), t) for t in rows}
    ranked = semantic.rank(text, [(k, d) for k, (d, _) in docs.items()], "graphics-bank-library") if a.semantic and text and docs and semantic is not None else None
    if a.semantic and text and docs and ranked is None:
        print(semantic.NOTE if semantic is not None else _SEMANTIC_UNAVAILABLE, file=sys.stderr if a.json else sys.stdout)
    if ranked is None:
        words = text.lower().split()
        ranked = [(k, None) for k, (d, _) in docs.items() if all(w in d.lower() for w in words)]
    mode = "by meaning" if ranked and ranked[0][1] is not None else "keyword"
    out = [dict(docs[k][1], score=s) for k, s in ranked[:a.limit]]
    if a.json:
        print(json.dumps(dict(matched=len(ranked), shown=len(out), mode=mode, library=len(docs), results=out), indent=1, ensure_ascii=False))
        return
    for t in out:
        print(f"{(str(round(t['score'], 3)) + ' ') if t['score'] is not None else ''}{t['template']:5s} {t['name']:28s} {t['use_for'][:70]}")
    print(f"{len(out)} shown ({mode}) of {len(docs)} active template(s)")


def c_status(a):
    _, its, _ = state()
    for c in [c for c in its if c["video"] == a.video]:
        p = c["placements"][-1] if c["placements"] else None
        v = c["latest_verdict"]
        motion = "/".join(c[k] for k in ("form", "style") if c.get(k))
        print(f"{c['status']:9s} {c['kind']:10s} {c['item']:26s} v{len(c['versions'])} revise:{c['revisions_asked']}" + (f"  @{p['start']}s {p['timeline']}" if p else "")
              + (f"  {motion}" if motion else "") + (f"  verdict:{v['verdict']}" + (f" v{v['version']}" if v.get("version") else "") if v else "")
              + (f"  from {c['template']}" if c.get("template") else ""))
    for p in [p for p in pitch_state() if p["video"] == a.video]:
        print(f"pitch     {p['pitch']:10s} {p['status']:12s} {p.get('cut') or ''} @{when(p)}  {p['name']}")


def when(p):
    return "%d:%04.1f" % divmod(p["line_at"], 60) if p.get("line_at") is not None else ""


def closest_text(p):
    if p.get("kind", "gap") == "audit":
        return "library audit: " + ", ".join(p["from_items"][:3]) + (" ..." if len(p["from_items"]) > 3 else "")
    return "; ".join(c["template"] for c in p["closest"]) or "library empty"


def quoted(p):
    return '"' + p["decisions"][-1]["sid_said"] + '"' if p["decisions"] else ""


def c_catalog(a):
    bank_dir = _bank_dir()
    os.makedirs(bank_dir, exist_ok=True)
    ev, its, swipe = state()
    rows = pattern_rows(its)
    tpls, pts = template_state(its), pitch_state(ev)
    json.dump(dict(generated=now(), templates=tpls, pitches=pts, items=its, swipe=swipe, patterns=rows), open(os.path.join(bank_dir, "catalog.json"), "w"), indent=1, ensure_ascii=False)
    db = os.path.join(bank_dir, "graphics-bank.db")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE events(at TEXT, event TEXT, video TEXT, item TEXT, data TEXT)")
    con.executemany("INSERT INTO events VALUES (?,?,?,?,?)", [(e["at"], e["event"], e.get("video"), e.get("item"), json.dumps(e, ensure_ascii=False)) for e in ev])
    con.execute("CREATE TABLE items(video TEXT, item TEXT, kind TEXT, status TEXT, beat TEXT, tags TEXT, versions INTEGER, revisions_asked INTEGER, placed_at REAL, source TEXT, latest_render TEXT,"
                " form TEXT, style TEXT, spec TEXT, code TEXT, sheet TEXT, latest_verdict TEXT)")
    con.executemany("INSERT INTO items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [(c["video"], c["item"], c["kind"], c["status"], c.get("beat"), ",".join(c["tags"]), len(c["versions"]), c["revisions_asked"],
                    c["placements"][-1]["start"] if c["placements"] else None, c.get("source"), c["versions"][-1]["render"] if c["versions"] else None,
                    c.get("form"), c.get("style"), c["paths"]["spec"], c["paths"]["code"], c["paths"]["sheet"],
                    c["latest_verdict"]["verdict"] if c["latest_verdict"] else None) for c in its])
    con.execute("CREATE TABLE feedback(video TEXT, item TEXT, at TEXT, verdict TEXT, sid_said TEXT, at_time TEXT)")
    con.executemany("INSERT INTO feedback VALUES (?,?,?,?,?,?)", [(c["video"], c["item"], f["at"], f["verdict"], f["sid_said"], f.get("at_time")) for c in its for f in c["feedback"]])
    con.execute("CREATE TABLE verdicts(video TEXT, item TEXT, at TEXT, verdict TEXT, sid_said TEXT, version INTEGER, note TEXT)")
    con.executemany("INSERT INTO verdicts VALUES (?,?,?,?,?,?,?)", [(c["video"], c["item"], v["at"], v["verdict"], v["sid_said"], v.get("version"), v.get("note")) for c in its for v in c["verdicts"]])
    con.execute("CREATE TABLE patterns(tag TEXT, items INTEGER, in_edit INTEGER, cut INTEGER, avg_versions REAL, revisions_asked INTEGER, reused INTEGER, promoted INTEGER, retention_median REAL)")
    con.executemany("INSERT INTO patterns VALUES (?,?,?,?,?,?,?,?,?)", [tuple(r.values()) for r in rows])
    con.execute("CREATE TABLE templates(template TEXT, name TEXT, use_for TEXT, status TEXT, form TEXT, style TEXT, from_items TEXT, props TEXT, preview TEXT,"
                " from_pitch TEXT, uses INTEGER, sid_said TEXT, at TEXT)")
    con.executemany("INSERT INTO templates VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", [(t["template"], t["name"], t["use_for"], t["status"], t.get("form"), t.get("style"),
                    ",".join(t["from_items"]), ",".join(t["props"]), t.get("preview"), t.get("from_pitch"), len(t["uses"]), t["sid_said"], t["at"]) for t in tpls])
    con.execute("CREATE TABLE pitches(pitch TEXT, video TEXT, cut TEXT, line_at REAL, name TEXT, line TEXT, idea TEXT, reuse TEXT, why_new TEXT, closest TEXT, status TEXT, at TEXT)")
    con.executemany("INSERT INTO pitches VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [(p["pitch"], p["video"], p.get("cut"), p.get("line_at"), p["name"], p.get("line"), p["idea"], p["reuse"],
                    p["why_new"], json.dumps(p.get("closest") or p.get("from_items"), ensure_ascii=False), p["status"], p["at"]) for p in pts])
    con.execute("CREATE TABLE pitch_decisions(pitch TEXT, at TEXT, verdict TEXT, sid_said TEXT)")
    con.executemany("INSERT INTO pitch_decisions VALUES (?,?,?,?)", [(p["pitch"], d["at"], d["verdict"], d["sid_said"]) for p in pts for d in p["decisions"]])
    con.commit(); con.close()
    L = ["---", "type: catalog", "description: Generated by graphics_bank.py catalog from history.jsonl. Do not edit by hand.", "---", "",
         "# Graphics bank catalog", "", f"Generated {now()}. {len(its)} items across {len({c['video'] for c in its})} videos; {len(swipe)} outside references;"
         f" {sum(t['status'] == 'active' for t in tpls)} templates in the library; {len(pts)} pitches.", "",
         "## Library", "", "Numbered reusable templates. A piece made from one is added with `--template Gnn`; numbers are never reused.", ""]
    if tpls:
        L += ["| No. | Name | Use it for | Form / style | Made from | Uses | Status | Sid said |", "|---|---|---|---|---|---|---|---|"]
        L += [f"| {t['template']} | {t['name']} | {t['use_for']} | {' / '.join(x for x in (t.get('form'), t.get('style')) if x)} | {', '.join(t['from_items'])} | "
              f"{len(t['uses'])} | {t['status']} | \"{t['sid_said']}\" |" for t in tpls]
    else:
        L.append("Empty so far.")
    L += ["", "## Pitches", "", "Ideas only, from the gap scan after Sid's plain-cut watch. Nothing is built before he approves one.", ""]
    if pts:
        L += ["| Pitch | Video | Cut | At | Name | Closest in the library | Status | Sid said |", "|---|---|---|---|---|---|---|---|"]
        L += [f"| {p['pitch']} | {p['video']} | {p.get('cut') or ''} | {when(p)} | {p['name']} | "
              f"{closest_text(p)} | {p['status']} | {quoted(p)} |" for p in pts]
    else:
        L.append("None yet.")
    L += ["", "## Patterns", "", "Versions = renders logged; revise = times Sid asked for a change; retention = median change across the item's window (from measure-video-performance).", "",
         "| Tag | Items | In edit | Cut | Avg versions | Sid revisions | Reused | Promoted | Retention |", "|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {r['tag']} | {r['items']} | {r['in_edit']} | {r['cut']} | {r['avg_versions']} | {r['revisions_asked']} | {r['reused']} | {r['promoted']} | {r['retention_median'] if r['retention_median'] is not None else ''} |" for r in rows]
    motion = [c for c in its if c.get("form")]
    if motion:
        L += ["", "## Forms", "", "Motion-system pieces by form and style pack. A form counts as done once it has one piece Sid approved (latest verdict).", "",
              "| Form | Style | Pieces | Approved | Revise | Rejected | Approved pieces |", "|---|---|---|---|---|---|---|"]
        for f, s in sorted({(c["form"], c.get("style") or "") for c in motion}):
            g = [c for c in motion if c["form"] == f and (c.get("style") or "") == s]
            lv = [(c["latest_verdict"] or {}).get("verdict") for c in g]
            ok = [f"{c['video']}/{c['item']}" for c in g if (c["latest_verdict"] or {}).get("verdict") == "approved"]
            L.append(f"| {f} | {s} | {len(g)} | {lv.count('approved')} | {lv.count('revise')} | {lv.count('rejected')} | {', '.join(ok)} |")
    for vid in sorted({c["video"] for c in its}):
        L += ["", f"## {vid}", "", "| Status | Kind | Item | Beat | Versions | Placed | Tags |", "|---|---|---|---|---|---|---|"]
        vi = sorted([c for c in its if c["video"] == vid], key=lambda c: (c["placements"][-1]["start"] if c["placements"] else 1e9))
        for c in vi:
            p = c["placements"][-1] if c["placements"] else None
            L.append(f"| {c['status']} | {c['kind']} | {c['item']} | {c.get('beat') or ''} | {len(c['versions'])} | {('%d:%04.1f' % divmod(p['start'], 60)) if p else ''} | {', '.join(c['tags'])} |")
        mp = [c for c in vi if c.get("form") or any(c["paths"].values())]
        if mp:
            L += ["", "### Motion pieces", "", "| Item | Form | Style | Verdict | Sheet | Spec | Code |", "|---|---|---|---|---|---|---|"]
            for c in mp:
                v = c["latest_verdict"]
                L.append(f"| {c['item']} | {c.get('form') or ''} | {c.get('style') or ''} | {(v['verdict'] + (' v%d' % v['version'] if v.get('version') else '')) if v else ''} | "
                         f"{c['paths']['sheet'] or ''} | {c['paths']['spec'] or ''} | {c['paths']['code'] or ''} |")
        fb = [(c["item"], f) for c in vi for f in c["feedback"]]
        vd = [(c["item"], v) for c in vi for v in c["verdicts"]]
        if fb or vd:
            L += ["", "### Sid's notes", "", "| Item | Verdict | At | Sid said |", "|---|---|---|---|"]
            L += [f"| {i} | {f['verdict']} | {f.get('at_time') or ''} | \"{f['sid_said']}\" |" for i, f in fb]
            L += [f"| {i} | {v['verdict']}{' (v%d)' % v['version'] if v.get('version') else ''} |  | \"{v['sid_said']}\" |" for i, v in vd]
    if swipe:
        L += ["", "## Outside references", "", "| Ref | Title | Tags | Source |", "|---|---|---|---|"]
        L += [f"| {s['ref']} | {s['title']} | {', '.join(s['tags'])} | {s['source']} |" for s in swipe]
    open(os.path.join(_bank_dir(), "catalog.md"), "w").write("\n".join(L) + "\n")
    print("catalog:", len(its), "items,", len(swipe), "references")


def self_test():
    """Exercise every command against a temporary bank; the real history is never touched."""
    global BANK
    tmp = tempfile.mkdtemp(prefix="graphicsbank-selftest-")
    BANK = os.path.join(tmp, "bank")
    files = {}
    for k in FILES:
        files[k] = os.path.join(tmp, f"{k}.txt")
        open(files[k], "w").write(k)
    style = "vlog-family-v1-16x9"
    checks = {}

    def ok(fn, **kw):
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                fn(argparse.Namespace(**kw)); return True
            except SystemExit:
                return False

    def run(fn, **kw):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fn(argparse.Namespace(**kw))
        return buf.getvalue()

    base = dict(source="x", tags="16x9", note=None, form=None, style=None, spec=None, code=None, sheet=None)
    V = "VID-2099-01-x"
    checks["add_legacy"] = ok(c_add, video=V, item="p1", kind="page", beat="memory fades", **base)
    checks["add_duplicate_refused"] = not ok(c_add, video=V, item="p1", kind="page", beat="again", **base)
    m = dict(base, form="route-map", style=style, spec=files["spec"], code=files["code"], sheet=files["sheet"])
    checks["add_motion"] = ok(c_add, video=V, item="map1", kind="graphic", beat="opening map", **m)
    checks["bad_style_refused"] = not ok(c_add, video=V, item="map9", kind="graphic", beat="b", **dict(m, style="no-such-pack"))
    checks["archive_style_refused"] = not ok(c_add, video=V, item="map9", kind="graphic", beat="b", **dict(m, style="_archive"))
    checks["bad_form_refused"] = not ok(c_add, video=V, item="map9", kind="graphic", beat="b", **dict(m, form="Route Map"))
    checks["missing_file_refused"] = not ok(c_add, video=V, item="map9", kind="graphic", beat="b", **dict(m, sheet=os.path.join(tmp, "nope.jpg")))
    checks["refused_wrote_nothing"] = (V, "map9") not in items()
    ev = [e for e in load() if e.get("item") == "map1"][0]
    checks["files_have_checksums"] = all(ev.get(k + "_sha256") for k in FILES) and ev["form"] == "route-map" and ev["style"] == style
    checks["legacy_event_unchanged"] = not any(k in [e for e in load() if e.get("item") == "p1"][0] for k in ("form", "style", "spec"))
    sheet2 = os.path.join(tmp, "sheet2.txt"); open(sheet2, "w").write("v2")
    checks["version"] = ok(c_version, video=V, item="map1", render=files["sheet"], note=None, from_history=None, spec=None, code=None, sheet=None)
    checks["version_with_sheet"] = ok(c_version, video=V, item="map1", render=None, note=None, from_history=None, spec=None, code=None, sheet=sheet2)
    vk = dict(note=None)
    checks["verdict_needs_words"] = not ok(c_verdict, video=V, item="map1", verdict="approved", sid_said="  ", version=None, **vk)
    checks["verdict_bad_version_refused"] = not ok(c_verdict, video=V, item="map1", verdict="approved", sid_said="yes", version=5, **vk)
    checks["verdict_unknown_item_refused"] = not ok(c_verdict, video=V, item="ghost", verdict="approved", sid_said="yes", version=None, **vk)
    checks["verdict_revise"] = ok(c_verdict, video=V, item="map1", verdict="revise", sid_said="less red", version=1, **vk)
    checks["verdict_slash_id"] = ok(c_verdict, video=f"{V}/map1", item=None, verdict="approved", sid_said="I love this", version=2, **vk)
    c = {x["item"]: x for x in state()[1]}
    checks["status_approved"] = c["map1"]["status"] == "approved" and c["map1"]["revisions_asked"] == 1
    checks["paths_latest_version"] = c["map1"]["paths"]["sheet"] == os.path.realpath(sheet2) and c["map1"]["paths"]["spec"] == os.path.realpath(files["spec"])
    checks["add_rejected_piece"] = ok(c_add, video=V, item="map2", kind="graphic", beat="red line map", **m) and \
        ok(c_verdict, video=V, item="map2", verdict="rejected", sid_said="looks so cheap", version=None, **vk)
    checks["add_unjudged_piece"] = ok(c_add, video=V, item="map3", kind="graphic", beat="map draft", **dict(m, style=None))
    checks["swipe_form_tag"] = ok(c_swipe, ref="riza-map", title="Life of Riza map", source="https://example.invalid", tags="form:route-map,vlog", note=None)
    fk = dict(semantic=False, limit=10)
    # map2 was added before map3 and is rejected: approved first, unjudged next, rejected last
    out = json.loads(run(c_find, text=None, form="route-map", style=None, json=True, **fk))
    order = [r["key"] for r in out["results"]]
    checks["find_form_prefers_approved"] = order[0] == f"{V}/map1" and order[-1] == f"{V}/map2" and f"swipe/riza-map" in order
    r0 = out["results"][0]
    checks["find_returns_paths_and_verdict"] = r0["sheet"] and r0["spec"] and r0["code"] and r0["latest_verdict"]["verdict"] == "approved" \
        and r0["latest_verdict"]["sid_said"] == "I love this" and r0["latest_verdict"]["version"] == 2
    out = json.loads(run(c_find, text=None, form="route-map", style=style, json=True, **fk))
    checks["find_style_filter"] = sorted(r["key"] for r in out["results"]) == [f"{V}/map1", f"{V}/map2"]
    checks["find_needs_something"] = not ok(c_find, text="", form=None, style=None, json=False, **fk)
    txt = run(c_find, text="memory", form=None, style=None, json=False, **fk)
    checks["find_legacy_text"] = f"{V}/p1" in txt and "1 shown (keyword)" in txt and "form:" not in txt
    txt = run(c_find, text="map", form="route-map", style=None, json=False, **fk)
    checks["find_text_shows_files"] = "sheet: " in txt and "verdict: approved v2" in txt and "Sid: I love this" in txt
    checks["legacy_reject_still_rejected"] = ok(c_feedback, video=V, item="p1", verdict="reject", sid_said="no", at_time=None) and \
        {x["item"]: x for x in state()[1]}["p1"]["status"] == "rejected"
    tags = {r["tag"] for r in pattern_rows(state()[1])}
    checks["patterns_form_style"] = {"form:route-map", "style:" + style, "kind:graphic", "16x9"} <= tags
    checks["catalog"] = ok(c_catalog) and os.path.isfile(os.path.join(BANK, "catalog.md"))
    md = open(os.path.join(BANK, "catalog.md")).read()
    checks["catalog_forms_and_verdicts"] = "## Forms" in md and "### Motion pieces" in md and '| map1 | approved (v2) |  | "I love this" |' in md
    con = sqlite3.connect(os.path.join(BANK, "graphics-bank.db"))
    checks["db_verdicts"] = con.execute("SELECT count(*) FROM verdicts").fetchone()[0] == 3 and \
        con.execute("SELECT form, latest_verdict FROM items WHERE item='map1'").fetchone() == ("route-map", "approved")
    con.close()
    # the library and pitches
    tk = dict(form=None, style=None, spec=None, code=None, sheet=None, props="label,value", preview=None, from_pitch=None)
    checks["template_needs_words"] = not ok(c_template, name="Proof", use_for="receipts", from_=f"{V}/p1", sid_said=" ", **tk)
    checks["template_unknown_item_refused"] = not ok(c_template, name="Proof", use_for="receipts", from_=f"{V}/ghost", sid_said="yes", **tk)
    checks["template_numbers"] = run(c_template, name="Proof card", use_for="a claim needs its receipt", from_=f"{V}/p1", sid_said="yes", **tk).startswith("G01") \
        and run(c_template, name="Route map", use_for="a trip's route", from_=f"{V}/map1", sid_said="love it", **dict(tk, form="route-map")).startswith("G02")
    checks["retire_needs_words"] = not ok(c_retire, template="G01", sid_said="")
    checks["retire"] = ok(c_retire, template="G01", sid_said="we don't use these") and not ok(c_retire, template="G01", sid_said="again")
    checks["number_never_reused"] = run(c_template, name="Stat", use_for="one number that matters", from_=f"{V}/p1", sid_said="ok", **tk).startswith("G03")
    checks["add_from_template"] = ok(c_add, video="VID-2099-02-y", item="m1", kind="graphic", beat="a new trip", template="G02", **base) \
        and not ok(c_add, video="VID-2099-02-y", item="m2", kind="graphic", beat="b", template="G01", **base)
    lib = {t["template"]: t for t in json.loads(run(c_library, all=False, json=True))}
    checks["library_active_and_uses"] = sorted(lib) == ["G02", "G03"] and lib["G02"]["uses"] == ["VID-2099-02-y/m1"]
    good = dict(name="Scan trail", line="five scans, ninety-seven down to sixty", line_at=34.2, idea="one marker across five scans",
                reuse="any score over time", closest=[dict(template="G03", falls_short="one number, not a trend")], why_new="nothing shows a trend")
    pj = os.path.join(tmp, "p.json")
    json.dump([dict(good, closest=[])], open(pj, "w"))
    checks["pitch_needs_closest"] = not ok(c_pitch, video=V, cut="v1", from_json=pj, source=None)
    json.dump([dict(good, closest=[dict(template="G01", falls_short="x")])], open(pj, "w"))
    checks["pitch_retired_template_refused"] = not ok(c_pitch, video=V, cut="v1", from_json=pj, source=None)
    json.dump([good, dict(good, line="")], open(pj, "w"))
    checks["pitch_batch_refused_whole"] = not ok(c_pitch, video=V, cut="v1", from_json=pj, source=None) and not pitch_ids()
    json.dump({"pitches": [good]}, open(pj, "w"))
    checks["pitch"] = run(c_pitch, video=V, cut="v1", from_json=pj, source=None).startswith("P001")
    checks["decide_needs_words"] = not ok(c_decide, pitch="P001", verdict="approve", sid_said=" ", rev=None)
    checks["decide_unknown_refused"] = not ok(c_decide, pitch="P999", verdict="approve", sid_said="yes", rev=None)
    checks["note_keeps_pitched"] = ok(c_decide, pitch="P001", verdict="note", sid_said="maybe as bars", rev="1") and pitch_state()[0]["status"] == "pitched"
    checks["decide_approve"] = ok(c_decide, pitch="P001", verdict="approve", sid_said="Approve", rev="1") and pitch_state()[0]["status"] == "approved"
    checks["built_from_pitch"] = run(c_template, name="Scan trail", use_for="a score over time", from_=f"{V}/map1", sid_said="yes", **dict(tk, from_pitch="P001")).startswith("G04") \
        and pitch_state()[0]["status"] == "built (G04)" and not ok(c_template, name="dup", use_for="x", from_=f"{V}/map1", sid_said="y", **dict(tk, from_pitch="P001"))
    cand = dict(name="Sticky pop", idea="a sticky note with a doodle", reuse="a key term on camera", from_items=[f"{V}/p1"], why_new="made 25 times")
    json.dump([dict(cand, from_items=[f"{V}/ghost"])], open(pj, "w"))
    checks["audit_unknown_item_refused"] = not ok(c_pitch, video="library-audit", cut="audit", from_json=pj, source=None, kind="audit")
    json.dump([cand], open(pj, "w"))
    checks["audit_candidate"] = run(c_pitch, video="library-audit", cut="audit", from_json=pj, source=None, kind="audit").startswith("P002") \
        and ok(c_decide, pitch="P002", verdict="pass", sid_said="Pass", rev=None) and pitch_state()[1]["status"] == "passed" \
        and f"audit passed" in run(c_pitches, video=None, status=None, json=False)
    out = json.loads(run(c_find, text="number", form=None, style=None, json=True, library=True, **fk))
    checks["find_library"] = [r["template"] for r in out["results"]] == ["G03"] and out["library"] == 3
    checks["catalog_library"] = ok(c_catalog)
    md = open(os.path.join(BANK, "catalog.md")).read()
    checks["catalog_library_sections"] = "## Library" in md and "| G04 | Scan trail |" in md and "| P001 |" in md and "built (G04)" in md and '"Approve"' in md and "library audit:" in md
    con = sqlite3.connect(os.path.join(BANK, "graphics-bank.db"))
    checks["db_library"] = con.execute("SELECT count(*) FROM templates").fetchone()[0] == 4 and con.execute("SELECT count(*) FROM pitch_decisions").fetchone()[0] == 3
    con.close()
    shutil.rmtree(tmp)
    passed = all(checks.values())
    print(json.dumps({"passed": passed, "checks": checks}))
    return 0 if passed else 1


def file_args(s):
    s.add_argument("--spec", help="motion spec (spec.json) or, before one exists, the board it was judged on")
    s.add_argument("--code", help="the recipe or composition file that draws it")
    s.add_argument("--sheet", help="contact sheet or styleframe board Sid judged")


def main():
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("add"); s.add_argument("video"); s.add_argument("item"); s.add_argument("--kind", choices=KINDS, required=True); s.add_argument("--beat", required=True)
    s.add_argument("--source", required=True); s.add_argument("--tags"); s.add_argument("--note")
    s.add_argument("--form", help="motion-system recipe, e.g. route-map"); s.add_argument("--style", help="style pack folder under <brand>/styles/"); file_args(s)
    s.add_argument("--template", help="the library template this piece was made from, e.g. G03 (counts as a use)")
    s = sp.add_parser("template", help="add a numbered template to the library (Sid's say-so)")
    s.add_argument("--name", required=True); s.add_argument("--use-for", required=True, help="one line: when to use it")
    s.add_argument("--from", dest="from_", required=True, help="<VID>/<item>[,<VID>/<item>]: the bank pieces it is made from")
    s.add_argument("--form"); s.add_argument("--style"); file_args(s)
    s.add_argument("--props", help="what gets swapped per video, e.g. label,value,date"); s.add_argument("--preview", help="poster still or short loop")
    s.add_argument("--from-pitch", help="the pitch it was built from, e.g. P004"); s.add_argument("--sid-said", required=True)
    s = sp.add_parser("retire"); s.add_argument("template"); s.add_argument("--sid-said", required=True)
    s = sp.add_parser("library"); s.add_argument("--all", action="store_true", help="include retired templates"); s.add_argument("--json", action="store_true")
    s = sp.add_parser("pitch", help="log gap-scan pitches (ideas only) for a cut")
    s.add_argument("video"); s.add_argument("--cut", required=True, help="the cut version the lines come from, e.g. v21")
    s.add_argument("--from-json", required=True); s.add_argument("--source", help="the graphics-gaps report")
    s.add_argument("--kind", choices=["gap", "audit"], default="gap", help="audit: library candidates from pieces we keep rebuilding (video: library-audit)")
    s = sp.add_parser("decide"); s.add_argument("pitch"); s.add_argument("--verdict", choices=DECISIONS, required=True); s.add_argument("--sid-said", required=True)
    s.add_argument("--rev", help="the pitch revision the decision was made on (from the review page)")
    s = sp.add_parser("pitches"); s.add_argument("--video"); s.add_argument("--status", choices=["pitched", "approved", "passed", "built"]); s.add_argument("--json", action="store_true")
    s = sp.add_parser("version"); s.add_argument("video"); s.add_argument("item"); s.add_argument("--render"); s.add_argument("--note"); s.add_argument("--from-history"); file_args(s)
    s = sp.add_parser("feedback"); s.add_argument("video"); s.add_argument("item"); s.add_argument("--verdict", choices=["approve", "revise", "reject", "note"], required=True)
    s.add_argument("--sid-said", required=True); s.add_argument("--at-time")
    s = sp.add_parser("verdict"); s.add_argument("video", help="<VID>, or <VID>/<item>"); s.add_argument("item", nargs="?")
    s.add_argument("--verdict", choices=VERDICTS, required=True); s.add_argument("--sid-said", required=True)
    s.add_argument("--version", type=int, help="the logged version number the verdict is on"); s.add_argument("--note", help="agent context, e.g. which direction he picked")
    s = sp.add_parser("note"); s.add_argument("video"); s.add_argument("item"); s.add_argument("--text", required=True); s.add_argument("--source", required=True)
    s = sp.add_parser("place"); s.add_argument("video"); s.add_argument("item"); s.add_argument("--timeline", required=True); s.add_argument("--start", type=float, required=True)
    s.add_argument("--dur", type=float); s.add_argument("--master")
    s = sp.add_parser("cut"); s.add_argument("video"); s.add_argument("item"); s.add_argument("--reason", required=True); s.add_argument("--sid-said")
    s = sp.add_parser("reuse"); s.add_argument("video"); s.add_argument("item"); s.add_argument("--in", dest="in_", required=True); s.add_argument("--note")
    s = sp.add_parser("promote"); s.add_argument("video"); s.add_argument("item"); s.add_argument("--library-id", required=True); s.add_argument("--sid-said", required=True)
    s = sp.add_parser("retention"); s.add_argument("video"); s.add_argument("item"); s.add_argument("--checkpoint", choices=["24h", "7d", "28d"], required=True)
    s.add_argument("--delta", type=float, required=True); s.add_argument("--note")
    s = sp.add_parser("swipe"); s.add_argument("ref"); s.add_argument("--title", required=True); s.add_argument("--source", required=True); s.add_argument("--tags", required=True); s.add_argument("--note")
    sp.add_parser("patterns")
    s = sp.add_parser("find"); s.add_argument("text", nargs="?", default="", help="the beat or idea, e.g. \"memory fading over time\" (optional with --form/--style)")
    s.add_argument("--form"); s.add_argument("--style"); s.add_argument("--semantic", action="store_true")
    s.add_argument("--library", action="store_true", help="active library templates only (what the gap scan checks against)")
    s.add_argument("--limit", type=int, default=10); s.add_argument("--json", action="store_true", help="machine-readable results (spec, code, sheet, latest verdict)")
    s = sp.add_parser("status"); s.add_argument("video")
    sp.add_parser("catalog")
    a = p.parse_args()
    {"add": c_add, "version": c_version, "feedback": c_feedback, "verdict": c_verdict, "note": c_note, "place": c_place, "cut": c_cut, "reuse": c_reuse,
     "promote": c_promote, "retention": c_retention, "swipe": c_swipe, "patterns": c_patterns, "find": c_find, "status": c_status, "catalog": c_catalog,
     "template": c_template, "retire": c_retire, "library": c_library, "pitch": c_pitch, "decide": c_decide, "pitches": c_pitches}[a.cmd](a)


if __name__ == "__main__":
    main()
