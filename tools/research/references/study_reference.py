#!/usr/bin/env python3
"""Study one reference video's edit and write a recipe: numbers, a pace histogram and lexicon devices.

One entry point over research-creator-content's edit_forensics.py. It fetches a temporary local copy of a URL
(yt-dlp) or reads a local file, runs the local forensics stages (cuts, motion, OCR, as available), measures cut
cadence, a pace histogram, black frames, letterboxing and colour, makes a contact sheet (one frame per shot), and
writes recipe.json + recipe.md. Devices are named by edit-devices lexicon id where the measurements support it,
sorted by the studio's status for that device: have, need (partial or missing here), needs-probe (the numbers
hint at it but do not prove it) and not-wanted (Sid has turned it down).

Media rule: a downloaded copy and its frames live in a temp folder and are deleted at the end unless --keep (then
they move to <out>/raw/, which is git-ignored). A local file passed in is never deleted or moved. The contact sheet
is written to <out>/raw/ too. Nothing goes to a cloud service unless --gemini is passed: that runs
edit-youtube-video/scripts/analyze_reference_gemini.py, is billed per token (a few cents per reel), needs Sid's OK
on the cost, and must run through tools/workspace/with-secrets.sh. Family footage never goes to a cloud model: --gemini is
refused for --family and for local files under the workspace projects, Pictures, Movies or an external volume.

  study_reference.py <url|file> --out <dir> [--keep] [--fps 2] [--no-motion] [--no-ocr]
  tools/workspace/with-secrets.sh python3 study_reference.py <url> --out <dir> --gemini [--gemini-prompt reel|vlog]
  study_reference.py --self-test
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from argparse import Namespace
from datetime import date
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root
from tools.shared.venv import reexec_in_analysis_venv
from tools.shared.workspace_layout import resolve_layout

HERE = Path(__file__).resolve()
PLUGIN = plugin_root()
WORKSPACE = PLUGIN.parent
LEXICON = PLUGIN / "references/edit-devices/lexicon.json"
GEMINI = PLUGIN.parent / "tools/editing/longform/analyze_reference_gemini.py"


def _private_roots() -> list[Path]:
    return [resolve_layout().projects_dir, Path.home() / "Pictures", Path.home() / "Movies", Path("/Volumes")]


def __getattr__(name: str):
    if name == "PRIVATE_ROOTS":
        return _private_roots()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
HIST_BINS = [(0, 0.5), (0.5, 1), (1, 2), (2, 3), (3, 5), (5, 8), (8, None)]
COST_NOTE = ("Gemini analysis is billed per token (a few cents per reel, about $1 to $2 for 30 reels) and needs "
             "Sid's OK on the cost. Run it through tools/workspace/with-secrets.sh. Never for family footage.")


def log(msg):
    print(msg, flush=True)


# ---------------------------------------------------------------- fetch

def is_url(src):
    return bool(re.match(r"https?://", src))


def youtube_url(src):
    return bool(re.search(r"(youtube\.com|youtu\.be)/", src))


def fetch(url, tmp):
    """Download one public video with yt-dlp into tmp/videos; returns (path, info). No cookies, ever."""
    vdir = tmp / "videos"; vdir.mkdir(parents=True, exist_ok=True)
    cmd = ["yt-dlp", "--no-playlist", "--no-progress", "-f", "bv*[height<=1080]+ba/b[height<=1080]/b",
           "--merge-output-format", "mp4", "--write-info-json", "-o", str(vdir / "%(extractor)s-%(id)s.%(ext)s"), url]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"yt-dlp could not fetch {url}: {r.stderr.strip()[-400:]}\n"
                 "If it needs a login, watch it in the in-app browser instead (free visual pass); never export cookies.")
    vids = [p for p in vdir.iterdir() if p.suffix.lower() in {".mp4", ".mov", ".webm", ".mkv", ".m4v"}]
    if not vids:
        sys.exit(f"yt-dlp finished but left no video in {vdir}")
    info = {}
    for j in vdir.glob("*.info.json"):
        d = json.loads(j.read_text())
        info = {k: d.get(k) for k in ("id", "title", "uploader", "uploader_id", "channel", "upload_date",
                                      "duration", "view_count", "like_count", "comment_count", "webpage_url",
                                      "extractor")}
        j.unlink()
    return vids[0], info


def stage_local(path, tmp):
    """Forensics reads a folder of videos; link the file in (never copy or move Sid's media)."""
    vdir = tmp / "videos"; vdir.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", path.stem).strip("-") or "reference"
    link = vdir / f"{stem}{path.suffix.lower()}"
    link.symlink_to(path.resolve())
    return link


def is_private_path(path):
    p = Path(path).resolve()
    return any(p == r or r in p.parents for r in _private_roots())


# ---------------------------------------------------------------- extra ffmpeg probes

def ff(path, vf, audio=False):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), *([] if audio else ["-an"]),
                           "-vf", vf, "-f", "null", "-"], capture_output=True, text=True).stderr


def black_segments(path):
    err = ff(path, "blackdetect=d=0.08:pix_th=0.10")
    return [[round(float(a), 2), round(float(b), 2)]
            for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]


def crop_box(path):
    """Cumulative cropdetect over 1 fps: the area that is ever not black (bars show as a smaller box)."""
    m = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", ff(path, "fps=1,cropdetect=limit=24:round=2:reset=0"))
    return [int(x) for x in m[-1]] if m else None


def colour_stats(path):
    err = ff(path, "fps=2,scale=320:-2,signalstats,metadata=print")
    vals = {k: [float(x) for x in re.findall(rf"lavfi\.signalstats\.{k}=([\d.]+)", err)]
            for k in ("SATAVG", "YAVG", "YLOW", "YHIGH")}
    med = lambda xs: round(sorted(xs)[len(xs) // 2], 1) if xs else None  # noqa: E731
    yavg = vals["YAVG"]
    flashes = [round(i / 2, 1) for i in range(1, len(yavg) - 1)
               if yavg[i] > 225 and yavg[i - 1] < 200 and yavg[i + 1] < 200]
    return {"sat_med": med(vals["SATAVG"]), "luma_med": med(yavg), "ylow_med": med(vals["YLOW"]),
            "yhigh_med": med(vals["YHIGH"]), "flash_frames": flashes, "samples": len(yavg)}


# ---------------------------------------------------------------- measurements

def pct(xs, q):
    if not xs:
        return None
    s = sorted(xs)
    return round(s[min(len(s) - 1, int(q * (len(s) - 1) + 0.5))], 2)


def pace(rec, scene, motion, ocr, ef, black, crop, colour):
    dur = rec["duration"] or 1
    shots = [round(e - s, 3) for s, e in rec["shots"]]
    cuts = rec["cuts"]
    hist = []
    for lo, hi in HIST_BINS:
        n = sum(1 for x in shots if x >= lo and (hi is None or x < hi))
        hist.append({"bin": f"{lo}-{hi}s" if hi else f"{lo}s+", "shots": n,
                     "share": round(n / len(shots), 2) if shots else 0})
    curve = []
    for k in range(int(dur // 10) + (1 if dur % 10 > 0.5 else 0)):
        n = sum(1 for c in cuts if k * 10 <= c < (k + 1) * 10)
        curve.append({"from": k * 10, "to": min(dur, (k + 1) * 10), "cuts": n})
    bursts, run = [], []
    for (s, e), d in zip(rec["shots"], shots):
        if d < 1.0:
            run.append((s, e))
            continue
        if len(run) >= 4:
            bursts.append({"start": run[0][0], "end": run[-1][1], "shots": len(run)})
        run = []
    if len(run) >= 4:
        bursts.append({"start": run[0][0], "end": run[-1][1], "shots": len(run)})
    times, scores = scene
    at_cut = []
    for c in cuts:
        near = [s for t, s in zip(times, scores) if abs(t - c) < 0.02]
        at_cut.append(round(max(near), 3) if near else None)
    low_change = [c for c, s in zip(cuts, at_cut) if s is not None and s < 0.3]
    m = {"duration_s": round(dur, 2), "width": rec.get("width"), "height": rec.get("height"), "fps": rec.get("fps"),
         "orientation": "vertical" if (rec.get("height") or 0) > (rec.get("width") or 0) else "horizontal",
         "has_audio": rec.get("has_audio"), "lufs": rec.get("lufs"), "lra": rec.get("lra"),
         "cuts": len(cuts), "cut_times": cuts, "cut_scene_scores": at_cut,
         "cuts_per_min": round(len(cuts) / (dur / 60), 1),
         "shot_s": {"mean": round(sum(shots) / len(shots), 2) if shots else None, "median": pct(shots, 0.5),
                    "p10": pct(shots, 0.1), "p90": pct(shots, 0.9),
                    "min": round(min(shots), 2) if shots else None, "max": round(max(shots), 2) if shots else None},
         "first_cut_s": cuts[0] if cuts else None, "cuts_in_first_3s": sum(1 for c in cuts if c < 3),
         "low_change_cuts": len(low_change), "low_change_share": round(len(low_change) / len(cuts), 2) if cuts else 0,
         "montage_bursts": bursts,
         "internal_silences": [s for s in rec.get("silences", []) if s[0] > 0.3 and s[1] < dur - 0.3 and s[1] - s[0] >= 0.5],
         "black_segments": black, "crop_box": crop, "colour": colour}
    if motion:
        n = max(1, len(motion["steps"]))
        m["motion"] = {"zooming_share": round(motion["zoom_steps"] / n, 2),
                       "zoom_in_per_min": round(motion["zoom_in_steps"] / (dur / 60), 1),
                       "zoom_out_per_min": round(motion["zoom_out_steps"] / (dur / 60), 1),
                       "shake_px_med": sorted(abs(x["dx"]) + abs(x["dy"]) for x in motion["steps"])[n // 2]
                       if motion["steps"] else None}
    if ocr:
        m["text"] = ef.text_stats(ocr)
    return m, hist, curve


# ---------------------------------------------------------------- devices

def lexicon():
    d = json.loads(LEXICON.read_text())
    return {t["name"]: t for t in d["terms"]}


def evidence(m):
    """(lexicon name, 'measured' | 'probe', why). Only what the numbers support; the rest is for eyes or Gemini."""
    ev = []
    shot, n = m["shot_s"], m["cuts"]
    dur = m["duration_s"]
    if n:
        ev.append(("Hard cut", "measured", f"{n} cuts, {m['cuts_per_min']}/min"))
    if n and (shot["median"] or 9) < 1.5:
        ev.append(("Fast cutting", "measured", f"median shot {shot['median']} s"))
    if (shot["max"] or 0) >= 8:
        ev.append(("Long take", "measured", f"longest shot {shot['max']} s"))
    if m["montage_bursts"]:
        b = m["montage_bursts"]
        ev.append(("Montage cutting", "measured", f"{len(b)} burst(s) of 4+ shots under 1 s, first at {b[0]['start']} s"))
        if m["has_audio"]:
            ev.append(("Beat-synced cut", "probe", "fast bursts with sound; cut-to-beat alignment not measured"))
    if n >= 4 and m["low_change_share"] >= 0.3:
        ev.append(("Jump cut", "measured" if m["low_change_share"] >= 0.5 else "probe",
                   f"{m['low_change_cuts']} of {n} cuts change little of the frame (same background)"))
        ev.append(("Punch-in", "probe", "same-background cuts; check the sheet for a scale change across the cut"))
    if m["internal_silences"]:
        s = m["internal_silences"]
        ev.append(("Silence beat", "probe", f"{len(s)} pause(s) of 0.5 s or more inside the video"))
    blacks = m["black_segments"]
    mid = [b for b in blacks if b[0] > 0.2 and b[1] < dur - 0.2]
    if mid:
        ev.append(("Dip to black / dip to white", "measured", f"{len(mid)} black gap(s) mid-video, first at {mid[0][0]} s"))
    if any(b[0] <= 0.2 or b[1] >= dur - 0.2 for b in blacks):
        ev.append(("Fade in / fade out", "measured", "black at the start or the end"))
    w, h, crop = m["width"] or 0, m["height"] or 0, m["crop_box"]
    if crop and w and h:
        cw, chh = crop[0], crop[1]
        if chh < 0.88 * h and cw >= 0.95 * w:
            ev.append(("Letterbox (cinematic bars)", "measured", f"picture {cw}x{chh} inside {w}x{h}"))
        elif cw < 0.88 * w and chh >= 0.95 * h:
            ev.append(("Pillarbox", "measured", f"picture {cw}x{chh} inside {w}x{h}"))
        elif cw < 0.9 * w and chh < 0.9 * h:
            ev.append(("Windowbox (floating framed image)", "probe", f"picture {cw}x{chh} inside {w}x{h} throughout"))
    col = m["colour"]
    if col.get("sat_med") is not None:
        if col["sat_med"] < 3:
            ev.append(("Black and white", "measured", f"median saturation {col['sat_med']}"))
        elif col["sat_med"] < 20:
            ev.append(("Muted look", "probe", f"median saturation {col['sat_med']} (low)"))
        if (col.get("ylow_med") or 0) > 30:
            ev.append(("Matte look", "probe", f"darkest tenth of pixels sits at {col['ylow_med']} (lifted blacks)"))
    if col.get("flash_frames"):
        ev.append(("Flash transition", "probe", f"single bright frames at {col['flash_frames'][:5]} s"))
    mo = m.get("motion")
    if mo:
        if mo["zooming_share"] >= 0.2:
            ev.append(("Push-in / pull-out", "measured", f"{mo['zooming_share']:.0%} of frame steps are zooming"))
        if mo["zoom_in_per_min"] >= 20:
            ev.append(("Zoom pulse (beat zoom)", "probe", f"{mo['zoom_in_per_min']} zoom-in steps per minute"))
        if (mo["shake_px_med"] or 0) >= 6:
            ev.append(("Camera shake (shake transition)", "probe", f"median frame shift {mo['shake_px_med']} px"))
    tx = m.get("text")
    if tx and tx["caption_boxes"] >= 5:
        words = tx["caption_words_med"] or 9
        if words <= 3:
            ev.append(("Word-by-word captions", "measured", f"{tx['caption_boxes']} caption boxes, median {words} words"))
            if (tx["caption_upper_share"] or 0) >= 0.5:
                ev.append(("Hormozi-style captions", "probe", "short upper-case captions"))
        else:
            ev.append(("Burned-in subtitles", "measured", f"{tx['caption_boxes']} caption boxes, median {words} words"))
    if tx and tx["title_frame_share"] >= 0.15:
        ev.append(("Title card", "probe", f"text in the top third on {tx['title_frame_share']:.0%} of sampled frames"))
    return ev


def gemini_evidence(gem, lex):
    """Lexicon names or aliases Gemini mentions: model claims, so always needs-probe."""
    if not gem:
        return []
    blob = json.dumps(gem.get("analysis", gem)).lower()
    out = []
    for name, t in lex.items():
        for alias in [name, *t.get("aliases", [])]:
            a = re.sub(r"\s*\(.*?\)", "", alias).strip().lower()
            if len(a) >= 5 and re.search(rf"\b{re.escape(a)}\b", blob):
                out.append((name, "probe", f"Gemini mentions '{a}' (model claim, check by eye)"))
                break
    return out


def sort_devices(ev, lex):
    groups = {"have": [], "need": [], "needs_probe": [], "not_wanted": []}
    seen = set()
    for name, kind, why in ev:
        if name in seen:
            continue
        seen.add(name)
        t = lex[name]; st = t["studio"]
        row = {"lexicon_id": st["i"], "name": name, "category": t["category"], "studio_status": st["status"],
               "owner": st.get("owner"), "effort": st.get("effort"), "evidence": why,
               "recipes": st.get("recipes") or [], "devices": st.get("devices") or []}
        if st["status"] == "not-wanted":
            groups["not_wanted"].append(row)
        elif kind == "probe":
            groups["needs_probe"].append(row)
        elif st["status"] == "have":
            groups["have"].append(row)
        else:
            groups["need"].append(row)
    return groups


# ---------------------------------------------------------------- outputs

def write_markdown(r, path):
    m = r["measured"]
    s = m["shot_s"]
    src = r["source"]
    lines = [f"# Edit recipe: {src.get('title') or src['input']}", "",
             f"Studied {r['date']} by study_reference.py. Measured locally; device names are lexicon ids "
             "(`studio-plugin/references/edit-devices/lexicon.json`). Numbers first, then what they suggest.", "",
             "## Source", "",
             f"- Input: {src['input']}" + (f" ({src.get('uploader')}, {src.get('upload_date')})" if src.get("uploader") else ""),
             f"- Media copy: {r['media']['status']}",
             f"- Contact sheet: {r['media'].get('contact_sheet') or 'none'}", "",
             "## Numbers", "",
             f"- {m['duration_s']} s, {m['width']}x{m['height']} {m['orientation']}, {m['fps']} fps"
             + (f", {m['lufs']} LUFS" if m.get("lufs") is not None else ""),
             f"- {m['cuts']} cuts, {m['cuts_per_min']} per minute; first cut at {m['first_cut_s']} s; "
             f"{m['cuts_in_first_3s']} cuts in the first 3 s",
             f"- Shot length: median {s['median']} s, mean {s['mean']} s, 10th to 90th percentile {s['p10']} to {s['p90']} s, "
             f"shortest {s['min']} s, longest {s['max']} s",
             f"- Montage bursts (4+ shots under 1 s): {len(m['montage_bursts'])}",
             f"- Same-background cuts: {m['low_change_cuts']} of {m['cuts']}"]
    if m.get("motion"):
        mo = m["motion"]
        lines.append(f"- Camera motion: {mo['zooming_share']:.0%} of steps zooming, {mo['zoom_in_per_min']} zoom-ins per minute, "
                     f"median shake {mo['shake_px_med']} px")
    if m.get("text"):
        t = m["text"]
        lines.append(f"- On-screen text on {t['text_frame_share']:.0%} of sampled frames; caption boxes {t['caption_boxes']} "
                     f"(median {t['caption_words_med']} words, height {t['caption_h_med']}, y {t['caption_y_med']})")
    c = m["colour"]
    lines += [f"- Colour: median saturation {c.get('sat_med')}, median luma {c.get('luma_med')}, "
              f"darkest tenth {c.get('ylow_med')}, brightest tenth {c.get('yhigh_med')}", "",
              "## Pace histogram (shot lengths)", "", "| bin | shots | share |", "|---|---|---|"]
    for b in r["pace_histogram"]:
        lines.append(f"| {b['bin']} | {b['shots']} | {'#' * round(b['share'] * 20)} {b['share']:.0%} |")
    lines += ["", "## Cuts per 10 seconds", "", " ".join(f"{p['from']}s:{p['cuts']}" for p in r["pace_curve"]) or "none", ""]
    titles = {"have": "Have (the studio can build it now)", "need": "Need (partial or missing here)",
              "needs_probe": "Needs a probe (the numbers hint at it; check the sheet or a watch)",
              "not_wanted": "Not wanted (Sid has turned these down)"}
    for key, title in titles.items():
        lines += [f"## {title}", ""]
        rows = r["devices"][key]
        if not rows:
            lines += ["- none", ""]
            continue
        for d in rows:
            extra = f"; recipes: {', '.join(d['recipes'])}" if d["recipes"] else ""
            lines.append(f"- `lex:{d['lexicon_id']}` {d['name']} ({d['studio_status']}, owner {d['owner']}, "
                         f"effort {d['effort']}): {d['evidence']}{extra}")
        lines.append("")
    lines += ["## What the numbers cannot see", "",
              "Transition styles beyond dips and flashes, type faces and animation, sound design, graphics and "
              "layering. Look at the contact sheet and watch the video in the in-app browser, or, with Sid's OK on "
              "cost, rerun with `--gemini`. " + COST_NOTE, "",
              "## Stages", ""]
    lines += [f"- {k}: {v}" for k, v in r["stages"].items()]
    path.write_text("\n".join(lines) + "\n")


def ensure_ignored(out):
    """The study folder pattern: <out>/raw/ holds third-party media and is git-ignored."""
    gi = out / ".gitignore"
    if not gi.exists() or "raw/" not in gi.read_text():
        with gi.open("a") as f:
            f.write("# Third-party reference media and frames: analysis only, never commit\nraw/\n")
    probe = out / "raw" / "probe.mp4"
    r = subprocess.run(["git", "-C", str(WORKSPACE), "check-ignore", "-q", "--no-index", str(probe)])
    return r.returncode == 0


def contact_sheet(ef, frames_dir, rec, dst, fps):
    paths = sorted(frames_dir.glob("*.jpg"))
    if not paths:
        return None
    mids = [min(len(paths) - 1, int((s + e) / 2 * fps)) for s, e in rec["shots"]] or [0]
    if len(mids) > 36:
        mids = [mids[int(i * len(mids) / 36)] for i in range(36)]
    pick = [paths[i] for i in mids]
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        ef.contact_sheet(pick, dst)
    except ImportError:
        seq = dst.parent / "_sheet"; seq.mkdir(exist_ok=True)
        for k, p in enumerate(pick):
            shutil.copy(p, seq / f"{k:03d}.jpg")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(seq / "%03d.jpg"), "-vf",
                        "scale=180:-2,tile=6x6", "-frames:v", "1", str(dst)], check=True)
        shutil.rmtree(seq)
    return dst if dst.exists() else None


# ---------------------------------------------------------------- main run

def study(a):
    out = a.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    src = a.source
    local = None if is_url(src) else Path(src).expanduser()
    if local and not local.is_file():
        sys.exit(f"no such file: {local}")
    if a.gemini:
        if a.family or (local and is_private_path(local)):
            sys.exit("--gemini refused: family or personal footage never goes to a cloud model.")
        if not os.environ.get("GEMINI_API_KEY"):
            sys.exit("--gemini needs GEMINI_API_KEY: rerun through tools/workspace/with-secrets.sh. " + COST_NOTE)
        log("Cost note: " + COST_NOTE)
    from tools.research.references import edit_forensics as ef

    ignored = ensure_ignored(out)
    tmp = Path(tempfile.mkdtemp(prefix="study-ref-"))
    stages, info = {}, {}
    try:
        if local:
            video = stage_local(local, tmp)
        else:
            log(f"fetching a temporary copy of {src}")
            video, info = fetch(src, tmp)
        fdir = tmp / "forensics"
        ef.cmd_extract(Namespace(out=fdir, videos=video.parent, fps=a.fps, only=None, redo=False, width=360))
        vid = video.stem
        recf = fdir / "videos" / f"{vid}.json"
        if not recf.exists():
            sys.exit("forensics extract failed; see the log above")
        stages["extract"] = "ok"
        rec = json.loads(recf.read_text())
        motion = ocr = None
        for name, fn, ns in (("motion", ef.cmd_motion, Namespace(out=fdir, only=None)),
                             ("ocr", ef.cmd_ocr, Namespace(out=fdir, only=None, every=2, accurate=False))):
            if getattr(a, f"no_{name}"):
                stages[name] = "skipped (flag)"
                continue
            try:
                fn(ns)
                stages[name] = "ok"
                d = json.loads((fdir / name / f"{vid}.json").read_text())
                motion, ocr = (d, ocr) if name == "motion" else (motion, d)
            except (ImportError, ModuleNotFoundError) as e:
                stages[name] = f"skipped ({e.name or e} not installed; build the analysis venv with index-footage/scripts/footage_env.py setup --yes)"
            except Exception as e:  # noqa: BLE001  one stage failing should not lose the others
                stages[name] = f"failed ({type(e).__name__}: {str(e)[:120]})"
        scene = ef.scene_scores(video)
        black, crop, colour = black_segments(video), crop_box(video), colour_stats(video)
        stages["probes"] = "ok (scene scores, blackdetect, cropdetect, signalstats)"
        measured, hist, curve = pace(rec, scene, motion, ocr, ef, black, crop, colour)
        gem = None
        if a.gemini:
            gsrc = src if (not local and youtube_url(src)) else str(video)
            r = subprocess.run([sys.executable, str(GEMINI), "--prompt", a.gemini_prompt, "--out", str(out / "gemini"),
                                gsrc], capture_output=True, text=True)
            stages["gemini"] = (r.stdout.strip() or r.stderr.strip())[-300:]
            hits = sorted((out / "gemini").glob("*.gemini.json"))
            gem = json.loads(hits[-1].read_text()) if hits else None
        else:
            stages["gemini"] = "not run (needs --gemini and Sid's OK on cost)"
        lex = lexicon()
        devices = sort_devices(evidence(measured) + gemini_evidence(gem, lex), lex)
        sheet = contact_sheet(ef, fdir / "frames" / vid, rec, out / "raw" / "contact-sheet.jpg", a.fps)
        (out / "forensics").mkdir(exist_ok=True)
        for sub in ("videos", "motion", "ocr"):
            f = fdir / sub / f"{vid}.json"
            if f.exists():
                d = json.loads(f.read_text())
                if "source" in d:
                    d["source"] = src
                (out / "forensics" / f"{sub}-{vid}.json").write_text(json.dumps(d, indent=1))
        if a.keep:
            raw = out / "raw"; raw.mkdir(exist_ok=True)
            if not local:
                shutil.move(str(video), raw / video.name)
            shutil.move(str(fdir / "frames" / vid), raw / "frames")
            media = f"kept in {raw} (git-ignored: {ignored})"
        else:
            media = "local file left where it was; temp frames deleted" if local else "downloaded copy and frames deleted"
        result = {"version": 1, "date": date.today().isoformat(),
                  "source": {"input": src, "kind": "file" if local else "url", **info},
                  "media": {"status": media, "kept": bool(a.keep), "raw_ignored": ignored,
                            "contact_sheet": str(sheet.relative_to(out)) if sheet else None},
                  "measured": measured, "pace_histogram": hist, "pace_curve": curve, "devices": devices,
                  "stages": stages, "cost_note": COST_NOTE}
        (out / "recipe.json").write_text(json.dumps(result, indent=1))
        write_markdown(result, out / "recipe.md")
        if not ignored:
            log(f"WARNING: {out}/raw/ is not git-ignored; add it before committing anything here.")
        log(f"recipe: {out / 'recipe.md'}")
        return result
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- self-test

SEGMENTS = [("red", 2.0), ("0xE0E0E0", 0.6), ("blue", 0.6), ("yellow", 0.6), ("magenta", 0.6), ("cyan", 3.0),
            ("0x800080", 1.0), ("0xFF8800", 1.6)]  # neighbours differ in brightness, so every join scores as a cut


def self_test():
    """A synthetic clip with known cuts: solid colour shots, a silent audio track, no network, no cloud."""
    lex = lexicon()
    names = {"Hard cut", "Fast cutting", "Long take", "Montage cutting", "Beat-synced cut", "Jump cut", "Punch-in",
             "Silence beat", "Dip to black / dip to white", "Fade in / fade out", "Letterbox (cinematic bars)",
             "Pillarbox", "Windowbox (floating framed image)", "Black and white", "Muted look", "Matte look",
             "Flash transition", "Push-in / pull-out", "Zoom pulse (beat zoom)", "Camera shake (shake transition)",
             "Word-by-word captions", "Hormozi-style captions", "Burned-in subtitles", "Title card"}
    missing = sorted(names - set(lex))
    checks = {"lexicon_names_resolve": not missing}
    with tempfile.TemporaryDirectory(prefix="study-ref-test-") as d:
        d = Path(d)
        clip = d / "synthetic.mp4"
        inputs, filt = [], []
        for k, (c, dur) in enumerate(SEGMENTS):
            inputs += ["-f", "lavfi", "-i", f"color=c={c}:s=360x640:r=30:d={dur}"]
            filt.append(f"[{k}:v]")
        total = sum(x for _, x in SEGMENTS)
        inputs += ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=mono:d={total}"]
        fc = "".join(filt) + f"concat=n={len(SEGMENTS)}:v=1:a=0[v]"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", fc, "-map", "[v]",
                        "-map", f"{len(SEGMENTS)}:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", str(clip)], check=True)
        expected, t = [], 0.0
        for _, dur in SEGMENTS[:-1]:
            t += dur; expected.append(round(t, 2))
        r = study(Namespace(source=str(clip), out=d / "study", keep=False, fps=2, no_motion=False, no_ocr=False,
                            gemini=False, gemini_prompt="reel", family=False))
        m = r["measured"]
        got = m["cut_times"]
        checks["cut_count"] = len(got) == len(expected)
        checks["cut_times_within_0.1s"] = len(got) == len(expected) and all(abs(g - e) <= 0.1 for g, e in zip(got, expected))
        checks["histogram_counts"] = sum(b["shots"] for b in r["pace_histogram"]) == len(SEGMENTS) and \
            r["pace_histogram"][1]["shots"] == 4
        checks["montage_burst"] = len(m["montage_bursts"]) == 1 and m["montage_bursts"][0]["shots"] == 4
        have = {x["name"] for x in r["devices"]["have"] + r["devices"]["need"]}
        checks["devices_named"] = {"Hard cut", "Montage cutting"} <= have
        checks["source_file_kept"] = clip.exists()
        checks["recipe_files"] = (d / "study/recipe.json").exists() and (d / "study/recipe.md").exists()
        checks["contact_sheet"] = (d / "study/raw/contact-sheet.jpg").exists()
        checks["no_media_left"] = not any((d / "study").rglob("*.mp4")) and not (d / "study/raw/frames").exists()
        checks["gemini_not_run"] = r["stages"]["gemini"].startswith("not run")
        try:
            study(Namespace(source=str(WORKSPACE / "workspace/1-Projects/x.mp4"), out=d / "s2", keep=False, fps=2,
                            no_motion=True, no_ocr=True, gemini=True, gemini_prompt="reel", family=False))
            checks["family_refused"] = False
        except SystemExit as e:
            checks["family_refused"] = "refused" in str(e) or "no such file" in str(e)
        try:
            clip2 = d / "fam.mp4"; shutil.copy(clip, clip2)
            study(Namespace(source=str(clip2), out=d / "s3", keep=False, fps=2, no_motion=True, no_ocr=True,
                            gemini=True, gemini_prompt="reel", family=True))
            checks["family_flag_refused"] = False
        except SystemExit as e:
            checks["family_flag_refused"] = "refused" in str(e)
    ok = all(checks.values())
    print(json.dumps({"passed": ok, "checks": checks, "missing_lexicon_names": missing, "cuts": got,
                      "expected": expected}, indent=1))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?", help="a public video URL (YouTube, Instagram, TikTok) or a local file")
    ap.add_argument("--out", type=Path, help="study folder, e.g. workspace/4-Resources/research/creator-studies/<yyyy-mm>-<slug>/<video>")
    ap.add_argument("--keep", action="store_true", help="keep the media copy and frames in <out>/raw/ (git-ignored)")
    ap.add_argument("--fps", type=float, default=2, help="frame sample rate for motion, OCR and the sheet")
    ap.add_argument("--no-motion", action="store_true")
    ap.add_argument("--no-ocr", action="store_true")
    ap.add_argument("--gemini", action="store_true", help="billed Gemini breakdown; needs Sid's OK on cost")
    ap.add_argument("--gemini-prompt", choices=["reel", "vlog"], default="reel")
    ap.add_argument("--family", action="store_true", help="the source is family or personal footage: never cloud")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    reexec_in_analysis_venv("open_clip")
    if a.self_test:
        sys.exit(self_test())
    if not a.source or not a.out:
        ap.error("source and --out are required")
    study(a)


if __name__ == "__main__":
    main()
