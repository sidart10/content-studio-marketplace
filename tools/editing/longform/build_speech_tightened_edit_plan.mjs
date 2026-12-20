#!/usr/bin/env node

import {mkdirSync, readFileSync, writeFileSync} from "node:fs";
import {dirname, resolve} from "node:path";

const [specArg, basePlanArg, transcriptArg, silenceLogArg, outputArg, reportArg] = process.argv.slice(2);
if (!specArg || !basePlanArg || !transcriptArg || !silenceLogArg || !outputArg || !reportArg) {
  console.error("usage: build_speech_tightened_edit_plan.mjs <cut-spec.json> <base-plan.json> <source-transcript.json> <silence-log> <output-plan.json> <report.json>");
  process.exit(2);
}

const spec = JSON.parse(readFileSync(resolve(specArg), "utf8"));
const basePlan = JSON.parse(readFileSync(resolve(basePlanArg), "utf8"));
const transcript = JSON.parse(readFileSync(resolve(transcriptArg), "utf8"));
const silenceText = readFileSync(resolve(silenceLogArg), "utf8");

// Conservative talking-head defaults. Silence tightening is deterministic;
// speech deletion is not. Exact fillers and repeats therefore require an
// explicit, source-verified removal or an intentional opt-in for exact repeats.
const defaultPolicy = {
  silence_threshold_db: -35,
  minimum_silence_s: 0.85,
  retained_silence_s: 0.36,
  auto_remove_transcript_fillers: false,
  auto_remove_exact_repeats: false,
  repeat_edge_padding_s: 0.04,
  merge_removal_gap_s: 0.08,
  minimum_removal_s: 0.08,
  minimum_keep_segment_s: 0.24,
  audio_join_fade_s: 0.005,
};
const policy = {...defaultPolicy, ...(spec.speech_policy ?? {})};
if (policy.auto_remove_transcript_fillers) {
  throw new Error("auto_remove_transcript_fillers is unsafe and unsupported; add source-verified speech_removals instead");
}
for (const key of ["minimum_silence_s", "retained_silence_s", "repeat_edge_padding_s", "merge_removal_gap_s", "minimum_removal_s", "minimum_keep_segment_s", "audio_join_fade_s"]) {
  if (!Number.isFinite(Number(policy[key])) || Number(policy[key]) < 0) throw new Error(`invalid speech_policy.${key}`);
  policy[key] = Number(policy[key]);
}
if (policy.retained_silence_s >= policy.minimum_silence_s) {
  throw new Error("speech_policy.retained_silence_s must be smaller than minimum_silence_s");
}

const sourceId = basePlan.segments[0]?.source_id;
if (!sourceId || basePlan.segments.some((segment) => segment.source_id !== sourceId)) {
  throw new Error("speech tightening currently requires one source_id across all base segments");
}

const starts = [...silenceText.matchAll(/silence_start:\s*([0-9.]+)/g)].map((match) => Number(match[1]));
const ends = [...silenceText.matchAll(/silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)/g)]
  .map((match) => ({end: Number(match[1]), duration: Number(match[2])}));
if (starts.length !== ends.length) throw new Error(`unpaired silence records: ${starts.length} starts, ${ends.length} ends`);
const silences = starts.map((start, index) => ({start, ...ends[index]}));

const normalized = (value) => String(value ?? "").trim().toLowerCase().replace(/[^a-z0-9']+/g, "");
const lexicalWords = transcript.words
  .map((word) => ({...word, key: normalized(word.text)}))
  .filter((word) => word.key);

const candidateRemoval = (start, end, reason, detail) => ({
  start: Number(start),
  end: Number(end),
  reasons: [reason],
  details: [detail],
});

const speechSensitiveReasons = new Set(["filler", "false_start", "immediate_repeat", "repeated_phrase"]);
const verifiedEvidence = (manual) => {
  const evidence = manual.evidence ?? {};
  return ["source_verified", "approved"].includes(evidence.status)
    && typeof evidence.method === "string" && evidence.method.trim().length > 0;
};

const mergeRemovals = (items, range) => {
  const bounded = items
    .map((item) => ({...item, start: Math.max(range.in_s, item.start), end: Math.min(range.out_s, item.end)}))
    .filter((item) => item.end - item.start >= policy.minimum_removal_s)
    .sort((a, b) => a.start - b.start || a.end - b.end);
  const merged = [];
  for (const item of bounded) {
    const previous = merged.at(-1);
    if (previous && item.start <= previous.end + policy.merge_removal_gap_s) {
      previous.end = Math.max(previous.end, item.end);
      previous.reasons = [...new Set([...previous.reasons, ...item.reasons])];
      previous.details.push(...item.details);
    } else {
      merged.push({...item});
    }
  }
  return merged;
};

const allRemovals = [];
const segments = [];
for (const range of spec.ranges) {
  if (!range.id || !Number.isFinite(Number(range.in_s)) || !Number.isFinite(Number(range.out_s)) || Number(range.out_s) <= Number(range.in_s)) {
    throw new Error(`invalid selected range: ${JSON.stringify(range)}`);
  }
  const words = lexicalWords.filter((word) => {
    const midpoint = (Number(word.start_s) + Number(word.end_s)) / 2;
    return midpoint >= Number(range.in_s) && midpoint <= Number(range.out_s);
  });
  const removals = [];

  for (const manual of spec.speech_removals ?? []) {
    if (Number(manual.end_s) <= Number(range.in_s) || Number(manual.start_s) >= Number(range.out_s)) continue;
    const reason = manual.reason ?? "manual_speech_cleanup";
    if (speechSensitiveReasons.has(reason) && !verifiedEvidence(manual)) {
      throw new Error(`speech removal ${manual.id ?? "<missing-id>"} (${reason}) requires source-verified evidence`);
    }
    removals.push(candidateRemoval(
      Number(manual.start_s),
      Number(manual.end_s),
      reason,
      {id: manual.id, note: manual.note ?? null, evidence: manual.evidence ?? null},
    ));
  }

  for (const silence of silences) {
    const overlapStart = Math.max(Number(range.in_s), silence.start);
    const overlapEnd = Math.min(Number(range.out_s), silence.end);
    const overlapDuration = overlapEnd - overlapStart;
    if (overlapDuration < policy.minimum_silence_s) continue;
    const keepHalf = policy.retained_silence_s / 2;
    removals.push(candidateRemoval(
      overlapStart + keepHalf,
      overlapEnd - keepHalf,
      "pause",
      {detected_start_s: silence.start, detected_end_s: silence.end, detected_duration_s: silence.duration},
    ));
  }

  const repeatIntervals = [];
  for (let index = 0; policy.auto_remove_exact_repeats && index < words.length; index += 1) {
    let match = null;
    for (let size = 6; size >= 2; size -= 1) {
      if (index + size * 2 > words.length) continue;
      const first = words.slice(index, index + size).map((word) => word.key);
      const second = words.slice(index + size, index + size * 2).map((word) => word.key);
      if (first.join(" ") !== second.join(" ")) continue;
      const span = Number(words[index + size * 2 - 1].end_s) - Number(words[index].start_s);
      if (span > 12) continue;
      match = {size, phrase: first.join(" ")};
      break;
    }
    if (!match) continue;
    const firstWord = words[index];
    const secondStart = words[index + match.size];
    const previous = words[index - 1];
    const start = previous
      ? Math.max(Number(firstWord.start_s) - 0.02, Number(previous.end_s) + policy.repeat_edge_padding_s)
      : Number(firstWord.start_s) - 0.02;
    const end = Number(secondStart.start_s) - policy.repeat_edge_padding_s;
    const overlapsPrior = repeatIntervals.some((item) => start < item.end && end > item.start);
    if (!overlapsPrior && end - start >= policy.minimum_removal_s) {
      repeatIntervals.push({start, end});
      removals.push(candidateRemoval(start, end, "immediate_repeat", {
        phrase: match.phrase,
        first_start_s: firstWord.start_s,
        kept_repeat_start_s: secondStart.start_s,
      }));
    }
    index += match.size - 1;
  }

  const merged = mergeRemovals(removals, range);
  let cursor = Number(range.in_s);
  let part = 1;
  for (const removal of merged) {
    if (removal.start - cursor >= policy.minimum_keep_segment_s) {
      segments.push({
        segment_id: `${range.id}-tight-${String(part).padStart(2, "0")}`,
        source_id: sourceId,
        source_in_s: Number(cursor.toFixed(6)),
        source_out_s: Number(removal.start.toFixed(6)),
        transition: "cut",
      });
      part += 1;
    }
    cursor = Math.max(cursor, removal.end);
    allRemovals.push({range_id: range.id, ...removal, removed_duration_s: removal.end - removal.start});
  }
  if (Number(range.out_s) - cursor >= policy.minimum_keep_segment_s) {
    segments.push({
      segment_id: `${range.id}-tight-${String(part).padStart(2, "0")}`,
      source_id: sourceId,
      source_in_s: Number(cursor.toFixed(6)),
      source_out_s: Number(Number(range.out_s).toFixed(6)),
      transition: "cut",
    });
  }
}

const expectedDuration = segments.reduce((total, segment) => total + Number(segment.source_out_s) - Number(segment.source_in_s), 0);
if (!segments.length || expectedDuration <= 0) throw new Error("speech cleanup removed every selected range");
const output = {
  ...basePlan.output,
  review_path: spec.output?.review_path ?? basePlan.output.review_path,
  expected_duration_s: Number(expectedDuration.toFixed(6)),
  duration_tolerance_s: Number(spec.output?.duration_tolerance_s ?? basePlan.output.duration_tolerance_s ?? 0.25),
};
const plan = {
  ...basePlan,
  output,
  segments,
  layers: [],
  captions: null,
  speech_tightening: policy,
};

const counts = {};
for (const removal of allRemovals) {
  for (const reason of removal.reasons) counts[reason] = (counts[reason] ?? 0) + 1;
}
const report = {
  schema_version: 1,
  project: plan.project,
  source_id: sourceId,
  policy,
  source_selected_duration_s: spec.ranges.reduce((total, range) => total + Number(range.out_s) - Number(range.in_s), 0),
  expected_render_duration_s: output.expected_duration_s,
  segment_count: segments.length,
  removal_count: allRemovals.length,
  removed_duration_s: Number(allRemovals.reduce((total, removal) => total + removal.removed_duration_s, 0).toFixed(6)),
  removal_reason_counts: counts,
  removals: allRemovals,
};

mkdirSync(dirname(resolve(outputArg)), {recursive: true});
mkdirSync(dirname(resolve(reportArg)), {recursive: true});
writeFileSync(resolve(outputArg), `${JSON.stringify(plan, null, 2)}\n`, "utf8");
writeFileSync(resolve(reportArg), `${JSON.stringify(report, null, 2)}\n`, "utf8");
console.log(JSON.stringify({
  passed: true,
  segments: segments.length,
  expected_duration_s: output.expected_duration_s,
  removed_duration_s: report.removed_duration_s,
  removal_reason_counts: counts,
}));
