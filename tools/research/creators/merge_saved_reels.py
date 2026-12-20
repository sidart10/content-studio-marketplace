#!/usr/bin/env python3
"""Append newly pulled Instagram saved reels to saved-reels.tsv, deduped by code.

Input is the JSON array the browser recipe returns (references/instagram-saves-recipe.md):
[{"code": ..., "user": ..., "duration_s": ..., "plays": ..., "taken_at": ...}, ...]
Existing rows are never rewritten or reordered; new rows are appended in the order given.
Stdlib only.

Usage:
  python3 merge_saved_reels.py --rows <pulled.json> [--tsv <saved-reels.tsv>]
  python3 merge_saved_reels.py --known-codes      # print known codes as a JSON array for the recipe
  python3 merge_saved_reels.py --self-test
"""
import argparse, csv, json, sys, tempfile
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.workspace_layout import resolve_layout


def _default_tsv() -> Path:
    return resolve_layout().banks_dir / "research/youtube-channels/shorts/instagram-saves/saved-reels.tsv"


def __getattr__(name: str):
    if name == "ROOT":
        return resolve_layout().workspace_root
    if name == "TSV":
        return _default_tsv()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
COLUMNS = ["code", "user", "duration_s", "plays", "taken_at"]


def known_codes(tsv):
    if not tsv.exists():
        return []
    return [r["code"] for r in csv.DictReader(tsv.open(), delimiter="\t") if r.get("code")]


def merge(tsv, rows):
    seen = set(known_codes(tsv))
    new = []
    for r in rows:
        code = str(r.get("code") or "").strip()
        if not code or code in seen:
            continue
        seen.add(code)
        new.append({c: "" if r.get(c) is None else str(r.get(c)) for c in COLUMNS} | {"code": code})
    if new:
        write_header = not tsv.exists() or tsv.stat().st_size == 0
        tsv.parent.mkdir(parents=True, exist_ok=True)
        with tsv.open("a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
            if write_header:
                w.writeheader()
            w.writerows(new)
    return new


def self_test():
    with tempfile.TemporaryDirectory() as d:
        tsv = Path(d) / "saved-reels.tsv"
        tsv.write_text("code\tuser\tduration_s\tplays\ttaken_at\nAAA\tone\t30.0\t100\t1790000000\n")
        added = merge(tsv, [{"code": "BBB", "user": "two", "duration_s": 45.5, "plays": None, "taken_at": 1791000000},
                            {"code": "AAA", "user": "one", "duration_s": 30, "plays": 100, "taken_at": 1790000000},
                            {"code": "BBB", "user": "two"}, {"user": "nocode"}])
        codes = known_codes(tsv)
        ok = [a["code"] for a in added] == ["BBB"] and codes == ["AAA", "BBB"] and tsv.read_text().count("\n") == 3
    print(json.dumps({"passed": ok, "codes": codes}))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=Path)
    ap.add_argument("--tsv", type=Path, default=None)
    ap.add_argument("--known-codes", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    tsv = a.tsv or _default_tsv()
    if a.known_codes:
        print(json.dumps(known_codes(tsv)))
        return 0
    if not a.rows:
        ap.error("--rows is required")
    added = merge(tsv, json.loads(a.rows.read_text()))
    print(json.dumps({"added": len(added), "codes": [r["code"] for r in added], "tsv": str(tsv)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
