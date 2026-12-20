#!/usr/bin/env python3
"""Where treg money goes: spend by caller tag, grouped by skill family, with the balance and auto top-up.

    python3 -m tools.analytics.treg_spend [--days N] [--json]

Wraps `treg usage --by skill --json` and `treg balance` (both read-only and free), run through
tools/workspace/with-secrets.sh. treg's ledger is complete, so the dollars are exact; what it can't say is who made an
untagged call. Every caller now tags itself (X-Treg-Meta: skill=<caller>): skill scripts through
tools.shared.treg_client and tools.shared.treg, agents' own `treg call` in Bash through the PreToolUse hook
tools/workspace/hooks/treg_tag.py (tag agent:<project>). A family is the tag up to its first ":" or "." (agent:VID-...
is family "agent", one line per project). The report flags an unattributed share over 10%: some path still sends no
tag (or the window reaches back before 2026-11-23, when tagging became universal).

TREG_SPEND_FIXTURE=<dir> reads usage.json, balance.json and balance.txt from that folder instead of treg (tests).
Nothing here tops up, changes billing or prints a token.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
WITH_SECRETS = ROOT / "tools/workspace/with-secrets.sh"
UNATTRIBUTED_FLAG = 0.10
_AUTO = re.compile(r"auto top-up\s+(.*)")

Runner = Callable[[List[str]], str]


def _treg(args: List[str]) -> str:
    cmd = ([str(WITH_SECRETS)] if WITH_SECRETS.is_file() else []) + ["treg"] + args
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"treg {' '.join(args)} failed: {(done.stderr or done.stdout).strip().splitlines()[:1]}")
    return done.stdout


def _fixture_runner(folder: Path) -> Runner:
    def run(args: List[str]) -> str:
        if args[0] == "usage":
            return (folder / "usage.json").read_text(encoding="utf-8")
        if "--json" in args:
            return (folder / "balance.json").read_text(encoding="utf-8")
        return (folder / "balance.txt").read_text(encoding="utf-8")
    return run


def default_runner() -> Runner:
    fx = os.environ.get("TREG_SPEND_FIXTURE")
    return _fixture_runner(Path(fx)) if fx else _treg


def family(tag: str) -> str:
    return re.split(r"[:.]", tag, maxsplit=1)[0] or tag


def report(days: int = 30, runner: Optional[Runner] = None) -> Dict[str, Any]:
    run = runner or default_runner()
    usage = json.loads(run(["usage", "--by", "skill", "--days", str(days), "--json"]))
    total = int(usage.get("total_micro") or 0)
    unattributed = int(usage.get("unattributed_micro") or 0)
    families: Dict[str, Dict[str, Any]] = {}
    for row in usage.get("rows") or []:
        tag = str(row.get("value") or "")
        fam = families.setdefault(family(tag), {"family": family(tag), "micro": 0, "calls": 0, "tags": []})
        fam["micro"] += int(row.get("charged_micro") or 0)
        fam["calls"] += int(row.get("calls") or 0)
        fam["tags"].append({"tag": tag, "usd": round(int(row.get("charged_micro") or 0) / 1e6, 4), "calls": int(row.get("calls") or 0)})
    fams = sorted(families.values(), key=lambda f: -f["micro"])
    for f in fams:
        f["usd"] = round(f.pop("micro") / 1e6, 4)
        f["share"] = round(f["usd"] * 1e6 / total, 4) if total else 0.0
        f["tags"].sort(key=lambda t: -t["usd"])
    share = round(unattributed / total, 4) if total else 0.0

    balance: Dict[str, Any] = {}
    try:
        b = json.loads(run(["balance", "--json", "--limit", "1"]))
        if "balance_usd" not in b:
            raise ValueError("treg balance gave no balance_usd")
        balance["usd"] = round(float(b["balance_usd"]), 4)
    except Exception as exc:   # the usage numbers still stand
        balance["error"] = str(exc)[:200]
    try:
        m = _AUTO.search(run(["balance", "--limit", "1"]))
        balance["auto_topup"] = m.group(1).strip() if m else None
    except Exception:
        balance["auto_topup"] = None

    return {"days": days, "since": usage.get("since"), "total_usd": round(total / 1e6, 4),
            "attributed_usd": round(int(usage.get("attributed_micro") or 0) / 1e6, 4),
            "unattributed_usd": round(unattributed / 1e6, 4), "unattributed_share": share,
            "flag": share > UNATTRIBUTED_FLAG, "families": fams, "balance": balance}


def render(r: Dict[str, Any], tags_per_family: int = 5) -> str:
    L = [f"treg spend, last {r['days']} days (since {str(r.get('since') or '?')[:10]}): ${r['total_usd']:.2f}"]
    bal = r["balance"]
    if "usd" in bal:
        L.append(f"Balance ${bal['usd']:.2f}" + (f"; auto top-up {bal['auto_topup']}" if bal.get("auto_topup") else ""))
    elif bal.get("error"):
        L.append(f"Balance not read: {bal['error']}")
    L.append("")
    for f in r["families"]:
        L.append(f"  {f['family']:<34} ${f['usd']:>8.4f}  {f['share'] * 100:5.1f}%  {f['calls']} calls")
        if len(f["tags"]) > 1 or f["tags"][0]["tag"] != f["family"]:
            for t in f["tags"][:tags_per_family]:
                L.append(f"      {t['tag']:<40} ${t['usd']:.4f}  {t['calls']} calls")
            if len(f["tags"]) > tags_per_family:
                L.append(f"      ... {len(f['tags']) - tags_per_family} more")
    L.append(f"  {'(unattributed)':<34} ${r['unattributed_usd']:>8.4f}  {r['unattributed_share'] * 100:5.1f}%")
    if r["flag"]:
        L += ["", f"FLAG: {r['unattributed_share'] * 100:.0f}% of the spend has no caller tag (over 10%). Calls since "
              "2026-11-23 are tagged by treg_client, tools.shared.treg and the treg_tag Bash hook; untagged money in "
              "a window after that means some path still calls treg without X-Treg-Meta."]
    return "\n".join(L) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=30, help="window in days (treg allows up to 365; default 30)")
    ap.add_argument("--json", action="store_true", help="print the data instead of the text")
    args = ap.parse_args(argv)
    try:
        r = report(args.days)
    except Exception as exc:
        print(f"treg_spend: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(r, indent=1) if args.json else render(r), end="" if not args.json else "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
