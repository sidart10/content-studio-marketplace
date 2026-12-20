#!/usr/bin/env python3
"""Render a single-source, cuts-only edit plan in one frame-accurate FFmpeg pass."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--preview-segments", type=int)
    parser.add_argument("--preview-width", type=int, default=960)
    return parser.parse_args()


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    args = parse_args()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required but was not found on PATH")

    plan_path = args.plan.expanduser().resolve()
    plan = load(plan_path)
    project = plan_path.parent.parent.resolve()
    inventory_path = (args.inventory or project / plan.get("inventory_path", "edit/source-inventory.json")).resolve()
    inventory = load(inventory_path)
    sources = {source["source_id"]: source for source in inventory.get("sources", [])}
    segments = list(plan.get("segments", []))
    if args.preview_segments:
        segments = segments[: args.preview_segments]
    if not segments:
        raise RuntimeError("edit plan has no segments")
    source_ids = {segment["source_id"] for segment in segments}
    if len(source_ids) != 1:
        raise RuntimeError("single-pass renderer requires exactly one source_id")
    if plan.get("layers"):
        raise RuntimeError("single-pass renderer accepts cuts-only plans with no layers")

    source_id = next(iter(source_ids))
    source = sources.get(source_id)
    if not source:
        raise RuntimeError(f"source_id not found in inventory: {source_id}")
    source_path = (project / source["path"]).resolve()
    output_spec = plan["output"]
    output = (args.output or project / output_spec["review_path"]).expanduser().resolve()
    if output.exists() and not args.force:
        raise FileExistsError(f"refusing to overwrite output without --force: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)

    width = int(output_spec["width"])
    height = int(output_spec["height"])
    if args.preview_segments:
        width = int(args.preview_width)
        height = round(width / (int(output_spec["width"]) / int(output_spec["height"])))
        height += height % 2
    fps = float(output_spec["fps"])
    fade = float(plan.get("speech_tightening", {}).get("audio_join_fade_s", 0.005))

    video_split_labels = "".join(f"[vsrc{index}]" for index in range(len(segments)))
    audio_split_labels = "".join(f"[asrc{index}]" for index in range(len(segments)))
    filters = [
        f"[0:v]split={len(segments)}{video_split_labels}",
        f"[0:a]asplit={len(segments)}{audio_split_labels}",
    ]
    concat_inputs: list[str] = []
    for index, segment in enumerate(segments):
        start = float(segment["source_in_s"])
        end = float(segment["source_out_s"])
        duration = end - start
        if duration <= fade * 4:
            raise RuntimeError(f"segment too short for safe audio join: {segment['segment_id']}")
        filters.append(f"[vsrc{index}]trim=start={start:.6f}:end={end:.6f},setpts=PTS-STARTPTS[v{index}]")
        filters.append(
            f"[asrc{index}]atrim=start={start:.6f}:end={end:.6f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={fade:.6f},afade=t=out:st={duration-fade:.6f}:d={fade:.6f}[a{index}]"
        )
        concat_inputs.extend([f"[v{index}]", f"[a{index}]"])
    filters.append("".join(concat_inputs) + f"concat=n={len(segments)}:v=1:a=1[vcat][acat]")
    filters.append(
        f"[vcat]fps={fps},scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p[vout]"
    )
    filters.append("[acat]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-14:LRA=11:TP=-1.8[aout]")

    with tempfile.TemporaryDirectory(prefix="speech-tight-render-") as temp_dir:
        filter_path = Path(temp_dir) / "filtergraph.txt"
        filter_path.write_text(";\n".join(filters) + "\n", encoding="utf-8")
        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source_path),
            "-/filter_complex",
            str(filter_path),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if args.preview_segments else "medium",
            "-crf",
            "28" if args.preview_segments else "18",
            "-c:a",
            "aac",
            "-b:a",
            "128k" if args.preview_segments else "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            str(output),
        ]
        completed = subprocess.run(command, check=False, capture_output=True, text=True)
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr[-4000:].strip() or "ffmpeg render failed")

    report = {
        "schema_version": 1,
        "plan": str(plan_path),
        "inventory": str(inventory_path),
        "source": str(source_path),
        "output": str(output),
        "segment_count": len(segments),
        "preview": bool(args.preview_segments),
        "audio_join_fade_s": fade,
        "render_strategy": "single_source_filtergraph",
        "command": shlex.join(["<temporary-filtergraph>" if item == str(filter_path) else item for item in command]),
    }
    report_path = args.report or project / "edit/verification/single-source-render-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": True, "output": str(output), "segments": len(segments), "preview": bool(args.preview_segments)}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileExistsError, KeyError, OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
