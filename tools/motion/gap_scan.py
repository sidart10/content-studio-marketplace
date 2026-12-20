#!/usr/bin/env python3
"""Gap scan: after Sid's plain-cut watch, find moments in the cut where a new graphic would explain what he says better
than anything in the library, and pitch them. Ideas only: nothing is built before Sid picks (make-motion-graphics rule).

Two steps around the agent's judgement:

  S=tools/motion/gap_scan.py
  python3 $S prep <VID> --cut v21 [--words <file>] [--ignore-covered]
      -> <project>/edit/verification/graphics-gaps-v21.packet.json: the cut's lines with timestamps, which lines already
         carry a graphic, the active library with the 3 closest templates for every line (EmbeddingGemma 2, or keyword
         overlap without the analysis venv), and the edit profile's graphics rules.
  (the agent reads the packet and writes pitches.json: at most 5, see PITCH below)
  python3 $S record <VID> --cut v21 pitches.json [--max 5]
      -> checks every pitch quotes a real line at its time and names closest templates with why each falls short, logs
         them in the graphics bank (graphics_bank.py pitch, the bank's only writer) and writes graphics-gaps-v21.md.
  python3 $S brief P004
      -> the build brief for a pitch Sid approved: his words, the line and time, the idea, what it must reuse for, the
         closest templates and why they fall short, the edit profile's graphics rules, and where it gets built
         (a form: mmg.py new --form <form> --from-pitch P004; a sketch page or diagram: design-explainer-motion).
  python3 $S --self-test

PITCH (one object per idea; pitches.json is a list):
  name      short name for the graphic          line      the exact words, copied from one packet line (or two in a row)
  line_at   that line's start in seconds        idea      what it shows and how it moves, in plain words
  reuse     what other videos it would serve    closest   [{template: "G03", falls_short: "why it can't do this"}]
  why_new   why nothing in the library works

Words come from the cut transcript in timeline time (cut-qa-vNN/words.json or edit/transcripts/cut/*vNN*words.json, read
with review-video-cut's cut_player.load_words), or --words <file> in whisper.cpp JSON. --ignore-covered keeps lines that
already have a graphic in the packet (for back-testing a finished video against what was actually built).
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout

import argparse, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = engine_root()
PLUGIN = ROOT / "studio-plugin"
if PLUGIN.is_dir():
    sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(ROOT))
try:
    from tools.shared import semantic  # noqa: E402
except (ImportError, ModuleNotFoundError):
    semantic = None

BANK_PY = ROOT / "tools/motion/explainer/graphics_bank.py"
PROJECTS: Path | None = None
MAX_PITCHES = 5
GAP_S, MAX_WORDS = 0.7, 32  # a new line starts after a pause this long, or once a line runs this many words
RULE = "Ideas only: Sid picks before anything is built."


def _profile_path() -> Path:
    return resolve_layout().brand_dir / "edit-profile.md"


def _projects_dir() -> Path:
    return PROJECTS if PROJECTS is not None else resolve_layout().projects_dir


def rel(p):
    p = Path(p)
    return str(p.relative_to(ROOT)) if str(p).startswith(str(ROOT) + os.sep) else str(p)


def bank(*args):
    r = subprocess.run([sys.executable, str(BANK_PY), *args], capture_output=True, text=True, cwd=ROOT)
    if r.returncode:
        raise SystemExit((r.stderr or r.stdout).strip())
    return r.stdout


def project_dir(vid):
    projects = _projects_dir()
    p = projects / vid
    if not p.is_dir():
        raise SystemExit(f"{vid}: no project at {p}")
    return p


def read_words(project, cut, words_file):
    if words_file:
        raw = json.loads(Path(words_file).read_text(encoding="utf-8"))
        return [dict(t0=w["offsets"]["from"] / 1000, t1=w["offsets"]["to"] / 1000, w=w["text"].strip())
                for w in raw.get("transcription", []) if w.get("text", "").strip()]
    from tools.review.cuts import cut_player  # noqa: E402
    return cut_player.load_words(project, cut)


def lines_of(words):
    """Words -> spoken lines: a new line after a sentence end, a pause of GAP_S or MAX_WORDS words."""
    out, cur = [], []
    for i, w in enumerate(words):
        if cur and (w["t0"] - cur[-1]["t1"] > GAP_S or len(cur) >= MAX_WORDS):
            out.append(cur); cur = []
        cur.append(w)
        if re.search(r"[.?!]['\"”]?$", w["w"]) and len(cur) >= 4:
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return [dict(i=n, t0=round(c[0]["t0"], 2), t1=round(c[-1]["t1"], 2), text=" ".join(x["w"] for x in c).strip()) for n, c in enumerate(out)]


def covered_spans(project, vid, cut):
    """[(t0, t1, what)] already carrying a graphic: the cut's graphics plan, else the bank's placements for this video."""
    spans = []
    plan = project / f"edit/verification/graphics-{cut}-plan.json"
    if plan.is_file():
        d = json.loads(plan.read_text(encoding="utf-8"))
        fps = d.get("fps") or 30
        for kind in ("pages", "pops"):
            for x in d.get(kind) or []:
                if isinstance(x.get("F"), (int, float)) and isinstance(x.get("N"), (int, float)):
                    spans.append((x["F"] / fps, (x["F"] + x["N"]) / fps, x.get("name", kind)))
    if not spans:
        from tools.motion.explainer import graphics_bank as gb  # noqa: E402  (read-only fold)
        if os.environ.get("GRAPHICS_BANK_DIR"):
            gb.BANK = os.environ["GRAPHICS_BANK_DIR"]
        for c in gb.state()[1]:
            if c["video"] == vid and c["status"] == "in-edit":
                p = c["placements"][-1]
                spans.append((p["start"], p["start"] + (p.get("dur") or 3), c["item"]))
    return spans


def overlap(a0, a1, b0, b1):
    return max(0.0, min(a1, b1) - max(a0, b0))


def closest(lines, library):
    """Top 3 templates per line: one meaning search per template (lines as documents, vectors cached), else word overlap."""
    if not library:
        return {}, "library empty"
    docs = [(str(l["i"]), l["text"]) for l in lines]
    scores, mode = {l["i"]: [] for l in lines}, "by meaning"
    for t in library:
        q = f"{t['name']}: {t['use_for']}"
        ranked = semantic.rank(q, docs, "graphics-gap-scan") if semantic is not None and semantic.available() else None
        if ranked is None:
            mode = "keyword"
            qw = set(re.findall(r"[a-z]{4,}", q.lower()))
            ranked = [(i, len(qw & set(re.findall(r"[a-z]{4,}", txt.lower()))) / (len(qw) or 1)) for i, txt in docs]
        for i, s in ranked:
            scores[int(i)].append((s, t["template"], t["name"]))
    return {i: [dict(template=tid, name=n, score=round(s, 3)) for s, tid, n in sorted(v, reverse=True)[:3]] for i, v in scores.items()}, mode


def graphics_rules():
    profile = _profile_path()
    if not profile.is_file():
        return []
    text = profile.read_text(encoding="utf-8")
    m = re.search(r"## Graphics\n(.*?)\n## ", text, re.S)
    return [l.strip() for l in (m.group(1) if m else "").splitlines() if l.strip()]


def out_dir(a, project):
    """Where the packet and report go: the project's edit/verification, or --out-dir for back-tests on finished videos."""
    d = Path(a.out_dir) if getattr(a, "out_dir", None) else project / "edit/verification"
    d.mkdir(parents=True, exist_ok=True)
    return d


def c_prep(a):
    project = project_dir(a.video)
    words = read_words(project, a.cut, a.words)
    if not words:
        raise SystemExit(f"no cut transcript for {a.cut}: run cut_qa.py on the cut, or pass --words <whisper.cpp JSON>")
    lines = lines_of(words)
    spans = covered_spans(project, a.video, a.cut)
    for l in lines:
        hit = [w for t0, t1, w in spans if overlap(l["t0"], l["t1"], t0, t1) >= 0.5 * max(0.1, l["t1"] - l["t0"])]
        l["covered_by"] = hit
    library = json.loads(bank("library", "--json"))
    near, mode = closest(lines, library)
    for l in lines:
        l["closest"] = near.get(l["i"], [])
    shown = lines if a.ignore_covered else [l for l in lines if not l["covered_by"]]
    out = out_dir(a, project) / f"graphics-gaps-{a.cut}.packet.json"
    packet = dict(video=a.video, cut=a.cut, rule=RULE, max_pitches=MAX_PITCHES, closest_mode=mode, ignore_covered=bool(a.ignore_covered),
                  library=[{k: t[k] for k in ("template", "name", "use_for", "props")} for t in library],
                  graphics_rules=graphics_rules(), lines_total=len(lines), lines_covered=sum(1 for l in lines if l["covered_by"]),
                  lines=shown, pitch_fields=dict(name="", line="exact words from one line", line_at=0.0, idea="", reuse="",
                                                 closest=[dict(template="G00", falls_short="")], why_new=""))
    out.write_text(json.dumps(packet, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{rel(out)}: {len(lines)} lines, {packet['lines_covered']} already carry a graphic, "
          f"{len(shown)} in the packet; library {len(library)} templates (closest {mode})")


def norm(s):
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s+", " ", s.lower())).strip()


def check(pitches, packet, maxn):
    errs = []
    if not isinstance(pitches, list) or not pitches:
        return ["give a list of pitches"]
    if len(pitches) > maxn:
        errs.append(f"{len(pitches)} pitches; at most {maxn} per cut (pick the strongest)")
    lines = packet["lines"]
    for n, p in enumerate(pitches, 1):
        if not isinstance(p, dict):
            errs.append(f"pitch {n}: not an object"); continue
        at = p.get("line_at")
        if not isinstance(at, (int, float)):
            errs.append(f"pitch {n} ({p.get('name')}): line_at must be seconds"); continue
        near = [i for i, l in enumerate(lines) if abs(l["t0"] - at) <= 1.0]
        said = norm(p.get("line") or "")
        ok = said and any(said in norm(" ".join(x["text"] for x in lines[i:i + 2])) for i in near)
        if not ok:
            errs.append(f"pitch {n} ({p.get('name')}): line must be the exact words of the packet line starting at {at}s")
    return errs


def report(where, packet, pitches, ids):
    L = ["---", "type: report", f"description: Graphics gap scan for {packet['video']} {packet['cut']}. Ideas only; generated by gap_scan.py record.", "---", "",
         f"# Graphics gaps: {packet['video']} {packet['cut']}", "", f"{RULE} Decide on the library page (library_page.py serve).", "",
         f"{packet['lines_total']} lines in the cut, {packet['lines_covered']} already carry a graphic. Library: {len(packet['library'])} templates.", ""]
    for pid, p in zip(ids, pitches):
        m, s = divmod(p["line_at"], 60)
        L += [f"## {pid} {p['name']} ({int(m)}:{s:04.1f})", "", f"> {p['line']}", "", p["idea"], "", f"- Reuse: {p['reuse']}", f"- Why new: {p['why_new']}"]
        L += [f"- Closest: {c['template']}, {c['falls_short']}" for c in p.get("closest") or []] or ["- Closest: the library was empty"]
        L.append("")
    out = where / f"graphics-gaps-{packet['cut']}.md"
    out.write_text("\n".join(L), encoding="utf-8")
    return out


def c_record(a):
    project = project_dir(a.video)
    where = out_dir(a, project)
    pk = where / f"graphics-gaps-{a.cut}.packet.json"
    if not pk.is_file():
        raise SystemExit(f"no packet for {a.cut}: run prep first")
    packet = json.loads(pk.read_text(encoding="utf-8"))
    pitches = json.loads(Path(a.pitches).read_text(encoding="utf-8"))
    pitches = pitches.get("pitches", pitches) if isinstance(pitches, dict) else pitches
    errs = check(pitches, packet, a.max)
    if errs:
        raise SystemExit("refused, nothing logged:\n  " + "\n  ".join(errs))
    src = where / f"graphics-gaps-{a.cut}.md"
    out = bank("pitch", a.video, "--cut", a.cut, "--from-json", a.pitches, "--source", rel(src))
    ids = [l.split()[0] for l in out.splitlines() if l.startswith("P")]
    print(out.strip())
    print("report:", rel(report(where, packet, pitches, ids)))
    bank("catalog")


FORMS = ["route-map", "place-stamp", "kinetic-number", "title-card", "photo-moment", "chart", "callout", "post-card",
         "ui-recreation", "lower-third", "transition", "logo-reveal"]


def c_brief(a):
    pts = {p["pitch"]: p for p in json.loads(bank("pitches", "--json"))}
    p = pts.get(a.pitch)
    if not p:
        raise SystemExit(f"{a.pitch}: no such pitch")
    if p["status"] != "approved":
        raise SystemExit(f"{a.pitch} is {p['status']}; only a pitch Sid approved gets a build brief ({RULE})")
    said = next((d["sid_said"] for d in reversed(p["decisions"]) if d["verdict"] == "approve"), "")
    notes = [d["sid_said"] for d in p["decisions"] if d["verdict"] == "note"]
    L = [f"# Build brief: {p['pitch']} {p['name']}", "", f"Sid approved it: \"{said}\"" + (f"; his notes: " + "; ".join(f'\"{n}\"' for n in notes) if notes else ""), ""]
    if p.get("kind", "gap") == "gap":
        m, s_ = divmod(p["line_at"], 60)
        L += [f"From {p['video']} {p.get('cut') or ''} at {int(m)}:{s_:04.1f}:", "", f"> {p['line']}", ""]
    L += ["## What it shows", "", p["idea"], "", "## It must also work for", "", p["reuse"], "", "## Why the library can't do it", "", p["why_new"], ""]
    L += [f"- {c['template']}: {c['falls_short']}" for c in p.get("closest") or []]
    L += ["", "## Graphics rules (edit profile)", ""] + graphics_rules()
    L += ["", "## Where it gets built", "",
          f"- A form ({', '.join(FORMS)}): `python3 tools/motion/mmg.py new --form <form> --project {p['video']} --from-pitch {p['pitch']}`.",
          "- A sketch page or diagram: design-explainer-motion with this brief; keep the props swappable so it can join the library.",
          "- Either way: 2-3 stills with demo values first, Sid picks, then build.",
          f"- Once Sid approves the built piece: `graphics_bank.py template --name \"{p['name']}\" --use-for \"{p['reuse']}\" --from <VID>/<item> --from-pitch {p['pitch']} --sid-said \"<his words>\"`."]
    print("\n".join(L))


def self_test():
    tmp = tempfile.mkdtemp(prefix="gapscan-selftest-")
    os.environ["GRAPHICS_BANK_DIR"] = os.path.join(tmp, "bank")
    os.environ["SEMANTIC_DISABLE"] = "1"
    global PROJECTS
    PROJECTS = Path(tmp) / "projects"
    vid = "VID-2099-01-x"
    proj = PROJECTS / vid
    (proj / "edit/verification").mkdir(parents=True)
    said = "Since November he has done five scans. Ninety seven, eighty one, seventy five, sixty. That is the whole story here."
    words, t = [], 0.0
    for w in said.split():
        words.append({"offsets": {"from": int(t * 1000), "to": int((t + 0.3) * 1000)}, "text": " " + w}); t += 0.35
    wf = Path(tmp) / "words.json"
    wf.write_text(json.dumps({"transcription": words}))
    json.dump(dict(fps=30, pages=[dict(name="end", F=int(5.0 * 30), N=90)], pops=[]), open(proj / "edit/verification/graphics-v1-plan.json", "w"))
    checks = {}
    bank("add", "VID-2099-00-y", "n1", "--kind", "page", "--beat", "one number", "--source", "x")
    cj = Path(tmp) / "c.json"
    cj.write_text(json.dumps([dict(name="One number", idea="a big stat", reuse="one number that matters", from_items=["VID-2099-00-y/n1"], why_new="x")]))
    bank("pitch", "library-audit", "--cut", "a", "--kind", "audit", "--from-json", str(cj))
    bank("decide", "P001", "--verdict", "approve", "--sid-said", "Approve")
    bank("template", "--name", "One number", "--use-for", "one number that matters", "--from", "VID-2099-00-y/n1", "--from-pitch", "P001", "--sid-said", "Approve")
    import contextlib, io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        c_prep(argparse.Namespace(video=vid, cut="v1", words=str(wf), ignore_covered=False))
    packet = json.loads((proj / "edit/verification/graphics-gaps-v1.packet.json").read_text())
    checks["lines_split"] = packet["lines_total"] == 3 and packet["lines"][0]["text"].startswith("Since November")
    checks["covered_marked"] = packet["lines_covered"] == 1 and len(packet["lines"]) == 2
    checks["closest_from_library"] = packet["lines"][0]["closest"][0]["template"] == "G01" and packet["closest_mode"] == "keyword"
    checks["rules_and_rule"] = packet["rule"] == RULE and any("draw what is said" in r for r in packet["graphics_rules"])
    good = dict(name="Scan trail", line="Since November he has done five scans.", line_at=packet["lines"][0]["t0"], idea="one marker across five scans",
                reuse="any score over time", closest=[dict(template="G01", falls_short="one number, not a trend")], why_new="nothing shows a trend")
    checks["made_up_line_refused"] = bool(check([dict(good, line="he did six scans")], packet, 5))
    checks["wrong_time_refused"] = bool(check([dict(good, line_at=good["line_at"] + 5)], packet, 5))
    checks["too_many_refused"] = bool(check([good] * 6, packet, 5))
    checks["good_passes"] = not check([good], packet, 5)
    pj = Path(tmp) / "p.json"
    pj.write_text(json.dumps([good]))
    with contextlib.redirect_stdout(io.StringIO()):
        c_record(argparse.Namespace(video=vid, cut="v1", pitches=str(pj), max=5))
    md = (proj / "edit/verification/graphics-gaps-v1.md").read_text()
    pts = json.loads(bank("pitches", "--video", vid, "--json"))
    checks["recorded_in_bank"] = len(pts) == 1 and pts[0]["pitch"] == "P002" and pts[0]["status"] == "pitched" and pts[0]["cut"] == "v1"
    checks["report"] = "## P002 Scan trail" in md and "G01, one number, not a trend" in md and RULE in md
    checks["brief_needs_approval"] = subprocess.run([sys.executable, __file__, "brief", "P002"], capture_output=True, text=True).returncode != 0
    bank("decide", "P002", "--verdict", "approve", "--sid-said", "yes, make it")
    out = subprocess.run([sys.executable, __file__, "brief", "P002"], capture_output=True, text=True).stdout
    checks["brief"] = '"yes, make it"' in out and "--from-pitch P002" in out and "> Since November he has done five scans." in out
    shutil.rmtree(tmp)
    passed = all(checks.values())
    print(json.dumps({"passed": passed, "checks": checks}))
    return 0 if passed else 1


def main():
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("prep"); s.add_argument("video"); s.add_argument("--cut", required=True); s.add_argument("--words")
    s.add_argument("--ignore-covered", action="store_true", help="keep lines that already carry a graphic (back-tests)")
    s.add_argument("--out-dir", help="write the packet here instead of <project>/edit/verification (back-tests)")
    s = sp.add_parser("record"); s.add_argument("video"); s.add_argument("pitches"); s.add_argument("--cut", required=True)
    s.add_argument("--max", type=int, default=MAX_PITCHES); s.add_argument("--out-dir", help="where prep wrote the packet")
    s = sp.add_parser("brief"); s.add_argument("pitch")
    a = ap.parse_args()
    {"prep": c_prep, "record": c_record, "brief": c_brief}[a.cmd](a)


if __name__ == "__main__":
    main()
