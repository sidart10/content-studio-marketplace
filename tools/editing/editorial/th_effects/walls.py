"""Wall effects: the room behind Sid changes for one line. Everything here sits in the behind layer, under the
presenter cut-out, so his head and shoulders stay in front of it. From the 2026-10-19 tenfoldmarc study
(creator-studies/2026-10-tenfoldmarc/effects-catalogue.md: couch wall, headline wall, ui world).

  wall           the room fills with a wall of Sid's own covers (volume: "I've made 40 of these"), fading out at
                 the shoulders
  headline-wall  real headlines, posts and quotes pinned on the wall around his head; a search bar types the
                 question across the top with its key word marked
  ui-world       the room above his shoulders becomes a quiet app canvas (paper, a wordmark) and a prompt types into
                 it; he sits inside the app

Fills carry a hole the shape of his head (_head.fill_mask), so where the matte drops skin his own face shows, never
the fill. Headline-wall content must be real and checked (who said or shipped it); never invented quotes.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

import base64

from ._common import IN, OUT, esc, t
from ._head import face_in, fill_mask
from .compare import LOGOS
from . import _apps

_apps.LOGOS = LOGOS

KINDS = ("wall", "headline-wall", "ui-world")
BEHIND = KINDS
OWN_LABEL = KINDS

IMG = (".png", ".jpg", ".jpeg", ".webp")
P3 = '"power3.out"'

CSS = """
.th-wall { position: absolute; inset: 0; background: var(--ink); }
.th-wall-tile { position: absolute; overflow: hidden; border-radius: 16px; background: #2a2723; }
.th-wall-tile img { width: 100%; height: 100%; object-fit: cover; }
.th-hw-card { position: absolute; box-sizing: border-box; padding: 18px 22px 20px; border-radius: 14px; background: #fff; box-shadow: 0 16px 34px rgba(25,23,20,.18); color: var(--ink); }
.th-hw-card .src { display: flex; align-items: center; gap: 8px; font-weight: 700; font-size: 17px; letter-spacing: 0.12em; text-transform: uppercase; color: var(--graphite); }
.th-hw-card .src i { width: 22px; height: 22px; border-radius: 50%; background: #d9d4cb; }
.th-hw-card .tx { margin-top: 10px; font-weight: 800; font-size: 30px; letter-spacing: -0.02em; line-height: 1.08; }
.th-hw-card.quote .tx { font-weight: 600; font-size: 29px; letter-spacing: -0.01em; }
.th-hw-card.quote .tx::before { content: "\\201C"; color: var(--accent); }
.th-hw-card.quote .tx::after { content: "\\201D"; color: var(--accent); }
.th-hw-card mark, .th-hw-search mark { background: color-mix(in srgb, var(--accent) 26%, transparent); color: inherit; border-radius: 4px; padding: 0 3px; }
.th-hw-pin { position: absolute; left: 50%; top: -9px; width: 16px; height: 16px; margin-left: -8px; border-radius: 50%; background: var(--accent); box-shadow: 0 2px 4px rgba(25,23,20,.3); }
.th-hw-search { position: absolute; display: flex; align-items: center; gap: 16px; height: 78px; box-sizing: border-box; padding: 0 30px; border-radius: 39px; background: #fff; box-shadow: 0 14px 30px rgba(25,23,20,.18); font-weight: 600; font-size: 32px; color: var(--ink); white-space: nowrap; }
.th-hw-search .glass { width: 26px; height: 26px; box-sizing: border-box; border: 4px solid var(--graphite); border-radius: 50%; position: relative; flex: none; }
.th-hw-search .glass::after { content: ""; position: absolute; right: -9px; bottom: -8px; width: 11px; height: 4px; background: var(--graphite); transform: rotate(45deg); }
.th-hw-search .ch { display: none; } .th-hw-search .caret { display: inline-block; width: 3px; height: 34px; vertical-align: -6px; background: var(--accent); }
.th-ui { position: absolute; inset: 0; background: linear-gradient(180deg, var(--paper) 0%, #f1eee8 100%); }
.th-ui-mark { position: absolute; left: 0; right: 0; text-align: center; font-weight: 700; font-size: 34px; letter-spacing: -0.02em; color: var(--ink); }
.th-ui-mark img.ic { height: 48px; vertical-align: middle; margin-right: 14px; }
.th-ui-mark img.wm { height: 40px; vertical-align: middle; }
.th-ui-mark i { display: inline-block; width: 18px; height: 18px; margin-right: 12px; border-radius: 6px; background: var(--accent); vertical-align: 1px; }
.th-ui-bar { position: absolute; left: 110px; width: 860px; box-sizing: border-box; padding: 26px 30px 22px; border-radius: 30px; background: #fff; border: 1.5px solid #e6e1d8; box-shadow: 0 18px 40px rgba(25,23,20,.10); }
.th-ui-bar .tx { min-height: 42px; font-weight: 500; font-size: 34px; color: var(--ink); white-space: nowrap; overflow: hidden; }
.th-ui-bar .ph { position: absolute; left: 30px; top: 26px; font-weight: 500; font-size: 34px; color: #a39d93; }
.th-ui-bar .ch { display: none; } .th-ui-bar .caret { display: inline-block; width: 3px; height: 38px; margin-left: 3px; vertical-align: -7px; background: var(--ink); }
.th-ui-bar .ctl { display: flex; align-items: center; justify-content: space-between; margin-top: 18px; }
.th-ui-bar .tools { display: flex; gap: 18px; font-weight: 500; font-size: 30px; color: var(--graphite); }
.th-ui-bar .go { width: 54px; height: 54px; border-radius: 14px; background: #8f897f; color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 30px; }
""" + _apps.CSS

_COVERS = ["assets/covers/s01-not-learning.png", "assets/covers/s02-rereads-everything.png",
           "assets/covers/s03-long-chats.png", "assets/covers/s05-four-places.png",
           "assets/covers/merged-changes.png", "assets/covers/haiku-5-5.png"]

EXAMPLE = {
    "wall": {"kind": "wall", "covers": _COVERS},
    "headline-wall": {"kind": "headline-wall", "search": "can claude edit *videos*", "cards": [
        {"type": "headline", "source": "Tech news", "text": "AI can edit your *videos* now"},
        {"type": "post", "source": "A creator", "text": "It cut my whole reel"},
        {"type": "quote", "source": "Agency owner", "text": "No editor needed"},
        {"type": "headline", "source": "Newsletter", "text": "Editing goes agentic"}]},
    "ui-world": {"kind": "ui-world", "mark": "Claude", "text": "Edit my reel in my style"},
}


def _src(c):
    return c if isinstance(c, str) else c["src"]


def _media(ctx, src):
    ctx.build.media.append(src)
    return esc(src)


def _marked(text):
    """*word* -> <mark>word</mark> (escaped)."""
    parts = str(text).split("*")
    return "".join(f"<mark>{esc(p)}</mark>" if k % 2 else esc(p) for k, p in enumerate(parts))


def render(ctx, e):
    return {"wall": _wall, "headline-wall": _headlines, "ui-world": _ui}[e["kind"]](ctx, e)


def _fill_in(ctx, sel, at, back):
    ctx.hide(sel)
    ctx.js(f'tl.fromTo("{sel}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.25, ease: {P3}, immediateRender: false }}, {t(at)});')


def _wall(ctx, e):
    """Columns of 9:16 covers on ink, full bleed, rising slowly; they pop in from the centre outwards."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    covers = e["covers"]
    face = face_in(ctx)
    chin = face[1] + face[3]
    line = float(e.get("line", min(1880, chin + 120)))
    cols, gap = int(e.get("columns", 4)), 14
    w = (1080 + 2 * 40 - (cols + 1) * gap) / cols  # bleeds 40 px past each edge
    h = w * 16 / 9
    rows = int(line // (h + gap)) + 2
    tiles, k = "", 0
    for r in range(rows):
        for c in range(cols):
            off = -h * 0.42 if c % 2 == 0 else 0  # alternate columns sit half a tile higher: a wall, not a table
            x = -40 + gap + c * (w + gap)
            y = off + r * (h + gap) - 30
            d = abs(c - (cols - 1) / 2) + abs(y + h / 2 - ctx.top) / 600  # centre outwards
            tiles += (f'<div class="th-wall-tile" id="{eid}t{k}" style="left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;height:{h:.0f}px">'
                      f'<img src="{_media(ctx, _src(covers[k % len(covers)]))}" alt="" /></div>')
            ctx.hide(f"#{eid}t{k}")
            ctx.js(f'tl.fromTo("#{eid}t{k}", {{ opacity: 0, scale: 0.86 }}, {{ opacity: 1, scale: 1, duration: 0.4, ease: {OUT}, immediateRender: false }}, {t(at + 0.05 + 0.05 * d)});')
            k += 1
    html = (f'<div id="{eid}"><div class="th-wall" id="{eid}-wall" style="{fill_mask(face, ctx.top, line, 220)}">'
            f'<div id="{eid}-drift" style="position:absolute;inset:0">{tiles}</div></div></div>')
    _fill_in(ctx, f"#{eid}-wall", at, out)
    ctx.js(f'tl.fromTo("#{eid}-drift", {{ y: 0 }}, {{ y: -40, duration: {max(0.5, out - at):.2f}, ease: "none", immediateRender: false }}, {t(at)});')
    ctx.place({"effect": ctx.i, "kind": "wall", "tiles": k, "line": round(line)})
    return [("behind", html)]


def _headlines(ctx, e):
    """Cards pinned on the wall around the head, behind him (his hair crosses their edges), dealt in one after
    another with a small tilt; the search bar types across the top in front."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    fx, fy, fw, fh = face_in(ctx)
    cx, top = fx + fw / 2, ctx.top
    low = top + 0.22 * (fy + fh - top)  # cards stay above the brow line: behind hair, never behind the face
    cw, step = 300, 150
    cards = e["cards"]
    search = e.get("search")
    sy = ctx.safe_top
    # two columns either side of the head, tiers stepping down from under the search bar; the lowest may reach a
    # little past the brow line's height at the sides (behind the hair). On a lean-in there is less room: the cards
    # shrink to fit (0.62 at least) and extras are dropped (recorded in the placement), never stacked on each other
    y0 = sy + (96 if search else 0)
    avail = max(step, low + 80 - y0)
    tiers = -(-len(cards) // 2)
    sc = min(1.0, avail / (tiers * step))
    dropped = 0
    if sc < 0.62:
        sc = 0.62
        keep = max(2, int(avail // (step * sc)) * 2)
        dropped, cards = len(cards) - keep, cards[:keep]
    # no headroom (a lean-in: the head fills the frame and would cover every card): one row of small cards in
    # front, over the top of the hair, like giant's slab (lean-in preview 2026-10-19 showed no cards at all)
    front_row = top - y0 < 0.62 * 140
    if front_row:
        cards = cards[:4]
        sc = min(0.62, (888 - 12 * (len(cards) - 1)) / (cw * len(cards)))
        row_x0 = 540 - (len(cards) * cw * sc + 12 * (len(cards) - 1)) / 2
    parts, k_at = "", at + (0.55 if search else 0.1)
    for j, c in enumerate(cards):
        side, tier = (-1 if j % 2 == 0 else 1), j // 2
        rot = (-3, 3, 2, -2, -1.5, 2.5)[j % 6]
        x = min(984 - cw * sc, max(96, cx + side * 290 - cw * sc / 2))
        y = y0 + tier * step * sc
        if front_row:
            x, y, rot = row_x0 + j * (cw * sc + 12), y0, rot / 2
        typ = c.get("type", "headline")
        when = float(c.get("at", k_at + j * 0.16))
        parts += (f'<div class="th-hw-card {typ}" id="{eid}c{j}" style="left:{x:.0f}px;top:{y:.0f}px;width:{cw}px;'
                  f'transform-origin:0 0;transform:scale({sc:.3f}) rotate({rot}deg)">'
                  f'<div class="th-hw-pin"></div><div class="src"><i></i>{esc(c.get("source", ""))}</div><div class="tx">{_marked(c["text"])}</div></div>')
        ctx.hide(f"#{eid}c{j}")
        ctx.js(f'tl.fromTo("#{eid}c{j}", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.36, ease: {OUT}, immediateRender: false }}, {t(when)});')
    behind = f'<div id="{eid}">{parts}</div>'
    if front_row:  # the row goes in front with the search bar; nothing sits behind the head
        behind, front_cards = "", parts
    else:
        front_cards = ""
    front = ""
    if search:
        plain = search.replace("*", "")
        mark = search.split("*")[1] if search.count("*") >= 2 else ""
        m0 = plain.find(mark) if mark else -1
        chars = ""
        for j, ch in enumerate(plain):
            if mark and j == m0:
                chars += "<mark>"  # one highlight round the whole key word (one per letter overlapped its neighbours)
            chars += f'<span class="ch" id="{eid}s{j}">{"&nbsp;" if ch == " " else esc(ch)}</span>'
            if mark and j == m0 + len(mark) - 1:
                chars += "</mark>"
        sw = min(888, 120 + 17.5 * len(plain))
        front = (f'<div id="{eid}-f">{front_cards}<div class="th-hw-search" id="{eid}-search" style="left:{540 - sw / 2:.0f}px;width:{sw:.0f}px;top:{sy}px">'
                 f'<span class="glass"></span><span>{chars}<span class="caret" id="{eid}-caret"></span></span></div></div>')
        ctx.enter(f"#{eid}-search", at, "y: -24, scale: 0.96", 0.32)
        for j in range(len(plain)):
            ctx.js(f'tl.set("#{eid}s{j}", {{ display: "inline" }}, {t(at + 0.25 + j * 0.03)});')
        if out < ctx.end - 0.01:
            ctx.js(f'tl.to("#{eid}-f", {{ y: -60, opacity: 0, duration: 0.2, ease: {IN} }}, {t(out - 0.2)});')
    if out - at > 2.5:
        ctx.js(f'tl.to("#{eid}", {{ scale: 1.03, duration: {t(out - at - 0.6)}, ease: "none", transformOrigin: "50% 30%" }}, {t(at + 0.6)});')
    ctx.place({"effect": ctx.i, "kind": "headline-wall", "cards": len(cards), "dropped": dropped, "scale": round(sc, 2), "front_row": front_row, "low": round(low)})
    if front_row and not front:
        front = f'<div id="{eid}-f">{front_cards}</div>'
    if front_row:  # the builder's exit takes #eid; here everything lives in #eid-f
        front = front.replace(f'<div id="{eid}-f">', f'<div id="{eid}"><div id="{eid}-f">', 1) + "</div>"
        return [("front", front)]
    return [("behind", behind)] + ([("front", front)] if front else [])


def _brand(e):
    """The app's real mark from the logo kit when `logo` names a kit slug (icon plus wordmark when the kit has one);
    otherwise the plain word. Sid on claude-edits v2: the dot-and-word Claude mark was "wrong" (2026-10-19)."""
    slug = e.get("logo")
    d = LOGOS / str(slug) if slug else None
    if not d or not d.is_dir():
        return f'<i></i>{esc(e["mark"])}'
    uri = lambda p: "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()  # noqa: E731
    icon, word = d / f"{slug}-color.png", d / f"{slug}-wordmark-black.png"
    out = f'<img class="ic" src="{uri(icon)}" alt="" />' if icon.exists() else ""
    out += f'<img class="wm" src="{uri(word)}" alt="{esc(e.get("mark", slug))}" />' if word.exists() else esc(e.get("mark", slug))
    return out


def _ui(ctx, e):
    """Paper app canvas over the room above the shoulders (soft edge), a wordmark and a prompt box typing; the send
    button darkens when the prompt is in. He sits in front of it."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    face = face_in(ctx)
    chin = face[1] + face[3]
    line = float(e.get("line", min(1880, chin + 60)))
    if e.get("app"):  # a named app gets its real screen (_apps.py; Sid, sampler N001: "it should look like Telegram")
        return _apps.render_world(ctx, e, line, face)
    by = int(e.get("y", max(ctx.safe_top + 70, ctx.band - 150)))
    text = e["text"]
    chars = "".join(f'<span class="ch" id="{eid}c{j}">{"&nbsp;" if ch == " " else esc(ch)}</span>' for j, ch in enumerate(text))
    mark = (f'<div class="th-ui-mark" id="{eid}-mark" style="top:{ctx.safe_top - 6}px">{_brand(e)}</div>'
            if e.get("mark") or e.get("logo") else "")
    bar = (f'<div class="th-ui-bar" id="{eid}-bar" style="top:{by}px"><div class="ph" id="{eid}-ph">{esc(e.get("placeholder", "How can I help you today?"))}</div>'
           f'<div class="tx">{chars}<span class="caret" id="{eid}-caret"></span></div>'
           f'<div class="ctl"><div class="tools"><span>+</span><span>&#8801;</span></div><div class="go" id="{eid}-go">&#8593;</div></div></div>')
    # no headroom (lean-in): the head would cover the prompt box, so the box comes in front, over the hair
    over = by + 162 > ctx.top + 40 and "y" not in e
    html = (f'<div id="{eid}"><div class="th-ui" id="{eid}-bg" style="{fill_mask(face, ctx.top, line, 260)}"></div>{mark}{"" if over else bar}</div>')
    _fill_in(ctx, f"#{eid}-bg", at, out)
    if mark:
        ctx.enter(f"#{eid}-mark", at + 0.15, "y: -14", 0.3)
    ctx.enter(f"#{eid}-bar", at + 0.2, "y: 26, scale: 0.97", 0.35)
    t0 = at + 0.5
    ctx.js(f'tl.set("#{eid}-ph", {{ opacity: 0 }}, {t(t0)});')
    speed = float(e.get("speed", 0.035))
    for j in range(len(text)):
        ctx.js(f'tl.set("#{eid}c{j}", {{ display: "inline" }}, {t(t0 + j * speed)});')
    done = t0 + len(text) * speed
    ctx.js(f'tl.to("#{eid}-go", {{ backgroundColor: "#191714", duration: 0.2 }}, {t(done + 0.1)});')
    ctx.place({"effect": ctx.i, "kind": "ui-world", "bar_y": by, "line": round(line), "bar_in_front": over})
    # the bar sits in the behind layer when there is headroom: his hair may cross its lower edge
    if over:
        if out < ctx.end - 0.01:
            ctx.js(f'tl.to("#{eid}-f", {{ y: -60, opacity: 0, duration: 0.2, ease: {IN} }}, {t(out - 0.2)});')
        return [("behind", html), ("front", f'<div id="{eid}-f">{bar}</div>')]
    return [("behind", html)]


def lint(e, i):
    k, errs = e["kind"], []
    if e.get("label"):
        errs.append(f"effect {i} ({k}) takes no label line")
    if k == "wall":
        cv = e.get("covers", [])
        if not 3 <= len(cv) <= 12:
            errs.append(f"effect {i} wall takes 3 to 12 covers (they repeat to fill the wall)")
        for c in cv:
            if not str(_src(c) if isinstance(c, (str, dict)) else "").lower().endswith(IMG):
                errs.append(f"effect {i} wall cover {c!r} is not an image path")
        if not 3 <= int(e.get("columns", 4)) <= 5:
            errs.append(f"effect {i} wall columns must be 3 to 5")
    if k == "headline-wall":
        cards = e.get("cards", [])
        if not 2 <= len(cards) <= 6:
            errs.append(f"effect {i} headline-wall takes 2 to 6 cards")
        for j, c in enumerate(cards):
            if c.get("type", "headline") not in ("headline", "post", "quote"):
                errs.append(f"effect {i} card {j} type is headline, post or quote")
            if len(str(c.get("text", "")).replace("*", "")) > 44:
                errs.append(f"effect {i} card {j} text is over 44 characters (three lines in a 300 px card)")
            if not c.get("source"):
                errs.append(f"effect {i} card {j} needs its source (who wrote or said it); real, checked content only")
        if len(str(e.get("search", "")).replace("*", "")) > 40:
            errs.append(f"effect {i} headline-wall search is over 40 characters")
    if k == "ui-world":
        errs += _apps.lint(e, i)
        if len(str(e.get("text", ""))) > 34:
            errs.append(f"effect {i} ui-world prompt is over 34 characters; it runs out of the box")
        if len(str(e.get("mark", ""))) > 18:
            errs.append(f"effect {i} ui-world wordmark is over 18 characters")
    return errs
