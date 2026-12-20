#!/usr/bin/env python3
"""Plan hash-safe transcription work without calling a provider."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--transcript-dir", type=Path)
    parser.add_argument("--roles", default="microphone,camera,screen")
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    args = parse_args()
    inventory_path = args.inventory.expanduser().resolve()
    inventory = read_json(inventory_path)
    project_path = Path(inventory["project_path"])
    transcript_dir = (args.transcript_dir or project_path / "edit/transcripts/source").expanduser().resolve()
    roles = {role.strip() for role in args.roles.split(",") if role.strip()}
    calls: list[dict] = []
    reusable: list[dict] = []
    invalid: list[dict] = []
    total_duration = 0.0

    for source in inventory.get("sources", []):
        if source.get("role") not in roles or not source.get("metadata", {}).get("has_audio"):
            continue
        transcript_path = transcript_dir / f"{source['source_id']}.json"
        if transcript_path.exists():
            try:
                transcript = read_json(transcript_path)
            except (json.JSONDecodeError, OSError) as exc:
                invalid.append(
                    {
                        "source_id": source["source_id"],
                        "path": str(transcript_path),
                        "reason": f"unreadable transcript: {exc}",
                    }
                )
            else:
                if transcript.get("source_sha256") == source.get("sha256"):
                    reusable.append(
                        {
                            "source_id": source["source_id"],
                            "transcript_path": str(transcript_path),
                            "reason": "matching source hash",
                        }
                    )
                    continue
                invalid.append(
                    {
                        "source_id": source["source_id"],
                        "path": str(transcript_path),
                        "reason": "source hash mismatch",
                    }
                )
        duration = source.get("metadata", {}).get("duration_s") or 0.0
        total_duration += float(duration)
        calls.append(
            {
                "source_id": source["source_id"],
                "source_path": source["path"],
                "source_sha256": source["sha256"],
                "duration_s": duration,
                "transcript_path": str(transcript_path),
                "status": "approval_required",
            }
        )

    plan = {
        "schema_version": 1,
        "project": inventory.get("project"),
        "inventory_path": str(inventory_path),
        "uncached_calls": len(calls),
        "uncached_duration_s": round(total_duration, 3),
        "calls": calls,
        "reusable": reusable,
        "invalid_cached_transcripts": invalid,
        "provider_called": False,
    }
    output = (args.output or project_path / "edit/transcripts/transcription-plan.json").expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "uncached_calls": len(calls), "duration_s": round(total_duration, 3)}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
