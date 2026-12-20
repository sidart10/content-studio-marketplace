#!/usr/bin/env python3
"""Motion baseline: prove reference motion graphics still rebuild the same (simplify plan, Phase 0).

    python3 -m tools.motion.baseline [--root <checkout with the project files>] [--out <report folder>]
        [--only photo-moment,sketchnote,transit-map] [--render-dir <dir>] [--snapshot] [--no-render] [--keep-temp]
    python3 -m tools.motion.baseline --self-test

Read-only. Code comes from the checkout running this module; project files come from --root (default: this
checkout). Many builders and renders are uncommitted or git-ignored, so from a scratch worktree pass
--root <workspace-root>. While a piece builds, an audit hook refuses every write, rename or delete under
--root and records every file the build opens outside its own card folder.

Per piece:
  mmg cards (photo-moment, transit-map): the card is rebuilt into a temp folder with mmg.make_project, the code path
  `mmg build` uses, without its writes to the card (no build/, no spec.json save). The fresh build_hash is compared
  with spec.lineage.content_hash (or the recorded snapshot) and with the hash in the render file names. On a mismatch
  the changed build files are listed, a draft is rendered from the temp build and compared with the existing render
  by ffmpeg SSIM; mean SSIM >= 0.99 passes.
  sketchnote pages (no spec, no hash): the page is copied to a temp folder, cues.js is regenerated from cues.json as
  build_short_page.py does, the picture is rendered with the page's pinned HyperFrames and compared by SSIM with
  renders/<page>-picture.mp4.
  transit-map (never rendered from its v2 spec): a snapshot. `--snapshot --render-dir <dir>` renders it once outside
  the repo and records its hash, file manifest and mp4 in baseline-snapshots.json; later runs compare against that.

Writes baseline-<date>.json and baseline-<date>.md (and, with --snapshot, baseline-snapshots.json) to --out.
Exit 0 only if every piece passes. A piece that cannot be checked reports not_checked with the reason, never a pass.
Known gaps (pieces that cannot be rebuilt at all) are listed with reasons and do not change the exit code.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))

import argparse
import copy
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import is_split_mode, resolve_layout

REPORT_DIR = Path("workspace/4-Resources/research/motion-system/2026-11-29-simplify")
SNAPSHOTS = "baseline-snapshots.json"


def _code_root() -> Path:
    return engine_root()


def _report_dir() -> Path:
    if is_split_mode():
        return resolve_layout().state_dir / "motion-baseline"
    return _code_root() / REPORT_DIR


def _default_data_root() -> Path:
    if is_split_mode():
        return resolve_layout().workspace_root
    return _code_root()


def _load_pieces(pieces_path: str | None) -> list[dict]:
    if pieces_path:
        raw = json.loads(Path(pieces_path).read_text(encoding="utf-8"))
        items = raw.get("pieces", raw) if isinstance(raw, dict) else raw
        if not isinstance(items, list):
            raise ValueError(f"--pieces must be a JSON list or {{\"pieces\": [...]}}: {pieces_path}")
        return items
    if is_split_mode():
        return []
    return list(PIECES)
SSIM_PASS = 0.99
# Some pieces do not render the same twice (photo-moment: two renders of one build score SSIM ~0.966, film grain
# differs). For those the bar is the piece's own noise floor: the reference build rendered again sets it, the fresh
# build must come within FLOOR_SLACK of it, and at COARSE size (grain averaged away) it must still reach SSIM_PASS.
FLOOR_SLACK = 0.005
COARSE = 4  # coarse SSIM at a quarter of the width and height (270x480 for a 9:16 1080x1920 piece)
TRANSIT_FONTS = ("Inter-Variable.ttf", "Newsreader-Variable.ttf")

PIECES = [
    {"id": "photo-moment", "kind": "mmg",
     "label": "Documentary photo-moment, shipped (Google buys DeepMind, B1 envelopes hook)",
     "card": "workspace/1-Projects/VID-2026-11-google-buys-deepmind/assets/motion/photo-moment-envelopes-hook-r2-9x16"},
    {"id": "sketchnote", "kind": "sketchnote",
     "label": "Sketchnote page, shipped (AI gets a grade, B4 straw)",
     "card": "workspace/1-Projects/VID-2026-11-ai-gets-a-grade/assets/motion/p-b4-straw"},
    {"id": "transit-map", "kind": "mmg", "variant": "sf-ride", "snapshot": True, "staged_fonts": TRANSIT_FONTS,
     "label": "Transit-map clip Sid picked (direction C, ride one line then pull back)",
     "card": "workspace/4-Resources/research/motion-system/2026-11-23-lemo-opuscar-review/practice/transit-map/"
             "assets/motion/transit-map-lineage-openai-v2"},
]

GAPS = [
    {"id": "archive-story", "label": "Archive Story (NVIDIA origin story)",
     "reason": "its source folders are gone; only the published render survives, so there is nothing to rebuild"},
    {"id": "editorial-short", "label": "Editorial Short (compose-editorial-short)",
     "reason": "one whole HyperFrames composition per Short with real footage and a mix; it does not go through "
               "mmg.make_project and has no content hash, so it needs its own rebuild path (not in Phase 0)"},
    {"id": "chart", "label": "Chart form",
     "reason": "no published chart has both its source card and its render, so there is no reference to compare"},
]


# ---------------------------------------------------------------- read/write guard
class Guard:
    """One audit hook (they cannot be removed), switched on around a build. While on it refuses writes, renames and
    deletes under the protected roots and records every file opened."""

    WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
    MUTATING = {"os.remove", "os.rename", "os.rmdir", "os.mkdir", "shutil.rmtree", "shutil.move", "os.truncate",
                "os.chmod", "os.utime", "os.symlink", "os.link", "shutil.copyfile", "shutil.copytree"}

    def __init__(self):
        self.active = False
        self.protect: list[str] = []
        self.reads: set[str] = set()
        self.blocked: list[str] = []
        sys.addaudithook(self._hook)

    @staticmethod
    def _real(p) -> str | None:
        if isinstance(p, int):
            return None
        try:
            return os.path.realpath(os.fsdecode(p))
        except (TypeError, ValueError):
            return None

    def _guarded(self, path: str | None) -> bool:
        return bool(path) and any(path == r or path.startswith(r + os.sep) for r in self.protect)

    def _hook(self, event, args):
        if not self.active:
            return
        if event == "open":
            path, mode, flags = (list(args) + [None, None, None])[:3]
            p = self._real(path)
            if p is None:
                return
            writes = (isinstance(mode, str) and any(c in mode for c in "wax+")) or \
                     (mode is None and isinstance(flags, int) and flags & self.WRITE_FLAGS)
            if writes:
                if self._guarded(p):
                    self.blocked.append(f"write {p}")
                    raise PermissionError(f"baseline is read-only: refused a write to {p}")
            else:
                self.reads.add(p)
        elif event in self.MUTATING:
            # shutil.copyfile/copytree pass (src, dst): only the destination is a write
            targets = args[1:2] if event in ("shutil.copyfile", "shutil.copytree", "shutil.move", "os.rename",
                                             "os.symlink", "os.link") else args[:1]
            for t in targets:
                p = self._real(t)
                if self._guarded(p):
                    self.blocked.append(f"{event} {p}")
                    raise PermissionError(f"baseline is read-only: refused {event} on {p}")

    @contextmanager
    def on(self, protect):
        self.protect = [os.path.realpath(str(r)) for r in protect]
        self.reads, self.blocked = set(), []
        old_bytecode = sys.dont_write_bytecode
        sys.dont_write_bytecode = True  # importing a card's builder must not leave __pycache__ in the card
        self.active = True
        try:
            yield self
        finally:
            self.active = False
            sys.dont_write_bytecode = old_bytecode


GUARD: Guard | None = None


def guard() -> Guard:
    global GUARD
    if GUARD is None:
        GUARD = Guard()
    return GUARD


def classify_reads(reads, card: Path, data_root: Path, code_root: Path, temp_roots) -> dict:
    """Files the build opened outside its own card, grouped. Python's own library and the temp build are skipped;
    Python modules under the code root are counted, not listed (they are the code under test)."""
    card, data_root, code_root = (Path(os.path.realpath(x)) for x in (card, data_root, code_root))
    temps = [Path(os.path.realpath(t)) for t in temp_roots]
    skip = {Path(os.path.realpath(p)) for p in {sys.prefix, sys.base_prefix, sys.exec_prefix}}
    out = {"other_projects": [], "same_project_other_folders": [], "workspace_other": [], "code_root_files": [],
           "absolute_other": [], "missing": []}
    code_modules = 0
    proj_dir = next((p for p in [card, *card.parents] if p.parent.name in ("1-Projects", "projects")), None)
    for r in sorted(reads):
        p = Path(r)
        if p.suffix == ".pyc" and p.parent.name == "__pycache__":  # name the module, not its bytecode cache
            p = p.parent.parent / (p.name.split(".")[0] + ".py")
        if p == card or card in p.parents or any(t == p or t in p.parents for t in temps) \
                or any(s in p.parents for s in skip) or not p.suffix and p.is_dir():
            continue
        if p.is_dir():
            continue
        if not p.exists():
            if p.suffix != ".pyc":  # bytecode caches are probed, not needed
                out["missing"].append(r)
            continue
        base = data_root if data_root in p.parents else code_root if code_root in p.parents else None
        if base and (base / "workspace") in p.parents:
            rel_ = p.relative_to(base)
            if proj_dir and proj_dir in p.parents:
                out["same_project_other_folders"].append(str(rel_))
            elif "1-Projects" in rel_.parts:
                out["other_projects"].append(str(rel_))
            else:
                out["workspace_other"].append(str(rel_))
        elif code_root in p.parents or data_root in p.parents:
            base = code_root if code_root in p.parents else data_root
            if p.suffix in (".py", ".pyc"):
                code_modules += 1
            else:
                out["code_root_files"].append(("" if base == code_root else "[root] ") + str(p.relative_to(base)))
        else:
            out["absolute_other"].append(r)
    out["code_root_python_modules"] = code_modules
    return out


ABS_RE = re.compile(r"""["'](/""" + r"""Users/[^"']+|/""" + r"""Volumes/[^"']+)["']""")
UP_RE = re.compile(r"""(?:src|href)\s*=\s*["'](\.\./[^"']+)["']|parents\[\d+\]|\.parent\s*/\s*["'][^"']+["']""")


def static_refs(folder: Path) -> list[str]:
    """Absolute paths and climbs out of the folder written into the card's own code (builder.py, *.js, *.html)."""
    found = []
    skip = {"build", "renders", "frames", "checks", "critic", "stills", "node_modules", "__pycache__"}
    for f in sorted(folder.rglob("*")):
        if not f.is_file() or f.suffix not in (".py", ".js", ".html") or skip & set(f.relative_to(folder).parts) \
                or "vendor" in f.relative_to(folder).parts or f.stat().st_size > 2_000_000:
            continue
        text = f.read_text(errors="replace")
        for m in ABS_RE.finditer(text):
            found.append(f"{f.relative_to(folder)}: absolute path {m.group(1)}")
        for m in UP_RE.finditer(text):
            found.append(f"{f.relative_to(folder)}: leaves the folder via {m.group(0)}")
    return sorted(set(found))


# ---------------------------------------------------------------- build manifests and video comparison
def sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def build_manifest(d: Path) -> dict:
    """{relative path: sha256} for the files build_hash covers (same skip rules)."""
    out = {}
    if not d.is_dir():
        return out
    skip_dirs = {"renders", "snapshots-tmp", ".hyperframes", "node_modules"}
    for f in sorted(d.rglob("*")):
        r = f.relative_to(d)
        if not f.is_file() or r.parts[0] in skip_dirs or f.name in ("AGENTS.md", "spec.resolved.json", "probe-flags.json") \
                or (f.name.startswith(".motion-webgl-") and f.suffix == ".html") or f.name.endswith(".motion.json"):
            continue
        out[str(r)] = sha_file(f)
    return out


def manifest_diff(old: dict, new: dict) -> dict:
    return {"added": sorted(set(new) - set(old)), "removed": sorted(set(old) - set(new)),
            "changed": sorted(k for k in set(old) & set(new) if old[k] != new[k])}


def probe_video(p: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                          "stream=width,height,nb_read_packets,r_frame_rate:format=duration", "-of", "json", str(p)],
                         capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    s = j["streams"][0]
    return {"width": int(s["width"]), "height": int(s["height"]), "frames": int(s.get("nb_read_packets") or 0),
            "fps": s.get("r_frame_rate"), "duration_s": round(float(j["format"]["duration"]), 3)}


def ssim(ref: Path, new: Path, work: Path, shrink: int = 1) -> dict:
    """ffmpeg SSIM of `new` against `ref` (both at ref's size, or shrunk `shrink` times by area averaging). Mean and
    worst frame of the All channel."""
    a, b = probe_video(ref), probe_video(new)
    stats = work / f"ssim-{hashlib.sha1(f'{ref}{new}{shrink}'.encode()).hexdigest()[:8]}.log"
    w, h = (a["width"] // shrink // 2 * 2, a["height"] // shrink // 2 * 2)
    flags = "area" if shrink > 1 else "bicubic"
    vf = (f"[0:v]scale={w}:{h}:flags={flags},format=yuv420p[a];[1:v]scale={w}:{h}:flags={flags},format=yuv420p[b];"
          f"[a][b]ssim=stats_file={stats}")
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(ref), "-i", str(new), "-lavfi", vf, "-f", "null", "-"],
                   check=True, capture_output=True)
    vals = []
    for line in stats.read_text().splitlines():
        m = re.search(r"n:(\d+).*All:([0-9.]+|inf)", line)
        if m:
            vals.append((int(m.group(1)), 1.0 if m.group(2) == "inf" else float(m.group(2))))
    if not vals:
        return {"ok": False, "error": "ffmpeg wrote no SSIM values", "ref": a, "new": b}
    mean = sum(v for _, v in vals) / len(vals)
    worst = min(vals, key=lambda x: x[1])
    frames_ok = abs(a["frames"] - b["frames"]) <= 1
    return {"ok": mean >= SSIM_PASS and frames_ok, "mean": round(mean, 5), "size": f"{w}x{h}", "min": round(worst[1], 5),
            "worst_frame": worst[0], "frames_compared": len(vals), "frames_match": frames_ok, "threshold": SSIM_PASS,
            "ref": {"path": str(ref), **a}, "new": {"path": str(new), **b}}


# ---------------------------------------------------------------- mmg cards
@contextmanager
def data_root_patches(mmg, data_root: Path):
    """Point mmg's path lookups at the data root where the code root lacks a file (workspace/ files and git-ignored
    generated assets live only in the main checkout), and make spec saves no-ops. Undone afterwards."""
    orig_resolve, orig_save = mmg.resolve, mmg.save_spec
    notes = []
    code_root = mmg.ROOT

    def resolve(p, spec_dir=None):
        c = orig_resolve(p, spec_dir)
        if not c.exists() and data_root != code_root:
            try:
                alt = data_root / c.relative_to(code_root)
            except ValueError:
                return c
            if alt.exists():
                notes.append(f"resolved {p} from --root")
                return alt
        return c

    def save_spec(p, spec):
        notes.append(f"the builder marked the card dirty (would save {p}); not saved")

    mmg.resolve, mmg.save_spec = resolve, save_spec
    from tools.motion.runtime import textures
    orig_tex = textures.OUT
    alt_tex = data_root / orig_tex.relative_to(code_root) if code_root in orig_tex.parents else None
    if alt_tex and not any(orig_tex.glob("*.png")) and any(alt_tex.glob("*.png")):
        textures.OUT = alt_tex
        notes.append(f"film textures available from --root ({alt_tex.relative_to(data_root)}): git-ignored, absent "
                     "here")
    try:
        yield notes
    finally:
        mmg.resolve, mmg.save_spec, textures.OUT = orig_resolve, orig_save, orig_tex


def render_hashes(card: Path, spec_id: str, vid: str) -> dict:
    """{hash12: [render file names]} for this variant's renders in the card."""
    out: dict[str, list[str]] = {}
    pat = re.compile(rf"^{re.escape(spec_id)}--{re.escape(vid)}--([a-z]+)(?:--mb\d+)?--([0-9a-f]{{12}})\.\w+$")
    for f in sorted((card / "renders").glob("*")) if (card / "renders").is_dir() else []:
        m = pat.match(f.name)
        if m:
            out.setdefault(m.group(2), []).append(f.name)
    return out


def default_render(build: Path, out: Path, fps: float) -> Path:
    from tools.motion.runtime import render
    return render.render(build, out, "mp4", "draft", fps=fps)


def check_mmg(piece, card: Path, data_root: Path, work: Path, opts, snapshots: dict, render_fn=default_render) -> dict:
    from tools.motion import mmg
    res = {"id": piece["id"], "label": piece["label"], "kind": "mmg", "card": str(card)}
    spec_file = card / "spec.json"
    if not spec_file.is_file():
        return {**res, "status": "not_checked", "reason": f"no spec.json at {card}"}
    spec = json.loads(spec_file.read_text())
    vid = piece.get("variant") or (mmg.dget(spec, "styleframes.pick") or {}).get("id")
    res.update(spec_id=spec.get("id"), variant=vid, spec_status=spec.get("status"))
    if not vid:
        return {**res, "status": "not_checked", "reason": "no picked variant and none named for this piece"}
    # A staged copy when the build needs files the card must not get (git-ignored fonts): the card stays untouched.
    src_dir = card
    if piece.get("staged_fonts"):
        src_dir = work / "card"
        shutil.copytree(card, src_dir, ignore=shutil.ignore_patterns("build", "frames", "renders", "checks", "critic",
                                                                     "critic.jsonl", "__pycache__"))
        fonts_dir = mmg.ROOT / "tools/motion/runtime/fonts"
        engine_fonts = src_dir / (mmg.dget(spec, "form_params.engine_dir") or "engine") / "fonts"
        engine_fonts.mkdir(parents=True, exist_ok=True)
        staged = []
        for f in piece["staged_fonts"]:
            srcf = fonts_dir / f if (fonts_dir / f).is_file() else data_root / "tools/motion/runtime/fonts" / f
            if not srcf.is_file():
                return {**res, "status": "not_checked", "reason": f"font {f} missing from tools/motion/runtime/fonts"}
            shutil.copy(srcf, engine_fonts / f)
            staged.append(f"{f} <- {srcf}")
        res["staged"] = {"copy": str(src_dir), "fonts": staged}
    build = work / "build"
    g = guard()
    err = None
    with data_root_patches(mmg, data_root) as notes, g.on([data_root]):
        try:
            _, h, _ = mmg.make_project(copy.deepcopy(spec), src_dir / "spec.json", vid, build)
        except Exception as e:  # report every build failure as data
            err, h = f"{type(e).__name__}: {e}", None
    tex_used = any("/assets/textures/" in r for r in g.reads)
    res["notes"] = sorted(n.replace("available from", "read from") for n in set(notes)
                          if tex_used or not n.startswith("film textures"))
    res["outside_reads"] = classify_reads(g.reads, card, data_root, mmg.ROOT, [work])
    res["static_refs"] = static_refs(card)
    if g.blocked:
        res["blocked_writes"] = list(g.blocked)
    if err:
        return {**res, "status": "fail", "reason": f"build failed: {err}"}
    res["fresh_hash"] = h
    manifest = build_manifest(build)
    res["build_files"] = len(manifest)

    snap = snapshots.get(piece["id"]) if piece.get("snapshot") else None
    if piece.get("snapshot"):
        if opts.snapshot:
            return record_snapshot(piece, res, build, manifest, spec, opts, snapshots, render_fn)
        if not snap:
            return {**res, "status": "not_checked", "reason": "no snapshot recorded yet: run once with --snapshot "
                                                              "--render-dir <dir outside the repo>"}
        expected, ref_manifest = snap["content_hash"], snap.get("manifest") or {}
        ref_render = Path(snap["render"]["path"]) if snap.get("render") else None
        res["expected"] = {"snapshot_hash": expected, "snapshot_at": snap.get("at")}
        hash_ok = h == expected
    else:
        expected = mmg.dget(spec, "lineage.content_hash")
        names = render_hashes(card, spec.get("id"), vid)
        res["expected"] = {"spec_hash": expected, "render_name_hashes": sorted(names)}
        if not expected:
            return {**res, "status": "not_checked", "reason": "the card has no lineage.content_hash to compare with"}
        res["hash_matches_spec"] = h == expected
        res["hash_matches_render_name"] = h[:12] in names
        hash_ok = res["hash_matches_spec"] and res["hash_matches_render_name"]
        ref_manifest = build_manifest(card / "build") if mmg.dget(spec, "lineage.content_hash") else {}
        if (card / "build").is_dir() and mmg.build_hash(card / "build") != expected:
            res["card_build_folder"] = "differs from the spec hash (rebuilt or edited since); file diff is indicative"
        ref_render = pick_reference_render(card, names.get(expected[:12], []) or
                                           [n for v in names.values() for n in v])
    if hash_ok:
        return {**res, "status": "pass", "method": "hash"}
    res["differs"] = manifest_diff(ref_manifest, manifest) if ref_manifest else "no reference build manifest"
    if opts.no_render:
        return {**res, "status": "not_checked", "reason": "hash differs and --no-render skipped the SSIM fallback"}
    if not ref_render or not ref_render.is_file():
        return {**res, "status": "fail" if ref_render is None and not piece.get("snapshot") else "not_checked",
                "reason": f"hash differs and the reference render is missing ({ref_render})"}
    fps = float(mmg.dget(spec, "canvas.fps") or 30)
    new = render_fn(build, work / "fresh-draft.mp4", fps)
    s = ssim(ref_render, new, work)
    res["ssim"] = s
    if s["ok"]:
        return {**res, "status": "pass", "method": "ssim"}
    fail = {**res, "status": "fail", "method": "ssim",
            "reason": f"hash differs and SSIM {s.get('mean')} < {SSIM_PASS} (or frame counts differ)"}
    # Noise floor: is the reference itself reproducible? A snapshot recorded it; otherwise render the build that made
    # the reference render again.
    if not s.get("frames_match"):
        return fail
    if snap:
        floor = (snap.get("render") or {}).get("repeat_ssim")
        if not floor:
            return fail
    else:
        ref_build = card / "build"
        if not ref_build.is_dir() or mmg.build_hash(ref_build) != expected:
            return fail
        again_dir = work / "reference-build"
        shutil.copytree(ref_build, again_dir, ignore=shutil.ignore_patterns("renders"))
        again = render_fn(again_dir, work / "reference-again.mp4", fps)
        floor = ssim(ref_render, again, work)
    coarse = ssim(ref_render, new, work, COARSE)
    res["noise_floor"] = {"ssim_reference_vs_its_own_rerender": floor, "ssim_coarse_fresh": coarse,
                          "slack": FLOOR_SLACK, "coarse_size": coarse["size"]}
    ok = floor.get("frames_match") and s["mean"] >= floor["mean"] - FLOOR_SLACK and coarse["ok"]
    if not ok:
        fail["reason"] += (f"; noise floor {floor.get('mean')} (fresh must be >= floor - {FLOOR_SLACK}), "
                           f"coarse SSIM {coarse.get('mean')}")
        return {**fail, "noise_floor": res["noise_floor"]}
    return {**res, "status": "pass", "method": "ssim_noise_floor",
            "reason": f"not render-deterministic: the reference build re-rendered scores {floor['mean']} against its "
                      f"own render, the fresh build {s['mean']}; coarse {coarse['size']} SSIM {coarse['mean']}"}


def pick_reference_render(card: Path, names) -> Path | None:
    """The draft render when there is one (the SSIM fallback renders a draft), else the first."""
    names = sorted(names, key=lambda n: (0 if "--draft" in n else 1, n))
    return card / "renders" / names[0] if names else None


def record_snapshot(piece, res, build, manifest, spec, opts, snapshots, render_fn) -> dict:
    from tools.motion import mmg
    if not opts.render_dir:
        return {**res, "status": "not_checked", "reason": "--snapshot needs --render-dir (outside the repo)"}
    rdir = Path(opts.render_dir).resolve()
    code_root = _code_root()
    if code_root in rdir.parents or Path(os.path.realpath(opts.root or _default_data_root())) in rdir.parents or rdir == code_root:
        return {**res, "status": "not_checked", "reason": f"--render-dir {rdir} is inside a checkout; use scratch"}
    rdir.mkdir(parents=True, exist_ok=True)
    h = res["fresh_hash"]
    target = rdir / f"{spec['id']}--{res['variant']}--draft--{h[:12]}.mp4"
    fps = float(mmg.dget(spec, "canvas.fps") or 30)
    if not target.is_file():
        render_fn(build, target, fps)
    # render the same build a second time: is this piece render-deterministic? (its noise floor for later runs)
    repeat = ssim(target, render_fn(build, build.parent / "repeat.mp4", fps), build.parent)
    snapshots[piece["id"]] = {"content_hash": h, "variant": res["variant"], "at": _dt.datetime.now().isoformat(timespec="seconds"),
                              "hf_version": hf_version(), "manifest": manifest,
                              "render": {"path": str(target), "quality": "draft", "sha256": sha_file(target),
                                         "repeat_ssim": {k: repeat[k] for k in ("mean", "min", "size", "frames_match")},
                                         **probe_video(target)}}
    return {**res, "status": "snapshot_recorded", "method": "snapshot", "repeat_ssim": repeat,
            "reason": f"snapshot recorded this run (a second render of the same build scores SSIM {repeat['mean']}); "
                      "the next run compares against it", "snapshot_render": str(target)}


# ---------------------------------------------------------------- sketchnote pages
def check_sketchnote(piece, card: Path, data_root: Path, work: Path, opts) -> dict:
    res = {"id": piece["id"], "label": piece["label"], "kind": "sketchnote", "card": str(card)}
    if not (card / "index.html").is_file():
        return {**res, "status": "not_checked", "reason": f"no index.html at {card}"}
    ref = next((r for r in (card / "renders" / f"{card.name}-picture.mp4", card / "renders" / f"{card.name}.mp4")
                if r.is_file()), None)
    copy_dir = work / card.name
    g = guard()
    with g.on([data_root]):
        shutil.copytree(card, copy_dir, ignore=shutil.ignore_patterns("renders", "stills", "index.md", "__pycache__"))
        cfg = json.loads((copy_dir / "sfx.json").read_text()) if (copy_dir / "sfx.json").is_file() else {}
        cues = json.loads((copy_dir / "cues.json").read_text()) if (copy_dir / "cues.json").is_file() else None
    res["outside_reads"] = classify_reads(g.reads, card, data_root, _code_root(), [work])
    res["static_refs"] = static_refs(card)
    src = {k: v for k, v in build_manifest(copy_dir).items()}
    res["source_hash"] = hashlib.sha256(json.dumps(src, sort_keys=True).encode()).hexdigest()
    res["source_files"] = len(src)
    if cues is not None and cfg:
        # the same two lines build_short_page.py writes before it renders
        m = {c["id"]: c["t"] for c in cues["cues"]}
        fresh = ("// generated from cues.json by build_short_page.py; do not edit\n"
                 f"window.CUES = {json.dumps(m)};\nwindow.CUES_DURATION = {cfg['duration_s']};\n")
        old = (card / "cues.js").read_text() if (card / "cues.js").is_file() else ""
        res["cues_js_matches"] = fresh == old
        (copy_dir / "cues.js").write_text(fresh)
    if ref is None:
        return {**res, "status": "not_checked", "reason": "no picture render to compare with"}
    if opts.no_render:
        return {**res, "status": "not_checked", "reason": "no content hash for a sketchnote page; --no-render skipped "
                                                          "the SSIM render"}
    from tools.motion.explainer.build_short_page import HYPERFRAMES
    res["renderer"] = HYPERFRAMES
    new = work / f"{card.name}-picture.mp4"
    try:
        subprocess.run(["npx", "--yes", HYPERFRAMES, "render", str(copy_dir), "-q", "delivery", "-o", str(new), "--quiet"],
                       check=True, capture_output=True, text=True, cwd=work)
    except subprocess.CalledProcessError as e:
        return {**res, "status": "not_checked", "reason": f"render failed: {(e.stderr or e.stdout or '')[-400:]}"}
    s = ssim(ref, new, work)
    res["ssim"] = s
    ok = s["ok"] and res.get("cues_js_matches", True)
    why = None if ok else ("cues.js would change" if s["ok"] else f"SSIM {s.get('mean')} < {SSIM_PASS} or frame counts differ")
    return {**res, "status": "pass" if ok else "fail", "method": "ssim", "reason": why}


# ---------------------------------------------------------------- report
def hf_version() -> str:
    from tools.motion.runtime.versions import HF_VERSION
    return HF_VERSION


def git_head(root: Path) -> str | None:
    r = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() or None


def markdown(report: dict) -> str:
    L = ["---", "type: report", f"date: {report['at'][:10]}",
         'description: "Motion baseline (simplify plan Phase 0): do the reference motion pieces still rebuild the '
         'same? Generated by tools/motion/baseline.py; regenerate, do not edit."', "---", "",
         f"# Motion baseline, {report['at'][:10]}", "",
         f"Code: `{report['code_root']}` at {report['code_head']}. Project files read from `{report['data_root']}`. "
         f"HyperFrames {report['hf_version']}. Pass: build hash matches, or SSIM mean >= {SSIM_PASS}; a piece that does "
         f"not render the same twice must come within {FLOOR_SLACK} of its own noise floor and reach {SSIM_PASS} at "
         f"1/{COARSE} size.", "",
         f"**Overall: {'PASS' if report['ok'] else 'NOT PASSING'}** (exit {report['exit_code']})", "",
         "| Piece | Status | How | Detail |", "|---|---|---|---|"]
    for p in report["pieces"]:
        detail = []
        if p.get("fresh_hash"):
            detail.append(f"hash {p['fresh_hash'][:12]}")
        if "hash_matches_spec" in p:
            detail.append(f"spec {'=' if p['hash_matches_spec'] else '!='}, render name "
                          f"{'=' if p['hash_matches_render_name'] else '!='}")
        if p.get("ssim"):
            s = p["ssim"]
            detail.append(f"SSIM mean {s.get('mean')} min {s.get('min')} ({s.get('frames_compared')} frames)")
        if p.get("reason"):
            detail.append(p["reason"])
        L.append(f"| {p['label']} | {p['status']} | {p.get('method', '')} | {'; '.join(detail)} |")
    L += ["", "## Outside dependencies (files each build opened outside its own card)", ""]
    for p in report["pieces"]:
        o = p.get("outside_reads") or {}
        L.append(f"**{p['id']}**")
        for k in ("other_projects", "same_project_other_folders", "workspace_other", "code_root_files", "absolute_other",
                  "missing"):
            if o.get(k):
                L.append(f"- {k.replace('_', ' ')}: " + ", ".join(f"`{x}`" for x in o[k]))
        if not any(o.get(k) for k in ("other_projects", "same_project_other_folders", "workspace_other",
                                       "code_root_files", "absolute_other")) and not p.get("static_refs"):
            L.append("- none outside the card (a render subprocess is not traced; the card's code names no outside path)")
        if o.get("code_root_python_modules"):
            L.append(f"- python modules under the code root: {o['code_root_python_modules']}")
        for s in p.get("static_refs") or []:
            L.append(f"- in the card's code: {s}")
        for n in p.get("notes") or []:
            L.append(f"- note: {n}")
        if p.get("differs") and isinstance(p["differs"], dict):
            d = p["differs"]
            L.append(f"- build files that differ: changed {d['changed']}, added {d['added']}, removed {d['removed']}")
        L.append("")
    L += ["## Known gaps (not rebuilt)", ""] + [f"- **{g['label']}**: {g['reason']}" for g in report["gaps"]]
    if report.get("snapshot_render"):
        L += ["", f"Transit-map snapshot render (outside the repo): `{report['snapshot_render']}`"]
    return "\n".join(L) + "\n"


def run(opts) -> int:
    code_root = _code_root()
    data_root = Path(opts.root).resolve() if opts.root else _default_data_root().resolve()
    out_dir = Path(opts.out).resolve() if opts.out else _report_dir()
    pieces = _load_pieces(getattr(opts, "pieces", None))
    snap_file = out_dir / SNAPSHOTS
    snapshots = json.loads(snap_file.read_text()) if snap_file.is_file() else {}
    only = set(filter(None, (opts.only or "").split(",")))
    results = []
    top = Path(tempfile.mkdtemp(prefix="motion-baseline-"))
    try:
        for piece in pieces:
            if only and piece["id"] not in only:
                continue
            card = data_root / piece["card"]
            work = top / piece["id"]
            work.mkdir()
            say(f"{piece['id']}: {card}")
            try:
                if piece["kind"] == "mmg":
                    r = check_mmg(piece, card, data_root, work, opts, snapshots)
                else:
                    r = check_sketchnote(piece, card, data_root, work, opts)
            except Exception as e:  # never let one piece hide the others
                r = {"id": piece["id"], "label": piece["label"], "card": str(card), "status": "not_checked",
                     "reason": f"harness error: {type(e).__name__}: {e}"}
            say(f"  -> {r['status']}{': ' + r['reason'] if r.get('reason') else ''}")
            results.append(r)
    finally:
        if opts.keep_temp:
            say(f"temp kept: {top}")
        else:
            shutil.rmtree(top, ignore_errors=True)
    ok_states = {"pass"} | ({"snapshot_recorded"} if opts.snapshot else set())
    ok = bool(results) and all(r["status"] in ok_states for r in results)
    code = 0 if ok else 1
    report = {"at": _dt.datetime.now().isoformat(timespec="seconds"), "code_root": str(code_root),
              "code_head": git_head(code_root), "data_root": str(data_root), "data_head": git_head(data_root),
              "hf_version": hf_version(), "ssim_pass": SSIM_PASS, "ok": ok, "exit_code": code, "pieces": results,
              "gaps": GAPS, "snapshot_render": next((r.get("snapshot_render") for r in results if r.get("snapshot_render")),
                                                    (snapshots.get("transit-map") or {}).get("render", {}).get("path"))}
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = report["at"][:10]
    (out_dir / f"baseline-{stamp}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    (out_dir / f"baseline-{stamp}.md").write_text(markdown(report))
    if opts.snapshot:
        snap_file.write_text(json.dumps(snapshots, indent=1) + "\n")
    print(json.dumps({"ok": ok, "pieces": {r["id"]: r["status"] for r in results},
                      "report": str(out_dir / f"baseline-{stamp}.json")}, indent=1))
    return code


def say(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- self-test
SELF_BUILDER = '''
from pathlib import Path
HERE = Path(__file__).resolve().parent
def from_spec(spec, params, ctx):
    kit = (HERE.parent / "other-kit" / "colour.txt").read_text().strip()
    if params.get("write_into_card"):
        (HERE / "leak.txt").write_text("x")
    body = f'<div id="box" style="width:200px;height:200px;background:{kit}"></div>'
    return body, "tl.to('#box', {x: 100, duration: 1}, 0);", "", (), {}
'''


def _self_card(root: Path, colour="red", write_into_card=False) -> Path:
    card = root / "workspace/1-Projects/VID-test/assets/motion/card"
    (card / "renders").mkdir(parents=True, exist_ok=True)
    kit = card.parent / "other-kit"
    kit.mkdir(exist_ok=True)
    (kit / "colour.txt").write_text(colour)
    (card / "builder.py").write_text(SELF_BUILDER)
    spec = {"id": "card", "form": "test-form", "variant": "plain", "status": "verified", "duration_s": 1.0,
            "canvas": {"w": 320, "h": 240, "fps": 30, "aspect": "4:3"}, "handles": {"head": 0, "tail": 0},
            "build": {"builder": "builder.py"}, "form_params": {"write_into_card": write_into_card},
            "styleframes": {"variants": [{"id": "v1", "params": {}}], "pick": {"id": "v1", "by": "sid", "sid_said": "ok"}},
            "lineage": {"content_hash": None}}
    (card / "spec.json").write_text(json.dumps(spec))
    return card


def _clip(path: Path, colour: str, grain_seed: int | None = None) -> Path:
    vf = f"drawbox=x=0:y=0:w=320:h=240:color={colour}@0.6:t=fill" if colour != "none" else "null"
    if grain_seed is not None:  # film grain that differs per render, like the photo-moment lens
        vf += f",noise=alls=6:allf=t:all_seed={grain_seed}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=1", "-vf", vf,
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def self_test() -> int:
    from tools.motion import mmg
    checks = []

    def ok(name, cond, detail=""):
        checks.append((name, bool(cond)))
        print(f"{'PASS' if cond else 'FAIL'} {name}{': ' + str(detail) if detail and not cond else ''}")

    piece = {"id": "self", "label": "synthetic card", "card": "workspace/1-Projects/VID-test/assets/motion/card"}
    with tempfile.TemporaryDirectory(prefix="motion-baseline-selftest-") as td:
        td = Path(td)
        root, work = td / "root", td / "work"
        opts = argparse.Namespace(no_render=False, snapshot=False, render_dir=None, root=str(root))
        card = _self_card(root)
        before = {str(p): p.stat().st_mtime_ns for p in card.rglob("*")}
        mmg.UNWIRED.setdefault(("test-form", "plain"), ())

        # first build to learn the hash; with no lineage hash it must be not_checked, never a pass
        w = work / "a"
        w.mkdir(parents=True)
        r = check_mmg(piece, card, root, w, opts, {})
        ok("no reference hash -> not_checked", r["status"] == "not_checked", r)
        h = r.get("fresh_hash")
        ok("synthetic card builds", bool(h), r.get("reason"))
        ok("sibling kit read is reported", any("other-kit/colour.txt" in x for x in
                                               (r.get("outside_reads") or {}).get("same_project_other_folders", [])), r.get("outside_reads"))
        ok("card untouched by the build", {str(p): p.stat().st_mtime_ns for p in card.rglob("*")} == before)
        shutil.copytree(w / "build", card / "build")  # what mmg build would have left in the card

        # pass path: spec and render name carry the fresh hash
        spec = json.loads((card / "spec.json").read_text())
        spec["lineage"]["content_hash"] = h
        (card / "spec.json").write_text(json.dumps(spec))
        ref = _clip(card / "renders" / f"card--v1--draft--{h[:12]}.mp4", "none")
        w = work / "b"
        w.mkdir()
        r = check_mmg(piece, card, root, w, opts, {})
        ok("matching hash -> pass", r["status"] == "pass" and r.get("method") == "hash", r)

        # hash differs (kit colour changed): SSIM fallback, identical render -> pass, different render -> fail
        (card.parent / "other-kit" / "colour.txt").write_text("blue")
        w = work / "c"
        w.mkdir()
        r = check_mmg(piece, card, root, w, opts, {}, render_fn=lambda b, o, fps: _clip(o, "none"))
        ok("hash differs, same picture -> pass by SSIM", r["status"] == "pass" and r.get("method") == "ssim", r)
        ok("changed build file is named", "index.html" in (r.get("differs") or {}).get("changed", []), r.get("differs"))
        w = work / "d"
        w.mkdir()
        r = check_mmg(piece, card, root, w, opts, {}, render_fn=lambda b, o, fps: _clip(o, "red"))
        ok("hash differs, different picture -> fail", r["status"] == "fail" and r["ssim"]["mean"] < SSIM_PASS, r.get("ssim"))
        seeds = iter(range(100, 200))
        ref.unlink()
        _clip(ref, "none", grain_seed=7)
        w = work / "d2"
        w.mkdir()
        r = check_mmg(piece, card, root, w, opts, {}, render_fn=lambda b, o, fps: _clip(o, "none", next(seeds)))
        ok("grainy piece, same picture -> pass at its noise floor", r["status"] == "pass"
           and r.get("method") == "ssim_noise_floor", {k: r.get(k) for k in ("status", "reason", "ssim")})
        w = work / "d3"
        w.mkdir()
        r = check_mmg(piece, card, root, w, opts, {},
                      render_fn=lambda b, o, fps: _clip(o, "none" if "reference" in o.name else "red", next(seeds)))
        ok("grainy piece, different picture -> fail", r["status"] == "fail", {k: r.get(k) for k in ("status", "reason")})
        w = work / "e"
        w.mkdir()
        r = check_mmg(piece, card, root, w, argparse.Namespace(**{**vars(opts), "no_render": True}), {})
        ok("hash differs with --no-render -> not_checked", r["status"] == "not_checked", r)

        # a builder that writes into its card is refused and fails
        card2 = _self_card(td / "root2", write_into_card=True)
        w = work / "f"
        w.mkdir()
        r = check_mmg(piece, card2, td / "root2", w, opts, {})
        ok("write into the card is refused -> fail", r["status"] == "fail" and not (card2 / "leak.txt").exists()
           and r.get("blocked_writes"), r)

        # missing card -> not_checked
        w = work / "g"
        w.mkdir()
        r = check_mmg(piece, td / "nowhere", root, w, opts, {})
        ok("missing card -> not_checked", r["status"] == "not_checked", r)

        # snapshot piece without a snapshot -> not_checked; then recorded, then compared
        sp = {**piece, "snapshot": True}
        spec["lineage"]["content_hash"] = None
        (card / "spec.json").write_text(json.dumps(spec))
        w = work / "h"
        w.mkdir()
        r = check_mmg(sp, card, root, w, opts, {})
        ok("snapshot piece without snapshot -> not_checked", r["status"] == "not_checked", r)
        snaps: dict = {}
        w = work / "i"
        w.mkdir()
        sopts = argparse.Namespace(**{**vars(opts), "snapshot": True, "render_dir": str(td / "snaprender")})
        r = check_mmg(sp, card, root, w, sopts, snaps, render_fn=lambda b, o, fps: _clip(o, "none"))
        ok("snapshot recorded", r["status"] == "snapshot_recorded" and "self" in snaps, r)
        w = work / "j"
        w.mkdir()
        r = check_mmg(sp, card, root, w, opts, snaps)
        ok("snapshot rebuild -> pass", r["status"] == "pass", r)

    n = sum(1 for _, c in checks if c)
    print(f"{n}/{len(checks)} pass")
    return 0 if n == len(checks) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=None, help="checkout or workspace holding the project files (read only)")
    ap.add_argument("--out", help="report folder (default: state_dir/motion-baseline in split mode, REPORT_DIR in embedded mode)")
    ap.add_argument("--pieces", help="optional JSON file defining baseline pieces (list or {\"pieces\": [...]})")
    ap.add_argument("--only", help="comma list of piece ids: " + ",".join(p["id"] for p in PIECES))
    ap.add_argument("--render-dir", help="where --snapshot renders the transit-map clip (outside any checkout)")
    ap.add_argument("--snapshot", action="store_true", help="record the snapshot pieces' baseline")
    ap.add_argument("--no-render", action="store_true", help="hash checks only; pieces needing a render are not_checked")
    ap.add_argument("--keep-temp", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
