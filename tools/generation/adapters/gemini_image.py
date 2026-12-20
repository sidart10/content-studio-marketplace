"""Direct Google Gemini Imagen image generation adapter (stdlib HTTPS, no SDK required)."""
from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any
import urllib.parse

from tools.generation.adapters._http import AdapterError, http_request, validate_base_url
from tools.generation.vendor.openmontage.base_tool import BaseTool, ToolResult

GEMINI_DEFAULT_BASE = "https://generativelanguage.googleapis.com"


def run(
    prompt: str,
    output_path: Path,
    *,
    model: str = "imagen-4.0-generate-001",
    aspect_ratio: str = "16:9",
    api_key: str | None = None,
    base_url: str | None = None,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """Generate an image via Gemini Imagen :predict endpoint and write bytes to output_path."""
    clean_prompt = prompt.strip() if isinstance(prompt, str) else ""
    if not clean_prompt:
        raise AdapterError("invalid_argument", "prompt", hint="prompt must be a non-empty string.")

    resolved_key = (api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")).strip()
    if not resolved_key:
        raise AdapterError(
            "missing_credential",
            "GEMINI_API_KEY",
            hint="Set GEMINI_API_KEY in your environment or .env file before calling Gemini Imagen.",
        )

    base = validate_base_url(base_url, default=GEMINI_DEFAULT_BASE, field="gemini_base_url")
    url = f"{base}/v1beta/models/{urllib.parse.quote(model, safe='')}:predict"
    resp = http_request(
        "POST",
        url,
        headers={"x-goog-api-key": resolved_key},
        json_body={
            "instances": [{"prompt": clean_prompt}],
            "parameters": {
                "sampleCount": 1,
                "aspectRatio": aspect_ratio,
            },
        },
        timeout=timeout,
    )
    data = resp.json()
    predictions = data.get("predictions") if isinstance(data, dict) else None
    b64_img = (
        predictions[0].get("bytesBase64Encoded")
        if isinstance(predictions, list) and predictions and isinstance(predictions[0], dict)
        else None
    )
    if not isinstance(b64_img, str) or not b64_img.strip():
        raise AdapterError(
            "unexpected_response",
            "gemini",
            hint="Gemini Imagen response did not contain predictions[0].bytesBase64Encoded.",
        )

    try:
        img_bytes = base64.b64decode(b64_img)
    except ValueError:
        raise AdapterError("unexpected_response", "gemini", hint="Gemini Imagen returned invalid base64 image data.") from None

    out = Path(output_path).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(img_bytes)
    return {
        "ok": True,
        "provider": "gemini",
        "action": "generate_image",
        "model": model,
        "aspect_ratio": aspect_ratio,
        "output_path": str(out),
        "bytes": len(img_bytes),
    }


class GeminiImage(BaseTool):
    name = "gemini_image"
    capability = "image_generation"
    provider = "gemini"
    capabilities = ["text_to_image"]
    dependencies = ["env:GEMINI_API_KEY"]
    best_for = ["Direct Google Gemini Imagen image generation without a broker"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        try:
            res = run(
                str(inputs.get("prompt", "")),
                Path(inputs["output_path"]),
                model=str(inputs.get("model") or "imagen-4.0-generate-001"),
                aspect_ratio=str(inputs.get("aspect_ratio") or "16:9"),
            )
            return ToolResult(success=True, artifacts=[res["output_path"]], model=res["model"], data=res)
        except Exception as exc:  # noqa: BLE001 - adapters report failures via ToolResult
            return ToolResult(success=False, error=str(exc))
