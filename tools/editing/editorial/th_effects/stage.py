"""Stage effects: the presenter becomes a card at the bottom of the frame and the space above him is a stage for the
line's graphic. From the 2026-10-20 Kallaway study (creator-studies/2026-10-kallaway/layout-study.md), the version of
"my head breaking out of the frame" Sid pointed at ("this one bruh") after frame-break looked wrong on his close-up.

  stage-split   the full frame dissolves into a wide card anchored to the bottom (x 70-1010, top edge y 1407, open at
                the bottom), only his crown crossing the card's top edge (about 80 px); above, a near-black dot-grid
                stage with a title and items that build step by step (or `race`: two lanes racing, 2026-10-22); one caption word at a time just above his
                head; it dissolves back to the full frame at the end (enter: "glide" moves the card in instead)

The reference's card is his landscape camera: a mid-shot with room on both sides. Sid's 9:16 takes are crops of a
landscape source (the twin renders at 1920x1080; claude-edits' take is x 656, full height, scaled 1.778), so with
`wide: {"src", "x0", "crop_scale", "offset", "cut"}` (offset: the source's time minus the take's, 0.067 s for the
twin's take v2; cut: a matte of that source, made with remove-background, clean_matte.py and crown_matte.py) the card
plays that landscape source and the 9:16 cut-out is moved onto it with
the same mapping. Without it the card is the take itself at about 0.37 scale, 40% of the frame wide (honest, but
narrow: preview 2026-10-20). The cut-out is clipped to just above the card's edge, so only the crown is matted: the
less hair edge on screen, the less a matte flaw shows (why frame-break failed on his long hair).
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from ._common import esc, t
from ._head import OX, OY, choke, face_in, punch_before, wraps

KINDS = ("stage-split",)
RESTAGE = ("stage-split",)
NEEDS_CUT = ("stage-split",)
OWN_LABEL = ("stage-split",)

CARD_TOP, BREAK, GUTTER, RADIUS = 1407, 80, 70, 30
MORPH, EASE = 0.5, '"power3.inOut"'  # the dissolve (Sid's pick, 2026-10-21); a glide wants morph 1.1, ease sine.inOut
DOTS = "radial-gradient(circle, rgba(255,255,255,.08) 1.3px, transparent 1.9px) 0 0 / 24px 24px, #060606"
GLOW = "0 0 26px rgba(255,255,255,.3), 0 0 2px rgba(255,255,255,.5)"

CSS = """
.th-ss-stage { position: absolute; inset: 0; }
.th-ss-title { position: absolute; left: 96px; width: 888px; text-align: center; color: #fff; }
.th-ss-title b { display: block; font-weight: 800; font-size: 74px; letter-spacing: -0.035em; line-height: 1.02; }
.th-ss-title i { display: block; font-family: var(--voice2); font-style: italic; font-weight: 400; font-size: 100px; letter-spacing: -0.02em; line-height: 1.02; }
.th-ss-title u { display: block; height: 5px; width: 66%; margin: 12px auto 0; background: var(--accent); text-decoration: none; border-radius: 3px; box-shadow: 0 0 14px var(--accent); }
.th-ss-item { position: absolute; left: 0; width: 1080px; display: flex; justify-content: center; align-items: center; gap: 26px; color: #fff; font-weight: 700; font-size: 58px; letter-spacing: -0.025em; }
.th-ss-item s { width: 46px; height: 46px; border-radius: 50%; box-sizing: border-box; border: 6px solid var(--accent-hi); box-shadow: 0 0 22px var(--accent), inset 0 0 10px var(--accent); text-decoration: none; flex: none; }
.th-ss-word { position: absolute; left: 0; width: 1080px; text-align: center; color: #fff; font-weight: 900; font-size: 190px; letter-spacing: -0.045em; line-height: 1; }
.th-ss-lane { position: absolute; left: 110px; width: 860px; color: #fff; }
.th-ss-lane b { font-weight: 800; font-size: 52px; letter-spacing: -0.025em; }
.th-ss-lane span { font-weight: 600; font-size: 34px; color: rgba(255,255,255,.62); margin-left: 14px; }
.th-ss-lane .trk { position: relative; margin-top: 16px; height: 58px; border-radius: 29px; background: rgba(255,255,255,.12); overflow: hidden; }
.th-ss-lane .run { position: absolute; left: 0; top: 0; height: 58px; width: 860px; border-radius: 29px; transform-origin: 0 50%; }
.th-ss-fin { position: absolute; left: 960px; width: 5px; background: repeating-linear-gradient(180deg, rgba(255,255,255,.75) 0 16px, transparent 16px 32px); }
.th-ss-cap { position: absolute; left: 0; width: 1080px; text-align: center; color: #fff; font-weight: 800; font-size: 56px; letter-spacing: -0.025em; }
"""

EXAMPLE = {
    "stage-split": {"kind": "stage-split", "out": 4.0, "title": "How it edits", "title2": "from my notes",
                    "items": [{"text": "Study the reels"}, {"text": "Build the effects"}, {"text": "Fix from notes"}]},
}


def _geometry(ctx, e):
    """Where everything lands. Returns a dict: the card box, the clip's size and offset inside it (wide mode), and the
    scale and shift that put the 9:16 take and cut-out onto it."""
    fx, fy, fw, fh = face_in(ctx)
    top, chin, cx = ctx.top, fy + fh, fx + fw / 2
    card_top = float(e.get("card_top", CARD_TOP))
    head = card_top - float(e.get("break", BREAK))
    g = {"card_top": card_top, "head": head}
    wide = e.get("wide")
    if wide:
        x0, cs = float(wide.get("x0", 0)), float(wide.get("crop_scale", 1.7778))
        lw, lh = float(wide.get("width", 1920)), float(wide.get("height", 1080))
        # the head (top to chin) about 55% of the card's height, as in the reference; never short of the card
        k = float(e.get("scale", 0.55 * (1920 - head) / ((chin - top) / cs)))
        vtop = head - top / cs * k
        k = max(k, (1920 - vtop) / lh * 1.0001, (1080 - 2 * GUTTER) / lw)
        vtop = head - top / cs * k
        vleft = OX - (cx / cs + x0) * k
        vleft = min(GUTTER, max(1080 - GUTTER - lw * k, vleft))  # the clip always covers the card
        s = k / cs  # the 9:16 take's pixels on screen
        g.update(x0s=GUTTER, x1s=1080 - GUTTER, k=k, vleft=vleft, vtop=vtop, lw=lw * k, lh=lh * k, s=s,
                 tx=vleft + x0 * k - OX + OX * s, ty=vtop - OY + OY * s)
    else:
        s = float(e.get("scale", max(0.3, min(0.9, (1920 - head) / ((chin - top) * 1.45)))))
        g.update(x0s=OX - OX * s, x1s=OX + OX * s, s=s, tx=0.0, ty=head - OY - (top - OY) * s)
    return g


def _rect(y0, x0, x1, r):
    """clip-path: a rect from y0 down past the frame's bottom, rounded top corners only."""
    return (f"path('M{x0:.1f},{y0 + r:.1f} A{r:.1f},{r:.1f} 0 0 1 {x0 + r:.1f},{y0:.1f} L{x1 - r:.1f},{y0:.1f} "
            f"A{r:.1f},{r:.1f} 0 0 1 {x1:.1f},{y0 + r:.1f} L{x1:.1f},4000 L{x0:.1f},4000 Z')")


def _caption_words(ctx, until):
    return [(w, float(tt)) for w, tt in (ctx.build.cfg.get("_words") or []) if ctx.at - 0.05 <= float(tt) < until]


def render(ctx, e):
    """The way in and out is a move, not a cut (Sid on the first preview, 2026-10-20: "the transition feels very
    off"; the reference's hard cuts work in a video that lives on the stage, not in one that is mostly full frame).
    With a landscape source the card starts as the full frame (the landscape placed where the 9:16 crop shows it) and
    glides to its place over MORPH s with the phone push's soft ease, the room widening in at the sides, the stage
    behind it from the start, his crown rising out over the edge as it passes. A first try that shrank the 9:16 take
    instead showed the room above his head as a tall box and a second, smaller Sid in the card (2026-10-20). Out:
    the same glide in reverse, ending just before the builder's exit."""
    eid, at, out, sid = ctx.eid, ctx.at, ctx.out, ctx.sid
    g = _geometry(ctx, e)
    s, card_top = g["s"], g["card_top"]
    D = float(e.get("morph", MORPH))
    EASE = f'"{e["ease"]}"' if e.get("ease") else globals()["EASE"]
    end = out if ctx.holds_to_end() else out - 0.2  # the builder lifts #eid out over its last 0.2 s
    settled, back = at + D, max(at + D + 0.4, end - D)
    base, cut = f"#{sid}-base", f"#{sid}-cut"
    wide = e.get("wide")
    parts = []
    if wide:
        # The card IS the take at first: the landscape source placed exactly where the 9:16 crop shows it (x0 and
        # crop_scale), filling the frame. Box and clip then glide to the card together, so the room widens in at the
        # sides and nothing doubles; the 9:16 take hides under it until the card comes back to full frame.
        cs, x0 = float(wide.get("crop_scale", 1.7778)), float(wide.get("x0", 0))
        lw0, lh0 = float(wide.get("width", 1920)) * cs, float(wide.get("height", 1080)) * cs
        vl0 = -x0 * cs
        # transforms and clip-paths only (left/top tweens snap to whole pixels: HyperFrames lint); every box is the
        # full frame, the card's shape is its clip, and the clip inside moves by translate and scale from its top left
        clip0 = "inset(0px 0px 0px 0px round 0px 0px 0px 0px)"
        clip1 = f"inset({card_top:.1f}px {g['x0s']:.1f}px 0px {1080 - g['x1s']:.1f}px round {RADIUS}px {RADIUS}px 0px 0px)"
        k = g["lw"] / lw0
        mv0, mv1 = "x: 0, y: 0, scale: 1", f"x: {g['vleft'] - vl0:.2f}, y: {g['vtop']:.2f}, scale: {k:.5f}"
        vid = f"left:{vl0:.1f}px;top:0;width:{lw0:.1f}px;height:{lh0:.1f}px;transform-origin:0 0"
        ms = at - float(ctx.scene["start"]) + float(wide.get("offset", 0))
        full = "left:0;top:0;width:1080px;height:1920px;overflow:hidden"
        parts.append(("video", {"id": f"{eid}-card", "src": wide["src"], "at": at, "dur": max(0.5, out - at),
                                "media_start": ms, "level": "behind", "style": full}))
        ctx.build.media.append(wide["src"])
        ctx.js(f'tl.set("#{eid}-card-m", {{ attr: {{ style: "position:absolute;{vid}" }} }}, {t(at)});')
        moves = [(f"#{eid}-card", f'clipPath: "{clip0}"', f'clipPath: "{clip1}"'), (f"#{eid}-card-m", mv0, mv1)]
        if wide.get("cut"):
            # the crown: the same clip's matte, shown only above the card's top edge as the edge moves, so his head
            # rises out over the edge as the edge passes it
            parts.append(("video", {"id": f"{eid}-crown", "src": wide["cut"], "at": at, "dur": max(0.5, out - at),
                                    "media_start": ms, "level": "behind", "style": full}))
            ctx.build.media.append(wide["cut"])
            ctx.js(f'tl.set("#{eid}-crown-m", {{ attr: {{ style: "position:absolute;{vid}" }} }}, {t(at)});')
            moves += [(f"#{eid}-crown", 'clipPath: "inset(0px 0px 1920px 0px)"', f'clipPath: "inset(0px 0px {1920 - card_top - 2:.1f}px 0px)"'),
                      (f"#{eid}-crown-m", mv0, mv1)]
            ctx.hide(f"#{eid}-crown")
        ctx.hide(f"#{eid}-card")
        ctx.hide(f"#{eid}-st")
        shown = [f"#{eid}-card", f"#{eid}-st"] + ([f"#{eid}-crown"] if wide.get("cut") else [])
        if e.get("enter", "dissolve") == "dissolve":
            # The default. Sid on preview 2 (2026-10-20): the glide read as steps, "you make me smaller... I'm in the
            # box, and then my head comes out... cut, cut, cut"; between a dissolve and a slow glide he picked the
            # dissolve ("the first one is better", 2026-10-21). Nothing moves: the finished layout (card in place,
            # crown out) dissolves in over the full frame, and back out.
            # set on the cue, not at 0: the clips mount at their start, and a style set before that is lost
            for sel, f0, f1 in moves:
                ctx.js(f'tl.set("{sel}", {{ {f1} }}, {t(at)});')
            for sel in shown + [f"!{cut}"]:
                rev = sel.startswith("!")
                sel = sel.lstrip("!")
                a, b = (1, 0) if rev else (0, 1)
                # one frame late for the cut-out: the builder shows it on the effect's cue, which would win a tie
                ctx.js(f'tl.fromTo("{sel}", {{ opacity: {a} }}, {{ opacity: {b}, duration: {D}, ease: "sine.inOut", immediateRender: false }}, {t(at + (0.034 if rev else 0))});')
                ctx.js(f'tl.fromTo("{sel}", {{ opacity: {b} }}, {{ opacity: {a}, duration: {D}, ease: "sine.inOut", immediateRender: false }}, {t(back)});')
        else:
            for sel in shown:
                ctx.js(f'tl.set("{sel}", {{ opacity: 1 }}, {t(at)}); tl.set("{sel}", {{ opacity: 0 }}, {t(back + D)});')
            for sel, f0, f1 in moves:
                ctx.js(f'tl.set("{sel}", {{ {f0} }}, 0);')
                ctx.js(f'tl.fromTo("{sel}", {{ {f0} }}, {{ {f1}, duration: {D}, ease: {EASE}, immediateRender: false }}, {t(at)});')
                ctx.js(f'tl.fromTo("{sel}", {{ {f1} }}, {{ {f0}, duration: {D}, ease: {EASE}, immediateRender: false }}, {t(back)});')
            # the 9:16 take and its cut-out sit under the card the whole time (same picture at both ends)
            for sel in (base, cut):
                ctx.js(f'tl.set("{sel}", {{ opacity: 0 }}, {t(at + 0.04)}); tl.set("{sel}", {{ opacity: 1 }}, {t(back + D - 0.04)});')
    else:
        # no landscape source: the take itself shrinks into a card its own width
        punch = punch_before(ctx)
        w = wraps(ctx)
        yt = (card_top - (OY - OY * s + g["ty"])) / s
        full, card = _rect(0, 0, 1080, 0), _rect(yt, 0, 1080, RADIUS / s)
        ctx.js(f'tl.set("{base}", {{ zIndex: 3 }}, {t(at)});')
        ctx.js(f'tl.to("{w}", {{ scale: {s:.4f}, x: {g["tx"]:.1f}, y: {g["ty"]:.1f}, duration: {D}, ease: {EASE} }}, {t(at)});')
        ctx.js(f'tl.to("{w}", {{ scale: {punch}, x: 0, y: 0, duration: {D}, ease: {EASE} }}, {t(back)});')
        ctx.js(f'tl.fromTo("{base}", {{ clipPath: "{full}" }}, {{ clipPath: "{card}", duration: {D}, ease: {EASE}, immediateRender: false }}, {t(at)});')
        ctx.js(f'tl.fromTo("{base}", {{ clipPath: "{card}" }}, {{ clipPath: "{full}", duration: {D}, ease: {EASE}, immediateRender: false }}, {t(back)});')
        ctx.js(f'tl.set("{cut}", {{ clipPath: "inset(0px 0px {1920 - yt - 6 / s:.1f}px 0px)" }}, {t(at)});')
        for sel in (base, cut):
            ctx.js(f'tl.set("{sel}", {{ clearProps: "clipPath,zIndex" }}, {t(back + D)});')
        ctx.hide(f"#{eid}-st")
        ctx.js(f'tl.to("#{eid}-st", {{ opacity: 1, duration: {D}, ease: "sine.inOut" }}, {t(at)}); '
               f'tl.to("#{eid}-st", {{ opacity: 0, duration: {D}, ease: "sine.inOut" }}, {t(back)});')
    ctx.js(f'tl.to("#capwrap", {{ opacity: 0, duration: 0.2, ease: "sine.inOut" }}, {t(at)}); '
           f'tl.to("#capwrap", {{ opacity: 1, duration: 0.2, ease: "sine.inOut" }}, {t(back + D * 0.6)});')

    st = []
    if not wide:  # the take itself is the card: the stage must not cover it, so it is drawn round it
        st.append(f'<div class="th-ss-stage" style="background:{DOTS};{_hole(g)}"></div>')
    else:
        st.append(f'<div class="th-ss-stage" style="background:{DOTS}"></div>')
    y = int(e.get("title_y", 290))
    if e.get("title"):
        u = "<u></u>" if e.get("underline", True) else ""
        i2 = f"<i>{esc(e['title2'])}</i>" if e.get("title2") else ""
        st.append(f'<div class="th-ss-title" id="{eid}-t" style="top:{y}px"><b>{esc(e["title"])}</b>{i2}{u}</div>')
        ctx.enter(f"#{eid}-t", at + D * 0.6, "y: 24", 0.45)
        y += 250 if e.get("title2") else 140
    if e.get("word"):
        st.append(f'<div class="th-ss-word" id="{eid}-w" style="top:{y + 130}px;text-shadow:{GLOW}">{esc(e["word"])}</div>')
        ctx.enter(f"#{eid}-w", float(e.get("word_at", settled)), "scale: 0.9", 0.45)
    race = e.get("race")
    if race:
        # two lanes racing on the stage, light on dark (ai-security-race, 2026-10-22: "find them before the bad guys");
        # each surges in three seeded legs so the lead changes and nobody has won yet; seeded here, never in the page
        import random
        rng = random.Random(f"{eid}-race")
        r_at, r_dur = float(race.get("at", settled)), float(race.get("dur", 2.4))
        cols = ["var(--accent-hi)", "#ff6a5a"]
        y_l = y + 40
        for k, ln in enumerate((race.get("lanes") or [])[:2]):
            st.append(f'<div class="th-ss-lane" id="{eid}-ln{k}" style="top:{y_l + k * 200:.0f}px"><b>{esc(ln["name"])}</b><span>{esc(ln.get("verb", ""))}</span>'
                      f'<div class="trk"><div class="run" id="{eid}-run{k}" style="background:{ln.get("color", cols[k])};box-shadow:0 0 22px {ln.get("color", cols[k])}"></div></div></div>')
            ctx.enter(f"#{eid}-ln{k}", float(ln.get("at", r_at - 0.4 + 0.12 * k)), "y: 24", 0.35)
            ctx.js(f'tl.set("#{eid}-run{k}", {{ scaleX: 0.03 }}, {t(at)});')
            x = 0.03
            for leg in range(3):
                x = min(0.96, x + rng.uniform(0.2, 0.32))
                ctx.js(f'tl.to("#{eid}-run{k}", {{ scaleX: {x:.3f}, duration: {r_dur / 3:.3f}, ease: "power2.inOut" }}, {t(r_at + leg * r_dur / 3)});')
        st.append(f'<div class="th-ss-fin" id="{eid}-fin" style="top:{y_l - 10:.0f}px;height:{400:.0f}px"></div>')
        ctx.enter(f"#{eid}-fin", r_at - 0.3, "y: 0", 0.3)
        y = y_l + 420
    items = e.get("items") or []
    if items:
        span = g["head"] - 150 - y  # the room between the title and the caption above his head
        gap = min(130, span / max(1, len(items)))
        y0 = y + (span - gap * len(items)) / 2 + gap * 0.2
        hold = max(0.6, back - settled - 0.4)
        for k, it in enumerate(items):
            iat = float(it.get("at", settled + k * hold / max(1, len(items))))
            st.append(f'<div class="th-ss-item" id="{eid}-i{k}" style="top:{y0 + k * gap:.0f}px;text-shadow:{GLOW}"><s></s>{esc(it["text"])}</div>')
            ctx.enter(f"#{eid}-i{k}", iat, "y: 18", 0.35)
    # one caption word at a time, white, no pill, just above his head, while the card holds
    caps, words = [], _caption_words(ctx, back)
    for k, (word, wt) in enumerate(words):
        nxt = words[k + 1][1] if k + 1 < len(words) else back
        on, off = max(settled - 0.1, wt), min(back, nxt)
        if off <= on:
            continue
        caps.append(f'<div class="th-ss-cap" id="{eid}-c{k}" style="top:{g["head"] - 96:.0f}px;text-shadow:0 2px 14px rgba(0,0,0,.6)">{esc(word)}</div>')
        ctx.hide(f"#{eid}-c{k}")
        ctx.js(f'tl.set("#{eid}-c{k}", {{ opacity: 1 }}, {t(on)}); tl.set("#{eid}-c{k}", {{ opacity: 0 }}, {t(off)});')
    ctx.place({"effect": ctx.i, "kind": "stage-split", "wide": bool(wide), "scale": round(s, 3), "morph": D,
               "card": [round(g["x0s"]), round(card_top), round(g["x1s"] - g["x0s"]), round(1920 - card_top)], "head_top": round(g["head"])})
    return [("behind", f'<div id="{eid}">{choke(ctx, at, back + D)}<div id="{eid}-st">{"".join(st)}</div></div>'),
            ("front", f'<div id="{eid}-f">{"".join(caps)}</div>')] + parts


def _hole(g):
    """A mask that keeps the stage everywhere except the card (the take shows through it)."""
    x0, x1, y0 = g["x0s"], g["x1s"], g["card_top"]
    m = (f"linear-gradient(#000,#000) 0 0/1080px {y0:.0f}px no-repeat, linear-gradient(#000,#000) 0 0/{x0:.0f}px 1920px no-repeat, "
         f"linear-gradient(#000,#000) {x1:.0f}px 0/{1080 - x1:.0f}px 1920px no-repeat")
    return f"-webkit-mask:{m};mask:{m};"


def lint(e, i):
    errs = []
    wide = e.get("wide")
    if wide is not None and not (isinstance(wide, dict) and wide.get("src")):
        errs.append(f"effect {i} stage-split wide is {{src, x0, crop_scale}}: the landscape source the 9:16 take was cropped from")
    if "scale" in e and not 0.2 <= float(e["scale"]) <= 0.95:
        errs.append(f"effect {i} stage-split scale must be 0.2 to 0.95")
    if not 30 <= float(e.get("break", BREAK)) <= 200:
        errs.append(f"effect {i} stage-split break (px of head over the card) must be 30 to 200")
    if e.get("enter", "dissolve") not in ("glide", "dissolve"):
        errs.append(f"effect {i} stage-split enter is glide (the card moves into place) or dissolve (the layout fades in)")
    if not 0.3 <= float(e.get("morph", MORPH)) <= 2.0:
        errs.append(f"effect {i} stage-split morph (the way in and out, s) must be 0.3 to 2.0")
    if e.get("race") and len(e["race"].get("lanes") or []) != 2:
        errs.append(f"effect {i} stage-split race takes exactly 2 lanes")
    if e.get("race") and len(e.get("items") or []) > 2:
        errs.append(f"effect {i} stage-split with a race takes at most 2 items under it")
    if len(e.get("items") or []) > 6:
        errs.append(f"effect {i} stage-split takes at most 6 items")
    if "out" in e and float(e["out"]) - float(e["at"]) < 2.0:
        errs.append(f"effect {i} stage-split needs 2 s or more (it is a stretch, not a flash)")
    return errs
