#!/usr/bin/env python3
"""One editorial or sketchnote Short version as beats, for the beat review page (tools.review.cuts.beat_review).

    beat_review_data.py data PROJECT vNN                  print the JSON the page draws (reads only)
    beat_review_data.py snapshot PROJECT vNN [--how "…"]  record this round: copy scenes.json and mix-short.json into
                                                          edit/rounds/vNN/ with round.json (render, hashes, what changed)

A beat is one scene of assets/motion/<short>/scenes.json (b01… in timeline order; its scene id is the stable name a
note is anchored to). Each beat carries its spoken words (narration timing.json), the visual plan's beat id when
short-visual-plan.json has one over it, its sound cues (scripts-build/mix-short.json, `[sound, time, dB, reason]`),
the checks that land on it (<render>.verify.json) and whether it changed since the round before (this round's snapshot
against the previous one; without both snapshots nothing is marked). Notes come from the notes ledger
(edit/notes-ledger.json). Take the snapshot when a version's review render is made, before the next edit, so
"changed last round" is true for the round after.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import glob
import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path

from tools.review import review_server as RS
from tools.review.cuts import notes_ledger as NL
from tools.review.review_server import stamp
from tools.shared.paths import active_workspace_root

KINDS = ["picture", "graphics", "speech", "audio", "grade", "other"]


def _workspace_root(start: Path | None = None) -> Path:
    """Resolve the active workspace lazily without requiring studio-plugin at import time."""
    try:
        ws = active_workspace_root(start)
    except FileNotFoundError:
        ws = (Path(start) if start is not None else Path.cwd()).expanduser().resolve()
    if ws.name == "workspace" and (ws.parent / "studio-plugin").is_dir():
        return ws.parent
    return ws


def __getattr__(name: str):
    if name == "ROOT":
        return _workspace_root()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def vnum(v: str) -> int:
    m = re.match(r"v0*(\d+)", v)
    if not m:
        sys.exit(f"{v}: a version looks like v01")
    return int(m.group(1))


def _contained(project: Path, candidate: str | Path | None) -> Path | None:
    if not candidate:
        return None
    try:
        return RS.resolve_contained(project, candidate)
    except ValueError:
        return None


def _resolve_candidates(project: Path, p: str | Path) -> list[Path]:
    proj = Path(project).resolve()
    raw = Path(p)
    if raw.is_absolute():
        return [raw]
    root = _workspace_root(proj)
    cands = [proj / raw, root / raw]
    active = _workspace_root()
    if active != root:
        cands.append(active / raw)
    return cands


def resolve(project: Path, p: str | None) -> Path | None:
    """Resolve a ledger path strictly inside `project` (accepting project-relative or workspace-relative paths contained in `project`)."""
    if not p or "\x00" in str(p):
        return None
    proj = Path(project).resolve()
    for cand in _resolve_candidates(proj, p):
        resolved = _contained(proj, cand)
        if resolved is not None and resolved.is_file():
            return resolved
    return None


def find_render(project: Path, v: str, ledger: dict | None = None, *, allow_unversioned: bool = False) -> Path | None:
    proj = Path(project).resolve()
    ledger = ledger or NL.load(str(proj))
    reg_raw = (ledger["versions"].get(v) or {}).get("render")
    if reg_raw:
        if "\x00" in str(reg_raw):
            return None
        contained_any = False
        for cand in _resolve_candidates(proj, reg_raw):
            resolved = _contained(proj, cand)
            if resolved is not None:
                contained_any = True
                if resolved.is_file():
                    return resolved
        if not contained_any:
            return None
    n = vnum(v)
    for pattern in ("exports/review/*.mp4", "exports/master/*.mp4"):
        for f in sorted(glob.glob(str(proj / pattern))):
            if re.search(rf"(?:^|[-_])v0*{n}\.mp4$", Path(f).name):
                resolved = _contained(proj, f)
                if resolved is not None and resolved.is_file():
                    return resolved
    if allow_unversioned:
        for pattern in ("exports/review/*.mp4", "exports/master/*.mp4"):
            for f in sorted(glob.glob(str(proj / pattern))):
                if not re.search(r"(?:^|[-_])v0*\d+\.mp4$", Path(f).name):
                    resolved = _contained(proj, f)
                    if resolved is not None and resolved.is_file():
                        return resolved
    return None


def sources(project: Path) -> dict:
    proj = Path(project).resolve()
    # the newest scenes.json wins: a project rebuilt in a new folder (short-v2, short-v3) keeps the old ones
    found = [
        p
        for p in (_contained(proj, f) for f in glob.glob(str(proj / "assets/motion/*/scenes.json")))
        if p is not None and p.is_file()
    ]
    found.sort(key=lambda p: p.stat().st_mtime)
    if found:
        sc = found[-1]
        mix_local = _contained(proj, sc.parent / "mix.json")
        mix_default = _contained(proj, proj / "scripts-build/mix-short.json")
        mix = mix_local if (mix_local is not None and mix_local.is_file()) else mix_default
        return {"kind": "editorial", "scenes": sc, "mix": mix}
    root_sc = _contained(proj, proj / "scenes.json")
    if root_sc is not None and root_sc.is_file():
        mix_local = _contained(proj, proj / "mix.json")
        mix_default = _contained(proj, proj / "scripts-build/mix-short.json")
        mix = mix_local if (mix_local is not None and mix_local.is_file()) else mix_default
        return {"kind": "editorial", "scenes": root_sc, "mix": mix}
    sketch_plan = _contained(proj, proj / "edit/short-edit-plan.json")
    if sketch_plan is not None and sketch_plan.is_file():
        return {"kind": "sketchnote", "scenes": sketch_plan, "mix": None}
    sys.exit(f"{proj.name}: no assets/motion/<short>/scenes.json (editorial) or edit/short-edit-plan.json (sketchnote)")


# Sketchnote Shorts (edit-vertical-short): every review render already carries its own record beside it
# (<cut>.edit.json beats and input hashes, .captions.json word times, .qa.json cut QA), so a version needs no
# snapshot. A beat is one edit-plan beat (B1, B6.1 …); its sound cues are its page's mix-report.json events.

def sketch_renders(project: Path) -> dict[str, Path]:
    proj = Path(project).resolve()
    out = {}
    for f in sorted(proj.glob("exports/review/*.mp4")):
        rf = _contained(proj, f)
        if rf is None or not rf.is_file():
            continue
        ef = _contained(proj, rf.with_suffix(".edit.json"))
        m = re.search(r"-v0*(\d+)\.mp4$", rf.name)
        if m and ef is not None and ef.is_file():
            out[f"v{int(m.group(1)):02d}"] = rf
    return out


def sketch_beats(render: Path) -> list[dict]:
    return [
        dict(id=b["id"], form=b.get("layout"), start=float(b["start"]), end=float(b["start"]) + float(b["seconds"]))
        for b in json.loads(render.with_suffix(".edit.json").read_text(encoding="utf-8"))["beats"]
    ]


def sketch_data(project: Path, v: str, ledger: dict) -> dict:
    project = Path(project).resolve()
    renders = sketch_renders(project)
    render = renders.get(v) or find_render(project, v, ledger)
    edit_file = _contained(project, render.with_suffix(".edit.json")) if render else None
    if not render or edit_file is None or not edit_file.is_file():
        sys.exit(f"{v}: no review render with an .edit.json beside it in exports/review/")
    edit = json.loads(edit_file.read_text(encoding="utf-8"))
    beats_raw = sketch_beats(render)
    cap = _contained(project, render.with_suffix(".captions.json"))
    words = (
        [dict(w=w["word"], t0=float(w["start"]), t1=float(w["end"])) for w in json.loads(cap.read_text(encoding="utf-8"))["words"]]
        if cap is not None and cap.is_file()
        else []
    )
    script = {}
    sp = _contained(project, project / "short-script.json")
    if sp is not None and sp.is_file():
        script = {b["id"]: b.get("text", "") for b in json.loads(sp.read_text(encoding="utf-8")).get("beats", [])}
    plan_file = _contained(project, project / "edit/short-edit-plan.json")
    plan = {b["id"]: b for b in json.loads(plan_file.read_text(encoding="utf-8")).get("beats", [])} if plan_file is not None and plan_file.is_file() else {}
    older = [k for k in renders if vnum(k) < vnum(v)]
    pv = older[-1] if older else None
    prev_beats, changed = {}, {}
    if pv:
        prev_edit = json.loads(renders[pv].with_suffix(".edit.json").read_text(encoding="utf-8"))
        prev_beats = {b["id"]: [b["start"], b["end"]] for b in sketch_beats(renders[pv])}
        hn, ho = edit.get("inputs_sha256") or {}, prev_edit.get("inputs_sha256") or {}
        for b in beats_raw:
            why = []
            if b["id"] not in prev_beats:
                why.append("new beat")
            else:
                if abs((b["end"] - b["start"]) - (prev_beats[b["id"]][1] - prev_beats[b["id"]][0])) > 0.02:
                    why.append("length")
                pic = (plan.get(b["id"]) or {}).get("picture")
                if pic and hn.get(pic) and hn.get(pic) != ho.get(pic):
                    why.append("picture")
            if why:
                changed[b["id"]] = why
    cues = []
    for b in beats_raw:
        pic = (plan.get(b["id"]) or {}).get("picture")
        mr = _contained(project, project / Path(pic).parent / "mix-report.json") if pic else None
        if mr is not None and mr.is_file():
            for e in json.loads(mr.read_text(encoding="utf-8")).get("events") or []:
                t = b["start"] + float(e.get("t", 0))
                if t < b["end"]:
                    name = Path(e.get("sfx") or e.get("file") or "sound").stem
                    cues.append(dict(
                        i=len(cues),
                        sound=f"kit/{name}",
                        kind="kit",
                        name=name,
                        t=round(t, 2),
                        db=e.get("level_db"),
                        reason=e.get("why", ""),
                        beat=b["id"],
                        key=f"kit/{name}@{t:.2f}",
                    ))
    beats = []
    for i, b in enumerate(beats_raw):
        base = b["id"].split(".")[0]
        text = " ".join(w["w"] for w in words if b["start"] <= w["t0"] < b["end"]) or (plan.get(b["id"]) or {}).get("text") or script.get(base, "")
        beats.append(dict(
            n=f"b{i + 1:02d}",
            id=b["id"],
            form=b["form"],
            job=None,
            start=b["start"],
            end=b["end"],
            plan_beat=base,
            text=text,
            changed=changed.get(b["id"], []),
            cues=[c["i"] for c in cues if c["beat"] == b["id"]],
        ))
    checks = []
    qa = _contained(project, render.with_suffix(".qa.json"))
    if qa is None or not qa.is_file():
        checks.append(dict(level="warn", text=f"{render.name} has no .qa.json yet (qa_short_cut.py).", t=None, beat=None))
    else:
        q = json.loads(qa.read_text(encoding="utf-8"))
        starts = {b["id"]: b["start"] for b in beats_raw}
        for c in q.get("checks", []):
            lvl = "ok" if c.get("status") == "pass" else ("fail" if c.get("status") == "fail" else "warn")
            checks.append(dict(level=lvl, text=f"{c['check']}: {c.get('detail', '')}", t=None, beat=None))
            for ln in c.get("lines") or []:
                if ln.get("score", 1) < 0.9:
                    checks.append(dict(
                        level="warn",
                        text=f"Heard words differ from the script ({ln['score']:.2f}): “{ln['line']}”",
                        t=starts.get(ln.get("beat")),
                        beat=ln.get("beat"),
                    ))
    rounds = []
    for k, f in renders.items():
        if vnum(k) > vnum(v):
            continue
        ks = [x for x in renders if vnum(x) < vnum(k)]
        rounds.append(dict(
            version=k,
            at=time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime)),
            render=str(f.relative_to(project)),
            since=ks[-1] if ks else None,
            changed=changed if k == v else {},
            how=None,
        ))
    return dict(
        project=project.name,
        version=v,
        duration=float(edit.get("seconds") or (beats_raw[-1]["end"] if beats_raw else 0)),
        render=render.name,
        render_stamp=stamp(render),
        prev_version=pv,
        prev_beats=prev_beats,
        from_snapshot=True,
        registered=v in ledger["versions"],
        beats=beats,
        cues=cues,
        music=None,
        words=words,
        checks=checks,
        rounds=rounds,
        kinds=KINDS,
        style="sketchnote",
    )


def round_dir(project: Path, v: str) -> Path:
    return project / "edit/rounds" / f"v{vnum(v):02d}"


def prev_round(project: Path, v: str) -> str | None:
    have = sorted(int(p.name[1:]) for p in (project / "edit/rounds").glob("v[0-9]*") if (p / "scenes.json").is_file())
    older = [n for n in have if n < vnum(v)]
    return f"v{older[-1]:02d}" if older else None


def load_round(project: Path, v: str) -> tuple[dict, dict, bool]:
    """(scenes, mix, from_snapshot): the round's snapshot when it has one, else the live files."""
    proj = Path(project).resolve()
    rd, src = round_dir(proj, v), sources(proj)
    snap_scenes = _contained(proj, rd / "scenes.json")
    snap = snap_scenes is not None and snap_scenes.is_file()
    if src["kind"] != "editorial":
        sys.exit("load_round is for editorial Shorts")
    sp = snap_scenes if snap else _contained(proj, src["scenes"])
    mp = _contained(proj, rd / "mix-short.json") if snap else _contained(proj, src["mix"])
    if sp is None or not sp.is_file():
        sys.exit(f"{proj.name}: scenes.json is missing or outside project")
    return json.loads(sp.read_text(encoding="utf-8")), (json.loads(mp.read_text(encoding="utf-8")) if mp is not None and mp.is_file() else {}), snap


def words_of(project: Path, scenes: dict, mix: dict) -> list[dict]:
    proj = Path(project).resolve()
    src = sources(proj)
    cands: list[Path | None] = []
    if scenes.get("caption_words"):
        cands.append(_contained(proj, src["scenes"].parent / scenes["caption_words"]))
    if mix.get("timing") and src.get("mix"):
        cands.append(_contained(proj, src["mix"].parent / mix["timing"]))
    cands.append(_contained(proj, proj / "assets/audio/narration/timing.json"))
    path = next((c for c in cands if c is not None and c.is_file()), None)
    if not path:
        return []
    ws = [(w["w"], float(w["t_s"])) for ln in json.loads(path.read_text(encoding="utf-8"))["lines"] for w in ln["words"]]
    return [dict(w=w, t0=t, t1=ws[i + 1][1] if i + 1 < len(ws) else t + 0.4) for i, (w, t) in enumerate(ws)]


def cues_of(mix: dict) -> list[dict]:
    out = []
    for i, c in enumerate(mix.get("sfx") or []):
        out.append(dict(
            i=i,
            sound=c[0],
            kind=c[0].split("/")[0],
            name=c[0].split("/")[-1],
            t=float(c[1]),
            db=c[2] if len(c) > 2 else None,
            reason=c[3] if len(c) > 3 else "",
        ))
    return out


def scene_at(scenes: list[dict], t: float) -> dict | None:
    return next((s for s in scenes if s["start"] - 1e-6 <= t < s["end"]), scenes[-1] if scenes and t >= scenes[-1]["end"] else None)


def cue_key(c: dict) -> str:
    return f"{c['sound']}@{c['t']:.2f}"


def diff_rounds(now: tuple[dict, dict], before: tuple[dict, dict]) -> dict:
    """{scene id: [what changed]} between two rounds: the scene's own fields, its captions, its sound cues."""
    (sn, mn), (sb, mb) = now, before
    old = {s.get("id"): s for s in sb.get("scenes", [])}
    out: dict[str, list[str]] = {}

    def caps(cfg, s):
        return [c for c in cfg.get("captions", []) if s["start"] <= float(c[0]) < s["end"]]

    def cues(mix, s):
        return sorted((c["sound"], round(c["t"] - s["start"], 2), c["db"], c["reason"]) for c in cues_of(mix) if s["start"] <= c["t"] < s["end"])

    for s in sn.get("scenes", []):
        o, why = old.get(s.get("id")), []
        if o is None:
            why.append("new beat")
        else:
            strip = lambda x: {k: v for k, v in x.items() if k not in ("start", "end")}  # noqa: E731
            if json.dumps(strip(s), sort_keys=True) != json.dumps(strip(o), sort_keys=True):
                why.append("picture")
            if abs((s["end"] - s["start"]) - (o["end"] - o["start"])) > 0.02:
                why.append("length")
            if [c[1] for c in caps(sn, s)] != [c[1] for c in caps(sb, o)]:
                why.append("captions")
            if cues(mn, s) != cues(mb, o):
                why.append("sound")
        if why:
            out[s.get("id")] = why
    return out


def checks_of(render: Path | None, scenes: list[dict], words: list[dict], *, project: Path | None = None) -> list[dict]:
    out = []
    if not render:
        return [dict(level="warn", text="No review render found for this version.", t=None, beat=None)]
    vf = _contained(project or render.parent, render.with_suffix(".verify.json"))
    if vf is None or not vf.is_file():
        return [dict(level="warn", text=f"{render.name} has no verify.json yet (verify_short_render.py).", t=None, beat=None)]
    v = json.loads(vf.read_text(encoding="utf-8"))
    for f in v.get("failures") or []:
        out.append(dict(level="fail", text=str(f), t=None, beat=None))
    lo = v.get("loudness") or {}
    if lo:
        out.append(dict(level="ok", text=f"Loudness {lo.get('lufs')} LUFS, peak {lo.get('peak_db')} dB", t=None, beat=None))
    norm = lambda s: re.sub(r"[^a-z0-9 ]", "", s.lower()).split()  # noqa: E731
    flat = [norm(w["w"])[0] if norm(w["w"]) else "" for w in words]
    for row in v.get("transcript") or []:
        if row.get("score", 1) >= 0.9:
            continue
        head, t = norm(row["sentence"])[:3], None
        for i in range(len(flat) - len(head) + 1):
            if flat[i:i + len(head)] == head:
                t = words[i]["t0"]
                break
        sc = scene_at(scenes, t) if t is not None else None
        out.append(dict(
            level="warn",
            text=f"Heard words differ from the script ({row['score']:.2f}): “{row['sentence']}”",
            t=t,
            beat=sc.get("id") if sc else None,
        ))
    if not any(c["level"] != "ok" for c in out):
        out.insert(0, dict(level="ok", text="verify_short_render.py: no failures", t=None, beat=None))
    return out


def notes_of(ledger: dict, beats: list[dict]) -> list[dict]:
    ids = {b["id"]: b for b in beats}
    notes = []
    for n in ledger["notes"]:
        b = ids.get(n.get("beat"))
        said = NL.note_text(n)
        notes.append(dict(
            id=n["id"],
            version=n["version"],
            at=n["at"],
            t=n["t"],
            t_end=n.get("t_end"),
            kind=n["kind"],
            creator_said=said,
            sid_said=said,
            status=n["status"],
            beat=n.get("beat"),
            cue=n.get("cue"),
            beat_n=b["n"] if b else None,
            gone=bool(n.get("beat")) and not b,
            how=next(
                (h.get("how") or h.get("proposal") for h in reversed(n.get("history", [])) if h.get("event") in ("fixed", "proposed")),
                None,
            ),
        ))
    return notes


def data(project: Path, v: str) -> dict:
    project = Path(project).resolve()
    ledger = NL.load(str(project))
    if sources(project)["kind"] == "sketchnote":
        d = sketch_data(project, v, ledger)
        d["notes"] = notes_of(ledger, d["beats"])
        return d
    render = find_render(project, v, ledger, allow_unversioned=True)
    scenes_cfg, mix, snap = load_round(project, v)
    scenes = scenes_cfg.get("scenes", [])
    words, cues = words_of(project, scenes_cfg, mix), cues_of(mix)
    pv = prev_round(project, v)
    changed, prev_beats, prev_render = {}, {}, None
    if pv and snap:
        ps, pm, _ = load_round(project, pv)
        changed = diff_rounds((scenes_cfg, mix), (ps, pm))
        prev_beats = {s.get("id"): [s["start"], s["end"]] for s in ps.get("scenes", [])}
        prev_render = find_render(project, pv, ledger)
    plan_path = _contained(project, project / "short-visual-plan.json")
    plan = json.loads(plan_path.read_text(encoding="utf-8")).get("beats", []) if plan_path is not None and plan_path.is_file() else []
    beats = []
    for i, s in enumerate(scenes):
        over = max(plan, key=lambda b: min(b["end_s"], s["end"]) - max(b["start_s"], s["start"]), default=None)
        if over and min(over["end_s"], s["end"]) - max(over["start_s"], s["start"]) <= 0:
            over = None
        beats.append(dict(
            n=f"b{i + 1:02d}",
            id=s.get("id") or f"scene-{i + 1}",
            form=s.get("form"),
            job=s.get("job"),
            start=s["start"],
            end=s["end"],
            plan_beat=over["beat_id"] if over else None,
            text=" ".join(w["w"] for w in words if s["start"] <= w["t0"] < s["end"]),
            changed=changed.get(s.get("id"), []),
            cues=[c["i"] for c in cues if s["start"] <= c["t"] < s["end"]],
        ))
    for c in cues:
        sc = scene_at(scenes, c["t"])
        c["beat"] = sc.get("id") if sc else None
        c["key"] = cue_key(c)
    notes = notes_of(ledger, beats)
    rounds = []
    for p in sorted((project / "edit/rounds").glob("v[0-9]*")):
        rj = _contained(project, p / "round.json")
        if rj is not None and rj.is_file():
            rounds.append(json.loads(rj.read_text(encoding="utf-8")))
    total = scenes_cfg.get("total_s") or (scenes[-1]["end"] if scenes else None)
    return dict(
        project=project.name,
        version=v,
        duration=total,
        render=render.name if render else None,
        render_stamp=stamp(render),
        prev_version=pv if prev_render else None,
        prev_beats=prev_beats,
        from_snapshot=snap,
        registered=v in ledger["versions"],
        beats=beats,
        cues=cues,
        music=mix.get("music"),
        words=words,
        notes=notes,
        checks=checks_of(render, scenes, words, project=project),
        rounds=rounds,
        kinds=KINDS,
    )


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def snapshot(project: Path, v: str, how: str = "") -> dict:
    src, rd = sources(project), round_dir(project, v)
    if src["kind"] == "sketchnote":
        sys.exit(f"{project.name} is a sketchnote Short: each review render keeps its own .edit.json, so there is no snapshot to take")
    if (rd / "round.json").is_file():
        sys.exit(f"{rd} already holds this round; a round is recorded once (project histories are append-only)")
    render = find_render(project, v)
    if not render:
        sys.exit(f"{v}: no review render found (exports/review/*-v{vnum(v)}.mp4); render and verify it first")
    rd.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src["scenes"], rd / "scenes.json")
    if src["mix"].is_file():
        shutil.copy2(src["mix"], rd / "mix-short.json")
    pv, changed = prev_round(project, v), {}
    if pv:
        now = (
            json.loads((rd / "scenes.json").read_text(encoding="utf-8")),
            json.loads((rd / "mix-short.json").read_text(encoding="utf-8")) if (rd / "mix-short.json").is_file() else {},
        )
        ps, pm, _ = load_round(project, pv)
        changed = diff_rounds(now, (ps, pm))
    rj = dict(
        version=f"v{vnum(v):02d}",
        at=time.strftime("%Y-%m-%d %H:%M"),
        render=str(render.relative_to(project)),
        render_sha256=sha(render),
        scenes_sha256=sha(rd / "scenes.json"),
        how=how,
        since=pv,
        changed=changed,
    )
    (rd / "round.json").write_text(json.dumps(rj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return rj


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("data"); p.add_argument("project", type=Path); p.add_argument("v")
    p = sub.add_parser("snapshot"); p.add_argument("project", type=Path); p.add_argument("v"); p.add_argument("--how", default="")
    a = ap.parse_args()
    project = a.project.resolve()
    res = data(project, a.v) if a.cmd == "data" else snapshot(project, a.v, a.how)
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
