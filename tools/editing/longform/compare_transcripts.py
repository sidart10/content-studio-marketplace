#!/usr/bin/env python3
"""Compare an approved expected transcript with a rendered transcript."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import re
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected", type=Path)
    parser.add_argument("actual", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--max-missing-ratio", type=float, default=0.03)
    parser.add_argument("--max-unexpected-ratio", type=float, default=0.03)
    parser.add_argument("--max-gap-s", type=float, default=2.0)
    return parser.parse_args()


_UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                       "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_ORD = {"first": "one", "second": "two", "third": "three", "fifth": "five", "eighth": "eight", "ninth": "nine",
        "twelfth": "twelve", "twentieth": "twenty", "thirtieth": "thirty", "fortieth": "forty", "fiftieth": "fifty"}


def _number_words(words: list[str]) -> list[str]:
    """Spoken numbers to digits so a script's "twenty-nine" matches a transcript's "29" (and "29th")."""
    out: list[str] = []
    i = 0
    while i < len(words):
        w = words[i]
        base, suffix = w, ""
        if w in _ORD or (w.endswith("th") and w[:-2] in _UNITS):
            base, suffix = _ORD.get(w, w[:-2]), "th"
        if base in _TENS:
            value = _TENS[base]
            nxt = words[i + 1] if i + 1 < len(words) else ""
            nbase, nsuffix = (_ORD.get(nxt, nxt[:-2] if nxt.endswith("th") else nxt),
                              "th" if (nxt in _ORD or nxt.endswith("th")) else "")
            if not suffix and nbase in _UNITS and 0 < _UNITS[nbase] < 10:
                out.append(f"{value + _UNITS[nbase]}{nsuffix}")
                i += 2
                continue
            out.append(f"{value}{suffix}")
        elif base in _UNITS and (suffix or base not in {"one"}):
            out.append(f"{_UNITS[base]}{suffix}")
        else:
            out.append(w)
        i += 1
    return [re.sub(r"^(\d+)(st|nd|rd)$", r"\1th", t) for t in out]


def tokens(text: str) -> list[str]:
    return _number_words(re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", text.lower()))


def expected_text(payload: dict) -> str:
    if isinstance(payload.get("text"), str):
        return payload["text"]
    return " ".join(str(segment.get("expected_text", "")) for segment in payload.get("segments", []))


def repeated_ngrams(values: list[str], size: int = 4) -> dict[str, int]:
    if len(values) < size:
        return {}
    counts = Counter(tuple(values[index : index + size]) for index in range(len(values) - size + 1))
    return {" ".join(key): count for key, count in counts.items() if count > 1}


def main() -> int:
    args = parse_args()
    expected_payload = json.loads(args.expected.read_text(encoding="utf-8"))
    actual_payload = json.loads(args.actual.read_text(encoding="utf-8"))
    expected_tokens = tokens(expected_text(expected_payload))
    actual_tokens = tokens(actual_payload.get("text", ""))
    matcher = SequenceMatcher(a=expected_tokens, b=actual_tokens, autojunk=False)
    missing: list[str] = []
    unexpected: list[str] = []
    operations: list[dict] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        operation = {
            "type": tag,
            "expected": expected_tokens[i1:i2],
            "actual": actual_tokens[j1:j2],
        }
        operations.append(operation)
        if tag in {"delete", "replace"}:
            missing.extend(expected_tokens[i1:i2])
        if tag in {"insert", "replace"}:
            unexpected.extend(actual_tokens[j1:j2])

    missing_ratio = len(missing) / max(1, len(expected_tokens))
    unexpected_ratio = len(unexpected) / max(1, len(expected_tokens))
    expected_repeats = repeated_ngrams(expected_tokens)
    actual_repeats = repeated_ngrams(actual_tokens)
    new_repeats = {
        phrase: count
        for phrase, count in actual_repeats.items()
        if count > expected_repeats.get(phrase, 0)
    }
    suspicious_gaps = []
    actual_words = [word for word in actual_payload.get("words", []) if word.get("start_s") is not None and word.get("end_s") is not None]
    for previous, current in zip(actual_words, actual_words[1:]):
        gap = float(current["start_s"]) - float(previous["end_s"])
        if gap > args.max_gap_s:
            suspicious_gaps.append(
                {
                    "after_word_id": previous.get("id"),
                    "before_word_id": current.get("id"),
                    "gap_s": round(gap, 3),
                }
            )

    failures = []
    if missing_ratio > args.max_missing_ratio:
        failures.append("missing_words")
    if unexpected_ratio > args.max_unexpected_ratio:
        failures.append("unexpected_words")
    if new_repeats:
        failures.append("new_repeated_phrase")
    if suspicious_gaps:
        failures.append("suspicious_gap")
    report = {
        "schema_version": 1,
        "passed": not failures,
        "expected_tokens": len(expected_tokens),
        "actual_tokens": len(actual_tokens),
        "missing_ratio": round(missing_ratio, 6),
        "unexpected_ratio": round(unexpected_ratio, 6),
        "operations": operations,
        "new_repeated_ngrams": new_repeats,
        "suspicious_gaps": suspicious_gaps,
        "failures": failures,
    }
    report_path = args.report or args.actual.with_name(args.actual.stem + "-comparison.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": not failures, "failures": failures, "report": str(report_path)}))
    return 0 if not failures else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
