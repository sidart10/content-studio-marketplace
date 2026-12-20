#!/usr/bin/env python3
"""Render a validated version-2 edit plan with FFmpeg."""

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


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--keep-intermediates", action="store_true")
    return parser.parse_args()


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def run(command: list[str], commands: list[dict], stage: str) -> None:
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    commands.append(
        {
            "stage": stage,
            "command": shlex.join(command),
            "returncode": completed.returncode,
            "stderr_tail": completed.stderr[-4000:],
        }
    )
    if completed.returncode != 0:
        raise RuntimeError(f"{stage} failed: {completed.stderr[-1200:].strip()}")


def has_audio(source: dict) -> bool:
    return bool(source.get("metadata", {}).get("has_audio"))


def anchor_expression(anchor: str) -> tuple[str, str]:
    if "left" in anchor or anchor == "left":
        x = "0"
    elif "right" in anchor or anchor == "right":
        x = "iw-ow"
    else:
        x = "(iw-ow)/2"
    if "top" in anchor or anchor == "top":
        y = "0"
    elif "bottom" in anchor or anchor == "bottom":
        y = "ih-oh"
    else:
        y = "(ih-oh)/2"
    return x, y


def transition_duration(value: object) -> float:
    return float(value.get("duration_s", 0.0)) if isinstance(value, dict) and value.get("type") == "fade" else 0.0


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
    output_spec = plan["output"]
    output = (args.output or project / output_spec["review_path"]).expanduser().resolve()
    if output.exists() and not args.force:
        raise FileExistsError(f"refusing to overwrite output without --force: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)

    validator = Path(__file__).with_name("validate_edit_plan.py")
    validation = subprocess.run(
        [sys.executable, str(validator), str(plan_path), "--inventory", str(inventory_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    if validation.returncode != 0:
        raise RuntimeError(f"edit plan validation failed: {validation.stdout.strip()} {validation.stderr.strip()}")

    width = int(output_spec["width"])
    height = int(output_spec["height"])
    fps = float(output_spec["fps"])
    commands: list[dict] = []
    work_parent = project / "edit/segments" if args.keep_intermediates else None
    if work_parent:
        work_parent.mkdir(parents=True, exist_ok=True)
    context = tempfile.TemporaryDirectory(prefix="youtube-edit-") if work_parent is None else None
    work = Path(context.name) if context else work_parent

    try:
        segment_paths: list[Path] = []
        rendered_audio = False
        for index, segment in enumerate(plan["segments"]):
            source = sources[segment["source_id"]]
            source_path = project / source["path"]
            duration = float(segment["source_out_s"]) - float(segment["source_in_s"])
            segment_path = work / f"segment-{index:04d}.mp4"
            command = [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                f"{float(segment['source_in_s']):.6f}",
                "-t",
                f"{duration:.6f}",
                "-i",
                str(source_path),
            ]
            audio_source_id = segment.get("audio_source_id")
            segment_has_audio = False
            if audio_source_id:
                audio_source = sources[audio_source_id]
                command += [
                    "-ss",
                    f"{float(segment['audio_source_in_s']):.6f}",
                    "-t",
                    f"{duration:.6f}",
                    "-i",
                    str(project / audio_source["path"]),
                    "-map",
                    "0:v:0",
                    "-map",
                    "1:a:0",
                    "-c:a",
                    "aac",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                ]
                segment_has_audio = True
            elif has_audio(source):
                command += ["-map", "0:v:0", "-map", "0:a:0", "-c:a", "aac", "-ar", "48000", "-ac", "2"]
                segment_has_audio = True
            elif output_spec.get("audio_required"):
                raise RuntimeError(f"segment {segment['segment_id']} has no audio; assign synchronized audio before rendering")
            else:
                command += ["-map", "0:v:0", "-an"]
            if segment_has_audio:
                fade = min(0.03, duration / 4)
                command += ["-af", f"afade=t=in:st=0:d={fade:.6f},afade=t=out:st={max(0.0, duration-fade):.6f}:d={fade:.6f}"]
                rendered_audio = True
            command += [
                "-vf",
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,fps={fps},setsar=1",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(segment_path),
            ]
            run(command, commands, f"segment:{segment['segment_id']}")
            segment_paths.append(segment_path)

        concat_list = work / "concat.txt"
        concat_list.write_text("".join(f"file '{str(path).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'\n" for path in segment_paths), encoding="utf-8")
        assembled = work / "assembled.mp4"
        run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(assembled)],
            commands,
            "concat",
        )

        layers = sorted(plan.get("layers", []), key=lambda item: (item.get("z_index", 0), item["layer_id"]))
        composed = work / "composed.mp4"
        if not layers:
            shutil.copy2(assembled, composed)
        else:
            total_duration = sum(float(item["source_out_s"]) - float(item["source_in_s"]) for item in plan["segments"])
            command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(assembled)]
            for layer in layers:
                layer_path = project / layer["path"]
                if layer_path.suffix.lower() in IMAGE_SUFFIXES:
                    command += ["-loop", "1", "-framerate", str(fps), "-i", str(layer_path)]
                elif layer["loop_policy"] == "allow":
                    command += ["-stream_loop", "-1", "-i", str(layer_path)]
                else:
                    command += ["-i", str(layer_path)]

            filters: list[str] = []
            current_video = "[0:v]"
            layer_audio: list[str] = []
            for index, layer in enumerate(layers, start=1):
                prepared = f"ov{index}"
                output_label = f"v{index}"
                start = float(layer["timeline_start_s"])
                end = float(layer["timeline_end_s"])
                slot_duration = end - start
                speed = float(layer["speed"])
                layer_path = project / layer["path"]
                chain: list[str] = []
                if layer_path.suffix.lower() in IMAGE_SUFFIXES:
                    chain += [f"trim=duration={slot_duration:.6f}", "setpts=PTS-STARTPTS"]
                else:
                    source_in = float(layer["source_in_s"])
                    source_out = float(layer["source_out_s"])
                    if layer["loop_policy"] == "allow":
                        chain += [f"trim=start={source_in:.6f}:duration={slot_duration * speed:.6f}"]
                    else:
                        chain += [f"trim=start={source_in:.6f}:end={source_out:.6f}"]
                    chain += [f"setpts=(PTS-STARTPTS)/{speed:.6f}"]

                layer_width = int(layer["width"])
                layer_height = int(layer["height"])
                if layer["fit"] == "contain":
                    chain += [
                        f"scale={layer_width}:{layer_height}:force_original_aspect_ratio=decrease",
                        f"pad={layer_width}:{layer_height}:(ow-iw)/2:(oh-ih)/2:color=black@0",
                    ]
                elif layer["fit"] == "cover":
                    crop_x, crop_y = anchor_expression(layer["crop_anchor"])
                    chain += [
                        f"scale={layer_width}:{layer_height}:force_original_aspect_ratio=increase",
                        f"crop={layer_width}:{layer_height}:{crop_x}:{crop_y}",
                    ]
                else:
                    chain += [f"scale={layer_width}:{layer_height}"]
                chain += ["format=rgba", f"colorchannelmixer=aa={float(layer['opacity']):.6f}"]
                fade_in = transition_duration(layer["transition_in"])
                fade_out = transition_duration(layer["transition_out"])
                if fade_in:
                    chain += [f"fade=t=in:st=0:d={fade_in:.6f}:alpha=1"]
                if fade_out:
                    chain += [f"fade=t=out:st={max(0.0, slot_duration-fade_out):.6f}:d={fade_out:.6f}:alpha=1"]
                chain += [f"setpts=PTS+{start:.6f}/TB"]
                filters.append(f"[{index}:v]" + ",".join(chain) + f"[{prepared}]")
                filters.append(
                    f"{current_video}[{prepared}]overlay={int(layer['x'])}:{int(layer['y'])}:enable='between(t,{start:.6f},{end:.6f})':eof_action=pass[{output_label}]"
                )
                current_video = f"[{output_label}]"

                if layer["audio_policy"] == "mix":
                    audio_label = f"la{index}"
                    source_in = float(layer["source_in_s"])
                    audio_chain = [
                        f"atrim=start={source_in:.6f}:duration={slot_duration * speed:.6f}",
                        "asetpts=PTS-STARTPTS",
                        f"atempo={speed:.6f}",
                        f"volume={float(layer.get('audio_gain_db', -12.0)):.3f}dB",
                        f"adelay={int(round(start * 1000))}|{int(round(start * 1000))}",
                        f"apad=whole_dur={total_duration:.6f}",
                        f"atrim=duration={total_duration:.6f}",
                    ]
                    filters.append(f"[{index}:a]" + ",".join(audio_chain) + f"[{audio_label}]")
                    layer_audio.append(f"[{audio_label}]")

            final_audio = None
            if layer_audio:
                mixed_audio = (["[0:a]"] if rendered_audio else []) + layer_audio
                final_audio = "[mixout]"
                filters.append("".join(mixed_audio) + f"amix=inputs={len(mixed_audio)}:duration=longest:normalize=0{final_audio}")

            command += ["-filter_complex", ";".join(filters), "-map", current_video]
            if final_audio:
                command += ["-map", final_audio, "-c:a", "aac", "-ar", "48000", "-ac", "2"]
            elif rendered_audio:
                command += ["-map", "0:a:0", "-c:a", "aac", "-ar", "48000", "-ac", "2"]
            else:
                command += ["-an"]
            command += [
                "-t",
                f"{total_duration:.6f}",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(composed),
            ]
            run(command, commands, "overlays")

        if rendered_audio:
            run(
                [
                    ffmpeg,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    str(composed),
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a:0",
                    "-c:v",
                    "copy",
                    "-af",
                    "loudnorm=I=-14:LRA=11:TP=-1.5",
                    "-c:a",
                    "aac",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    "-movflags",
                    "+faststart",
                    str(output),
                ],
                commands,
                "audio-normalization",
            )
        else:
            shutil.copy2(composed, output)

        log_path = project / "edit/verification/render-command-log.json"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            json.dumps(
                {
                    "schema_version": 2,
                    "plan": str(plan_path),
                    "inventory": str(inventory_path),
                    "output": str(output),
                    "layers_consumed": [layer["layer_id"] for layer in layers],
                    "layer_treatments": [
                        {
                            "layer_id": layer["layer_id"],
                            "source_range": [layer.get("source_in_s"), layer.get("source_out_s")],
                            "fit": layer["fit"],
                            "speed": layer["speed"],
                            "opacity": layer["opacity"],
                            "loop_policy": layer["loop_policy"],
                            "audio_policy": layer["audio_policy"],
                        }
                        for layer in layers
                    ],
                    "commands": commands,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    finally:
        if context:
            context.cleanup()

    print(json.dumps({"output": str(output), "segments": len(plan["segments"]), "layers": len(plan.get("layers", []))}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileExistsError, KeyError, OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
