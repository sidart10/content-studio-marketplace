#!/usr/bin/env python3
"""Make a creator study's extracted frames searchable: screen text plus EmbeddingGemma 2 picture vectors.

A tutorial study (for example a colourist's Resolve videos) extracts thousands of frames. Most are near
duplicates of the same screen, and the ones that matter (a node graph, a settings dialog, a scope layout)
are hard to find by eye. This tool:

  index   drops near-duplicate frames per folder (256-bit average hash), reads on-screen text with Apple
          Vision (node labels, menu names, numbers) and embeds each kept frame with EmbeddingGemma 2, the
          workspace's one search model (footage_engine/embedder.py). Writes <root>/frame-index/
          frames.jsonl (one row per kept frame: path, folder, seconds, ocr text) and image.npy / text.npy.
  search  ranks kept frames against a description ("node graph with five serial nodes", "project settings
          colour management tab") by a blend of picture similarity and screen-text similarity, and prints
          the best paths with their seconds and a slice of screen text.

    study_frames.py index  <frames-root> [--only id1,id2] [--hamming 10]
    study_frames.py search <frames-root> "description" [--k 20] [--only id] [--text-weight 0.4]

Frames are named f_00010.jpg / ch_00231.jpg (seconds), or f_001.jpg every 2 s for reels (folder ig_*).
Hits are candidates to look at, not findings. Everything stays under the study root (git-ignored .state).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared import venv

venv.reexec_in_analysis_venv("sentence_transformers")

import numpy as np  # noqa: E402

from tools.editing.shared.frame_forensics import ahash, frame_seconds as seconds, hamming_distance  # noqa: E402
from tools.shared.vision import ocr_text_boxes  # noqa: E402


def log(msg):
    print(msg, flush=True)


def vision_text(path):
    result = ocr_text_boxes(Path(path), accurate=True)
    if result.status != "ok":
        return ""
    return " | ".join(item["text"] for item in result.items if float(item["confidence"]) >= 0.3)


def folders(root, only):
    keep = set(only.split(",")) if only else None
    for d in sorted(p for p in root.iterdir() if p.is_dir() and p.name != "frame-index"):
        if keep is None or d.name in keep or d.name.removeprefix("ig_") in keep:
            yield d


def cmd_index(a):
    try:
        from tools.footage.engine.footage_engine import embedder
    except ImportError as exc:
        raise SystemExit("study_frames index requires optional tools.footage.engine.footage_engine.embedder") from exc

    root = a.root.resolve()
    out = root / "frame-index"
    out.mkdir(exist_ok=True)
    rows_path = out / "frames.jsonl"
    rows = [json.loads(x) for x in rows_path.read_text().splitlines()] if rows_path.exists() else []
    done = {r["folder"] for r in rows}
    img_vecs = [np.load(out / "image.npy")] if (out / "image.npy").exists() and rows else []
    txt_vecs = [np.load(out / "text.npy")] if (out / "text.npy").exists() and rows else []
    for d in folders(root, a.only):
        if d.name in done:
            continue
        names = sorted(p.name for p in d.glob("*.jpg"))
        names.sort(key=lambda n: (seconds(d.name, n) or 0, n))
        kept, last = [], None
        for n in names:
            h = ahash(d / n)
            if last is not None and hamming_distance(h, last) <= a.hamming and not n.startswith("ch_"):
                continue
            kept.append(n)
            last = h
        new = []
        for n in kept:
            new.append({"path": str(d / n), "folder": d.name, "t": seconds(d.name, n), "ocr": vision_text(d / n)})
        iv = embedder.encode_images([r["path"] for r in new]) if new else np.zeros((0, embedder.DIM), np.float32)
        tv = embedder.encode_docs([r["ocr"] or "no text" for r in new], titles=[r["folder"] for r in new]) \
            if new else np.zeros((0, embedder.DIM), np.float32)
        rows += new
        img_vecs.append(np.asarray(iv, np.float32))
        txt_vecs.append(np.asarray(tv, np.float32))
        # save after each folder so an interrupted run resumes
        rows_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        np.save(out / "image.npy", np.concatenate(img_vecs))
        np.save(out / "text.npy", np.concatenate(txt_vecs))
        log(f"{d.name}: {len(names)} frames, {len(kept)} kept")
    log(f"index: {len(rows)} frames in {rows_path}")


def cmd_search(a):
    try:
        from tools.footage.engine.footage_engine import embedder
    except ImportError as exc:
        raise SystemExit("study_frames search requires optional tools.footage.engine.footage_engine.embedder") from exc

    out = a.root.resolve() / "frame-index"
    rows = [json.loads(x) for x in (out / "frames.jsonl").read_text().splitlines()]
    iv, tv = np.load(out / "image.npy"), np.load(out / "text.npy")
    q = embedder.encode_query([a.query])[0]
    score = (1 - a.text_weight) * (iv @ q) + a.text_weight * (tv @ q)
    order = np.argsort(-score)
    keep = set(a.only.split(",")) if a.only else None
    shown = 0
    for i in order:
        r = rows[i]
        if keep and r["folder"] not in keep and r["folder"].removeprefix("ig_") not in keep:
            continue
        t = r["t"]
        ts = f"{int(t // 60):02d}:{int(t % 60):02d}" if t is not None else "?"
        print(f"{score[i]:.3f}  {r['folder']}  {ts}  {r['path']}  | {r['ocr'][:120]}")
        shown += 1
        if shown >= a.k:
            break


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("index")
    i.add_argument("root", type=Path)
    i.add_argument("--only")
    i.add_argument("--hamming", type=int, default=10, help="drop a frame this close to the last kept one")
    s = sub.add_parser("search")
    s.add_argument("root", type=Path)
    s.add_argument("query")
    s.add_argument("--k", type=int, default=20)
    s.add_argument("--only")
    s.add_argument("--text-weight", type=float, default=0.4)
    a = ap.parse_args(argv)
    {"index": cmd_index, "search": cmd_search}[a.cmd](a)


if __name__ == "__main__":
    main()
