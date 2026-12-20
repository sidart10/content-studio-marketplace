"""App-interface effects: prompt-bar (a chat input types a prompt; the send button turns into a check)."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from ._common import esc, t

KINDS = ("prompt-bar",)

CSS = """
.th-bar { position: absolute; left: 130px; width: 820px; height: 112px; box-sizing: border-box; display: flex; align-items: center; padding: 0 22px 0 36px; border-radius: 56px; background: #fff; box-shadow: 0 16px 36px rgba(25,23,20,.16); }
.th-bar .ph { position: absolute; left: 36px; font-weight: 500; font-size: 34px; color: #8f897f; }
.th-bar .tx { flex: 1; font-weight: 600; font-size: 34px; letter-spacing: -0.01em; color: var(--ink); white-space: nowrap; overflow: hidden; }
.th-bar .tx .ch { display: none; } .th-bar .caret { display: inline-block; width: 3px; height: 38px; margin-left: 2px; vertical-align: -6px; background: var(--accent); }
.th-bar .go { position: relative; width: 72px; height: 72px; border-radius: 50%; background: var(--accent); color: #fff; font-weight: 800; font-size: 38px; }
.th-bar .go span { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; }
.th-bar .sent { position: absolute; left: 38px; top: 10px; font-weight: 700; font-size: 18px; letter-spacing: 0.16em; text-transform: uppercase; color: var(--graphite); }
.th-bar .tx.it { font-family: var(--voice2); font-style: italic; font-weight: 500; font-size: 38px; }
"""

EXAMPLE = {"prompt-bar": {"kind": "prompt-bar", "text": "What did you read to answer that?"}}


def render(ctx, e):
    eid, at, band, label = ctx.eid, ctx.at, ctx.band, ctx.label
    by = int(e.get("y", max(ctx.safe_top, band - 112 - 10)))
    chars = "".join(f'<span class="ch" id="{eid}c{j}">{"&nbsp;" if ch == " " else esc(ch)}</span>' for j, ch in enumerate(e["text"]))
    html = (f'<div id="{eid}">{label}<div class="th-bar" id="{eid}-bar" style="top:{by}px"><div class="ph" id="{eid}-ph">{esc(e.get("placeholder", "Ask anything"))}</div>'
            f'<div class="sent" id="{eid}-sent">Sent</div><div class="tx" id="{eid}-tx">{chars}<span class="caret" id="{eid}-caret"></span></div>'
            f'<div class="go" id="{eid}-go"><span id="{eid}-up">&#8593;</span><span id="{eid}-ok" style="opacity:0">&#10003;</span></div></div></div>')
    ctx.enter(f"#{eid}-bar", at, "y: 40, scale: 0.96", 0.35)
    speed = float(e.get("speed", 0.03))
    t0 = at + 0.3
    ctx.js(f'tl.set("#{eid}-ph", {{ opacity: 0 }}, {t(t0)});')
    for j in range(len(e["text"])):
        ctx.js(f'tl.set("#{eid}c{j}", {{ display: "inline" }}, {t(t0 + j * speed)});')
    sent = float(e.get("sent_at", t0 + len(e["text"]) * speed + 0.25))
    ctx.js(f'tl.set("#{eid}-caret", {{ opacity: 0 }}, {t(sent)});')
    ctx.js(f'tl.fromTo("#{eid}-go", {{ scale: 1 }}, {{ scale: 0.82, duration: 0.08, yoyo: true, repeat: 1, ease: "power2.out", immediateRender: false }}, {t(sent)});')
    ctx.js(f'tl.set("#{eid}-up", {{ opacity: 0 }}, {t(sent + 0.08)}); tl.set("#{eid}-ok", {{ opacity: 1 }}, {t(sent + 0.08)}); tl.to("#{eid}-go", {{ backgroundColor: "#191714", duration: 0.15 }}, {t(sent + 0.08)});')
    # once sent, the prompt restyles into the second voice under a small "Sent" label (the reference's prompt bar)
    if e.get("restyle", True):
        ctx.hide(f"#{eid}-sent")
        ctx.js(f'tl.to("#{eid}-tx", {{ opacity: 0, duration: 0.08, ease: "none" }}, {t(sent + 0.12)});')
        ctx.js(f'tl.set("#{eid}-tx", {{ attr: {{ class: "tx it" }} }}, {t(sent + 0.2)});')
        ctx.js(f'tl.to("#{eid}-tx", {{ opacity: 1, y: 6, duration: 0.2, ease: "power2.out" }}, {t(sent + 0.2)});')
        ctx.js(f'tl.fromTo("#{eid}-sent", {{ opacity: 0, y: 6 }}, {{ opacity: 1, y: 0, duration: 0.2, ease: "power2.out", immediateRender: false }}, {t(sent + 0.2)});')
    return [("front", html)]


def lint(e, i):
    if len(str(e.get("text", ""))) > 34:
        return [f"effect {i} prompt-bar text is over 34 characters; it runs out of the bar"]
    return []
