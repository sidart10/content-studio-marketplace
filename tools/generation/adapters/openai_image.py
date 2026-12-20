"""Direct OpenAI image generation and editing adapter (stdlib HTTPS, no SDK required)."""
from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any

from tools.generation.adapters._http import (
    AdapterError,
    encode_multipart,
    guess_mime,
    http_request,
    resolve_url,
    same_origin,
    validate_base_url,
    validate_media_url,
)
from tools.generation.vendor.openmontage.base_tool import BaseTool, ToolResult

OPENAI_DEFAULT_BASE = "https://api.openai.com"


def run(
    prompt: str,
    output_path: Path,
    *,
    model: str = "gpt-image-1",
    size: str = "1024x1024",
    quality: str | None = "auto",
    reference_images: list[Path] | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """Generate or edit an image via OpenAI's REST API and write bytes to output_path."""
    clean_prompt = prompt.strip() if isinstance(prompt, str) else ""
    if not clean_prompt:
        raise AdapterError("invalid_argument", "prompt", hint="prompt must be a non-empty string.")

    resolved_key = (api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")).strip()
    if not resolved_key:
        raise AdapterError(
            "missing_credential",
            "OPENAI_API_KEY",
            hint="Set OPENAI_API_KEY in your environment or .env file before calling OpenAI image generation.",
        )

    base = validate_base_url(base_url, default=OPENAI_DEFAULT_BASE, field="openai_base_url")
    auth_headers = {"Authorization": f"Bearer {resolved_key}"}
    refs = [Path(p).expanduser() for p in (reference_images or [])]
    for ref in refs:
        if not ref.is_file():
            raise AdapterError("file_not_found", "reference_images", hint=f"Reference image not found: {ref}")

    if refs:
        fields: dict[str, str] = {"model": model, "prompt": clean_prompt, "size": size}
        if quality:
            fields["quality"] = quality
        field_name = "image" if len(refs) == 1 else "image[]"
        files = [(field_name, ref.name, ref.read_bytes(), guess_mime(ref, default="image/png")) for ref in refs]
        body, content_type = encode_multipart(fields, files)
        resp = http_request(
            "POST",
            f"{base}/v1/images/edits",
            headers={**auth_headers, "Content-Type": content_type},
            data=body,
            timeout=timeout,
        )
        action = "edit_image"
    else:
        payload: dict[str, Any] = {"model": model, "prompt": clean_prompt, "size": size, "n": 1}
        if quality:
            payload["quality"] = quality
        resp = http_request(
            "POST",
            f"{base}/v1/images/generations",
            headers=auth_headers,
            json_body=payload,
            timeout=timeout,
        )
        action = "generate_image"

    data = resp.json()
    items = data.get("data") if isinstance(data, dict) else None
    first = items[0] if isinstance(items, list) and items and isinstance(items[0], dict) else None
    if first is None:
        raise AdapterError("unexpected_response", "openai", hint="OpenAI image response did not contain data[0].")

    if isinstance(first.get("b64_json"), str) and first["b64_json"].strip():
        try:
            img_bytes = base64.b64decode(first["b64_json"])
        except ValueError:
            raise AdapterError("unexpected_response", "openai", hint="OpenAI returned invalid base64 image data.") from None
        source = "b64_json"
    elif isinstance(first.get("url"), str) and first["url"].strip():
        img_url = validate_media_url(resolve_url(base, first["url"].strip()), base=base, field="image_url")
        dl_headers = auth_headers if same_origin(img_url, base) else None
        img_bytes = http_request("GET", img_url, headers=dl_headers, timeout=timeout).body
        source = "url"
    else:
        raise AdapterError(
            "unexpected_response",
            "openai",
            hint="OpenAI image response did not contain data[0].b64_json or data[0].url.",
        )

    out = Path(output_path).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(img_bytes)
    return {
        "ok": True,
        "provider": "openai",
        "action": action,
        "model": model,
        "size": size,
        "quality": quality,
        "source": source,
        "output_path": str(out),
        "bytes": len(img_bytes),
    }


class OpenAIImage(BaseTool):
    name = "openai_image"
    capability = "image_generation"
    provider = "openai"
    capabilities = ["text_to_image", "image_edit"]
    dependencies = ["env:OPENAI_API_KEY"]
    best_for = ["Direct OpenAI GPT Image generation and editing without a broker"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        try:
            if inputs.get("image_urls"):
                return ToolResult(
                    success=False,
                    error="openai_image does not accept HTTPS image_urls directly; pass local file paths instead.",
                )
            refs = [Path(p) for p in (inputs.get("image_paths") or [])]
            if inputs.get("operation") == "edit" and not refs:
                return ToolResult(
                    success=False,
                    error="openai_image edit operation requires at least one local reference image path.",
                )
            res = run(
                str(inputs.get("prompt", "")),
                Path(inputs["output_path"]),
                model=str(inputs.get("model") or "gpt-image-1"),
                size=str(inputs.get("size") or inputs.get("image_size") or "1024x1024"),
                quality=str(inputs["quality"]) if inputs.get("quality") else None,
                reference_images=refs or None,
            )
            return ToolResult(success=True, artifacts=[res["output_path"]], model=res["model"], data=res)
        except Exception as exc:  # noqa: BLE001 - adapters report failures via ToolResult
            return ToolResult(success=False, error=str(exc))
