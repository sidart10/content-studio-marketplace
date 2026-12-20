"""Optional local MCP stdio server for Content Studio tools and UI resources.

Pure Python stdlib JSON-RPC 2.0 over newline-delimited stdio so zero extra
runtime packages are required. Events and task status are local polling tools.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, IO

from tools.shared.paths import active_workspace_root, engine_root
from tools.workspace.creator.doctor import run_doctor

SERVER_NAME = "content-studio-mcp"
SERVER_VERSION = "0.5.0"
PROTOCOL_VERSION = "2025-03-26"

UI_RESOURCES: dict[str, dict[str, str]] = {
    "ui://content-studio/crate": {
        "name": "Crate Asset Browser",
        "description": "Interactive local asset browser for sounds, graphics, thumbnails, B-roll, logos, and icons.",
        "mimeType": "text/html;profile=mcp-app",
    },
    "ui://content-studio/review-script": {
        "name": "Script Review Page",
        "description": "Interactive script review surface built on the Content Studio review kit.",
        "mimeType": "text/html;profile=mcp-app",
    },
    "ui://content-studio/review-beat": {
        "name": "Beat Review Page",
        "description": "Interactive beat-by-beat Short cut review surface.",
        "mimeType": "text/html;profile=mcp-app",
    },
}

TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "name": "content_studio_doctor",
        "description": "Run read-only Content Studio preflight and report unlocked capability tiers (never returns secrets).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "no_process_env": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "content_studio_open_crate",
        "description": "Inspect local Crate asset summary and attach the MCP App UI resource for inline rendering.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "_meta": {"ui": {"resourceUri": "ui://content-studio/crate"}},
    },
    {
        "name": "content_studio_open_review",
        "description": "Attach a local script or beat Review Page MCP App UI resource with CLI fallback instructions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["script", "beat"], "default": "script"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "content_studio_watch_events",
        "description": "Poll workspace Studio/Board event queue (.state/mcp-events.jsonl).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel": {
                    "type": "string",
                    "enum": ["all", "studio.approval", "studio.cutnote", "board.task", "render.completed"],
                    "default": "all",
                },
                "since": {"type": "integer", "minimum": 0, "default": 0},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "content_studio_task_status",
        "description": "Inspect async render/export task state recorded in .state/mcp-tasks.json.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
]


def _resolve_ws(explicit: Path | None) -> Path:
    if explicit is not None:
        return Path(explicit).expanduser().resolve()
    try:
        return active_workspace_root()
    except FileNotFoundError:
        return Path.cwd().resolve()


def _inlined_html(kind: str) -> str:
    eng = engine_root()
    kit_candidates = (
        eng / "tools/review/resources/kit.css",
        eng / "studio-plugin/references/review-pages/kit.css",
    )
    kit_css = next((p.read_text(encoding="utf-8").strip() for p in kit_candidates if p.is_file()), "")
    source_map = {
        "ui://content-studio/crate": eng / "tools/assets/crate/page.html",
        "ui://content-studio/review-script": eng / "tools/review/resources/script-review.html",
        "ui://content-studio/review-beat": eng / "tools/review/resources/beat-review.html",
    }
    src = source_map.get(kind)
    if src is None or not src.is_file():
        return f"<!doctype html><html><body><h1>{kind}</h1><p>Run `cs crate serve` or `cs review` locally.</p></body></html>\n"
    html = src.read_text(encoding="utf-8")
    return html.replace("/* @kit */", kit_css, 1)


def _read_events(ws: Path, *, channel: str = "all", since: int = 0) -> dict[str, Any]:
    path = ws / ".state/mcp-events.jsonl"
    events: list[dict[str, Any]] = []
    if path.is_file():
        for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if idx <= since or not line.strip():
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if not isinstance(ev, dict):
                continue
            ev_chan = str(ev.get("channel") or "unknown")
            if channel != "all" and ev_chan != channel:
                continue
            events.append({"seq": idx, "channel": ev_chan, "summary": ev.get("summary"), "project": ev.get("project"), "at": ev.get("at")})
    next_cursor = max((e["seq"] for e in events), default=since)
    return {"events": events, "next_cursor": next_cursor, "source": ".state/mcp-events.jsonl"}


def _read_tasks(ws: Path, *, task_id: str | None = None) -> dict[str, Any]:
    path = ws / ".state/mcp-tasks.json"
    if not path.is_file():
        return {"tasks": [], "found": False if task_id else True}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {"tasks": [], "error": "invalid_tasks_json"}
    tasks = raw.get("tasks") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    if task_id:
        match = [t for t in tasks if isinstance(t, dict) and t.get("id") == task_id]
        return {"tasks": match, "found": bool(match)}
    return {"tasks": tasks, "found": True}


class ContentStudioMCPServer:
    def __init__(self, workspace_dir: Path | None = None):
        self.workspace_dir = _resolve_ws(workspace_dir)

    def handle_request(self, req: dict[str, Any]) -> dict[str, Any] | None:
        method = req.get("method")
        req_id = req.get("id")
        params = req.get("params") or {}

        # Notifications have no id and expect no response.
        if req_id is None and method in ("notifications/initialized", "initialized"):
            return None

        try:
            if method == "initialize":
                result = {
                    "protocolVersion": PROTOCOL_VERSION,
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                    "capabilities": {
                        "tools": {},
                        "resources": {},
                    },
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS_SPEC}
            elif method == "resources/list":
                result = {
                    "resources": [
                        {"uri": uri, **meta}
                        for uri, meta in sorted(UI_RESOURCES.items())
                    ]
                }
            elif method == "resources/read":
                uri = str(params.get("uri") or "")
                if uri not in UI_RESOURCES:
                    return _error(req_id, -32602, f"Unknown resource URI: {uri}")
                html = _inlined_html(uri)
                result = {
                    "contents": [{
                        "uri": uri,
                        "mimeType": UI_RESOURCES[uri]["mimeType"],
                        "text": html,
                    }]
                }
            elif method == "tools/call":
                result = self._call_tool(str(params.get("name") or ""), params.get("arguments") or {})
            else:
                return _error(req_id, -32601, f"Method not found: {method}")
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except Exception as exc:
            return _error(req_id, -32000, str(exc))

    def _call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "content_studio_doctor":
            report = run_doctor(
                workspace_dir=self.workspace_dir,
                allow_process_env=not bool(args.get("no_process_env", False)),
            )
            return {"content": [{"type": "text", "text": json.dumps(report, indent=2, sort_keys=True)}]}
        if name == "content_studio_open_crate":
            payload = {
                "ui_resource": "ui://content-studio/crate",
                "fallback_command": "cs crate serve",
                "workspace": str(self.workspace_dir),
            }
            return {
                "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                "_meta": {"ui": {"resourceUri": "ui://content-studio/crate"}},
            }
        if name == "content_studio_open_review":
            kind = "beat" if args.get("kind") == "beat" else "script"
            uri = f"ui://content-studio/review-{kind}"
            payload = {
                "ui_resource": uri,
                "fallback_command": f"cs review {kind} serve <project-dir>",
                "workspace": str(self.workspace_dir),
            }
            return {
                "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                "_meta": {"ui": {"resourceUri": uri}},
            }
        if name == "content_studio_watch_events":
            channel = str(args.get("channel") or "all")
            since = int(args.get("since") or 0)
            payload = _read_events(self.workspace_dir, channel=channel, since=since)
            return {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}]}
        if name == "content_studio_task_status":
            task_id = args.get("task_id")
            payload = _read_tasks(self.workspace_dir, task_id=str(task_id) if task_id else None)
            return {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}]}
        raise ValueError(f"Unknown tool: {name}")

    def serve_stdio(self, inp: IO[str] | None = None, out: IO[str] | None = None) -> int:
        reader = inp or sys.stdin
        writer = out or sys.stdout
        for raw_line in reader:
            line = raw_line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except ValueError:
                writer.write(json.dumps(_error(None, -32700, "Parse error")) + "\n")
                writer.flush()
                continue
            resp = self.handle_request(req)
            if resp is not None:
                writer.write(json.dumps(resp) + "\n")
                writer.flush()
        return 0


def _error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}
