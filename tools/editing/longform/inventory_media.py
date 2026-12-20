#!/usr/bin/env python3
"""Inventory episode media without modifying source files."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root


import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


MEDIA_ROOTS = {
    "a-roll": "camera",
    "screen": "screen",
    "audio/raw": "microphone",
    "b-roll": "broll",
}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".m4v", ".webm", ".avi"}
AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".aiff", ".aif"}


sys.path.insert(0, str(engine_root()))
from tools.shared.hashing import sha256_file as sha256  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_path", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def ratio_to_float(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
        return None
    try:
        numerator, denominator = value.split("/", 1)
        return float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        return None


def probe(path: Path) -> dict:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("ffprobe is required but was not found on PATH")
    completed = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "ffprobe failed")
    payload = json.loads(completed.stdout)
    streams = payload.get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
    duration = payload.get("format", {}).get("duration")
    if duration is None:
        duration = (video or audio or {}).get("duration")
    return {
        "duration_s": round(float(duration), 6) if duration not in {None, "N/A"} else None,
        "has_video": video is not None,
        "has_audio": audio is not None,
        "video": None
        if video is None
        else {
            "codec": video.get("codec_name"),
            "width": video.get("width"),
            "height": video.get("height"),
            "fps": ratio_to_float(video.get("avg_frame_rate") or video.get("r_frame_rate")),
            "pixel_format": video.get("pix_fmt"),
        },
        "audio": None
        if audio is None
        else {
            "codec": audio.get("codec_name"),
            "sample_rate": int(audio["sample_rate"]) if audio.get("sample_rate") else None,
            "channels": audio.get("channels"),
        },
    }


def source_id(role: str, stem: str, digest: str) -> str:
    clean = "-".join(part for part in "".join(c.lower() if c.isalnum() else " " for c in stem).split())
    return f"{role}-{clean or 'source'}-{digest[:8]}"


def atomic_json_write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def main() -> int:
    args = parse_args()
    project = args.project_path.expanduser().resolve()
    if not project.is_dir() or not project.name.startswith("VID-"):
        raise ValueError("project_path must be an existing VID project directory")
    output = (args.output or project / "edit/source-inventory.json").expanduser().resolve()
    if output.exists() and not args.force:
        raise FileExistsError(f"refusing to overwrite existing inventory without --force: {output}")

    sources: list[dict] = []
    warnings: list[dict] = []
    stem_roles: dict[str, list[str]] = {}
    seen_hashes: dict[str, str] = {}

    for relative_root, role in MEDIA_ROOTS.items():
        root = project / relative_root
        if not root.exists():
            continue
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            if path.suffix.lower() not in VIDEO_EXTENSIONS | AUDIO_EXTENSIONS:
                continue
            digest = sha256(path)
            relative = path.relative_to(project).as_posix()
            try:
                metadata = probe(path)
                probe_error = None
            except (RuntimeError, ValueError, json.JSONDecodeError) as exc:
                metadata = {
                    "duration_s": None,
                    "has_video": path.suffix.lower() in VIDEO_EXTENSIONS,
                    "has_audio": path.suffix.lower() in AUDIO_EXTENSIONS,
                    "video": None,
                    "audio": None,
                }
                probe_error = str(exc)
                warnings.append({"code": "probe_failed", "path": relative, "message": str(exc)})

            identifier = source_id(role, path.stem, digest)
            sources.append(
                {
                    "source_id": identifier,
                    "role": role,
                    "path": relative,
                    "sha256": digest,
                    "bytes": path.stat().st_size,
                    "modified_ns": path.stat().st_mtime_ns,
                    "metadata": metadata,
                    "probe_error": probe_error,
                }
            )
            stem_roles.setdefault(path.stem.lower(), []).append(identifier)
            if digest in seen_hashes:
                warnings.append(
                    {
                        "code": "duplicate_content",
                        "path": relative,
                        "message": f"same bytes as {seen_hashes[digest]}",
                    }
                )
            else:
                seen_hashes[digest] = relative

    for stem, identifiers in stem_roles.items():
        if len(identifiers) > 1:
            warnings.append(
                {
                    "code": "duplicate_stem",
                    "stem": stem,
                    "source_ids": identifiers,
                    "message": "same filename stem appears more than once; source IDs remain hash-distinct",
                }
            )

    payload = {
        "schema_version": 1,
        "project": project.name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_path": str(project),
        "source_count": len(sources),
        "sources": sources,
        "warnings": warnings,
    }
    atomic_json_write(output, payload)
    print(json.dumps({"output": str(output), "sources": len(sources), "warnings": len(warnings)}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileExistsError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
