#!/usr/bin/env node

import {readFileSync, writeFileSync} from "node:fs";
import {dirname, resolve} from "node:path";

const [specArg, outputArg, reportArg] = process.argv.slice(2);
if (!specArg || !outputArg || !reportArg) {
  console.error("usage: build_direct_source_edit_plan.mjs <cut-spec.json> <edit-plan.json> <report.json>");
  process.exit(2);
}

const specPath = resolve(specArg);
const project = resolve(dirname(specPath), "..");
const spec = JSON.parse(readFileSync(specPath, "utf8"));
const inventory = JSON.parse(readFileSync(resolve(project, spec.inventory_path), "utf8"));
const source = inventory.sources.find((item) => item.path === spec.source_path);
if (!source) throw new Error(`source not found in inventory: ${spec.source_path}`);

const silenceText = readFileSync(resolve(project, spec.silence_log_path), "utf8");
const starts = [...silenceText.matchAll(/silence_start:\s*([0-9.]+)/g)].map((match) => Number(match[1]));
const ends = [...silenceText.matchAll(/silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)/g)]
  .map((match) => ({end: Number(match[1]), duration: Number(match[2])}));
if (starts.length !== ends.length) throw new Error(`unpaired silence records: ${starts.length} starts, ${ends.length} ends`);

const policy = spec.silence_policy;
const silences = starts.map((start, index) => ({start, ...ends[index]}))
  .filter((item) => item.duration >= Number(policy.minimum_detected_duration_s));

const segments = [];
const removedSilences = [];
for (const range of spec.ranges) {
  let cursor = Number(range.in_s);
  let part = 1;
  const overlapping = silences.filter((silence) => silence.end > range.in_s && silence.start < range.out_s);
  for (const silence of overlapping) {
    const removeStart = Math.max(Number(range.in_s), silence.start + Number(policy.preserve_before_s));
    const removeEnd = Math.min(Number(range.out_s), silence.end - Number(policy.preserve_after_s));
    if (removeEnd <= removeStart) continue;
    if (removeStart - cursor >= Number(policy.minimum_segment_duration_s)) {
      segments.push({
        segment_id: `${range.id}-${String(part).padStart(2, "0")}`,
        source_id: source.source_id,
        source_in_s: Number(cursor.toFixed(6)),
        source_out_s: Number(removeStart.toFixed(6)),
        transition: "cut",
      });
      part += 1;
    }
    cursor = Math.max(cursor, removeEnd);
    removedSilences.push({range_id: range.id, source_start_s: removeStart, source_end_s: removeEnd, removed_duration_s: removeEnd - removeStart});
  }
  if (Number(range.out_s) - cursor >= Number(policy.minimum_segment_duration_s)) {
    segments.push({
      segment_id: `${range.id}-${String(part).padStart(2, "0")}`,
      source_id: source.source_id,
      source_in_s: Number(cursor.toFixed(6)),
      source_out_s: Number(Number(range.out_s).toFixed(6)),
      transition: "cut",
    });
  }
}

const expectedDuration = segments.reduce((total, item) => total + item.source_out_s - item.source_in_s, 0);
const plan = {
  schema_version: 2,
  project: spec.project,
  inventory_path: spec.inventory_path,
  reference_profile_path: null,
  output: {
    ...spec.output,
    expected_duration_s: Number(expectedDuration.toFixed(6)),
  },
  segments,
  layers: [],
  captions: null,
};

const report = {
  schema_version: 1,
  project: spec.project,
  source_id: source.source_id,
  source_path: source.path,
  original_source_duration_s: source.metadata.duration_s,
  selected_base_duration_s: spec.ranges.reduce((total, item) => total + item.out_s - item.in_s, 0),
  removed_silence_duration_s: removedSilences.reduce((total, item) => total + item.removed_duration_s, 0),
  expected_render_duration_s: Number(expectedDuration.toFixed(6)),
  segment_count: segments.length,
  ranges: spec.ranges,
  removed_silences: removedSilences,
};

writeFileSync(resolve(outputArg), `${JSON.stringify(plan, null, 2)}\n`, "utf8");
writeFileSync(resolve(reportArg), `${JSON.stringify(report, null, 2)}\n`, "utf8");
console.log(JSON.stringify({passed: true, segments: segments.length, expected_duration_s: plan.output.expected_duration_s, removed_silence_s: report.removed_silence_duration_s}));
