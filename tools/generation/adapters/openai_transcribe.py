"""Direct OpenAI Whisper transcription adapter (stdlib HTTPS, 25 MB limit guard)."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any

from tools.generation.adapters._http import (
    AdapterError,
    encode_multipart,
    guess_mime,
    http_request,
    validate_base_url,
)

OPENAI_DEFAULT_BASE = "https://api.openai.com"
OPENAI_TRANSCRIBE_MAX_BYTES = 25 * 1024 * 1024


def run(
    audio_path: Path,
    *,
    model: str = "whisper-1",
    language: str | None = None,
    response_format: str = "json",
    output_path: Path | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    timeout: float = 180.0,
) -> dict[str, Any]:
    """Transcribe audio via OpenAI POST /v1/audio/transcriptions."""
    path = Path(audio_path).expanduser()
    if not path.is_file():
        raise AdapterError("file_not_found", "audio_path", hint=f"Audio file not found: {path}")

    file_size = path.stat().st_size
    if file_size > OPENAI_TRANSCRIBE_MAX_BYTES:
        raise AdapterError(
            "file_too_large",
            "audio_path",
            hint="Audio exceeds OpenAI's 25 MB upload limit; use local whisper-cli or split the file first.",
        )

    resolved_key = (api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")).strip()
    if not resolved_key:
        raise AdapterError(
            "missing_credential",
            "OPENAI_API_KEY",
            hint="Set OPENAI_API_KEY in your environment or .env file before calling OpenAI transcription.",
        )

    base = validate_base_url(base_url, default=OPENAI_DEFAULT_BASE, field="openai_base_url")
    fields: dict[str, str] = {"model": model, "response_format": response_format}
    if language:
        fields["language"] = language
    body, content_type = encode_multipart(
        fields,
        [("file", path.name, path.read_bytes(), guess_mime(path, default="audio/mpeg"))],
    )
    resp = http_request(
        "POST",
        f"{base}/v1/audio/transcriptions",
        headers={"Authorization": f"Bearer {resolved_key}", "Content-Type": content_type},
        data=body,
        timeout=timeout,
    )
    raw_text = resp.text()
    transcript = raw_text
    if response_format in ("json", "verbose_json"):
        try:
            parsed = resp.json()
            if isinstance(parsed, dict) and isinstance(parsed.get("text"), str):
                transcript = parsed["text"]
        except json.JSONDecodeError:
            pass

    written_path: str | None = None
    if output_path is not None:
        out = Path(output_path).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(raw_text, encoding="utf-8")
        written_path = str(out)

    return {
        "ok": True,
        "provider": "openai",
        "action": "transcribe",
        "model": model,
        "response_format": response_format,
        "language": language,
        "audio_path": str(path),
        "output_path": written_path,
        "text": transcript,
        "bytes": file_size,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Transcribe audio via OpenAI Whisper REST API.")
    ap.add_argument("audio", type=Path)
    ap.add_argument("--model", default="whisper-1")
    ap.add_argument("--language")
    ap.add_argument("--format", dest="response_format", default="json")
    ap.add_argument("--out", type=Path, dest="output_path")
    args = ap.parse_args(argv)
    result = run(
        args.audio,
        model=args.model,
        language=args.language,
        response_format=args.response_format,
        output_path=args.output_path,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
