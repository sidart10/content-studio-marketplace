#!/usr/bin/env python3
"""Checks made from Sid's repeated corrections (ticket #47): each one catches the mistake that prompted it and stays
quiet on his approved work. Standard library only (presenter_voice.py runs on system Python). Each check is called by the
stage that owns it, before Sid sees the result:

  word_cards      make-motion-graphics  `mmg.py check` (text audit)        no-red-text-cards
  title_subject   package-video         `validate_episode --stage packaging` title-names-the-subject
  cover_colours   social-derivatives    `face_cover.py build`               thumbnail-colour-pair
  cover_face      social-derivatives    `face_cover.py build`               short-covers-need-face
  no_drawers      design-video-thumbnail `check_thumbnail.py --spec`,       no-filing-cabinet-thumbnails
                                        `face_cover.py build`
  voice_source    narration             `voice_qa.py` (every narration folder) professional-voice-only
  names           narration             `presenter_voice.py` before it renders   clone-says-names-badly

Every check returns a list of findings: {"check", "level": "fail"|"warn", "code", "message", "sid_said"}.
A fail blocks the stage; a warn is listed for the reviewer (for names: listen to these in the take).

  python3 -m tools.review.corrections words --text-file lines.txt     # names check on narration text
  python3 -m tools.review.corrections voice <narration-dir> [...]     # voice source of rendered chunks
  python3 -m tools.review.corrections cards <build/index.html> --pack documentary-v0-9x16
  python3 -m tools.review.corrections drawers <concept.yaml|spec.json> [...]
  python3 -m tools.review.corrections colours --field '#2A1C12' --pop '#4FB3E8'
  python3 -m tools.review.corrections title "<title>" --subject DeepMind --subject 'Demis Hassabis' --side 'Peter Thiel'
Exit 1 when any finding is a fail. Tests: python3 -m tools.testing.corrections.run_fixture
"""
from __future__ import annotations

import argparse
import colorsys
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

def _presenter_dir() -> Path:
    from tools.shared.workspace_layout import resolve_layout

    return resolve_layout().presenter_profile_path.parent


def __getattr__(name: str):
    if name == "PRESETS":
        from tools.shared.workspace_layout import resolve_layout

        return resolve_layout().voice_presets_path
    if name == "LEXICON":
        return _presenter_dir() / "name-lexicon.json"
    if name == "ROOT":
        from tools.shared.workspace_layout import resolve_layout

        layout = resolve_layout()
        return layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root
    raise AttributeError(name)


def finding(check, level, code, message, sid_said=""):
    return {"check": check, "level": level, "code": code, "message": message, "sid_said": sid_said}


def failed(findings):
    return any(f["level"] == "fail" for f in findings)


# ---------- word cards (no-red-text-cards, 2026-11-17) ----------

CARDS_SAID = ("I don't like these red flashing cards... all of these burnt texts with the red look awful "
              "(Sid, 2026-11-17, How the AI race started Part 2 rough v02)")
COLLAGE_PACKS = re.compile(r"documentary|collage|archive", re.I)
BORDER_RE = re.compile(r"border(?:-(?:top|bottom|left|right))?\s*:\s*([0-9.]+)px\s+(?:solid|double)\s+([^;}\"]+)", re.I)
NOT_A_WORD = re.compile(r"^(?:part\s*)?[\d\s.,:%~+x×–-]+$|\b(?:19|20)\d\d\b|^(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", re.I)


def _red(colour: str) -> bool:
    """A red or brick frame (the rejected cards were #B3352C): hue within 20 degrees of red, saturated, not dark."""
    m = re.search(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", colour)
    if m:
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    else:
        m = re.search(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", colour)
        if not m:
            return bool(re.search(r"\b(red|crimson|firebrick|brown)\b", colour, re.I))
        r, g, b = (int(x) / 255 for x in m.groups())
    hh, s, v = colorsys.rgb_to_hsv(r, g, b)
    return (hh * 360 <= 20 or hh * 360 >= 340) and s >= 0.45 and v >= 0.35


def _framed(style: str, colours: dict | None = None) -> bool:
    """A solid red border of 3 px or more (a framed card, not a hairline). CSS variables resolve from :root."""
    for w, col in BORDER_RE.findall(style or ""):
        v = re.search(r"var\((--[\w-]+)\)", col)
        col = (colours or {}).get(v.group(1), col) if v else col
        if float(w) >= 3 and _red(col):
            return True
    return False


def _css_border_classes(css: str) -> set[str]:
    """Classes whose own rule draws a red frame."""
    out = set()
    colours = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;}]+)", css))
    for sel, body in re.findall(r"([^{}]+)\{([^}]*)\}", css):
        if _framed(body, colours):
            for part in sel.split(","):
                last = part.strip().split()[-1] if part.strip() else ""
                out.update(re.findall(r"\.([A-Za-z0-9_-]+)", last))
    return out


class _Tree(HTMLParser):
    VOID = {"img", "br", "hr", "meta", "link", "input", "source", "col", "area", "base", "embed", "param", "track", "wbr"}

    def __init__(self, framed):
        super().__init__(convert_charrefs=True)
        self.framed, self.stack, self.css, self.in_style, self.hits = framed, [], [], False, []
        self.label_depth = None
        self.label_text = []
        self.label_framed = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "style":
            self.in_style = True
        if tag in self.VOID:
            return
        classes = set((a.get("class") or "").split())
        frame = bool(classes & self.framed) or _framed(a.get("style") or "")
        self.stack.append((tag, frame))
        if a.get("data-role") == "label" and self.label_depth is None:
            self.label_depth = len(self.stack)
            self.label_text = []
            self.label_framed = any(f for _, f in self.stack)

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False
        if tag in self.VOID or not self.stack:
            return
        if self.label_depth is not None and len(self.stack) == self.label_depth:
            text = " ".join(" ".join(self.label_text).split())
            if self.label_framed and text and not NOT_A_WORD.search(text):
                self.hits.append(text)
            self.label_depth = None
        self.stack.pop()

    def handle_data(self, data):
        if self.in_style:
            self.css.append(data)
        elif self.label_depth is not None:
            self.label_text.append(data)


def word_cards(html: str, pack: str = "") -> list[dict]:
    """A word in a red-framed card standing in for an idea (the rejected Part 2 AI / WORLD WAR / ASTEROID / COLLAPSE
    cards). Collage and documentary packs show the idea as a picture; numbers, dates and part markers in a frame are
    fine, as are frames in other colours (approved series fans, UI chips). A red-framed stamp with a word ("NOT
    PUBLIC", "NO TOOL") counts as a word card too (Sid 2026-11-18: "Yes, keep flagging")."""
    if pack and not COLLAGE_PACKS.search(pack):
        return []
    css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S | re.I))
    t = _Tree(_css_border_classes(css))
    t.feed(html)
    return [finding("word_cards", "fail", "word_card",
                    f'"{text}" is a word in a red-framed card: show the idea as a made or real picture '
                    "(shorts-profile.md Visuals, \"Don't (word cards)\")", CARDS_SAID) for text in t.hits]


# ---------- title names the subject (title-names-the-subject, 2026-11-17) ----------

TITLE_SAID = ("naa it is about about deepmind and demos (Sid, 2026-11-17, rejecting the Thiel titles for "
              "How the AI Race Started Part 1)")


def _names(title: str, names) -> list[str]:
    low = title.lower()
    out = []
    for n in names or []:
        parts = [n] + ([n.split()[-1]] if len(n.split()) > 1 else [])   # 'Peter Thiel' also matches "Thiel's"
        if any(re.search(r"\b" + re.escape(p.lower()) + r"\b", low) for p in parts):
            out.append(n)
    return out


def title_subject(title: str, subject, side) -> list[dict]:
    """A title that names a side character of the story and not its subject is about the wrong person.
    subject: the names the story is about (manifest story.subject); side: people who only open or pass through it
    (story.side). A title naming neither (a place, an event) passes."""
    if not title or not side:
        return []
    side_hit = _names(title, side)
    if side_hit and not _names(title, subject):
        return [finding("title_subject", "fail", "title_names_side_character",
                        f"{title!r} names {', '.join(side_hit)} (a side character) but not the subject "
                        f"({', '.join(subject or [])}): title the story by who it is about", TITLE_SAID)]
    return []


# ---------- cover colours (thumbnail-colour-pair, 2026-11-05 and 2026-11-17) ----------

COLOUR_SAID = ("not the blue color... this is not fitting the color theory we have for thunbnails "
               "(Sid, 2026-11-17, on the dark-brown field + blue pop DeepMind Part 1 cover)")
NAMED = {"black": "#000000", "navy": "#14284a", "teal": "#0f4c4c", "maroon": "#4a0e14", "gold": "#b67a0c",
         "brass": "#e3b565", "brown": "#3b2414", "white": "#ffffff", "yellow": "#f2c230", "amber": "#ffb000",
         "blue": "#2a5bd7", "cobalt blue": "#0047ab", "orange": "#f07a1a", "red": "#c0392b", "green": "#2e8b57"}


def _hsv(c: str):
    c = NAMED.get(c.strip().lower(), c.strip())
    m = re.fullmatch(r"#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", c)
    if not m:
        return None
    h = m.group(1)
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hh, s, v = colorsys.rgb_to_hsv(r, g, b)
    return hh * 360, s, v


def cover_colours(field: str, pop: str | None = None) -> list[dict]:
    """The deep field is never near-black or brown (the cool partner to Sid's warm skin: navy, teal; or a rich
    maroon or gold, as on the approved series covers). Hue gap 120-180 is face_cover's own pair check."""
    hsv = _hsv(field or "")
    if not hsv:
        return []
    h, s, v = hsv
    if v < 0.20:
        why = "near-black"
    elif 15 <= h <= 50 and v < 0.45 and s < 0.85:
        why = "brown"
    else:
        return []
    return [finding("cover_colours", "fail", "field_dark_or_brown",
                    f"field {field} is {why} (value {v:.2f}): use a deep cool field (navy, teal) or a rich one "
                    "(maroon, gold) with a warm pop (colour-theory.md)", COLOUR_SAID)]


# ---------- Sid's face on a cover (short-covers-need-face, 2026-11-14 / 2026-11-18) ----------

FACE_SAID = "Only likeness-ledger \"yes\" images of Sid appear in anything shown as usable (AGENTS.md)"


def cover_face(images: list[Path], verdict) -> list[dict]:
    """verdict(path) -> (label, key, how), tools.thumbnails.studio_lib.likeness_verdict. An image the ledger rates
    anything but "yes" fails; images the ledger doesn't know are not Sid as far as the check can tell."""
    out = []
    for p in images:
        label, key, how = verdict(str(p))
        if key and label != "yes":
            out.append(finding("cover_face", "fail", "likeness_not_yes",
                               f"{p.name} is likeness-ledger item {key} labelled {label!r} ({how}): only \"yes\" "
                               "images of Sid, or a frame of his twin from the Short", FACE_SAID))
    return out


# ---------- no drawers or filing cabinets (no-filing-cabinet-thumbnails, 2026-11-11) ----------

DRAWER_SAID = "the drawer thing is terrible lets remove that all together (Sid, 2026-11-11)"
DRAWER_RE = re.compile(r"\b(filing[- ]cabinets?|cabinets?|drawers?|card[- ]catalog(?:ue)?s?)\b", re.I)
NEGATION_RE = re.compile(r"\b(no|never|not|without|avoid|rejected|banned|don't|instead of)\b[^.;\n]{0,70}$", re.I)


def no_drawers(text: str, where: str = "") -> list[dict]:
    out = []
    for m in DRAWER_RE.finditer(text):
        before = text[max(0, m.start() - 90):m.start()]
        if NEGATION_RE.search(before):
            continue
        line = text[:m.start()].count("\n") + 1
        out.append(finding("no_drawers", "fail", "drawer_prop",
                           f"{where}:{line} uses {m.group(0)!r}: no filing cabinet, drawer or folder-in-a-drawer "
                           "in any thumbnail or cover", DRAWER_SAID))
    return out


# ---------- professional voice only (professional-voice-only, 2026-11-11 / 2026-11-17) ----------

VOICE_SAID = ("make sure to use my professional voice only not the quick outputs always never ever the quick ones "
              "(Sid, 2026-11-11); the heygen voice that is terrible (2026-11-17)")


def _presets_text() -> str:
    from tools.shared.workspace_layout import resolve_layout

    presets = resolve_layout().voice_presets_path
    return presets.read_text() if presets.is_file() else ""


def voice_config(text: str | None = None) -> dict:
    """The few voice-presets.yaml facts the check needs, read without PyYAML."""
    text = _presets_text() if text is None else text

    def block_val(block, key):
        m = re.search(rf"^{block}:\s*\n((?:[ \t]+.*\n?)*)", text, re.M)
        if not m:
            return None
        k = re.search(rf"^\s+{key}:\s*([^\s#]+)", m.group(1), re.M)
        return k.group(1).strip("'\"") if k else None

    retired, current = set(), None
    for line in text.splitlines():
        m = re.match(r"^  ([a-z0-9-]+):\s*$", line)
        if m:
            current = m.group(1)
        elif current and re.match(r"^\s+status:\s*retired", line):
            retired.add(current)
    return {"pvc": block_val("voice", "voice_id"), "heygen": block_val("heygen_voice", "voice_id"),
            "heygen_status": block_val("heygen_voice", "status"), "retired": retired}


def voice_source(d: Path, cfg: dict | None = None) -> list[dict]:
    """Every chunk in a narration folder must come from the ElevenLabs PVC: not HeyGen while it is rejected, not a
    retired preset (light-fast turbo, quick clones), not another voice id. A chunk with no provider in its record
    is from before 2026-11-18, when only ElevenLabs stitched reads wrote records: listed, not failed."""
    cfg = cfg or voice_config()
    out, legacy = [], 0
    chunks = sorted(d.glob("*.mp3")) + sorted(d.glob("*.wav"))
    for f in chunks:
        stem_preset = re.sub(r"^\d+-", "", f.stem)
        meta_p = f.with_suffix(".alignment.json")
        meta = {}
        if meta_p.is_file():
            try:
                meta = json.loads(meta_p.read_text())
            except (OSError, json.JSONDecodeError):
                meta = {}
        provider, vid, preset = meta.get("provider"), meta.get("voice_id"), meta.get("preset") or stem_preset
        if provider == "heygen" or (vid and vid == cfg.get("heygen")):
            if cfg.get("heygen_status") == "rejected":
                out.append(finding("voice_source", "fail", "heygen_voice",
                                   f"{f.name} is the HeyGen PVC ({preset}), rejected 2026-11-17: re-render the whole "
                                   "read on the ElevenLabs PVC", VOICE_SAID))
        elif vid and cfg.get("pvc") and vid != cfg["pvc"]:
            out.append(finding("voice_source", "fail", "not_pvc",
                               f"{f.name} was rendered on voice {vid}, not Sid's ElevenLabs PVC {cfg['pvc']}",
                               VOICE_SAID))
        elif preset in cfg.get("retired", set()):
            out.append(finding("voice_source", "fail", "retired_preset",
                               f"{f.name} uses retired preset {preset!r} (quick or turbo): professional voice only",
                               VOICE_SAID))
        elif provider is None:
            legacy += 1
    if legacy and not out:
        out.append(finding("voice_source", "warn", "no_provider_record",
                           f"{legacy} of {len(chunks)} chunks carry no provider record (renders from before "
                           "2026-11-18); their request ids are in ElevenLabs history"))
    return out


# ---------- names in a clone take (clone-says-names-badly, 2026-11-12 .. 2026-11-18) ----------

NAMES_SAID = ("honeslynin all videos i havet said this but we say demis incorrectly in all video (2026-11-17); "
              "we said his name betetr correctly orevious, nowits ust worse (2026-11-18, on 'Deh-miss')")


def lexicon(path: Path | None = None) -> dict:
    if path is None:
        path = _presenter_dir() / "name-lexicon.json"
    return json.loads(path.read_text()) if path.is_file() else {"names": []}


def names(text: str, lex: dict | None = None) -> list[dict]:
    """Before narration: a spelling Sid already heard go wrong fails; every listed name still in the text is a
    listen item for the take (whisper alone can't tell: it writes 'Yan Lekan' for good and bad takes, and spells
    'Cursor' right when Sid heard it said weirdly)."""
    lex = lex or lexicon()
    out = []
    for e in lex.get("names", []):
        for bad in e.get("rejected", []):
            for m in re.finditer(r"\b" + re.escape(bad["say"]) + r"\b", text):
                out.append(finding("names", "fail", "rejected_spelling",
                                   f"{m.group(0)!r} for {e['name']} was rejected ({bad['why']}): write "
                                   f"{e['say']!r} in the voice text", bad.get("sid_said") or NAMES_SAID))
        forms = [e["say"], e["name"]] + [r["say"] for r in e.get("rejected", [])] + e.get("also", [])
        if e.get("listen") and any(re.search(r"\b" + re.escape(f) + r"\b", text, re.I) for f in forms):
            out.append(finding("names", "warn", "listen_for_name",
                               f"{e['name']}: {e['listen']}"))
    return out


# ---------- CLI ----------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("words")
    w.add_argument("--text")
    w.add_argument("--text-file", type=Path)
    v = sub.add_parser("voice")
    v.add_argument("dirs", nargs="+", type=Path)
    c = sub.add_parser("cards")
    c.add_argument("html", type=Path)
    c.add_argument("--pack", default="")
    dr = sub.add_parser("drawers")
    dr.add_argument("files", nargs="+", type=Path)
    co = sub.add_parser("colours")
    co.add_argument("--field", required=True)
    co.add_argument("--pop")
    t = sub.add_parser("title")
    t.add_argument("title")
    t.add_argument("--subject", action="append", default=[])
    t.add_argument("--side", action="append", default=[])
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "words":
        fs = names(a.text if a.text is not None else a.text_file.read_text())
    elif a.cmd == "voice":
        fs = [f for d in a.dirs for f in voice_source(d)]
    elif a.cmd == "cards":
        fs = word_cards(a.html.read_text(), a.pack)
    elif a.cmd == "drawers":
        fs = [f for p in a.files for f in no_drawers(p.read_text(), str(p))]
    elif a.cmd == "colours":
        fs = cover_colours(a.field, a.pop)
    else:
        fs = title_subject(a.title, a.subject, a.side)
    if a.json:
        print(json.dumps(fs, indent=1))
    else:
        for f in fs:
            print(f"{f['level'].upper():5s} {f['code']}: {f['message']}")
        print("OVERALL", "FAIL" if failed(fs) else "PASS")
    return 1 if failed(fs) else 0


if __name__ == "__main__":
    sys.exit(main())
