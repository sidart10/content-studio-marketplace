"""One home for motion runtime versions and vendored files.

Older scripts pin HyperFrames 0.8.124 through npx; new recipes use the global CLI version below (518 renders on this Mac
by 2026-10-18). Old builders move to this constant only when their fixtures pass on it (plan Phase 2).
GSAP was loaded from VID-2026-07-claude-memory-video's asset folder by four tools; it now lives here.
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent
HF_VERSION = "0.8.150"
HF_CMD = ["npx", "--yes", f"hyperframes@{HF_VERSION}"]
_GSAP_FILENAME = "-".join(("gsap", "3.14.2.min.js"))
GSAP = HERE / "vendor" / _GSAP_FILENAME
# Extra canvas runtimes, loaded after GSAP by project.make(runtimes=...). See vendor/README.md for how each is
# driven frame-exactly (GSAP clock + hf-seek redraw) and what was tried and dropped (p5.brush, Anime.js).
RUNTIMES = {
    "pixi": ["pixi-8.22.0.min.js", "pixi-filters-6.1.5.js"],  # 2D WebGL with glow, glitch, displacement, bloom
    "orbs": ["thinking-orbs-0.3.2.engine.js"],  # nine dotted "AI is doing something" orbs (window.ThinkingOrbs)
}
FONTS = HERE / "fonts"
FONT_FILES = {
    "Inter": "Inter-Variable.ttf",
    "Newsreader": "Newsreader-Variable.ttf",
    "Source Serif 4": "SourceSerif4.ttf",
    "Source Serif 4 Italic": "SourceSerif4-Italic.ttf",
    "Lora": "Lora.ttf",
    "Lora Italic": "Lora-Italic.ttf",
    "Fraunces": "Fraunces.ttf",
    "Nunito": "Nunito.ttf",
    "Atkinson Hyperlegible": "AtkinsonHyperlegible-Regular.ttf",
    "Plus Jakarta Sans": "PlusJakartaSans-Variable.ttf",  # Sid's name face (DESIGN.md profile identity, 2026-10-18)
    "JetBrains Mono": "JetBrainsMono-Variable.ttf",  # HUD and timecode labels
    "Anton": "Anton-Regular.ttf",  # heavy condensed caps (collage-explainer type, Rituraj Das study 2026-10-22)
    "Barlow Condensed Italic": "BarlowCondensed-Italic.ttf",
    "Barlow Condensed Light Italic": "BarlowCondensed-LightItalic.ttf",  # its small connector words
    "Instrument Serif": "InstrumentSerif-Regular.ttf",  # condensed high-contrast serif (Hex Creatives story-reel captions, 2026-10-22)
    "Instrument Serif Italic": "InstrumentSerif-Italic.ttf",
}
