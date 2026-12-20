# Third-Party Notices

Content Studio is licensed under the GNU Affero General Public License v3.0 (`AGPL-3.0-only`; see `LICENSE.md`).

## Bundled Third-Party Code & Assets

### 1. OpenMontage Cloud Provider Adapters (`tools/generation/vendor/openmontage/`) — GNU AGPLv3 (`AGPL-3.0-only`)

Adapted from **[OpenMontage](https://github.com/OpenMontageInc/OpenMontage)** (commit `e919f29169d0e62fb32cce6bf5da5cb031dff8ec`) under the GNU Affero General Public License v3.0 (`AGPL-3.0-only`). The full verbatim `LICENSE` and modification `NOTICE.md` are preserved beside the code inside `tools/generation/vendor/openmontage/`.

### 2. SIL Open Font License 1.1 (OFL-1.1) Fonts

Bundled font files are redistributed under the SIL Open Font License 1.1 with their verbatim `OFL-*.txt` / `OFL.txt` notices kept beside each font directory:

- **`tools/motion/runtime/fonts/`**: Anton, Atkinson Hyperlegible, Barlow Condensed, Fraunces, Instrument Serif, Inter, JetBrains Mono, Lora, Newsreader, Nunito, Plus Jakarta Sans, and Source Serif 4.
- **`tools/motion/explainer/assets/sketchnote-9x16-kit/page-assets/vendor/`**: Architects Daughter (`ArchitectsDaughter.woff2`, `OFL.txt`).

### 3. MIT-Licensed Bundled Motion Runtimes & Engines

- **PixiJS & pixi-filters** (`tools/motion/runtime/vendor/pixi-8.22.0.min.js`, `pixi-filters-6.1.5.js`) — MIT License. GPU 2D effects for deterministic canvas rendering.
- **thinking-orbs** (`tools/motion/runtime/vendor/thinking-orbs-0.3.2.engine.js`, `github.com/Jakubantalik/thinking-orbs`) — MIT License. Pure geometry animated dotted orb presets.
- **Lemo-Opuscar motion engine ports** (`tools/motion/runtime/engines/stick-explainer/`, `tools/motion/runtime/engines/transit-map/`) — MIT License (`github.com/lemomo-ai/lemo-opuscar`, commit `8ca0dd8`). Verbatim `LICENSE` files preserved beside each engine.

### 4. CC0-1.0 Sketchnote Starter Assets

- **`tools/motion/explainer/assets/sketchnote-9x16-kit/{sfx,objects}`** — Original first-party procedural WAV sound effects (FFmpeg `aevalsrc`) and neutral geometric RGBA PNG props (Pillow) dedicated to the public domain under **CC0-1.0**. See `CREDITS.md`, `sfx/sfx.json`, and `objects/objects.json` inside that folder.

### Explicitly Excluded (Not Vendored)

- **No GSAP (`gsap` minified scripts)** — GSAP is resolved at runtime from the creator's local environment or `node_modules` (see `tools/motion/runtime/gsap_resolver.py`).
- **No Remotion**, **no HeyGen sound effects**, **no Pixabay MP3s**, and **no personal creator media or PNGs** are bundled in this export.

## External / Referenced Open-Source Projects (Not Vendored)

The following MIT-licensed open-source projects inspired editorial, writing-hygiene, and review methods that are restated in our own words (with report-only phrase hygiene concepts reflected in `tools/writing/resources/social-lexicon.json`, `tools/writing/clean_text.py`, and `tools/writing/check_text.py`):

- **social-media-skills** by Frank Heijdenrijk (`github.com/social-media-skills/skills`) — MIT License.
- **humanizer** by Siqi Chen (`github.com/blader/humanizer`) — MIT License.
- **instagram-agent-skill** by Jake Schincariol (`github.com/Jakeschincariol/instagram-agent-skill`) — MIT License.
- **darwin-skill** (`github.com/alchaincyf/darwin-skill`) & **visual-explainer** (`github.com/nicobailon/visual-explainer`) — MIT License.

## External Runtime & Optional CLI Tools (Installed Separately)

Creators install these external runtimes independently on their own machines under each tool's respective license — none are bundled with Content Studio:

- **Python 3.11+**, **uv**, **FFmpeg / ffprobe**, **Node.js 22+**, **`hyperframes`** (invoked on demand via `npx --yes hyperframes`), **`whisper.cpp` (`whisper-cli`)**, **`yt-dlp`**, **ImageMagick (`magick`)**, and **ripgrep (`rg`)**.
- Optional macOS native vision acceleration uses **PyObjC** (`pyobjc-framework-vision`, `pyobjc-framework-quartz`) under the `[macos-vision]` extra; non-macOS systems fall back cleanly without Apple frameworks.
- Optional Wave 2 tools (not bundled here): **Blender 5.2+**, **Manim Community**, and **DaVinci Resolve Studio**.
