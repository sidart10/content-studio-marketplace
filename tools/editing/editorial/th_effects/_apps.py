"""App skins for ui-world: when an effect names `app`, the room above Sid's shoulders becomes that app's real screen,
not a generic chat box. Sid on the effects sampler (2026-10-19, N001): "for Telegram you are using the same input as
like Claude... it should look like Telegram... if you're going to use them, might as well have the accurate ones."

What each app looks like, and which details were checked against a capture, is written down in
make-motion-graphics/references/app-ui/README.md (captures in app-ui/shots/). Change a skin there first, then here.

  chatgpt   white page, "What can I help with?", a white pill composer: + on the left, "Ask anything", a mic and a
            black round button on the right (an up arrow once there is text)
  claude    warm cream page, the spark and a serif greeting, a white rounded composer: + and a slider icon, the
            model name, and an orange square send button
  grok      near-black page, "What should we explore?", a dark rounded composer: "Type @ to search your apps",
            + , "Fast" and a round blue-grey send button (checked: grok.com logged out, 2026-10-19)
  gemini    near-black page with a blue glow from below, a light "Hello, Sid" style heading, a dark pill composer:
            + , "Ask Gemini", the model name and a mic (checked: gemini.google.com logged out, 2026-10-19)
  telegram  the patterned green-blue chat wallpaper, a chat header (back, the bot's name, "bot", its avatar), a white
            "Message" field with a paperclip and a mic that turns into a blue send arrow; the message goes out as a
            light-green bubble with its time and two ticks, and the header says "typing..."
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

import base64

from ._common import IN, OUT, esc, t
from ._head import choke, face_in, fill_mask

LOGOS = None  # set by walls.py (shared logo kit path)

APPS = ("chatgpt", "claude", "grok", "gemini", "telegram")

CSS = """
.th-app { position: absolute; inset: 0; }
.th-app-h { position: absolute; left: 96px; width: 888px; text-align: center; white-space: nowrap; }
.th-app-h img { height: 1em; vertical-align: -0.12em; margin-right: 0.35em; }
.th-app-c { position: absolute; left: 110px; width: 860px; box-sizing: border-box; }
.th-app-c .ph, .th-app-c .tx { white-space: nowrap; overflow: hidden; }
.th-app-c .tx .ch { display: none; }
.th-app-c .caret { display: inline-block; width: 3px; height: 1.1em; margin-left: 3px; vertical-align: -0.2em; }
.th-app-ic { display: inline-flex; align-items: center; justify-content: center; flex: none; }
.th-app-ic svg { display: block; }
.th-tg-head { position: absolute; left: 96px; width: 888px; height: 76px; box-sizing: border-box; display: flex; align-items: center; justify-content: space-between; padding: 0 22px; border-radius: 22px; background: rgba(247,247,247,.94); box-shadow: 0 6px 18px rgba(0,0,0,.08); }
.th-tg-head .back { font-weight: 500; font-size: 28px; color: #007AFF; }
.th-tg-head .who { text-align: center; line-height: 1.15; }
.th-tg-head .who b { display: block; font-weight: 600; font-size: 28px; color: #000; }
.th-tg-head .who span { position: relative; display: block; height: 24px; font-weight: 400; font-size: 21px; color: #8e8e93; }
.th-tg-head .who span i { position: absolute; left: 0; right: 0; font-style: normal; }
.th-tg-head .av { width: 54px; height: 54px; border-radius: 50%; overflow: hidden; background: #fff; }
.th-tg-head .av img { width: 100%; height: 100%; object-fit: cover; }
.th-tg-bub { position: absolute; right: 120px; max-width: 640px; box-sizing: border-box; padding: 14px 20px 12px 22px; border-radius: 26px 26px 8px 26px; background: #E1FFC7; box-shadow: 0 2px 4px rgba(0,0,0,.10); font-weight: 400; font-size: 31px; line-height: 1.25; color: #000; white-space: nowrap; }
.th-tg-bub small { margin-left: 14px; font-size: 19px; color: #4FAE4E; vertical-align: -2px; }
"""

# minimal glyphs (stroke icons in the apps' own weight), sized by the caller
_SVG = {
    "plus": '<svg viewBox="0 0 24 24" width="{s}" height="{s}" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    "mic": '<svg viewBox="0 0 24 24" width="{s}" height="{s}" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>',
    "up": '<svg viewBox="0 0 24 24" width="{s}" height="{s}" fill="none" stroke="{c}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M6 11l6-6 6 6"/></svg>',
    "wave": '<svg viewBox="0 0 24 24" width="{s}" height="{s}" fill="none" stroke="{c}" stroke-width="2.2" stroke-linecap="round"><path d="M6 9v6M10 6v12M14 9v6M18 7v10"/></svg>',
    "sliders": '<svg viewBox="0 0 24 24" width="{s}" height="{s}" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/></svg>',
    "clip": '<svg viewBox="0 0 24 24" width="{s}" height="{s}" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5l-8.6 8.6a5.5 5.5 0 0 1-7.8-7.8l8.6-8.6a3.7 3.7 0 0 1 5.2 5.2l-8.6 8.6a1.8 1.8 0 0 1-2.6-2.6l7.9-7.9"/></svg>',
    "send": '<svg viewBox="0 0 24 24" width="{s}" height="{s}" fill="{c}"><path d="M3 11.5L21 3l-7.5 18-2.6-7.4z"/></svg>',
    "chev": '<svg viewBox="0 0 24 24" width="{s}" height="{s}" fill="none" stroke="{c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>',
}


def ic(name, size, color, extra=""):
    return f'<span class="th-app-ic" {extra}>{_SVG[name].format(s=size, c=color)}</span>'


def _uri(slug, variant):
    p = LOGOS / slug / f"{slug}-{variant}.png"
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode() if p.exists() else ""


def _typed(eid, text):
    return "".join(f'<span class="ch" id="{eid}c{j}">{"&nbsp;" if ch == " " else esc(ch)}</span>' for j, ch in enumerate(text))


# ---- skins: (page background, heading html, composer html, composer height, send-state js) --------------------------

def _chatgpt(eid, e, text):
    bg = "background:#ffffff"
    head = f'<div style="font-weight:600;font-size:50px;letter-spacing:-0.02em;color:#0d0d0d">{esc(e.get("heading", "What can I help with?"))}</div>'
    comp = (f'<div class="th-app-c" id="{eid}-bar" style="height:112px;display:flex;align-items:center;gap:18px;padding:0 20px 0 26px;'
            f'border-radius:56px;background:#fff;border:1.5px solid #e3e3e3;box-shadow:0 6px 24px rgba(0,0,0,.08);font-size:34px">'
            f'{ic("plus", 38, "#0d0d0d")}<div style="position:relative;flex:1;color:#0d0d0d">'
            f'<div class="ph" id="{eid}-ph" style="position:absolute;inset:0;color:#8f8f8f">{esc(e.get("placeholder", "Ask anything"))}</div>'
            f'<div class="tx">{_typed(eid, text)}<span class="caret" id="{eid}-caret" style="background:#0d0d0d"></span></div></div>'
            f'{ic("mic", 36, "#0d0d0d", f"id={eid}-mic")}'
            f'<div id="{eid}-go" style="position:relative;width:68px;height:68px;border-radius:50%;background:#0d0d0d">'
            f'<span id="{eid}-g0" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center">{_SVG["wave"].format(s=34, c="#fff")}</span>'
            f'<span id="{eid}-g1" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;opacity:0">{_SVG["up"].format(s=34, c="#fff")}</span></div></div>')
    return bg, head, comp, 112, [f'tl.set("#{eid}-g0", {{ opacity: 0 }}, {{T}}); tl.set("#{eid}-g1", {{ opacity: 1 }}, {{T}});']


def _claude(eid, e, text):
    bg = "background:#FAF9F5"
    spark = _uri("claude", "color")
    head = (f'<div style="font-family:Georgia,\'Times New Roman\',serif;font-weight:400;font-size:52px;letter-spacing:-0.01em;color:#141413">'
            f'{f"<img src={chr(34)}{spark}{chr(34)} alt={chr(34)}{chr(34)} />" if spark else ""}{esc(e.get("heading", "How can I help you today?"))}</div>')
    comp = (f'<div class="th-app-c" id="{eid}-bar" style="height:150px;padding:24px 22px 18px 28px;border-radius:28px;background:#fff;'
            f'border:1.5px solid #E8E6DC;box-shadow:0 8px 28px rgba(20,20,19,.07);font-size:32px">'
            f'<div style="position:relative;height:44px;color:#141413">'
            f'<div class="ph" id="{eid}-ph" style="position:absolute;inset:0;color:#8f8d86">{esc(e.get("placeholder", "How can I help you today?"))}</div>'
            f'<div class="tx">{_typed(eid, text)}<span class="caret" id="{eid}-caret" style="background:#141413"></span></div></div>'
            f'<div style="display:flex;align-items:center;gap:16px;margin-top:20px">{ic("plus", 30, "#5e5d59")}{ic("sliders", 30, "#5e5d59")}'
            f'<div style="flex:1"></div><span style="font-size:24px;color:#5e5d59">{esc(e.get("model", "Claude"))}</span>{ic("chev", 22, "#5e5d59")}'
            f'<div id="{eid}-go" style="width:52px;height:52px;border-radius:14px;background:#E9B8A4;display:flex;align-items:center;justify-content:center">'
            f'{_SVG["up"].format(s=28, c="#fff")}</div></div></div>')
    return bg, head, comp, 150, [f'tl.to("#{eid}-go", {{ backgroundColor: "#C6613F", duration: 0.15 }}, {{T}});']


def _grok(eid, e, text):
    bg = "background:#151515"
    head = f'<div style="font-weight:600;font-size:48px;letter-spacing:-0.01em;color:#ffffff">{esc(e.get("heading", "What should we explore?"))}</div>'
    comp = (f'<div class="th-app-c" id="{eid}-bar" style="height:150px;padding:24px 20px 18px 28px;border-radius:32px;background:#1F1F1F;'
            f'border:1.5px solid #2c2c2c;font-size:32px">'
            f'<div style="position:relative;height:44px;color:#f2f2f2">'
            f'<div class="ph" id="{eid}-ph" style="position:absolute;inset:0;color:#8b8b8b">{esc(e.get("placeholder", "Type @ to search your apps"))}</div>'
            f'<div class="tx">{_typed(eid, text)}<span class="caret" id="{eid}-caret" style="background:#f2f2f2"></span></div></div>'
            f'<div style="display:flex;align-items:center;gap:14px;margin-top:20px">{ic("plus", 32, "#cfcfcf")}<div style="flex:1"></div>'
            f'<span style="font-size:24px;color:#cfcfcf">{esc(e.get("model", "Fast"))}</span>{ic("chev", 22, "#cfcfcf")}'
            f'<div id="{eid}-go" style="width:56px;height:56px;border-radius:50%;background:#2A4A63;display:flex;align-items:center;justify-content:center">'
            f'{_SVG["up"].format(s=28, c="#ffffff")}</div></div></div>')
    return bg, head, comp, 150, [f'tl.to("#{eid}-go", {{ backgroundColor: "#3B82C4", duration: 0.15 }}, {{T}});']


def _gemini(eid, e, text):
    bg = "background:radial-gradient(ellipse 90% 45% at 50% 100%, rgba(52,92,214,.45) 0%, rgba(19,19,20,0) 70%), #131314"
    head = (f'<div style="font-weight:300;font-size:50px;letter-spacing:-0.01em;color:#e3e3e3">'
            f'{esc(e.get("heading", "Hello, Sid"))}</div>')
    comp = (f'<div class="th-app-c" id="{eid}-bar" style="height:104px;display:flex;align-items:center;gap:18px;padding:0 26px;'
            f'border-radius:52px;background:#1E1F20;border:1.5px solid #2d2e30;font-size:31px">'
            f'{ic("plus", 34, "#c4c7c5")}<div style="position:relative;flex:1;color:#e3e3e3">'
            f'<div class="ph" id="{eid}-ph" style="position:absolute;inset:0;color:#9aa0a6">{esc(e.get("placeholder", "Ask Gemini"))}</div>'
            f'<div class="tx">{_typed(eid, text)}<span class="caret" id="{eid}-caret" style="background:#a8c7fa"></span></div></div>'
            f'<span style="font-size:24px;color:#c4c7c5">{esc(e.get("model", "Flash"))}</span>{ic("chev", 22, "#c4c7c5")}'
            f'<div id="{eid}-go" style="position:relative;width:56px;height:56px">'
            f'<span id="{eid}-g0" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center">{_SVG["mic"].format(s=32, c="#c4c7c5")}</span>'
            f'<span id="{eid}-g1" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;opacity:0;border-radius:50%;background:#a8c7fa">'
            f'{_SVG["up"].format(s=28, c="#062e6f")}</span></div></div>')
    return bg, head, comp, 104, [f'tl.set("#{eid}-g0", {{ opacity: 0 }}, {{T}}); tl.set("#{eid}-g1", {{ opacity: 1 }}, {{T}});']


# Telegram's default iOS chat wallpaper: a soft green-to-blue gradient under a faint doodle pattern
_TG_BG = ("background:radial-gradient(circle at 20% 30%, rgba(255,255,255,.16) 0 2px, transparent 3px) 0 0/46px 46px,"
          "radial-gradient(circle at 70% 70%, rgba(255,255,255,.12) 0 3px, transparent 4px) 0 0/62px 62px,"
          "linear-gradient(160deg, #d7e8a8 0%, #a6d7b0 38%, #86c6c4 70%, #78b5d6 100%)")


def render_world(ctx, e, line, face):
    """The whole ui-world effect for a named app: its page over the room (head-shaped hole, soft bottom edge) and its
    screen in the headroom. Returns the effect's parts; falls back in front over the hair with no headroom."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    app, text = e["app"], e["text"]
    speed = float(e.get("speed", 0.035))
    t0 = at + 0.5
    done = t0 + len(text) * speed
    if app == "telegram":
        return _telegram(ctx, e, line, face, t0, done, speed)
    bg, head, comp, ch, send_js = {"chatgpt": _chatgpt, "claude": _claude, "grok": _grok, "gemini": _gemini}[app](eid, e, text)
    hy = ctx.safe_top - 4
    cy = int(e.get("y", max(hy + 84, ctx.band - ch - 12)))
    over = cy + ch > ctx.top + 40 and "y" not in e
    page = f'<div class="th-app" id="{eid}-bg" style="{bg};{fill_mask(face, ctx.top, line, 260)}"></div>'
    if app in ("grok", "gemini"):  # dark pages: choke the matte's pale fringe (2026-10-19 skin previews)
        page += choke(ctx, at, ctx.out)
    heading = f'<div class="th-app-h" id="{eid}-mark" style="top:{hy}px">{head}</div>'
    bar = comp.replace(f'id="{eid}-bar" style="', f'id="{eid}-bar" style="top:{cy}px;', 1)
    _enter(ctx, eid, at, t0, text, speed)
    for js in send_js:
        ctx.js(js.replace("{T}", t(done + 0.1)))
    ctx.place({"effect": ctx.i, "kind": "ui-world", "app": app, "bar_y": cy, "line": round(line), "bar_in_front": over})
    return _parts(ctx, eid, page + heading, bar, over)


def _telegram(ctx, e, line, face, t0, done, speed):
    eid, at, out = ctx.eid, ctx.at, ctx.out
    text = e["text"]
    hy = ctx.safe_top - 6
    cy = int(e.get("y", max(hy + 76 + 96, ctx.band - 84)))
    over = cy + 72 > ctx.top + 40 and "y" not in e
    av = _uri(e.get("avatar", ""), "tile") if e.get("avatar") else ""
    avatar = (f'<div class="av"><img src="{av}" alt="" /></div>' if av else
              f'<div class="av" style="background:#5EB5F7;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:600;font-size:26px">'
              f'{esc(str(e.get("name", "Agent"))[:1])}</div>')
    header = (f'<div class="th-tg-head" id="{eid}-mark" style="top:{hy}px"><span class="back">&#8249; Chats</span>'
              f'<div class="who"><b>{esc(e.get("name", "Agent"))}</b><span><i id="{eid}-st0">bot</i>'
              f'<i id="{eid}-st1" style="opacity:0;color:#007AFF">typing...</i></span></div>{avatar}</div>')
    comp = (f'<div class="th-app-c" id="{eid}-bar" style="top:{cy}px;height:72px;display:flex;align-items:center;gap:14px;padding:0 10px 0 14px;'
            f'border-radius:22px;background:rgba(247,247,247,.96);box-shadow:0 4px 14px rgba(0,0,0,.08);font-size:30px">'
            f'{ic("clip", 32, "#8e8e93")}<div style="position:relative;flex:1;height:50px;box-sizing:border-box;padding:6px 18px;border-radius:25px;'
            f'background:#fff;border:1px solid #d9d9de;color:#000"><div class="ph" id="{eid}-ph" style="position:absolute;left:18px;top:6px;color:#a2a2a7">Message</div>'
            f'<div class="tx">{_typed(eid, text)}<span class="caret" id="{eid}-caret" style="background:#007AFF"></span></div></div>'
            f'<div id="{eid}-go" style="position:relative;width:50px;height:50px">'
            f'<span id="{eid}-g0" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center">{_SVG["mic"].format(s=32, c="#8e8e93")}</span>'
            f'<span id="{eid}-g1" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;opacity:0;border-radius:50%;background:#007AFF">'
            f'{_SVG["up"].format(s=28, c="#fff")}</span></div></div>')
    stamp = esc(e.get("time", "18:02"))
    bubble = (f'<div class="th-tg-bub" id="{eid}-bub" style="top:{cy - 84}px">{esc(text)}<small>{stamp} &#10003;&#10003;</small></div>')
    page = f'<div class="th-app" id="{eid}-bg" style="{_TG_BG};{fill_mask(face, ctx.top, line, 260)}"></div>'
    _enter(ctx, eid, at, t0, text, speed)
    ctx.js(f'tl.set("#{eid}-g0", {{ opacity: 0 }}, {t(t0)}); tl.set("#{eid}-g1", {{ opacity: 1 }}, {t(t0)});')
    sent = done + 0.2
    # sent: the field empties, the bubble rises out of it, the header says typing...
    ctx.js(f'tl.set("#{eid} .th-app-c .tx .ch, #{eid}-f .th-app-c .tx .ch", {{ display: "none" }}, {t(sent)});')
    ctx.js(f'tl.set("#{eid}-ph", {{ opacity: 1 }}, {t(sent)}); tl.set("#{eid}-g0", {{ opacity: 1 }}, {t(sent)}); tl.set("#{eid}-g1", {{ opacity: 0 }}, {t(sent)});')
    ctx.hide(f"#{eid}-bub")
    ctx.js(f'tl.fromTo("#{eid}-bub", {{ opacity: 0, y: 60, scale: 0.92 }}, {{ opacity: 1, y: 0, scale: 1, transformOrigin: "100% 100%", duration: 0.35, ease: {OUT}, immediateRender: false }}, {t(sent)});')
    ctx.js(f'tl.set("#{eid}-st0", {{ opacity: 0 }}, {t(sent + 0.5)}); tl.set("#{eid}-st1", {{ opacity: 1 }}, {t(sent + 0.5)});')
    ctx.place({"effect": ctx.i, "kind": "ui-world", "app": "telegram", "bar_y": cy, "line": round(line), "bar_in_front": over})
    return _parts(ctx, eid, page + header + bubble, comp, over)


def _enter(ctx, eid, at, t0, text, speed):
    ctx.hide(f"#{eid}-bg")
    ctx.js(f'tl.fromTo("#{eid}-bg", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.25, ease: "power3.out", immediateRender: false }}, {t(at)});')
    ctx.enter(f"#{eid}-mark", at + 0.15, "y: -14", 0.3)
    ctx.enter(f"#{eid}-bar", at + 0.2, "y: 26, scale: 0.97", 0.35)
    ctx.js(f'tl.set("#{eid}-ph", {{ opacity: 0 }}, {t(t0)});')
    for j in range(len(text)):
        ctx.js(f'tl.set("#{eid}c{j}", {{ display: "inline" }}, {t(t0 + j * speed)});')


def _parts(ctx, eid, behind_html, bar, over):
    if over:  # no headroom (lean-in): the screen's controls come in front, over the hair
        if ctx.out < ctx.end - 0.01:
            ctx.js(f'tl.to("#{eid}-f", {{ y: -60, opacity: 0, duration: 0.2, ease: {IN} }}, {t(ctx.out - 0.2)});')
        return [("behind", f'<div id="{eid}">{behind_html}</div>'), ("front", f'<div id="{eid}-f">{bar}</div>')]
    return [("behind", f'<div id="{eid}">{behind_html}{bar}</div>')]


def lint(e, i):
    errs = []
    app = e.get("app")
    if app is None:
        return errs
    if app not in APPS:
        errs.append(f"effect {i} ui-world app {app!r} has no skin; skins: {', '.join(APPS)} (add one in th_effects/_apps.py "
                    f"and make-motion-graphics/references/app-ui/README.md)")
    if app == "telegram" and len(str(e.get("text", ""))) > 30:
        errs.append(f"effect {i} telegram message is over 30 characters (one bubble line)")
    if e.get("avatar") and LOGOS is not None and not (LOGOS / str(e["avatar"]) / f"{e['avatar']}-tile.png").exists():
        errs.append(f"effect {i} telegram avatar {e['avatar']!r} is not in the logo kit")
    return errs
