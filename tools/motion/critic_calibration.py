#!/usr/bin/env python3
"""The motion critic's calibration status: how often its preference matched Sid's pick.

    python3 -m tools.motion.critic_calibration [--root DIR] [--version N]

Prints {"critic_version", "picks", "agreement", "status", "blocks"}. Read by `mmg check` (L5: open vetoes block only
when the critic is `trusted`), `mmg critic-prep`, and the motion-critic agent (step 10), so the rule lives in one place.

Scored pairs come from every `critic.jsonl` under workspace/1-Projects/*/assets/motion/ and under the critic eval set,
workspace/4-Resources/research/motion-system/critic-eval/ (missing is fine). A judgement line of this critic version,
not blind-leaked and not run after the pick, scores when a `sid_pick` of the same spec in the same file set decided
its pair: 1 when `preference_id` is the pick, 0.5 for a tie, 0 otherwise. Agreement is the mean of the latest 40.
Status: `calibrating` under 20 scored pairs, `trusted` at 20 or more with agreement >= 0.65, `advisory` below that.
Malformed lines (bad JSON, a non-object, an option that is not an object with a string id) are skipped.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))

import argparse
import json
import sys
from pathlib import Path

from tools.shared.paths import repo_root
from tools.shared.workspace_layout import is_split_mode, resolve_layout

CRITIC_VERSION = 3  # keep in step with studio-plugin/agents/motion-critic.md ("Critic version")
MIN_PICKS = 20
TRUST_AT = 0.65
WINDOW = 40
PROJECT_GLOB = "workspace/1-Projects/*/assets/motion/**/critic.jsonl"
EVAL_DIR = "workspace/4-Resources/research/motion-system/critic-eval"


def _lines(f: Path):
    try:
        text = f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(e, dict):
            yield e


def option_ids(j: dict) -> set:
    """The option ids of a judgement; extra non-object entries (a stray `"probe": "B"`) are ignored. Empty when no
    option is an object with a string id."""
    opts = j.get("options")
    if not isinstance(opts, dict):
        return set()
    return {o["id"] for o in opts.values() if isinstance(o, dict) and isinstance(o.get("id"), str)}


def critic_files(root: Path | None = None) -> list:
    if root is not None:
        base = Path(root)
        files = sorted(base.glob(PROJECT_GLOB))
        ev = base / EVAL_DIR
        if ev.is_dir():
            files += sorted(ev.glob("**/critic.jsonl"))
        return files
    if is_split_mode():
        layout = resolve_layout()
        files = sorted(layout.projects_dir.glob("*/assets/motion/**/critic.jsonl"))
        ev = layout.banks_dir / "research/motion-system/critic-eval"
        if ev.is_dir():
            files += sorted(ev.glob("**/critic.jsonl"))
        return files
    base = repo_root()
    files = sorted(base.glob(PROJECT_GLOB))
    ev = base / EVAL_DIR
    if ev.is_dir():
        files += sorted(ev.glob("**/critic.jsonl"))
    return files


def scores(files, version: int = CRITIC_VERSION) -> list:
    """One score per judged pair that Sid's pick decided, oldest judgement first."""
    judged, picks = [], []
    for f in files:
        for e in _lines(Path(f)):
            ev = e.get("event")
            if ev == "judgement" and e.get("critic_version") == version and not e.get("blind_leak") \
                    and not e.get("after_pick") and len(option_ids(e)) >= 2 and isinstance(e.get("spec"), str):
                judged.append(e)
            elif ev == "sid_pick" and isinstance(e.get("pick"), str) and isinstance(e.get("spec"), str):
                over = e.get("over")
                picks.append(dict(e, over=[o for o in over if isinstance(o, str)] if isinstance(over, list) else []))
    out = []
    for j in sorted(judged, key=lambda e: str(e.get("at") or "")):
        ids = option_ids(j)
        hits = [p for p in picks if p["spec"] == j["spec"] and p["pick"] in ids and (ids - {p["pick"]}) <= set(p["over"])]
        if hits:
            p = max(hits, key=lambda p: str(p.get("at") or ""))
            out.append(0.5 if j.get("preference") == "tie" else float(j.get("preference_id") == p["pick"]))
    return out


def status(root: Path | None = None, version: int = CRITIC_VERSION, files=None) -> dict:
    """{"critic_version", "picks", "agreement", "status", "blocks"}; `blocks` is True only for `trusted`, the one
    status in which an open veto stops a graphic reaching Sid."""
    s = scores(critic_files(root) if files is None else files, version)
    recent = s[-WINDOW:]
    agree = round(sum(recent) / len(recent), 3) if recent else None
    st = "calibrating" if len(s) < MIN_PICKS else ("trusted" if agree >= TRUST_AT else "advisory")
    return {"critic_version": version, "picks": len(s), "agreement": agree, "status": st, "blocks": st == "trusted"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", help="checkout root to read (default: this checkout)")
    ap.add_argument("--version", type=int, default=CRITIC_VERSION)
    a = ap.parse_args(argv)
    print(json.dumps(status(Path(a.root) if a.root else None, a.version)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
