#!/usr/bin/env python3
"""Validate a 9:16 short visual plan (stdlib only).

Checks that beats are contiguous and cover the runtime, computes face and
non-face seconds, applies the lane rule (demo >= 70% non-face; story is face
majority; 40-60% non-face is the failing "mid" zone unless the plan carries a
lane_override_note), finds the longest hold without a visual change, checks
every asset has a known owner skill, and flags on-screen text that has no
caption-safe placement. Reads the plan's visual_style (sketchnote, editorial, or collage on trial since 2026-10-22,
Sid 2026-10-13): editorial non-face beats carry a scene_job, a page of the
other style needs a beat style_exception_note, and generated_image or
generated_video assets need a line in generation_budget.

Visual ideas (Sid, 2026-11-14, after Short 1 put nine graphic beats on one
board): every graphic or screen beat carries a visual_idea whose
picture_sentence says what the viewer sees happen. Hard fails: a missing
visual_idea or picture_sentence, a repeated picture_sentence, one graphic
asset carrying more than 2 beats or 20 s unless every one of those beats has
its own picture_sentence, and unfinished assets (planned, stand-in,
placeholder) while the plan claims cut_ready. --for-cut also fails on any
asset that is not ready. Warnings: a device that is only a label or a card,
a hero beat with fewer than 3 candidates, and more than 5 s of graphic
runtime with no new idea (a new beat or a visual_idea.state_changes_s point;
camera moves do not count).

Usage:
  check_visual_plan.py PLAN.json [--script SHORT_SCRIPT.json] [--max-static 4]
                       [--for-cut] [--write-computed] [--json-only]
  check_visual_plan.py --self-test

Exit 0 when there are no errors (warnings allowed), 1 otherwise.
Layout geometry mirrors references/vertical-layouts.md; change both together.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from tools.shared.paths import plugin_root

TOL = 0.05
FRAME = (1080, 1920)
SAFE_BOX = (96, 220, 984, 1580)  # DESIGN.md portrait critical-content box
RIGHT_RAIL_CAUTION = (930, 900, 1080, 1580)  # needs verification per platform
# Confirmed by the voice-clone Short pilot (VID-2026-10-voice-clone-test v4, 2026-10-12):
PAGE_ART_BOX = (96, 220, 984, 1360)  # full graphic page art, centred above the caption band
PAGE_CAPTION_BAND = (150, 1380, 930, 1580)  # captions on full pages, bottom edge at y 1580
SPLIT_SEAM_CAPTIONS = (150, 880, 930, 1040)  # seam captions on 50/50 splits, top edge at y 880
CAPTION_MODES = {"band", "seam", "none"}

# layout id -> (face weight, default text box or None, mixed flag). Split counts half face, matching write-short-script's visual_intent "split".
LAYOUTS = {
    "full-face": (1.0, (150, 1180, 930, 1440), False),
    "full-screen": (0.0, None, False),
    "split-graphic-face": (0.5, SPLIT_SEAM_CAPTIONS, True),
    "face-pip-screen": (0.0, (150, 1000, 930, 1160), True),
    "full-graphic-page": (0.0, PAGE_ART_BOX, False),
    "broll-full-bleed": (0.0, None, False),
    "text-punch-card": (0.0, (150, 700, 930, 1220), False),
}

OWNERS = {"make-avatar-video", "gather-broll", "produce-video-assets", "design-explainer-motion", "compose-editorial-short",
          "make-motion-graphics"}
KIND_OWNERS = {
    "avatar": {"make-avatar-video"},
    "screen_recording": {"gather-broll"},
    "official_footage": {"gather-broll"},
    "screenshot": {"gather-broll"},
    "logo": {"gather-broll"},
    "sketchnote_page": {"design-explainer-motion", "produce-video-assets"},
    "motion": {"make-motion-graphics", "design-explainer-motion", "produce-video-assets"},
    "text_card": {"make-motion-graphics", "produce-video-assets", "design-explainer-motion"},
    "editorial_scene": {"compose-editorial-short"},
    "generated_image": {"produce-video-assets"},
    "generated_video": {"produce-video-assets"},
}
sys.path.insert(0, str(plugin_root()))
from tools.motion import styles  # noqa: E402

# The style words come from the style packs (lib/styles.py): a Short may use any live style with a 9:16 pack.
VISUAL_STYLES = styles.allowed("9:16")
SCENE_JOBS = {"source", "show", "compare", "change", "structure", "presenter"}
EVIDENCE_JOBS = {"source", "compare", "change"}  # generated material never carries these
# asset kind -> the style it belongs to; using it in the other style needs a beat style_exception_note
STYLE_KINDS = {"sketchnote_page": "sketchnote", "editorial_scene": "editorial"}
GENERATED_KINDS = {"generated_image", "generated_video"}
ASSET_STATUSES = {"planned", "stand-in", "placeholder", "briefed", "in_progress", "ready", "approved", "rejected"}
UNFINISHED_STATUSES = {"planned", "stand-in", "placeholder"}
CUT_READY_STATUSES = {"ready", "approved"}  # approved is ready plus Sid's sign-off
# Beats that must carry a visual_idea: graphic or screen layouts, and B-roll whose asset is made, not filmed.
IDEA_LAYOUTS = {"full-screen", "split-graphic-face", "face-pip-screen", "full-graphic-page", "text-punch-card"}
MADE_KINDS = {"motion", "sketchnote_page", "editorial_scene", "text_card", "generated_image", "generated_video"}
STAGE_KINDS = {"motion", "sketchnote_page", "editorial_scene"}  # assets that can become a shared stage
STAGE_MAX_BEATS, STAGE_MAX_S = 2, 20.0
STAGE_SHARE_WARN_PCT = 25.0  # a hub (series map, board) on screen longer than this needs a new idea per reuse
IDEA_GAP_S = 5.0
WEAK_DEVICES = {"label", "card", "labels", "cards", "text label", "text card"}
HERO_MIN_CANDIDATES = 3
DEMO_MIN_PCT = 70.0
MID_LOW, MID_HIGH = 40.0, 60.0


def _text(v):
    return v.strip() if isinstance(v, str) else ""


def _num(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _inside(box, outer):
    return box[0] >= outer[0] and box[1] >= outer[1] and box[2] <= outer[2] and box[3] <= outer[3]


def _overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _sentence_key(v):
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s+", " ", _text(v).lower())).strip()


def needs_idea(layout, asset) -> bool:
    if layout in IDEA_LAYOUTS:
        return True
    return layout == "broll-full-bleed" and isinstance(asset, dict) and asset.get("kind") in MADE_KINDS


VISUAL_IDEA_CUTOFF = "2026-11-13"
VISUAL_IDEA_CODES = {"visual_idea_missing", "picture_sentence_empty", "picture_sentence_repeated", "shared_stage_overuse"}


FRESH_KEYS = ("structure", "opening_image", "hero_images", "signature_move", "camera_path", "ending")


def _check_fresh(plan: dict, err, warn) -> None:
    """DIRECTOR.md §5: the six fresh choices, written before any example is opened, and how many match the closest
    earlier video in the same style. Fewer than 4 of 6 different (3 of 6 inside a series) is `same_as_previous`."""
    fresh = plan.get("fresh_choices")
    if not isinstance(fresh, dict):
        warn("fresh_choices_missing", "no fresh_choices block: write the six fresh choices (DIRECTOR.md §5) before "
             "opening any example, then compare them with the closest earlier video in this style")
        return
    empty = [k for k in FRESH_KEYS if not _text(fresh.get(k))]
    if empty:
        warn("fresh_choice_empty", f"fresh_choices has no {', '.join(empty)}")
    if not _text(fresh.get("closest_earlier")):
        warn("fresh_comparison_missing", "fresh_choices.closest_earlier is not set: name the closest earlier video in "
             "this style (or 'none' for the first one)")
        return
    if str(fresh.get("closest_earlier")).strip().lower() == "none":
        return
    same = fresh.get("same_as_closest")
    if not isinstance(same, list):
        warn("fresh_comparison_missing", "fresh_choices.same_as_closest is not set: list which of the six choices "
             f"match {fresh.get('closest_earlier')} (an empty list when none do)")
        return
    bad = [k for k in same if not isinstance(k, str) or k not in FRESH_KEYS]
    if bad:
        err("fresh_choice_unknown", f"same_as_closest names {bad}; use {list(FRESH_KEYS)}")
    need = 3 if fresh.get("series") else 4
    same = {k for k in same if isinstance(k, str)}
    differ = len(FRESH_KEYS) - len(same & set(FRESH_KEYS))
    if differ < need:
        err("same_as_previous", f"only {differ} of 6 fresh choices differ from {fresh.get('closest_earlier')} "
            f"(need {need}{' inside a series' if fresh.get('series') else ''}); the same: {sorted(same)}. "
            "Re-choose them before building (DIRECTOR.md §5)")


def check_plan(plan: dict, script: dict | None = None, max_static: float | None = None, for_cut: bool = False) -> dict:
    errors: list[dict] = []
    warnings: list[dict] = []

    def err(code, msg, **ctx):
        errors.append({"code": code, "message": msg, **ctx})

    def warn(code, msg, **ctx):
        warnings.append({"code": code, "message": msg, **ctx})

    lane = plan.get("lane")
    if lane not in ("demo", "story"):
        err("lane_invalid", f"lane must be 'demo' or 'story', got {lane!r}")
    override = (plan.get("lane_override_note") or "").strip()
    style = plan.get("visual_style")
    s_style = script.get("visual_style") if isinstance(script, dict) else None
    if style in (None, ""):
        if isinstance(s_style, str) and s_style in VISUAL_STYLES:
            warn("visual_style_missing", f"visual_style is not set; using the script packet's {s_style}. Set it in the plan")
            style = s_style
        else:
            warn("visual_style_missing", f"visual_style is not set; treating the plan as sketchnote. Set one of {sorted(VISUAL_STYLES)}")
            style = "sketchnote"
    elif not isinstance(style, str) or style not in VISUAL_STYLES:
        alias = styles.resolve(style) if isinstance(style, str) else None
        hint = f"; {style!r} is the {alias} style, write {alias}" if alias in VISUAL_STYLES else ""
        err("visual_style_invalid", f"visual_style must be one of {sorted(VISUAL_STYLES)}, got {style!r}{hint}")
    limit = max_static if max_static is not None else _num(plan.get("max_static_s"), 4.0) or 4.0
    runtime = _num(plan.get("runtime_s"))
    if plan.get("timing_source") != "narration":
        warn("timing_estimated", "beat times come from script estimates; recompute after narrate-and-integrate timings exist")

    # Assets
    assets = {}
    for i, a in enumerate(plan.get("assets") or []):
        aid = a.get("asset_id")
        if not aid:
            err("asset_id_missing", f"assets[{i}] has no asset_id")
            continue
        if aid in assets:
            err("asset_id_duplicate", f"asset {aid} is listed twice", asset_id=aid)
        assets[aid] = a
        kind, owner = a.get("kind"), a.get("owner_skill")
        if kind not in KIND_OWNERS:
            err("asset_kind_invalid", f"asset {aid} has unknown kind {kind!r}", asset_id=aid)
        if not owner:
            err("asset_owner_missing", f"asset {aid} has no owner_skill", asset_id=aid)
        elif owner not in OWNERS:
            err("asset_owner_unknown", f"asset {aid} owner {owner!r} is not a known owner skill", asset_id=aid)
        elif kind in KIND_OWNERS and owner not in KIND_OWNERS[kind]:
            warn("asset_owner_unusual", f"asset {aid} kind {kind} usually belongs to {sorted(KIND_OWNERS[kind])}, not {owner}", asset_id=aid)
        if a.get("status") not in ASSET_STATUSES:
            warn("asset_status_unknown", f"asset {aid} status {a.get('status')!r} is not one of {sorted(ASSET_STATUSES)}", asset_id=aid)
        if not (a.get("brief") or "").strip():
            warn("asset_brief_empty", f"asset {aid} has no brief", asset_id=aid)
        st = a.get("status")
        if for_cut and st not in CUT_READY_STATUSES:
            err("asset_not_ready_for_cut", f"asset {aid} is {st!r}; --for-cut needs every asset ready", asset_id=aid)
        elif plan.get("cut_ready") and st in UNFINISHED_STATUSES:
            err("cut_ready_with_unfinished_asset", f"plan claims cut_ready but asset {aid} is still {st!r}", asset_id=aid)

    # Beats: timing, layout, assets, text
    beats = plan.get("beats") or []
    if not beats:
        err("beats_missing", "plan has no beats")
    timed = []
    for i, b in enumerate(beats):
        bid = b.get("beat_id") or f"beats[{i}]"
        s, e = _num(b.get("start_s")), _num(b.get("end_s"))
        if s is None or e is None:
            err("beat_time_missing", f"{bid} needs numeric start_s and end_s", beat_id=bid)
            continue
        if e <= s:
            err("beat_time_inverted", f"{bid} ends at or before it starts ({s}-{e})", beat_id=bid)
            continue
        timed.append((s, e, b, bid))
    timed.sort(key=lambda t: t[0])

    if timed:
        if abs(timed[0][0]) > TOL:
            err("beats_not_from_zero", f"first beat starts at {timed[0][0]}s, not 0", beat_id=timed[0][3])
        for prev, cur in zip(timed, timed[1:]):
            gap = cur[0] - prev[1]
            if gap > TOL:
                err("beat_gap", f"gap of {gap:.2f}s between {prev[3]} and {cur[3]}", beat_id=cur[3])
            elif gap < -TOL:
                err("beat_overlap", f"{prev[3]} overlaps {cur[3]} by {-gap:.2f}s", beat_id=cur[3])
        last_end = timed[-1][1]
        if runtime is None:
            warn("runtime_missing", f"runtime_s missing; using last beat end {last_end}s")
            runtime = last_end
        elif abs(last_end - runtime) > TOL:
            err("runtime_mismatch", f"beats end at {last_end}s but runtime_s is {runtime}s")

    face_s = non_face_s = mixed_s = 0.0
    idea_beats: list = []
    sentences: dict = {}
    stage_use: dict = {}
    for s, e, b, bid in timed:
        dur = e - s
        layout = b.get("layout")
        if layout not in LAYOUTS:
            err("layout_invalid", f"{bid} layout {layout!r} is not in the vertical layout vocabulary", beat_id=bid)
            continue
        weight, default_box, mixed = LAYOUTS[layout]
        face_s += dur * weight
        non_face_s += dur * (1 - weight)
        if mixed:
            mixed_s += dur

        aid = b.get("asset_id")
        asset = assets.get(aid) if aid else None
        if not aid:
            err("beat_asset_missing", f"{bid} has no asset_id", beat_id=bid)
        elif asset is None:
            err("beat_asset_unknown", f"{bid} uses asset {aid} which is not in assets[]", beat_id=bid)
        else:
            owner = b.get("source_owner")
            if not owner:
                err("beat_owner_missing", f"{bid} has no source_owner", beat_id=bid)
            elif owner != asset.get("owner_skill"):
                warn("beat_owner_mismatch", f"{bid} source_owner {owner} differs from asset {aid} owner {asset.get('owner_skill')}", beat_id=bid)
            if layout == "full-face" and asset.get("kind") != "avatar":
                warn("face_layout_non_avatar", f"{bid} is full-face but asset {aid} is {asset.get('kind')}", beat_id=bid)
            kind_style = STYLE_KINDS.get(asset.get("kind"))
            if kind_style and style in VISUAL_STYLES and kind_style != style and not _text(b.get("style_exception_note")):
                err("style_exception_missing", f"{bid} uses a {kind_style} asset ({aid}) in a {style} plan; add style_exception_note or change the asset", beat_id=bid)

        job = b.get("scene_job")
        if job not in (None, "") and (not isinstance(job, str) or job not in SCENE_JOBS):
            err("scene_job_invalid", f"{bid} scene_job must be one of {sorted(SCENE_JOBS)}, got {job!r}", beat_id=bid)
        elif style == "editorial" and layout != "full-face" and job in (None, ""):
            err("scene_job_missing", f"{bid} is an editorial non-face beat without a scene_job", beat_id=bid)
        if asset is not None and asset.get("kind") in GENERATED_KINDS and job in EVIDENCE_JOBS:
            err("generated_as_evidence", f"{bid} puts generated asset {aid} on a {job} beat; generations are for ideas and mood, never evidence", beat_id=bid)

        if needs_idea(layout, asset):
            idea = b.get("visual_idea")
            idea_beats.append((s, e, b, bid))
            if not isinstance(idea, dict):
                err("visual_idea_missing", f"{bid} is a {layout} beat with no visual_idea; write what the viewer sees happen", beat_id=bid)
            elif not _text(idea.get("picture_sentence")):
                err("picture_sentence_empty", f"{bid} visual_idea has no picture_sentence (what the viewer sees happen, with a verb)", beat_id=bid)
            else:
                key = _sentence_key(idea.get("picture_sentence"))
                if key in sentences:
                    err("picture_sentence_repeated", f"{bid} repeats the picture_sentence of {sentences[key]}; each beat needs its own picture", beat_id=bid)
                else:
                    sentences[key] = bid
                missing = [f for f in ("verb", "device", "sound_off_read") if not _text(idea.get(f))]
                if missing:
                    warn("visual_idea_incomplete", f"{bid} visual_idea lacks {', '.join(missing)}", beat_id=bid)
                if _text(idea.get("device")).lower() in WEAK_DEVICES:
                    warn("device_label_or_card", f"{bid} device is {idea.get('device')!r}; labels are a last resort, find a device that acts out {_text(idea.get('verb')) or 'the verb'}", beat_id=bid)
                cands = [c for c in (idea.get("candidates") or []) if _text(c if isinstance(c, str) else (c or {}).get("picture_sentence"))]
                if (idea.get("hero") or b.get("hero")) and len(cands) < HERO_MIN_CANDIDATES:
                    warn("hero_candidates_short", f"{bid} is a hero beat with {len(cands)} candidates; consider at least {HERO_MIN_CANDIDATES}", beat_id=bid)
            if asset is not None and asset.get("kind") in STAGE_KINDS:
                stage_use.setdefault(aid, []).append((s, e, b, bid))

        text = (b.get("on_screen_text") or "").strip()
        captions = b.get("captions") or ("seam" if layout == "split-graphic-face" else "band")
        if captions not in CAPTION_MODES:
            err("captions_invalid", f"{bid} captions must be one of {sorted(CAPTION_MODES)}, got {captions!r}", beat_id=bid)
        elif captions == "seam" and layout != "split-graphic-face":
            warn("captions_seam_without_split", f"{bid} puts captions on the seam but is not a split", beat_id=bid)
        if layout == "full-graphic-page" and text and captions != "none":
            warn("page_labels_with_captions", f"{bid} page carries its own labels; set captions to none (pilot 2026-10-12)", beat_id=bid)
        tb = b.get("text_box")
        if captions == "band" and isinstance(tb, (list, tuple)) and len(tb) == 4 and all(_num(v) is not None for v in tb) \
                and _overlaps(tuple(float(v) for v in tb), PAGE_CAPTION_BAND):
            warn("text_in_caption_band", f"{bid} text box {list(tb)} overlaps the caption band {list(PAGE_CAPTION_BAND)} while captions are on", beat_id=bid)
        if text:
            box = b.get("text_box")
            explicit = box is not None
            if box is None:
                box = default_box
            if box is None:
                err("text_no_safe_placement", f"{bid} has on-screen text but layout {layout} has no default text box; set text_box inside the safe box with backing", beat_id=bid)
            elif not (isinstance(box, (list, tuple)) and len(box) == 4 and all(_num(v) is not None for v in box)):
                err("text_box_invalid", f"{bid} text_box must be [x0, y0, x1, y1]", beat_id=bid)
            else:
                box = tuple(float(v) for v in box)
                if not _inside(box, SAFE_BOX):
                    err("text_outside_safe_zone", f"{bid} text box {list(box)} leaves the safe box {list(SAFE_BOX)}", beat_id=bid)
                elif explicit and _overlaps(box, RIGHT_RAIL_CAUTION):
                    warn("text_near_right_rail", f"{bid} text box touches the right-rail caution zone {list(RIGHT_RAIL_CAUTION)} (unverified band)", beat_id=bid)

    # Longest hold without a visual change
    max_hold, hold_at = 0.0, None
    if timed:
        changes = []
        prev_key = None
        for s, e, b, bid in timed:
            key = (b.get("layout"), b.get("asset_id"))
            if key != prev_key:
                changes.append((s, bid))
            prev_key = key
            for t in b.get("visual_changes_s") or []:
                tv = _num(t)
                if tv is None or tv <= s + TOL or tv >= e - TOL:
                    warn("visual_change_outside_beat", f"{bid} visual change {t} is not inside {s}-{e}", beat_id=bid)
                    continue
                changes.append((tv, bid))
        changes.sort()
        end = timed[-1][1]
        points = changes + [(end, None)]
        for (t0, b0), (t1, _) in zip(points, points[1:]):
            if t1 - t0 > max_hold:
                max_hold, hold_at = t1 - t0, (t0, b0)
        if max_hold > limit + TOL:
            err("static_hold", f"no visual change for {max_hold:.2f}s from {hold_at[0]}s ({hold_at[1]}); limit is {limit}s", beat_id=hold_at[1])

    # Shared stages: one graphic asset may not carry the Short
    stage_share_max = 0.0
    for aid, uses in stage_use.items():
        secs = sum(e - s for s, e, _, _ in uses)
        if runtime and len(uses) > 1:
            stage_share_max = max(stage_share_max, 100.0 * secs / runtime)
        keys = [_sentence_key((b.get("visual_idea") or {}).get("picture_sentence")) if isinstance(b.get("visual_idea"), dict) else "" for _, _, b, _ in uses]
        distinct = all(keys) and len(set(keys)) == len(keys)
        if len(uses) > STAGE_MAX_BEATS or secs > STAGE_MAX_S + TOL:
            if not distinct:
                ids = [bid for _, _, _, bid in uses]
                err("shared_stage_overuse", f"asset {aid} is the stage for {len(uses)} beats / {secs:.1f}s ({', '.join(ids)}); "
                    f"the limit is {STAGE_MAX_BEATS} beats or {STAGE_MAX_S:.0f}s unless every beat has its own picture_sentence. "
                    "A series map or board may open, close and return as a hub, not host every beat", asset_id=aid)
                continue
        if distinct and len(uses) > 1 and runtime and 100.0 * secs / runtime > STAGE_SHARE_WARN_PCT:
            warn("hub_share_high", f"asset {aid} is on screen {100.0 * secs / runtime:.0f}% of the runtime (hub limit {STAGE_SHARE_WARN_PCT:.0f}%); "
                 "each reuse has its own idea, so this is allowed, but check it still reads as excursions from home base", asset_id=aid)

    # New ideas, not camera nudges, every few seconds of graphic runtime
    idea_gap_max, idea_gap_at = 0.0, None
    run_points, run_end = [], None
    def _flush():
        nonlocal idea_gap_max, idea_gap_at
        pts = sorted(run_points) + ([(run_end, None)] if run_end is not None else [])
        for (t0, b0), (t1, _) in zip(pts, pts[1:]):
            if t1 - t0 > idea_gap_max:
                idea_gap_max, idea_gap_at = t1 - t0, (t0, b0)
    for s, e, b, bid in idea_beats:
        if run_end is None or abs(s - run_end) > TOL:
            _flush()
            run_points = []
        run_points.append((s, bid))
        idea = b.get("visual_idea") if isinstance(b.get("visual_idea"), dict) else {}
        for t in idea.get("state_changes_s") or []:
            tv = _num(t)
            if tv is not None and s + TOL < tv < e - TOL:
                run_points.append((tv, bid))
        run_end = e
    _flush()
    if idea_gap_max > IDEA_GAP_S + TOL:
        warn("idea_gap", f"{idea_gap_max:.1f}s of graphic runtime from {idea_gap_at[0]}s ({idea_gap_at[1]}) with no new visual idea; "
             f"aim for a new device or scene state every 3-{IDEA_GAP_S:.0f}s (list them in visual_idea.state_changes_s)", beat_id=idea_gap_at[1])

    # Hook and close default to Sid's face
    loop = bool(plan.get("loop") or (script or {}).get("loop") or (script or {}).get("loop_experiment"))
    if timed:
        first, last = timed[0][2], timed[-1][2]
        if first.get("layout") != "full-face" and not (plan.get("hook_on_screen_reason") or "").strip():
            warn("hook_not_face", "hook is not full-face; add hook_on_screen_reason when the hook is a live result better shown on screen")
        if loop:
            # a loop Short (the loop-shorts experiment, Sid 2026-10-22): the last frame plays straight into the first,
            # so the close matches the hook's layout, asset and framing (the s01 try ended on a page and an end card)
            diff = [k for k in ("layout", "asset_id", *LOOP_FRAMING) if (first.get(k) or None) != (last.get(k) or None)]
            if diff:
                err("loop_frame_mismatch", f"a loop Short's last beat ({last.get('beat_id')}) must match its first "
                    f"({first.get('beat_id')}) so the replay is seamless; they differ in {', '.join(diff)}",
                    beat_id=last.get("beat_id"))
            if re.search(ASK_ON_SCREEN, str(last.get("on_screen_text") or ""), re.I):
                warn("loop_cta_last_beat", f"{last.get('beat_id')} shows the ask on the last beat; on a loop it goes "
                     "before the final line so the join stays clean", beat_id=last.get("beat_id"))
        elif last.get("layout") != "full-face" and not (plan.get("close_on_screen_reason") or "").strip():
            warn("close_not_face", "close is not full-face; add close_on_screen_reason or end on Sid's face")

    # Generation budget: every generated asset is costed; Sid approves the total once
    gen_ids = [aid for aid, a in assets.items() if a.get("kind") in GENERATED_KINDS]
    if gen_ids and style == "sketchnote":
        warn("generated_in_sketchnote", f"sketchnote plan uses generated assets {gen_ids}; sketchnote heroes come from its kit, confirm with Sid")
    budget = plan.get("generation_budget") or {}
    if not isinstance(budget, dict):
        err("generation_budget_invalid", "generation_budget must be an object {items, total_usd, approved_by, approved_at}")
        budget = {}
    if gen_ids or budget.get("items"):
        items = [it for it in (budget.get("items") or []) if isinstance(it, dict)]
        costed = {it.get("asset_id") for it in items}
        seen = set()
        for it in items:
            iid = it.get("asset_id")
            if iid in seen:
                warn("generation_item_duplicate", f"generation_budget lists {iid} more than once; it is summed twice", asset_id=iid)
            seen.add(iid)
            if iid not in gen_ids:
                warn("generation_item_unknown", f"generation_budget item {iid} is not a generated asset in assets[]", asset_id=iid)
        for aid in gen_ids:
            if aid not in costed:
                err("generation_budget_missing", f"generated asset {aid} has no generation_budget item (model and est_usd)", asset_id=aid)
        approved = bool(_text(budget.get("approved_by")))
        for it in items:
            if _num(it.get("est_usd")) is None:
                (err if approved else warn)("generation_cost_missing", f"generation_budget item {it.get('asset_id')} has no numeric est_usd; Sid approves a cost, not a blank", asset_id=it.get("asset_id"))
        total = _num(budget.get("total_usd"))
        summed = sum(_num(it.get("est_usd"), 0.0) or 0.0 for it in items)
        if total is None or abs(total - summed) > 0.01:
            (err if approved else warn)("generation_total_mismatch", f"generation_budget.total_usd is {budget.get('total_usd')!r}; items sum to {summed:.2f}")
        if not approved:
            if (plan.get("approval") or {}).get("status") == "approved" and gen_ids:
                err("generation_budget_unapproved", "the plan is approved but its generation_budget is not; Sid approves the total with the plan")
            else:
                warn("generation_budget_unapproved", "generation_budget is not approved; no billed generation until Sid approves the total")

    # Unused assets
    used = {b.get("asset_id") for b in beats} | {a for b in beats for a in (b.get("supporting_asset_ids") or [])}
    for aid in assets:
        if aid not in used:
            warn("asset_unused", f"asset {aid} is not used by any beat", asset_id=aid)

    # Lane rule
    total = face_s + non_face_s
    coverage = round(100.0 * non_face_s / total, 1) if total > 0 else 0.0
    target = _num(plan.get("target_coverage_pct"))
    lane_ok = False
    in_mid = MID_LOW <= coverage <= MID_HIGH
    if in_mid:
        if override:
            lane_ok = True
            warn("lane_mid_overridden", f"{coverage}% non-face is in the 40-60% mid zone; accepted by override: {override}")
        else:
            err("lane_mid", f"{coverage}% non-face sits in the 40-60% mid zone (0 of 22 mid Shorts reached 2x); commit to a lane or add lane_override_note")
    elif lane == "demo":
        need = max(DEMO_MIN_PCT, target or 0)
        lane_ok = coverage >= need
        if not lane_ok:
            err("lane_demo_coverage", f"demo lane needs at least {need:.0f}% non-face; plan has {coverage}%")
    elif lane == "story":
        lane_ok = coverage < MID_LOW
        if not lane_ok:
            err("lane_story_face_minority", f"story lane needs face majority; plan is {coverage}% non-face")

    # Optional cross-check with the locked short script packet
    if script is not None:
        if script.get("status") != "locked":
            warn("script_not_locked", f"script packet status is {script.get('status')!r}; plan against a locked script")
        s_lane = script.get("lane")
        if s_lane and lane and s_lane != lane:
            warn("lane_differs_from_script", f"script lane is {s_lane}, plan lane is {lane}; confirm with Sid")
        if s_style and plan.get("visual_style") and s_style != plan.get("visual_style"):
            warn("style_differs_from_script", f"script suggested {s_style}, plan is {plan.get('visual_style')}; confirm with Sid")
        plan_ids = [str(b.get("beat_id", "")) for b in beats]
        for sb in script.get("beats") or []:
            sid = str(sb.get("id", ""))
            if sid and not any(p == sid or p.startswith(sid + ".") for p in plan_ids):
                err("script_beat_unplanned", f"script beat {sid} has no plan beat (use {sid} or {sid}.1, {sid}.2 ...)", beat_id=sid)

    computed = {
        "runtime_s": round(runtime or 0.0, 2),
        "face_s": round(face_s, 2),
        "non_face_s": round(non_face_s, 2),
        "mixed_s": round(mixed_s, 2),
        "coverage_pct": coverage,
        "lane_ok": lane_ok,
        "max_static_s": round(max_hold, 2),
        "idea_beats": len(idea_beats),
        "max_idea_gap_s": round(idea_gap_max, 2),
        "max_stage_share_pct": round(stage_share_max, 1),
    }
    stored = plan.get("computed") or {}
    for k, v in computed.items():
        sv = stored.get(k)
        if sv is None:
            continue
        if (isinstance(v, bool) and sv != v) or (not isinstance(v, bool) and abs((_num(sv, 0.0) or 0.0) - v) > 0.1):
            warn("computed_stale", f"stored computed.{k}={sv} but recomputed {v}; run with --write-computed")
            break

    # Plans approved before the visual-idea rule (2026-11-14; the series rebuild began 2026-11-13) and written
    # with no visual_idea anywhere are grandfathered: their visual-idea errors become warnings, so published and
    # in-flight Shorts keep validating. Any plan approved on or after the cutoff, or any plan that has started
    # using visual_idea, is checked in full.
    approved_at = str((plan.get("approval") or {}).get("approved_at") or "")
    uses_ideas = any(isinstance(b.get("visual_idea"), dict) for b in (plan.get("beats") or []))
    if approved_at and approved_at[:10] < VISUAL_IDEA_CUTOFF and not uses_ideas:
        kept = []
        for e in errors:
            if e["code"] in VISUAL_IDEA_CODES:
                warnings.append({**e, "code": e["code"] + "_legacy",
                                 "message": "(approved before the visual-idea rule) " + e["message"]})
            else:
                kept.append(e)
        errors = kept

    _check_fresh(plan, err, warn)

    return {
        "ok": not errors,
        "lane": lane,
        "visual_style": style,
        "computed": computed,
        "max_static_limit_s": limit,
        "errors": errors,
        "warnings": warnings,
    }


def summary(report: dict) -> str:
    c = report["computed"]
    lines = [
        f"{'PASS' if report['ok'] else 'FAIL'}  lane={report['lane']}  style={report.get('visual_style')}  runtime={c['runtime_s']}s",
        f"  face {c['face_s']}s | non-face {c['non_face_s']}s ({c['coverage_pct']}%, of which split/PIP {c['mixed_s']}s) | lane_ok={c['lane_ok']}",
        f"  longest hold {c['max_static_s']}s (limit {report['max_static_limit_s']}s) | longest gap between visual ideas {c.get('max_idea_gap_s', 0)}s"
        f" over {c.get('idea_beats', 0)} graphic beats | biggest shared stage {c.get('max_stage_share_pct', 0)}% of runtime",
    ]
    for e in report["errors"]:
        lines.append(f"  ERROR {e['code']}: {e['message']}")
    for w in report["warnings"]:
        lines.append(f"  warn  {w['code']}: {w['message']}")
    return "\n".join(lines)


LOOP_FRAMING = ("framing", "zoom", "face_zoom", "face_x", "crop", "background")
ASK_ON_SCREEN = r"\b(follow|comment|subscribe|full video|link)\b"

SELF_TESTS = {
    "pass_loop.json": {"ok": True, "has": [], "lacks": ["loop_frame_mismatch", "close_not_face"]},
    "fail_loop_frames.json": {"ok": False, "has": ["loop_frame_mismatch", "loop_cta_last_beat"], "lacks": ["close_not_face"]},
    "pass_demo.json": {"ok": True, "has": ["visual_style_missing"], "lacks": ["lane_demo_coverage", "static_hold", "hook_not_face"]},
    "pass_story.json": {"ok": True, "has": [], "lacks": ["lane_mid"]},
    "fail_mid.json": {"ok": False, "has": ["lane_mid"], "lacks": []},
    "pass_mid_override.json": {"ok": True, "has": ["lane_mid_overridden"], "lacks": ["lane_mid"]},
    "warn_pilot_layout.json": {
        "ok": True,
        "has": ["page_labels_with_captions", "text_in_caption_band"],
        "lacks": ["text_outside_safe_zone", "captions_invalid"],
    },
    "fail_structure.json": {
        "ok": False,
        "has": [
            "beat_gap", "static_hold", "asset_owner_missing", "text_no_safe_placement",
            "text_outside_safe_zone", "beat_asset_unknown", "runtime_mismatch", "lane_demo_coverage",
        ],
        "lacks": [],
    },
    "pass_editorial.json": {
        "ok": True,
        "has": [],
        "lacks": ["visual_style_missing", "scene_job_missing", "style_exception_missing", "generation_budget_missing",
                  "generation_budget_unapproved", "generation_total_mismatch", "asset_owner_unusual", "lane_demo_coverage"],
    },
    "fail_editorial_style.json": {"ok": False, "has": ["visual_style_invalid"], "lacks": []},
    "fail_editorial_scene_job.json": {"ok": False, "has": ["scene_job_invalid", "scene_job_missing"], "lacks": []},
    "fail_editorial_exception.json": {"ok": False, "has": ["style_exception_missing"], "lacks": []},
    "pass_editorial_exception.json": {"ok": True, "has": [], "lacks": ["style_exception_missing"]},
    "fail_generated_evidence.json": {"ok": False, "has": ["generated_as_evidence"], "lacks": []},
    "fail_editorial_budget.json": {
        "ok": False,
        "has": ["generation_budget_missing", "generation_budget_unapproved", "generation_total_mismatch"],
        "lacks": [],
    },
    "fail_sketchnote_exception.json": {"ok": False, "has": ["style_exception_missing"], "lacks": ["visual_style_missing"]},
    # Visual ideas (2026-11-14): Short 1 put nine graphic beats on one board
    "pass_visual_ideas.json": {
        "ok": True, "has": [],
        "lacks": ["visual_idea_missing", "shared_stage_overuse", "hub_share_high", "idea_gap", "hero_candidates_short",
                  "device_label_or_card", "cut_ready_with_unfinished_asset", "asset_not_ready_for_cut"],
    },
    "pass_visual_ideas.json#for-cut": {"ok": False, "has": ["asset_not_ready_for_cut"], "lacks": ["cut_ready_with_unfinished_asset"]},
    "fail_one_board.json": {
        "ok": False,
        "has": ["shared_stage_overuse", "visual_idea_missing", "picture_sentence_empty", "picture_sentence_repeated",
                "device_label_or_card", "idea_gap"],
        "lacks": [],
    },
    "fail_cut_ready.json": {"ok": False, "has": ["cut_ready_with_unfinished_asset"], "lacks": ["shared_stage_overuse"]},
    "warn_visual_ideas.json": {
        "ok": True, "has": ["device_label_or_card", "hero_candidates_short", "idea_gap"],
        "lacks": ["visual_idea_missing", "shared_stage_overuse"],
    },
}


def self_test() -> int:
    fixtures = (plugin_root() / "skills/plan-short-visuals") / "assets" / "fixtures"
    failures = 0
    script = json.loads((fixtures / "short-script.sample.json").read_text())
    for name, expect in SELF_TESTS.items():
        fname, _, variant = name.partition("#")
        plan = json.loads((fixtures / fname).read_text())
        rep = check_plan(plan, script if fname == "pass_demo.json" else None, for_cut=variant == "for-cut")
        codes = {x["code"] for x in rep["errors"] + rep["warnings"]}
        problems = []
        if rep["ok"] != expect["ok"]:
            problems.append(f"ok={rep['ok']} expected {expect['ok']}")
        problems += [f"missing {c}" for c in expect["has"] if c not in codes]
        problems += [f"unexpected {c}" for c in expect["lacks"] if c in codes]
        status = "ok  " if not problems else "FAIL"
        failures += bool(problems)
        print(f"{status} {name}: coverage {rep['computed']['coverage_pct']}%, hold {rep['computed']['max_static_s']}s, codes {sorted(codes)}")
        for p in problems:
            print(f"     {p}")
    # Fresh choices (DIRECTOR.md §5).
    six = {k: "x" for k in FRESH_KEYS}
    for label, fresh, code, ok_expected in (
            ("fresh: missing block warns", None, "fresh_choices_missing", True),
            ("fresh: 2 of 6 the same passes", {**six, "closest_earlier": "VID-a", "same_as_closest": ["ending", "camera_path"]}, None, True),
            ("fresh: 3 of 6 the same is same_as_previous", {**six, "closest_earlier": "VID-a", "same_as_closest": ["ending", "camera_path", "structure"]}, "same_as_previous", False),
            ("fresh: 3 of 6 the same passes inside a series", {**six, "series": True, "closest_earlier": "VID-a", "same_as_closest": ["ending", "camera_path", "structure"]}, None, True),
            ("fresh: no comparison warns", {**six, "closest_earlier": "VID-a"}, "fresh_comparison_missing", True)):
        e, w = [], []
        _check_fresh({} if fresh is None else {"fresh_choices": fresh}, lambda c, m, **k: e.append(c), lambda c, m, **k: w.append(c))
        good = (code is None and not e) or (code in e + w)
        good = good and (not e) == ok_expected
        failures += not good
        print(f"{'ok  ' if good else 'FAIL'} {label}: {e + w}")
    # Template must parse and fail only for being empty, not crash.
    tmpl = json.loads((fixtures.parent / "short-visual-plan.template.json").read_text())
    check_plan(tmpl)
    print("ok   template parses")
    print(f"self-test: {len(SELF_TESTS) - failures}/{len(SELF_TESTS)} fixtures as expected")
    return 1 if failures else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan", nargs="?", help="short-visual-plan.json")
    ap.add_argument("--script", help="locked short script packet JSON to cross-check beat ids and lane")
    ap.add_argument("--max-static", type=float, help="max seconds without a visual change (default: plan max_static_s or 4)")
    ap.add_argument("--for-cut", action="store_true", help="the cut is about to be built: fail on any asset that is not ready")
    ap.add_argument("--write-computed", action="store_true", help="write the computed block back into the plan")
    ap.add_argument("--json-only", action="store_true", help="print only the JSON report")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        return self_test()
    if not args.plan:
        ap.error("plan path required (or --self-test)")
    path = Path(args.plan)
    plan = json.loads(path.read_text())
    script = json.loads(Path(args.script).read_text()) if args.script else None
    rep = check_plan(plan, script, args.max_static, for_cut=args.for_cut)
    if args.write_computed:
        plan["computed"] = rep["computed"]
        path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
        rep["warnings"] = [w for w in rep["warnings"] if w["code"] != "computed_stale"]
    if not args.json_only:
        print(summary(rep))
        print()
    print(json.dumps(rep, indent=2))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
