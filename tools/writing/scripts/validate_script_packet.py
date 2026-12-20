#!/usr/bin/env python3
"""Validate an evidence-backed, category-aware video script packet.

--editorial-export is optional. Editorial Intelligence (the July-era app that produced it) was retired on 2026-10-15.
Without an export, the idea, transcript-insight and script-decision checks are reported as `not_linked` notes, not
errors, and voice evidence must cite VOICE.md evidence IDs (E1, E2, ...). With an export, those checks run as before
and voice evidence may cite accepted voice-signal script decisions or VOICE.md evidence IDs. Every other check (claims
and sources, proof plan, hook preview, promise contract, table read, beats, ending) runs either way.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import repo_root
from tools.shared.workspace_layout import resolve_layout
from typing import Any

EXPORT_LINKED_FIELDS = ("idea_id", "selected_hook_id", "transcript_insight_ids")


def default_voice_guide() -> Path:
    return resolve_layout().brand_dir / "VOICE.md"


def __getattr__(name: str) -> Any:
    if name == "WORKSPACE":
        layout = resolve_layout()
        return layout.workspace_root if layout.mode == "split" else repo_root()
    if name == "DEFAULT_VOICE_GUIDE":
        return str(default_voice_guide())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def load_json(path: Path) -> Any:
    return json.loads(path.expanduser().read_text(encoding="utf-8"))


def missing_fields(payload: dict[str, Any], fields: tuple[str, ...], prefix: str) -> list[str]:
    return [f"{prefix}_missing_{field}" for field in fields if payload.get(field) in (None, "", [])]


def voice_guide_ids(path: Path) -> set[str]:
    """Evidence IDs from the VOICE.md evidence table (rows like `| E1 | ... |`)."""
    return set(re.findall(r"^\|\s*(E\d+)\s*\|", path.read_text(encoding="utf-8"), re.MULTILINE))


def resolve_voice_guide(profiles: dict[str, Any], override: Path | None) -> Path:
    if override is not None:
        return override.expanduser()
    configured = profiles.get("core_voice", {}).get("voice_guide")
    if not configured:
        return default_voice_guide()
    if isinstance(configured, str) and configured.startswith("<brand>/"):
        return resolve_layout().brand_dir / configured.removeprefix("<brand>/")
    path = Path(configured)
    if path.is_absolute():
        return path
    layout = resolve_layout()
    base = layout.workspace_root if layout.mode == "split" else repo_root()
    return base / path


def not_linked(packet: dict[str, Any]) -> list[dict[str, Any]]:
    """The export-only checks, reported as notes when there is no editorial export."""
    reason = "no editorial export (Editorial Intelligence retired 2026-10-15); not checked"
    return [
        {"check": "idea", "status": "not_linked", "packet_value": packet.get("idea_id") or None, "reason": reason},
        {"check": "transcript_insights", "status": "not_linked",
         "packet_value": packet.get("transcript_insight_ids") or [], "reason": reason},
        {"check": "script_decisions", "status": "not_linked",
         "reason": reason + "; voice evidence checked against VOICE.md evidence IDs instead"},
    ]


def validate(
    packet: dict[str, Any],
    profiles: dict[str, Any],
    editorial: dict[str, Any] | None,
    stage: str = "draft",
    voice_ids: set[str] | None = None,
) -> list[str]:
    """Errors for the packet. editorial=None skips the export-linked checks (see not_linked());
    voice_ids are the VOICE.md evidence IDs voice_evidence_ids may cite."""
    voice_ids = voice_ids or set()
    required = (
        "idea_id",
        "video_category",
        "voice_profile",
        "audience",
        "promise",
        "selected_hook_id",
        "transcript_insight_ids",
        "voice_evidence_ids",
        "proof_plan",
        "preview",
        "promise_contract",
        "table_read",
        "claims",
        "beats",
        "ending",
    )
    if editorial is None:
        required = tuple(field for field in required if field not in EXPORT_LINKED_FIELDS)
    errors = missing_fields(packet, required, "packet")
    categories = profiles.get("categories", {})
    category = packet.get("video_category")
    if category and category not in categories:
        errors.append("unknown_video_category")
    expected_voice = profiles.get("core_voice", {}).get("profile_id")
    if expected_voice and packet.get("voice_profile") != expected_voice:
        errors.append("unknown_voice_profile")

    if editorial is not None:
        errors.extend(editorial_errors(packet, editorial))
    voice_decisions = {
        row.get("decision_id")
        for row in (editorial or {}).get("script_decisions", [])
        if isinstance(row, dict)
        and row.get("status") == "accepted"
        and row.get("voice_signal") is True
    }
    voice_evidence_ids = packet.get("voice_evidence_ids", [])
    if not isinstance(voice_evidence_ids, list) or not voice_evidence_ids:
        errors.append("script_packet_requires_voice_evidence")
    elif any(identifier not in voice_decisions | voice_ids for identifier in voice_evidence_ids):
        errors.append("script_packet_has_unknown_voice_evidence")
    errors.extend(content_errors(packet, categories, category, stage))
    errors.extend(take_errors(packet))
    return sorted(set(errors))


def take_errors(packet: dict[str, Any]) -> list[str]:
    """Sid's take comes before any hook or draft (Sid 2026-10-18, from the Haiku Short: every generic draft got good
    only once his view came in). Packets from schema_version 3 need his answers in his words, or a reason he gave for
    skipping; older packets are not held to it."""
    if int(packet.get("schema_version") or 0) < 3:
        return []
    take = packet.get("sid_take")
    if not isinstance(take, dict):
        return ["sid_take_missing"]
    if str(take.get("skipped_reason") or "").strip():
        return []
    answers = [row for row in take.get("answers") or [] if isinstance(row, dict) and str(row.get("sid_said") or "").strip()]
    errors = []
    if not answers:
        errors.append("sid_take_answers_missing")
    if not str(take.get("take") or "").strip():
        errors.append("sid_take_summary_missing")
    if not str(take.get("evidence_check") or "").strip():
        errors.append("sid_take_evidence_check_missing")
    return errors


def editorial_errors(packet: dict[str, Any], editorial: dict[str, Any]) -> list[str]:
    """Idea, hook and transcript-insight links against an Editorial Intelligence export."""
    errors: list[str] = []
    hook_rows = [row for row in editorial.get("hooks", []) if isinstance(row, dict)]
    hook_ids = {row.get("hook_id") for row in hook_rows}
    if packet.get("selected_hook_id") and packet.get("selected_hook_id") not in hook_ids:
        errors.append("selected_hook_not_in_editorial_export")
    insight_rows = [row for row in editorial.get("transcript_insights", []) if isinstance(row, dict)]
    insight_ids = {row.get("insight_id") for row in insight_rows}
    missing_insights = [
        identifier for identifier in packet.get("transcript_insight_ids", []) if identifier not in insight_ids
    ]
    if missing_insights:
        errors.append("script_packet_missing_transcript_insight")

    idea_rows = [row for row in editorial.get("ideas", []) if isinstance(row, dict)]
    idea = next((row for row in idea_rows if row.get("idea_id") == packet.get("idea_id")), None)
    if idea is None:
        errors.append("idea_not_in_editorial_export")
    else:
        if idea.get("evidence_ready") is not True:
            errors.append("idea_not_evidence_ready")
        if packet.get("selected_hook_id") not in idea.get("hook_ids", []):
            errors.append("selected_hook_not_linked_to_idea")
        if not set(packet.get("transcript_insight_ids", [])).issubset(set(idea.get("transcript_insight_ids", []))):
            errors.append("script_insights_not_linked_to_idea")
    reviewed_insights = {
        row.get("insight_id")
        for row in insight_rows
        if row.get("analysis_status") == "reviewed"
    }
    if any(identifier not in reviewed_insights for identifier in packet.get("transcript_insight_ids", [])):
        errors.append("script_packet_uses_unreviewed_insight")
    return errors


def content_errors(packet: dict[str, Any], categories: dict[str, Any], category: Any, stage: str) -> list[str]:
    """Proof plan, hook preview, promise contract, table read, claims, beats and ending."""
    errors: list[str] = []
    proof_plan = packet.get("proof_plan")
    ready_proof: set[str] = set()
    if not isinstance(proof_plan, list):
        errors.append("proof_plan_must_be_array")
    else:
        for item in proof_plan:
            if not isinstance(item, dict):
                errors.append("proof_plan_item_must_be_object")
                continue
            errors.extend(missing_fields(item, ("proof_type", "status", "evidence_keys"), "proof_plan_item"))
            if item.get("status") == "ready" and item.get("proof_type"):
                ready_proof.add(str(item["proof_type"]))
    required_proof = set(categories.get(category, {}).get("required_proof", [])) if category in categories else set()
    if not required_proof.issubset(ready_proof):
        errors.append("category_required_proof_missing")

    preview = packet.get("preview")
    if isinstance(preview, dict):
        errors.extend(
            missing_fields(
                preview,
                (
                    "hook_variants",
                    "selected_hook_variant",
                    "cold_open",
                    "representative_beat",
                    "direction_status",
                    "approved_at",
                ),
                "preview",
            )
        )
        variants = preview.get("hook_variants")
        normalized_variants = (
            [str(value).strip() for value in variants if isinstance(value, str) and value.strip()]
            if isinstance(variants, list)
            else []
        )
        if len(normalized_variants) < 3 or len(set(normalized_variants)) < 3:
            errors.append("preview_requires_three_unique_hook_variants")
        if preview.get("selected_hook_variant") not in normalized_variants:
            errors.append("selected_hook_variant_not_in_preview")
        if preview.get("direction_status") != "approved":
            errors.append("preview_direction_not_approved")
    elif preview is not None:
        errors.append("preview_must_be_object")

    promise_contract = packet.get("promise_contract")
    if isinstance(promise_contract, dict):
        errors.extend(
            missing_fields(
                promise_contract,
                (
                    "title_territory",
                    "thumbnail_promise",
                    "opening_payoff",
                    "body_proof",
                    "ending_resolution",
                ),
                "promise_contract",
            )
        )
    elif promise_contract is not None:
        errors.append("promise_contract_must_be_object")

    table_read = packet.get("table_read")
    if not isinstance(table_read, dict):
        if table_read is not None:
            errors.append("table_read_must_be_object")
    elif stage == "approval":
        errors.extend(missing_fields(table_read, ("status", "recorded_at"), "table_read"))
        if table_read.get("status") != "completed":
            errors.append("table_read_required_before_script_approval")

    claims = packet.get("claims") if isinstance(packet.get("claims"), list) else []
    claim_ids: set[str] = set()
    for claim in claims:
        if not isinstance(claim, dict):
            errors.append("claim_must_be_object")
            continue
        errors.extend(missing_fields(claim, ("claim_id", "text", "status"), "claim"))
        identifier = str(claim.get("claim_id") or "")
        if identifier in claim_ids:
            errors.append("duplicate_claim_id")
        claim_ids.add(identifier)
        if claim.get("status") == "verified" and not claim.get("source_urls"):
            errors.append("verified_claim_missing_source")
        if claim.get("status") == "verified" and claim.get("source_quality") != "primary":
            errors.append("verified_claim_not_primary_source")
        if claim.get("status") not in {"verified", "qualified", "opinion", "unresolved", "rejected"}:
            errors.append("invalid_claim_status")

    beats = packet.get("beats") if isinstance(packet.get("beats"), list) else []
    beat_ids: set[str] = set()
    for beat in beats:
        if not isinstance(beat, dict):
            errors.append("beat_must_be_object")
            continue
        errors.extend(
            missing_fields(
                beat,
                (
                    "beat_id",
                    "viewer_question",
                    "claim",
                    "evidence_keys",
                    "example_or_demo",
                    "payoff",
                    "visual_opportunity",
                ),
                "beat",
            )
        )
        identifier = str(beat.get("beat_id") or "")
        if identifier in beat_ids:
            errors.append("duplicate_beat_id")
        beat_ids.add(identifier)
        if any(key not in claim_ids for key in beat.get("evidence_keys", [])):
            errors.append("beat_references_unknown_claim")

    ending = packet.get("ending")
    if isinstance(ending, dict):
        errors.extend(missing_fields(ending, ("core_reframe", "practical_next_step"), "ending"))
    elif ending is not None:
        errors.append("ending_must_be_object")
    return errors


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--packet", required=True, type=Path)
    result.add_argument("--category-profiles", required=True, type=Path)
    result.add_argument("--editorial-export", type=Path,
                        help="optional Editorial Intelligence export; without it the idea, insight and script-decision "
                             "checks are reported as not_linked notes")
    result.add_argument("--voice-guide", type=Path,
                        help="VOICE.md whose evidence IDs voice_evidence_ids may cite (default: core_voice.voice_guide)")
    result.add_argument("--stage", choices=("draft", "approval"), default="draft")
    return result


def main() -> int:
    arguments = parser().parse_args()
    try:
        packet = load_json(arguments.packet)
        profiles = load_json(arguments.category_profiles)
        editorial = load_json(arguments.editorial_export) if arguments.editorial_export else None
        if not all(isinstance(item, dict) for item in (packet, profiles, editorial if editorial is not None else {})):
            raise ValueError("all inputs must be JSON objects")
        guide = resolve_voice_guide(profiles, arguments.voice_guide)
        voice_ids = voice_guide_ids(guide)
        if editorial is None and not voice_ids:
            raise ValueError(f"no evidence IDs (| E1 | ...) found in voice guide {guide}")
        errors = validate(packet, profiles, editorial, arguments.stage, voice_ids)
        notes = not_linked(packet) if editorial is None else []
        result = {"passed": not errors, "errors": errors, "notes": notes, "voice_guide_ids": sorted(voice_ids)}
        print(json.dumps(result, sort_keys=True))
        return 0 if not errors else 1
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"passed": False, "errors": [str(exc)]}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
