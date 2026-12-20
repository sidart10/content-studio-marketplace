#!/usr/bin/env python3
"""Execute an approved ElevenLabs transcription plan with an append-only ledger."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import os
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_ENDPOINT = "https://api.elevenlabs.io/v1/speech-to-text"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--provider", choices=("elevenlabs",), default="elevenlabs")
    parser.add_argument("--model", default="scribe_v2")
    parser.add_argument("--api-key-env", default="ELEVENLABS_API_KEY")
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--curl", dest="curl_path")
    parser.add_argument("--approve-paid-api", action="store_true")
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--execution-report", type=Path)
    return parser.parse_args()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def append_ledger(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def normalized_transcript(call: dict, response: dict, provider: str, model: str) -> dict:
    words = []
    counter = 0
    for item in response.get("words", []):
        if item.get("type") != "word":
            continue
        counter += 1
        normalized = {
            "id": f"w{counter:06d}",
            "text": item.get("text", ""),
            "start_s": item.get("start"),
            "end_s": item.get("end"),
            "speaker": item.get("speaker_id"),
        }
        if "logprob" in item:
            normalized["logprob"] = item["logprob"]
        words.append(normalized)
    return {
        "schema_version": 1,
        "source_id": call["source_id"],
        "source_sha256": call["source_sha256"],
        "provider": provider,
        "model": model,
        "language": response.get("language_code"),
        "language_probability": response.get("language_probability"),
        "text": response.get("text", ""),
        "words": words,
        "provider_response": response,
    }


def main() -> int:
    args = parse_args()
    plan_path = args.plan.expanduser().resolve()
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    project = Path(plan["inventory_path"]).resolve().parent.parent
    calls = plan.get("calls", [])
    if not calls:
        print(json.dumps({"completed": 0, "failed": 0, "message": "no uncached calls"}))
        return 0
    if not args.approve_paid_api:
        raise PermissionError(
            f"{len(calls)} billed transcription call(s), {plan.get('uncached_duration_s', 0)} seconds, require --approve-paid-api"
        )
    api_key = os.environ.get(args.api_key_env)
    if not api_key:
        raise RuntimeError(f"missing API key environment variable: {args.api_key_env}")
    curl = args.curl_path or shutil.which("curl")
    if not curl:
        raise RuntimeError("curl is required but was not found")
    ledger = (args.ledger or project / "edit/transcripts/transcription-ledger.jsonl").resolve()
    results: list[dict] = []
    failures = 0

    for call in calls:
        attempt_id = str(uuid.uuid4())
        started = {
            "schema_version": 1,
            "attempt_id": attempt_id,
            "timestamp": now(),
            "status": "started",
            "provider": args.provider,
            "model": args.model,
            "source_id": call["source_id"],
            "source_sha256": call["source_sha256"],
            "duration_s": call.get("duration_s"),
        }
        append_ledger(ledger, started)
        source = project / call["source_path"]
        transcript_path = Path(call["transcript_path"])
        if transcript_path.exists():
            failures += 1
            message = "refusing to overwrite existing transcript"
            append_ledger(ledger, {**started, "timestamp": now(), "status": "failed", "error": message})
            results.append({"source_id": call["source_id"], "status": "failed", "error": message})
            continue
        completed = subprocess.run(
            [
                str(curl),
                "-sS",
                "-f",
                "-X",
                "POST",
                args.endpoint,
                "-H",
                f"xi-api-key: {api_key}",
                "-F",
                f"file=@{source}",
                "-F",
                f"model_id={args.model}",
                "-F",
                "tag_audio_events=true",
                "-F",
                "diarize=true",
                "-F",
                "timestamps_granularity=word",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            failures += 1
            error = completed.stderr[-1200:].strip() or f"curl exited {completed.returncode}"
            append_ledger(ledger, {**started, "timestamp": now(), "status": "failed", "error": error})
            results.append({"source_id": call["source_id"], "status": "failed", "error": error})
            continue
        try:
            response = json.loads(completed.stdout)
            transcript = normalized_transcript(call, response, args.provider, args.model)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            failures += 1
            error = f"invalid provider response: {exc}"
            append_ledger(ledger, {**started, "timestamp": now(), "status": "failed", "error": error})
            results.append({"source_id": call["source_id"], "status": "failed", "error": error})
            continue
        transcript_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = transcript_path.with_suffix(transcript_path.suffix + ".tmp")
        temporary.write_text(json.dumps(transcript, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temporary.replace(transcript_path)
        append_ledger(
            ledger,
            {
                **started,
                "timestamp": now(),
                "status": "completed",
                "transcript_path": str(transcript_path),
                "word_count": len(transcript["words"]),
            },
        )
        results.append({"source_id": call["source_id"], "status": "completed", "transcript_path": str(transcript_path)})
        # logged in the spend ledger (ElevenLabs speech-to-text is within Sid's subscription; --approve-paid-api is the OK)
        from tools.shared import spend_gate
        spend_gate.record("transcription", call.get("duration_s") or 0, caller="transcribe_media", video=spend_gate.infer_video(project),
                          decision_type="transcription", approval="flag:--approve-paid-api",
                          seconds=call.get("duration_s"), model=args.model, source_id=call["source_id"])

    report = {
        "schema_version": 1,
        "plan": str(plan_path),
        "provider": args.provider,
        "model": args.model,
        "completed": sum(item["status"] == "completed" for item in results),
        "failed": failures,
        "ledger": str(ledger),
        "results": results,
    }
    report_path = (args.execution_report or project / "edit/transcripts/transcription-execution.json").resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"completed": report["completed"], "failed": failures, "report": str(report_path)}))
    return 0 if not failures else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, OSError, PermissionError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
