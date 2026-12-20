#!/usr/bin/env python3
"""Generate evidence-backed readiness states for creator and analytics connections."""

from __future__ import annotations

import argparse
import json
import os
import sys
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from typing import Any


STATUSES = ("ready", "configured_unverified", "missing", "blocked")


if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.io import atomic_write_json as atomic_write  # noqa: E402


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--yt-dlp-path", type=Path)
    result.add_argument("--last30days-skill", required=True, type=Path)
    result.add_argument("--apify-config", type=Path)
    result.add_argument("--sheet-writer-status", choices=STATUSES, default="configured_unverified")
    result.add_argument("--scheduler-status", choices=STATUSES, default="missing")
    result.add_argument("--youtube-analytics-status", choices=STATUSES, default="missing")
    result.add_argument("--output", required=True, type=Path)
    return result


def main() -> int:
    arguments = parser().parse_args()
    resolved_yt_dlp = arguments.yt_dlp_path or (
        Path(found) if (found := shutil.which("yt-dlp")) else None
    )
    yt_status = "missing"
    yt_evidence: dict[str, Any] = {"path": str(resolved_yt_dlp) if resolved_yt_dlp else None}
    if resolved_yt_dlp and resolved_yt_dlp.is_file():
        completed = subprocess.run(
            [str(resolved_yt_dlp), "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if completed.returncode == 0 and completed.stdout.strip():
            yt_status = "ready"
            yt_evidence["version"] = completed.stdout.strip().splitlines()[-1]
        else:
            yt_status = "blocked"
            yt_evidence["returncode"] = completed.returncode

    last30days = arguments.last30days_skill.expanduser().resolve()
    skill_file = last30days / "SKILL.md"
    runner = last30days / "scripts/last30days.py"
    last30days_ready = skill_file.is_file() and runner.is_file()

    apify_status = "missing"
    apify_evidence: dict[str, Any] = {"config": None, "actors": []}
    if arguments.apify_config and arguments.apify_config.expanduser().is_file():
        apify_path = arguments.apify_config.expanduser().resolve()
        apify_evidence["config"] = str(apify_path)
        try:
            payload = json.loads(apify_path.read_text(encoding="utf-8"))
            url = str(payload.get("mcpServers", {}).get("apify", {}).get("url") or "")
            tools = url.split("tools=", 1)[1].split("&", 1)[0] if "tools=" in url else ""
            actors = [value for value in tools.split(",") if value]
            apify_evidence["actors"] = actors
            if actors:
                apify_status = "configured_unverified"
        except (OSError, json.JSONDecodeError):
            apify_status = "blocked"

    connections = [
        {
            "id": "yt_dlp",
            "required": True,
            "status": yt_status,
            "evidence": yt_evidence,
        },
        {
            "id": "last30days",
            "required": True,
            "status": "ready" if last30days_ready else "missing",
            "evidence": {
                "skill_file": str(skill_file),
                "runner": str(runner),
            },
        },
        {
            "id": "sheet_writer",
            "required": True,
            "status": arguments.sheet_writer_status,
            "evidence": {"classification_source": "explicit_runtime_probe"},
        },
        {
            "id": "scheduler",
            "required": True,
            "status": arguments.scheduler_status,
            "evidence": {"classification_source": "explicit_runtime_probe"},
        },
        {
            "id": "youtube_analytics_oauth",
            "required": True,
            "status": arguments.youtube_analytics_status,
            "evidence": {"classification_source": "explicit_oauth_probe"},
        },
        {
            "id": "apify",
            "required": False,
            "status": apify_status,
            "evidence": apify_evidence,
        },
    ]
    payload = {
        "schema_version": 1,
        "checked_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "connections": connections,
    }
    atomic_write(arguments.output, payload)
    print(
        json.dumps(
            {
                "ok": True,
                "output": str(arguments.output.expanduser().resolve()),
                "ready": sum(1 for row in connections if row["status"] == "ready"),
                "required_not_ready": [
                    row["id"]
                    for row in connections
                    if row["required"] and row["status"] != "ready"
                ],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
