#!/usr/bin/env python3
"""Validate a reference-derived editing grammar before it governs a cut."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import sys
from pathlib import Path


REQUIRED_GRAMMAR = {"opening", "coverage_ratios", "punch_ins", "layouts", "text", "transitions", "sound_design", "adopt", "avoid", "do_not_copy"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--require-approved", action="store_true")
    parser.add_argument("--report", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    path = args.profile.expanduser().resolve()
    profile = json.loads(path.read_text(encoding="utf-8"))
    errors: list[dict] = []

    def require(condition: bool, code: str, location: str, message: str) -> None:
        if not condition:
            errors.append({"code": code, "location": location, "message": message})

    require(profile.get("schema_version") == 1, "schema_version", "schema_version", "must equal 1")
    require(isinstance(profile.get("project"), str) and profile["project"].startswith("VID-"), "invalid_project", "project", "must be a VID project slug")
    sources = profile.get("sources")
    require(isinstance(sources, list) and bool(sources), "missing_sources", "sources", "must contain at least one reference")
    for index, source in enumerate(sources if isinstance(sources, list) else []):
        location = f"sources[{index}]"
        for field in ("reference_id", "label", "analyzed_on", "rights_note"):
            require(isinstance(source.get(field), str) and bool(source[field].strip()), "missing_source_field", f"{location}.{field}", "is required")
        require(bool(source.get("url") or source.get("local_analysis_path")), "missing_source_pointer", location, "requires a URL or local analysis path")
        require("analysis" in str(source.get("rights_note", "")).lower(), "unsafe_rights_note", f"{location}.rights_note", "must state that the reference is analysis-only")

    grammar = profile.get("creative_grammar")
    require(isinstance(grammar, dict), "missing_grammar", "creative_grammar", "must be an object")
    if isinstance(grammar, dict):
        missing = sorted(REQUIRED_GRAMMAR - set(grammar))
        require(not missing, "incomplete_grammar", "creative_grammar", f"missing fields: {missing}")
        for field in ("layouts", "adopt", "avoid", "do_not_copy"):
            require(isinstance(grammar.get(field), list), "invalid_grammar_list", f"creative_grammar.{field}", "must be an array")

    approval = profile.get("approval")
    require(isinstance(approval, dict), "missing_approval", "approval", "must be an object")
    if args.require_approved and isinstance(approval, dict):
        require(approval.get("status") == "approved", "not_approved", "approval.status", "must equal approved")
        require(bool(approval.get("approved_by")), "missing_approver", "approval.approved_by", "is required")
        require(bool(approval.get("approved_on")), "missing_approval_date", "approval.approved_on", "is required")

    report = {"schema_version": 1, "profile": str(path), "valid": not errors, "errors": errors}
    report_path = (args.report or path.parent / "verification/reference-profile-validation.json").resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": not errors, "errors": len(errors), "report": str(report_path)}))
    return 0 if not errors else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
