#!/usr/bin/env python3
"""Check a caption or post the way the feed shows it: the preview before "more", one ask, no hashtags, no dashes, no
invisible characters, links where the platform can't click them, emoji density and optional search terms.

    python3 lint_caption.py publish/social/copy/instagram.md --platform instagram
    python3 lint_caption.py caption.txt --platform linkedin --keywords "AI agents,context window"
    pbpaste | python3 lint_caption.py - --platform x --json
    python3 lint_caption.py --self-test

Platforms: instagram (preview about 125 characters), linkedin (about 140), x (280), tiktok, youtube. Exit 1 on FIX,
0 on REVIEW or READY (decide each warning out loud). Adapted from caption.py (Jakeschincariol/instagram-agent-skill,
MIT); the checks live in lib/social_text.py.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.writing.posts.social_text import LIMITS, lint_caption, render_caption_lint  # noqa: E402


def self_test() -> int:
    def status(result, name):
        return next(c["status"] for c in result["checks"] if c["check"] == name)

    good = lint_caption("Your AI isn't learning anything about you. The app saves notes and pastes them in.\n\n"
                        "Did you think it was learning? Tell me below.", "instagram")
    tagged = lint_caption("New video on AI memory #ai #claude", "instagram")
    asks = lint_caption("Context is everything.\n\nLink in bio. Follow for more on AI agents.\n\nWhich app do you use? Tell me.",
                        "instagram")
    keyword = lint_caption("Comment below with your app.", "instagram")
    hidden = lint_caption("Context​ matters — a lot.", "linkedin")
    link_x = lint_caption("Full video: https://youtu.be/YDau0U_ohtQ", "x")
    checks = {
        "clean_caption_not_fix": good["verdict"] != "FIX" and status(good, "HOOK IS CONCRETE") == "PASS",
        "any_hashtag_fails": status(tagged, "HASHTAGS") == "FAIL",
        "three_asks_warn": status(asks, "ONE ASK") == "WARN" and len(asks["asks"]) == 3,
        "comment_below_is_not_keyword_ask": "comment a keyword" not in keyword["asks"],
        "dash_and_invisible_fail": status(hidden, "DASHES") == "FAIL" and status(hidden, "INVISIBLE") == "FAIL",
        "x_link_allowed": status(link_x, "LINKS") == "PASS",
    }
    print(json.dumps({"passed": all(checks.values()), "self_test": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="caption file, or - for stdin")
    ap.add_argument("--platform", default="instagram", choices=sorted(LIMITS))
    ap.add_argument("--keywords", default="", help="comma-separated phrases people would search for")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.input:
        ap.error("give a caption file or -")
    raw = sys.stdin.read() if a.input == "-" else Path(a.input).read_text(encoding="utf-8")
    result = lint_caption(raw, a.platform, a.keywords.split(","))
    print(json.dumps(result, indent=1, ensure_ascii=False) if a.json else render_caption_lint(result))
    return 1 if result["verdict"] == "FIX" else 0


if __name__ == "__main__":
    raise SystemExit(main())
