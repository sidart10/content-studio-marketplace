#!/usr/bin/env python3
"""Clean a draft before review: strip invisible characters, straighten curly quotes, and report what to rewrite.

    python3 clean_text.py draft.md                 # cleaned text to stdout, report to stderr
    python3 clean_text.py draft.md -o clean.md     # write the cleaned text
    python3 clean_text.py draft.md --in-place      # overwrite the draft (only the automatic fixes change it)
    python3 clean_text.py draft.md --spoken        # a Short script: skip written-only items ("follow for more")
    python3 clean_text.py draft.md --json
    python3 clean_text.py --self-test

Only invisible characters, curly quotes and the ellipsis character change automatically. Dashes, stock words and
sentence shapes are reported for a hand rewrite; nothing is swapped for a "plainer" word. Exit 1 when anything is left
to rewrite. Adapted from humanize.py (Jakeschincariol/instagram-agent-skill, MIT); see THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if not __package__:  # run as a file path (python3 tools/writing/clean_text.py): find the checkout root
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.writing.posts.social_text import clean, render_clean_report  # noqa: E402


def self_test() -> int:
    draft = "Claude Code is a harness​ around the model — it’s robust. Follow for more."
    out, rep = clean(draft)
    spoken_out, spoken = clean(draft, scope="spoken")
    checks = {
        "zero_width_removed": "​" not in out,
        "curly_quote_straightened": "it's" in out,
        "harness_kept": "harness" in out and not any(h["find"] == "harness" for h in rep["lexicon"]),
        "em_dash_reported_not_swapped": "—" in out and bool(rep["dashes"]),
        "stock_word_reported_not_swapped": "robust" in out and any(h["find"] == "robust" for h in rep["lexicon"]),
        "follow_bait_written_only": any(h["find"] == "follow for more" for h in rep["lexicon"])
        and not any(h["find"] == "follow for more" for h in spoken["lexicon"]),
        "urls_untouched": clean("see https://x.com/a’b")[0].endswith("a’b"),
    }
    print(json.dumps({"passed": all(checks.values()), "self_test": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="draft file, or - for stdin")
    ap.add_argument("-o", "--out", type=Path)
    ap.add_argument("--in-place", action="store_true")
    ap.add_argument("--spoken", action="store_true", help="spoken script: skip written-only checks")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.input:
        ap.error("give a draft file or -")
    raw = sys.stdin.read() if a.input == "-" else Path(a.input).read_text(encoding="utf-8")
    text, report = clean(raw, scope="spoken" if a.spoken else "written")
    if a.json:
        print(json.dumps({"text": text, "report": report}, indent=1, ensure_ascii=False))
    else:
        if a.in_place and a.input != "-":
            Path(a.input).write_text(text, encoding="utf-8")
        elif a.out:
            a.out.write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        print(render_clean_report(report), file=sys.stderr)
    left = report["dashes"] or report["lexicon"] or report["structures"]
    return 1 if left else 0


if __name__ == "__main__":
    raise SystemExit(main())
