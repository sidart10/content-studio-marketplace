#!/usr/bin/env python3
"""Build an editorial-style Short (editorial-v1-9x16) as one HyperFrames composition from a scenes file.

    build_composition.py scenes.json --out <VID>/assets/motion/<short>/build [--check] [--window START END]

Each scene is a job (source, show, compare, change, structure, presenter) in one form. The builder owns the grammar
Sid approved on the Meta Muse Wonder Short (2026-10-13): centred layouts inside x 96-984, camera always moving,
rise-in and lift-out with blur, expo/power3 easing (no bounce), captions from the script in a dark pill whose bottom
sits at y 1580 (top at y 880 on splits). The scenes file owns the content: words, numbers, media, cue times.
This script is the source of truth for the look; styles/editorial-v1-9x16/tokens.json documents the same values.

scenes.json
  {"total_s": 45.70, "theme": {"accent": "#0866FF", "page_text": "#1c2b33"},
   "series": {"a": {"color": "#0866FF", "logo": "assets/meta.png"}, "b": {"color": "#D97757", "logo": "assets/claude.png"}},
   "captions": [[0.10, "First phrase"], [1.84, "next phrase"], [45.68, ""]],   # optional third value: top y override
   "caption_words": "../../audio/narration/timing.json",   # optional: word-by-word captions timed from the narration
   "scenes": [ {"id": "hook", "job": "show", "form": "footage", "start": 0, "end": 3.69, ...}, ... ]}

Forms and their fields (times are absolute timeline seconds; every scene takes "exit": false to skip its exit):
  footage     clips [{src, dur}] (video or still; their durations must fill the scene), versus {a:{text,logo,at},
              sign, sign_at, b:{...}}, kicker {text, at}, source {text, at}, credit "Video: X" (top line),
              credit_dark true (ink credit for light footage), credit_pill true (ink on a paper backing, for footage
              that moves between dark and light grounds), push 1.14,
              own_graphic "<reason>": the footage is our own rendered graphic that shows its sources on screen (a
              make-motion-graphics board with a source line on every real page); no credit line is drawn, the reason is
              required and kept in scenes.json
  headline    page {logo, name}, headline "Introducing *Muse Wonder* and ..." (*one or more words* = marked), date,
              change {from, to, at, strike_at, to_at}
  bars        title, sub, rows (max 3) [{label, src, values [a, b], labels ["79.0", "74.2"], at}], rows_at, max 100;
              series colours and logos from the top level
  rows        title, sub, rows (max 3) [{name, logo, score, at}] (at: the row lands on its word; default staggered
              from the scene start), focus {row, at, color}, pulses [{row, at}], source,
              kickers [{text, at}]: a big line under the rows on its word; each next kicker replaces the one before
  page-zoom   image (shown 1080 wide), highlights [{rect [x,y,w,h], at, dur}], zooms [{at, dur, focus [x,y,w,h] |
              scale,x,y, focus_y 760, drift {x, y, dur}}], chip {text, at, out}, source {text, at}
  cards-split video {src, dur}, cards (max 3) [{who, what, logo, at}], emphasis {card, at}
  presenter   video {src, dur}, push 1.10, chips [{text, logo, at, from "top"|"right"}],
              tag {text, sub, at, sub_at, lift_at}, fold_at (chips leave), exit_at (tag and chips whip out),
              cta {text, at, kind "comment"|"follow"} (presenter and talking-head): the spoken ask's on-screen pill, rising above the captions on
              its first word, in place of the caption (Shorts end with one by default; see write-short-script rule 20);
              until: when it leaves (a loop Short: before the final line, rule 39)
  talking-head  one continuous take with one effect per spoken line (the talking-head mode, 2026-10-18; library and
              rules: make-motion-graphics/references/effects/README.md). video {src, dur} (the take, muted),
              cutout {src} (transparent webm from `npx hyperframes remove-background`; needed by "behind" effects),
              head {top, chin, center_x} (head_track.py summary), hand_track (make-reactive-effects/scripts/hand_track.py file, for swarm), punches [{at, scale}] (hard punch-ins on both the
              take and the cutout), effects [{kind, at, out, ...}] in time order, never overlapping:
                type-on   text, label, speed (s per character, 0.035)
                strike    text, label, word_at, strike_at (behind the head)
                deck      label, cards (2-4) [{title, sub, at}]
                file-drop zone (zone title), files (1-3) [{name, at}], badge "3 memory files"
                giant     text, label, word_at (behind the head; a hold over 2.5 s drifts)
                ... 42 kinds in all, one module per family in scripts/th_effects/ (fields and status per kind:
                make-motion-graphics/references/effects/); compositing kinds (depth, walls, panels, motion) restage
                the take, swap the room behind the cut-out or play their own clips
              Every effect leaves at its "out" (default: just before the next effect); the last one holds to the end.

Picture forms (tiles, counter, icons, logo-wall, squeeze, race, checklist, stack) live in ed_forms.py with their fields;
they are mixed into Build and linted the same way (Sid 2026-10-22: editorial Shorts show pictures, not text cards).

A loop Short (the loop-shorts experiment, Sid 2026-10-22): top-level "loop": {"final_line_at": s} (default: the
last caption's start). Its last frame plays into its first, so lint requires the last scene's form to match the first,
the take's final punch scale to equal its opening scale, and any cta pill to leave (cta.until) by the final line; the
mix holds the bed to the end (mix_composition.py "loop": true) and verify_short_render.py --loop checks the join.

Rect values for highlights come from find_text_boxes.py (Apple Vision OCR), never from guessed character positions.
--check runs `npx hyperframes check` on the result, then check_layout.py (collisions and page-text coverage, measured
frame by frame in Chrome), check_motion.py, and the seek-order determinism proof (lib/motion/determinism.py seek_check:
the same moments seeked in three orders must give the same frame). Paths in the scenes file are relative to the build folder.
--self-test builds assets/fixtures/meta-v3.scenes.json (every form) against stub media and checks the lint and the
output for the bugs the 2026-10-13 review found; run it after any change to this file.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root

import argparse, difflib, html, json, re, shutil, subprocess, sys
from pathlib import Path

import tools.editing.editorial.th_effects as th_effects  # noqa: E402  talking-head effect modules (scripts/th_effects/)
import tools.editing.editorial.ed_forms as ed_forms  # noqa: E402  picture forms (tiles, counter, icons, logo-wall, squeeze, race, checklist, stack)

KIT = (Path(__file__).resolve().parent / "assets/kit")
MOTION_VENDOR = (engine_root() / "tools/motion/runtime/vendor")
from tools.motion.runtime.versions import RUNTIMES  # noqa: E402  {"pixi": [files], "orbs": [...]}
sys.path.insert(0, str(engine_root()))
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402
reexec_in_workspace_venv("PIL")  # rows text is measured with Pillow (row_sizes)
HF = "hyperframes@0.8.124"
JOBS = {"footage": "show", "headline": "change", "bars": "compare", "rows": "compare", "page-zoom": "source",
        "cards-split": "structure", "presenter": "presenter", "talking-head": "presenter"}
JOBS.update(ed_forms.JOBS)
SFX_DEFAULT = "ui-pop/blip-plock-pop-single--freesound-240566"  # mix_composition.py names: relative to sfx_dir, no .mp3  # soft landing hit (shorts-profile: soft hits only, sparse)
SFX_GAIN, SFX_GAP = -13, 6.0  # 9-14 dB under the voice; about one hit every 6 s at most (shorts-profile, 2026-10-19)
SFX_KINDS = ("strike", "giant", "stamp", "title-card", "logo-strike", "cover", "glitch-word")  # big moments only; a pop per card was "too much"
CAP_PILL_H, CAP_BOTTOM_MIN, CAP_BOTTOM_MAX = 70, 1580, 1690  # small caption pill: tucked under the chin, never over it
EFFECTS = th_effects.kinds()  # one module per family in scripts/th_effects/; a new module registers itself
OUT, IN = '"expo.out"', '"expo.in"'
VIDEO = re.compile(r"\.(mp4|mov|webm|m4v)$", re.I)
COLOR = re.compile(r"^(#[0-9a-fA-F]{3,8}|var\(--[a-z-]+\)|rgba?\([0-9., ]+\))$")
OCCLUDE = re.compile(r"<(div|span|mark|b|small|i|em|strong)(?=[\s>])")  # tags that may carry text in a behind layer
BAR_W = 690  # bar track width; a number past ~78% of it moves inside the bar so it never leaves the frame

CSS = """
@font-face { font-family: "Inter"; src: url("assets/vendor/Inter-Variable.ttf"); font-weight: 100 900; }
:root { --voice2: %(voice2)s; --accent-hi: color-mix(in srgb, var(--accent) 70%, #fff); --ink: #191714; --paper: #FAFAF8; --graphite: #6F685E; --accent: %(accent)s; --page-text: %(page_text)s; --a: %(a)s; --b: %(b)s; }
html, body { margin: 0; width: 1080px; height: 1920px; overflow: hidden; background: #000; font-family: "Inter", sans-serif; color: var(--ink); }
.scene { position: absolute; inset: 0; overflow: hidden; }
.wrap { position: absolute; inset: 0; overflow: hidden; transform-origin: 50% 40%; }
.paper { background: var(--paper); } .white { background: #fff; }
.full { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; object-fit: cover; }
.cx { position: absolute; left: 96px; width: 888px; text-align: center; }
.cbox { position: absolute; left: 0; right: 0; margin: 0 auto; width: fit-content; max-width: 888px; text-align: center; }
.shade { position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0) 38%, rgba(0,0,0,.78) 80%); }
.credit { top: 236px; color: rgba(255,255,255,.85); font-weight: 600; font-size: 28px; text-shadow: 0 1px 6px rgba(0,0,0,.5); }
.credit.dark { color: rgba(25,23,20,.72); text-shadow: none; }  /* light footage (Duet launch film's lavender, 2026-10-21) */
.credit.pill { color: #141414; background: rgba(251,250,246,.92); padding: 6px 12px; border-radius: 4px; text-shadow: none; }  /* footage that moves between dark and light grounds (documentary collage board, 2026-11-14) */
.chip { display: flex; align-items: center; gap: 16px; padding: 20px 26px; border-radius: 26px; background: rgba(255,255,255,.96); font-weight: 800; font-size: 42px; letter-spacing: -0.02em; white-space: nowrap; }
.chip img { height: 46px; }
.vs { position: absolute; left: 0; width: 1080px; top: 1150px; display: flex; align-items: center; justify-content: center; gap: 22px; }
.vs .sign { color: #fff; font-weight: 800; font-size: 72px; }
.kick { top: 1262px; color: #fff; font-weight: 800; font-size: 74px; letter-spacing: -0.035em; line-height: 1.02; }
.vsrc { top: 1428px; color: rgba(255,255,255,.8); font-weight: 600; font-size: 26px; }
.title { font-weight: 800; font-size: 76px; letter-spacing: -0.035em; line-height: 1.02; }
.sub { font-weight: 500; font-size: 32px; color: var(--graphite); }
.srcline { font-weight: 500; font-size: 30px; color: var(--graphite); }
.hp { position: absolute; inset: 0; }
.hp .nav { position: absolute; left: 0; width: 1080px; top: 330px; display: flex; align-items: center; justify-content: center; gap: 14px; }
.hp .nav img { height: 46px; } .hp .nav b { font-weight: 600; font-size: 40px; color: var(--page-text); }
.hp .h { position: absolute; left: 96px; width: 888px; top: 470px; text-align: center; font-weight: 600; font-size: 108px; line-height: 1.04; letter-spacing: -0.02em; color: var(--page-text); }
.hp .h .w { display: inline-block; opacity: 0; }
.hp .h .mw { background: linear-gradient(transparent 62%, color-mix(in srgb, var(--accent) 22%, transparent) 62%); }
.hp .date { top: 1130px; font-weight: 500; font-size: 40px; color: #65676b; }
.hp .tag { top: 1220px; padding: 26px 34px; background: var(--ink); border-radius: 22px; }
.hp .from { position: relative; display: inline-block; color: #cfcac2; font-weight: 700; font-size: 62px; letter-spacing: -0.02em; }
.hp .strike { position: absolute; left: -6px; top: 38px; height: 8px; width: calc(100% + 12px); background: #ff4b3a; border-radius: 4px; transform-origin: 0 50%; }
.hp .to { color: #fff; font-weight: 800; font-size: 92px; letter-spacing: -0.03em; }
.brow { position: absolute; left: 125px; width: 830px; }
.brow .lab { font-weight: 800; font-size: 54px; letter-spacing: -0.025em; }
.brow .src { font-weight: 500; font-size: 28px; color: var(--graphite); margin-top: 4px; }
.bar { position: relative; height: 62px; margin-top: 18px; }
.bar .fill { position: absolute; left: 150px; top: 0; height: 62px; width: 0; border-radius: 14px; }
.bar .who { position: absolute; left: 0; top: 10px; display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 30px; }
.bar .who img { height: 36px; }
.bar .num { position: absolute; top: 4px; font-weight: 800; font-size: 50px; font-variant-numeric: tabular-nums; }
.bar .num.in { color: #fff; }
.bar.a .fill { background: var(--a); } .bar.b .fill { background: var(--b); }
.row { position: absolute; left: 96px; width: 888px; height: 210px; border-radius: 30px; background: #fff; box-shadow: 0 18px 40px rgba(25,23,20,.08); border: 5px solid transparent; box-sizing: border-box; display: flex; align-items: center; gap: 28px; padding: 0 44px; }
.row img { flex: none; width: 80px; height: 80px; object-fit: contain; }
.row .nm { flex: 1 1 auto; min-width: 0; font-weight: 700; font-size: 58px; line-height: 1; letter-spacing: -0.02em; white-space: nowrap; }
.rkick { font-weight: 800; font-size: 72px; letter-spacing: -0.035em; line-height: 1.02; color: var(--ink); }
.rkick em { font-style: normal; color: color-mix(in srgb, var(--accent) 85%, #000); }
.row .sc { flex: none; font-weight: 800; font-size: 124px; line-height: 1; letter-spacing: -0.04em; font-variant-numeric: tabular-nums; white-space: nowrap; }
.rig { position: absolute; left: 0; top: 0; width: 1080px; transform-origin: 0 0; }
.rig > img { position: absolute; left: 0; top: 0; width: 1080px; }
.hl { position: absolute; background: color-mix(in srgb, var(--accent) 20%, transparent); border-radius: 8px; transform-origin: 0 50%; }
.zband { position: absolute; left: 0; top: 0; width: 1080px; height: 380px; box-sizing: border-box; padding: 0 96px 104px; display: flex; align-items: flex-end; justify-content: center; text-align: center; background: linear-gradient(180deg, #fff 0, #fff 276px, rgba(255,255,255,0) 380px); font-weight: 600; font-size: 26px; line-height: 1.25; color: var(--graphite); }
.pchip { top: 1240px; padding: 18px 28px; background: var(--ink); color: #fff; border-radius: 18px; font-weight: 800; font-size: 40px; }
.top960 { position: absolute; left: 0; top: 0; width: 1080px; height: 960px; overflow: hidden; }
.top960 video, .top960 img { position: absolute; left: 0; top: 0; width: 1080px; height: 960px; object-fit: cover; }
.bot960 { position: absolute; left: 0; top: 960px; width: 1080px; height: 960px; background: var(--paper); }
.card { position: absolute; top: 1040px; height: 520px; border-radius: 30px; background: #fff; box-shadow: 0 20px 44px rgba(25,23,20,.10); }
.card .who { position: absolute; left: 30px; top: 40px; font-weight: 600; font-size: 34px; color: var(--graphite); }
.card .what { position: absolute; left: 30px; right: 22px; top: 100px; font-weight: 800; font-size: 50px; letter-spacing: -0.03em; line-height: 1.04; }
.card img { position: absolute; left: 30px; bottom: 36px; height: 66px; }
.crow { position: absolute; left: 0; width: 1080px; top: 260px; display: flex; justify-content: center; gap: 18px; }
.ptag { top: 380px; padding: 18px 30px; background: var(--accent); color: #fff; border-radius: 22px; font-weight: 800; font-size: 54px; letter-spacing: -0.02em; }
.pcta { top: auto; bottom: 340px; display: flex; align-items: center; gap: 14px; padding: 18px 30px; background: rgba(255,255,255,.96); color: var(--ink); border-radius: 999px; font-weight: 800; font-size: 46px; letter-spacing: -0.02em; white-space: nowrap; box-shadow: 0 14px 34px rgba(0,0,0,.25); }
.pcta .ico { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 54px; height: 54px; border-radius: 50%; background: var(--accent); color: #fff; font-size: 34px; }
.ptag .psub { display: inline-block; margin-left: 10px; font-weight: 600; font-size: 34px; opacity: .9; }
.th-layer { position: absolute; inset: 0; }
.th-backdrop { filter: blur(90px) brightness(.42) saturate(.8); transform: scale(1.35); }
/* Sid 2026-10-19 on the mid-shot: the dark border "looks off... not centered and shaded correctly". The soft backdrop
   is the take's own full frame, lightly blurred and lined up with where it was, so the room carries on past the
   shrunk take in its own colours and light; 1.04 pushes the blur's dark fringe off the frame edges */
.th-backdrop.th-bd-soft { filter: blur(28px) brightness(.94); transform: scale(1.04); }
/* the take in a mid-shot: its edges feather into the backdrop (top and both sides; the bottom stays on the frame) */
.wrap.th-mid { -webkit-mask-image: linear-gradient(to right, transparent 0, #000 var(--fe, 0px), #000 calc(100% - var(--fe, 0px)), transparent 100%), linear-gradient(to bottom, transparent 0, #000 var(--fe, 0px), #000 100%);
  -webkit-mask-composite: source-in; mask-image: linear-gradient(to right, transparent 0, #000 var(--fe, 0px), #000 calc(100% - var(--fe, 0px)), transparent 100%), linear-gradient(to bottom, transparent 0, #000 var(--fe, 0px), #000 100%); mask-composite: intersect; }  /* heavy enough that the head leaves no dark aura; edges stay off-frame */
.th-vbox { position: absolute; overflow: hidden; }
.th-vid { position: absolute; left: 0; top: 0; width: 100%; height: 100%; object-fit: cover; }
.th-label { padding: 6px 20px 8px; border-radius: 999px; background: rgba(250,250,248,.92); box-shadow: 0 8px 22px rgba(25,23,20,.12); font-weight: 500; font-size: 34px; letter-spacing: -0.01em; color: var(--graphite); white-space: nowrap; }  /* a pill: a bare grey line washed out over a bright window (claude-edits Short, 2026-10-19) */
#capwrap { position: absolute; inset: 0; z-index: 20; }
#capwrap.th-small #cap .c div { font-size: 38px; font-weight: 700; padding: 10px 20px 13px; border-radius: 14px; background: rgba(25,23,20,.74); }
#cap { position: absolute; left: 0; width: 1080px; top: auto; bottom: 340px; }
#cap .c { position: absolute; left: 90px; width: 900px; bottom: 0; display: flex; justify-content: center; opacity: 0; }
#cap .c div { max-width: 900px; padding: 16px 30px 20px; background: rgba(25,23,20,.92); border-radius: 18px; color: #fff; font-weight: 700; font-size: 52px; line-height: 1.15; text-align: center; letter-spacing: -0.01em; }
#cap.seam .c { bottom: auto; top: 0; }
#cap .c .w { display: inline-block; opacity: .5; transform-origin: 50% 70%; margin: 0 0.18em; }
""" + ed_forms.CSS


def esc(s):
    return html.escape(str(s), quote=True)


def js_json(v):
    # JSON inside <script>: escape "</" so scene text like "</script>" cannot close the tag
    return json.dumps(v).replace("</", "<\\/")


def t(v):
    return f"{float(v):.2f}"


def n(v):
    return round(float(v), 3)


def color(v, where):
    if not isinstance(v, str) or not COLOR.match(v.strip()):
        sys.exit(f"{where}: {v!r} is not a colour (#hex, rgb()/rgba() or var(--name))")
    return v.strip()


def _tok(w):
    return re.sub(r"[^a-z0-9%]", "", w.lower())



ROW_INNER = 888 - 2 * 5 - 2 * 44  # card width minus border and padding
ROW_GAP = 28


def text_width(text: str, size: int, weight: int, tracking_em: float, tnum: bool = False) -> float:
    """Rendered width of one line of Inter (the vendored variable font) as Chrome draws it: optical size follows the
    font size (font-optical-sizing: auto, opsz 14-32), the weight axis is set, tabular digits when the CSS asks for
    them, and letter-spacing after every character."""
    from PIL import ImageFont
    f = ImageFont.truetype(str(KIT / "vendor/Inter-Variable.ttf"), size)
    f.set_variation_by_axes([min(32, max(14, size)), weight])  # axes: Optical size, Weight
    from PIL import features
    if tnum and not features.check("raqm"):
        # Pillow without libraqm (the new Mac, 2026-11-11) can't apply OpenType features; tabular digits share one
        # width, so measure each digit as a zero instead
        return f.getlength(re.sub(r"[0-9]", "0", text)) + tracking_em * size * len(text)
    return f.getlength(text, features=["tnum"] if tnum else None) + tracking_em * size * len(text)


def row_sizes(name: str, score: str, has_logo: bool) -> tuple:
    """Font sizes for one rows-form card: the score at up to 124 px but never wider than half the card, then the name
    at up to 58 px in the room that is left (logo slot only when there is a logo). Raises when the name cannot fit at
    34 px, so a scenes.json with an overlong label fails the build instead of colliding on screen."""
    sc = 124
    while sc > 64 and text_width(score, sc, 800, -0.04, tnum=True) > ROW_INNER * 0.5:
        sc -= 2
    room = ROW_INNER - (80 + ROW_GAP if has_logo else 0) - text_width(score, sc, 800, -0.04, tnum=True) - ROW_GAP
    nm = 58
    while nm > 34 and text_width(name, nm, 700, -0.02) > room:
        nm -= 1
    if text_width(name, nm, 700, -0.02) > room:
        raise SystemExit(f"rows: '{name}' does not fit beside '{score}' even at 34 px; shorten the name or the score")
    return nm, sc

def word_times(text, at, end, words):
    """Each caption word's spoken time: the phrase's words matched to the narration's whisper words inside [at, end)
    (difflib on normalised tokens); words whisper heard differently are spaced between their matched neighbours."""
    toks = text.split()
    heard = [(w, tt) for w, tt in words if at - 0.25 <= tt < end]
    sm = difflib.SequenceMatcher(None, [_tok(x) for x in toks], [_tok(w) for w, _ in heard], autojunk=False)
    times = [None] * len(toks)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            times[blk.a + k] = max(at, heard[blk.b + k][1])
    used = {blk.b + k for blk in sm.get_matching_blocks() for k in range(blk.size)}
    for i, x in enumerate(times):  # names whisper spells differently ("METR" / "meter", "May" / "Mei"): closest unused heard word between neighbours
        if x is None:
            lo = max([times[k] for k in range(i) if times[k] is not None], default=at - 1)
            hi = min([times[k] for k in range(i + 1, len(toks)) if times[k] is not None], default=end + 1)
            cands = [(difflib.SequenceMatcher(None, _tok(toks[i]), _tok(w)).ratio(), b, tt) for b, (w, tt) in enumerate(heard)
                     if b not in used and lo <= tt <= hi]
            if cands and max(cands)[0] >= 0.5:
                r, b, tt = max(cands); times[i] = max(at, tt); used.add(b)
    known = [(-1, at)] + [(i, x) for i, x in enumerate(times) if x is not None] + [(len(toks), min(end, at + 0.32 * len(toks)))]
    for (i0, t0), (i1, t1) in zip(known, known[1:]):
        for i in range(i0 + 1, i1):
            times[i] = t0 + (t1 - t0) * (i - i0) / (i1 - i0)
    for i in range(1, len(times)):  # never backwards
        times[i] = max(times[i], times[i - 1])
    return toks, times


CTA_FONT, CTA_TEXT_MAX = 46, 840  # px; the pill's text fits x 96-984 beside the icon (padding 60 + icon 54 + gap 14)


def cta_html(sid, ask):
    """The spoken ask's pill. A long ask shrinks its font to fit one line: at 46 px "Would you let your AI message you
    first?" ran about 1,140 px wide and the flex row squeezed the round icon into an oval (Duet Short, 2026-10-21)."""
    ico = "+" if ask.get("kind") == "follow" else "&#8595;"
    est = len(ask["text"]) * 0.58 * CTA_FONT  # Inter 800 averages about 0.58 em per character
    size = CTA_FONT if est <= CTA_TEXT_MAX else max(34, int(CTA_FONT * CTA_TEXT_MAX / est))
    style = "" if size == CTA_FONT else f' style="font-size: {size}px"'
    return f'<div class="cbox pcta" id="{sid}-cta"{style}><span class="ico">{ico}</span>{esc(ask["text"])}</div>'


ed_forms.esc, ed_forms.t, ed_forms.n = esc, t, n


class Build(ed_forms.PictureForms):
    def __init__(self, cfg):
        self.cfg, self.html, self.js, self.track, self.media = cfg, [], [], 0, []
        self.runtimes, self.setup = [], []  # canvas runtimes an effect asked for (lib/motion/vendor), and their async setup
        self.cap_low = []  # (at, out) windows where a chest-zone effect asked the captions to sit at their lowest
        self.hidden = []  # elements that enter later: hidden before the timeline is built, so frame 0 is clean
        self.placements = []  # talking-head: where each big word went (behind the head or in a slab), printed by main
        self.sfx = []  # talking-head: [sfx file, landing time, gain] cues for mix_composition.py (build/sfx-cues.json)
        self._chunks = None

    def tr(self):
        self.track += 1
        return self.track - 1

    def last(self, s):
        return s is self.cfg["scenes"][-1]

    def clip_layer(self, sid, s, inner, cls="scene"):
        self.html.append(f'<div id="{sid}" class="{cls} clip" data-start="{t(s["start"])}" data-duration="{t(s["end"] - s["start"])}" data-track-index="{self.tr()}">{inner}</div>')

    def media_el(self, mid, src, start, dur, cls="full", media_start=0.0):
        self.media.append(src)
        tag = "video" if VIDEO.search(src) else "img"
        extra = ' muted playsinline' if tag == "video" else ' alt=""'
        if tag == "video" and media_start:  # an offset into the source: a second copy of the take kept in sync with it
            extra += f' data-media-start="{t(media_start)}"'
        close = "></video>" if tag == "video" else " />"
        return f'<{tag} id="{mid}" class="{cls} clip" src="{esc(src)}"{extra} data-start="{t(start)}" data-duration="{t(dur)}" data-track-index="{self.tr() + 100}"{close}'

    def enter(self, sel, at, frm, dur=0.4):
        self.hidden.append(sel)
        self.js.append(f'tl.fromTo("{sel}", {{ opacity: 0, {frm} }}, {{ opacity: 1, x: 0, y: 0, scale: 1, duration: {dur}, ease: {OUT}, immediateRender: false }}, {t(at)});')

    def landing_hit(self, id_, at, sound, gain, reason):
        label = js_json(f"sfx-hit:{id_}:{sound}")
        self.js.append(f"tl.addLabel({label}, {at});")
        self.sfx.append([sound, round(at, 3), float(gain), reason])

    def lift_out(self, sels, s, dy=480, blur=14):
        # relative move: a zoomed page already sitting at y -900 still leaves upward
        if s.get("exit", True) and not self.last(s):
            self.js.append(f'tl.to("{sels}", {{ y: "-={dy}", filter: "blur({blur}px)", duration: 0.2, ease: {IN} }}, {t(s["end"] - 0.2)});')

    RISE_S = 0.45

    def rise_in(self, sel, s, dy=560, blur=18, frame=None):
        """frame (scale, x, y): the framing the rise lands on, when a page opens already zoomed."""
        sc, x, y = frame or (None, 0, 0)
        hold = f", scale: {n(sc)}, x: {n(x)}" if frame else ""
        self.js.append(f'tl.fromTo("{sel}", {{ y: {n(y + dy)}, filter: "blur({blur}px)"{hold} }}, {{ y: {n(y)}, filter: "blur(0px)"{hold}, duration: {self.RISE_S}, ease: {OUT} }}, {t(s["start"])});')

    def logo(self, d):
        if d and d.get("logo"):
            self.media.append(d["logo"])
            return f'<img src="{esc(d["logo"])}" alt="" />'
        return ""

    # ---- forms -------------------------------------------------------------------------------------------------
    def footage(self, sid, s):
        at, vids = s["start"], []
        for i, c in enumerate(s["clips"]):
            dur = c.get("dur", s["end"] - at)
            vids.append(self.media_el(f"{sid}-m{i}", c["src"], at, dur))
            at += dur
        self.html.append(f'<div id="{sid}-wrap" class="wrap">{"".join(vids)}</div>')
        self.js.append(f'tl.fromTo("#{sid}-wrap", {{ scale: {n(s.get("push", 1.14))} }}, {{ scale: 1.0, duration: {t(s["end"] - s["start"])}, ease: "power2.out" }}, {t(s["start"])});')
        inner = ['<div class="shade"></div>'] if any(k in s for k in ("versus", "kicker", "source")) else []
        if "versus" in s:
            v = s["versus"]
            chip = lambda k: f'<div class="chip" id="{sid}-{k}">{self.logo(v[k])}{esc(v[k]["text"])}</div>'
            inner.append(f'<div class="vs">{chip("a")}<div class="sign" id="{sid}-sign">{esc(v.get("sign", ">"))}</div>{chip("b")}</div>')
            self.enter(f"#{sid}-a", v["a"]["at"], "x: -60", 0.35)
            self.enter(f"#{sid}-sign", v.get("sign_at", v["a"]["at"] + 0.2), "scale: 0.6", 0.3)
            self.enter(f"#{sid}-b", v["b"]["at"], "x: 60", 0.35)
        if "kicker" in s:
            inner.append(f'<div class="cx kick" id="{sid}-kick">{esc(s["kicker"]["text"]).replace(chr(10), "<br/>")}</div>')
            self.enter(f"#{sid}-kick", s["kicker"]["at"], "y: 40")
        if "source" in s:
            inner.append(f'<div class="cx vsrc" id="{sid}-src">{esc(s["source"]["text"])}</div>')
            self.enter(f"#{sid}-src", s["source"]["at"], "y: 0", 0.3)
        if s.get("credit") and not s.get("own_graphic"):
            dark = " pill" if s.get("credit_pill") else (" dark" if s.get("credit_dark") else "")
            inner.append(f'<div class="cx credit{dark}">{esc(s["credit"])}</div>')
        self.clip_layer(sid, s, "".join(inner))
        self.lift_out(f"#{sid}-wrap, #{sid}", s, dy=560, blur=18)

    def headline(self, sid, s):
        # words become spans; punctuation touching a marked phrase ("*GPT-6*:", "(*agents*)") stays glued to it
        out = ""
        for chunk in re.split(r"(\*[^*]+\*)", s["headline"]):
            marked = chunk.startswith("*") and chunk.endswith("*") and len(chunk) > 2
            for tok in re.split(r"(\s+)", chunk.strip("*") if marked else chunk):
                if not tok:
                    continue
                out += " " if tok.isspace() else f'<span class="w{" mw" if marked else ""}">{esc(tok)}</span>'
        parts = [out.strip()]
        p = s.get("page", {})
        nav = f'<div class="nav">{self.logo(p)}<b>{esc(p.get("name", ""))}</b></div>' if p else ""
        inner = f'{nav}<div class="h">{" ".join(parts)}</div>'
        if s.get("date"):
            inner += f'<div class="cx date">{esc(s["date"])}</div>'
        ch = s.get("change")
        if ch:
            inner += (f'<div class="cbox tag" id="{sid}-tag"><div class="from" id="{sid}-from">{esc(ch["from"])}'
                      f'<div class="strike" id="{sid}-strike"></div></div><div class="to" id="{sid}-to">{esc(ch["to"])}</div></div>')
        self.clip_layer(sid, s, f'<div class="hp" id="{sid}-page">{inner}</div>', "scene white")
        self.rise_in(f"#{sid}-page", s)
        self.js.append(f'tl.to("#{sid} .h .w", {{ opacity: 1, duration: 0.12, stagger: 0.06, ease: "none" }}, {t(s["start"] + 0.06)});')
        drift = max(0.5, s["end"] - s["start"] - 0.9)
        self.js.append(f'tl.to("#{sid}-page", {{ y: -80, duration: {t(drift)}, ease: "none" }}, {t(s["start"] + 0.5)});')
        if ch:
            self.enter(f"#{sid}-tag", ch["at"], "y: 40", 0.3)
            self.js.append(f'tl.to("#{sid}-strike", {{ scaleX: 1, duration: 0.22, ease: "power3.out" }}, {t(ch["strike_at"])});')
            self.js.append(f'tl.to("#{sid}-from", {{ color: "#7d776f", duration: 0.2 }}, {t(ch["strike_at"] + 0.05)});')
            self.enter(f"#{sid}-to", ch["to_at"], "y: 20", 0.28)
        if s.get("exit", True) and not self.last(s):
            self.js.append(f'tl.to("#{sid}-page", {{ scale: 1.2, filter: "blur(14px)", opacity: 0, duration: 0.2, ease: {IN}, transformOrigin: "50% 40%" }}, {t(s["end"] - 0.2)});')

    def header(self, sid, s, title_top=240):
        lines = s["title"].count("\n") + 1
        inner = f'<div class="cx title" id="{sid}-t" style="top:{title_top}px">{esc(s["title"]).replace(chr(10), "<br/>")}</div>'
        if s.get("sub"):
            inner += f'<div class="cx sub" id="{sid}-sub" style="top:{title_top + 80 * lines + 10}px">{esc(s["sub"])}</div>'
        sels = f"#{sid}-t" + (f", #{sid}-sub" if s.get("sub") else "")
        self.js.append(f'tl.fromTo("{sels}", {{ opacity: 0, y: 50 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: {OUT}, stagger: 0.08 }}, {t(s["start"] + 0.02)});')
        return inner

    def bars(self, sid, s):
        ser, mx = self.cfg.get("series", {}), float(s.get("max", 100))
        rows = s["rows"]
        top0, gap = 520, min(360, (1380 - 520) // max(1, len(rows)))  # rows end above the caption pill (two lines reach y 1424)
        inner = self.header(sid, s)
        for i, r in enumerate(rows):
            labels = r.get("labels", r["values"])
            bars = "".join(f'<div class="bar {k}"><div class="who">{self.logo(ser.get(k, {}))}</div><div class="fill"></div>'
                           f'<div class="num{" in" if float(r["values"][j]) / mx > 0.78 else ""}">{esc(labels[j])}</div></div>' for j, k in enumerate("ab"))
            inner += (f'<div class="brow" id="{sid}-r{i}" style="top:{top0 + i * gap}px"><div class="lab">{esc(r["label"])}</div>'
                      f'<div class="src">{esc(r.get("src", ""))}</div>{bars}</div>')
            self.enter(f"#{sid}-r{i}", s.get("rows_at", rows[0]["at"]) + i * 0.12, "y: 60")
            for j, k in enumerate("ab"):
                v, at = min(float(r["values"][j]), mx), r["at"] + j * 0.08
                w = BAR_W * v / mx
                # outside the bar's end by default; inside (white, right-aligned) once the bar nears the edge
                x = 160 + w + 18 if v / mx <= 0.78 else 150 + w - 18 - 30 * len(str(labels[j]))
                self.js.append(f'tl.to("#{sid}-r{i} .bar.{k} .fill", {{ width: {w:.1f}, duration: 0.55, ease: "power3.out" }}, {t(at)});')
                self.js.append(f'tl.fromTo("#{sid}-r{i} .bar.{k} .num", {{ x: 160, opacity: 0 }}, {{ x: {x:.1f}, opacity: 1, duration: 0.55, ease: "power3.out" }}, {t(at)});')
        self.clip_layer(sid, s, inner, "scene paper")
        self.lift_out(f"#{sid} > *", s)

    def rows(self, sid, s):
        inner = self.header(sid, s, title_top=330)
        top0 = 330 + 80 * (s["title"].count("\n") + 1) + 150
        for i, r in enumerate(s["rows"]):
            # sizes come from the measured text (Inter at the row's weights), never a per-character guess: the card is a
            # centred flex row, the logo slot exists only when there is a logo, and the name gets what the score leaves
            # (Sid 2026-10-22, ai-security-race v1: "This never lines up properly... The text is not centered")
            nm_size, sc_size = row_sizes(str(r["name"]), str(r["score"]), bool(r.get("logo")))
            inner += (f'<div class="row" id="{sid}-r{i}" style="top:{top0 + i * 260}px">{self.logo(r)}<div class="nm" style="font-size:{nm_size}px">{esc(r["name"])}</div>'
                      f'<div class="sc" id="{sid}-sc{i}" style="font-size:{sc_size}px">{esc(r["score"])}</div></div>')
            self.js.append(f'tl.fromTo("#{sid}-r{i}", {{ opacity: 0, y: 70, filter: "blur(10px)" }}, {{ opacity: 1, y: 0, filter: "blur(0px)", duration: 0.42, ease: {OUT}, immediateRender: false }}, {t(r.get("at", s["start"] + 0.11 + i * 0.1))});')
            self.hidden.append(f"#{sid}-r{i}")
        if s.get("source"):
            # with kickers the big line sits right under the rows and the source line under it (Sid, 2026-10-13: the
            # kicker crowded a two-line source); check_layout.py measures the gap on the rendered page
            src_top = top0 + len(s["rows"]) * 260 + (150 if s.get("kickers") else 10)
            inner += f'<div class="cx srcline" id="{sid}-src" style="top:{src_top}px">{esc(s["source"])}</div>'
            self.enter(f"#{sid}-src", s["start"] + 0.6, "y: 0", 0.3)
        kicks = s.get("kickers", [])
        for i, k in enumerate(kicks):
            # *word* marks the accent; the line sits under the source line, above the caption pill
            txt = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", esc(k["text"]))
            inner += f'<div class="cx rkick" id="{sid}-k{i}" style="top:{top0 + len(s["rows"]) * 260 + 20}px">{txt}</div>'
            self.enter(f"#{sid}-k{i}", k["at"], "y: 40, scale: 0.96", 0.35)
            if i + 1 < len(kicks):
                self.js.append(f'tl.to("#{sid}-k{i}", {{ opacity: 0, y: -30, duration: 0.2, ease: {IN} }}, {t(kicks[i + 1]["at"] - 0.2)});')
        f = s.get("focus")
        if f:
            c = js_json(color(f.get("color", "var(--b)"), f"{s.get('id')} focus.color"))
            self.js.append(f'tl.to("#{sid}-r{int(f["row"])}", {{ borderColor: {c}, scale: 1.04, duration: 0.35, ease: {OUT} }}, {t(f["at"])});')
            others = [f"#{sid}-r{i}" for i in range(len(s["rows"])) if i != int(f["row"])]
            if others:
                self.js.append(f'tl.to("{", ".join(others)}", {{ opacity: 0.55, duration: 0.3 }}, {t(f["at"])});')
        for p in s.get("pulses", []):
            self.js.append(f'tl.to("#{sid}-r{int(p["row"])}", {{ opacity: 1, duration: 0.15 }}, {t(p["at"] - 0.1)});')
            self.js.append(f'tl.to("#{sid}-sc{int(p["row"])}", {{ scale: 1.18, duration: 0.14, yoyo: true, repeat: 1, transformOrigin: "100% 60%" }}, {t(p["at"])});')
        self.clip_layer(sid, s, inner, "scene paper")
        self.lift_out(f"#{sid} > *", s)

    def page_zoom(self, sid, s):
        self.media.append(s["image"])
        hls = "".join(f'<div class="hl" id="{sid}-hl{i}" style="left:{n(h["rect"][0])}px;top:{n(h["rect"][1])}px;width:{n(h["rect"][2])}px;height:{n(h["rect"][3])}px"></div>'
                      for i, h in enumerate(s.get("highlights", [])))
        inner = f'<div class="rig" id="{sid}-rig"><img src="{esc(s["image"])}" alt="" />{hls}</div>'
        if s.get("chip"):
            inner += f'<div class="cbox pchip" id="{sid}-chip">{esc(s["chip"]["text"])}</div>'
        if s.get("source"):
            # on a page the source sits in a header band across the top (the platform's own header zone), so it never
            # half-covers a line of the page (Sid, 2026-10-13: the floating source label covered page text)
            inner += f'<div class="zband" id="{sid}-src"><span>{esc(s["source"]["text"])}</span></div>'
            self.enter(f"#{sid}-src", s["source"].get("at", s["start"] + 0.47), "y: 0", 0.3)
        self.clip_layer(sid, s, inner, "scene white")
        # A zoom that starts while the page is still rising would tween the same y twice and the page jolts (Sid,
        # 2026-12-14, ste80-humanizer v03 at 1:02: "odd ... distortion"), so the page rises straight into that framing.
        opening = None
        for i, h in enumerate(s.get("highlights", [])):
            self.js.append(f'tl.to("#{sid}-hl{i}", {{ scaleX: 1, duration: {n(h.get("dur", 0.4))}, ease: "power3.out" }}, {t(h["at"])});')
        for z in s.get("zooms", []):
            if "focus" in z:
                fx, fy, fw, fh = map(float, z["focus"])
                sc = float(z.get("scale", round(min(2.0, 960 / fw), 3)))
                x, y = round(540 - (fx + fw / 2) * sc), round(float(z.get("focus_y", 760)) - (fy + fh / 2) * sc)
            else:
                sc, x, y = float(z["scale"]), float(z["x"]), float(z["y"])
            dur = n(z.get("dur", 0.7))
            if opening is None and float(z["at"]) < float(s["start"]) + self.RISE_S:
                opening = (sc, x, y)
            else:
                self.js.append(f'tl.to("#{sid}-rig", {{ scale: {n(sc)}, x: {n(x)}, y: {n(y)}, duration: {dur}, ease: "power3.inOut" }}, {t(z["at"])});')
            d = z.get("drift")
            if d:
                self.js.append(f'tl.to("#{sid}-rig", {{ x: {n(x + float(d["x"]))}, y: {n(y + float(d["y"]))}, duration: {n(d["dur"])}, ease: "none" }}, {t(float(z["at"]) + dur)});')
        self.rise_in(f"#{sid}-rig", s, dy=520, blur=16, frame=opening)
        c = s.get("chip")
        if c:
            self.enter(f"#{sid}-chip", c["at"], "y: 30", 0.35)
            if c.get("out"):
                self.js.append(f'tl.to("#{sid}-chip", {{ opacity: 0, duration: 0.2 }}, {t(c["out"])});')
        self.lift_out(f"#{sid} > *", s)

    def cards_split(self, sid, s):
        v = s["video"]
        self.html.append(f'<div class="top960" id="{sid}-top">{self.media_el(f"{sid}-v", v["src"], s["start"], v.get("dur", s["end"] - s["start"]), cls="")}</div>')
        self.js.append(f'tl.fromTo("#{sid}-v", {{ scale: 1.08 }}, {{ scale: 1.0, duration: {t(s["end"] - s["start"] - 0.1)}, ease: "power1.out", transformOrigin: "50% 40%" }}, {t(s["start"])});')
        cards = s["cards"]
        gap = 26
        w = (888 - gap * (len(cards) - 1)) // len(cards)
        inner = f'<div class="bot960" id="{sid}-bot"></div>'
        for i, c in enumerate(cards):
            inner += (f'<div class="card" id="{sid}-k{i}" style="left:{96 + i * (w + gap)}px;width:{w}px"><div class="who">{esc(c["who"])}</div>'
                      f'<div class="what">{esc(c["what"])}</div>{self.logo(c)}</div>')
            self.enter(f"#{sid}-k{i}", c["at"], "y: 80")
        self.clip_layer(sid, s, inner, "scene")
        self.js.append(f'tl.fromTo("#{sid}-bot", {{ y: 420 }}, {{ y: 0, duration: 0.45, ease: {OUT} }}, {t(s["start"])});')
        e = s.get("emphasis")
        if e:
            self.js.append(f'tl.to("#{sid}-k{int(e["card"])}", {{ boxShadow: "0 0 0 6px var(--accent), 0 20px 44px rgba(25,23,20,.1)", duration: 0.3 }}, {t(e["at"])});')
        self.lift_out(f"#{sid}-top, #{sid}", s)

    def presenter(self, sid, s):
        v = s["video"]
        self.html.append(f'<div id="{sid}-wrap" class="wrap">{self.media_el(f"{sid}-v", v["src"], s["start"], v.get("dur", s["end"] - s["start"]))}</div>')
        self.js.append(f'tl.fromTo("#{sid}-wrap", {{ scale: {n(s.get("push", 1.1))} }}, {{ scale: 1.0, duration: {t(s["end"] - s["start"] + 0.3)}, ease: "power1.out" }}, {t(s["start"])});')
        inner = ""
        chips = s.get("chips", [])
        csel = ", ".join(f"#{sid}-c{i}" for i in range(len(chips)))
        if chips:
            inner += '<div class="crow">' + "".join(f'<div class="chip" id="{sid}-c{i}">{self.logo(c)}{esc(c["text"])}</div>' for i, c in enumerate(chips)) + "</div>"
            for i, c in enumerate(chips):
                self.enter(f"#{sid}-c{i}", c["at"], "x: 80" if c.get("from") == "right" else "y: -30", 0.3)
        tg = s.get("tag")
        if tg:
            sub = f'<span class="psub" id="{sid}-sub">{esc(tg["sub"])}</span>' if tg.get("sub") else ""
            inner += f'<div class="cbox ptag" id="{sid}-tag">{esc(tg["text"])} {sub}</div>'
            self.enter(f"#{sid}-tag", tg["at"], "y: 30", 0.35)
            if sub:
                self.enter(f"#{sid}-sub", tg.get("sub_at", tg["at"] + 0.3), "x: -20", 0.3)
            if tg.get("lift_at"):
                self.js.append(f'tl.to("#{sid}-tag", {{ scale: 1.12, duration: 0.18, yoyo: true, repeat: 1, ease: "power2.out", transformOrigin: "50% 50%" }}, {t(tg["lift_at"])});')
                self.js.append(f'tl.to("#{sid}-tag", {{ y: -110, duration: 0.4, ease: "power3.out" }}, {t(tg["lift_at"])});')
        if s.get("fold_at") and chips:
            self.js.append(f'tl.to("{csel}", {{ y: 110, scale: 0.5, opacity: 0, duration: 0.4, ease: "power3.in", stagger: 0.05 }}, {t(s["fold_at"])});')
        if s.get("exit_at"):
            sels = ", ".join(x for x in ([f"#{sid}-tag"] if tg else []) + ([csel] if chips and not s.get("fold_at") else []) if x)
            if sels:
                self.js.append(f'tl.to("{sels}", {{ y: "-=620", filter: "blur(16px)", opacity: 0, duration: 0.24, ease: {IN} }}, {t(s["exit_at"])});')
        ask = s.get("cta")
        if ask:
            inner += cta_html(sid, ask)
            self.enter(f"#{sid}-cta", ask["at"], "y: 60", 0.4)
            self.js.append(f'tl.to("#{sid}-cta", {{ scale: 1.06, duration: 0.16, yoyo: true, repeat: 1, ease: "power2.out" }}, {t(float(ask["at"]) + 0.5)});')
            if ask.get("until") is not None:  # a loop Short: the pill leaves before the final line (cta.until)
                self.js.append(f'tl.to("#{sid}-cta", {{ opacity: 0, y: 40, duration: 0.3, ease: {IN} }}, {t(float(ask["until"]) - 0.3)});')
        self.clip_layer(sid, s, inner)
        self.lift_out(f"#{sid}-wrap, #{sid}", s, dy=560, blur=18)

    def talking_head(self, sid, s):
        """One take, one effect per line. Layers bottom to top: the take, behind effects, the presenter cut-out
        (its silhouette covers the behind effects), front effects; captions sit above everything (z 20). The take
        and the cut-out both start with the scene so they decode in sync (hyperframes text-behind-subject rule)."""
        v, head = s["video"], s.get("head", {})
        track = self.cfg.get("_head_frames") or []

        def top_in(lo, hi):
            """Where the head top really is while this line plays: the 10th percentile over the window (one lean
            does not move a graphic; a long lean does), from head_track.py frames; the static summary otherwise."""
            # the measured hairline (head_track.py --cutout) when present, else 45% of the face height above the face box
            tops = sorted((f["top"] if f.get("top") is not None else round(f["face"][1] - 0.45 * f["face"][3]))
                          for f in track if f["face"] and lo <= f["t"] + s["start"] < hi)
            return tops[len(tops) // 10] if tops else int(head.get("top", 505))
        dur = v.get("dur", s["end"] - s["start"])
        effs = s.get("effects", [])
        kinds_here = {x["kind"] for x in effs if x.get("kind") in th_effects.REGISTRY}
        bds = [th_effects.backdrop(x["kind"], x) for x in effs if x.get("kind") in th_effects.REGISTRY]
        if any(bds):
            # a blurred, darkened copy of the take under everything, for kinds that shrink the take into a card
            # (frame-break): it only shows where the take no longer covers the frame
            # a mid-shot (list panel, video card) wants the room to carry on past the take's soft edges: a lighter
            # backdrop; anything that shrinks the take into a card (frame-break) keeps the dark one
            soft = " th-bd-soft" if all(b in ("soft", False) for b in bds) else ""
            self.html.append(f'<div id="{sid}-bd" class="wrap th-backdrop{soft}" style="z-index:0">{self.media_el(f"{sid}-bv", v["src"], s["start"], dur)}</div>')
        self.html.append(f'<div id="{sid}-base" class="wrap" style="z-index:1">{self.media_el(f"{sid}-v", v["src"], s["start"], dur)}</div>')
        behind, front, vids = [], [], []
        flow = [j for j, x in enumerate(effs) if not th_effects.persistent(x["kind"])]  # persistent kinds don't end lines

        def out_of(i, e):
            if "out" in e:
                return float(e["out"])
            if th_effects.persistent(e["kind"]):
                return float(s["end"])
            nxt = [j for j in flow if j > i]
            return float(effs[nxt[0]]["at"] - 0.05) if nxt else float(s["end"])
        # the top strip holds the top of the safe box; the list panel (his) holds the right third instead and puts the
        # take in a mid-shot, so the effects under it get its geometry (ctx.panel) and the head where it now sits
        lists = [(float(x["at"]), out_of(j, x), x) for j, x in enumerate(effs)
                 if x.get("kind") == "index-panel" and x.get("style") == "list"]
        trackers = [(float(x["at"]), out_of(j, x)) for j, x in enumerate(effs)
                    if th_effects.persistent(x["kind"]) and not (x.get("kind") == "index-panel" and x.get("style") == "list")]
        punches = list(s.get("punches", []))
        if s.get("auto_punch"):
            # alternate 1.0 / 1.06 on sentence boundaries at least 3 s apart (v8, 2026-10-19: punching on every 4-word
            # chunk fired 39 times in 46 s, read as jittery and soft). Never punch in where the head already fills the
            # top (v1 lesson): those stay at 1.0. Feed the take at its native crop (e.g. 1215x2160) so 1.06 stays sharp
            starts = []
            for c in self.cfg.get("captions", []):
                c0 = float(c[0])
                if c[1] and s["start"] <= c0 < s["end"] and (not starts or c0 - starts[-1] >= float(s.get("punch_gap", 3.0))):
                    starts.append(c0)
            for k, c0 in enumerate(starts):
                c1 = starts[k + 1] if k + 1 < len(starts) else s["end"]
                tight = k % 2 == 1 and top_in(c0, c1) >= 300
                punches.append({"at": c0, "scale": 1.06 if tight else 1.0})
            # never inside an effect's line, nor 0.3 s either side: a punch under a word behind the head breaks the depth
            # (sampler v03 N008, "the masking glitch"), one inside a restaging effect snaps the take out of its window
            # (v01 N002, "not aligned"), one at an effect's exit reads as a glitch (v03 N011). Persistent trackers allow them
            busy = [(float(x["at"]) - 0.3, out_of(j, x) + 0.3) for j, x in enumerate(effs)
                    if x.get("kind") in th_effects.REGISTRY and not th_effects.persistent(x["kind"])]
            punches = [p for p in punches if p in s.get("punches", []) or not any(a0 <= float(p["at"]) < b0 for a0, b0 in busy)]
            punches.sort(key=lambda p: float(p["at"]))
        # no punch-in while a list panel holds the mid-shot: a punch tween would snap the take back to full frame
        mids = [(a0, b0) for a0, b0, x in lists if x.get("reframe", False)]
        punches = [p for p in punches if not any(a0 <= float(p["at"]) < b0 for a0, b0 in mids)]
        s["_punches"] = punches  # manual + auto, read by effects through _head.punch_before
        for i, e in enumerate(s.get("effects", [])):
            eid, at, out = f"{sid}-e{i}", float(e["at"]), out_of(i, e)
            kind = e["kind"]
            top = top_in(at, out)
            band = max(250, min(top - 10, 520))  # bottom of the headroom band the front cards must clear
            # a persistent tracker holds the top 60 px of the safe box while it is up; labels move below it too
            safe_top = 296 if any(a0 < out and at < b0 for a0, b0 in trackers) and not th_effects.persistent(kind) else 236
            label = (f'<div class="cbox th-label" id="{eid}-lab" style="top:{e.get("label_y", safe_top)}px">{esc(e["label"])}</div>'
                     if e.get("label") else "")
            if label and not th_effects.own_label(kind):  # some kinds place their label once they know where the word goes
                self.enter(f"#{eid}-lab", at, "y: 20", 0.3)
            panel = next((x for a0, b0, x in lists if a0 < out and at < b0), None)
            if panel is not None and kind != "index-panel":
                from tools.editing.editorial.th_effects._head import mid_shot, to_screen, MID_S
                geo = th_effects.REGISTRY["index-panel"].list_geometry(panel)
                ms = mid_shot(MID_S, geo["tx"]) if panel.get("reframe", False) else (1.0, 0.0, 0.0)
                top = int(to_screen(540, top, *ms)[1])  # where the head top now sits
                band = max(250, min(top - 10, 520))
            ctx = th_effects.Ctx(self, s, i, e, eid, at, out, top, band, label, safe_top)
            if panel is not None and kind != "index-panel":
                ctx.panel = dict(geo, mid=ms)
            for layer, part in th_effects.REGISTRY[kind].render(ctx, e):
                if layer == "video":  # a clip the effect plays: mounted at the top level (a <video> may not sit in a timed layer)
                    vids.append(part)
                elif layer == "behind":
                    # everything under the cut-out is covered on purpose; the check sees the cut-out video as opaque
                    behind.append(OCCLUDE.sub(r"<\1 data-layout-allow-occlusion", part))
                else:
                    front.append(part)
            # a soft hit where the effect lands (its word, strike or own "land" time); "sfx": null for none
            if kind == "deck" and any(c.get("logo") for c in e.get("cards", [])):
                # brand cards dealt in: one soft pop as each card lands (Sid 2026-10-19: "when they are coming… pop can
                # happen"); the run is exempt from the spacing, and the next big-moment hit waits 6 s after it
                snd = e.get("sfx", SFX_DEFAULT)
                if snd:
                    for j, c in enumerate(e["cards"]):
                        land = float(c.get("at", at + j * 0.14)) + 0.12
                        reason = f"deck card {j + 1} lands" + (f": {c['title']}" if c.get("title") else "")
                        self.landing_hit(f"{eid}-card{j + 1}", land, snd, e.get("sfx_gain", SFX_GAIN - 2), reason)
            else:
                snd = e.get("sfx", SFX_DEFAULT if kind in SFX_KINDS else None)  # others opt in with "sfx"
                land = float(e.get("land", e.get("word_at", at + 0.15)))
                if snd and (not self.sfx or land - self.sfx[-1][1] >= SFX_GAP):
                    reason = f"{kind} lands" + (f": {str(e['text'])[:40]}" if e.get("text") else "")
                    self.landing_hit(eid, land, snd, e.get("sfx_gain", SFX_GAIN), reason)
            if out < s["end"] - 0.01:  # the last effect holds to the end
                self.js.append(f'tl.to("#{eid}", {{ y: -60, opacity: 0, duration: 0.2, ease: {IN} }}, {t(out - 0.2)});')
        self.clip_layer(f"{sid}-bh", s, "".join(behind), "scene th-layer")
        # the cut-out covering these words is the effect, so the occlusion check is told it is intentional
        self.html[-1] = self.html[-1].replace('class="scene th-layer clip"', 'class="scene th-layer clip" style="z-index:2" data-layout-allow-occlusion')
        # mount the cut-out only when a word actually sits behind the head (v8, 2026-10-19: both big words went to
        # slabs, so a full-frame cut-out over the take only added decode work and a second encode of Sid's face)
        # kinds that move or re-stage the presenter (frame-break, green-screen, orbit) need the cut-out even with no behind word
        cut = s.get("cutout") if behind or any(th_effects.needs_cut(k) for k in kinds_here) else None
        for vd in vids:  # effect clips on the behind level sit over the behind layer and under the cut-out
            if vd.get("level", "behind") == "behind":
                self.html.append(self.effect_video(vd, 2))
        if cut:
            self.html.append(f'<div id="{sid}-cut" class="wrap" style="z-index:3">{self.media_el(f"{sid}-cv", cut["src"], s["start"], dur)}</div>')
        # front-level clips mount just before the front layer at the same z, so the effect's own front parts (a tag,
        # chrome) sit on top of its clip: mounted after, green-screen's clip covered its "Official demo" tag
        # (effects eval 2026-10-19, text_occluded)
        for vd in vids:
            if vd.get("level") == "front":
                self.html.append(self.effect_video(vd, 4))
        ask = s.get("cta")
        if ask:  # the closing follow or comment pill, as on the presenter form (Sid 2026-10-21: the ending "where we say Follow us")
            front.append(cta_html(sid, ask))
            self.enter(f"#{sid}-cta", ask["at"], "y: 60", 0.4)
            self.js.append(f'tl.to("#{sid}-cta", {{ scale: 1.06, duration: 0.16, yoyo: true, repeat: 1, ease: "power2.out" }}, {t(float(ask["at"]) + 0.5)});')
            if ask.get("until") is not None:  # a loop Short: the pill leaves before the final line (cta.until)
                self.js.append(f'tl.to("#{sid}-cta", {{ opacity: 0, y: 40, duration: 0.3, ease: {IN} }}, {t(float(ask["until"]) - 0.3)});')
        self.clip_layer(f"{sid}-fr", s, "".join(front), "scene th-layer")
        self.html[-1] = self.html[-1].replace('class="scene th-layer clip"', 'class="scene th-layer clip" style="z-index:4"')
        wraps = f"#{sid}-base" + (f", #{sid}-cut" if cut else "")
        for p in s["_punches"]:
            self.js.append(f'tl.set("{wraps}", {{ scale: {n(p["scale"])} }}, {t(p["at"])});')

    def effect_video(self, vd, z):
        """An effect's own clip (green-screen's card): a positioned, rounded box at the top level holding a timed
        <video>, like the take's own wrapper. The effect hides and moves the box by its id."""
        box = f'<div id="{vd["id"]}" class="th-vbox" style="z-index:{z};{vd.get("style", "")}">'
        return box + self.media_el(f'{vd["id"]}-m', vd["src"], vd["at"], vd["dur"], cls="th-vid",
                                   media_start=vd.get("media_start", 0.0)) + "</div>"

    # ---- assembly ----------------------------------------------------------------------------------------------
    def _small_captions(self):
        """Small-caption chunks (at most 4 words, breaking on punctuation), or None outside small mode."""
        if self.cfg.get("caption_style") != "small" or self.cfg.get("_words") is None:
            return None
        if self._chunks is None:
            self._chunks = self._chunk_captions()
        return self._chunks

    def _chunk_captions(self):
        if True:
            # talking-head mode (Sid 2026-10-18: the full pill was "overpowering"): at most 4 words at a time, each
            # chunk timed from the narration words, breaking early on punctuation
            src, new = self.cfg.get("captions", []), []
            for i, c in enumerate(src):
                at, text = float(c[0]), c[1]
                if not text:
                    new.append(c)
                    continue
                end = float(src[i + 1][0]) if i + 1 < len(src) else self.cfg["total_s"]
                toks, times = word_times(text, at, end, self.cfg["_words"])
                chunks, cur = [], []
                for j, w in enumerate(toks):
                    cur.append(j)
                    if len(cur) == 4 or (re.search(r"[,.?!;:]$", w) and len(cur) >= 2):
                        chunks.append(cur); cur = []
                if cur:
                    if chunks and len(cur) == 1 and len(chunks[-1]) < 5:
                        chunks[-1] += cur
                    else:
                        chunks.append(cur)
                for k, ch in enumerate(chunks):
                    new.append([at if k == 0 else times[ch[0]], " ".join(toks[x] for x in ch)])
            return new

    def captions(self):
        small = self.cfg.get("caption_style") == "small"
        if self._small_captions() is not None:
            self.cfg = {**self.cfg, "captions": self._small_captions()}
        # face-aware (Sid 2026-10-19: the captions "come over my face"): each chunk's pill sits just under the chin
        # seen during that chunk (75th percentile of head_track frames), between y 1580 and 1690
        face_bottom = {}
        track, off = self.cfg.get("_head_frames") or [], float(self.cfg.get("_head_offset", 0))
        if small and track:
            caps_all = self.cfg.get("captions", [])
            for k, c in enumerate(caps_all):
                if not c[1]:
                    continue
                c0 = float(c[0]); c1 = float(caps_all[k + 1][0]) if k + 1 < len(caps_all) else self.cfg["total_s"]
                chins = sorted(f["face"][1] + f["face"][3] for f in track if f["face"] and c0 <= f["t"] + off < c1)
                if chins:
                    chin = chins[min(len(chins) - 1, int(len(chins) * 0.75))]
                    face_bottom[round(c0, 3)] = int(min(CAP_BOTTOM_MAX, max(CAP_BOTTOM_MIN, chin + 18 + CAP_PILL_H)))
                if any(a < c1 and c0 < b for a, b in self.cap_low):  # a chest-zone effect is up: the pill steps to its lowest
                    face_bottom[round(c0, 3)] = CAP_BOTTOM_MAX
        scenes = self.cfg["scenes"]
        seam = lambda at: any(sc["form"] == "cards-split" and sc["start"] <= at < sc["end"] for sc in scenes)
        caps = [c for c in self.cfg.get("captions", []) if c[1]]
        ends = [c[0] for c in self.cfg.get("captions", [])[1:]] + [self.cfg["total_s"]]
        # the cta pill carries the spoken ask, so captions inside its window are dropped
        asks = [(float(sc["cta"]["at"]) - 0.6, sc["end"]) for sc in scenes if sc.get("cta")]  # the ask's own caption starts just before the pill
        divs = []
        for i, c in enumerate(self.cfg.get("captions", [])):
            at, text = float(c[0]), c[1]
            if not text or any(a <= at < b for a, b in asks):
                continue
            end = ends[i]
            if self.cfg.get("_words") is None:
                divs.append(f'<div class="c" id="cap{i}"><div>{esc(text)}</div></div>')
                self.js.append(f'tl.set("#cap{i}", {{ opacity: 1 }}, {t(at)}); tl.set("#cap{i}", {{ opacity: 0 }}, {t(end)});')
                continue
            # word mode (Sid 2026-10-15: "more punchy ... moving on which word it is on"): the pill pops in, each word
            # lights up in the accent and kicks up on its spoken time, then settles to white
            toks, times = word_times(text, at, end, self.cfg["_words"])
            # the gap between words is the spans' margin, not a space, and the kick is 1.07 (was 1.16): a long word scaled
            # 1.16 grew past the space into its neighbours, so "100companiesreached" read as one word (2026-11-11)
            spans = "".join(f'<span class="w" id="cap{i}w{j}">{esc(w)}</span>' for j, w in enumerate(toks))
            divs.append(f'<div class="c" id="cap{i}"><div>{spans}</div></div>')
            self.js.append(f'tl.set("#cap{i}", {{ opacity: 1 }}, {t(at)}); tl.set("#cap{i}", {{ opacity: 0 }}, {t(end)});')
            self.js.append(f'tl.fromTo("#cap{i} > div", {{ scale: 0.9, y: 14 }}, {{ scale: 1, y: 0, duration: 0.2, ease: {OUT}, immediateRender: false }}, {t(at)});')
            for j, wt in enumerate(times):
                nxt = times[j + 1] if j + 1 < len(times) else min(end, wt + 0.45)
                w = f"#cap{i}w{j}"
                self.js.append(f'tl.set("{w}", {{ opacity: 1, color: "var(--accent-hi)" }}, {t(wt)}); tl.fromTo("{w}", {{ scale: 1.07, y: -6 }}, {{ scale: 1, y: 0, duration: 0.24, ease: {OUT}, immediateRender: false }}, {t(wt)}); '
                               f'tl.set("{w}", {{ color: "#fff" }}, {t(max(wt + 0.12, nxt))});')
        # the band follows the scene: seam (top 880) on splits, bottom 1580 elsewhere; recomputed at every cut
        marks = sorted({0.0, *[float(sc["start"]) for sc in scenes], *[float(c[0]) for c in caps]})
        for at in marks:
            over = [c for c in caps if len(c) > 2 and abs(float(c[0]) - at) < 0.01]
            if over:
                self.js.append(f'tl.set("#cap", {{ top: {n(over[0][2])}, bottom: "auto" }}, {t(at)});')
            elif round(at, 3) in face_bottom:
                self.js.append(f'tl.set("#cap", {{ top: "auto", bottom: {1920 - face_bottom[round(at, 3)]}, className: "" }}, {t(at)});')
            elif seam(at):
                self.js.append(f'tl.set("#cap", {{ top: 880, bottom: "auto", className: "seam" }}, {t(at)});')
            else:
                self.js.append(f'tl.set("#cap", {{ top: "auto", bottom: 340, className: "" }}, {t(at)});')
        total = self.cfg["total_s"]
        self.html.append(f'<div id="capwrap" class="clip{" th-small" if small else ""}" data-start="0" data-duration="{t(total)}" data-track-index="{self.tr()}"><div id="cap">{"".join(divs)}</div></div>')

    def render(self):
        cfg = self.cfg
        for i, s in enumerate(cfg["scenes"]):
            sid = f"s{i + 1}"
            label = re.sub(r"[^\w .-]", "", str(s.get("id", "")))
            self.js.append(f"// {sid} {s['form']} ({s.get('job', JOBS[s['form']])}) {label}")
            getattr(self, s["form"].replace("-", "_"))(sid, s)
        self.captions()
        th, ser = cfg.get("theme", {}), cfg.get("series", {})
        accent = color(th.get("accent", "#5B8CFF"), "theme.accent")  # Sid's brand blue (2026-10-20: black and blue, not the orange)
        css = CSS + th_effects.css() + "\n"
        if th.get("voice2", "serif") == "serif":
            css = '@font-face { font-family: "Source Serif 4"; font-style: italic; src: url("assets/vendor/SourceSerif4-Italic.ttf"); }\n' + css
        for k, v in {"accent": accent, "page_text": color(th.get("page_text", "#1c2b33"), "theme.page_text"),
                     "a": color(ser.get("a", {}).get("color", accent), "series.a.color"),
                     "b": color(ser.get("b", {}).get("color", "#D97757"), "series.b.color"),
                     # the second type voice (small italic companion words, the reference's "gravity", "captions.",
                     # "strike."): Inter italic by default; "serif" = Source Serif 4 Italic, approved for Sid's vlog
                     # subtitles 2026-10-18, opt-in per Short until he picks it for editorial
                     "voice2": '"Source Serif 4", Georgia, serif' if th.get("voice2", "serif") == "serif" else '"Inter", sans-serif'}.items():
            css = css.replace(f"%({k})s", v)
        runtime_tags = "".join(f'    <script src="assets/vendor/{f}"></script>\n' for r in self.runtimes for f in RUNTIMES[r])
        # a canvas runtime initialises asynchronously (PixiJS v8's app.init); HyperFrames supports building the timeline
        # in an async callback as long as it is registered only after the build (hyperframes-core, "One paused timeline")
        open_async = ("window.__fxInit = [];\n      " + "\n      ".join(self.setup) +
                      "\n      Promise.all(window.__fxInit).then(() => {") if self.setup else ""
        close_async = "});" if self.setup else ""
        hide = (f"gsap.set({js_json(self.hidden)}, {{ opacity: 0 }}); " if self.hidden else "") + 'gsap.set(".hl, .strike, .th-strike", { scaleX: 0 });'
        return f"""<!doctype html>
<html lang="en" data-resolution="portrait">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <!-- Generated by compose-editorial-short/scripts/build_composition.py from scenes.json (editorial-v1-9x16). Edit scenes.json, not this file. -->
    <script src="assets/vendor/gsap.min.js"></script>
{runtime_tags}    <style>{css}</style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{t(cfg['total_s'])}" data-width="1080" data-height="1920">
      {chr(10).join('      ' + h for h in self.html).strip()}
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      {hide}
      {open_async}
      const tl = gsap.timeline({{ paused: true }});
      {chr(10).join('      ' + j for j in self.js).strip()}
      window.__timelines["main"] = tl;
      tl.seek(0);
      {close_async}
    </script>
  </body>
</html>
"""


def css_collisions():
    """Classes an effect module styles that the builder's own CSS also styles: the builder's rule leaks into the effect
    (ui-world's .row took the rows form's white card; shell's .chip and .bar took the presenter chip's padding)."""
    cls = lambda css: set(re.findall(r"\.([a-zA-Z][\w-]*)", re.sub(r"url\([^)]*\)|[0-9]\.[0-9]+", "", css)))
    # only the builder's top-level rules leak (".chip {"); ".row .nm" applies inside its own parent only
    own = set(re.findall(r"(?:^|[,}])\s*\.([a-zA-Z][\w-]*)\s*[{,]", CSS, re.M))
    return sorted((m.__name__.rsplit(".", 1)[-1], c) for m in th_effects._MODULES for c in cls(getattr(m, "CSS", "")) & own)


def _take_scale(s, at_end):
    """The take's punch scale at a talking-head scene's start (first punch at its start, else 1) or end (last punch)."""
    pts = sorted(s.get("punches") or [], key=lambda p: float(p.get("at", 0)))
    if at_end:
        return float(pts[-1].get("scale", 1)) if pts else 1.0
    return float(pts[0].get("scale", 1)) if pts and float(pts[0].get("at", 0)) <= float(s["start"]) + 0.05 else 1.0


def loop_lint(cfg, sc, caps):
    """A loop Short's last frame plays straight into its first (write-short-script rule 39)."""
    errs, first, last = [], sc[0], sc[-1]
    if first.get("form") != last.get("form"):
        errs.append(f"loop: the last scene is {last.get('form')} but the first is {first.get('form')}; a loop ends on the "
                    "opening's layout")
    if last.get("form") == "talking-head" and first.get("form") == "talking-head" and \
            abs(_take_scale(last, True) - _take_scale(first, False)) > 0.005:
        errs.append(f"loop: the take ends at scale {_take_scale(last, True)} and opens at {_take_scale(first, False)}; "
                    "punch back to the opening scale before the end")
    if last.get("form") == first.get("form") == "presenter" and float(last.get("push", 1.10)) != float(first.get("push", 1.10)):
        errs.append("loop: the closing presenter push differs from the opening one")
    spoken = [float(c[0]) for c in caps if len(c) > 1 and str(c[1]).strip()]
    final = (cfg["loop"].get("final_line_at") if isinstance(cfg["loop"], dict) else None) or (spoken[-1] if spoken else None)
    for s in sc:
        ask = s.get("cta")
        if ask and final is not None:
            until = ask.get("until")
            if until is None and float(s["end"]) > float(final):
                errs.append(f"loop: {s.get('id', s.get('form'))}'s cta pill holds into the final line; set cta.until "
                            f"<= {final} so the ask leaves before it")
            elif until is not None and float(until) > float(final) + 0.05:
                errs.append(f"loop: cta.until {until} is after the final line ({final})")
    return errs


def lint(cfg):
    errs, sc = [], cfg.get("scenes") or []
    if not sc:
        return ["scenes is empty"]
    name = lambda s: s.get("id", s.get("form"))
    for s in sc:
        if s.get("form") not in JOBS:
            errs.append(f"{name(s)}: unknown form {s.get('form')!r}; forms: {', '.join(JOBS)}")
    if errs:
        return errs
    if abs(sc[0]["start"]) > 0.01:
        errs.append("first scene must start at 0")
    for a, b in zip(sc, sc[1:]):
        if abs(a["end"] - b["start"]) > 0.01:
            errs.append(f"gap or overlap between {name(a)} (ends {a['end']}) and {name(b)} (starts {b['start']})")
    if abs(sc[-1]["end"] - cfg["total_s"]) > 0.05:
        errs.append(f"last scene ends at {sc[-1]['end']}, total_s is {cfg['total_s']}")

    def cue(s, label, at):
        if at is not None and not (s["start"] - 0.01 <= float(at) <= s["end"] + 0.01):
            errs.append(f"{name(s)}: {label} at {at} is outside the scene ({s['start']}-{s['end']})")

    for s in sc:
        f, nm = s["form"], name(s)
        if s["end"] - s["start"] < 0.7:
            errs.append(f"{nm}: scenes shorter than 0.7 s fight their own entry and exit")
        if f == "footage":
            own = s.get("own_graphic")
            if own is not None and not (isinstance(own, str) and own.strip()):
                errs.append(f"{nm}: own_graphic needs the reason as text (what the graphic is and where its sources sit)")
            if not s.get("credit") and not own:
                errs.append(f"{nm}: footage needs a credit line (\"Video: Meta\", \"AI-generated\", \"Sid's screen\")")
            durs = [c.get("dur") for c in s["clips"]]
            if None not in durs[:-1] and durs[-1] is not None and abs(sum(durs) - (s["end"] - s["start"])) > 0.05:
                errs.append(f"{nm}: clip durations sum to {sum(durs):.2f} s but the scene lasts {s['end'] - s['start']:.2f} s")
            for k in ("kicker", "source"):
                cue(s, k, (s.get(k) or {}).get("at"))
            for k in ("a", "b"):
                cue(s, f"versus.{k}", ((s.get("versus") or {}).get(k) or {}).get("at"))
        if f == "headline":
            if not ((s.get("page") or {}).get("name") or s.get("source")):
                errs.append(f"{nm}: a rebuilt headline needs page.name (whose page it is)")
            ch = s.get("change") or {}
            for k in ("at", "strike_at", "to_at"):
                cue(s, f"change.{k}", ch.get(k))
        if f in ("bars", "rows"):
            if not (s.get("sub") or s.get("source")):
                errs.append(f"{nm}: numbers on screen need a source line (sub or source)")
            if len(s["rows"]) > 3:
                errs.append(f"{nm}: {len(s['rows'])} rows run into the caption band; use 3 or fewer")
        if f == "bars":
            mx = float(s.get("max", 100))
            over = [v for r in s["rows"] for v in r["values"] if float(v) > mx]
            if over:
                errs.append(f"{nm}: values {over} exceed max {mx:g}; raise max so the bars fit the frame")
            for r in s["rows"]:
                cue(s, f"row {r.get('label')}", r.get("at"))
        if f == "rows":
            for i, r in enumerate(s["rows"]):
                cue(s, f"row {i}", r.get("at"))
            for k in s.get("kickers", []):
                cue(s, f"kicker {k.get('text')!r}", k.get("at"))
            for k, idx in [("focus", (s.get("focus") or {}).get("row"))] + [("pulses", p.get("row")) for p in s.get("pulses", [])]:
                if idx is not None and not 0 <= int(idx) < len(s["rows"]):
                    errs.append(f"{nm}: {k} row {idx} does not exist")
        if f == "page-zoom":
            if not s.get("source"):
                errs.append(f"{nm}: a page zoom needs its source line")
            for h in s.get("highlights", []):
                cue(s, "highlight", h.get("at"))
            for z in s.get("zooms", []):
                cue(s, "zoom", z.get("at"))
        if f == "cards-split":
            if not 1 <= len(s["cards"]) <= 3:
                errs.append(f"{nm}: cards-split takes 1 to 3 cards (4 overflow their text)")
            e = s.get("emphasis")
            if e and not 0 <= int(e["card"]) < len(s["cards"]):
                errs.append(f"{nm}: emphasis card {e['card']} does not exist")
            for c in s["cards"]:
                cue(s, f"card {c.get('what')}", c.get("at"))
        if f in ("presenter", "cards-split"):
            vd = s["video"].get("dur")
            if vd is not None and float(vd) < s["end"] - s["start"] - 0.05:
                errs.append(f"{nm}: video lasts {vd} s but the scene {s['end'] - s['start']:.2f} s, so the frame goes empty; "
                            "hold its last frame (ffmpeg -vf tpad=stop_mode=clone:stop_duration=0.5) and set dur to the scene length")
        if f == "talking-head":
            vd = s["video"].get("dur")
            if vd is not None and float(vd) < s["end"] - s["start"] - 0.05:
                errs.append(f"{nm}: the take lasts {vd} s but the scene {s['end'] - s['start']:.2f} s")
            if not s.get("head"):
                errs.append(f"{nm}: needs head {{top, chin, center_x}} from head_track.py, or effects land on the face")
            effs = s.get("effects", [])
            for i, e in enumerate(effs):
                k = e.get("kind")
                if k not in EFFECTS:
                    errs.append(f"{nm}: effect {i} kind {k!r} is not built; kinds: {', '.join(EFFECTS)}")
                    continue
                cue(s, f"effect {i} ({k})", e.get("at"))
                cue(s, f"effect {i} ({k}) out", e.get("out"))
                cue(s, f"effect {i} ({k}) word_at", e.get("word_at"))
                cue(s, f"effect {i} ({k}) strike_at", e.get("strike_at"))
                if (th_effects.behind(k) or th_effects.needs_cut(k)) and not s.get("cutout"):
                    errs.append(f"{nm}: effect {i} ({k}) sits behind or re-stages the presenter and needs cutout {{src}}")
                nxt = next((j for j in range(i + 1, len(effs)) if effs[j].get("kind") in EFFECTS and not th_effects.persistent(effs[j]["kind"])), None)
                if (nxt is not None and not th_effects.persistent(k)
                        and float(e.get("out", effs[nxt]["at"])) > float(effs[nxt]["at"]) + 0.01):
                    errs.append(f"{nm}: effect {i} ({k}) is still up when effect {nxt} enters; one effect at a time")
                if i and float(e["at"]) < float(effs[i - 1]["at"]):
                    errs.append(f"{nm}: effects are not in time order at {i}")
                errs += [f"{nm}: {m}" for m in th_effects.REGISTRY[k].lint(e, i)]
        if f == "presenter":
            for c in s.get("chips", []):
                cue(s, f"chip {c.get('text')}", c.get("at"))
            for k in ("fold_at", "exit_at"):
                cue(s, k, s.get(k))
            if s.get("cta"):
                cue(s, "cta", s["cta"].get("at"))
                if s["end"] - float(s["cta"]["at"]) < 1.5:
                    errs.append(f"{nm}: the cta pill needs at least 1.5 s on screen before the end")
    for s in sc:
        if s["form"] in ed_forms.JOBS:
            ed_forms.lint(s, cue, errs)
    caps = cfg.get("captions", [])
    times = [float(c[0]) for c in caps]
    if cfg.get("loop"):
        errs += loop_lint(cfg, sc, caps)
    if times != sorted(times):
        errs.append("captions are not in time order")
    if times and times[-1] > cfg["total_s"]:
        errs.append(f"a caption starts at {times[-1]} after total_s {cfg['total_s']}")
    return errs


def self_test():
    import copy
    base = json.loads((KIT.parent / "fixtures/meta-v3.scenes.json").read_text())
    fails = []
    def check(name, ok):
        print(("ok   " if ok else "FAIL ") + name)
        if not ok:
            fails.append(name)
    check("fixture lints clean", lint(base) == [])
    cfg = copy.deepcopy(base)
    cfg["captions"][0][1] = 'Text with "quotes" and </script> inside'
    b = Build(cfg); page = b.render()
    check("scene text cannot close the script tag", page.count("</script>") == 2)
    check("initial hides happen before the timeline", page.index("gsap.set(") < page.index("gsap.timeline("))
    check("exits are relative moves", '"-=480"' in page and "y: -480" not in page)
    check("footage shade sits in the timed scene layer", 'class="scene clip"' in page.split('class="shade"')[0].rsplit("<div", 2)[-2] if 'class="shade"' in page else False)
    check("captions are one element per phrase", page.count('class="c" id="cap') == len([c for c in cfg["captions"] if c[1]]))
    check("multi-word marked phrase", Build({**cfg, "scenes": [{**cfg["scenes"][1], "headline": "Meet *Muse Wonder*: (*fast*)!"}]}).render().count(" mw") == 3)
    bad = {
        "value over max": lambda c: c["scenes"][2]["rows"][0].__setitem__("values", [120, 70]),
        "four cards": lambda c: c["scenes"][5]["cards"].append(dict(c["scenes"][5]["cards"][0])),
        "video shorter than scene": lambda c: c["scenes"][5]["video"].__setitem__("dur", 7.0),
        "cue outside scene": lambda c: c["scenes"][4]["highlights"][0].__setitem__("at", 40.0),
        "footage without credit": lambda c: c["scenes"][0].pop("credit"),
        "gap between scenes": lambda c: c["scenes"][1].__setitem__("start", 3.9),
        "captions out of order": lambda c: c["captions"].reverse(),
    }
    for name, mutate in bad.items():
        c = copy.deepcopy(base); mutate(c)
        check(f"lint rejects {name}", bool(lint(c)))
    try:
        Build({**base, "theme": {"accent": 'red"}); alert(1); //'}}).render()
        check("bad colour rejected", False)
    except SystemExit:
        check("bad colour rejected", True)
    b = Build(base); b.render()
    check("every media path is collected", len(set(b.media)) >= 9)
    c = copy.deepcopy(base); c["scenes"][-1]["cta"] = {"text": "Follow for more like this", "at": 43.9, "kind": "follow"}
    check("cta pill renders on the close", 'class="cbox pcta"' in Build(c).render() and not lint(c))
    c["scenes"][-1]["cta"]["at"] = 44.6
    check("lint rejects a cta with under 1.5 s on screen", bool(lint(c)))
    # loop Shorts (rule 39): the close matches the opening, the ask leaves before the final line
    lp = copy.deepcopy(base); lp["loop"] = {"final_line_at": 43.0}
    loop_errs = [e for e in lint(lp) if e.startswith("loop:")]
    same = lp["scenes"][0].get("form") == lp["scenes"][-1].get("form")
    check("loop lint compares the closing form with the opening", bool(loop_errs) != same)
    lp["scenes"][-1]["cta"] = {"text": "Follow for more like this", "at": 41.0, "kind": "follow"}
    check("loop lint rejects an ask held into the final line", any("cta.until" in e for e in lint(lp)))
    lp["scenes"][-1]["cta"]["until"] = 43.0
    check("loop lint accepts an ask that leaves by the final line", not any("cta" in e for e in lint(lp) if e.startswith("loop:")))
    check("the pill's exit tween is written", 'opacity: 0, y: 40, duration: 0.3' in Build(lp).render())
    th = {"total_s": 12.0, "captions": [[0.1, "test"]], "scenes": [{"id": "take", "form": "talking-head", "start": 0, "end": 12.0,
          "video": {"src": "assets/take.mp4", "dur": 12.0}, "cutout": {"src": "assets/take.webm"},
          "head": {"top": 505, "chin": 1511, "center_x": 504}, "punches": [{"at": 4.0, "scale": 1.08}],
          "effects": [{"kind": "type-on", "at": 0.2, "text": "What did it read?"},
                      {"kind": "strike", "at": 2.5, "text": "LEARNING", "label": "the model isn't", "strike_at": 3.2},
                      {"kind": "deck", "at": 5.0, "cards": [{"title": "You"}, {"title": "Me"}, {"title": "All"}]},
                      {"kind": "file-drop", "at": 7.5, "files": [{"name": "notes.md"}, {"name": "MEMORY.md"}], "badge": "2 files"},
                      {"kind": "giant", "at": 10.0, "text": "CONTEXT", "label": "only as good as its"}]}]}
    page = Build(th).render()
    check("talking-head lints clean", lint(th) == [])
    check("type-on cursor is hidden until its cue", '"#s1-e0-cur"' in page.split("gsap.timeline(")[0])
    check("talking-head layers: take < behind < cut-out < front < captions",
          page.index('id="s1-base"') < page.index('id="s1-bh"') < page.index('id="s1-cut"') < page.index('id="s1-fr"') < page.index('id="capwrap"'))
    check("take and cut-out start together", 'id="s1-v" class="full clip" src="assets/take.mp4" muted playsinline data-start="0.00"' in page
          and 'id="s1-cv" class="full clip" src="assets/take.webm" muted playsinline data-start="0.00"' in page)
    check("punch-in moves take and cut-out together", 'tl.set("#s1-base, #s1-cut", { scale: 1.08 }' in page)
    for name, mutate in {"overlapping effects": lambda c: c["scenes"][0]["effects"][0].__setitem__("out", 3.0),
                         "behind effect without a cut-out": lambda c: c["scenes"][0].pop("cutout"),
                         "talking head without head box": lambda c: c["scenes"][0].pop("head"),
                         "unbuilt effect kind": lambda c: c["scenes"][0]["effects"].append({"kind": "not-a-kind", "at": 11.0}),
                         "word too long to sit behind the head": lambda c: c["scenes"][0]["effects"][4].__setitem__("text", "CONTEXTUALLY")}.items():
        c = copy.deepcopy(th); mutate(c)
        check(f"lint rejects {name}", bool(lint(c)))
    # small captions tuck under the chin (face-aware), auto punches alternate, landing hits keep their spacing
    fa = copy.deepcopy(th)
    fa.update({"caption_style": "small", "captions": [[0.1, "one two three four five six"], [3.6, "seven eight"], [5.0, "nine ten"],
                                                      [8.2, "eleven twelve"], [12.0, ""]],
               "_words": [(w, 0.1 + 0.4 * k) for k, w in enumerate("one two three four five six".split())]
                         + [("seven", 3.6), ("eight", 4.0), ("nine", 5.0), ("ten", 5.4), ("eleven", 8.2), ("twelve", 8.6)],
               "_head_frames": [{"t": x / 5, "face": [300, 900, 500, 660]} for x in range(60)], "_head_offset": 0})
    fa["scenes"][0]["auto_punch"] = True
    # one effect late in the scene: auto punches land in the free stretch before it, never inside its line
    fa["scenes"][0]["effects"] = [{"kind": "giant", "at": 8.0, "out": 11.5, "word_at": 8.4, "text": "CONTEXT", "label": "only as good as its"}]
    bfa = Build(fa); pg = bfa.render()
    check("small captions sit under the chin (bottom = 1920 - (1560 + 18 + 70))", "bottom: 272" in pg)
    check("auto punch alternates on sentences at least 3 s apart (3.6 punches in; 5.0 is too close and is skipped)",
          '{ scale: 1.06 }, 3.60)' in pg and '{ scale: 1.0 }, 5.00)' not in pg and '{ scale: 1.06 }, 5.00)' not in pg)
    check("no auto punch inside an effect's line (8.2 falls inside the giant word)",
          not re.search(r'tl\.set\("#s1-base, #s1-cut", \{ scale: [0-9.]+ \}, 8\.20\)', pg))
    gaps = [b[1] - a[1] for a, b in zip(bfa.sfx, bfa.sfx[1:])]
    check("landing hits only on big moments, at least 6 s apart (a pop per card was too much)",
          bool(bfa.sfx) and all(g >= 6.0 for g in gaps) and len(bfa.sfx) <= 2)
    check("planned landing is labelled on the picture timeline", f'tl.addLabel("sfx-hit:s1-e0:{SFX_DEFAULT}", 8.4)' in pg)
    # every registered effect kind: its module's EXAMPLE builds and lints clean on its own (new modules are tested
    # the moment they exist), and its effect is wrapped in #<eid> so the builder's exit can remove it
    examples = th_effects.examples()
    for kind in th_effects.kinds():
        ex = examples.get(kind)
        if not ex:
            check(f"effect kind {kind} has an EXAMPLE", False)
            continue
        one = copy.deepcopy(th)
        one["scenes"][0]["effects"] = [{**ex, "at": 1.0, "out": 6.0}]
        errs = lint(one)
        try:
            pg = Build(one).render()
            ok = 'id="s1-e0' in pg and not errs
        except Exception as exc:  # a module that raises is a failure, not a crash of the whole self-test
            ok, errs = False, [repr(exc)]
        check(f"effect kind {kind} example builds and lints clean{'' if ok else ': ' + '; '.join(errs)}", ok)
    clash = css_collisions()
    check("no effect module styles a class the builder styles" + (f": {clash}" if clash else ""), not clash)
    print(f"self-test: {'PASS' if not fails else 'FAIL ' + ', '.join(fails)}")
    sys.exit(1 if fails else 0)


CLIP_TAG = re.compile(r'<(\w+)\b([^<>]*?\bdata-start="([-\d.]+)"[^<>]*?)(/?)>')


def window_page(page: str, a: float, b: float) -> str:
    """The same page showing only timeline seconds a..b (window.html, for a one-beat re-render; splice_beat.py puts
    the result back into the full picture). Clips are re-timed to the window (a clip that began earlier starts at 0,
    a video with its media offset moved on); clips wholly outside it are switched off (media removed, so the renderer
    does not wait for videos it will never show; other layers lose the clip class and are hidden);
    the main timeline is built unchanged and a wrapper timeline seeks it from a to b, so every cue keeps its absolute
    time and the frame at window time x is the full render's frame at a + x."""
    w = b - a
    # HyperFrames renders ceil(duration x 30) frames: a quarter frame under the frame count, so a rounding hair in
    # the keyframe times never adds a frame (the splice needs exactly the frames it replaces)
    root_d = (round(w * 30) - 0.25) / 30

    def fix(m):
        tag, attrs, s = m.group(1), m.group(2), float(m.group(3))
        dm = re.search(r'\bdata-duration="([-\d.]+)"', attrs)
        if not dm:
            return m.group(0)
        d = float(dm.group(1))
        if "data-composition-id" in attrs:
            attrs = attrs.replace(dm.group(0), f'data-duration="{root_d:.4f}"')
        elif s + d <= a + 1e-6 or s >= b - 1e-6:
            if tag in ("video", "img"):
                return "<!--off-->"
            attrs = re.sub(r'\s*\bdata-(start|duration|track-index|media-start)="[^"]*"', "", attrs)
            attrs = re.sub(r'(class="[^"]*?)\s*\bclip\b', r"\1", attrs).replace(" src=", " data-off-src=")
            attrs += ' style="display:none"'
        else:
            cut, ns, nd = max(0.0, a - s), max(s, a) - a, min(s + d, b) - max(s, a)
            attrs = re.sub(r'\bdata-start="[-\d.]+"', f'data-start="{ns:.4f}"', attrs, count=1)
            attrs = attrs.replace(dm.group(0), f'data-duration="{nd:.4f}"')
            if tag == "video" and cut:
                ms = re.search(r'\bdata-media-start="([-\d.]+)"', attrs)
                if ms:
                    attrs = attrs.replace(ms.group(0), f'data-media-start="{float(ms.group(1)) + cut:.4f}"')
                else:
                    attrs += f' data-media-start="{cut:.4f}"'
        return f"<{tag}{attrs}{m.group(4)}>"

    head, sep, script = page.rpartition("<script>")
    old = 'window.__timelines["main"] = tl;\n      tl.seek(0);'
    if old not in script:
        sys.exit("window: the page's timeline registration has changed; update window_page")
    # the wrapper seeks the main timeline through a setter, exactly as the full render's seek does. Tweening the
    # timeline's own time left elements un-hidden before their entrance (probe 2026-11-11), and an onUpdate does not
    # run on a seek. It sets tl.time(), not tl.seek(): a seek suppresses the onUpdate callbacks that counters and
    # canvas effects draw from, and the renderer does not. Times are snapped to 1e-5 s so a frame that sits on a cue lands on it, as in the full render.
    script = script.replace(old, 'tl.seek(0);\n      const win = gsap.timeline({ paused: true });\n      let winAt = 0;\n'
                            f'      const winPx = {{ get x() {{ return winAt; }}, set x(v) {{ winAt = v; tl.time(Math.round(({a!r} + v) * 1e5) / 1e5); }} }};\n'
                            f'      win.fromTo(winPx, {{ x: 0 }}, {{ x: {w!r}, duration: {w!r}, ease: "none" }}, 0);\n'
                            '      window.__timelines["main"] = win;\n      win.seek(0);')
    return CLIP_TAG.sub(fix, head).replace("<!--off--></video>", "").replace("<!--off-->", "") + sep + script


def main():
    if "--self-test" in sys.argv:
        self_test()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenes", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--window", nargs=2, type=float, metavar=("START", "END"),
                    help="also write window.html: the same page showing only these timeline seconds (one-beat re-render; "
                         "take the times from splice_beat.py window so they sit on the old picture's keyframes)")
    a = ap.parse_args()
    cfg = json.loads(a.scenes.read_text())
    if cfg.get("caption_words"):  # path to narration timing.json, relative to scenes.json: word-by-word captions
        tj = json.loads((a.scenes.parent / cfg["caption_words"]).read_text())
        cfg["_words"] = [(w["w"], float(w["t_s"])) for ln in tj["lines"] for w in ln["words"]]
    for sc in cfg.get("scenes", []):  # talking-head: per-frame head boxes, relative to scenes.json
        if sc.get("head_track"):
            cfg["_head_frames"] = json.loads((a.scenes.parent / sc["head_track"]).read_text())["frames"]
            cfg["_head_offset"] = float(sc["start"])
        if sc.get("hand_track"):  # per-frame palm positions (hand_track.py), for effects that react to his hands
            from tools.motion.runtime.reactive import tracks  # make-reactive-effects owns the track format
            cfg["_hand_frames"] = tracks.load(a.scenes.parent / sc["hand_track"])
            cfg["_hand_offset"] = float(sc["start"])
    errs = lint(cfg)
    if errs:
        sys.exit("scenes.json problems:\n  " + "\n  ".join(errs))
    b = Build(cfg)
    page = b.render()
    missing = sorted({m for m in b.media if not (a.out / m).exists()})
    if missing:
        sys.exit("missing media (paths are relative to the build folder):\n  " + "\n  ".join(missing))
    vend = a.out / "assets/vendor"
    vend.mkdir(parents=True, exist_ok=True)
    for f in (KIT / "vendor").iterdir():
        if f.is_file() and not re.match(r"^gsap-[0-9].*\.min\.js$", f.name, re.I):
            shutil.copy2(f, vend / f.name)  # always refresh, so kit updates reach existing builds
    from tools.motion.runtime.gsap_resolver import resolve_gsap
    _gsap_path, _ = resolve_gsap(search_roots=[a.out, engine_root()])
    if _gsap_path is not None:
        shutil.copy2(_gsap_path, vend / "gsap.min.js")
    if cfg.get("theme", {}).get("voice2", "serif") == "serif":
        shutil.copy2(MOTION_VENDOR.parent / "fonts/SourceSerif4-Italic.ttf", vend / "SourceSerif4-Italic.ttf")
    for r in b.runtimes:  # canvas runtimes an effect asked for (PixiJS, orbs), pinned in lib/motion/vendor
        for f in RUNTIMES[r]:
            shutil.copy2(MOTION_VENDOR / f, vend / f)
    (a.out / "index.html").write_text(page)
    if a.window:
        (a.out / "window.html").write_text(window_page(page, *a.window))
    # where each effect went, read later by verify_short_render.py (a zoom-through's planned dip to black is not a fault)
    (a.out / "placements.json").write_text(json.dumps(b.placements, indent=0))
    # Refresh even an empty cue list so rebuilding a silent cut clears any previous cues.
    (a.out / "sfx-cues.json").write_text(json.dumps(b.sfx, indent=0))
    print(json.dumps({"index": str(a.out / "index.html"), "scenes": len(cfg["scenes"]), "total_s": cfg["total_s"], "tweens": len(b.js),
                      **({"placements": b.placements} if b.placements else {})}))
    if a.check:
        # the take itself first: stray frames of another shot at its ends, empty cut-out frames, a cut-out out of
        # sync (sampler v03: both ends of the v8 take were another video, and its cut-out ran a frame late)
        for sc in cfg["scenes"]:
            if sc["form"] == "talking-head":
                cmd = [sys.executable, str(Path(__file__).with_name("check_take.py")), str(a.out / sc["video"]["src"])]
                if sc.get("cutout"):
                    cmd += ["--cutout", str(a.out / sc["cutout"]["src"])]
                tk = subprocess.run(cmd, capture_output=True, text=True)
                if tk.returncode:
                    probs = json.loads(tk.stdout).get("problems", []) if tk.stdout.strip().startswith("{") else [tk.stderr[-400:]]
                    sys.exit(f"{sc.get('id', 'talking-head')}: the take is not clean:\n  " + "\n  ".join(probs) +
                             "\n  fix with check_take.py --fix and point the scene at the .clean copies")
        try:
            r = subprocess.run(["npx", "--yes", HF, "check"], cwd=a.out)
        except FileNotFoundError:
            sys.exit("npx not found: install Node to run hyperframes check")
        if r.returncode:
            sys.exit(r.returncode)
        # then measure the built page frame by frame: text crowding text, overlays covering a page's own lines
        lay = subprocess.run([sys.executable, str(Path(__file__).with_name("check_layout.py")), str(a.scenes), "--build", str(a.out)])
        if lay.returncode:
            sys.exit(lay.returncode)
        # and at full frame rate: jolts and a take that jumps under a graphic only show between two frames
        mot = subprocess.run([sys.executable, str(Path(__file__).with_name("check_motion.py")), str(a.scenes), "--build", str(a.out)])
        if mot.returncode:
            sys.exit(mot.returncode)
        # and the same moments seeked in three orders must give the same frame (the relative lift-outs are allowed
        # in the composed lint profile; this is the proof they carry no state between seeks)
        from tools.motion.runtime.determinism import seek_check
        det = seek_check(a.out, a.out / "determinism-check.json")
        for f_ in det["flags"]:
            print(f"{f_['severity']:6} {f_['check']:22} {f_['at']:6.2f}s  {f_['detail'][:160]}\n       fix: {f_['fix']}")
        print(f"{'FAIL' if det['passed'] is False else 'PASS' if det['passed'] else 'NOT RUN'}: seek-order determinism "
              f"({det.get('why') or ', '.join(det.get('orders') or [])}) -> {a.out / 'determinism-check.json'}")
        sys.exit(1 if det["passed"] is False else 0)


if __name__ == "__main__":
    main()
