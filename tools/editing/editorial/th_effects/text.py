"""Text effects: type-on (a line typing in the headroom), strike (a word dropped behind the head, then struck),
giant (the thesis word behind the head). strike and giant fall back to a paper slab in front, over the hair, when
the head fills the top of the frame on that line (2026-10-18 test: a lean-in close has no headroom)."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from ._common import IN, OUT, esc, js_json, t  # noqa: F401

KINDS = ("type-on", "strike", "giant")
BEHIND = ("strike", "giant")
OWN_LABEL = ("strike", "giant")

CSS = """
.th-type { font-weight: 800; font-size: 74px; letter-spacing: -0.035em; line-height: 1.04; color: var(--ink); }
.th-type .ch { visibility: hidden; }
.th-type .cw { position: relative; display: inline-block; width: 0; height: 0.82em; vertical-align: -0.06em; }
.th-type .cw i { position: absolute; top: 0; left: 6px; width: 0.5em; height: 100%; background: var(--accent); opacity: 0; }
.th-type.th-slab { padding: 12px 34px 16px; }
.th-big { font-weight: 900; letter-spacing: -0.05em; line-height: 0.9; color: var(--ink); white-space: nowrap; }
.th-big .lt { display: inline-block; }
.th-slab { overflow: hidden; padding: 6px 34px 14px; border-radius: 28px; background: rgba(250,250,248,.96); box-shadow: 0 18px 40px rgba(25,23,20,.18); }
.th-slab-lab { padding-top: 14px; padding-bottom: 14px; font-weight: 500; font-size: 30px; letter-spacing: -0.01em; line-height: 1.2; color: var(--graphite); text-align: center; }
.th-strike { position: absolute; left: -12px; right: -12px; top: 46%; height: 20px; border-radius: 10px; background: #ff4b3a; transform-origin: 0 50%; }
"""

EXAMPLE = {
    "type-on": {"kind": "type-on", "text": "What did it read?", "label": "Ask it backwards"},
    "strike": {"kind": "strike", "text": "LEARNING", "label": "The model isn't"},
    "giant": {"kind": "giant", "text": "CONTEXT", "label": "only as good as its"},
}


def render(ctx, e):
    eid, at, out, label = ctx.eid, ctx.at, ctx.out, ctx.label
    if e["kind"] == "type-on":
        # letters hold their place from the start (visibility, not display) and the caret is one zero-width mark per
        # gap, so the centred line never re-centres while it types (title-card's letters slid 28-71 px a key)
        text = e["text"]
        chars = "".join(f'<span class="ch" id="{eid}c{j}">{"&nbsp;" if ch == " " else esc(ch)}</span><span class="cw"><i id="{eid}k{j}"></i></span>'
                        for j, ch in enumerate(text))
        ty = int(e.get("y", 290))
        # a lean-in has no headroom: ink letters over dark hair measured 1.2-2.7:1 (effects eval 2026-10-19, start 19),
        # so the line types inside a paper slab, the same fallback strike and giant use
        slab = "y" not in e and ctx.top < ty + 110
        html = (f'<div id="{eid}">{label}<div class="cx th-type{" th-slab" if slab else ""}" id="{eid}-ty" style="top:{ty}px">'
                f'<span class="cw"><i id="{eid}-cur"></i></span>{chars}</div></div>')
        speed = float(e.get("speed", 0.035))
        if slab:
            ctx.hide(f"#{eid}-ty")
            ctx.js(f'tl.fromTo("#{eid}-ty", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.15, ease: {OUT}, immediateRender: false }}, {t(at - 0.1)});')
        ctx.hide(f"#{eid}-cur")  # the carets are the only parts not hidden by their characters
        ctx.js(f'tl.set("#{eid}-cur", {{ opacity: 1 }}, {t(at)});')
        prev = f"#{eid}-cur"
        for j in range(len(text)):
            tj = t(at + 0.05 + j * speed)
            ctx.js(f'tl.set("#{eid}c{j}", {{ visibility: "visible" }}, {tj}); tl.set("{prev}", {{ opacity: 0 }}, {tj}); tl.set("#{eid}k{j}", {{ opacity: 1 }}, {tj});')
            prev = f"#{eid}k{j}"
        done = at + 0.05 + len(text) * speed
        ctx.js(f'tl.to("{prev}", {{ opacity: 0, duration: 0.01, repeat: {max(1, int((out - done) / 0.45)) * 2 - 1}, yoyo: true, repeatDelay: 0.44 }}, {t(done + 0.3)});')
        return [("front", html)]

    kind, top, parts = e["kind"], ctx.top, []
    # fit the content box: Inter 900 caps advance about 0.66 em at -0.05 em tracking
    size = int(e.get("size", min(210 if kind == "strike" else 236, 888 / (0.66 * max(1, len(e["text"]))))))
    # the word's lower edge sits just inside the head band, so the hair covers a sliver of it. Never lower:
    # remove-background loses blown-out skin (window light on a cheek, 2026-10-18 test), so text behind
    # the face would show through the matte's holes; above the hairline the matte is solid
    wy = int(e.get("y", top - int(size * 0.78)))
    # no room above the head for the word (below its label line and any tracker strip): a boxed word in front, over
    # the hair, with the label inside it (v8 storyboard, 2026-10-19: HARNESS sat under its label, LEARNING under the tracker)
    # the label needs a clear gap under it: glyphs rise above their line box and a long hold drifts the word up
    # 5% (the claude-edits Short, 2026-10-19: TASTE touched its label), so with a label the word starts 90 px lower
    room_top = ctx.safe_top - 16 + (90 if e.get("label") else 0)
    if wy < room_top and "y" not in e and "size" not in e:
        fit = int((top - room_top) / 0.78)  # shrink up to 25% to stay behind the head before giving up to a slab
        if fit >= 0.75 * size:
            size, wy = fit, top - int(fit * 0.78)
    slab = wy < room_top and "y" not in e
    if slab:
        size, wy = min(size, 150), ctx.safe_top
    if label and not slab:  # labels always read in front; only the big word goes under the cut-out
        parts.append(("front", f'<div id="{eid}-l">{label}</div>'))
        ctx.enter(f"#{eid}-lab", at, "y: 20", 0.3)
        if out < ctx.end - 0.01:
            ctx.js(f'tl.to("#{eid}-l", {{ y: -60, opacity: 0, duration: 0.2, ease: {IN} }}, {t(out - 0.2)});')
    # in a slab the label rides inside it, on paper (a grey line over dark hair does not read)
    slab_lab = f'<div class="th-slab-lab">{esc(e["label"])}</div>' if slab and e.get("label") else ""
    letters = "".join(f'<span class="lt" data-layout-allow-occlusion>{"&nbsp;" if ch == " " else esc(ch)}</span>' for ch in e["text"])
    bar = f'<div class="th-strike" id="{eid}-bar"></div>' if kind == "strike" else ""
    word = (f'<div id="{eid}"><div class="cbox th-big{" th-slab" if slab else ""}" id="{eid}-w" style="top:{wy}px;font-size:{size}px">'
            f'{slab_lab}<div style="position:relative">{letters}{bar}</div></div></div>')
    parts.append(("front" if slab else "behind", word))
    ctx.place({"effect": ctx.i, "kind": kind, "head_top": top, "placed": "slab" if slab else "behind", "y": wy})
    ctx.hide(f"#{eid} .lt")
    ease, frm = (OUT, "y: -260") if kind == "strike" else ('"power3.out"', "y: 140")
    word_at = float(e.get("word_at", at))  # the label can lead; the word lands on its own spoken word
    if slab:  # the slab enters on the label's cue (hidden before, or its box covers earlier effects); the word lands later
        ctx.enter(f"#{eid}-w", at, "scale: 0.9", 0.3)
    ctx.js(f'tl.fromTo("#{eid} .lt", {{ opacity: 0, {frm} }}, {{ opacity: 1, y: 0, duration: 0.45, ease: {ease}, stagger: 0.04, immediateRender: false }}, {t(word_at)});')
    if out - word_at > 2.5:  # no static holds over 3 s: a long hold drifts slowly
        ctx.js(f'tl.to("#{eid} .th-big", {{ scale: 1.05, duration: {t(out - word_at - 0.5)}, ease: "none" }}, {t(word_at + 0.5)});')
    if kind == "strike":
        ctx.js(f'tl.to("#{eid}-bar", {{ scaleX: 1, duration: 0.22, ease: "power3.out" }}, {t(e.get("strike_at", at + 0.6))});')
    return parts


def lint(e, i):
    k, errs = e["kind"], []
    if k in ("strike", "giant") and len(str(e.get("text", ""))) > 9:
        errs.append(f"effect {i} ({k}) word {e.get('text')!r} is too long for one line behind the head (9 letters max)")
    if k == "type-on" and len(str(e.get("text", ""))) > 26:
        errs.append(f"effect {i} type-on line is over 26 characters; it wraps into the head")
    return errs
