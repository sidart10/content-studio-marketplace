#!/usr/bin/env python3
"""Build and validate a reviewable reference-image generation request."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse


if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tools.generation.registry import wrapped as _wrapped  # noqa: E402

# Model, endpoint, key name and unit price per provider: tools/generation/models.json (wrapped_tools, ADR 0002).
PROVIDERS = _wrapped("thumbnails.build_generation_request")["providers"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--reference", action="append", default=[])
    parser.add_argument(
        "--aspect-ratio",
        choices=("16:9", "9:16", "4:5", "1:1"),
        default="16:9",
    )
    parser.add_argument("--num-images", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def is_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https", "data"}


def validate_references(references: list[str], limit: int) -> None:
    if not references:
        raise ValueError("at least one reference image is required")
    if len(references) > limit:
        raise ValueError(f"provider accepts at most {limit} reference images")
    for reference in references:
        if not is_url(reference) and not Path(reference).expanduser().is_file():
            raise ValueError(f"reference image does not exist: {reference}")


def build_payload(args: argparse.Namespace) -> dict[str, object]:
    config = PROVIDERS[args.provider]
    validate_references(args.reference, int(config["max_references"]))
    estimated_cost = float(config["estimated_unit_cost_usd"]) * args.num_images

    if args.provider == "fal":
        request_input = {
            "prompt": args.prompt,
            "image_urls": args.reference,
            "aspect_ratio": args.aspect_ratio,
            "resolution": "1K",
            "num_images": args.num_images,
            "output_format": "png",
        }
    else:
        request_input = {
            "prompt": args.prompt,
            "reference_images": args.reference,
            "reference_tags": [f"sid{i + 1}" for i in range(len(args.reference))],
            "aspect_ratio": args.aspect_ratio,
            "resolution": "1080p",
        }

    return {
        "status": "review_required_no_api_call_made",
        "provider": args.provider,
        "model": config["model"],
        "endpoint": config["endpoint"],
        "credential_env": config["credential_env"],
        "estimated_unit_cost_usd": config["estimated_unit_cost_usd"],
        "estimated_batch_cost_usd": round(estimated_cost, 4),
        "requires_explicit_cost_approval": True,
        "input": request_input,
    }


def main() -> int:
    args = parse_args()
    payload = build_payload(args)
    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"created\t{output}")
    print("status\treview required; no API call made")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as exc:
        raise SystemExit(f"error: {exc}") from exc
