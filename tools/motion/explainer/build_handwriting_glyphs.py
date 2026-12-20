"""Compile the kit's Architects Daughter outlines and hand-traced pen guides.

Run with fonttools and brotli available in the checkout Python environment:
    python -m tools.motion.explainer.build_handwriting_glyphs
"""

import json
from pathlib import Path

try:
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.svgLib.path import parse_path
    from fontTools.ttLib import TTFont
except ImportError:  # pragma: no cover - optional [motion] extra
    BoundsPen = SVGPathPen = TransformPen = parse_path = TTFont = None

ASSETS = Path(__file__).resolve().parent / "assets/sketchnote-9x16-kit/page-assets"

# Ordered centerlines traced against the font's ink bounds, on a 0–100 grid
# (y down). Each M starts a new pen stroke. I/1 are unbarred in this face.
GUIDES = {
    "A": "M5 94 Q24 68 44 8 M44 8 Q52 3 63 31 Q78 64 94 94 M22 62 Q61 50 93 51",
    "B": "M9 9 Q6 55 12 93 M4 7 C40 -2 70 10 70 24 Q64 39 12 49 C148 32 104 100 12 94",
    "C": "M68 10 C53 -17 9 20 6 59 C-2 105 53 111 94 69",
    "D": "M6 7 L8 94 M9 11 C38 -2 93 4 94 36 C100 60 45 99 8 94",
    "E": "M8 6 L7 94 M9 7 L79 6 M8 57 L79 50 M7 94 L94 89",
    "F": "M6 5 Q17 58 13 95 M11 17 Q60 8 94 7 M5 69 Q40 55 87 47",
    "G": "M66 4 C40 -5 5 32 6 66 C6 96 39 99 75 67 M33 43 Q67 34 94 33 M80 35 L76 95",
    "H": "M16 10 Q9 61 15 93 M82 5 Q78 68 91 92 M6 57 Q37 50 82 49",
    "I": "M58 6 Q46 50 54 94",
    "J": "M89 5 C94 61 91 86 72 94 Q26 101 6 69",
    "K": "M13 6 L7 94 M90 16 L13 52 Q45 67 93 93",
    "L": "M10 5 L8 94 L93 94",
    "M": "M7 92 Q9 43 16 9 Q20 0 50 74 Q71 24 80 13 Q87 7 94 94",
    "N": "M7 94 L11 9 Q52 45 89 92 Q94 68 94 6",
    "O": "M62 7 C32 -6 7 15 6 49 C2 81 16 94 46 94 C75 96 93 73 95 47 C98 24 79 8 62 7",
    "P": "M9 94 Q3 58 10 25 C18 -6 91 2 94 23 C99 42 42 58 10 54",
    "Q": "M63 7 C33 -4 13 15 7 48 C-1 75 13 94 40 93 C78 91 93 65 91 36 Q88 11 63 7 M49 54 Q78 79 95 89",
    "R": "M7 7 L9 93 M10 27 C7 4 64 -3 79 13 Q100 26 14 45 M15 47 Q60 69 93 96",
    "S": "M86 6 C49 9 14 20 12 34 C6 40 86 52 93 63 C101 79 22 112 6 82",
    "T": "M6 6 Q58 15 94 7 M44 13 L37 94",
    "U": "M15 12 C12 36 -1 64 12 81 C26 103 71 93 88 63 M92 6 L91 94",
    "V": "M6 20 Q32 69 47 94 Q70 53 94 6",
    "W": "M6 24 L30 91 L52 30 L82 91 Q91 54 96 5",
    "X": "M7 11 Q43 48 93 94 M92 5 L12 91",
    "Y": "M6 13 Q24 13 63 52 M94 5 Q75 24 64 52 L41 94",
    "Z": "M6 11 L71 5 L8 92 Q34 98 94 91",
    "0": "M61 6 C38 -2 19 17 10 45 C-6 81 12 96 41 96 C76 95 94 75 96 48 C97 21 81 7 61 6",
    "1": "M56 6 L43 94",
    "2": "M7 24 C65 -22 83 20 33 75 L12 94 Q53 93 92 78",
    "3": "M6 15 C32 8 68 -1 84 8 C105 22 66 36 22 55 C128 17 103 82 34 95",
    "4": "M47 6 Q23 27 6 59 L94 54 M51 9 Q60 47 55 94",
    "5": "M10 24 L92 6 M10 8 L6 54 Q53 39 65 62 C79 82 45 98 20 94",
    "6": "M59 5 C32 3 10 28 7 51 C1 70 16 96 42 94 C77 97 101 65 92 56 Q83 43 34 89",
    "7": "M5 13 Q54 14 93 6 Q53 52 54 95",
    "8": "M67 6 C19 2 2 35 24 45 C47 54 94 33 88 17 Q84 6 67 6 M56 39 C116 40 101 95 48 96 C2 100 -14 70 34 49",
    "9": "M88 20 C81 -3 37 -1 17 19 C-18 52 39 55 91 39 M88 20 C113 55 74 83 45 94",
    ".": "M50 50 L51 50",
    ",": "M74 10 L20 89",
    "!": "M50 8 L36 69 M49 94 L51 94",
    "?": "M8 10 C52 -1 85 7 93 16 C105 29 66 40 30 55 Q47 60 64 60 M53 94 L55 94",
    "-": "M20 62 L81 32",
    "–": "M6 50 L94 50",
    "—": "M6 50 L94 50",
    ":": "M29 13 L31 13 M68 88 L70 88",
    "'": "M74 10 L20 89",
    "’": "M74 10 L20 89",
    "+": "M45 6 L53 94 M6 54 Q44 41 94 40",
    "/": "M95 5 L5 95",
    "&": "M92 90 C70 103 0 50 27 12 C40 -10 61 5 40 45 L8 90 Q45 116 95 59",
    "%": "M23 10 C-3 -4 -3 28 23 28 C44 29 40 12 23 10 M84 5 L10 95 M77 70 C54 70 60 96 81 92 C105 95 98 70 77 70",
    "(": "M85 5 Q47 14 18 48 Q4 63 51 95",
    ")": "M9 5 C59 16 90 36 88 56 Q83 76 39 95",
}


def glyph_data(font):
    glyphs = font.getGlyphSet()
    chars = font.getBestCmap()
    em = font["head"].unitsPerEm

    def path_pen():
        return SVGPathPen(glyphs, ntos=lambda value: f"{value:.2f}".rstrip("0").rstrip("."))

    data = {}
    for char, guide in GUIDES.items():
        glyph = glyphs[chars[ord(char)]]
        bounds = BoundsPen(glyphs)
        glyph.draw(bounds)
        x0, y0, x1, y1 = bounds.bounds

        outline = path_pen()
        glyph.draw(TransformPen(outline, (1, 0, 0, -1, 0, 0)))

        strokes = []
        for stroke in guide.split("M")[1:]:
            path = path_pen()
            parse_path("M" + stroke, TransformPen(path, ((x1 - x0) / 100, 0, 0, (y1 - y0) / 100, x0, -y1)))
            strokes.append(path.getCommands())
        data[char] = {"advance": glyph.width, "outline": outline.getCommands(), "strokes": strokes}

    return {"em": em, "space": glyphs[chars[ord(" ")]].width, "glyphs": data}


def main():
    if TTFont is None:
        raise RuntimeError("fonttools is required for build_handwriting_glyphs (install: pip install 'content-studio[motion]')")
    with TTFont(ASSETS / "vendor/ArchitectsDaughter.woff2") as font:
        data = glyph_data(font)
    glyphs = ",\n".join(
        f"  {json.dumps(char, ensure_ascii=False)}: {json.dumps(value, separators=(',', ':'))}"
        for char, value in data["glyphs"].items()
    )
    (ASSETS / "handwriting-glyphs.js").write_text(
        "// Generated by tools.motion.explainer.build_handwriting_glyphs from the kit font (vendor/OFL.txt).\n"
        f"window.SK_HANDWRITING = {{em:{data['em']},space:{data['space']},glyphs:{{\n{glyphs}\n}}}};\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
