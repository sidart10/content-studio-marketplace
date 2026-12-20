#!/usr/bin/env python3
"""Build Remotion props from one sequential-context-packet motion scene."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reduced-motion", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    scene_path = args.scene.expanduser().resolve()
    scene = json.loads(scene_path.read_text(encoding="utf-8"))
    if scene.get("template_id") != "sequential-context-packet":
        raise ValueError("scene must use the sequential-context-packet template")

    design_path = Path(scene["design_system"]["source"]).expanduser().resolve()
    design = json.loads(design_path.read_text(encoding="utf-8"))
    primitive = design["tokens"]["motion"]["primitives"]
    events = {event["id"]: event for event in scene["timeline"]["events"]}

    def cue(event_id: str, relative_to: int = 0) -> dict[str, int]:
        event = events[event_id]
        return {
            "startFrame": event["start_frame"] - relative_to,
            "durationFrames": event["duration_frames"],
        }

    passes = []
    pass_choreography = []
    for index, source in enumerate(scene["inputs"]["passes"]):
        if len(source["layers"]) != 3:
            raise ValueError(
                f"pass {index + 1} must contain exactly three causal layers: ROLE, BEHAVIOR, and TOOLS"
            )
        prefix = "pass-a" if index == 0 else "pass-b"
        start = source["start"]
        passes.append(
            {
                "app": source["app"],
                "start": start,
                "end": source["end"],
                "layers": source["layers"],
                "answerTitle": source["answer_title"],
                "answerLines": source["answer_lines"],
                "device": source["device"],
            }
        )
        pass_choreography.append(
            {
                "visibilityFadeFrames": primitive["uncover"]["duration_frames"],
                "packetSend": cue(f"{prefix}-message", start),
                "contextJoin": {
                    **cue(f"{prefix}-context", start),
                    "staggerFrames": max(1, round(primitive["mount"]["duration_frames"] / 2)),
                },
                "processPacket": cue(f"{prefix}-process", start),
                "responseReveal": cue(f"{prefix}-response", start),
            }
        )

    inputs = scene["inputs"]
    props = {
        "message": inputs["message"],
        "passes": passes,
        "modelLabel": inputs["model_label"],
        "landingLines": inputs["landing_lines"],
        "userContextTitle": inputs["user_context_title"],
        "userContextNote": inputs["user_context_note"],
        "topDisclosure": inputs["top_disclosure"],
        "controlLabel": inputs["control_label"],
        "bottomDisclosure": inputs["bottom_disclosure"],
        "choreography": {
            "introOut": cue("intro-out"),
            "passes": pass_choreography,
            "landing": cue("landing"),
            "userLayer": cue("user-layer"),
        },
        "reducedMotion": args.reduced_motion,
        "stageMode": scene["render"]["stage_mode"],
        "showGuides": False,
        "durationInFrames": scene["render"]["duration_frames"],
    }
    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(props, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"scene": str(scene_path), "output": str(output), "durationInFrames": props["durationInFrames"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
