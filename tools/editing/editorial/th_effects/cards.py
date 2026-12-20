"""Card effects in the headroom: deck (2-4 cards dealt and fanned), file-drop (file chips falling into a dashed
zone), tree (a file tree card building row by row)."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from ._common import OUT, esc, t
from ._head import chest_y
from .compare import LOGOS, tile_uri  # the logo kit loader (real app tiles, embedded)

KINDS = ("deck", "file-drop", "tree")

CSS = """
.th-card { position: absolute; width: 230px; height: 236px; box-sizing: border-box; padding: 26px 24px; border-radius: 26px; background: #fff; box-shadow: 0 18px 40px rgba(25,23,20,.16); }
.th-card b { display: block; font-weight: 800; font-size: 44px; letter-spacing: -0.03em; line-height: 1.02; color: var(--ink); }
.th-card span { display: block; margin-top: 10px; font-weight: 500; font-size: 26px; line-height: 1.2; color: var(--graphite); }
.th-card i { position: absolute; left: 24px; bottom: 24px; width: 34px; height: 8px; border-radius: 4px; background: var(--accent); }
.th-card.th-card-story { width: 150px; height: 266px; padding: 0; border: 5px solid #fff; border-radius: 16px; overflow: hidden; background: #fff; display: flex; align-items: center; justify-content: center; text-align: center; }
.th-card.th-card-story img { width: 100%; height: 100%; object-fit: cover; border-radius: 11px; }
.th-card.th-card-story b { padding: 0 12px; }
.th-card img.lg { display: block; width: 76px; height: 76px; margin: -6px 0 10px -6px; }
.th-zone { position: absolute; left: 100px; width: 880px; height: 262px; box-sizing: border-box; border: 4px dashed color-mix(in srgb, var(--accent) 70%, #fff); border-radius: 30px; background: rgba(250,250,248,.9); }
.th-zone .zl { position: absolute; left: 28px; bottom: 18px; font-weight: 600; font-size: 30px; color: var(--graphite); }
.th-zone .badge { position: absolute; right: 22px; bottom: 16px; padding: 6px 16px; border-radius: 999px; background: var(--ink); color: #fff; font-weight: 700; font-size: 26px; }
.th-file { position: absolute; top: 34px; display: flex; align-items: center; gap: 12px; height: 104px; padding: 0 24px; box-sizing: border-box; border-radius: 20px; background: #fff; box-shadow: 0 12px 26px rgba(25,23,20,.14); font-weight: 700; font-size: 28px; color: var(--ink); white-space: nowrap; }
.th-file::before { content: ""; width: 30px; height: 38px; border-radius: 6px; background: var(--accent); }
.th-fdz { position: absolute; box-sizing: border-box; border-radius: 26px; background: rgba(25,23,20,.94); box-shadow: 0 0 0 1.5px rgba(250,250,248,.12), 0 24px 50px rgba(0,0,0,.35); }
.th-fdz .dz { position: absolute; inset: 16px; border: 3px dashed rgba(250,250,248,.45); border-radius: 16px; }
.th-fdz .dzon { position: absolute; inset: 16px; border: 3px solid var(--accent-hi); border-radius: 16px; }
.th-fdz .dzt { position: absolute; left: 0; right: 0; text-align: center; font-weight: 600; font-size: 30px; color: rgba(250,250,248,.55); }
.th-fdz .dzt i { display: block; margin: 0 auto 14px; width: 34px; height: 34px; border-bottom: 4px solid rgba(250,250,248,.55); position: relative; }
.th-fdz .dzt i::before { content: ""; position: absolute; left: 15px; top: 0; width: 4px; height: 24px; background: rgba(250,250,248,.55); }
.th-fdc { position: absolute; display: flex; align-items: center; gap: 18px; box-sizing: border-box; padding: 14px 22px 14px 14px; border-radius: 18px; background: var(--paper); box-shadow: 0 18px 36px rgba(0,0,0,.3); }
.th-fdc .th { flex: none; width: 74px; height: 96px; border-radius: 10px; overflow: hidden; background: var(--ink); }
.th-fdc .th img { width: 100%; height: 100%; object-fit: cover; }
.th-fdc .nm { font-weight: 800; font-size: 25px; line-height: 1.12; letter-spacing: -0.01em; color: var(--ink); word-break: break-all; }
.th-fdc .mt { margin-top: 8px; font-family: ui-monospace, "SF Mono", Menlo, monospace; font-weight: 500; font-size: 17px; color: var(--graphite); white-space: nowrap; }
.th-fdlab { position: absolute; padding: 8px 20px 10px; border-radius: 14px; background: var(--paper); box-shadow: 0 12px 26px rgba(0,0,0,.25); font-weight: 800; font-size: 34px; letter-spacing: -0.02em; color: var(--ink); white-space: nowrap; }
.th-fdlab b { color: color-mix(in srgb, var(--accent) 72%, var(--ink)); font-weight: 800; }  /* the plain accent is 2.99:1 on paper */
.th-fdbadge { position: absolute; padding: 4px 10px; border-radius: 6px; background: rgba(25,23,20,.85); font-family: ui-monospace, "SF Mono", Menlo, monospace; font-weight: 700; font-size: 16px; letter-spacing: .12em; color: var(--paper); }
.th-tree { position: absolute; left: 260px; width: 560px; box-sizing: border-box; padding: 22px 30px 14px; border-radius: 26px; background: #fff; box-shadow: 0 18px 40px rgba(25,23,20,.16); }
.th-tree .hd { font-family: ui-monospace, Menlo, monospace; font-weight: 600; font-size: 24px; color: var(--graphite); margin-bottom: 8px; }
.th-tree .trow { display: flex; align-items: center; gap: 14px; height: 56px; font-weight: 700; font-size: 32px; color: var(--ink); white-space: nowrap; }
.th-tree .trow i { width: 26px; height: 32px; border-radius: 5px; background: color-mix(in srgb, var(--accent) 55%, #fff); }
.th-tree .trow.dir i { width: 34px; height: 26px; border-radius: 4px; background: var(--accent); }
"""

EXAMPLE = {
    "deck": {"kind": "deck", "cards": [{"title": "ChatGPT", "sub": "a harness", "logo": "openai"}, {"title": "Claude", "logo": "claude"}, {"title": "Everyone"}]},
    "file-drop": {"kind": "file-drop", "zone": "What makes it yours", "files": [{"name": "notes.md"}, {"name": "MEMORY.md"}], "badge": "saved for you"},
    "tree": {"kind": "tree", "title": "~/agent", "rows": [{"name": "memory/", "dir": True}, {"name": "notes.md", "depth": 1}]},
}


def render(ctx, e):
    eid, at, band, label, kind = ctx.eid, ctx.at, ctx.band, ctx.label, e["kind"]
    if kind == "deck":
        cards = e["cards"]
        story = any(c.get("src") for c in cards)  # the reference's storyboard deck: real thumbnails, not text cards
        if story:
            w, h, gap = 150, 266, -16  # overlapping like a hand of cards
        else:
            w, h, gap = 230, 236, 22
        x0 = 540 - (len(cards) * w + (len(cards) - 1) * gap) / 2
        # over the chest like the reference when it fits ("zone": "head" forces the headroom)
        cy = chest_y(ctx, h + 10) if e.get("zone", "auto") != "head" else None
        cy = int(e.get("y", cy if cy is not None else max(ctx.safe_top, band - h - 6)))  # never above the safe box
        rot = {2: [-4, 4], 3: [-6, 0, 6], 4: [-7, -2, 2, 7]}.get(len(cards), [(-1) ** j * (3 + j % 2) for j in range(len(cards))])
        html_cards = ""
        for j, c in enumerate(cards):
            if story:
                body = (f'<img src="{esc(c["src"])}" alt="" />' if c.get("src")
                        else f'<b style="font-size:30px">{esc(c.get("title", ""))}</b>')
                if c.get("src"):
                    ctx.build.media.append(c["src"])
                html_cards += (f'<div class="th-card th-card-story" id="{eid}k{j}" style="left:{x0 + j * (w + gap):.0f}px;top:{cy}px;'
                               f'z-index:{j + 1}">{body}</div>')
            else:
                tsize = int(min(44, (w - 48) / (0.6 * max(1, len(c["title"])))))  # long titles shrink to one line
                # a brand card carries its real logo from the logo kit (Sid 2026-10-19: "the card is so big, they can
                # probably have the logo there"); the logo replaces the accent bar
                logo = f'<img class="lg" alt="" src="{tile_uri(c["logo"])}" />' if c.get("logo") else ""
                html_cards += (f'<div class="th-card" id="{eid}k{j}" style="left:{x0 + j * (w + gap):.0f}px;top:{cy}px">'
                               f'{logo}<b style="font-size:{tsize}px">{esc(c["title"])}</b><span>{esc(c.get("sub", ""))}</span>{"" if logo else "<i></i>"}</div>')
            ctx.hide(f"#{eid}k{j}")
            # dealt in from the right, one every ~4 frames in storyboard mode (the reference's pace)
            when = c.get("at", at + j * (0.13 if story else 0.14))
            ctx.js(f'tl.fromTo("#{eid}k{j}", {{ opacity: 0, x: 700, y: -30, rotation: 18 }}, {{ opacity: 1, x: 0, y: 0, rotation: {rot[j]}, duration: 0.42, ease: {OUT}, immediateRender: false }}, {t(when)});')
        ctx.place({"effect": ctx.i, "kind": "deck", "y": cy, "story": story, "zone": "chest" if cy > ctx.top else "head"})
        return [("front", f'<div id="{eid}">{label}{html_cards}</div>')]
    if kind == "file-drop" and e.get("clip"):
        return _file_clip(ctx, e)
    if kind == "file-drop":
        zy = int(e.get("y", max(ctx.safe_top, band - 262)))
        files, slot = e["files"], 0.0
        chips = ""
        for j, f in enumerate(files):
            wpx = 84 + 19 * len(f["name"])  # measured: 28 px Inter 700 runs about 19 px a character, plus icon and padding
            chips += f'<div class="th-file" id="{eid}f{j}" style="left:{28 + slot:.0f}px">{esc(f["name"])}</div>'
            slot += wpx + 16
            ctx.hide(f"#{eid}f{j}")
            ctx.js(f'tl.fromTo("#{eid}f{j}", {{ opacity: 0, y: -240, rotation: -8 }}, {{ opacity: 1, y: 0, rotation: 0, duration: 0.4, ease: {OUT}, immediateRender: false }}, {t(f.get("at", at + 0.3 + j * 0.3))});')
        badge = f'<div class="badge" id="{eid}-badge">{esc(e["badge"])}</div>' if e.get("badge") else ""
        html = f'<div id="{eid}">{label}<div class="th-zone" id="{eid}-zone" style="top:{zy}px"><div class="zl">{esc(e.get("zone", "Drop files"))}</div>{chips}{badge}</div></div>'
        ctx.js(f'tl.fromTo("#{eid}-zone", {{ opacity: 0, scale: 0.92 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: {OUT}, immediateRender: false }}, {t(at)});')
        ctx.hide(f"#{eid}-zone")
        if badge:
            last = max(float(f.get("at", at + 0.3 + j * 0.3)) for j, f in enumerate(files))
            ctx.enter(f"#{eid}-badge", last + 0.35, "scale: 0.6", 0.25)
        return [("front", html)]
    rows = e["rows"]  # tree
    h = 22 + 40 + 56 * len(rows) + 14
    ty = int(e.get("y", max(ctx.safe_top, band - h - 10)))
    lines = "".join(f'<div class="trow{" dir" if r.get("dir") else ""}" id="{eid}r{j}" style="padding-left:{40 * int(r.get("depth", 0))}px"><i></i>{esc(r["name"])}</div>'
                    for j, r in enumerate(rows))
    html = f'<div id="{eid}">{label}<div class="th-tree" id="{eid}-card" style="top:{ty}px"><div class="hd">{esc(e.get("title", "~/"))}</div>{lines}</div></div>'
    ctx.enter(f"#{eid}-card", at, "y: 40", 0.35)
    for j, r in enumerate(rows):
        ctx.enter(f"#{eid}r{j}", r.get("at", at + 0.3 + j * 0.25), "x: -30", 0.28)
    return [("front", html)]


def _file_clip(ctx, e):
    """The reference's file drop (measured 2026-10-20): a big dark drop zone with a dashed border and "Drop raw footage",
    a file card (thumbnail, file name, mono meta line) falls in from above the frame and lands in the middle, the
    border lights up, then the zone and card give way to the clip itself, playing in a tall card with a RAW badge and
    a label riding its bottom edge ("0:21 of raw footage"). Full frame: the zone sits over the hair, never the eyes;
    beside a list panel it takes the room left of the panel.

    clip: {"src": video, "start": s, "thumb": image, "label": "of raw footage", "length": "0:21", "badge": "RAW"}"""
    from ._head import face_in
    eid, at, out = ctx.eid, ctx.at, ctx.out
    c = e["clip"]
    if ctx.panel:
        left, right = ctx.panel["col_left"], ctx.panel["col_right"]
    else:
        left, right = 210, 870
    fx, fy, fw, fh = face_in(ctx)
    floor = int(fy + fh * 0.12)  # the top of the forehead: nothing comes lower than this
    zy = int(e.get("y", ctx.safe_top))
    zw = right - left
    zh = max(260, min(int(zw * 0.62), floor - zy))
    zx = left
    # the file card, centred in the zone
    name = str(e.get("file", "IMG_0421.MOV"))
    meta = str(e.get("meta", f'{c.get("length", "0:21")} \u00b7 25.9 MB \u00b7 1080\u00d71920'))
    cw, ch = min(zw - 60, 560), 124
    cx, cy = zx + (zw - cw) / 2, zy + (zh - ch) / 2
    thumb = f'<img src="{esc(c["thumb"])}" alt="" />' if c.get("thumb") else ""
    if c.get("thumb"):
        ctx.build.media.append(c["thumb"])
    zone = (f'<div class="th-fdz" id="{eid}-z" style="left:{zx}px;top:{zy}px;width:{zw}px;height:{zh}px"><div class="dz"></div>'
            f'<div class="dzon" id="{eid}-on"></div><div class="dzt" id="{eid}-t" style="top:{zh / 2 - 40:.0f}px"><i></i>{esc(e.get("zone", "Drop raw footage"))}</div></div>')
    card = (f'<div class="th-fdc" id="{eid}-c" style="left:{cx:.0f}px;top:{cy:.0f}px;width:{cw}px;height:{ch}px"><div class="th">{thumb}</div>'
            f'<div><div class="nm">{esc(name)}</div><div class="mt">{esc(meta)}</div></div></div>')
    # the clip: a tall 9:16 card where the zone was, its label riding the bottom edge
    vh = zh + 40
    vw = round(vh * 9 / 16)
    vx, vy = 540 - vw / 2 if not ctx.panel else zx + (zw - vw) / 2, zy
    style = (f"left:{vx:.0f}px;top:{vy}px;width:{vw}px;height:{vh}px;border-radius:18px;box-shadow:0 0 0 3px rgba(250,250,248,.9), 0 24px 50px rgba(0,0,0,.4);"
             f"transform-origin:{vw / 2:.0f}px {vh / 2:.0f}px")
    vid = ("video", {"id": f"{eid}-v", "src": c["src"], "at": at, "dur": max(0.5, out - at), "media_start": float(c.get("start", 0)),
                     "level": "front", "style": style})
    badge = f'<div class="th-fdbadge" id="{eid}-b" style="left:{vx + vw - 70:.0f}px;top:{vy + 14}px">{esc(c.get("badge", "RAW"))}</div>'
    lab_txt = f'<b>{esc(c.get("length", "0:21"))}</b> {esc(c.get("label", "of raw footage"))}'
    lw = 34 * 0.56 * (len(c.get("length", "0:21")) + 1 + len(c.get("label", "of raw footage"))) + 40
    lab = f'<div class="th-fdlab" id="{eid}-l" style="left:{vx + vw / 2 - lw / 2:.0f}px;top:{vy + vh - 30:.0f}px">{lab_txt}</div>'
    land = at + 0.55
    swap = land + float(e.get("hold", 0.4))
    for sel in (f"#{eid}-z", f"#{eid}-c", f"#{eid}-on", f"#{eid}-v", f"#{eid}-b", f"#{eid}-l"):
        ctx.hide(sel)
    ctx.js(f'tl.fromTo("#{eid}-z", {{ opacity: 0, scale: 0.94 }}, {{ opacity: 1, scale: 1, duration: 0.3, ease: {OUT}, immediateRender: false }}, {t(at)});')
    ctx.js(f'tl.fromTo("#{eid}-c", {{ opacity: 1, y: {-(cy + ch + 80):.0f}, rotation: -6 }}, {{ opacity: 1, y: 0, rotation: 0, duration: 0.38, ease: "power3.out", immediateRender: false }}, {t(at + 0.17)});')
    ctx.js(f'tl.to("#{eid}-t", {{ opacity: 0, duration: 0.1, ease: "none" }}, {t(at + 0.3)});')  # the prompt clears as the file arrives
    ctx.js(f'tl.set("#{eid}-on", {{ opacity: 1 }}, {t(land)});')  # the border lights up as the file lands
    ctx.js(f'tl.to("#{eid}-z, #{eid}-c", {{ opacity: 0, scale: 0.94, duration: 0.18, ease: "power2.in" }}, {t(swap)});')
    ctx.js(f'tl.fromTo("#{eid}-v", {{ opacity: 1, scale: 0.55 }}, {{ opacity: 1, scale: 1, duration: 0.34, ease: "expo.out", immediateRender: false }}, {t(swap + 0.08)});')
    ctx.js(f'tl.set("#{eid}-b", {{ opacity: 1 }}, {t(swap + 0.3)});')
    ctx.js(f'tl.fromTo("#{eid}-l", {{ opacity: 1, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: {OUT}, immediateRender: false }}, {t(swap + 0.22)});')
    if out < ctx.end - 0.01:
        ctx.js(f'tl.to("#{eid}-v, #{eid}-b, #{eid}-l", {{ opacity: 0, scale: 0.92, duration: 0.22, ease: "power2.in" }}, {t(out - 0.22)});')
    ctx.place({"effect": ctx.i, "kind": "file-drop", "zone": [zx, zy, zw, zh], "clip": [round(vx), vy, vw, vh]})
    return [("front", f'<div id="{eid}">{zone}{card}{badge}{lab}</div>'), vid]


def lint(e, i):
    k, errs = e["kind"], []
    if k == "deck":
        n, story = len(e.get("cards", [])), any(c.get("src") for c in e.get("cards", []))
        if story and not 3 <= n <= 6:
            errs.append(f"effect {i} a storyboard deck (cards with src) takes 3 to 6 cards")
        if not story and not 2 <= n <= 4:
            errs.append(f"effect {i} a deck takes 2 to 4 cards")
    for c in e.get("cards", []) if k == "deck" else []:
        if c.get("logo") and not (LOGOS / str(c["logo"]) / f"{c['logo']}-tile.png").exists():
            errs.append(f"effect {i} deck logo {c['logo']!r} is not in the logo kit (workspace/4-Resources/third-party-logos, brands.tsv)")
    if k == "file-drop" and e.get("clip"):
        c = e["clip"]
        if not c.get("src"):
            errs.append(f"effect {i} file-drop clip needs a src (the footage it becomes)")
        if len(str(c.get("label", ""))) > 22 or len(str(e.get("file", ""))) > 40 or len(str(e.get("zone", ""))) > 24:
            errs.append(f"effect {i} file-drop clip label is 22 characters max, file name 40, zone 24")
        return errs
    if k == "file-drop" and not 1 <= len(e.get("files", [])) <= 3:
        errs.append("a file drop takes 1 to 3 files (more run out of the zone)")
    if k == "tree" and not 1 <= len(e.get("rows", [])) <= 5:
        errs.append(f"effect {i} file tree takes 1 to 5 rows")
    return errs
