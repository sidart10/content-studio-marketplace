// okf-index.mjs — machine-generated OKF index.md builder.
//
// Implements the keystone of the OKF adoption (Pass 7 / decision #15 amendment,
// 2026-06-28): index.md is permitted IFF auto-generated, never hand-edited. An
// auto-generated index is a derived cache of the folder's contents, so it cannot drift.
//
// Every content-bearing folder gets an index that lists everything in it: markdown
// notes with their OKF type and description, and every other file (audio, images,
// JSON, databases) by kind and size. Subfolders are listed with what they hold.
// A "data tree" (no notes, 30+ folders deep, e.g. map tile caches) gets one summary
// index at its top instead of one per folder.
//
// Pure: no external deps, no network, no LLM. Deterministic + idempotent — same
// directory contents always produce byte-identical output (no wall-clock stamp),
// so re-running never churns git.
//
// Used by: the /reindex skill (full workspace rebuild) and tools/workspace-status.py
// (read-only --check for stale, missing and orphaned indexes). Runnable as a CLI.

import * as fs from "node:fs";
import { readdirSync, readFileSync, writeFileSync, statSync, lstatSync, existsSync, unlinkSync } from "node:fs";
import { join, basename, dirname, relative, extname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const GEN_MARKER = "<!-- AUTO-GENERATED OKF index — do not edit by hand.";
const GEN_HEADER =
  `${GEN_MARKER} Edit each file's frontmatter instead; this is regenerated ` +
  `by the /reindex skill (tools/workspace-status.py reports when it is stale). Source of truth = the files themselves. -->`;

// Workspace buckets and how /reindex covers them: "each" = every child folder is its
// own bundle root, indexed recursively; the bucket root itself gets a shallow index.
// "shallow" = only the bucket root (the Inbox is transient staging).
export const BUCKETS = [
  ["0-Inbox", "shallow"],
  ["1-Projects", "each"],
  ["2-Areas", "each"],
  ["4-Resources", "each"],
  ["5-Archive", "each"],
];

// Directories never descended into or listed.
const SKIP_DIRS = new Set([
  "node_modules", ".git", ".venv", "venv", "__pycache__",
  "dist", "build", ".next", ".tldr", ".workflow",
]);

// Files never listed.
const NOISE_FILES = new Set([".DS_Store", ".gitkeep", "Thumbs.db", "index.md"]);

// A folder that holds only folders (no loose files of its own), has no notes anywhere below it
// and at least this many folders below it is machine data (tile caches, frame dumps): one
// summary index at its top, none inside.
const DATA_TREE_MIN_DIRS = 30;

// Above this many non-markdown files in one folder, list a sample and a summary by type.
const OTHER_FILES_CAP = 100;
const OTHER_FILES_SAMPLE = 20;

// Base-3 canonical ordering (C10). Listed first, in this order, then others alpha.
const BASE3_ORDER = ["inputs", "working", "outputs"];

// Known OS files get a stable type label even without OKF frontmatter.
const KNOWN_TYPES = {
  "AGENTS.md": "project-context",
  "memory.md": "decision-log",
  "README.md": "readme",
};

const KIND_BY_EXT = {
  audio: ["mp3", "wav", "m4a", "aac", "flac", "ogg", "aif", "aiff", "opus"],
  video: ["mp4", "mov", "m4v", "webm", "mkv", "avi", "mxf"],
  image: ["png", "jpg", "jpeg", "webp", "gif", "svg", "heic", "tif", "tiff", "avif", "psd", "ai", "exr"],
  data: ["json", "jsonl", "yaml", "yml", "csv", "tsv", "db", "sqlite", "xml", "geojson", "npy", "parquet", "srt", "vtt", "txt", "cube", "drp", "drt"],
  code: ["py", "js", "mjs", "cjs", "ts", "tsx", "jsx", "sh", "html", "css", "glsl", "blend"],
  document: ["pdf", "docx", "pptx", "xlsx", "key", "pages", "rtf"],
  font: ["ttf", "otf", "woff", "woff2"],
};
const KIND = Object.fromEntries(Object.entries(KIND_BY_EXT).flatMap(([k, exts]) => exts.map((e) => [e, k])));

function isDir(p) {
  try { return statSync(p).isDirectory(); } catch { return false; }
}

function isSymlink(p) {
  try { return lstatSync(p).isSymbolicLink(); } catch { return false; }
}

// A directory containing .git is a nested/external repo (cloned fork, code repo).
// OKF indexes our knowledge content, NOT external repos — skip these entirely.
function isGitRepo(p) {
  return existsSync(join(p, ".git"));
}

// Dot folders are tool state (.media, .cache): never listed.
function isHidden(name) {
  return name.startsWith(".");
}

// Underscore folders (_archive, _snapshots, _candidates) are parked material: listed with
// what they hold, never indexed inside.
function isParked(name) {
  return name.startsWith("_");
}

function extOf(name) {
  return extname(name).slice(1).toLowerCase() || "(none)";
}

function isMarkdown(name) {
  return name.toLowerCase().endsWith(".md");
}

function plural(n, one, many = `${one}s`) {
  return `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
}

function humanSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let v = bytes / 1024, i = 0;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v >= 10 ? Math.round(v) : v.toFixed(1)} ${units[i]}`;
}

// Minimal YAML frontmatter parser — only the scalar/list shapes our docs use.
// Returns {} when there's no frontmatter block.
export function parseFrontmatter(text) {
  if (!text.startsWith("---")) return {};
  const end = text.indexOf("\n---", 3);
  if (end === -1) return {};
  const block = text.slice(3, end);
  const out = {};
  let listKey = null; // a "key:" with no value, collecting "  - item" lines below it
  for (const raw of block.split("\n")) {
    const line = raw.replace(/\s+$/, "");
    if (!line.trim() || line.trimStart().startsWith("#")) continue;
    const item = line.match(/^\s+-\s+(.*)$/);
    if (item && listKey) {
      if (!Array.isArray(out[listKey])) out[listKey] = [];
      out[listKey].push(item[1].replace(/^["']|["']$/g, "").trim());
      continue;
    }
    const m = line.match(/^([A-Za-z0-9_.-]+):\s*(.*)$/);
    listKey = null;
    if (!m) continue;
    let [, key, val] = m;
    if (val === "") { out[key] = ""; listKey = key; continue; }
    if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
      val = val.slice(1, -1);
    }
    if (val.startsWith("[") && val.endsWith("]")) {
      out[key] = val.slice(1, -1).split(",").map((s) => s.trim()).filter(Boolean);
    } else {
      out[key] = String(val).trim();
    }
  }
  return out;
}

// Escape a value for use inside a markdown table cell.
function cell(s) {
  return String(s ?? "").replace(/\r?\n/g, " ").replace(/\|/g, "\\|").trim();
}

// Link target for a file or folder name (spaces and parens break markdown links).
function href(name) {
  return encodeURI(name).replace(/\(/g, "%28").replace(/\)/g, "%29");
}

function truncate(s, n = 120) {
  s = String(s ?? "").trim();
  return s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s;
}

// Derive a one-line description when frontmatter has none:
// first markdown heading, else first non-empty prose line.
function fallbackDescription(body) {
  const lines = body.split("\n");
  for (const l of lines) {
    const h = l.match(/^#{1,6}\s+(.*)$/);
    if (h) return truncate(h[1]);
  }
  for (const l of lines) {
    const t = l.trim();
    if (t && !t.startsWith("---") && !t.startsWith("<!--")) return truncate(t.replace(/^[*\->\s]+/, ""));
  }
  return "";
}

function firstHeading(body) {
  for (const l of body.split("\n")) {
    const h = l.match(/^#{1,6}\s+(.*)$/);
    if (h) return truncate(h[1]);
  }
  return "";
}

// Hand-written tags from frontmatter: a list, or a comma-separated string.
function tagsOf(fm) {
  const t = fm.tags;
  const list = Array.isArray(t) ? t : typeof t === "string" && t ? t.split(",") : [];
  return list.map((x) => String(x).trim().toLowerCase()).filter(Boolean);
}

// Read a concept doc → { type, description, title, tags, status, frontmatter }.
const describeCache = new Map();
const RELATION_FIELDS = ["project", "series", "topics", "people", "companies"];
function relationsOf(fm) {
  const out = {};
  for (const k of RELATION_FIELDS) {
    const v = fm[k];
    if (typeof v === "string" && v.trim()) {
      const flow = v.trim().match(/^\[(.*)\]$/);
      const items = flow ? flow[1].split(",").map((x) => x.trim().replace(/^["']|["']$/g, "")).filter(Boolean) : null;
      if (k === "project" || k === "series") out[k] = v.trim();
      else if (items && items.length) out[k] = items;
      else if (!flow) out[k] = [v.trim()];
    } else if (Array.isArray(v) && v.length) {
      out[k] = k === "project" || k === "series" ? String(v[0]) : v.map(String);
    }
  }
  return out;
}

function describeFile(filePath) {
  if (describeCache.has(filePath)) return describeCache.get(filePath);
  let text = "";
  try { text = readFileSync(filePath, "utf8"); } catch { /* unreadable */ }
  const fm = parseFrontmatter(text);
  const name = basename(filePath);
  const bodyStart = text.startsWith("---") ? text.indexOf("\n---", 3) : -1;
  const body = bodyStart === -1 ? text : text.slice(bodyStart + 4);
  const out = {
    type: fm.type || KNOWN_TYPES[name] || "",
    description: fm.description ? truncate(fm.description, 240) : fallbackDescription(body),
    hasDescription: Boolean(fm.description),
    title: typeof fm.title === "string" && fm.title ? truncate(fm.title) : firstHeading(body),
    tags: tagsOf(fm),
    status: typeof fm.status === "string" ? fm.status : "",
    hasFrontmatter: Object.keys(fm).length > 0,
    ownType: Boolean(fm.type),
    // relation fields the content graph reads (tools/workspace/graph.py, ADR 0003); empty ones stay out of the catalog
    relations: relationsOf(fm),
  };
  describeCache.set(filePath, out);
  return out;
}

// ---------------------------------------------------------------------------
// Git: which folders and files are ignored (local-only). Outside a repo nothing is.

// The enclosing repo root: nearest folder up the tree holding .git (memoised per folder).
const gitTopCache = new Map();
function gitTop(dirPath) {
  if (!gitTopCache.has(dirPath)) {
    const parent = dirname(dirPath);
    const top = existsSync(join(dirPath, ".git")) ? dirPath : parent === dirPath ? null : gitTop(parent);
    gitTopCache.set(dirPath, top);
  }
  return gitTopCache.get(dirPath);
}

// Every ignored file in the repo, from one git call (absolute paths).
const ignoredFilesCache = new Map();
function ignoredFiles(dirPath) {
  const top = gitTop(dirPath);
  if (!top) return new Set();
  if (!ignoredFilesCache.has(top)) {
    const r = spawnSync("git", ["ls-files", "-o", "-i", "--exclude-standard", "-z"], {
      cwd: top, encoding: "utf8", maxBuffer: 1 << 30,
    });
    const set = new Set();
    if (r.status === 0) for (const p of r.stdout.split("\0")) if (p) set.add(join(top, p));
    ignoredFilesCache.set(top, set);
  }
  return ignoredFilesCache.get(top);
}

// Folders matched by an ignore rule themselves (footage-bank derived/, a project's edit/ frames).
// A folder whose files are merely ignored by pattern (sound-library *.mp3) is still indexed.
const ignoredDirCache = new Map();

// One `git check-ignore` call for a batch of folders: fills ignoredDirCache for each parent.
function checkIgnoredBatch(parents) {
  const byTop = new Map();
  for (const dir of parents) {
    if (ignoredDirCache.has(dir)) continue;
    ignoredDirCache.set(dir, new Set());
    const top = gitTop(dir);
    if (!top) continue;
    for (const name of entries(dir).dirs) {
      if (!byTop.has(top)) byTop.set(top, []);
      byTop.get(top).push({ dir, name, rel: relative(top, join(dir, name)) + "/" });
    }
  }
  for (const [top, items] of byTop) {
    const r = spawnSync("git", ["check-ignore", "--stdin", "-z"], {
      cwd: top, input: items.map((i) => i.rel).join("\0"), encoding: "utf8", maxBuffer: 1 << 28,
    });
    if (r.status !== 0 && r.status !== 1) continue;
    const hit = new Set(r.stdout.split("\0").filter(Boolean));
    for (const i of items) if (hit.has(i.rel)) ignoredDirCache.get(i.dir).add(i.name);
  }
}

// Answer every folder's ignore question up front, one git call per tree level.
function prefetchIgnored(roots) {
  let frontier = roots.filter(isDir);
  while (frontier.length) {
    checkIgnoredBatch(frontier);
    const next = [];
    for (const dir of frontier) {
      const ignored = ignoredDirCache.get(dir);
      for (const name of entries(dir).dirs) if (!ignored.has(name)) next.push(join(dir, name));
    }
    frontier = next;
  }
}

function ignoredSubdirs(dirPath) {
  if (!ignoredDirCache.has(dirPath)) checkIgnoredBatch([dirPath]);
  return ignoredDirCache.get(dirPath);
}

// ---------------------------------------------------------------------------
// Directory listing and subtree statistics.

const entryCache = new Map();
function entries(dirPath) {
  if (!entryCache.has(dirPath)) {
    let list = [];
    try { list = readdirSync(dirPath, { withFileTypes: true }); } catch { /* unreadable */ }
    const files = [], dirs = [], repos = [];
    for (const e of list) {
      if (e.isFile()) {
        // Dotfiles (.gitignore, .env) are tool config, not content.
        if (!NOISE_FILES.has(e.name) && !e.name.startsWith(".")) files.push(e.name);
      } else if (e.isDirectory()) {
        if (isHidden(e.name) || SKIP_DIRS.has(e.name)) continue;
        const p = join(dirPath, e.name);
        if (isGitRepo(p)) repos.push(e.name);
        else dirs.push(e.name);
      }
      // Symlinks are shortcuts (thumbnail-studio/logos -> third-party-logos); the real folder owns its index.
    }
    files.sort((a, b) => a.localeCompare(b));
    dirs.sort((a, b) => a.localeCompare(b));
    repos.sort((a, b) => a.localeCompare(b));
    entryCache.set(dirPath, { files, dirs, repos });
  }
  return entryCache.get(dirPath);
}

// { dirs, md, other, byExt: Map } for everything below dirPath (inclusive of its own files).
const statsCache = new Map();
function subtreeStats(dirPath) {
  if (statsCache.has(dirPath)) return statsCache.get(dirPath);
  const { files, dirs } = entries(dirPath);
  const s = { dirs: dirs.length, md: 0, other: 0, repos: entries(dirPath).repos.length, byExt: new Map() };
  for (const f of files) {
    if (isMarkdown(f)) s.md++;
    else { s.other++; const e = extOf(f); s.byExt.set(e, (s.byExt.get(e) || 0) + 1); }
  }
  for (const d of dirs) {
    const c = subtreeStats(join(dirPath, d));
    s.dirs += c.dirs; s.md += c.md; s.other += c.other; s.repos += c.repos;
    for (const [e, n] of c.byExt) s.byExt.set(e, (s.byExt.get(e) || 0) + n);
  }
  statsCache.set(dirPath, s);
  return s;
}

function isDataTree(dirPath) {
  const s = subtreeStats(dirPath);
  return entries(dirPath).files.length === 0 && s.md === 0 && s.dirs >= DATA_TREE_MIN_DIRS;
}

function extSummary(byExt, limit = 4) {
  const sorted = [...byExt].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const shown = sorted.slice(0, limit).map(([e, n]) => `${e} ${n.toLocaleString("en-US")}`);
  if (sorted.length > limit) shown.push(`+${sorted.length - limit} more types`);
  return shown.join(", ");
}

// "3 notes · 62 other files (wav 40, mp3 22) · 2 folders", or "62 files (…)" when there are no notes.
function describeStats(s) {
  const parts = [];
  if (s.md) parts.push(plural(s.md, "note"));
  if (s.other) parts.push(`${plural(s.other, s.md ? "other file" : "file")} (${extSummary(s.byExt)})`);
  if (s.dirs) parts.push(plural(s.dirs, "folder"));
  if (s.repos) parts.push(plural(s.repos, "git repo"));
  return parts.join(" · ") || "empty";
}

function sortSubdirs(dirs) {
  return [...dirs].sort((a, b) => {
    const ai = BASE3_ORDER.indexOf(a), bi = BASE3_ORDER.indexOf(b);
    if (ai !== -1 || bi !== -1) return (ai === -1 ? 99 : ai) - (bi === -1 ? 99 : bi) || a.localeCompare(b);
    return a.localeCompare(b);
  });
}

// Split a folder's subfolders into indexed, parked (_archive) and local-only (git-ignored) ones.
function splitSubdirs(dirPath) {
  const { dirs } = entries(dirPath);
  const ignored = ignoredSubdirs(dirPath);
  return {
    indexed: sortSubdirs(dirs.filter((n) => !ignored.has(n) && !isParked(n))),
    parked: dirs.filter((n) => !ignored.has(n) && isParked(n)),
    localOnly: dirs.filter((n) => ignored.has(n)),
  };
}

// Does this folder get its own index.md? Yes when it holds notes or folders worth
// navigating (or nested repos). A leaf folder of only media or data (sfx/dog/, a render folder) gets
// none: its parent's index lists it with what it holds. Area roots always get one.
function getsIndex(dirPath) {
  if (isAreaDir(dirPath)) return true;
  const { files, repos } = entries(dirPath);
  const { indexed, parked } = splitSubdirs(dirPath);
  return files.some(isMarkdown) || indexed.length > 0 || parked.length > 0 || repos.length > 0;
}

// ---------------------------------------------------------------------------
// Index content.

function isAreaDir(dirPath) {
  return basename(dirname(dirPath)) === "2-Areas";
}

function projectDescription(text, fm) {
  if (fm.description) return truncate(fm.description);
  const end = text.startsWith("---") ? text.indexOf("\n---", 3) : -1;
  const body = end === -1 ? text : text.slice(end + 4);
  for (const raw of body.split("\n")) {
    const line = raw.trim();
    if (!line || line.startsWith("#") || line.startsWith("<!--")) continue;
    return truncate(line.replace(/^\*\*(.*?)\*\*\s*/, "$1 ").replace(/[`*_]/g, ""));
  }
  return "";
}

function normalizeAreaName(value) {
  return String(value || "").trim().split("/").pop().replace(/^hq-/, "");
}

function projectsForArea(dirPath) {
  const areaName = basename(dirPath);
  const workspaceRoot = dirname(dirname(dirPath));
  const sources = [
    { root: join(workspaceRoot, "1-Projects"), archived: false },
    { root: join(workspaceRoot, "5-Archive"), archived: true },
  ];
  const projects = [];
  for (const source of sources) {
    let names = [];
    try { names = readdirSync(source.root); } catch { continue; }
    for (const name of names.sort((a, b) => a.localeCompare(b))) {
      const projectDir = join(source.root, name);
      const agentsPath = join(projectDir, "AGENTS.md");
      if (!isDir(projectDir) || !existsSync(agentsPath)) continue;
      let text = "";
      try { text = readFileSync(agentsPath, "utf8"); } catch { continue; }
      const fm = parseFrontmatter(text);
      if (normalizeAreaName(fm.parent_hq) !== areaName) continue;
      projects.push({
        name,
        type: fm["project-type"] || fm.type || "",
        status: fm.status || (source.archived ? "done" : "active"),
        description: projectDescription(text, fm),
        archived: source.archived,
        link: relative(dirPath, projectDir),
      });
    }
  }
  return projects;
}

function areaProjectLines(dirPath) {
  const projects = projectsForArea(dirPath);
  const lines = [
    "This thin Area holds rules and working memory. Project content lives in the linked active and archived projects.",
    "",
  ];
  const addSection = (title, items) => {
    lines.push(`## ${title}`, "");
    if (items.length === 0) { lines.push("- none", ""); return; }
    lines.push("| Project | Type | Status | Description |", "|---|---|---|---|");
    for (const p of items) {
      lines.push(`| [\`${cell(p.name)}\`](${href(p.link)}) | ${cell(p.type) || "—"} | ${cell(p.status) || "—"} | ${cell(p.description) || "—"} |`);
    }
    lines.push("");
  };
  addSection("Active projects", projects.filter((p) => !p.archived));
  addSection("Archived projects", projects.filter((p) => p.archived));
  return lines;
}

function otherFileLines(dirPath, others) {
  const local = ignoredFiles(dirPath);
  const lines = [];
  const row = (f) => {
    const p = join(dirPath, f);
    let size = "—";
    try { size = humanSize(statSync(p).size); } catch { /* vanished */ }
    const ext = extOf(f);
    const kind = `${KIND[ext] || "file"} · ${ext}${local.has(p) ? " · local only" : ""}`;
    return `| [\`${cell(f)}\`](${href(f)}) | ${kind} | ${size} |`;
  };
  if (others.length <= OTHER_FILES_CAP) {
    lines.push("| File | Kind | Size |", "|------|------|------|");
    for (const f of others) lines.push(row(f));
  } else {
    const byExt = new Map();
    for (const f of others) byExt.set(extOf(f), (byExt.get(extOf(f)) || 0) + 1);
    const nLocal = others.filter((f) => local.has(join(dirPath, f))).length;
    lines.push(`${plural(others.length, "file")}: ${extSummary(byExt, 8)}${nLocal ? ` (${nLocal.toLocaleString("en-US")} local only)` : ""}. First ${OTHER_FILES_SAMPLE}:`, "");
    lines.push("| File | Kind | Size |", "|------|------|------|");
    for (const f of others.slice(0, OTHER_FILES_SAMPLE)) lines.push(row(f));
  }
  return lines;
}

function dataTreeLines(dirPath) {
  const s = subtreeStats(dirPath);
  const { dirs } = entries(dirPath);
  const lines = [
    `Data folder: ${describeStats(s)}, no notes. Summarised here; the folders inside get no index of their own.`,
    "",
    "## By file type",
    "",
    "| Type | Files |",
    "|------|-------|",
  ];
  for (const [e, n] of [...s.byExt].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))) {
    lines.push(`| ${KIND[e] || "file"} · ${e} | ${n.toLocaleString("en-US")} |`);
  }
  lines.push("");
  if (dirs.length) {
    lines.push("## Top-level folders", "");
    for (const d of dirs) lines.push(`- \`${d}/\` — ${describeStats(subtreeStats(join(dirPath, d)))}`);
    lines.push("");
  }
  return lines;
}

// Build the index.md content for a single directory, or null when it gets none.
// willIndex(dir) answers whether a subfolder has (or will have) its own index.md.
export function buildIndexContent(dirPath, { rootForTitle, willIndex = (d) => existsSync(join(d, "index.md")) } = {}) {
  if (!getsIndex(dirPath)) return null;
  const title = rootForTitle ? relative(rootForTitle, dirPath) || basename(dirPath) : basename(dirPath);
  const lines = [GEN_HEADER, ""];

  if (isAreaDir(dirPath)) {
    lines.push(`# ${basename(dirPath)} - project index`, "", ...areaProjectLines(dirPath));
  } else {
    lines.push(`# Index — ${title}`, "");
    if (isDataTree(dirPath)) return [...lines, ...dataTreeLines(dirPath)].join("\n");
  }

  const { files } = entries(dirPath);
  const md = files.filter(isMarkdown);
  const others = files.filter((f) => !isMarkdown(f));
  const { indexed, parked, localOnly } = splitSubdirs(dirPath);

  if (!isAreaDir(dirPath)) {
    const nSub = indexed.length + parked.length + localOnly.length;
    const counts = [];
    if (md.length) counts.push(plural(md.length, "note"));
    if (others.length) counts.push(plural(others.length, md.length ? "other file" : "file"));
    if (nSub) counts.push(plural(nSub, "subfolder"));
    lines.push(`_${counts.join(" · ") || "empty"}_`, "");
  }

  if (indexed.length) {
    lines.push("## Subfolders", "");
    for (const d of indexed) {
      const p = join(dirPath, d);
      const link = willIndex(p) ? `${href(d)}/index.md` : `${href(d)}/`;
      const tag = isDataTree(p) ? " (data folder)" : "";
      lines.push(`- [\`${d}/\`](${link}) — ${describeStats(subtreeStats(p))}${tag}`);
    }
    lines.push("");
  }

  if (parked.length) {
    lines.push("## Parked folders (not indexed inside)", "");
    for (const d of parked) lines.push(`- [\`${d}/\`](${href(d)}/) — ${describeStats(subtreeStats(join(dirPath, d)))}`);
    lines.push("");
  }

  if (localOnly.length) {
    lines.push("## Local-only folders (git-ignored, not indexed)", "");
    for (const d of localOnly) lines.push(`- \`${d}/\` — ${describeStats(subtreeStats(join(dirPath, d)))}`);
    lines.push("");
  }

  const { repos } = entries(dirPath);
  if (repos.length) {
    lines.push("## Repositories (own git history, not indexed)", "");
    for (const d of repos) lines.push(`- \`${d}/\``);
    lines.push("");
  }

  if (md.length) {
    lines.push("## Notes", "", "| File | Type | Tags | Description |", "|------|------|------|-------------|");
    for (const f of md) {
      const { type, description, tags } = describeFile(join(dirPath, f));
      lines.push(`| [\`${cell(f)}\`](${href(f)}) | ${cell(type) || "—"} | ${cell(tags.join(", ")) || "—"} | ${cell(truncate(description)) || "—"} |`);
    }
    lines.push("");
  }

  if (others.length) {
    lines.push("## Other files", "", ...otherFileLines(dirPath, others), "");
  }

  return lines.join("\n");
}

// ---------------------------------------------------------------------------
// Ownership: which index.md files this generator may write or delete.

// The pre-OKF generator wrote "# <folder>" followed only by "* [name](link) - desc" bullets.
// Those are machine output too, so the current generator takes them over.
function isLegacyGenerated(text) {
  const lines = text.split("\n").filter((l) => l.trim());
  if (!lines.length || !/^# \S/.test(lines[0])) return false;
  const rest = lines.slice(1);
  return rest.length > 0 && rest.every((l) => /^\* \[[^\]]*\]\([^)]*\)( -.*)?$/.test(l.trim()));
}

// "generated" (ours), "legacy" (old generator, ours to replace), "hand" (a person's), or null (none).
function indexOwner(indexPath) {
  if (!existsSync(indexPath)) return null;
  let text = "";
  try { text = readFileSync(indexPath, "utf8"); } catch { return "hand"; }
  if (text.startsWith(GEN_MARKER)) return "generated";
  if (isLegacyGenerated(text)) return "legacy";
  return "hand";
}

// ---------------------------------------------------------------------------
// Planning: every index a bundle should have, plus generated indexes that should go.

// Walk a bundle root. Returns { planned: [dir...] (bottom-up), orphans: [indexPath...] }.
// shallow = only the root itself gets an index (bucket roots).
function planTree(rootPath, { shallow = false } = {}) {
  const planned = [];
  const orphans = [];
  // Generated indexes anywhere below dirPath that no plan covers (data trees, ignored folders).
  const sweep = (dirPath) => {
    const idx = join(dirPath, "index.md");
    const owner = indexOwner(idx);
    if (owner === "generated" || owner === "legacy") orphans.push(idx);
    for (const d of entries(dirPath).dirs) sweep(join(dirPath, d));
  };
  const walk = (dirPath) => {
    if (isGitRepo(dirPath)) return;
    const dataTree = !isAreaDir(dirPath) && isDataTree(dirPath);
    const { indexed, parked, localOnly } = splitSubdirs(dirPath);
    if (dataTree) {
      for (const d of entries(dirPath).dirs) sweep(join(dirPath, d));
    } else {
      for (const d of indexed) walk(join(dirPath, d));
      for (const d of [...parked, ...localOnly]) sweep(join(dirPath, d));
    }
    if (getsIndex(dirPath)) planned.push(dirPath);
    else {
      const owner = indexOwner(join(dirPath, "index.md"));
      if (owner === "generated" || owner === "legacy") orphans.push(join(dirPath, "index.md"));
    }
  };
  if (!isDir(rootPath)) return { planned, orphans };
  if (shallow) {
    if (getsIndex(rootPath)) planned.push(rootPath);
  } else {
    walk(rootPath);
  }
  return { planned, orphans };
}

// Bundle roots for a whole workspace: [{ root, shallow }].
export function workspaceBundles(workspaceRoot) {
  const bundles = [];
  for (const [bucket, mode] of BUCKETS) {
    const bucketPath = join(workspaceRoot, bucket);
    if (!isDir(bucketPath)) continue;
    bundles.push({ root: bucketPath, shallow: true });
    if (mode !== "each") continue;
    const { indexed } = splitSubdirs(bucketPath);
    for (const d of indexed) bundles.push({ root: join(bucketPath, d), shallow: false });
  }
  return bundles;
}

// ---------------------------------------------------------------------------
// The frontmatter catalog: layer 1 of progressive-disclosure recall. One JSON row per
// note, built from frontmatter only (never the body), plus tags derived from where the
// note lives. recall.py (find skill) reads it before any index.md or file body.

const BUCKET_TAG = { "0-Inbox": "inbox", "1-Projects": "project", "2-Areas": "area", "4-Resources": "resource", "5-Archive": "archive" };

// Tags a whole bundle carries: its format and style from content-manifest.yaml, its Area from AGENTS.md.
const bundleMetaCache = new Map();
function bundleMeta(bundleDir) {
  if (!bundleMetaCache.has(bundleDir)) {
    const tags = [];
    try {
      const m = readFileSync(join(bundleDir, "content-manifest.yaml"), "utf8");
      for (const [key, re] of [["format", /^format:\s*["']?([A-Za-z0-9_-]+)/m], ["video_format", /^video_format:\s*["']?([A-Za-z0-9_-]+)/m], ["visual_style", /^\s*visual_style:\s*["']?([A-Za-z0-9_-]+)/m]]) {
        const hit = m.match(re);
        if (hit) tags.push(hit[1].toLowerCase());
      }
    } catch { /* not a video project */ }
    try {
      const hq = normalizeAreaName(parseFrontmatter(readFileSync(join(bundleDir, "AGENTS.md"), "utf8")).parent_hq);
      if (hq && hq !== "none") tags.push(hq);
    } catch { /* no project context */ }
    bundleMetaCache.set(bundleDir, tags);
  }
  return bundleMetaCache.get(bundleDir);
}

// Tags from the path: bucket (project, resource…), bundle id, the bundle's format and Area,
// and each concept folder on the way down (C10 names folders for what they hold).
export function derivedTags(ws, filePath) {
  const segs = relative(ws, filePath).split("/");
  const tags = [];
  if (BUCKET_TAG[segs[0]]) tags.push(BUCKET_TAG[segs[0]]);
  if (segs.length > 2) {
    tags.push(segs[1].toLowerCase(), ...bundleMeta(join(ws, segs[0], segs[1])));
  }
  for (const d of segs.slice(2, -1)) {
    if (isParked(d)) tags.push("parked");
    const t = d.replace(/^_+/, "").toLowerCase();
    if (t && !/^[\d.-]+$/.test(t)) tags.push(t);
  }
  return [...new Set(tags)];
}

// Notes covered by the catalog: every markdown file in an indexed or parked folder
// (not in git-ignored, dot, data or repo folders). Bucket roots contribute their own files only.
function catalogRows(ws, bundles, willHave) {
  const rows = [];
  const nearestIndex = (dir, root) => {
    for (let d = dir; ; d = dirname(d)) {
      if (willHave.has(d) || indexOwner(join(d, "index.md")) === "hand") return relative(ws, join(d, "index.md"));
      if (d === root || d === dirname(d)) return null;
    }
  };
  const addFiles = (dir, root) => {
    for (const f of entries(dir).files.filter(isMarkdown)) {
      const p = join(dir, f);
      const d = describeFile(p);
      let modified = "";
      try { modified = statSync(p).mtime.toISOString().slice(0, 10); } catch { /* vanished */ }
      const rel = relative(ws, p);
      rows.push({
        path: rel, folder_index: nearestIndex(dir, root), type: d.type, title: d.title, description: d.description,
        tags: d.tags, derived_tags: derivedTags(ws, p), status: d.status, modified,
        parked: rel.split("/").some(isParked), ...d.relations,
      });
    }
  };
  const walk = (dir, root) => {
    addFiles(dir, root);
    if (isDataTree(dir)) return;
    const { indexed, parked } = splitSubdirs(dir);
    for (const d of [...indexed, ...parked]) walk(join(dir, d), root);
  };
  for (const b of bundles) {
    if (b.shallow) addFiles(b.root, b.root);
    else walk(b.root, b.root);
  }
  rows.sort((a, b) => a.path.localeCompare(b.path));
  return rows;
}

// How much of layer 1 exists: notes with their own type, description and tags.
function frontmatterCoverage(rows) {
  const notes = rows.filter((r) => !KNOWN_TYPES[basename(r.path)]);
  const c = { notes: notes.length, with_type: 0, with_description: 0, with_tags: 0 };
  const unknown = new Map();
  for (const r of notes) {
    const d = describeCache.get(join(catalogWs, r.path)) || {};
    if (d.ownType) c.with_type++;
    if (d.hasDescription) c.with_description++;
    if (r.tags.length) c.with_tags++;
    if (TYPES && r.type && !TYPES.has(r.type)) unknown.set(r.type, (unknown.get(r.type) || 0) + 1);
  }
  if (TYPES) c.types_outside_list = Object.fromEntries([...unknown].sort((a, b) => b[1] - a[1]));
  return c;
}
let catalogWs = "";

// The agreed OKF type list (naming standard C11). null until it is approved.
const TYPES = null;

// Run (write) or check (read-only) a set of bundles.
// Results: { path, status: written|unchanged|ok|stale|missing|refused|orphaned|deleted }.
function clearCaches() {
  for (const c of [entryCache, statsCache, ignoredDirCache, ignoredFilesCache, gitTopCache, describeCache, bundleMetaCache]) c.clear();
}

// catalog = { ws, path }: also build the frontmatter catalog (workspace runs only).
function processBundles(bundles, { write, catalog = null }) {
  clearCaches();
  prefetchIgnored(bundles.map((b) => b.root));
  const plans = bundles.map((b) => ({ ...b, ...planTree(b.root, { shallow: b.shallow }) }));
  const willHave = new Set();
  for (const p of plans) for (const d of p.planned) willHave.add(d);
  // A folder with a hand-written index keeps it; links to it still resolve.
  const willIndex = (d) => willHave.has(d) || indexOwner(join(d, "index.md")) === "hand";
  const results = [];
  for (const plan of plans) {
    for (const dir of plan.planned) {
      const indexPath = join(dir, "index.md");
      const owner = indexOwner(indexPath);
      if (owner === "hand") { results.push({ path: indexPath, status: "refused" }); continue; }
      const content = buildIndexContent(dir, { rootForTitle: plan.root, willIndex });
      const next = content.endsWith("\n") ? content : content + "\n";
      let current = null;
      if (owner) { try { current = readFileSync(indexPath, "utf8"); } catch { /* treat as stale */ } }
      if (current === next) { results.push({ path: indexPath, status: write ? "unchanged" : "ok" }); continue; }
      if (write) { writeFileSync(indexPath, next); results.push({ path: indexPath, status: "written", legacy: owner === "legacy" }); }
      else results.push({ path: indexPath, status: owner ? "stale" : "missing" });
    }
    for (const orphan of plan.orphans) {
      if (write) { unlinkSync(orphan); results.push({ path: orphan, status: "deleted" }); }
      else results.push({ path: orphan, status: "orphaned" });
    }
  }
  if (catalog) {
    catalogWs = catalog.ws;
    const rows = catalogRows(catalog.ws, bundles, willHave);
    const next = rows.map((r) => JSON.stringify(r)).join("\n") + "\n";
    let current = null;
    try { current = readFileSync(catalog.path, "utf8"); } catch { /* none yet */ }
    let status = current === next ? (write ? "unchanged" : "ok") : write ? "written" : current === null ? "missing" : "stale";
    if (write && status === "written") {
      fs.mkdirSync(dirname(catalog.path), { recursive: true });
      writeFileSync(catalog.path, next);
    }
    results.push({ path: catalog.path, status, catalog: true });
    results.coverage = frontmatterCoverage(rows);
  }
  return results;
}

// Public API kept for callers: recursive rebuild of one bundle root.
export function reindexTree(rootPath) {
  return processBundles([{ root: rootPath, shallow: false }], { write: true });
}

export function checkTree(rootPath) {
  return processBundles([{ root: rootPath, shallow: false }], { write: false });
}

// ---------------------------------------------------------------------------
// CLI
//   node okf-index.mjs --workspace <workspace-root>            rebuild every index in the workspace
//   node okf-index.mjs <dir> [--recursive]                     rebuild one bundle (dir and everything below)
//   node okf-index.mjs <dir> --shallow                         rebuild only <dir>/index.md
//   node okf-index.mjs --check --workspace <workspace-root>    read-only JSON report
//   node okf-index.mjs --check <bundle-root>...                read-only JSON report for those bundles
//   node okf-index.mjs --self-test                             fixture checks in a temp git workspace

// Builds a small workspace in a temp git repo and checks every rule above. Prints one JSON line.
function selfTest() {
  const { mkdtempSync, mkdirSync, rmSync } = fs;
  const tmp = mkdtempSync(join(process.env.TMPDIR || "/tmp", "okf-index-selftest-"));
  const ws = join(tmp, "workspace");
  const put = (rel, body = "x") => { const p = join(ws, rel); mkdirSync(dirname(p), { recursive: true }); writeFileSync(p, body); };
  const read = (rel) => (existsSync(join(ws, rel)) ? readFileSync(join(ws, rel), "utf8") : null);
  const checks = {};
  try {
    spawnSync("git", ["init", "-q"], { cwd: tmp });
    writeFileSync(join(tmp, ".gitignore"), "local-only/\n*.mp3\n");
    put("4-Resources/sounds/README.md", "---\ntype: readme\ndescription: Sound files.\n---\n");
    put("4-Resources/sounds/sfx/dog/bark.mp3", "1234");
    put("4-Resources/sounds/sfx/dog/whine.wav", "12");
    put("4-Resources/sounds/sfx/dog/index.md", `${GEN_MARKER} stale -->\n`);
    for (let z = 0; z < 3; z++) for (let x = 0; x < 12; x++) put(`4-Resources/maps/tiles/${z}/${x}/0.png`);
    put("4-Resources/maps/tiles/0/index.md", `${GEN_MARKER} stale -->\n`);
    put("4-Resources/maps/places.json", "{}");
    put("4-Resources/maps/_archive/old/index.md", `${GEN_MARKER} stale -->\n`);
    put("4-Resources/maps/_archive/old/route.json", "{}");
    put("4-Resources/maps/local-only/cache/index.md", `${GEN_MARKER} stale -->\n`);
    put("4-Resources/maps/local-only/cache/a.bin");
    put("4-Resources/legacy/notes.md", "# Notes\n");
    put("4-Resources/legacy/sub/a.md", "# A\n");
    put("4-Resources/legacy/index.md", "# legacy\n\n* [Notes](notes.md) - \n* [sub/](sub/) - 1 concept(s)\n");
    put("4-Resources/mine/index.md", "# My own index\n\nWritten by a person.\n");
    put("4-Resources/mine/a.md", "# A\n");
    put("4-Resources/repo-holder/app/.git/HEAD", "ref");
    put("4-Resources/repo-holder/app/readme.md", "# app\n");
    put("0-Inbox/drop/file.png");
    put("1-Projects/VID-2026-10-demo/AGENTS.md", "---\nparent_hq: content-creation\n---\n# Demo\n");
    put("1-Projects/VID-2026-10-demo/content-manifest.yaml", "format: \"youtube-short\"\n");
    put("1-Projects/VID-2026-10-demo/publish/social/post.md", "---\ntype: social-draft\ndescription: A post about dogs.\ntags:\n  - Pixel\n  - dogs\n---\n# Post\n");
    put("4-Resources/maps/local-only/secret.md", "# hidden\n");
    put("4-Resources/maps/_archive/old/notes.md", "# Old notes\n");
    const catalog = { ws, path: join(tmp, ".state/okf/catalog.jsonl") };

    const first = processBundles(workspaceBundles(ws), { write: true, catalog });
    const rows = (read("../.state/okf/catalog.jsonl") || "").split("\n").filter(Boolean).map((l) => JSON.parse(l));
    const post = rows.find((r) => r.path.endsWith("publish/social/post.md")) || {};
    checks.catalog_block_list_tags = JSON.stringify(post.tags) === JSON.stringify(["pixel", "dogs"]);
    checks.catalog_derived_tags = ["project", "vid-2026-10-demo", "youtube-short", "content-creation", "publish", "social"].every((t) => (post.derived_tags || []).includes(t));
    checks.catalog_points_to_folder_index = post.folder_index === "1-Projects/VID-2026-10-demo/publish/social/index.md";
    checks.catalog_includes_parked = rows.some((r) => r.path.endsWith("_archive/old/notes.md") && r.parked);
    checks.catalog_skips_ignored = !rows.some((r) => r.path.includes("local-only"));
    checks.index_shows_tags = /\| pixel, dogs \|/.test(read("1-Projects/VID-2026-10-demo/publish/social/index.md") || "");
    const sounds = read("4-Resources/sounds/sfx/index.md") || "";
    checks.media_counts_in_parent = /\[`dog\/`\]\(dog\/\) — 2 files \(mp3 1, wav 1\)/.test(sounds);
    checks.media_leaf_gets_no_index = read("4-Resources/sounds/sfx/dog/index.md") === null;
    checks.data_tree_summarised = /Data folder: 36 files/.test(read("4-Resources/maps/tiles/index.md") || "");
    checks.data_tree_inner_index_deleted = read("4-Resources/maps/tiles/0/index.md") === null;
    const maps = read("4-Resources/maps/index.md") || "";
    checks.other_files_listed = /\[`places.json`\]\(places.json\) \| data · json \| 2 B/.test(maps);
    checks.parked_listed_not_indexed = /Parked folders/.test(maps) && read("4-Resources/maps/_archive/old/index.md") === null;
    checks.ignored_folder_local_only = /`local-only\/` — 1 note · 1 other file/.test(maps) && read("4-Resources/maps/local-only/cache/index.md") === null;
    checks.ignored_file_marked = /bark\.mp3/.test(sounds) === false && /local only/.test(read("4-Resources/sounds/index.md") || "") === false;
    checks.legacy_taken_over = (read("4-Resources/legacy/index.md") || "").startsWith(GEN_MARKER)
      && first.some((r) => r.status === "written" && r.legacy);
    checks.hand_written_refused = (read("4-Resources/mine/index.md") || "").startsWith("# My own index")
      && first.some((r) => r.status === "refused");
    checks.repo_listed_not_indexed = /Repositories/.test(read("4-Resources/repo-holder/index.md") || "")
      && read("4-Resources/repo-holder/app/index.md") === null;
    checks.bucket_root_shallow = /\[`sounds\/`\]/.test(read("4-Resources/index.md") || "")
      && /drop\//.test(read("0-Inbox/index.md") || "") && read("0-Inbox/drop/index.md") === null;
    const second = processBundles(workspaceBundles(ws), { write: true, catalog });
    checks.idempotent = second.every((r) => r.status === "unchanged" || r.status === "refused");
    put("4-Resources/sounds/sfx/dog/growl.wav", "1");
    const after = processBundles(workspaceBundles(ws), { write: false });
    checks.media_change_makes_parent_stale = after.some((r) => r.status === "stale" && r.path.endsWith("sfx/index.md"));
  } finally {
    if (process.env.OKF_SELFTEST_KEEP) process.stderr.write(`kept ${tmp}\n`); else rmSync(tmp, { recursive: true, force: true });
  }
  const failed = Object.keys(checks).filter((k) => !checks[k]);
  process.stdout.write(JSON.stringify({ passed: failed.length === 0, checks, failed }) + "\n");
  process.exit(failed.length ? 1 : 0);
}

export function main(args) {
  if (args.includes("--self-test")) selfTest();
  const wsAt = args.indexOf("--workspace");
  const workspace = wsAt !== -1 ? args[wsAt + 1] : null;
  const positional = args.filter((a, i) => !a.startsWith("-") && !(wsAt !== -1 && i === wsAt + 1));
  if (wsAt !== -1 && !workspace) { process.stderr.write("--workspace needs a path\n"); process.exit(2); }

  let bundles;
  // The catalog is machine state: <repo>/.state/okf/catalog.jsonl, beside the workspace folder (git-ignored).
  const catalog = workspace ? { ws: resolve(workspace), path: join(dirname(resolve(workspace)), ".state/okf/catalog.jsonl") } : null;
  if (workspace) bundles = workspaceBundles(resolve(workspace));
  else if (positional.length) bundles = positional.map((p) => ({ root: resolve(p), shallow: args.includes("--shallow") }));
  else {
    process.stderr.write("usage: node okf-index.mjs (--workspace <root> | <dir>...) [--check] [--shallow]\n");
    process.exit(2);
  }
  for (const b of bundles) {
    if (!isDir(b.root)) { process.stderr.write(`reindex: not a directory: ${b.root}\n`); process.exit(1); }
  }

  const cwd = process.cwd();
  const rel = (p) => relative(cwd, p) || ".";
  if (args.includes("--check")) {
    const all = processBundles(bundles, { write: false, catalog });
    const idx = all.filter((r) => !r.catalog);
    const pick = (s) => idx.filter((r) => r.status === s).map((r) => rel(r.path));
    const cat = all.find((r) => r.catalog);
    process.stdout.write(JSON.stringify({
      checked: idx.filter((r) => ["ok", "stale", "missing"].includes(r.status)).length,
      stale: pick("stale"), missing: pick("missing"), orphaned: pick("orphaned"), hand_written: pick("refused"),
      ...(cat ? { catalog: { path: rel(cat.path), status: cat.status }, frontmatter: all.coverage } : {}),
    }) + "\n");
    process.exit(0);
  }

  const out = processBundles(bundles, { write: true, catalog });
  for (const r of out) {
    if (r.catalog) { if (r.status === "written") process.stdout.write(`catalog\t${rel(r.path)}\n`); continue; }
    if (r.status === "written" || r.status === "refused" || r.status === "deleted") {
      process.stdout.write(`${r.status}${r.legacy ? " (replaced old-format index)" : ""}\t${rel(r.path)}\n`);
    }
  }
  const n = (s) => out.filter((r) => r.status === s).length;
  process.stdout.write(`done: ${n("written")} written, ${n("unchanged")} unchanged, ${n("deleted")} deleted (orphaned), ${n("refused")} refused (hand-written, left alone)\n`);
}

if (process.argv[1] && existsSync(process.argv[1]) && fileURLToPath(import.meta.url) === fs.realpathSync(process.argv[1])) {
  main(process.argv.slice(2));
}
