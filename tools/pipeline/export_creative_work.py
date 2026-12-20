#!/usr/bin/env python3
"""Export a canonical Content Project as Schema.org V30.0 JSON-LD."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.shared.paths import engine_root
from tools.shared.venv import reexec_in_workspace_venv as _reexec_in_workspace_venv  # noqa: E402


_reexec_in_workspace_venv("yaml")

import yaml

from tools.workspace.sensitive_fields import contains_sensitive_text  # noqa: E402


SCHEMA_RELEASE = "https://schema.org/version/30.0/"
PRODUCTION_NAMESPACE = "urn:sid:creative-production:v1:"


def canonical(payload: object) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_id(kind: str, value: str) -> str:
    normalized = "".join(character.lower() if character.isalnum() else "-" for character in value).strip("-")
    return f"urn:sid:creative:{kind}:{normalized}"


def media_type(asset: dict[str, Any]) -> str:
    kind = str(asset.get("type") or "").lower()
    suffix = Path(str(asset.get("path") or "")).suffix.lower()
    if "audio" in kind or suffix in {".wav", ".mp3", ".m4a", ".aac"}:
        return "AudioObject"
    if "image" in kind or "thumbnail" in kind or suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        return "ImageObject"
    if "caption" in kind or suffix in {".srt", ".vtt"}:
        return "MediaObject"
    if "video" in kind or "render" in kind or suffix in {".mp4", ".mov", ".webm"}:
        return "VideoObject"
    return "MediaObject"


def public_text(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    if contains_sensitive_text(value):
        return None
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args()
    project = args.project.expanduser().resolve()
    manifest_path = project / "content-manifest.yaml"
    manifest_bytes = manifest_path.read_bytes()
    manifest = yaml.safe_load(manifest_bytes)
    if not isinstance(manifest, dict):
        raise SystemExit("manifest must be an object")
    project_name = str(manifest.get("project") or project.name)
    work_id = stable_id("work", project_name)
    encodings = []
    for item in [*(manifest.get("assets") or []), *(manifest.get("render_outputs") or [])]:
        if not isinstance(item, dict) or not item.get("path"):
            continue
        item_id = str(item.get("id") or item.get("asset_id") or item["path"])
        encoding = {
            "@id": stable_id("media", item_id),
            "@type": media_type(item),
            "identifier": item_id,
            "contentUrl": public_text(item.get("path")),
            "sha256": item.get("sha256"),
            "encodingFormat": item.get("format"),
            "encodesCreativeWork": {"@id": work_id},
            "prod:lifecycleStatus": item.get("lifecycle_status") or item.get("status"),
        }
        encodings.append({key: value for key, value in encoding.items() if value is not None})
    release = manifest.get("release")
    verified_release_id = (
        str(release.get("release_id"))
        if isinstance(release, dict) and release.get("status") == "verified" and release.get("release_id")
        else None
    )
    parts = []
    for scene in manifest.get("scenes") or []:
        if not isinstance(scene, dict) or not scene.get("id"):
            continue
        release_offsets = scene.get("release_offsets")
        published_clip = (
            verified_release_id is not None
            and isinstance(release_offsets, dict)
            and release_offsets.get("release_id") == verified_release_id
            and isinstance(release_offsets.get("start_units"), int)
            and isinstance(release_offsets.get("end_units"), int)
            and release_offsets["end_units"] > release_offsets["start_units"]
        )
        part = {
            "@id": stable_id("scene", str(scene["id"])),
            "@type": "Clip" if published_clip else "prod:Scene",
            "identifier": scene["id"],
            "name": public_text(scene.get("purpose")),
            "isPartOf": {"@id": work_id},
        }
        if published_clip:
            part["prod:releaseOffsets"] = release_offsets
        parts.append(part)
    publications = []
    if verified_release_id:
        publications.append(
            {
                "@id": stable_id("publication", str(release["release_id"])),
                "@type": "PublicationEvent",
                "identifier": release["release_id"],
                "startDate": release.get("published_at"),
                "publishedBy": release.get("platform"),
                "prod:releaseStatus": release.get("status"),
            }
        )
    work = {
        "@context": {
            "@version": 1.1,
            "schema": "https://schema.org/",
            "prod": PRODUCTION_NAMESPACE,
            "@vocab": "https://schema.org/",
        },
        "@id": work_id,
        "@type": "CreativeWork",
        "identifier": project_name,
        "name": public_text(manifest.get("title") or manifest.get("working_title")),
        "creativeWorkStatus": manifest.get("phase"),
        "inLanguage": manifest.get("language"),
        "encoding": encodings,
        "hasPart": parts,
        "publication": publications,
        "prod:productionProfile": manifest.get("production_profile") or "standard",
        "prod:schemaRelease": SCHEMA_RELEASE,
        "prod:extensionVersion": 1,
    }
    output_bytes = canonical(work)
    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(output_bytes)
    receipt = {
        "schema_version": 1,
        "schema_org_release": SCHEMA_RELEASE,
        "production_namespace": PRODUCTION_NAMESPACE,
        "canonical_source_revision": sha(manifest_bytes),
        "source_hashes": {"content-manifest.yaml": sha(manifest_bytes)},
        "projection_sha256": sha(output_bytes),
        "projection_path": str(output),
    }
    receipt_path = args.receipt.expanduser().resolve()
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_bytes(canonical(receipt))
    print(json.dumps({"ok": True, "projection_sha256": receipt["projection_sha256"], "receipt": str(receipt_path)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
