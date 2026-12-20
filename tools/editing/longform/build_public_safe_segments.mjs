#!/usr/bin/env node

import {mkdirSync, readFileSync, writeFileSync} from "node:fs";
import {dirname, join, resolve} from "node:path";
import {spawnSync} from "node:child_process";

const [specArg] = process.argv.slice(2);
if (!specArg) {
  console.error("usage: build_public_safe_segments.mjs <segment-build.json>");
  process.exit(2);
}

const specPath = resolve(specArg);
const spec = JSON.parse(readFileSync(specPath, "utf8"));
const project = resolve(dirname(specPath), "..");
const outputDir = resolve(project, spec.output_dir);
const reportPath = resolve(project, spec.report_path);
const width = Number(spec.output?.width ?? 1920);
const height = Number(spec.output?.height ?? 1080);
const fps = Number(spec.output?.fps ?? 30);
mkdirSync(outputDir, {recursive: true});
mkdirSync(dirname(reportPath), {recursive: true});

const run = (command, args, label) => {
  const completed = spawnSync(command, args, {encoding: "utf8"});
  if (completed.status !== 0) {
    throw new Error(`${label} failed: ${(completed.stderr || completed.stdout).slice(-2000)}`);
  }
  return completed.stdout.trim();
};

const durationOf = (path) => Number(run("ffprobe", [
  "-v", "error",
  "-show_entries", "format=duration",
  "-of", "default=nw=1:nk=1",
  path,
], `probe ${path}`));

const videoArgs = [
  "-vf", `scale=${width}:${height}:force_original_aspect_ratio=decrease,pad=${width}:${height}:(ow-iw)/2:(oh-ih)/2:color=black,fps=${fps},setsar=1`,
  "-c:v", "libx264",
  "-preset", "veryfast",
  "-crf", "20",
  "-pix_fmt", "yuv420p",
  "-c:a", "aac",
  "-b:a", "160k",
  "-ar", "48000",
  "-ac", "2",
  "-movflags", "+faststart",
];

const outputs = [];
for (const [index, segment] of spec.segments.entries()) {
  const outputPath = join(outputDir, `${String(index + 1).padStart(2, "0")}-${segment.id}.mp4`);
  let args = ["-hide_banner", "-loglevel", "error", "-y"];
  let requestedDuration;

  if (segment.kind === "source-audio") {
    const cardPath = resolve(project, spec.cards_dir, `${segment.card}.png`);
    const sourcePath = resolve(project, spec.source_path);
    requestedDuration = Number(segment.out_s) - Number(segment.in_s);
    args.push(
      "-loop", "1", "-framerate", String(fps), "-i", cardPath,
      "-ss", String(segment.in_s), "-t", String(requestedDuration), "-i", sourcePath,
      "-map", "0:v:0", "-map", "1:a:0", "-t", String(requestedDuration),
      "-af", "silenceremove=stop_periods=-1:stop_duration=1.2:stop_threshold=-45dB:stop_silence=0.35",
      "-shortest",
      ...videoArgs,
      outputPath,
    );
  } else if (segment.kind === "pickup") {
    const cardPath = resolve(project, spec.cards_dir, `${segment.card}.png`);
    const audioPath = resolve(project, segment.audio_path);
    requestedDuration = durationOf(audioPath);
    args.push(
      "-loop", "1", "-framerate", String(fps), "-i", cardPath,
      "-i", audioPath,
      "-map", "0:v:0", "-map", "1:a:0", "-t", String(requestedDuration),
      ...videoArgs,
      outputPath,
    );
  } else if (segment.kind === "shared-transition") {
    const sourcePath = resolve(segment.path);
    requestedDuration = Number(segment.duration_s ?? durationOf(sourcePath));
    args.push(
      "-i", sourcePath,
      "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
      "-map", "0:v:0", "-map", "1:a:0", "-t", String(requestedDuration),
      ...videoArgs,
      outputPath,
    );
  } else {
    throw new Error(`unsupported segment kind: ${segment.kind}`);
  }

  run("ffmpeg", args, `render ${segment.id}`);
  const actualDuration = durationOf(outputPath);
  outputs.push({
    index: index + 1,
    id: segment.id,
    kind: segment.kind,
    path: outputPath.slice(project.length + 1),
    card: segment.card ?? null,
    requested_duration_s: requestedDuration,
    actual_duration_s: actualDuration,
    source_in_s: segment.in_s ?? null,
    source_out_s: segment.out_s ?? null,
    library_asset_id: segment.library_asset_id ?? null,
    library_version: segment.library_version ?? null,
  });
  console.log(`${String(index + 1).padStart(2, "0")}/${spec.segments.length} ${segment.id} ${actualDuration.toFixed(3)}s`);
}

const report = {
  schema_version: 1,
  project: spec.project,
  public_safe_video_policy: "No original source-video pixels are present. Approved source audio is paired with generated or recreated cards.",
  output: {width, height, fps},
  total_duration_s: outputs.reduce((total, item) => total + item.actual_duration_s, 0),
  segments: outputs,
};
writeFileSync(reportPath, `${JSON.stringify(report, null, 2)}\n`, "utf8");
console.log(JSON.stringify({passed: true, report: reportPath, total_duration_s: report.total_duration_s}));
