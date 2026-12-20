#!/usr/bin/env node

import {readFileSync, writeFileSync} from "node:fs";
import {dirname, resolve} from "node:path";
import {spawnSync} from "node:child_process";

const [planArg, sourceTranscriptArg, intermediatesArg, transcriptArg, srtArg, segmentLimitArg] = process.argv.slice(2);
if (!planArg || !sourceTranscriptArg || !intermediatesArg || !transcriptArg || !srtArg) {
  console.error("usage: build_transcript_from_edit_plan.mjs <edit-plan.json> <source-transcript.json> <intermediates-dir|-> <output.json> <output.srt> [segment-limit]");
  process.exit(2);
}

const plan = JSON.parse(readFileSync(resolve(planArg), "utf8"));
const sourceTranscript = JSON.parse(readFileSync(resolve(sourceTranscriptArg), "utf8"));
const intermediates = intermediatesArg === "-" ? null : resolve(intermediatesArg);
const segmentLimit = segmentLimitArg ? Number(segmentLimitArg) : null;

const durationOf = (path) => {
  const result = spawnSync("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path], {encoding: "utf8"});
  if (result.status !== 0) throw new Error(result.stderr || `ffprobe failed for ${path}`);
  return Number(result.stdout.trim());
};

const mappedWords = [];
let cursor = 0;
const selectedSegments = segmentLimit ? plan.segments.slice(0, segmentLimit) : plan.segments;
for (const [index, segment] of selectedSegments.entries()) {
  const actualDuration = intermediates
    ? durationOf(resolve(intermediates, `segment-${String(index).padStart(4, "0")}.mp4`))
    : Number(segment.source_out_s) - Number(segment.source_in_s);
  const selected = sourceTranscript.words.filter((word) => {
    const midpoint = (Number(word.start_s) + Number(word.end_s)) / 2;
    return midpoint >= Number(segment.source_in_s) && midpoint <= Number(segment.source_out_s);
  });
  for (const word of selected) {
    mappedWords.push({
      id: `w${String(mappedWords.length + 1).padStart(6, "0")}`,
      text: word.text,
      start_s: Number((cursor + Math.max(0, Number(word.start_s) - Number(segment.source_in_s))).toFixed(3)),
      end_s: Number((cursor + Math.min(actualDuration, Math.max(0, Number(word.end_s) - Number(segment.source_in_s)))).toFixed(3)),
      speaker: word.speaker ?? null,
      confidence: word.confidence ?? null,
      source_word_id: word.id,
      source_segment_id: segment.segment_id,
    });
  }
  cursor += actualDuration;
}

const clean = (value) => value.replace(/\s+([,.;:!?])/g, "$1").replace(/\s+/g, " ").trim();
const text = clean(mappedWords.map((word) => word.text).join(""));
const transcript = {
  schema_version: 1,
  source_id: "render-derived-expected",
  source_sha256: null,
  provider: "derived-from-hash-matched-source-transcript",
  model: sourceTranscript.model,
  language: sourceTranscript.language,
  granularity: sourceTranscript.granularity,
  text,
  words: mappedWords,
};

const timestamp = (seconds) => {
  const milliseconds = Math.max(0, Math.round(seconds * 1000));
  const hours = Math.floor(milliseconds / 3_600_000);
  const minutes = Math.floor((milliseconds % 3_600_000) / 60_000);
  const secs = Math.floor((milliseconds % 60_000) / 1000);
  const ms = milliseconds % 1000;
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")},${String(ms).padStart(3, "0")}`;
};

const cues = [];
let group = [];
const flush = () => {
  if (!group.length) return;
  cues.push({
    start: group[0].start_s,
    end: Math.max(group.at(-1).end_s + 0.15, group[0].start_s + 0.9),
    text: clean(group.map((word) => word.text).join("")),
  });
  group = [];
};
for (const word of mappedWords) {
  if (/^[,.;:!?]+$/.test(word.text.trim())) {
    if (group.length) {
      group.push(word);
      flush();
    } else if (cues.length) {
      cues.at(-1).text = `${cues.at(-1).text}${word.text.trim()}`;
      cues.at(-1).end = Math.min(cursor, Math.max(cues.at(-1).end, word.end_s + 0.15));
    }
    continue;
  }
  if (group.length && word.start_s - group.at(-1).end_s > 0.8) flush();
  group.push(word);
  const duration = group.at(-1).end_s - group[0].start_s;
  if (group.length >= 10 || duration >= 4.2 || /[.!?]$/.test(word.text.trim())) flush();
}
flush();

writeFileSync(resolve(transcriptArg), `${JSON.stringify(transcript, null, 2)}\n`, "utf8");
writeFileSync(resolve(srtArg), cues.map((cue, index) => `${index + 1}\n${timestamp(cue.start)} --> ${timestamp(cue.end)}\n${cue.text}\n`).join("\n"), "utf8");
console.log(JSON.stringify({passed: true, duration_s: cursor, words: mappedWords.length, cues: cues.length, transcript: resolve(transcriptArg), srt: resolve(srtArg)}));
