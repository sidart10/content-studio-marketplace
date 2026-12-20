#!/usr/bin/env python3
"""Audit selected source ranges for filler words using short Whisper windows."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("cut_spec", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--window-s", type=float, default=60.0)
    parser.add_argument("--overlap-s", type=float, default=5.0)
    parser.add_argument("--minimum-confidence", type=float, default=0.35)
    return parser.parse_args()


def normalized(value: str) -> str:
    return re.sub(r"[^a-z']+", "", value.strip().lower())


def run(command: list[str]) -> None:
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr[-3000:].strip() or "command failed")


def merge_candidates(candidates: list[dict]) -> list[dict]:
    """Merge duplicate detections from overlapping source windows."""
    merged: list[dict] = []
    for item in sorted(candidates, key=lambda value: (value["start_s"], value["word"])):
        match = next(
            (
                existing
                for existing in reversed(merged)
                if existing["word"] == item["word"]
                and abs(existing["start_s"] - item["start_s"]) <= 0.45
            ),
            None,
        )
        if match:
            match["support_count"] += 1
            if item["confidence"] > match["confidence"]:
                support = match["support_count"]
                match.update(item)
                match["support_count"] = support
        else:
            merged.append({**item, "support_count": 1})
    return merged


def main() -> int:
    args = parse_args()
    ffmpeg = shutil.which("ffmpeg")
    whisper = shutil.which("whisper-cli")
    if not ffmpeg or not whisper:
        raise RuntimeError("ffmpeg and whisper-cli are required")
    if args.window_s <= args.overlap_s:
        raise ValueError("window-s must be greater than overlap-s")

    source = args.source.expanduser().resolve()
    spec = json.loads(args.cut_spec.read_text(encoding="utf-8"))
    candidates: list[dict] = []
    windows: list[dict] = []
    step = args.window_s - args.overlap_s

    with tempfile.TemporaryDirectory(prefix="filler-audit-") as temp_dir:
        temp = Path(temp_dir)
        window_index = 0
        for selected in spec.get("ranges", []):
            cursor = float(selected["in_s"])
            range_end = float(selected["out_s"])
            while cursor < range_end - 0.01:
                end = min(range_end, cursor + args.window_s)
                duration = end - cursor
                stem = temp / f"window-{window_index:04d}"
                wav = stem.with_suffix(".wav")
                run([
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{cursor:.6f}",
                    "-t", f"{duration:.6f}", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000", str(wav),
                ])
                run([
                    whisper, "-m", str(args.model.expanduser().resolve()), "-f", str(wav), "-l", "en",
                    "-ojf", "-of", str(stem), "-np",
                ])
                payload = json.loads(stem.with_suffix(".json").read_text(encoding="utf-8"))
                tokens: list[dict] = []
                for segment in payload.get("transcription", []):
                    for token in segment.get("tokens", []):
                        key = normalized(token.get("text", ""))
                        offsets = token.get("offsets") or {}
                        if not key or "from" not in offsets or "to" not in offsets:
                            continue
                        start = cursor + float(offsets["from"]) / 1000
                        finish = cursor + float(offsets["to"]) / 1000
                        tokens.append({
                            "text": token.get("text", "").strip(),
                            "key": key,
                            "start_s": start,
                            "end_s": finish,
                            "confidence": float(token.get("p", 0.0)),
                        })
                for index, token in enumerate(tokens):
                    if token["key"] not in {"um", "uh"} or token["confidence"] < args.minimum_confidence:
                        continue
                    edge_distance = min(token["start_s"] - cursor, end - token["end_s"])
                    context = tokens[max(0, index - 5): index + 6]
                    previous = tokens[index - 1] if index > 0 else None
                    following = tokens[index + 1] if index + 1 < len(tokens) else None
                    recommended = None
                    if previous and following:
                        recommended_start = float(previous["end_s"]) + 0.04
                        recommended_end = float(following["start_s"]) - 0.04
                        if recommended_end - recommended_start >= 0.08:
                            recommended = {
                                "start_s": round(recommended_start, 6),
                                "end_s": round(recommended_end, 6),
                            }
                    candidates.append({
                        "range_id": selected["id"],
                        "word": token["key"],
                        "start_s": token["start_s"],
                        "end_s": token["end_s"],
                        "confidence": token["confidence"],
                        "edge_distance_s": edge_distance,
                        "context": " ".join(item["text"] for item in context),
                        "previous_word": previous,
                        "following_word": following,
                        "recommended_removal": recommended,
                    })
                windows.append({"range_id": selected["id"], "start_s": cursor, "end_s": end})
                window_index += 1
                if end >= range_end:
                    break
                cursor += step

    merged = merge_candidates(candidates)
    accepted = [
        item for item in merged
        if item["edge_distance_s"] >= 0.75 or item["support_count"] >= 2
    ]
    for index, item in enumerate(accepted, start=1):
        item["candidate_id"] = f"filler-{index:04d}"
        item["review_status"] = "pending"
    report = {
        "schema_version": 1,
        "source": str(source),
        "cut_spec": str(args.cut_spec.resolve()),
        "model": str(args.model.expanduser().resolve()),
        "window_s": args.window_s,
        "overlap_s": args.overlap_s,
        "minimum_confidence": args.minimum_confidence,
        "window_count": len(windows),
        "candidate_count": len(candidates),
        "accepted_count": len(accepted),
        "accepted": accepted,
        "edge_only_rejected": [item for item in merged if item not in accepted],
        "edit_authorized": False,
        "next_gate": "Listen to each short source window and mark only verified candidates for removal.",
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "audit_completed": True,
        "windows": len(windows),
        "candidates_for_review": len(accepted),
        "report": str(args.report.resolve()),
    }))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}")
        raise SystemExit(1)
