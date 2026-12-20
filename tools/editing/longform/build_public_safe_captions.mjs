#!/usr/bin/env node

import {readFileSync, writeFileSync} from "node:fs";
import {join, resolve} from "node:path";

const [projectArg, outputArg] = process.argv.slice(2);
if (!projectArg || !outputArg) {
  console.error("usage: build_public_safe_captions.mjs <project-dir> <output.srt>");
  process.exit(2);
}

const project = resolve(projectArg);
const build = JSON.parse(readFileSync(join(project, "edit/segment-build.json"), "utf8"));
const report = JSON.parse(readFileSync(join(project, "edit/verification/segment-build-report.json"), "utf8"));
const transcript = JSON.parse(readFileSync(join(project, "edit/transcripts/source/camera-claude-101-live-workshop-source-06f5514a.json"), "utf8"));
const pickups = JSON.parse(readFileSync(join(project, "audio/pickups/claude-101-pickups.json"), "utf8"));
const pickupById = new Map(pickups.pickups.map((item) => [item.id.toLowerCase(), item]));
const actualById = new Map(report.segments.map((item) => [item.id, item.actual_duration_s]));

const clean = (value) => value
  .replace(/\s+([,.;:!?])/g, "$1")
  .replace(/\s+/g, " ")
  .trim();

const timestamp = (seconds) => {
  const milliseconds = Math.max(0, Math.round(seconds * 1000));
  const hours = Math.floor(milliseconds / 3_600_000);
  const minutes = Math.floor((milliseconds % 3_600_000) / 60_000);
  const secs = Math.floor((milliseconds % 60_000) / 1000);
  const ms = milliseconds % 1000;
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")},${String(ms).padStart(3, "0")}`;
};

const cues = [];
let cursor = 0;
for (const segment of build.segments) {
  const duration = Number(actualById.get(segment.id));
  if (segment.kind === "source-audio") {
    const selected = transcript.words.filter((word) => word.end_s >= segment.in_s && word.start_s <= segment.out_s);
    let group = [];
    const flush = () => {
      if (!group.length) return;
      cues.push({
        start: cursor + Math.max(0, group[0].start_s - segment.in_s),
        end: cursor + Math.min(duration, Math.max(group.at(-1).end_s - segment.in_s + 0.2, group[0].start_s - segment.in_s + 1.0)),
        text: clean(group.map((word) => word.text).join("")),
      });
      group = [];
    };
    for (const word of selected) {
      group.push(word);
      const elapsed = group.at(-1).end_s - group[0].start_s;
      if (group.length >= 10 || elapsed >= 4.2 || /[.!?]$/.test(word.text.trim())) flush();
    }
    flush();
  } else if (segment.kind === "pickup") {
    const pickupId = segment.id.slice(0, 3);
    const pickup = pickupById.get(pickupId);
    const words = pickup.text.split(/\s+/).filter(Boolean);
    const groups = [];
    for (let index = 0; index < words.length; index += 10) groups.push(words.slice(index, index + 10));
    let consumed = 0;
    for (const group of groups) {
      const start = cursor + duration * (consumed / words.length);
      consumed += group.length;
      const end = cursor + duration * (consumed / words.length);
      cues.push({start, end, text: clean(group.join(" "))});
    }
  }
  cursor += duration;
}

const srt = cues.map((cue, index) => `${index + 1}\n${timestamp(cue.start)} --> ${timestamp(cue.end)}\n${cue.text}\n`).join("\n");
writeFileSync(resolve(outputArg), srt, "utf8");
console.log(JSON.stringify({passed: true, cues: cues.length, duration_s: cursor, output: resolve(outputArg)}));
