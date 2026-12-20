"""Video generation through treg (tools/shared/treg_client.py), for models fal does not list.

treg holds the provider key and bills per call, so no new account is needed. A clip is three kinds of call:
one paid start, free status checks, and a download. The layer's own gate ticket is handed to treg_client so the
clip is approved and recorded once, at the price treg settles when it reports one.
"""

from __future__ import annotations

import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

from tools.generation.vendor.openmontage.base_tool import BaseTool, ToolResult

DONE = {"completed", "succeeded", "success"}
FAILED = {"failed", "cancelled", "canceled", "expired", "error"}


def find_urls(body: Any) -> List[str]:
    """Download links in a finished task's status, signed ones first. The task's own polling link is not one."""
    signed: List[str] = []
    other: List[str] = []

    def walk(node: Any, key: str = "") -> None:
        if isinstance(node, dict):
            for name, value in node.items():
                walk(value, str(name))
        elif isinstance(node, list):
            for value in node:
                walk(value, key)
        elif isinstance(node, str) and node.startswith("https://") and "url" in key.lower() and key != "polling_url":
            (other if "unsigned" in key.lower() else signed).append(node)

    walk(body)
    return signed + other


def is_video(data: bytes) -> bool:
    return len(data) > 1024 and (data[4:8] == b"ftyp" or data[:4] == b"\x1aE\xdf\xa3")   # MP4/MOV or WebM


class TregVideo(BaseTool):
    name = "treg_video"
    capability = "video_generation"
    provider = "treg"
    capabilities = ["text_to_video"]
    best_for = ["Video models fal does not list, on treg's key"]
    takes_ticket = True   # generate.run_one hands over its gate ticket instead of letting treg_client ask again

    def execute(self, inputs: Dict[str, Any]) -> ToolResult:
        return ToolResult(success=False, error="treg video runs only through tools.generation.generate (it needs the gate ticket)")

    def execute_gated(self, inputs: Dict[str, Any], *, ticket: Any, ceiling_usd: float, caller: str,
                      client: Any = None, sleep=time.sleep, fetch=None) -> ToolResult:
        from tools.shared import treg_client
        client = client or treg_client
        spec = dict(inputs)
        route = {name: spec.pop(name) for name in ("endpoint", "poll", "fetch")}
        out = Path(spec.pop("output_path"))
        timeout, every = float(spec.pop("poll_timeout", 1200)), float(spec.pop("poll_interval", 20))
        if spec.pop("operation", "text_to_video") != "text_to_video":
            return ToolResult(success=False, error="this treg route is set up for text to video only")
        try:
            started = client.call(route["endpoint"], caller=caller, data=spec, ticket=ticket, ceiling_usd=ceiling_usd)
        except client.TregError as exc:
            return ToolResult(success=False, error=str(exc))
        body = started.body if isinstance(started.body, dict) else {}
        task = body.get("id")
        reserved = None if started.cost_micro is None else started.cost_micro / 1_000_000
        if not task:
            return ToolResult(success=False, error=f"treg accepted the call but returned no task id; outcome unknown: {str(started.body)[:200]}",
                              data={"billed_usd": reserved})
        deadline, status = time.time() + timeout, str(body.get("status", "")).lower()
        while status not in DONE and status not in FAILED:
            if time.time() > deadline:
                return ToolResult(success=False, error=f"task {task} still pending after {int(timeout)}s; outcome unknown",
                                  data={"task": task, "billed_usd": reserved})
            sleep(every)
            try:
                body = client.call(route["poll"], caller=caller, method="GET", query={"id": task}, ticket=ticket, ceiling_usd=0.0).body
            except client.TregError as exc:
                if getattr(exc, "status", None) and 400 <= exc.status < 500 and exc.status != 429:
                    return ToolResult(success=False, error=f"task {task}: status check refused; outcome unknown: {exc}",
                                      data={"task": task, "billed_usd": reserved})
                continue   # a network slip or a 5xx: keep waiting until the deadline
            body = body if isinstance(body, dict) else {}
            status = str(body.get("status", "")).lower()
        usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
        billed = usage.get("cost") if isinstance(usage.get("cost"), (int, float)) else reserved
        if status in FAILED:
            return ToolResult(success=False, error=f"task {task} {status}: {str(body.get('error') or body)[:200]}",
                              data={"task": task, "billed_usd": billed if usage else 0.0})
        data: Optional[bytes] = None
        for url in find_urls(body):
            try:
                data = (fetch or _download)(url)
            except Exception:
                data = None
            if data and is_video(data):
                break
            data = None
        if data is None and route.get("fetch"):
            try:
                raw = client.call(route["fetch"], caller=caller, method="GET", query={"id": task}, ticket=ticket, ceiling_usd=0.0).raw
                data = raw if raw and is_video(raw) else None
            except client.TregError:
                data = None
        if data is None:
            return ToolResult(success=False, error=f"task {task} finished but its file could not be downloaded; it was billed",
                              data={"task": task, "billed_usd": billed})
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        return ToolResult(success=True, artifacts=[str(out)], cost_usd=billed, model=spec.get("model"),
                          data={"task": task, "billed_usd": billed})


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "content-studio/generation"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return response.read()
