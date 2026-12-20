#!/usr/bin/env python3
"""Where is each post? Ties live posts to the piece they came from, and shows every piece's coverage by platform.

The releases bank (releases.yaml) knows every live post. A post found on a profile (the daily check's sweep) starts
`unmatched`: we know it's live, not which piece it is. This script reads each project's pieces (Shorts in
publish/derivatives/shorts/, masters in exports/master/, carousels and copy in publish/social/, captions) and scores
every unmatched post against them by its opening words, so matching is a lookup with evidence, not a guess.

    M=tools.posting.match_posts
    python3 -m $M inventory [--vid VID]          # the pieces each project has, with the text each is matched on
    python3 -m $M match [--vid VID]              # proposals: certain / likely / none, with the evidence
    python3 -m $M match --apply                  # ties the certain ones (releases.py match); the rest stay for Sid
    python3 -m $M coverage [--vid VID] [--write] # piece x platform: live, scheduled, queued, missing

Certain = the post's opening words appear in exactly one piece's text (or score >= 0.88 with a clear gap to the
next piece). Anything else is listed for Sid with the two best candidates. Nothing is posted or changed on a platform.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from tools.shared.paths import checkout_python_env, repo_root
from tools.shared.workspace_layout import resolve_layout
from tools.shared.venv import reexec_in_workspace_venv

def _layout():
    return resolve_layout()


def _root_dir() -> Path:
    override = globals().get("ROOT")
    if override is not None:
        return Path(override)
    layout = _layout()
    return layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root


def _projects_dir() -> Path:
    override = globals().get("PROJECTS")
    return Path(override) if override is not None else _layout().projects_dir


def _archive_dir() -> Path:
    override = globals().get("ARCHIVE")
    return Path(override) if override is not None else _layout().archive_dir


def _reg_path() -> Path:
    override = globals().get("REG")
    return Path(override) if override is not None else _layout().releases_path


def _queue_path() -> Path:
    override = globals().get("QUEUE")
    return Path(override) if override is not None else _layout().post_queue_path


def _coverage_path() -> Path:
    override = globals().get("COVERAGE")
    return Path(override) if override is not None else (_layout().releases_path.parent / "coverage.md")


def __getattr__(name: str):
    if name == "ROOT":
        return _root_dir()
    if name == "PROJECTS":
        return _projects_dir()
    if name == "ARCHIVE":
        return _archive_dir()
    if name == "REG":
        return _reg_path()
    if name == "QUEUE":
        return _queue_path()
    if name == "COVERAGE":
        return _coverage_path()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


PLATFORMS = ("youtube", "instagram", "tiktok", "linkedin", "x")
MAIN_SCENES = ("main", "longform", "explainer", "full", "short", "vlog")


def yaml_load(path: Path):
    try:
        import yaml
    except ImportError:
        reexec_in_workspace_venv("yaml")
        raise
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def words(t: str) -> list[str]:
    t = re.sub(r"https?://\S+", " ", str(t or "").lower().replace("’", "'"))
    return [w.replace("'", "") for w in re.findall(r"[a-z0-9']+", t)]


def read(p: Path, n: int = 4000) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")[:n]
    except OSError:
        return ""


def srt_text(p: Path) -> str:
    return " ".join(l for l in read(p, 3000).splitlines() if l.strip() and not re.match(r"^\d+$|^\d\d:", l.strip()))


# ---------- inventory
def pieces(proj: Path) -> dict[str, dict]:
    """asset -> {kind, texts, files}. Asset ids follow releases.py: a master's scene-id (variants -music/-youtube
    folded in), a derivative Short's slug, <slug>--carousel, <section>--thread / --text-post for copy."""
    out: dict[str, dict] = {}

    def add(asset: str, kind: str, *texts: str, file: str | None = None):
        # releases.py match accepts only lowercase slugs: file stems with capitals, underscores or dots are normalised
        head, _, tail = asset.rpartition("--") if "--" in asset else (asset, "", "")
        asset = re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "-", head.lower())).strip("-") + (f"--{tail}" if tail else "")
        p = out.setdefault(asset, {"kind": kind, "texts": [], "files": []})
        p["texts"] += [t for t in texts if t and len(words(t)) >= 3]
        if file:
            p["files"].append(file)

    man = yaml_load(proj / "content-manifest.yaml") if (proj / "content-manifest.yaml").is_file() else {}
    short_project = "short" in str(man.get("format") or "")
    title = (man.get("packaging") or {}).get("title") if isinstance((man.get("packaging") or {}).get("title"), str) else None
    main_texts = [man.get("working_title") or "", title or ""]
    for folder in ("publish/captions", "publish/muse"):
        main_texts += [read(f) for f in sorted((proj / folder).glob("*.txt"))]
    main_texts.append(read(proj / "publish/description.txt"))
    main_texts += [read(f) for f in sorted((proj / "exports/master").glob("*--description--*.txt"))[-2:]]
    main_texts += [read(proj / n, 6000) for n in ("publish/post-package.md", "publish/publish-package.md")]
    pk_title = (man.get("packaging") or {}).get("title")
    if isinstance(pk_title, dict):
        main_texts += [str(v) for v in pk_title.values()]
    # masters
    for f in sorted((proj / "exports/master").glob("*--publish-master--*.mp4")):
        scene = f.name.split("--publish-master--")[0]
        base = re.sub(r"-(music|youtube|clean)$", "", scene)
        if base in MAIN_SCENES or base.startswith("longform"):
            add(base, "short" if short_project and "9x16" in f.name else "long", *main_texts, file=str(f.relative_to(proj)))
        else:
            add(base, "short", base.replace("-", " "), file=str(f.relative_to(proj)))
    # derivative Shorts
    d = proj / "publish/derivatives/shorts"
    queue = {}
    if (d / "posting-queue.json").is_file():
        for p in json.loads(read(d / "posting-queue.json", 10**7) or "{}").get("posts", []):
            queue[p.get("slug")] = p
    caps = json.loads(read(d / "captions.json", 10**7) or "{}") if (d / "captions.json").is_file() else {}
    for sd in sorted(x for x in d.glob("s*") if x.is_dir()) if d.is_dir() else []:
        slug, q = sd.name, queue.get(sd.name, {})
        texts = [q.get("yt_title", ""), q.get("hook", ""), q.get("x_line", ""), *(v for v in (caps.get(slug) or {}).values() if isinstance(v, str))]
        texts += [read(f) for f in sorted(sd.glob("**/*.txt"))]
        texts += [srt_text(f) for f in sorted(sd.glob("*.srt"))[:1]]
        sc = read(sd / "script.md")
        texts.append(" ".join(l for l in sc.splitlines() if l.strip() and not l.startswith(("#", "---", ">", "|", "-")))[:1200])
        add(slug, "short", *texts, file=str(sd.relative_to(proj)))
    # social pieces
    social = proj / "publish/social"
    for cd in sorted((social / "carousels").glob("*/")) if (social / "carousels").is_dir() else []:
        add(f"{cd.name}--carousel", "carousel", cd.name.replace("-", " "), read(cd / "index.md", 1500),
            *(read(f) for f in sorted(cd.glob("*.txt"))), file=str(cd.relative_to(proj)))
    for f in sorted(social.glob("*.txt")) if social.is_dir() else []:
        kind = "thread" if "thread" in f.stem else "text-post"
        add(f"{f.stem}--{kind}", kind, read(f), file=str(f.relative_to(proj)))
    for f in sorted((social / "copy").glob("*.md")) if (social / "copy").is_dir() else []:
        text = read(f, 10**6)
        heads = list(re.finditer(r"^#{2,4} ([^\n]+)$", text, re.MULTILINE))
        for i, m in enumerate(heads):
            head = m.group(1).strip()
            body = text[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
            if re.search(r"check|selection|content map|hook|part \d", head, re.IGNORECASE):
                continue
            if head.lower().startswith("carousel"):   # a carousel's caption belongs to the carousel itself
                hw = set(words(head))
                car = next((a for a in out if a.endswith("--carousel") and set(words(a[: -len("--carousel")])) <= hw), None)
                if car:
                    out[car]["texts"].append(body[:3000])
                    continue
            items = list(re.finditer(r"^\*\*([A-Z])\. ([^*\n]+)\*\*[^\n]*\n(.*?)(?=^\*\*[A-Z]\. |\Z)", body, re.MULTILINE | re.DOTALL))
            if "single" in head.lower() and items:   # single posts: **E. Title** then the post
                for it in items:
                    slug = "-".join(words(it.group(2)))[:40].strip("-")
                    add(f"{f.stem}-{it.group(1).lower()}-{slug}--text-post", "text-post", it.group(2), it.group(3)[:2000],
                        file=f"{f.relative_to(proj)}#{it.group(1)}")
                continue
            kind = "thread" if "thread" in head.lower() else "text-post"
            slug = "-".join(words(re.sub(r"\(.*?\)", "", head)))[:48].strip("-")
            body_text = re.sub(r"\*\*\d+/\*\*|\*\*Reply[^\n]*", " ", body)
            add(f"{f.stem}-{slug}--{kind}", kind, head, body_text[:3000], file=f"{f.relative_to(proj)}#{slug}")
    for f in sorted((proj / "publish").glob("*.md")):   # launch post drafts kept beside the package (x-post-draft.md)
        if re.search(r"post|thread", f.stem) and not re.search(r"package|checklist|index", f.stem):
            kind = "thread" if "thread" in f.stem else "text-post"
            add(f"{f.stem}--{kind}", kind, re.sub(r"^#.*$|^Drafted.*$", "", read(f, 6000), flags=re.MULTILINE), file=str(f.relative_to(proj)))
    if not any(d["kind"] in ("short", "long") for d in out.values()):   # no master or cut on disk: the video itself
        add("main", "short" if short_project else "long", *main_texts, *(str(man.get(k) or "") for k in ("title", "final_title", "working_title")))
    return out


def projects(vid: str | None, archived: bool = True) -> list[Path]:
    """Active projects, plus archived ones (their posts stay live after the project is archived)."""
    pool = sorted(_projects_dir().glob("VID-*")) + (sorted(_archive_dir().glob("VID-*")) if archived else [])
    return [p for p in pool if (p / "content-manifest.yaml").is_file() and (not vid or p.name == vid)]


# ---------- matching
def query(row: dict) -> str:
    note = row.get("note") or ""
    note = note.split(" | ")[0]
    m = re.search(r'starts ["“](.+)["”]\.?\s*$|title ["“](.+?)["”]\.?\s*$|caption starts \'(.+?)\';|caption starts \'(.+)\'|timeline: \'(.+?)\'', note)
    return next((g for g in (m.groups() if m else ()) if g), note[:160])


def score(q: str, texts: list[str]) -> float:
    qw = [w for w in words(re.sub(r"\((?:with video|\d+-post thread|AI MEMORY part \d+ of \d+|\d+-page document)\)", "", q, flags=re.I)) if w]
    qw = qw[:12]
    if len(qw) < 3:
        return 0.0
    best = 0.0
    qs = " ".join(qw)
    for t in texts:
        tw = words(t)
        ts = " ".join(tw)
        if qs in ts:
            return 1.0
        if len(qw) >= 5 and " ".join(qw[:5]) in ts:
            best = max(best, 0.9)
        head = " ".join(tw[: len(qw) + 6])
        best = max(best, difflib.SequenceMatcher(None, qs, head).ratio() * 0.95)
    return round(best, 3)


FITS = {"youtube": ("short", "long"), "tiktok": ("short", "long"), "instagram": ("short", "carousel", "long"),
        "linkedin": ("short", "carousel", "text-post", "thread", "long"), "x": ("short", "text-post", "thread", "long")}


def propose(rows: list[dict], vid: str | None) -> list[dict]:
    inv = {p.name: pieces(p) for p in projects(None)}
    out = []
    for r in rows:
        untied = not (r.get("asset") or r.get("master") or r.get("draft"))
        if not (r.get("status") == "unmatched" or r.get("status") == "scheduled" and untied) or (vid and r.get("vid") != vid):
            continue
        q = query(r)
        form = {"reel": "short"}.get(r.get("form"), r.get("form"))
        pool = [(v, a, p) for v, ps in inv.items() if not r.get("vid") or v == r["vid"] for a, p in ps.items()
                if p["kind"] in FITS.get(r["platform"], ("short",))
                and (form in (None, p["kind"]) or form == "short" and p["kind"] == "long"
                     or form in ("text-post", "thread") and p["kind"] in ("thread", "text-post", "short", "long"))]

        def slug_hit(a: str) -> float:   # every word of the piece's name is in the post's opening (e.g. a carousel title)
            sw = [w for w in words(re.sub(r"^s\d+-|--[a-z-]+$", "", a)) if len(w) > 2]
            return 0.9 if len(sw) >= 3 and set(sw) <= set(words(q)) else 0.0
        ranked = sorted(((max(score(q, p["texts"]), slug_hit(a)), v, a, p["kind"]) for v, a, p in pool), reverse=True)
        top = ranked[0] if ranked else (0, None, None, None)
        nxt = next((x for x in ranked[1:] if x[2] != top[2] or x[1] != top[1]), (0, None, None, None))
        certain = top[0] >= 1.0 and nxt[0] < 1.0 or top[0] >= 0.88 and top[0] - nxt[0] >= 0.12
        if not certain and top[0] >= 0.9 and top[0] == nxt[0] and r.get("form") in ("short", "reel"):
            # a Short's caption quotes the long video it was cut from; the cut-down is the more specific piece
            ties = [x for x in ranked if x[0] == top[0]]
            cut = [x for x in ties if x[3] == "short"]
            if len(cut) == 1 and all(x[3] == "long" for x in ties if x is not cut[0]):
                top, nxt, certain = cut[0], next(x for x in ties if x is not cut[0]), True
        videos = [(v, a) for v, a, p in pool if p["kind"] in ("short", "long")]
        if not certain and r.get("vid") and len(videos) == 1 and len(pool) == 1 \
                and r.get("form") in (None, "short", "long", "reel"):
            # a one-video project (a single Short): a video post from it can only be that video
            top = (max(top[0], 0.9), videos[0][0], videos[0][1], "short" if r.get("form") != "long" else "long")
            certain, nxt = True, (0, None, None, None)
        out.append({"release_id": r["release_id"], "platform": r["platform"], "vid": r.get("vid"), "query": q[:90],
                    "verdict": "certain" if certain else "likely" if top[0] >= 0.7 else "none",
                    "best": {"vid": top[1], "asset": top[2], "kind": top[3], "score": top[0]},
                    "next": {"vid": nxt[1], "asset": nxt[2], "score": nxt[0]}})
    return out


def c_inventory(a) -> int:
    for p in projects(a.vid):
        ps = pieces(p)
        print(f"== {p.name} ({len(ps)} pieces)")
        for asset, d in ps.items():
            print(f"  {d['kind']:<10} {asset:<60} {len(d['texts'])} texts")
    return 0


def c_match(a) -> int:
    rows = yaml_load(_reg_path()).get("rows") or []
    props = propose(rows, a.vid)
    applied = []
    for p in props:
        if a.apply and p["verdict"] == "certain":
            b = p["best"]
            ev = f"opening words {p['query'][:60]!r} found in {b['asset']} (score {b['score']}; next best {p['next']['asset']} {p['next']['score']}) by match_posts.py"
            form = {"short": "short", "carousel": "carousel", "text-post": "text-post", "thread": "thread", "long": "long"}.get(b["kind"])
            res = subprocess.run([sys.executable, "-m", "tools.posting.releases", "match", "--release-id", p["release_id"], "--vid", b["vid"],
                                  "--asset", b["asset"], "--evidence", ev] + (["--form", form] if form else []), capture_output=True, text=True, env=checkout_python_env())
            p["applied"] = res.returncode == 0
            applied.append(p["release_id"]) if p["applied"] else p.setdefault("error", (res.stderr or res.stdout).strip()[-200:])
    print(json.dumps({"unmatched": len(props), "certain": sum(p["verdict"] == "certain" for p in props),
                      "likely": sum(p["verdict"] == "likely" for p in props), "none": sum(p["verdict"] == "none" for p in props),
                      "applied": applied, "proposals": props}, indent=1, ensure_ascii=False))
    return 0


# ---------- coverage
def muse_schedule(proj: Path) -> list[dict]:
    """Posts set up in a platform's own scheduler (via Muse or by hand) for a project's Shorts, from
    publish/derivatives/shorts/posting-queue.json: [{asset, platform, at, via}] for every platform not yet posted."""
    f = proj / "publish/derivatives/shorts/posting-queue.json"
    if not f.is_file():
        return []
    out = []
    for p in json.loads(read(f, 10**7) or "{}").get("posts", []):
        s = p.get("scheduled") or {}
        if p.get("status") != "scheduled" or not s:
            continue
        for plat in PLATFORMS:
            if plat in s and not ((p.get("posted") or {}).get(plat)):
                out.append({"asset": p["slug"], "platform": plat, "at": f"{p['date']}T{p.get('time') or '00:00'}", "via": s.get("via") or "scheduler"})
    return out


def coverage(vid: str | None = None) -> dict:
    """{project: {piece: {platform: "live" | "sched" | "queued <time>" | None}}} for every project with something out,
    plus the posts still unmatched. Studio's project drawer and coverage.md both read this."""
    rows = yaml_load(_reg_path()).get("rows") or []
    queued = {}
    q = _queue_path()
    if q.is_file():
        st = {}
        for l in q.read_text(encoding="utf-8").splitlines():
            if l.strip():
                e = json.loads(l)
                st.setdefault(e["id"], {}).update({**e, "status": "queued"} if e["event"] == "queued" else {"status": e["event"]})
        for q in st.values():
            if q.get("status", "queued") == "queued" and q.get("spec"):
                s = q["spec"]
                scene = re.sub(r"-(music|youtube|clean)$", "", Path(str(s.get("master") or "")).name.split("--publish-master--")[0]) or None
                queued[(s["project"], scene, s["platform"])] = q["at"][:16]
    out: dict = {}
    for p in projects(vid):
        ps = pieces(p)
        mine = [dict(r, asset=re.sub(r"-(music|youtube|clean)$", "", r.get("asset") or "")) for r in rows
                if r.get("vid") == p.name and r.get("status") in ("live", "scheduled")]
        for m in muse_schedule(p):   # in a platform's scheduler: counts as scheduled until the post shows up live
            queued.setdefault((p.name, m["asset"], m["platform"]), "sched")
        if not mine and not any(k[0] == p.name for k in queued):
            continue   # nothing out yet (still in production): no gaps to show
        grid = {}
        for asset in list(ps) + sorted({r["asset"] for r in mine if r.get("asset") and r["asset"] not in ps}):
            if ps.get(asset, {}).get("kind") in ("text-post", "thread") and not any(r.get("asset") == asset for r in mine):
                continue   # copy sections that never went out are drafts, not gaps
            cells = {}
            for plat in PLATFORMS:
                hit = [r for r in mine if r.get("asset") == asset and r["platform"] == plat]
                q = queued.get((p.name, asset, plat))
                cells[plat] = ("live" if any(r["status"] == "live" for r in hit) else "sched" if hit or q == "sched"
                               else f"queued {q}" if q else None)
            grid[asset] = {"kind": ps.get(asset, {}).get("kind"), "platforms": cells}
        out[p.name] = grid
    return {"projects": out, "unmatched": [r for r in rows if r.get("status") == "unmatched"]}


def c_coverage(a) -> int:
    cov = coverage(a.vid)
    lines = ["# Where each post is", "", "Generated by `publish-video/scripts/match_posts.py coverage --write`; never edit by hand.",
             "live = on the platform · sched = scheduled on the platform · queued = in our post queue · · = not posted", ""]
    for name, grid in cov["projects"].items():
        lines += [f"## {name}", "", "| Piece | " + " | ".join(PLATFORMS) + " |", "|---|" + "---|" * len(PLATFORMS)]
        lines += [f"| {asset} | " + " | ".join(g["platforms"][pl] or "·" for pl in PLATFORMS) + " |" for asset, g in grid.items()]
        lines.append("")
    un = cov["unmatched"]
    lines += [f"## Not matched yet ({len(un)})", ""] + [f"- {r['platform']} {r['url']} ({r.get('vid') or 'no video'}): {query(r)[:80]}" for r in un]
    text = "\n".join(lines) + "\n"
    if a.write:
        cov_path = _coverage_path()
        cov_path.write_text(text, encoding="utf-8")
        root_dir = _root_dir()
        rel_out = str(cov_path.relative_to(root_dir)) if cov_path.is_relative_to(root_dir) else str(cov_path)
        print(json.dumps({"ok": True, "out": rel_out, "unmatched": len(un)}))
    else:
        print(text)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("inventory", "match", "coverage"):
        s = sp.add_parser(name)
        s.add_argument("--vid")
        if name == "match":
            s.add_argument("--apply", action="store_true")
        if name == "coverage":
            s.add_argument("--write", action="store_true")
    a = ap.parse_args()
    return {"inventory": c_inventory, "match": c_match, "coverage": c_coverage}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
