#!/usr/bin/env node
// Build the Mochi Icons kit (workspace/4-Resources/icon-kits/mochi-icons) from the
// mochi-icons npm package (MIT, React components) as plain SVG files that
// HyperFrames, Remotion, Resolve and thumbnails can all use.
//
// Usage:
//   B=$(mktemp -d) && (cd "$B" && npm init -y >/dev/null && \
//     npm install --ignore-scripts mochi-icons@<version> react@19 react-dom@19)
//   node build_mochi_icon_kit.mjs <build-dir> <kit-dir>
//
// Writes, per icon, svg/<slug>.svg (original palette, viewBox 0 0 24 24) and
// manifest.json (name, slug, file, sha256, package version, license).
// PNGs and the contact sheet: render_icon_kit_pngs.py <kit-dir>.
import { createRequire } from "node:module";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [buildDir, kitDir] = process.argv.slice(2);
if (!buildDir || !kitDir) {
  console.error("usage: build_mochi_icon_kit.mjs <build-dir> <kit-dir>");
  process.exit(2);
}
const require = createRequire(path.join(path.resolve(buildDir), "package.json"));
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const pkgDir = path.join(path.resolve(buildDir), "node_modules", "mochi-icons");
const pkg = JSON.parse(fs.readFileSync(path.join(pkgDir, "package.json"), "utf8"));
const meta = JSON.parse(fs.readFileSync(path.join(pkgDir, "dist/metadata.json"), "utf8"));
const icons = await import(pathToFileURL(path.join(pkgDir, "dist/index.js")).href);

const svgDir = path.join(kitDir, "svg");
fs.mkdirSync(svgDir, { recursive: true });
const out = [];
for (const icon of meta.icons) {
  const Component = icons[icon.name];
  if (!Component) throw new Error(`missing export ${icon.name}`);
  let svg = renderToStaticMarkup(React.createElement(Component, { size: 24 }));
  // React ids look like mochi-_R_1_-; make them stable and unique per file.
  svg = svg.replace(/mochi-[A-Za-z0-9_-]*?-(?=[A-Za-z])/g, `mochi-${icon.slug}-`);
  const file = `svg/${icon.slug}.svg`;
  fs.writeFileSync(path.join(kitDir, file), svg + "\n");
  out.push({
    name: icon.name.replace(/Icon$/, ""),
    slug: icon.slug,
    variant: icon.variant,
    file,
    sha256: createHash("sha256").update(svg + "\n").digest("hex"),
  });
}
const manifest = {
  source: `npm:${pkg.name}@${pkg.version}`,
  homepage: pkg.homepage,
  license: `${pkg.license} (see LICENSE). Free for commercial and video use; keep the LICENSE file with the kit.`,
  craft: meta.defaultCraft,
  count: out.length,
  icons: out,
};
fs.writeFileSync(path.join(kitDir, "manifest.json"), JSON.stringify(manifest, null, 2) + "\n");
fs.copyFileSync(path.join(pkgDir, "LICENSE"), path.join(kitDir, "LICENSE"));
console.log(`${out.length} icons -> ${kitDir}`);
