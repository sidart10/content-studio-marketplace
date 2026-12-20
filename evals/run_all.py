#!/usr/bin/env python3
"""Unified evaluation runner for the Content Studio marketplace.

Orchestrates offline structural, routing, safety/review contract, and clean-wheel
E2E suites, plus opt-in companion builds, read-only live provider smoke checks,
and blinded fresh-agent routing evaluations. Pure Python standard library.

Usage:
    python3 evals/run_all.py
    python3 evals/run_all.py --fast
    python3 evals/run_all.py --with-companions --json --out receipt.json
    python3 evals/run_all.py --live-readonly --workspace /path/to/workspace
    python3 evals/run_all.py --live-routing claude --routing-sample 25
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any


def _tail(text: str, max_lines: int = 16, max_chars: int = 1200) -> str:
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    joined = "\n".join(lines[-max_lines:])
    return joined[-max_chars:]


def _summarize_output(stdout: str, stderr: str) -> str:
    combined = (stdout + "\n" + stderr).strip()
    if not combined:
        return ""
    for line in reversed(combined.splitlines()):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(("[PASS]", "[FAIL]", "Ran ", "OK", "FAILED")):
            return stripped[:120]
    lines = [line.strip() for line in combined.splitlines() if line.strip()]
    return lines[-1][:120] if lines else ""


def _run_suite(
    name: str,
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
    verbose: bool = False,
) -> dict[str, Any]:
    started = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {
            "suite": name,
            "status": "fail",
            "returncode": 124,
            "elapsed_s": round(time.monotonic() - started, 2),
            "detail": f"Timed out after {timeout}s",
            "command": cmd,
        }
    except OSError as exc:
        return {
            "suite": name,
            "status": "fail",
            "returncode": 127,
            "elapsed_s": round(time.monotonic() - started, 2),
            "detail": str(exc),
            "command": cmd,
        }

    elapsed = round(time.monotonic() - started, 2)
    passed = proc.returncode == 0
    entry: dict[str, Any] = {
        "suite": name,
        "status": "pass" if passed else "fail",
        "returncode": proc.returncode,
        "elapsed_s": elapsed,
        "detail": _summarize_output(proc.stdout or "", proc.stderr or ""),
        "command": cmd,
    }
    if not passed or verbose:
        if (proc.stdout or "").strip():
            entry["stdout_tail"] = _tail(proc.stdout)
        if (proc.stderr or "").strip():
            entry["stderr_tail"] = _tail(proc.stderr)
    return entry


def run_all(args: argparse.Namespace) -> dict[str, Any]:
    evals_dir = Path(__file__).resolve().parent
    marketplace_root = (
        args.marketplace_root.expanduser().resolve()
        if args.marketplace_root is not None
        else Path(os.environ.get("CONTENT_STUDIO_MARKETPLACE_ROOT") or evals_dir.parent).resolve()
    )

    child_env = os.environ.copy()
    child_env["CONTENT_STUDIO_MARKETPLACE_ROOT"] = str(marketplace_root)

    started = time.monotonic()
    results: list[dict[str, Any]] = []

    # 1. Structure
    results.append(
        _run_suite(
            "structure",
            [sys.executable, str(evals_dir / "structure" / "test_marketplace_structure.py"), "-v"],
            cwd=marketplace_root,
            env=child_env,
            timeout=180,
            verbose=args.verbose,
        )
    )

    # 2. Offline routing validation
    results.append(
        _run_suite(
            "routing",
            [
                sys.executable,
                str(evals_dir / "routing" / "run_routing.py"),
                "--plugins-dir",
                str(marketplace_root / "plugins"),
            ],
            cwd=marketplace_root,
            env=child_env,
            timeout=120,
            verbose=args.verbose,
        )
    )

    # 3. Safety gates & local review/Crate HTTP contracts
    results.append(
        _run_suite(
            "contracts",
            [sys.executable, str(evals_dir / "contracts" / "test_safety_and_review.py"), "-v"],
            cwd=marketplace_root,
            env=child_env,
            timeout=180,
            verbose=args.verbose,
        )
    )

    # 4. Clean-wheel Tier 0 -> Tier 1 -> Tier 2 E2E pipeline
    if args.fast:
        results.append(
            {
                "suite": "e2e",
                "status": "skipped",
                "returncode": None,
                "elapsed_s": 0.0,
                "detail": "skipped via --fast",
            }
        )
    else:
        results.append(
            _run_suite(
                "e2e",
                [sys.executable, str(evals_dir / "e2e" / "test_clean_wheel_pipeline.py"), "-v"],
                cwd=marketplace_root,
                env=child_env,
                timeout=600,
                verbose=args.verbose,
            )
        )

    # 5. Optional companion builds (content-studio-cloudflare & comment-to-dm-cloudflare only)
    if args.with_companions:
        comp_cmd = [sys.executable, str(evals_dir / "companions" / "test_companion_builds.py")]
        if args.studio_dir is not None:
            comp_cmd.extend(["--studio-dir", str(args.studio_dir)])
        if args.comment_dm_dir is not None:
            comp_cmd.extend(["--comment-dm-dir", str(args.comment_dm_dir)])
        results.append(
            _run_suite(
                "companions",
                comp_cmd,
                cwd=marketplace_root,
                env=child_env,
                timeout=900,
                verbose=args.verbose,
            )
        )

    # 6. Optional opt-in read-only live provider smoke check
    if args.live_readonly:
        live_cmd = [
            sys.executable,
            str(evals_dir / "live" / "smoke_readonly.py"),
            "--live-readonly",
        ]
        if args.workspace is not None:
            live_cmd.extend(["--workspace", str(args.workspace)])
        results.append(
            _run_suite(
                "live-readonly",
                live_cmd,
                cwd=marketplace_root,
                env=child_env,
                timeout=180,
                verbose=args.verbose,
            )
        )

    # 7. Optional opt-in blinded fresh-agent routing evaluation
    if args.live_routing:
        lr_cmd = [
            sys.executable,
            str(evals_dir / "routing" / "run_routing.py"),
            "--plugins-dir",
            str(marketplace_root / "plugins"),
            "--live-agent",
            args.live_routing,
        ]
        if args.routing_sample is not None:
            lr_cmd.extend(["--sample", str(args.routing_sample)])
        if args.routing_seed is not None:
            lr_cmd.extend(["--seed", str(args.routing_seed)])
        results.append(
            _run_suite(
                f"live-routing:{args.live_routing}",
                lr_cmd,
                cwd=marketplace_root,
                env=child_env,
                timeout=600,
                verbose=args.verbose,
            )
        )

    total_elapsed = round(time.monotonic() - started, 2)
    pass_count = sum(1 for r in results if r["status"] == "pass")
    fail_count = sum(1 for r in results if r["status"] == "fail")
    skip_count = sum(1 for r in results if r["status"] == "skipped")

    return {
        "schema_version": 1,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "marketplace_root": str(marketplace_root),
        "fast": bool(args.fast),
        "passed": fail_count == 0,
        "counts": {
            "pass": pass_count,
            "fail": fail_count,
            "skipped": skip_count,
        },
        "total_elapsed_s": total_elapsed,
        "suites": results,
    }


def _print_summary(report: dict[str, Any]) -> None:
    overall = "PASS" if report.get("passed") else "FAIL"
    counts = report.get("counts") or {}
    print(
        f"[{overall}] Content Studio Evals — "
        f"pass={counts.get('pass', 0)} fail={counts.get('fail', 0)} skipped={counts.get('skipped', 0)} "
        f"total={report.get('total_elapsed_s', 0.0):.2f}s"
    )
    print(f"  {'SUITE':22s} {'STATUS':8s} {'TIME':>7s}  DETAIL")
    print(f"  {'-' * 22} {'-' * 8} {'-' * 7}  {'-' * 44}")
    for row in report.get("suites", []):
        status_label = str(row.get("status", "unknown")).upper()
        print(
            f"  {row.get('suite', ''):22s} {status_label:8s} "
            f"{row.get('elapsed_s', 0.0):6.2f}s  {row.get('detail', '')}"
        )
        if row.get("status") == "fail":
            if row.get("stderr_tail"):
                print(f"    --- stderr ({row['suite']}) ---")
                for line in row["stderr_tail"].splitlines():
                    print(f"    {line}")
            if row.get("stdout_tail"):
                print(f"    --- stdout ({row['suite']}) ---")
                for line in row["stdout_tail"].splitlines():
                    print(f"    {line}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    parser.add_argument(
        "--marketplace-root",
        type=Path,
        default=None,
        help="Exported marketplace root directory (default: parent of evals/ or CONTENT_STUDIO_MARKETPLACE_ROOT)",
    )
    parser.add_argument("--fast", action="store_true", help="Skip the clean-wheel E2E suite for fast CI checks")
    parser.add_argument("--with-companions", action="store_true", help="Also build and test companion repositories")
    parser.add_argument("--studio-dir", type=Path, default=None, help="Path to content-studio-cloudflare repo (with --with-companions)")
    parser.add_argument("--comment-dm-dir", type=Path, default=None, help="Path to comment-to-dm-cloudflare repo (with --with-companions)")
    parser.add_argument(
        "--live-readonly",
        action="store_true",
        help="Opt-in: run strictly read-only ($0 spend) live provider smoke checks",
    )
    parser.add_argument("--workspace", type=Path, default=None, help="Workspace directory for --live-readonly")
    parser.add_argument(
        "--live-routing",
        choices=("claude", "agy", "codex", "grok"),
        default=None,
        help="Opt-in: run blinded fresh-agent routing evaluation on the chosen harness",
    )
    parser.add_argument("--routing-sample", type=int, default=None, help="Sample size for --live-routing")
    parser.add_argument("--routing-seed", type=int, default=None, help="Shuffle seed for --live-routing")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON summary")
    parser.add_argument("--out", type=Path, default=None, help="Write JSON receipt to this file")
    parser.add_argument("-v", "--verbose", action="store_true", help="Include stdout/stderr tails even on passing suites")
    args = parser.parse_args(argv)

    report = run_all(args)
    if args.out is not None:
        out_path = args.out.expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_summary(report)
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
