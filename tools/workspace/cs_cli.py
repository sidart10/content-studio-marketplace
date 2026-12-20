#!/usr/bin/env python3
"""Cross-harness Content Studio CLI (`cs`).

Uniform entry point invoked by skills across Claude Code, Codex, Cursor,
Antigravity, Gemini CLI, and raw terminals:
  cs setup [--dir <path>] [--non-interactive]
  cs connect <provider> | --list
  cs doctor [--json]
  cs keys list|set|unset|check ...
  cs auth <youtube|linkedin|tiktok|x> ...
  cs config check|inspect ...
  cs run <tools.module> [args...]
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Callable, Sequence

from tools.shared.creator_context import ConfigError
from tools.shared.paths import engine_root, split_workspace_root
from tools.workspace.creator.connect import (
    CONNECT_GUIDES,
    format_connect_list_text,
    list_connect_providers,
    run_connect,
)
from tools.workspace.creator.credentials import (
    KNOWN_KEYS,
    PROVIDERS,
    KeySpec,
    normalize_backend,
    open_backend,
    provider_status,
    validate_key_name,
)
from tools.workspace.creator.doctor import format_doctor_text, run_doctor
from tools.workspace.creator.mcp_bridge import ContentStudioMCPServer
from tools.workspace.creator.oauth import OAUTH_PROVIDERS, run_oauth_flow
from tools.workspace.creator.scaffold import init_workspace, seed_project
from tools.workspace.creator.wizard import run_setup_wizard
from tools.workspace.runners.cli_commands import (
    RUNNER_COMMANDS,
    dispatch_runner_command,
    register_runner_commands,
)
from tools.posting.shared.context import open_direct_context
from tools.shared.http_safety import HttpSafetyError

__version__ = "0.1.0"


def _resolve_workspace(explicit: Path | None) -> Path:
    if explicit is not None:
        return Path(explicit).expanduser().resolve()
    try:
        split = split_workspace_root()
        if split is not None:
            return split
    except FileNotFoundError:
        pass
    return Path.cwd().resolve()


def _keys_for_target(target: str) -> list[KeySpec]:
    lowered = target.strip().lower()
    if lowered in PROVIDERS:
        return list(PROVIDERS[lowered].keys)
    upper = target.strip()
    if upper in KNOWN_KEYS:
        return [KNOWN_KEYS[upper][1]]
    validate_key_name(upper)
    return [KeySpec(upper, f"Custom credential {upper}", secret=True)]


def _cmd_setup(
    args: argparse.Namespace,
    *,
    prompt_plain: Callable[[str], str] = input,
) -> int:
    target = args.dir if args.dir is not None else args.workspace
    res = run_setup_wizard(
        target_dir=target,
        creator_name=args.name,
        brand_name=args.brand,
        timezone_name=args.timezone,
        non_interactive=args.non_interactive,
        backend=normalize_backend(args.backend),
        prompt_fn=prompt_plain,
        output_fn=(lambda _msg="": None) if args.json else print,
        allow_process_env=not args.no_process_env,
    )
    if args.json:
        print(json.dumps(res, indent=2, sort_keys=True))
    return 0 if res.get("ok") else 1


def _cmd_connect(
    args: argparse.Namespace,
    *,
    prompt_secret: Callable[[str], str] = getpass.getpass,
    prompt_plain: Callable[[str], str] = input,
) -> int:
    ws = _resolve_workspace(args.workspace)
    if args.list:
        res = list_connect_providers(
            ws,
            backend_name=args.backend,
            allow_process_env=not args.no_process_env,
            vault=args.vault,
            item=args.item,
        )
        if args.json:
            print(json.dumps(res, indent=2, sort_keys=True))
        else:
            print(format_connect_list_text(res))
        return 0
    if not args.provider:
        raise HttpSafetyError(
            "missing_provider",
            "provider",
            hint=f"Specify a provider (e.g. `cs connect youtube`) or run `cs connect --list` (supports: {', '.join(sorted(CONNECT_GUIDES))}).",
        )
    res = run_connect(
        args.provider,
        ws,
        backend_name=args.backend,
        no_browser=args.no_browser,
        port=args.port,
        check_only=args.check_only,
        oauth1=args.oauth1,
        prompt_secret=prompt_secret,
        prompt_plain=prompt_plain,
        output_fn=(lambda _msg="": None) if args.json else print,
        allow_process_env=not args.no_process_env,
        vault=args.vault,
        item=args.item,
        url_output_fn=(lambda m: print(m, file=sys.stderr, flush=True)) if (args.json and args.no_browser) else None,
    )
    if args.json:
        print(json.dumps(res, indent=2, sort_keys=True))
    return 0 if res.get("ok") else 1


def _cmd_doctor(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).expanduser().resolve() if args.workspace else None
    report = run_doctor(
        workspace_dir=ws,
        backend_name=normalize_backend(args.backend),
        allow_process_env=not args.no_process_env,
    )
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(format_doctor_text(report))
    return 0


def _cmd_keys_list(args: argparse.Namespace) -> int:
    ws = _resolve_workspace(args.workspace)
    backend = open_backend(
        args.backend,
        workspace_root=ws,
        allow_process_env=not args.no_process_env,
        vault=args.vault,
        item=args.item,
    )
    status = provider_status(backend)
    if args.json:
        print(json.dumps({"backend": backend.name, "providers": status}, indent=2, sort_keys=True))
        return 0
    print(f"Credential status (backend: {backend.name}) — values are never shown:")
    for pid, info in sorted(status.items()):
        mark = "OK" if info["configured"] else ("PARTIAL" if info["partial"] else "missing")
        print(f"  [{mark:7s}] {pid:12s} ({info['category']}) — {info['description']}")
        for kname, kinfo in info["keys"].items():
            state = f"set ({kinfo['source']})" if kinfo["configured"] else ("missing" if kinfo["required"] else "optional")
            print(f"              {kname:30s} : {state}")
    return 0


def _cmd_keys_check(args: argparse.Namespace) -> int:
    ws = _resolve_workspace(args.workspace)
    backend = open_backend(
        args.backend,
        workspace_root=ws,
        allow_process_env=not args.no_process_env,
        vault=args.vault,
        item=args.item,
    )
    lowered = args.target.strip().lower()
    if lowered in PROVIDERS:
        pstatus = provider_status(backend)[lowered]
        results = {
            kname: {"configured": kinfo["configured"], "required": kinfo["required"]}
            for kname, kinfo in pstatus["keys"].items()
        }
        ok = bool(pstatus["configured"])
    else:
        specs = _keys_for_target(args.target)
        results = {spec.name: {"configured": backend.has(spec.name), "required": spec.required} for spec in specs}
        ok = all(info["configured"] or not info["required"] for info in results.values())
    payload = {"ok": ok, "target": args.target, "backend": backend.name, "keys": results}
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(f"{args.target}: {'configured' if ok else 'missing required keys'} (backend: {backend.name})")
        for kname, info in results.items():
            print(f"  {kname}: {'set' if info['configured'] else 'missing'}")
    return 0 if ok else 1


def _cmd_keys_set(
    args: argparse.Namespace,
    *,
    prompt_secret: Callable[[str], str] = getpass.getpass,
    prompt_plain: Callable[[str], str] = input,
    stdin_reader: Callable[[], str] | None = None,
) -> int:
    ws = _resolve_workspace(args.workspace)
    backend = open_backend(
        args.backend,
        workspace_root=ws,
        allow_process_env=False,
        vault=args.vault,
        item=args.item,
    )
    specs = _keys_for_target(args.target)
    updated: list[str] = []
    skipped: list[str] = []

    if args.from_stdin:
        if len(specs) != 1:
            raise ConfigError("from_stdin_requires_single_key", "target")
        raw = (stdin_reader() if stdin_reader is not None else sys.stdin.read()).strip()
        if not raw:
            raise ConfigError("empty_secret_value", "credential_value")
        backend.set(specs[0].name, raw)
        updated.append(specs[0].name)
    else:
        if not sys.stdin.isatty() and prompt_secret is getpass.getpass:
            raise ConfigError("interactive_terminal_required", "stdin")
        for spec in specs:
            label = f"{spec.name} ({spec.description})"
            if not spec.required:
                label += " [optional, Enter to skip]"
            value = (prompt_secret(f"{label}: ") if spec.secret else prompt_plain(f"{label}: ")).strip()
            if not value:
                if spec.required:
                    skipped.append(spec.name)
                continue
            backend.set(spec.name, value)
            updated.append(spec.name)

    payload = {
        "ok": bool(updated),
        "backend": backend.name,
        "updated_keys": updated,
        "skipped_keys": skipped,
    }
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        if updated:
            print(f"Saved {', '.join(updated)} to {backend.name} backend (values hidden).")
        else:
            print("No keys updated.")
    return 0 if updated else 1


def _cmd_keys_unset(args: argparse.Namespace) -> int:
    ws = _resolve_workspace(args.workspace)
    backend = open_backend(
        args.backend,
        workspace_root=ws,
        allow_process_env=False,
        vault=args.vault,
        item=args.item,
    )
    specs = _keys_for_target(args.target)
    removed = [spec.name for spec in specs if backend.delete(spec.name)]
    payload = {"ok": True, "backend": backend.name, "removed_keys": removed}
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(f"Removed {', '.join(removed) if removed else 'none'} from {backend.name} backend.")
    return 0


def _cmd_auth(args: argparse.Namespace) -> int:
    ws = _resolve_workspace(args.workspace)
    if args.check:
        import inspect
        from tools.posting.shared.context import auth_check

        ctx = open_direct_context(
            ws,
            backend_name=args.backend,
            allow_process_env=not args.no_process_env,
            vault=args.vault,
            item=args.item,
        )
        sig = inspect.signature(auth_check)
        if "allow_refresh" in sig.parameters:
            res = auth_check(ctx, args.platform, allow_refresh=False)
        else:
            res = auth_check(ctx, args.platform)
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0 if res.get("ok") else 1

    if args.platform not in OAUTH_PROVIDERS:
        raise HttpSafetyError(
            "oauth_not_supported_for_platform",
            args.platform,
            hint=f"Interactive OAuth supports: {', '.join(sorted(OAUTH_PROVIDERS))}. For {args.platform}, use `cs keys set {args.platform}` or `cs auth check {args.platform}`.",
        )
    backend = open_backend(
        args.backend,
        workspace_root=ws,
        allow_process_env=not args.no_process_env,
        vault=args.vault,
        item=args.item,
    )

    def announce(url: str) -> None:
        if not args.json or args.no_browser:
            print(f"Open this URL in your browser to authorize {args.platform}:\n  {url}", file=sys.stderr, flush=True)

    result = run_oauth_flow(
        args.platform,
        backend,
        port=args.port,
        timeout_s=args.timeout,
        open_browser=not args.no_browser,
        on_authorize_url=announce,
    )
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"Authorized {result['platform']} and saved {', '.join(result['stored_keys'])} to {result['backend']}.")
    return 0


def _cmd_config(args: argparse.Namespace) -> int:
    ws = _resolve_workspace(args.workspace)
    cfg = Path(args.config).expanduser().resolve() if args.config else (ws / "creator.json")
    if not cfg.is_file():
        raise ConfigError("config_not_found", "creator_config")
    raw = json.loads(cfg.read_text(encoding="utf-8"))
    version = raw.get("version") if isinstance(raw, dict) else None
    if args.config_cmd == "check":
        if version == 2:
            from tools.workspace.creator.schema import load_v2
            load_v2(cfg)
            payload = {"valid": True, "version": 2, "credential_values_read": False}
        elif version == 1:
            from tools.workspace.creator_config import check_config
            payload = check_config(cfg, tuple(args.require or ()))
            payload["version"] = 1
        else:
            raise ConfigError("unsupported_version", "version")
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0 if payload.get("valid") else 1
    if args.config_cmd == "inspect":
        if version != 2:
            raise ConfigError("inspect_requires_v2", "version")
        from tools.workspace.creator.inspect import inspect_context
        from tools.workspace.creator.schema import load_v2
        from tools.workspace.creator.selection import select_context
        ctx = select_context(
            load_v2(cfg),
            engine_root=engine_root(),
            brand_id=args.brand,
            channel_id=args.channel,
        )
        print(json.dumps(inspect_context(ctx), indent=2, sort_keys=True))
        return 0
    raise ConfigError("unknown_subcommand", "config")


def _cmd_init(args: argparse.Namespace) -> int:
    ws = _resolve_workspace(args.workspace)
    res = init_workspace(
        ws,
        creator_name=args.name,
        timezone_name=args.timezone,
        brand_name=args.brand,
        dry_run=args.dry_run,
    )
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0


def _cmd_project(args: argparse.Namespace) -> int:
    ws = _resolve_workspace(args.workspace)
    if args.project_cmd == "new":
        res = seed_project(
            ws,
            args.slug,
            format_kind=args.format,
            title=args.title,
            visual_style=args.style,
            dry_run=args.dry_run,
        )
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0
    raise ConfigError("unknown_subcommand", "project")


def _engine_env(workspace: Path | None) -> dict[str, str]:
    env = os.environ.copy()
    eng = str(engine_root())
    orig = env.get("PYTHONPATH")
    env["PYTHONPATH"] = os.pathsep.join((eng, orig)) if orig else eng
    if workspace:
        env["CONTENT_STUDIO_WORKSPACE"] = str(Path(workspace).expanduser().resolve())
    return env


def _cmd_crate(args: argparse.Namespace) -> int:
    env = _engine_env(args.workspace)
    cmd = [sys.executable, "-m", "tools.assets.crate.app"]
    if args.workspace:
        cmd += ["--workspace", env["CONTENT_STUDIO_WORKSPACE"]]
    cmd += list(args.crate_args)
    return subprocess.run(cmd, env=env, check=False).returncode


def _module_available(module: str) -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec(module) is not None
    except ModuleNotFoundError:
        # A standalone wheel may omit an entire parent package.
        return False


def _cmd_review(args: argparse.Namespace) -> int:
    target_map = {
        "page": "tools.review.review_page",
        "script": "tools.review.scripts.script_review",
        "cut": "tools.review.cuts.cut_player",
        "beat": "tools.review.cuts.beat_review",
    }
    module = target_map[args.review_target]
    env = _engine_env(args.workspace)
    if not _module_available(module):
        print(json.dumps({
            "ok": False,
            "error": "review_module_unavailable",
            "target": args.review_target,
            "hint": "Use `cs review page` to build or check static review pages (this optional review module is not bundled in the minimal wheel).",
        }))
        return 2
    return subprocess.run([sys.executable, "-m", module, *args.review_args], env=env, check=False).returncode


def _cmd_mcp(args: argparse.Namespace) -> int:
    if args.mcp_cmd == "serve":
        ws = _resolve_workspace(args.workspace)
        return ContentStudioMCPServer(workspace_dir=ws).serve_stdio()
    raise ConfigError("unknown_subcommand", "mcp")


def _cmd_run(args: argparse.Namespace) -> int:
    module = args.module
    if not module.startswith("tools."):
        raise ConfigError("module_must_start_with_tools", "module")
    env = _engine_env(args.workspace)
    proc = subprocess.run([sys.executable, "-m", module, *args.module_args], env=env, check=False)
    return proc.returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(allow_abbrev=False, prog="cs", description="Content Studio cross-harness CLI")
    parser.add_argument("--version", action="version", version=f"cs {__version__}")
    parser.add_argument("--workspace", type=Path, default=None, help="Explicit creator workspace directory")
    sub = parser.add_subparsers(dest="command", required=True)

    # cs setup
    p_setup = sub.add_parser("setup", allow_abbrev=False, help="Guided 60-second first-time workspace setup wizard (local tools; BYOK keys optional)")
    p_setup.add_argument("--dir", type=Path, default=None, help="Target workspace directory (defaults to --workspace or current directory)")
    p_setup.add_argument("--name", default=None, help="Creator display name")
    p_setup.add_argument("--brand", default=None, help="Primary channel or brand name")
    p_setup.add_argument("--timezone", default=None, help="IANA timezone (auto-detected if omitted)")
    p_setup.add_argument("--non-interactive", action="store_true", help="Skip prompts and accept flags/defaults")
    p_setup.add_argument("--backend", default="env", help="Credential backend (env|keychain|1password)")
    p_setup.add_argument("--no-process-env", action="store_true", help="Inspect workspace .env only during readiness check")
    p_setup.add_argument("--json", action="store_true", help="Emit JSON output")

    # cs connect
    p_conn = sub.add_parser("connect", allow_abbrev=False, help="Guided 1-command setup and read-only verification for any supported provider")
    p_conn.add_argument("provider", nargs="?", default=None, help=f"Provider to connect ({', '.join(sorted(CONNECT_GUIDES))})")
    p_conn.add_argument("--list", action="store_true", help=f"List all {len(CONNECT_GUIDES)} supported providers and their status")
    p_conn.add_argument("--backend", default="env", help="Credential backend (env|keychain|1password)")
    p_conn.add_argument("--vault", default="Content Studio", help="1Password vault name (when backend=1password)")
    p_conn.add_argument("--item", default="credentials", help="1Password item name (when backend=1password)")
    p_conn.add_argument("--no-browser", action="store_true", help="Do not launch the browser automatically")
    p_conn.add_argument("--port", type=int, default=None, help="Override loopback OAuth callback port")
    p_conn.add_argument("--check-only", action="store_true", help="Run read-only verification probe without prompting or OAuth")
    p_conn.add_argument("--oauth1", action="store_true", help="For `x`: prompt legacy OAuth 1.0a keys instead of OAuth 2.0 PKCE")
    p_conn.add_argument("--no-process-env", action="store_true", help="Ignore ambient process environment variables")
    p_conn.add_argument("--json", action="store_true", help="Emit JSON output")

    # cs doctor
    p_doc = sub.add_parser("doctor", allow_abbrev=False, help="Read-only preflight check of Python, binaries, workspace, and key readiness")
    p_doc.add_argument("--json", action="store_true", help="Emit JSON report")
    p_doc.add_argument("--backend", default="env", help="Credential backend to inspect (env|keychain|1password)")
    p_doc.add_argument("--no-process-env", action="store_true", help="Inspect workspace .env only (ignore ambient env)")

    # cs keys
    p_keys = sub.add_parser("keys", allow_abbrev=False, help="Manage API keys and companion credentials without pasting secrets in chat")
    p_keys.add_argument("--backend", default="env", help="Credential backend (env|keychain|1password)")
    p_keys.add_argument("--vault", default="Content Studio", help="1Password vault name (when backend=1password)")
    p_keys.add_argument("--item", default="credentials", help="1Password item name (when backend=1password)")
    p_keys.add_argument("--no-process-env", action="store_true", help="Ignore ambient process environment variables")
    p_keys.add_argument("--json", action="store_true", help="Emit JSON output")
    ksub = p_keys.add_subparsers(dest="keys_cmd", required=True)
    p_klist = ksub.add_parser("list", allow_abbrev=False, help="Show configured/missing status for all providers (never prints values)")
    p_klist.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Emit JSON output")
    p_kcheck = ksub.add_parser("check", allow_abbrev=False, help="Check whether a provider or key is configured")
    p_kcheck.add_argument("target", help="Provider name (e.g. openai, studio, youtube) or KEY_NAME")
    p_kcheck.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Emit JSON output")
    p_kset = ksub.add_parser("set", allow_abbrev=False, help="Interactively set credentials in your terminal (never pass secrets as CLI args)")
    p_kset.add_argument("target", help="Provider name (e.g. openai, studio, youtube) or KEY_NAME")
    p_kset.add_argument("--from-stdin", action="store_true", help="Read one single key value from stdin (piped use)")
    p_kset.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Emit JSON output")
    p_kunset = ksub.add_parser("unset", allow_abbrev=False, help="Remove a provider's keys or a single key from the selected backend")
    p_kunset.add_argument("target", help="Provider name or KEY_NAME")
    p_kunset.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Emit JSON output")

    # cs auth
    p_auth = sub.add_parser("auth", allow_abbrev=False, help="Run local loopback OAuth 2.0 flow or check token readiness (`cs auth check <platform>`)")
    p_auth.add_argument("platform", choices=sorted(set(OAUTH_PROVIDERS) | {"instagram"}), help="Platform to authorize or check")
    p_auth.add_argument("--check", action="store_true", help="Check stored token validity without running interactive OAuth")
    p_auth.add_argument("--backend", default="env", help="Credential backend (env|keychain|1password)")
    p_auth.add_argument("--vault", default="Content Studio")
    p_auth.add_argument("--item", default="credentials")
    p_auth.add_argument("--port", type=int, default=None, help="Loopback callback port (defaults to platform's registered port; 0 = ephemeral)")
    p_auth.add_argument("--timeout", type=float, default=180.0, help="Seconds to wait for OAuth callback")
    p_auth.add_argument("--no-browser", action="store_true", help="Print the auth URL instead of launching a browser")
    p_auth.add_argument("--no-process-env", action="store_true")
    p_auth.add_argument("--json", action="store_true")

    # cs config
    p_cfg = sub.add_parser("config", allow_abbrev=False, help="Validate or inspect creator.json without touching credentials")
    p_cfg.add_argument("--config", type=Path, default=None, help="Explicit creator.json path")
    csub = p_cfg.add_subparsers(dest="config_cmd", required=True)
    p_ccheck = csub.add_parser("check", allow_abbrev=False, help="Validate creator.json")
    p_ccheck.add_argument("--require", action="append", default=[])
    p_cinsp = csub.add_parser("inspect", allow_abbrev=False, help="Inspect v2 creator context readiness (non-secret)")
    p_cinsp.add_argument("--brand", default=None)
    p_cinsp.add_argument("--channel", default=None)

    # cs init
    p_init = sub.add_parser("init", allow_abbrev=False, help="Scaffold a clean split creator workspace (creator.json, templates, banks)")
    p_init.set_defaults(json=True)
    p_init.add_argument("--name", default="Creator", help="Creator display name")
    p_init.add_argument("--timezone", default="Etc/UTC", help="IANA timezone (e.g. America/Los_Angeles)")
    p_init.add_argument("--brand", default="Main Channel", help="Primary brand or channel display name")
    p_init.add_argument("--dry-run", action="store_true", help="Preview files to create without writing")

    # cs project
    p_proj = sub.add_parser("project", allow_abbrev=False, help="Create or manage governed content projects in the workspace")
    psub = p_proj.add_subparsers(dest="project_cmd", required=True)
    p_pnew = psub.add_parser("new", allow_abbrev=False, help="Create a new governed project folder and content-manifest.yaml")
    p_pnew.add_argument("slug", help="Short lowercase-hyphen project slug (e.g. how-agents-work)")
    p_pnew.add_argument("--format", default="youtube-short", choices=("youtube-short", "youtube-longform", "vlog", "standalone-post"))
    p_pnew.add_argument("--title", default=None, help="Optional working title")
    p_pnew.add_argument("--style", default="editorial", help="Visual style name")
    p_pnew.add_argument("--dry-run", action="store_true")

    # cs crate
    p_crate = sub.add_parser("crate", allow_abbrev=False, help="Launch or inspect local Crate asset browser (`serve`, `data`, `--self-test`)")
    p_crate.add_argument("crate_args", nargs=argparse.REMAINDER)

    # cs review
    p_rev = sub.add_parser("review", allow_abbrev=False, help="Run local Review Pages (`page`, `script`, `cut`, `beat`)")
    p_rev.add_argument("review_target", choices=("page", "script", "cut", "beat"))
    p_rev.add_argument("review_args", nargs=argparse.REMAINDER)

    # cs mcp
    p_mcp = sub.add_parser("mcp", allow_abbrev=False, help="Optional local MCP stdio server for tools and UI resources")
    msub = p_mcp.add_subparsers(dest="mcp_cmd", required=True)
    msub.add_parser("serve", allow_abbrev=False, help="Run the local Content Studio MCP stdio bridge")

    # cs run
    p_run = sub.add_parser("run", allow_abbrev=False, help="Invoke a `tools.*` module with workspace context")
    p_run.add_argument("module", help="Python module path under tools.*")
    p_run.add_argument("module_args", nargs=argparse.REMAINDER)

    register_runner_commands(sub)

    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    prompt_secret: Callable[[str], str] = getpass.getpass,
    prompt_plain: Callable[[str], str] = input,
    stdin_reader: Callable[[], str] | None = None,
) -> int:
    parser = build_parser()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    # Allow pass-through flags (e.g. `cs crate --self-test`, `cs review page --self-test`, `cs run tools.x --help`)
    # without requiring `--`.
    passthrough_cmds = {"crate", "review", "run", "graph"}
    extra_args: list[str] = []
    idx = 0
    while idx < len(raw_argv):
        tok = raw_argv[idx]
        if tok == "--workspace":
            idx += 2
            continue
        if tok.startswith("--workspace="):
            idx += 1
            continue
        if tok in passthrough_cmds:
            split_at = idx + 1 + (1 if tok in ("review", "run") and idx + 1 < len(raw_argv) else 0)
            extra_args = raw_argv[split_at:]
            raw_argv = raw_argv[:split_at]
            break
        if tok == "auth" and idx + 2 < len(raw_argv) and raw_argv[idx + 1] == "check":
            # Normalize `cs auth check <platform> ...` -> `cs auth <platform> --check ...`
            raw_argv = raw_argv[: idx + 1] + [raw_argv[idx + 2], "--check"] + raw_argv[idx + 3 :]
            break
        break
    args = parser.parse_args(raw_argv)
    if args.command == "crate":
        args.crate_args = extra_args
    elif args.command == "review":
        args.review_args = extra_args
    elif args.command == "run":
        args.module_args = extra_args
    elif args.command == "graph":
        args.graph_args = extra_args
    try:
        if args.command == "setup":
            return _cmd_setup(args, prompt_plain=prompt_plain)
        if args.command == "connect":
            return _cmd_connect(args, prompt_secret=prompt_secret, prompt_plain=prompt_plain)
        if args.command == "doctor":
            return _cmd_doctor(args)
        if args.command == "keys":
            if args.keys_cmd == "list":
                return _cmd_keys_list(args)
            if args.keys_cmd == "check":
                return _cmd_keys_check(args)
            if args.keys_cmd == "set":
                return _cmd_keys_set(args, prompt_secret=prompt_secret, prompt_plain=prompt_plain, stdin_reader=stdin_reader)
            if args.keys_cmd == "unset":
                return _cmd_keys_unset(args)
        if args.command == "auth":
            return _cmd_auth(args)
        if args.command == "config":
            return _cmd_config(args)
        if args.command == "init":
            return _cmd_init(args)
        if args.command == "project":
            return _cmd_project(args)
        if args.command == "crate":
            return _cmd_crate(args)
        if args.command == "review":
            return _cmd_review(args)
        if args.command == "mcp":
            return _cmd_mcp(args)
        if args.command == "run":
            return _cmd_run(args)
        if args.command in RUNNER_COMMANDS:
            return dispatch_runner_command(args, _resolve_workspace)
        raise ConfigError("unknown_command", "command")
    except HttpSafetyError as error:
        payload = error.to_dict()
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            msg = f"Error ({error.code}): {error.field}"
            if error.hint:
                msg += f"\n  Hint: {error.hint}"
            print(msg, file=sys.stderr)
        return 2
    except ConfigError as error:
        payload = {"ok": False, "error": error.code, "field": error.field}
        if getattr(error, "hint", None):
            payload["hint"] = error.hint
        if getattr(error, "status_code", None) is not None:
            payload["status_code"] = error.status_code
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            msg = f"Error ({error.code}): {error.field}"
            if getattr(error, "hint", None):
                msg += f"\n  Hint: {error.hint}"
            print(msg, file=sys.stderr)
        return 2
    except Exception as error:
        try:
            from tools.shared.spend_gate import GateRefused, PostRefused
        except ImportError:
            GateRefused = ()  # type: ignore[assignment,misc]
            PostRefused = ()  # type: ignore[assignment,misc]
        if GateRefused and isinstance(error, GateRefused):
            payload = {
                "ok": False,
                "error": "spend_gate_refused",
                "reason": error.reason,
                "ask_id": error.ask_id,
                "ask": error.ask,
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, indent=2, sort_keys=True))
            else:
                print(f"Error (spend_gate_refused): {error.ask}", file=sys.stderr)
            return 3
        if PostRefused and isinstance(error, PostRefused):
            payload = {
                "ok": False,
                "error": "publish_approval_refused",
                "reason": str(error),
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, indent=2, sort_keys=True))
            else:
                print(f"Error (publish_approval_refused): {error}", file=sys.stderr)
            return 3
        raise


if __name__ == "__main__":
    raise SystemExit(main())
