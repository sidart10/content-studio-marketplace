#!/usr/bin/env node

import {readFileSync, writeFileSync} from "node:fs";
import {resolve} from "node:path";

const [providerArg, outputArg] = process.argv.slice(2);
if (!providerArg || !outputArg) {
  console.error("usage: normalize_whisper_cpp_json.mjs <whisper-full.json> <output.json>");
  process.exit(2);
}

const provider = JSON.parse(readFileSync(resolve(providerArg), "utf8"));
const words = [];
for (const segment of provider.transcription ?? []) {
  for (const token of segment.tokens ?? []) {
    const value = String(token.text ?? "");
    if (!value || /^\[_.*\]$/.test(value)) continue;
    words.push({
      id: `w${String(words.length + 1).padStart(6, "0")}`,
      text: value,
      start_s: Number((Number(token.offsets?.from ?? 0) / 1000).toFixed(3)),
      end_s: Number((Number(token.offsets?.to ?? token.offsets?.from ?? 0) / 1000).toFixed(3)),
      speaker: null,
      confidence: token.p ?? null,
    });
  }
}
const text = words.map((word) => word.text).join("").replace(/\s+([,.;:!?])/g, "$1").replace(/\s+/g, " ").trim();
const normalized = {
  schema_version: 1,
  source_id: "rendered-master",
  source_sha256: null,
  provider: "local-whisper-cpp",
  model: provider.model?.type ?? "whisper-cpp",
  language: provider.result?.language ?? "en",
  granularity: "whisper_token_piece",
  text,
  words,
};
writeFileSync(resolve(outputArg), `${JSON.stringify(normalized, null, 2)}\n`, "utf8");
console.log(JSON.stringify({passed: true, words: words.length, output: resolve(outputArg)}));
