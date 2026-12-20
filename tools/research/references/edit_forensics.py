#!/usr/bin/env python3
"""Measure how an outside creator edits, frame by frame, with local models only.

For an edit-style study Sid asked for (2026-10-18, Justyn Berkovits): his downloaded Shorts/Reels go in, and
out come cut lists, sampled frames, CLIP and EmbeddingGemma frame vectors, camera-move estimates (zoom,
pan, shake), on-screen text boxes (Apple Vision OCR), unsupervised frame clusters (the creator's "device
vocabulary", named by eye from contact sheets) and per-video and per-group statistics.

Media and outputs stay in the study's git-ignored folder; nothing is sent to a cloud service, and the frames
are study material only, never assets. Runs gently (nice 10, waits under memory pressure or heat).

  edit_forensics.py extract  --videos <dir> --out <study>/forensics [--fps 2] [--only ID ...]
  edit_forensics.py embed    --out <study>/forensics [--gemma] [--gemma-step 10]  # CLIP every frame, Gemma on shot keyframes (+ every N s)
  edit_forensics.py motion   --out <study>/forensics                # zoom / pan / shake between frames
  edit_forensics.py ocr      --out <study>/forensics [--every 2] [--accurate]   # text boxes on every Nth frame
  (software tutorials: extract --width 1280 from a 1080p download, then ocr --accurate; 480p UI text is unreadable)
  edit_forensics.py transcribe --out <study>/forensics              # local whisper.cpp, word timings + wpm
  edit_forensics.py cluster  --out <study>/forensics --k 28         # k-means + one contact sheet per cluster
  edit_forensics.py cluster  --out <study>/forensics-b --centroids <study>/forensics/clusters/centroids.npy
                                                                   # comparison set mapped onto set A's devices
  edit_forensics.py label    --out <study>/forensics --names names.json   # {"c03": "split face/screen", ...}
  edit_forensics.py report   --out <study>/forensics --meta meta.jsonl [--group-by period]
  edit_forensics.py query    --out <study>/forensics "phone filming a laptop screen"   # Gemma text->frame search

Output layout: frames/<id>/000123.jpg (t = n / fps), videos/<id>.json (probe, cuts, loudness, silence),
vectors/clip/<id>.npy, vectors/gemma/<id>.npz (keyframe times + vectors), motion/<id>.json, ocr/<id>.json,
clusters/{assign.json, cNN.jpg, centroids.npy}, report.json and report.md.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared import venv

venv.reexec_in_analysis_venv("open_clip")
from tools.editing.shared.frame_forensics import (
    VIDEO_EXT,
    contact_sheet,
    find_cuts,
    loudness,
    probe,
    scene_scores,
    silences,
)
from tools.shared import throttle
from tools.shared.vision import ocr_text_boxes


def sh(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def log(msg):
    print(msg, flush=True)


def videos_in(out, only=None):
    ids = sorted(p.stem for p in (out / "videos").glob("*.json"))
    return [i for i in ids if not only or i in only]


def frame_paths(out, vid):
    return sorted((out / "frames" / vid).glob("*.jpg"))


def load_video(out, vid):
    return json.loads((out / "videos" / f"{vid}.json").read_text())


# ---------------------------------------------------------------- extract

def cmd_extract(a):
    out = a.out; (out / "videos").mkdir(parents=True, exist_ok=True)
    throttle.be_background()
    files = sorted(p for p in a.videos.iterdir() if p.suffix.lower() in VIDEO_EXT)
    for p in files:
        vid = p.stem
        if a.only and vid not in a.only:
            continue
        rec = out / "videos" / f"{vid}.json"
        if rec.exists() and not a.redo:
            continue
        throttle.wait_until_ok(log)
        try:
            info = probe(p)
            times, scores = scene_scores(p)
            cuts = find_cuts(times, scores)
            fdir = out / "frames" / vid; fdir.mkdir(parents=True, exist_ok=True)
            scale = f",scale='min({a.width},iw)':-2" if a.width else ""
            sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(p), "-vf", f"fps={a.fps}{scale}",
                "-q:v", "4", "-start_number", "0", str(fdir / "%06d.jpg")])
            snd = loudness(p) if info["has_audio"] else {}
            sil = silences(p) if info["has_audio"] else []
        except subprocess.CalledProcessError as e:
            log(f"{vid}: failed {e.stderr[-200:] if e.stderr else e}"); continue
        bounds = [0.0, *cuts, info["duration"]]
        shots = [[round(s, 3), round(e, 3)] for s, e in zip(bounds, bounds[1:]) if e - s > 0.05]
        rec.write_text(json.dumps({"id": vid, "source": str(p), "frame_fps": a.fps, **info, **snd, "cuts": cuts,
                                   "shots": shots, "silences": sil}, indent=1))
        mins = info["duration"] / 60 or 1
        log(f"{vid}: {info['duration']:.1f}s {len(cuts)} cuts ({len(cuts) / mins:.1f}/min) {snd.get('lufs')} LUFS")


# ---------------------------------------------------------------- embed

def cmd_embed(a):
    import numpy as np
    import torch
    import open_clip
    from PIL import Image

    out = a.out; throttle.be_background()
    cdir = out / "vectors/clip"; cdir.mkdir(parents=True, exist_ok=True)
    model, _, pre = open_clip.create_model_and_transforms("hf-hub:laion/CLIP-ViT-B-32-laion2B-s34B-b79K")
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    model.eval().to(dev)
    for vid in videos_in(out, a.only):
        dst = cdir / f"{vid}.npy"
        if dst.exists():
            continue
        throttle.wait_until_ok(log)
        paths = frame_paths(out, vid); vecs = []
        for i in range(0, len(paths), 64):
            batch = torch.stack([pre(Image.open(p).convert("RGB")) for p in paths[i:i + 64]]).to(dev)
            with torch.no_grad():
                v = model.encode_image(batch).float()
            vecs.append((v / v.norm(dim=-1, keepdim=True)).cpu().numpy())
        np.save(dst, np.concatenate(vecs).astype(np.float16) if vecs else np.zeros((0, 512), np.float16))
        log(f"{vid}: clip {len(paths)} frames")
    if not a.gemma:
        return
    try:
        from tools.footage.engine.footage_engine import embedder
    except ImportError as exc:
        raise SystemExit("embed --gemma requires optional tools.footage.engine.footage_engine.embedder") from exc
    gdir = out / "vectors/gemma"; gdir.mkdir(parents=True, exist_ok=True)
    for vid in videos_in(out, a.only):
        dst = gdir / f"{vid}.npz"
        if dst.exists():
            continue
        throttle.wait_until_ok(log)
        rec, paths = load_video(out, vid), frame_paths(out, vid)
        fps = rec["frame_fps"]
        idx = sorted({min(len(paths) - 1, int((s + e) / 2 * fps)) for s, e in rec["shots"]}) if paths else []
        if paths and a.gemma_step:  # screen tutorials rarely cut: also embed a frame every N seconds
            idx = sorted(set(idx) | set(range(0, len(paths), max(1, round(a.gemma_step * fps)))))
        vecs = embedder.encode_images([str(paths[i]) for i in idx]) if idx else np.zeros((0, 768))
        np.savez(dst, t=np.array([i / fps for i in idx]), v=np.asarray(vecs, np.float16))
        log(f"{vid}: gemma {len(idx)} shot keyframes")


# ---------------------------------------------------------------- motion

def cmd_motion(a):
    """Similarity transform between consecutive frames inside a shot: scale (zoom), shift (pan), jitter."""
    import cv2
    import numpy as np

    out = a.out; (out / "motion").mkdir(exist_ok=True); throttle.be_background()
    orb = cv2.ORB_create(800)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    for vid in videos_in(out, a.only):
        dst = out / "motion" / f"{vid}.json"
        if dst.exists():
            continue
        throttle.wait_until_ok(log)
        rec, paths = load_video(out, vid), frame_paths(out, vid)
        fps, cuts = rec["frame_fps"], rec["cuts"]
        steps, prev = [], None
        for i, p in enumerate(paths):
            img = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
            kp, des = orb.detectAndCompute(img, None)
            t0, t1 = (i - 1) / fps, i / fps
            if prev is not None and des is not None and prev[1] is not None and not any(t0 < c <= t1 for c in cuts):
                m = bf.match(prev[1], des)
                if len(m) >= 12:
                    src = np.float32([prev[0][x.queryIdx].pt for x in m]); dst_pts = np.float32([kp[x.trainIdx].pt for x in m])
                    M, inl = cv2.estimateAffinePartial2D(src, dst_pts, method=cv2.RANSAC, ransacReprojThreshold=3)
                    if M is not None and inl is not None and inl.sum() >= 10:
                        s = math.hypot(M[0, 0], M[1, 0])
                        steps.append({"t": round(t1, 2), "scale": round(s, 4), "dx": round(float(M[0, 2]), 1),
                                      "dy": round(float(M[1, 2]), 1), "inliers": int(inl.sum())})
            prev = (kp, des)
        zoom_steps = [x for x in steps if abs(x["scale"] - 1) > 0.015]
        dst.write_text(json.dumps({"id": vid, "steps": steps, "zoom_steps": len(zoom_steps),
                                   "zoom_in_steps": sum(x["scale"] > 1.015 for x in steps),
                                   "zoom_out_steps": sum(x["scale"] < 0.985 for x in steps)}, indent=0))
        log(f"{vid}: {len(steps)} steps, {len(zoom_steps)} zooming")


# ---------------------------------------------------------------- ocr

def vision_text(path, accurate=False):
    result = ocr_text_boxes(Path(path), accurate=accurate)
    if result.status != "ok":
        return []
    return [
        {
            "text": item["text"],
            "conf": round(float(item["confidence"]), 2),
            "x": round(float(item["x"]), 3),
            "y": round(float(item["y"]), 3),
            "w": round(float(item["w"]), 3),
            "h": round(float(item["h"]), 3),
        }
        for item in result.items
    ]


def cmd_ocr(a):
    out = a.out; (out / "ocr").mkdir(exist_ok=True); throttle.be_background()
    for vid in videos_in(out, a.only):
        dst = out / "ocr" / f"{vid}.json"
        if dst.exists():
            continue
        throttle.wait_until_ok(log)
        rec, paths = load_video(out, vid), frame_paths(out, vid)
        frames = [{"t": round(i / rec["frame_fps"], 2), "boxes": vision_text(p, a.accurate)}
                  for i, p in enumerate(paths) if i % a.every == 0]
        dst.write_text(json.dumps({"id": vid, "every": a.every, "frames": frames}))
        log(f"{vid}: ocr {len(frames)} frames")


# ---------------------------------------------------------------- transcribe

WHISPER_MODEL = Path.home() / ".local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin"


def cmd_transcribe(a):
    """Word-timed transcript of each video's own audio with local whisper.cpp (no re-download, not billed)."""
    out = a.out; tdir = out / "transcripts"; tdir.mkdir(exist_ok=True); throttle.be_background()
    for vid in videos_in(out, a.only):
        dst = tdir / f"{vid}.json"
        rec = load_video(out, vid)
        if dst.exists() or not rec.get("has_audio"):
            continue
        throttle.wait_until_ok(log)
        wav = tdir / f"{vid}.wav"
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", rec["source"], "-ar", "16000", "-ac", "1", str(wav)])
        sh(["whisper-cli", "-m", str(WHISPER_MODEL), "-f", str(wav), "-l", "en", "-ml", "1", "-sow", "-oj",
            "-of", str(tdir / vid), "-np"])
        wav.unlink(missing_ok=True)
        raw = json.loads((tdir / f"{vid}.json").read_text())
        words = [{"w": s["text"].strip(), "start": s["offsets"]["from"] / 1000, "end": s["offsets"]["to"] / 1000}
                 for s in raw.get("transcription", []) if s["text"].strip()]
        spoken = words[-1]["end"] - words[0]["start"] if words else 0
        dst.write_text(json.dumps({"id": vid, "text": " ".join(w["w"] for w in words), "words": words,
                                   "wpm": round(len(words) / spoken * 60) if spoken else None}, indent=0))
        log(f"{vid}: {len(words)} words")


# ---------------------------------------------------------------- cluster / label / query

def all_clip(out, ids):
    import numpy as np

    rows, keys = [], []
    for vid in ids:
        f = out / "vectors/clip" / f"{vid}.npy"
        if f.exists():
            v = np.load(f).astype("float32"); rows.append(v); keys += [(vid, i) for i in range(len(v))]
    return (np.concatenate(rows) if rows else np.zeros((0, 512), "float32")), keys


def cmd_cluster(a):
    import numpy as np
    from sklearn.cluster import KMeans

    out = a.out; cdir = out / "clusters"; cdir.mkdir(exist_ok=True)
    X, keys = all_clip(out, videos_in(out, a.only))
    if a.centroids:  # map a comparison set onto another set's named vocabulary instead of new clusters
        C = np.load(a.centroids)
        labels = ((X[:, None, :] - C[None, :, :]) ** 2).sum(-1).argmin(1)
        k = len(C)
    else:
        km = KMeans(n_clusters=a.k, n_init=4, random_state=0).fit(X)
        labels, k = km.labels_, a.k
    np.save(cdir / "centroids.npy", C if a.centroids else km.cluster_centers_)
    assign = {}
    for (vid, i), c in zip(keys, labels):
        assign.setdefault(vid, []).append(int(c))
    (cdir / "assign.json").write_text(json.dumps(assign))
    rng = np.random.default_rng(0)
    for c in range(k):
        members = [k for k, lab in zip(keys, labels) if lab == c]
        if not members:
            continue
        n_videos = len({v for v, _ in members})
        pick = [members[j] for j in rng.choice(len(members), min(24, len(members)), replace=False)]
        contact_sheet([frame_paths(out, v)[i] for v, i in pick], cdir / f"c{c:02d}.jpg")
        log(f"c{c:02d}: {len(members)} frames in {n_videos} videos")


def cmd_label(a):
    names = json.loads(a.names.read_text())
    (a.out / "clusters" / "names.json").write_text(json.dumps(names, indent=1))
    log(f"saved {len(names)} cluster names")


def cmd_query(a):
    import numpy as np
    try:
        from tools.footage.engine.footage_engine import embedder
    except ImportError as exc:
        raise SystemExit("query requires optional tools.footage.engine.footage_engine.embedder") from exc

    out = a.out; q = embedder.encode_query([a.text])[0]
    hits = []
    for f in (out / "vectors/gemma").glob("*.npz"):
        d = np.load(f); v = d["v"].astype("float32")
        if len(v):
            s = v @ q
            hits += [(float(s[j]), f.stem, float(d["t"][j])) for j in range(len(s))]
    for s, vid, t in sorted(hits, reverse=True)[: a.n]:
        log(f"{s:.3f}  {vid}  {t:6.1f}s")


# ---------------------------------------------------------------- report

def text_stats(ocr):
    """Caption-like boxes (lower half, short) vs title-like boxes (upper third)."""
    cap, title, frames_with_text = [], [], 0
    for fr in ocr["frames"]:
        if fr["boxes"]:
            frames_with_text += 1
        for b in fr["boxes"]:
            words = len(b["text"].split())
            if b["y"] > 0.5 and words <= 7:
                cap.append(b)
            elif b["y"] < 0.33:
                title.append(b)
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else None  # noqa: E731
    return {"text_frame_share": round(frames_with_text / max(1, len(ocr["frames"])), 2),
            "caption_boxes": len(cap), "caption_h_med": med([b["h"] for b in cap]),
            "caption_y_med": med([b["y"] for b in cap]),
            "caption_words_med": med([len(b["text"].split()) for b in cap]),
            "caption_upper_share": round(sum(b["text"].isupper() for b in cap) / len(cap), 2) if cap else None,
            "title_boxes": len(title), "title_frame_share": round(
                sum(any(b["y"] < 0.33 for b in fr["boxes"]) for fr in ocr["frames"]) / max(1, len(ocr["frames"])), 2)}


def cmd_report(a):
    out = a.out
    meta = {}
    for m in a.meta or []:
        for line in m.read_text().splitlines():
            if line.strip():
                d = json.loads(line); meta[d["id"]] = d
    names = {}
    nf = out / "clusters/names.json"
    if nf.exists():
        names = json.loads(nf.read_text())
    assign = json.loads((out / "clusters/assign.json").read_text()) if (out / "clusters/assign.json").exists() else {}
    rows = []
    for vid in videos_in(out, a.only):
        rec = load_video(out, vid); m = meta.get(vid, {})
        dur = rec["duration"] or 1
        shots = [e - s for s, e in rec["shots"]]
        speech_gaps = sum(e - s for s, e in rec["silences"] if s > 0.3 and e < dur - 0.3)
        row = {"id": vid, "upload_date": m.get("upload_date"), "views": m.get("view_count"),
               "comments": m.get("comment_count"), "duration": round(dur, 1),
               "cuts_per_min": round(len(rec["cuts"]) / (dur / 60), 1),
               "median_shot": round(sorted(shots)[len(shots) // 2], 2) if shots else None,
               "lufs": rec.get("lufs"), "lra": rec.get("lra"), "internal_silence_s": round(speech_gaps, 2)}
        mo = out / "motion" / f"{vid}.json"
        if mo.exists():
            d = json.loads(mo.read_text()); n = max(1, len(d["steps"]))
            row["zooming_share"] = round(d["zoom_steps"] / n, 2)
            row["zoom_in_per_min"] = round(d["zoom_in_steps"] / (dur / 60), 1)
            row["shake_px_med"] = sorted(abs(x["dx"]) + abs(x["dy"]) for x in d["steps"])[n // 2] if d["steps"] else None
        oc = out / "ocr" / f"{vid}.json"
        if oc.exists():
            row.update(text_stats(json.loads(oc.read_text())))
        if vid in assign:
            labs = assign[vid]; share = {}
            for c in labs:
                key = names.get(f"c{c:02d}", f"c{c:02d}")
                share[key] = share.get(key, 0) + 1
            row["devices"] = {k: round(v / len(labs), 2) for k, v in sorted(share.items(), key=lambda kv: -kv[1])}
        rows.append(row)
    (out / "report.json").write_text(json.dumps(rows, indent=1))

    def period(r):
        d = r.get("upload_date") or ""
        return "2025" if d < "20260101" else "2026-H1" if d < "20260701" else "2026-Jul-Sep" if d < "20261010" else "2026-Oct-EDIT"

    groups = {}
    for r in rows:
        groups.setdefault(period(r) if a.group_by == "period" else "all", []).append(r)
    med = lambda xs: (sorted(xs)[len(xs) // 2] if xs else None)  # noqa: E731
    keys = ["duration", "cuts_per_min", "median_shot", "lufs", "internal_silence_s", "zooming_share",
            "zoom_in_per_min", "text_frame_share", "caption_h_med", "caption_y_med", "caption_words_med",
            "title_frame_share"]
    lines = ["| group | n | " + " | ".join(keys) + " |", "|---|---|" + "---|" * len(keys)]
    for g, rs in sorted(groups.items()):
        vals = [med([r[k] for r in rs if r.get(k) is not None]) for k in keys]
        lines.append(f"| {g} | {len(rs)} | " + " | ".join("" if v is None else str(v) for v in vals) + " |")
    dev_lines = []
    for g, rs in sorted(groups.items()):
        tot = {}
        for r in rs:
            for k, v in (r.get("devices") or {}).items():
                tot[k] = tot.get(k, 0) + v
        top = sorted(tot.items(), key=lambda kv: -kv[1])[:12]
        dev_lines.append(f"- **{g}**: " + ", ".join(f"{k} {v / len(rs):.0%}" for k, v in top))
    (out / "report.md").write_text("# Edit forensics report\n\nMedians per group.\n\n" + "\n".join(lines) +
                                   "\n\n## Device share (mean share of frames)\n\n" + "\n".join(dev_lines) + "\n")
    log((out / "report.md").read_text())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    def add(name, fn):
        p = sub.add_parser(name); p.set_defaults(fn=fn)
        p.add_argument("--out", type=Path, required=True); p.add_argument("--only", nargs="*")
        return p
    p = add("extract", cmd_extract); p.add_argument("--videos", type=Path, required=True)
    p.add_argument("--fps", type=float, default=2); p.add_argument("--redo", action="store_true")
    p.add_argument("--width", type=int, default=360, help="frame width; 0 keeps the source size. Software "
                   "tutorials need >=1280 from a 1080p source for OCR to read panel labels (480p sources fail)")
    p = add("embed", cmd_embed); p.add_argument("--gemma", action="store_true")
    p.add_argument("--gemma-step", type=float, default=0, help="also embed one frame every N seconds (Gemma)")
    add("motion", cmd_motion)
    p = add("ocr", cmd_ocr); p.add_argument("--every", type=int, default=2)
    p.add_argument("--accurate", action="store_true", help="Vision accurate mode: slower, reads small UI text")
    add("transcribe", cmd_transcribe)
    p = add("cluster", cmd_cluster); p.add_argument("--k", type=int, default=28)
    p.add_argument("--centroids", type=Path, help="assign to these centroids (another set's clusters/centroids.npy) instead of k-means")
    p = add("label", cmd_label); p.add_argument("--names", type=Path, required=True)
    p = add("report", cmd_report); p.add_argument("--meta", type=Path, nargs="*")
    p.add_argument("--group-by", choices=["period", "all"], default="period")
    p = add("query", cmd_query); p.add_argument("text"); p.add_argument("--n", type=int, default=20)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
