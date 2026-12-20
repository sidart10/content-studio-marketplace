#!/usr/bin/env node

import {existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync} from "node:fs";
import {dirname, join, resolve} from "node:path";
import {spawn} from "node:child_process";
import {tmpdir} from "node:os";
import {fileURLToPath, pathToFileURL} from "node:url";

const [specArg, outputArg, ...flags] = process.argv.slice(2);

if (!specArg || !outputArg) {
  console.error("usage: render_editorial_cards.mjs <spec.json> <output-dir> [--png]");
  process.exit(2);
}

const specPath = resolve(specArg);
const outputDir = resolve(outputArg);
const renderPng = flags.includes("--png");
const spec = JSON.parse(readFileSync(specPath, "utf8"));
const scriptDir = dirname(fileURLToPath(import.meta.url));
const designSystemPath = resolve(
  spec.design_system_path
    ?? join(scriptDir, "../../editing/legacy/remotion/public/active-design-system.json"),
);
const designSystem = JSON.parse(readFileSync(designSystemPath, "utf8"));
const palette = designSystem.tokens.color;
const displayFont = designSystem.tokens.typography.display;
const utilityFont = designSystem.tokens.typography.utility;
mkdirSync(outputDir, {recursive: true});
const chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const sleep = (milliseconds) => new Promise((resolveSleep) => setTimeout(resolveSleep, milliseconds));

const renderPngWithChrome = async (args, pngPath) => {
  const previousMtime = existsSync(pngPath) ? statSync(pngPath).mtimeMs : 0;
  const child = spawn(chrome, args, {stdio: ["ignore", "ignore", "pipe"]});
  let stderr = "";
  let exited = false;
  let exitCode = null;
  child.stderr.on("data", (chunk) => { stderr += chunk.toString(); });
  child.on("exit", (code) => {
    exited = true;
    exitCode = code;
  });

  const deadline = Date.now() + 20_000;
  while (Date.now() < deadline) {
    if (existsSync(pngPath)) {
      const output = statSync(pngPath);
      if (output.size > 0 && output.mtimeMs > previousMtime) {
        await sleep(250);
        child.kill("SIGTERM");
        await sleep(250);
        if (!exited) child.kill("SIGKILL");
        return;
      }
    }
    if (exited) {
      throw new Error(`Chrome exited before writing ${pngPath} (code ${exitCode}): ${stderr}`);
    }
    await sleep(100);
  }

  child.kill("SIGKILL");
  throw new Error(`Chrome timed out while rendering ${pngPath}: ${stderr}`);
};

const escapeXml = (value) => String(value ?? "")
  .replaceAll("&", "&amp;")
  .replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;")
  .replaceAll('"', "&quot;")
  .replaceAll("'", "&apos;");

const fileUrl = (value) => `file://${resolve(value).replaceAll(" ", "%20")}`;

const wrap = (value, limit) => {
  const words = String(value ?? "").trim().split(/\s+/).filter(Boolean);
  const lines = [];
  let line = "";
  for (const word of words) {
    const candidate = line ? `${line} ${word}` : word;
    if (candidate.length > limit && line) {
      lines.push(line);
      line = word;
    } else {
      line = candidate;
    }
  }
  if (line) lines.push(line);
  return lines;
};

const tspans = (lines, x, y, lineHeight, className) => lines
  .map((line, index) => `<tspan x="${x}" y="${y + index * lineHeight}" class="${className}">${escapeXml(line)}</tspan>`)
  .join("");

const renderNodes = (nodes, dark) => {
  if (!Array.isArray(nodes) || nodes.length === 0) return "";
  const count = Math.min(nodes.length, 4);
  const gap = 30;
  const totalWidth = 1600;
  const width = (totalWidth - gap * (count - 1)) / count;
  return nodes.slice(0, count).map((node, index) => {
    const x = 160 + index * (width + gap);
    const active = node.active === true;
    const fill = active ? palette.accent : dark ? palette.text_primary : palette.surface_raised;
    const stroke = active ? palette.accent : palette.line_subtle;
    const ink = active ? palette.surface_raised : dark ? palette.surface_raised : palette.text_primary;
    const connector = index < count - 1
      ? `<line x1="${x + width}" y1="670" x2="${x + width + gap}" y2="670" stroke="${palette.accent}" stroke-width="5"/><path d="M ${x + width + gap - 12} 662 L ${x + width + gap} 670 L ${x + width + gap - 12} 678 Z" fill="${palette.accent}"/>`
      : "";
    const titleLines = wrap(node.title, 17);
    const detailLines = wrap(node.detail, 29);
    return `${connector}<g><rect x="${x}" y="520" width="${width}" height="300" rx="4" fill="${fill}" stroke="${stroke}" stroke-width="2"/><text>${tspans(titleLines, x + 30, 590, 46, "node-title")}</text><text fill="${ink}">${tspans(detailLines, x + 30, 690, 34, "node-detail")}</text></g>`;
  }).join("");
};

const renderBullets = (bullets, dark) => {
  const values = Array.isArray(bullets) ? bullets.slice(0, 5) : [];
  const ink = dark ? palette.surface_raised : palette.text_primary;
  let y = 540;
  return values.map((bullet) => {
    const lines = wrap(bullet, 58).slice(0, 2);
    const result = `<rect x="166" y="${y - 16}" width="12" height="12" fill="${palette.accent}"/><text fill="${ink}">${tspans(lines, 210, y, 45, "bullet")}</text>`;
    y += Math.max(82, lines.length * 45 + 30);
    return result;
  }).join("");
};

const designSystemDir = dirname(designSystemPath);
const displayPath = spec.fonts?.display_path ?? resolve(designSystemDir, displayFont.asset);
const utilityPath = spec.fonts?.utility_path ?? resolve(designSystemDir, utilityFont.asset);

for (const [index, card] of spec.cards.entries()) {
  if (!card.id || !card.title) throw new Error(`card ${index} requires id and title`);
  const dark = card.theme === "dark";
  const background = dark ? palette.surface_dark : palette.surface_primary;
  const foreground = dark ? palette.surface_raised : palette.text_primary;
  const titleLines = wrap(card.title, 28).slice(0, 3);
  const subtitleLines = wrap(card.subtitle ?? "", 62).slice(0, 2);
  const body = Array.isArray(card.nodes) && card.nodes.length
    ? renderNodes(card.nodes, dark)
    : renderBullets(card.bullets, dark);
  const fontFaces = [
    displayPath ? `@font-face{font-family:ProfileDisplay;src:url('${fileUrl(displayPath)}') format('${displayFont.format}');}` : "",
    utilityPath ? `@font-face{font-family:ProfileUtility;src:url('${fileUrl(utilityPath)}') format('${utilityFont.format}');}` : "",
  ].join("");
  const canvasTextureOpacity = designSystem.stage.modes[designSystem.stage.default_mode]?.canvas_texture_opacity ?? 0;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080">
  <defs>
    <filter id="paper"><feTurbulence type="fractalNoise" baseFrequency="0.65" numOctaves="3" seed="11"/><feColorMatrix values="1 0 0 0 0 0 1 0 0 0 0 0 1 0 0 0 0 0 .035 0"/></filter>
    <style>${fontFaces}
      .display{font-family:ProfileDisplay,Georgia,serif;font-size:88px;font-weight:520;letter-spacing:-2.5px;fill:${foreground}}
      .eyebrow,.footer,.tag{font-family:ProfileUtility,Arial,sans-serif;font-size:23px;font-weight:700;letter-spacing:4px;fill:${dark ? palette.line_subtle : palette.text_secondary}}
      .subtitle{font-family:ProfileUtility,Arial,sans-serif;font-size:33px;font-weight:520;fill:${dark ? palette.line_subtle : palette.text_secondary}}
      .bullet{font-family:ProfileUtility,Arial,sans-serif;font-size:36px;font-weight:560;fill:${foreground}}
      .node-title{font-family:ProfileDisplay,Georgia,serif;font-size:42px;font-weight:560;fill:${foreground}}
      .node-detail{font-family:ProfileUtility,Arial,sans-serif;font-size:27px;font-weight:520;fill:${foreground}}
    </style>
  </defs>
  <rect width="1920" height="1080" fill="${background}"/>
  ${canvasTextureOpacity > 0 ? `<rect width="1920" height="1080" filter="url(#paper)" opacity="${canvasTextureOpacity}"/>` : ""}
  <rect x="84" y="72" width="8" height="936" fill="${palette.accent}"/>
  <text x="160" y="120" class="eyebrow">${escapeXml(card.eyebrow ?? designSystem.identity.series_label ?? designSystem.identity.creator_name)}</text>
  ${card.tag ? `<rect x="1530" y="78" width="230" height="52" fill="none" stroke="${palette.accent}" stroke-width="2"/><text x="1645" y="112" text-anchor="middle" class="tag" fill="${palette.accent}">${escapeXml(card.tag)}</text>` : ""}
  <text>${tspans(titleLines, 160, 265, 92, "display")}</text>
  ${subtitleLines.length ? `<text>${tspans(subtitleLines, 160, 438, 44, "subtitle")}</text>` : ""}
  ${body}
  <line x1="160" y1="968" x2="1760" y2="968" stroke="${dark ? palette.text_secondary : palette.line_subtle}" stroke-width="2"/>
  <text x="160" y="1015" class="footer">${escapeXml(card.footer ?? "MENTAL MODEL FIRST. BUTTONS SECOND.")}</text>
  <text x="1760" y="1015" text-anchor="end" class="footer">${String(index + 1).padStart(2, "0")}</text>
</svg>`;
  const svgPath = join(outputDir, `${card.id}.svg`);
  writeFileSync(svgPath, svg, "utf8");
  if (renderPng) {
    // Chrome persists window geometry inside a profile. A fresh profile per
    // render keeps every screenshot at the requested 16:9 viewport.
    const chromeProfile = mkdtempSync(join(tmpdir(), `editorial-card-${index}-`));
    const pngPath = join(outputDir, `${card.id}.png`);
    await renderPngWithChrome([
      "--headless=new",
      "--disable-gpu",
      "--hide-scrollbars",
      "--force-device-scale-factor=1",
      "--window-size=1920,1080",
      `--user-data-dir=${chromeProfile}`,
      `--screenshot=${pngPath}`,
      pathToFileURL(svgPath).href,
    ], pngPath);
    rmSync(chromeProfile, {recursive: true, force: true});
  }
}

console.log(JSON.stringify({passed: true, cards: spec.cards.length, output_dir: outputDir, png: renderPng, design_system: designSystem.profile_id, design_release: designSystem.release}));
