#!/usr/bin/env python3
"""Move speech-tightened cut points off word endings, using broadband plus >2.5 kHz energy.

Broadband silence detection ends cuts inside soft fricatives ("messages", "harnesses").
For every real cut, this moves the out-point later (cap 0.35 s) and the in-point earlier
(cap 0.30 s) to the first 60 ms run where broadband is below +9 dB and the 2.5 kHz
high-pass band is below +20 dB over their 10th-percentile floors, then pads 60 ms
(out) or 50 ms (in) only when the point moved. A boundary never reaches into another
kept range from the same audio source. Cuts with no quiet run inside the cap, and cuts
whose last 40 ms still carry high-band speech, are listed for manual review; they are
usually retake joins. Writes a new plan and a report; never overwrites either.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import math
import sys
from pathlib import Path

import tools.editing.longform.speech_band_energy as band

METHOD = (
    "refine_speech_boundaries.py: extend outs and pull ins to the first 60 ms run with broadband < +9 dB and "
    ">2.5 kHz (4th-order Butterworth high-pass) < +20 dB over each band's 10th-percentile floor in 10 ms frames; "
    "cap 0.35 s out / 0.30 s in; pad 60 ms out / 50 ms in only when moved; never reach into another kept range "
    "from the same audio source"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="speech-tightened edit plan (edit/<name>.json)")
    parser.add_argument("output_plan", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--inventory", type=Path, help="defaults to the plan's inventory_path")
    return parser.parse_args()


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def frame(time_s: float) -> int:
    return int(round(time_s / band.FRAME_S))


def run_quiet(profile: band.BandProfile, first: int) -> bool:
    return all(profile.quiet(k) for k in range(first, first + frame(band.QUIET_RUN_S)))


def pre_cut_hot(profile: band.BandProfile, time_s: float) -> bool:
    peak, _ = profile.pre_cut_peak(time_s)
    return peak is not None and peak > band.JOIN_HIGH_BAND_LIMIT_DB


def find_out(profile: band.BandProfile, time_s: float) -> float | None:
    """First quiet run at or after the out-point; None when none starts inside the cap."""
    start = frame(time_s)
    for index in range(start, start + frame(band.OUT_CAP_S)):
        if run_quiet(profile, index):
            if index == start and not pre_cut_hot(profile, time_s):
                return time_s
            return round(index * band.FRAME_S + band.OUT_PAD_S, 3)
    return None


def find_in(profile: band.BandProfile, time_s: float) -> float | None:
    """Last quiet run ending at or before the in-point; None when none ends inside the cap."""
    start = frame(time_s)
    run = frame(band.QUIET_RUN_S)
    for index in range(start, start - frame(band.IN_CAP_S), -1):
        if run_quiet(profile, index - run):
            return time_s if index == start else round(index * band.FRAME_S - band.IN_PAD_S, 3)
    return None


def audio_span(segment: dict) -> tuple[str, float, float]:
    """Return (audio source id, audio in, audio out) for the sound a segment plays."""
    source_in = float(segment["source_in_s"])
    duration = float(segment["source_out_s"]) - source_in
    if segment.get("audio_source_id"):
        audio_in = float(segment["audio_source_in_s"])
        return segment["audio_source_id"], audio_in, audio_in + duration
    return segment["source_id"], source_in, source_in + duration


def main() -> int:
    args = parse_args()
    plan_path = args.plan.expanduser().resolve()
    output_path = args.output_plan.expanduser().resolve()
    report_path = args.report.expanduser().resolve()
    for path in (output_path, report_path):
        if path.exists():
            raise ValueError(f"refusing to overwrite {path}; write a new plan version")
    plan = load(plan_path)
    project = plan_path.parent.parent
    inventory_path = (args.inventory or project / plan.get("inventory_path", "edit/source-inventory.json")).resolve()
    sources = {source.get("source_id"): source for source in load(inventory_path).get("sources", [])}

    segments = [dict(segment) for segment in plan.get("segments", [])]
    if not segments:
        raise ValueError("plan has no segments")
    spans = [audio_span(segment) for segment in segments]
    profiles: dict[str, band.BandProfile] = {}

    def profile_for(source_id: str) -> band.BandProfile:
        if source_id not in profiles:
            source = sources.get(source_id)
            if not source or not source.get("path"):
                raise ValueError(f"audio source {source_id} does not resolve in the inventory")
            profiles[source_id] = band.cached_band_profile(project / source["path"])
        return profiles[source_id]

    def contiguous(left: int, right: int) -> bool:
        return spans[left][0] == spans[right][0] and abs(spans[left][2] - spans[right][1]) < band.CONTIGUOUS_TOLERANCE_S

    def locked(segment: dict, side: str) -> bool:
        return side in (segment.get("boundary_lock") or []) or (side == "out" and isinstance(segment.get("retake_join"), dict))

    manual_review: list[dict] = []
    proposals: list[dict] = []
    for index, segment in enumerate(segments):
        source_id, old_in, old_out = spans[index]
        profile = profile_for(source_id)
        others = [span for position, span in enumerate(spans) if position != index and span[0] == source_id]
        proposal = {"in": old_in, "out": old_out, "clamped": set()}

        if not (index + 1 < len(segments) and contiguous(index, index + 1)) and not locked(segment, "out"):
            found = find_out(profile, old_out)
            if found is None:
                manual_review.append({"segment_id": segment["segment_id"], "boundary": "out", "time_s": old_out, "reason": "no_quiet_run"})
            else:
                limit = min([span[1] for span in others if span[1] >= old_out - 1e-6], default=math.inf)
                limit = min(limit, profile.duration_s)
                if found > limit - band.NEIGHBOUR_GUARD_S:
                    found = min(found, (old_out + limit) / 2)
                    proposal["clamped"].add("out")
                proposal["out"] = max(old_out, round(found, 3))

        if not (index > 0 and contiguous(index - 1, index)) and not locked(segment, "in"):
            found = find_in(profile, old_in)
            if found is None:
                manual_review.append({"segment_id": segment["segment_id"], "boundary": "in", "time_s": old_in, "reason": "no_quiet_run"})
            else:
                limit = max([span[2] for span in others if span[2] <= old_in + 1e-6], default=0.0)
                if found < limit + band.NEIGHBOUR_GUARD_S:
                    found = max(found, (old_in + limit) / 2)
                    proposal["clamped"].add("in")
                proposal["in"] = min(old_in, max(0.0, round(found, 3)))
        proposals.append(proposal)

    # An out moving later and another range's in moving earlier can still meet in the
    # gap between them; split that gap at its midpoint so kept audio never repeats.
    for left, right in ((a, b) for a in range(len(spans)) for b in range(len(spans)) if a != b):
        if spans[left][0] != spans[right][0] or spans[left][2] > spans[right][1] + 1e-6:
            continue
        if proposals[left]["out"] > proposals[right]["in"]:
            middle = round((spans[left][2] + spans[right][1]) / 2, 3)
            proposals[left]["out"] = max(spans[left][2], min(proposals[left]["out"], middle))
            proposals[right]["in"] = min(spans[right][1], max(proposals[right]["in"], middle))
            proposals[left]["clamped"].add("out")
            proposals[right]["clamped"].add("in")

    changes: list[dict] = []
    refined_spans: list[tuple[float, float]] = []
    for index, segment in enumerate(segments):
        _, old_in, old_out = spans[index]
        new_in, new_out = proposals[index]["in"], proposals[index]["out"]
        clamped = sorted(proposals[index]["clamped"])
        shift_in = new_in - old_in
        shift_out = new_out - old_out
        if shift_in or shift_out:
            old_range = [segment["source_in_s"], segment["source_out_s"]]
            segment["source_in_s"] = round(float(segment["source_in_s"]) + shift_in, 6)
            segment["source_out_s"] = round(float(segment["source_out_s"]) + shift_out, 6)
            if segment.get("audio_source_id"):
                segment["audio_source_in_s"] = round(float(segment["audio_source_in_s"]) + shift_in, 6)
            changes.append({
                "segment_id": segment["segment_id"],
                "old": old_range,
                "new": [segment["source_in_s"], segment["source_out_s"]],
                "moved_in_s": round(-shift_in, 3),
                "moved_out_s": round(shift_out, 3),
                "clamped_by_neighbour": clamped,
            })
        refined_spans.append((new_in, new_out))
        for side in clamped:
            manual_review.append({
                "segment_id": segment["segment_id"],
                "boundary": side,
                "time_s": new_out if side == "out" else new_in,
                "reason": "clamped_by_neighbour",
            })

    joins = []
    for index in range(len(segments) - 1):
        if contiguous(index, index + 1):
            continue
        source_id = spans[index][0]
        cut = refined_spans[index][1]
        high, broad = profile_for(source_id).pre_cut_peak(cut)
        hot = high is not None and high > band.JOIN_HIGH_BAND_LIMIT_DB
        joins.append({
            "from_segment": segments[index]["segment_id"],
            "to_segment": segments[index + 1]["segment_id"],
            "audio_source_id": source_id,
            "cut_s": cut,
            "pre_high_band_db": None if high is None else round(high, 2),
            "pre_broadband_db": None if broad is None else round(broad, 2),
            "hot": hot,
            "retake_join": bool(segments[index].get("retake_join")),
        })
        if hot and not segments[index].get("retake_join"):
            manual_review.append({"segment_id": segments[index]["segment_id"], "boundary": "out", "time_s": cut, "reason": "join_still_hot"})

    duration = sum(float(s["source_out_s"]) - float(s["source_in_s"]) for s in segments)
    refined = dict(plan)
    refined["segments"] = segments
    refined["output"] = {**plan.get("output", {}), "expected_duration_s": round(duration, 6)}
    policy = {
        "frame_s": band.FRAME_S,
        "high_band_hz": band.HIGH_BAND_HZ,
        "floor_percentile": band.FLOOR_PERCENTILE,
        "quiet_broadband_db": band.QUIET_BROADBAND_DB,
        "quiet_high_band_db": band.QUIET_HIGH_BAND_DB,
        "quiet_run_s": band.QUIET_RUN_S,
        "out_cap_s": band.OUT_CAP_S,
        "in_cap_s": band.IN_CAP_S,
        "out_pad_s": band.OUT_PAD_S,
        "in_pad_s": band.IN_PAD_S,
        "join_window_s": band.JOIN_WINDOW_S,
        "join_high_band_limit_db": band.JOIN_HIGH_BAND_LIMIT_DB,
    }
    refined["boundary_refinement"] = {"method": METHOD, "policy": policy, "source_plan": plan_path.name}
    report = {
        "schema_version": 1,
        "project": plan.get("project"),
        "source_plan": str(plan_path),
        "output_plan": str(output_path),
        "method": METHOD,
        "policy": policy,
        "segment_changes": changes,
        "manual_review": manual_review,
        "joins": joins,
        "hot_join_count": sum(1 for join in joins if join["hot"]),
        "expected_duration_s": refined["output"]["expected_duration_s"],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(refined, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "changed_segments": len(changes),
        "joins": len(joins),
        "hot_joins": report["hot_join_count"],
        "manual_review": len(manual_review),
        "expected_duration_s": report["expected_duration_s"],
        "report": str(report_path),
    }))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
