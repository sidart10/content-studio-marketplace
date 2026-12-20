#!/usr/bin/env python3
"""Real toolchain build evaluator for the two self-hostable Cloudflare companion repos.

Verifies ONLY the two active Wave 1 companions:
  1. content-studio-cloudflare: npm install --legacy-peer-deps, typecheck, build,
     Vitest (asserting Agents tab stays hidden when ENABLE_AGENTS_BOARD is unset),
     wrangler.jsonc default flag check, and wrangler deploy --dry-run
  2. comment-to-dm-cloudflare: npm install, typecheck, Vitest, wrangler deploy --dry-run

Runnable directly:
    python3 evals/companions/test_companion_builds.py \
        --studio-dir /path/to/content-studio-cloudflare \
        --comment-dm-dir /path/to/comment-to-dm-cloudflare \
        [--json]
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Any

COMPANION_NAMES: tuple[str, ...] = (
    "content-studio-cloudflare",
    "comment-to-dm-cloudflare",
)


def _tail(text: str, max_lines: int = 12, max_chars: int = 800) -> str:
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    joined = "\n".join(lines[-max_lines:])
    return joined[-max_chars:]


def _run_step(
    name: str,
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
    timeout: int = 300,
) -> dict[str, Any]:
    started = time.monotonic()
    run_env = os.environ.copy() if env is None else env
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=run_env,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except FileNotFoundError:
        return {
            "step": name,
            "command": cmd,
            "ok": False,
            "returncode": 127,
            "elapsed_s": round(time.monotonic() - started, 2),
            "error": f"Binary not found: {cmd[0]}",
        }
    except subprocess.TimeoutExpired:
        return {
            "step": name,
            "command": cmd,
            "ok": False,
            "returncode": 124,
            "elapsed_s": round(time.monotonic() - started, 2),
            "error": f"Timed out after {timeout}s",
        }

    elapsed = round(time.monotonic() - started, 2)
    entry: dict[str, Any] = {
        "step": name,
        "command": cmd,
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "elapsed_s": elapsed,
    }
    if proc.returncode != 0:
        entry["stdout_tail"] = _tail(proc.stdout or "")
        entry["stderr_tail"] = _tail(proc.stderr or "")
    return entry


def _check_agents_board_flag_off(repo_dir: Path) -> dict[str, Any]:
    """Assert exported Studio config leaves ENABLE_AGENTS_BOARD unset or '0'."""
    started = time.monotonic()
    wrangler_jsonc = repo_dir / "wrangler.jsonc"
    if not wrangler_jsonc.is_file():
        return {
            "step": "agents_flag_default_off",
            "command": ["check", "wrangler.jsonc"],
            "ok": False,
            "returncode": 1,
            "elapsed_s": round(time.monotonic() - started, 2),
            "error": "Missing wrangler.jsonc",
        }
    raw = wrangler_jsonc.read_text(encoding="utf-8")
    enabled = re.search(r'"ENABLE_AGENTS_BOARD"\s*:\s*"1"', raw)
    if enabled:
        return {
            "step": "agents_flag_default_off",
            "command": ["check", "wrangler.jsonc"],
            "ok": False,
            "returncode": 1,
            "elapsed_s": round(time.monotonic() - started, 2),
            "error": "ENABLE_AGENTS_BOARD must not default to '1' in exported Studio wrangler.jsonc",
        }
    return {
        "step": "agents_flag_default_off",
        "command": ["check", "wrangler.jsonc"],
        "ok": True,
        "returncode": 0,
        "elapsed_s": round(time.monotonic() - started, 2),
    }


def _evaluate_studio(repo_dir: Path, *, timeout: int) -> dict[str, Any]:
    steps: list[dict[str, Any]] = [_check_agents_board_flag_off(repo_dir)]
    if not steps[0]["ok"]:
        return {"name": "content-studio-cloudflare", "status": "fail", "dir": str(repo_dir), "steps": steps}

    # Run npm install, typecheck, build, Vitest (asserting Agents tab hidden when flag unset), and wrangler dry-run.
    steps_spec = [
        ("npm_install", ["npm", "install", "--legacy-peer-deps"]),
        ("typecheck", ["npm", "run", "typecheck"]),
        ("build", ["npm", "run", "build"]),
        ("test", ["npm", "test"]),
        ("wrangler_dry_run", ["npx", "wrangler", "deploy", "--dry-run"]),
    ]
    for step_name, cmd in steps_spec:
        res = _run_step(step_name, cmd, cwd=repo_dir, timeout=timeout)
        steps.append(res)
        if not res["ok"]:
            return {"name": "content-studio-cloudflare", "status": "fail", "dir": str(repo_dir), "steps": steps}

    # Explicitly assert features.test.ts exists and covers Agents tab hiding when ENABLE_AGENTS_BOARD is unset.
    features_test = repo_dir / "test" / "features.test.ts"
    if not features_test.is_file() or "ENABLE_AGENTS_BOARD" not in features_test.read_text(encoding="utf-8"):
        steps.append(
            {
                "step": "agents_tab_hidden_test_present",
                "command": ["check", "test/features.test.ts"],
                "ok": False,
                "returncode": 1,
                "elapsed_s": 0.0,
                "error": "Expected test/features.test.ts verifying Agents tab hidden when ENABLE_AGENTS_BOARD is unset",
            }
        )
        return {"name": "content-studio-cloudflare", "status": "fail", "dir": str(repo_dir), "steps": steps}
    steps.append(
        {
            "step": "agents_tab_hidden_test_present",
            "command": ["check", "test/features.test.ts"],
            "ok": True,
            "returncode": 0,
            "elapsed_s": 0.0,
        }
    )
    return {"name": "content-studio-cloudflare", "status": "pass", "dir": str(repo_dir), "steps": steps}


def _evaluate_comment_dm(repo_dir: Path, *, timeout: int) -> dict[str, Any]:
    steps_spec = [
        ("npm_install", ["npm", "install"]),
        ("typecheck", ["npm", "run", "typecheck"]),
        ("test", ["npm", "test"]),
        ("wrangler_dry_run", ["npx", "wrangler", "deploy", "--dry-run"]),
    ]
    steps: list[dict[str, Any]] = []
    for step_name, cmd in steps_spec:
        res = _run_step(step_name, cmd, cwd=repo_dir, timeout=timeout)
        steps.append(res)
        if not res["ok"]:
            return {"name": "comment-to-dm-cloudflare", "status": "fail", "dir": str(repo_dir), "steps": steps}
    return {"name": "comment-to-dm-cloudflare", "status": "pass", "dir": str(repo_dir), "steps": steps}


def run_companion_builds(
    *,
    studio_dir: Path | None = None,
    comment_dm_dir: Path | None = None,
    timeout: int = 300,
) -> dict[str, Any]:
    """Run real build, Vitest, and wrangler dry-run toolchains for supplied companion repos."""
    started = time.monotonic()
    resolved: dict[str, Path | None] = {
        "content-studio-cloudflare": studio_dir or (
            Path(os.environ["CONTENT_STUDIO_COMPANION_STUDIO_DIR"])
            if os.environ.get("CONTENT_STUDIO_COMPANION_STUDIO_DIR")
            else None
        ),
        "comment-to-dm-cloudflare": comment_dm_dir or (
            Path(os.environ["CONTENT_STUDIO_COMPANION_COMMENT_DM_DIR"])
            if os.environ.get("CONTENT_STUDIO_COMPANION_COMMENT_DM_DIR")
            else None
        ),
    }

    any_present = any(path is not None for path in resolved.values())
    if any_present and (not shutil.which("npm") or not shutil.which("node")):
        return {
            "schema_version": 1,
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "passed": False,
            "error": "missing_binary",
            "hint": "Install Node.js 22+ and npm to run companion repository builds.",
            "elapsed_s": round(time.monotonic() - started, 2),
            "companions": [],
        }

    evaluators = {
        "content-studio-cloudflare": _evaluate_studio,
        "comment-to-dm-cloudflare": _evaluate_comment_dm,
    }
    flag_hints = {
        "content-studio-cloudflare": "--studio-dir",
        "comment-to-dm-cloudflare": "--comment-dm-dir",
    }

    results: list[dict[str, Any]] = []
    for cname in COMPANION_NAMES:
        target = resolved[cname]
        if target is None:
            results.append(
                {
                    "name": cname,
                    "status": "skipped",
                    "hint": f"No local checkout supplied for {cname}; pass {flag_hints[cname]} <path>.",
                    "steps": [],
                }
            )
            continue
        target_path = Path(target).expanduser().resolve()
        if not target_path.is_dir():
            results.append(
                {
                    "name": cname,
                    "status": "fail",
                    "dir": str(target_path),
                    "error": f"Companion directory does not exist: {target_path}",
                    "steps": [],
                }
            )
            continue
        results.append(evaluators[cname](target_path, timeout=timeout))

    failed = [r for r in results if r["status"] == "fail"]
    passed_count = sum(1 for r in results if r["status"] == "pass")
    skipped_count = sum(1 for r in results if r["status"] == "skipped")

    return {
        "schema_version": 1,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "passed": len(failed) == 0,
        "counts": {
            "pass": passed_count,
            "fail": len(failed),
            "skipped": skipped_count,
        },
        "elapsed_s": round(time.monotonic() - started, 2),
        "companions": results,
    }


def _print_human(report: dict[str, Any]) -> None:
    overall = "PASS" if report.get("passed") else "FAIL"
    counts = report.get("counts") or {}
    print(
        f"[{overall}] Companion builds — "
        f"pass={counts.get('pass', 0)} fail={counts.get('fail', 0)} skipped={counts.get('skipped', 0)} "
        f"({report.get('elapsed_s', 0.0)}s)"
    )
    if report.get("error"):
        print(f"  ERROR: {report['error']} — {report.get('hint', '')}")
        return
    for item in report.get("companions", []):
        st = str(item.get("status", "unknown")).upper()
        name = item.get("name", "unknown")
        if st == "SKIPPED":
            print(f"  [SKIPPED] {name:26s} {item.get('hint', '')}")
            continue
        step_summary = ", ".join(
            f"{s['step']}:{'ok' if s['ok'] else 'FAIL'}({s['elapsed_s']}s)" for s in item.get("steps", [])
        )
        print(f"  [{st:7s}] {name:26s} {step_summary}")
        if item.get("error"):
            print(f"            {item['error']}")
        for step in item.get("steps", []):
            if not step.get("ok"):
                if step.get("error"):
                    print(f"            {step['step']} error: {step['error']}")
                if step.get("stderr_tail"):
                    print(f"            {step['step']} stderr:\n{step['stderr_tail']}")
                elif step.get("stdout_tail"):
                    print(f"            {step['step']} stdout:\n{step['stdout_tail']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    parser.add_argument("--studio-dir", type=Path, default=None, help="Path to content-studio-cloudflare repo")
    parser.add_argument("--comment-dm-dir", type=Path, default=None, help="Path to comment-to-dm-cloudflare repo")
    parser.add_argument("--timeout", type=int, default=300, help="Per-command timeout in seconds (default: 300)")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    parser.add_argument("--out", type=Path, default=None, help="Write JSON receipt to file")
    args = parser.parse_args(argv)

    report = run_companion_builds(
        studio_dir=args.studio_dir,
        comment_dm_dir=args.comment_dm_dir,
        timeout=args.timeout,
    )
    if args.out is not None:
        out_path = args.out.expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_human(report)
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
