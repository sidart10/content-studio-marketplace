"""Picture forms for editorial Shorts: the number or claim shown as something that happens, not a text card.

Sid on the ai-security-race rough v1 (2026-10-22): "It's just text everywhere. Why are there no other visuals in our
editorial setup?... It should be able to do a lot more." These forms are mixed into build_composition.Build; each draws
inside the safe box (x 96-984, content in y 220-1360 so the caption pill below stays clear), keeps the builder's
grammar (rise in, expo/power3 easing, lift out, Inter only, one accent) and is deterministic under seeking: every
random choice is made here in Python with a seeded generator, never in the page.

Forms and their fields (times are absolute timeline seconds):
  tiles       title, sub, count (tiles, default 1200), cols (40), hits (how many turn), hit_at, hit_dur (spread),
              hit_color, stats [{text, at}] (up to 2 chips under the grid; *word* = accent), pin {logo, name, at}
              (a logo chip lands on one hit tile)
  counter     title, sub, from, to, prefix, suffix, count_at, count_dur, label_from, label_to, label_to_at,
              step {text, at} (a chip between the two states, e.g. "÷ 100 break-ins")
  icons       title, sub, groups (up to 2) [{icon "window"|"person", count, lit, logo, at, lit_at, label, label_at}]
  logo-wall   title, sub, logos [{logo, name, at}] (up to 6), more {text, at} (an extra tile), counter {to, prefix,
              suffix, label, at, dur}, kicker {text, at}
  squeeze     title, sub, start_label, end_label, segments [labels], at, squeeze_at, from_text, to_text
  race        title, sub, lanes (2) [{name, verb, color}], at, dur, finish, finish_at
  checklist   title, sub, items (up to 3) [{text, at, icons ["phone","laptop","router","refresh","power"]}]
  stack       cards [{src, at}] (images of real headlines, 920 wide), credit
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import random
import re

ACCENT = "var(--accent)"
esc = t = n = None  # set by build_composition (its escaping and time formatting), so both files share one definition
HIT = "#ff4b3a"

CSS = """
.pf-tg { position: absolute; left: 96px; width: 888px; display: grid; gap: 4px; }
.pf-tg i { display: block; aspect-ratio: 1; border-radius: 4px; background: #e6e2da; }
.pf-stat { position: absolute; left: 0; right: 0; margin: 0 auto; width: fit-content; padding: 18px 28px; border-radius: 22px; background: #fff; box-shadow: 0 14px 34px rgba(25,23,20,.08); font-weight: 800; font-size: 46px; letter-spacing: -0.02em; white-space: nowrap; }
.pf-stat em, .pf-cnt em, .pf-squ em { font-style: normal; color: color-mix(in srgb, var(--accent) 85%, #000); }
.pf-stat.hot em { color: #d63a2b; }
.pf-pin { position: absolute; display: flex; align-items: center; gap: 14px; padding: 14px 22px; border-radius: 20px; background: #fff; box-shadow: 0 16px 36px rgba(25,23,20,.16); font-weight: 800; font-size: 40px; white-space: nowrap; }
.pf-pin img { width: 52px; height: 52px; object-fit: contain; }
.pf-pin .stem { position: absolute; left: 50%; bottom: -26px; width: 4px; height: 26px; margin-left: -2px; background: var(--ink); }
.pf-cnt { position: absolute; left: 96px; width: 888px; text-align: center; font-weight: 800; font-size: 230px; letter-spacing: -0.05em; line-height: 1; font-variant-numeric: tabular-nums; }
.pf-cntlab { position: absolute; left: 96px; width: 888px; text-align: center; font-weight: 600; font-size: 46px; color: var(--graphite); }
.pf-step { position: absolute; left: 0; right: 0; margin: 0 auto; width: fit-content; padding: 16px 28px; border-radius: 20px; background: var(--ink); color: #fff; font-weight: 800; font-size: 50px; white-space: nowrap; }
.pf-ig { position: absolute; left: 96px; width: 888px; display: flex; flex-wrap: wrap; justify-content: center; gap: 18px; }
.pf-win { position: relative; width: 160px; height: 124px; border-radius: 14px; background: #fff; box-shadow: 0 10px 24px rgba(25,23,20,.08); border: 4px solid transparent; box-sizing: border-box; display: flex; align-items: center; justify-content: center; }
.pf-win:before { content: ""; position: absolute; left: 12px; top: 10px; width: 36px; height: 8px; border-radius: 4px; background: radial-gradient(circle at 4px 4px, #d9d4cb 4px, transparent 4.5px) 0 0/14px 8px repeat-x; }
.pf-win img { width: 104px; height: 64px; object-fit: contain; margin-top: 16px; opacity: 0; }
.pf-per { width: 64px; height: 104px; position: relative; }
.pf-per:before { content: ""; position: absolute; left: 16px; top: 0; width: 32px; height: 32px; border-radius: 50%; background: var(--ink); }
.pf-per:after { content: ""; position: absolute; left: 4px; top: 40px; width: 56px; height: 64px; border-radius: 28px 28px 10px 10px; background: var(--ink); }
.pf-iglab { position: absolute; left: 96px; width: 888px; text-align: center; font-weight: 800; font-size: 54px; letter-spacing: -0.025em; }
.pf-iglab em { font-style: normal; color: color-mix(in srgb, var(--accent) 85%, #000); }
.pf-lw { position: absolute; left: 96px; width: 888px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 30px; }
.pf-lt { height: 200px; border-radius: 28px; background: #fff; box-shadow: 0 14px 34px rgba(25,23,20,.08); display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; font-weight: 700; font-size: 32px; }
.pf-lt img { width: 92px; height: 92px; object-fit: contain; }
.pf-lt.more { background: var(--ink); color: #fff; font-weight: 800; font-size: 40px; text-align: center; padding: 0 16px; }
.pf-squ { position: absolute; left: 96px; width: 888px; }
.pf-squ .track { position: relative; height: 120px; border-radius: 24px; background: #fff; box-shadow: 0 14px 34px rgba(25,23,20,.08); overflow: hidden; }
.pf-squ .fillbar { position: absolute; left: 0; top: 0; height: 120px; width: 888px; display: flex; transform-origin: 0 50%; }
.pf-squ .seg { flex: 1; border-right: 4px solid #fff; background: color-mix(in srgb, #d63a2b 82%, #fff); color: #fff; font-weight: 800; font-size: 30px; display: flex; align-items: center; justify-content: center; }
.pf-squ .ends { display: flex; justify-content: space-between; margin-top: 20px; font-weight: 700; font-size: 38px; color: var(--graphite); }
.pf-squ .big { margin-top: 90px; text-align: center; font-weight: 800; font-size: 120px; letter-spacing: -0.04em; }
.pf-squ .big .from { position: relative; color: #8a847c; }
.pf-squ .big .strike { position: absolute; left: -6px; top: 62px; height: 10px; width: calc(100% + 12px); background: #ff4b3a; border-radius: 5px; transform-origin: 0 50%; }
.pf-lane { position: absolute; left: 96px; width: 888px; height: 230px; }
.pf-lane .nm { font-weight: 800; font-size: 50px; letter-spacing: -0.02em; }
.pf-lane .vb { font-weight: 600; font-size: 34px; color: var(--graphite); margin-left: 14px; }
.pf-lane .trk { position: absolute; left: 0; top: 90px; width: 888px; height: 70px; border-radius: 35px; background: #ebe7df; overflow: hidden; }
.pf-lane .run { position: absolute; left: 0; top: 0; height: 70px; width: 888px; border-radius: 35px; transform-origin: 0 50%; }
.pf-finish { position: absolute; top: 470px; width: 6px; height: 600px; left: 900px; background: repeating-linear-gradient(180deg, var(--ink) 0 18px, transparent 18px 36px); }
.pf-finlab { position: absolute; left: 0; right: 0; margin: 0 auto; width: fit-content; padding: 16px 28px; border-radius: 20px; background: var(--ink); color: #fff; font-weight: 800; font-size: 46px; white-space: nowrap; }
.pf-ck { position: absolute; left: 96px; width: 888px; height: 230px; border-radius: 30px; background: #fff; box-shadow: 0 14px 34px rgba(25,23,20,.08); display: flex; align-items: center; gap: 30px; padding: 0 40px; box-sizing: border-box; }
.pf-ck .box { flex: none; width: 84px; height: 84px; border-radius: 22px; border: 6px solid var(--ink); box-sizing: border-box; position: relative; }
.pf-ck .box svg { position: absolute; left: 6px; top: 8px; width: 60px; height: 52px; }
.pf-ck .box path { stroke: var(--accent); stroke-width: 12; fill: none; stroke-linecap: round; stroke-linejoin: round; }
.pf-ck .tx { flex: 1 1 auto; font-weight: 800; font-size: 60px; letter-spacing: -0.025em; white-space: nowrap; }
.pf-ck .devs { flex: none; display: flex; gap: 14px; }
.pf-ck .devs svg { width: 74px; height: 74px; }
.pf-dev { fill: none; stroke: var(--ink); stroke-width: 5; stroke-linecap: round; stroke-linejoin: round; }
.pf-stk { position: absolute; left: 80px; width: 920px; border-radius: 20px; box-shadow: 0 22px 46px rgba(25,23,20,.16); overflow: hidden; }
.pf-stk img { display: block; width: 920px; }
"""

DEVICES = {  # simple line drawings, editorial ink, never a fake product screen
    "phone": '<rect x="22" y="6" width="36" height="68" rx="8"/><line x1="34" y1="64" x2="46" y2="64"/>',
    "laptop": '<rect x="12" y="14" width="56" height="38" rx="5"/><path d="M4 62 H76 L70 70 H10 Z"/>',
    "router": '<rect x="8" y="42" width="64" height="24" rx="6"/><line x1="22" y1="42" x2="16" y2="16"/><line x1="58" y1="42" x2="64" y2="16"/><circle cx="24" cy="54" r="3"/><circle cx="36" cy="54" r="3"/>',
    "refresh": '<path d="M62 30 A26 26 0 1 0 64 50"/><path d="M62 14 V30 H46"/>',
    "power": '<path d="M28 20 A26 26 0 1 0 52 20"/><line x1="40" y1="8" x2="40" y2="38"/>',
}


def mark(s, esc):
    return re.sub(r"\*([^*]+)\*", r"<em>\1</em>", esc(s))


def svg(name):
    return f'<svg viewBox="0 0 80 80" class="pf-dev">{DEVICES[name]}</svg>'


class PictureForms:
    """Mixed into build_composition.Build; uses its helpers (header, enter, clip_layer, lift_out, logo, js, hidden)."""

    def _sub_top(self, s, title_top=240):
        return title_top + 80 * (s["title"].count("\n") + 1) + 10

    def tiles(self, sid, s):
        count, cols = int(s.get("count", 1200)), int(s.get("cols", 40))
        rows = -(-count // cols)
        inner = self.header(sid, s)
        cell = (888 - 4 * (cols - 1)) / cols
        top = 470
        inner += f'<div class="pf-tg" id="{sid}-g" style="top:{top}px;grid-template-columns:repeat({cols},1fr)">' + "<i></i>" * count + "</div>"
        grid_h = rows * cell + (rows - 1) * 4
        rng = random.Random(f"{sid}-{count}-{s.get('hits')}")
        hits = sorted(rng.sample(range(count), int(s.get("hits", 0))))
        order = hits[:]
        rng.shuffle(order)
        # the grid builds from the middle out, then the hits land one by one in a seeded order
        self.js.append(f'tl.fromTo("#{sid}-g i", {{ scale: 0, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.35, ease: "power3.out", stagger: {{ each: {0.9 / count:.5f}, from: "center", grid: [{rows}, {cols}] }} }}, {t(s["start"] + 0.15)});')
        hc = s.get("hit_color", HIT)
        if hits:
            h0, hd = float(s["hit_at"]), float(s.get("hit_dur", 1.6))
            for k, idx in enumerate(order):
                self.js.append(f'tl.to("#{sid}-g i:nth-child({idx + 1})", {{ backgroundColor: "{hc}", scale: 1.35, duration: 0.18, ease: "power3.out" }}, {t(h0 + hd * k / len(order))});')
                self.js.append(f'tl.to("#{sid}-g i:nth-child({idx + 1})", {{ scale: 1, duration: 0.25, ease: "power2.out" }}, {t(h0 + hd * k / len(order) + 0.18)});')
        y = top + grid_h + 46
        for i, st in enumerate(s.get("stats", [])[:2]):
            hot = " hot" if i == 1 else ""
            inner += f'<div class="pf-stat{hot}" id="{sid}-st{i}" style="top:{y + i * 118:.0f}px">{mark(st["text"], esc)}</div>'
            self.enter(f"#{sid}-st{i}", st["at"], "y: 40, scale: 0.96", 0.35)
        p = s.get("pin")
        if p and hits:
            mid_r, mid_c = rows / 2, cols / 2
            idx = min((h for h in hits if divmod(h, cols)[0] >= 4), key=lambda h: (divmod(h, cols)[0] - mid_r) ** 2 + (divmod(h, cols)[1] - mid_c) ** 2, default=order[0])
            r, c = divmod(idx, cols)
            cx, cy = 96 + c * (cell + 4) + cell / 2, top + r * (cell + 4)
            inner += (f'<div class="pf-pin" id="{sid}-pin" style="left:{min(984 - 300, max(96, cx - 150)):.0f}px;top:{cy - 120:.0f}px">'
                      f'{self.logo(p)}{esc(p.get("name", ""))}<div class="stem"></div></div>')
            self.enter(f"#{sid}-pin", p["at"], "y: -40, scale: 0.9", 0.35)
        self.clip_layer(sid, s, inner, "scene paper")
        self.lift_out(f"#{sid} > *", s)

    def counter(self, sid, s):
        inner = self.header(sid, s)
        pre, suf = s.get("prefix", ""), s.get("suffix", "")
        a, b = float(s["from"]), float(s["to"])
        fmt = lambda v: f"{pre}{int(round(v)):,}{suf}"
        inner += f'<div class="pf-cntlab" id="{sid}-lf" style="top:540px">{esc(s.get("label_from", ""))}</div>'
        inner += f'<div class="pf-cnt" id="{sid}-n" style="top:660px">{esc(fmt(a))}</div>'
        if s.get("step"):
            inner += f'<div class="pf-step" id="{sid}-step" style="top:950px">{esc(s["step"]["text"])}</div>'
            self.enter(f"#{sid}-step", s["step"]["at"], "y: 30, scale: 0.9", 0.3)
        inner += f'<div class="pf-cntlab" id="{sid}-lt" style="top:1100px">{esc(s.get("label_to", ""))}</div>'
        self.enter(f"#{sid}-n", s["start"] + 0.2, "y: 50", 0.4)
        self.enter(f"#{sid}-lf", s["start"] + 0.25, "y: 20", 0.35)
        self.enter(f"#{sid}-lt", s.get("label_to_at", float(s["count_at"]) + float(s.get("count_dur", 1.0))), "y: 20", 0.35)
        # the number rolls on the timeline: a proxy object tweened and written back on every render (seek-safe)
        self.js.append(f'(() => {{ const o = {{ v: {a} }}, el = document.querySelector("#{sid}-n"); '
                       f'tl.to(o, {{ v: {b}, duration: {t(s.get("count_dur", 1.0))}, ease: "power3.inOut", onUpdate: () => {{ '
                       f'el.textContent = "{pre}" + Math.round(o.v).toLocaleString("en-US") + "{suf}"; }} }}, {t(s["count_at"])}); '
                       f'tl.to(el, {{ color: "{s.get("to_color", "#2f5fe0")}", duration: 0.3 }}, {t(float(s["count_at"]) + float(s.get("count_dur", 1.0)) - 0.2)}); }})();')
        self.clip_layer(sid, s, inner, "scene paper")
        self.lift_out(f"#{sid} > *", s)

    def icons(self, sid, s):
        inner = self.header(sid, s)
        # the groups sit centred in the room between the header and the caption band, never bunched at the top
        # (Sid's "looks cheap because it's empty", Duet 2026-10-21)
        hs = [(124 * 2 + 18 if g.get("icon", "window") == "window" else 104) + (26 + 70 if g.get("label") else 0) for g in s["groups"][:2]]
        total = sum(hs) + 60 * (len(hs) - 1)
        y = int(max(self._sub_top(s) + 120, 220 + (1360 - 220 - total) / 2 + 60))
        for gi, g in enumerate(s["groups"][:2]):
            kind, cnt = g.get("icon", "window"), int(g["count"])
            cells = ""
            for k in range(cnt):
                if kind == "window":
                    cells += f'<div class="pf-win" id="{sid}-g{gi}-{k}">{self.logo(g) if k < int(g.get("lit", 0)) else ""}</div>'
                else:
                    cells += f'<div class="pf-per" id="{sid}-g{gi}-{k}"></div>'
            h = 124 * 2 + 18 if kind == "window" else 104
            inner += f'<div class="pf-ig" id="{sid}-g{gi}" style="top:{y}px">{cells}</div>'
            self.js.append(f'tl.fromTo("#{sid}-g{gi} > div", {{ opacity: 0, y: 40, scale: 0.9 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.35, ease: "power3.out", stagger: 0.05 }}, {t(g["at"])});')
            self.hidden.append(f"#{sid}-g{gi} > div")
            lit_at = g.get("lit_at")
            if kind == "window" and lit_at is not None:
                for k in range(int(g.get("lit", 0))):
                    self.js.append(f'tl.to("#{sid}-g{gi}-{k}", {{ borderColor: "#7A86B8", duration: 0.2 }}, {t(float(lit_at) + 0.12 * k)});')
                    self.js.append(f'tl.fromTo("#{sid}-g{gi}-{k} img", {{ opacity: 0, scale: 0.6 }}, {{ opacity: 1, scale: 1, duration: 0.25, ease: "power3.out" }}, {t(float(lit_at) + 0.12 * k)});')
            if g.get("label"):
                inner += f'<div class="pf-iglab" id="{sid}-l{gi}" style="top:{y + h + 26}px">{mark(g["label"], esc)}</div>'
                self.enter(f"#{sid}-l{gi}", g.get("label_at", g["at"] + 0.4), "y: 30", 0.35)
            y += h + (26 + 70 if g.get("label") else 0) + 60
        self.clip_layer(sid, s, inner, "scene paper")
        self.lift_out(f"#{sid} > *", s)

    def logo_wall(self, sid, s):
        inner = self.header(sid, s)
        tiles = ""
        for i, l in enumerate(s["logos"][:6]):
            tiles += f'<div class="pf-lt" id="{sid}-l{i}">{self.logo(l)}{esc(l.get("name", ""))}</div>'
            self.enter(f"#{sid}-l{i}", l["at"], "y: 60, scale: 0.85", 0.35)
        if s.get("more"):
            tiles += f'<div class="pf-lt more" id="{sid}-more">{esc(s["more"]["text"])}</div>'
            self.enter(f"#{sid}-more", s["more"]["at"], "y: 60, scale: 0.85", 0.35)
        inner += f'<div class="pf-lw" style="top:470px">{tiles}</div>'
        rows = -(-(len(s["logos"][:6]) + (1 if s.get("more") else 0)) // 3)
        y = 470 + rows * 230 + 30
        c = s.get("counter")
        if c:
            inner += f'<div class="pf-cnt" id="{sid}-n" style="top:{y}px;font-size:150px">{esc(c.get("prefix", ""))}0{esc(c.get("suffix", ""))}</div>'
            inner += f'<div class="pf-cntlab" id="{sid}-nl" style="top:{y + 192}px">{esc(c.get("label", ""))}</div>'
            self.enter(f"#{sid}-n", c["at"], "y: 30", 0.3)
            self.enter(f"#{sid}-nl", c["at"] + 0.1, "y: 20", 0.3)
            self.js.append(f'(() => {{ const o = {{ v: 0 }}, el = document.querySelector("#{sid}-n"); '
                           f'tl.to(o, {{ v: {float(c["to"])}, duration: {t(c.get("dur", 0.9))}, ease: "power3.out", onUpdate: () => {{ '
                           f'el.textContent = "{c.get("prefix", "")}" + Math.round(o.v).toLocaleString("en-US") + "{c.get("suffix", "")}"; }} }}, {t(c["at"])}); }})();')
        k = s.get("kicker")
        if k:
            inner += f'<div class="cx rkick" id="{sid}-k" style="top:{y + 282}px;font-size:58px">{mark(k["text"], esc)}</div>'
            self.enter(f"#{sid}-k", k["at"], "y: 30", 0.35)
        self.clip_layer(sid, s, inner, "scene paper")
        self.lift_out(f"#{sid} > *", s)

    def squeeze(self, sid, s):
        inner = self.header(sid, s)
        segs = "".join(f'<div class="seg"><span>{esc(x)}</span></div>' for x in s["segments"])
        inner += (f'<div class="pf-squ" id="{sid}-q" style="top:560px"><div class="track"><div class="fillbar" id="{sid}-fb">{segs}</div></div>'
                  f'<div class="ends"><span>{esc(s.get("start_label", ""))}</span><span id="{sid}-end">{esc(s.get("end_label", ""))}</span></div>'
                  f'<div class="big"><span class="from" id="{sid}-from">{esc(s.get("from_text", ""))}<span class="strike" id="{sid}-strike"></span></span> '
                  f'<em id="{sid}-to">{esc(s.get("to_text", ""))}</em></div></div>')
        self.js.append(f'tl.fromTo("#{sid}-fb", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.8, ease: "power3.out" }}, {t(s["at"])});')
        sq = float(s["squeeze_at"])
        self.js.append(f'tl.to("#{sid}-fb", {{ scaleX: {float(s.get("squeeze_to", 0.08))}, duration: 0.7, ease: "power3.inOut" }}, {t(sq)});')
        self.js.append(f'tl.to("#{sid}-fb .seg span", {{ opacity: 0, duration: 0.2 }}, {t(sq)});')
        self.js.append(f'gsap.set("#{sid}-strike", {{ scaleX: 0 }});')
        self.js.append(f'tl.to("#{sid}-strike", {{ scaleX: 1, duration: 0.25, ease: "power3.out" }}, {t(sq + 0.1)});')
        self.enter(f"#{sid}-from", s["at"] + 0.3, "y: 20", 0.3)
        self.enter(f"#{sid}-to", s.get("to_at", sq + 0.6), "y: 20, scale: 0.9", 0.3)
        self.clip_layer(sid, s, inner, "scene paper")
        self.lift_out(f"#{sid} > *", s)

    def race(self, sid, s):
        inner = self.header(sid, s)
        rng = random.Random(f"{sid}-race")
        at, dur = float(s["at"]), float(s.get("dur", 2.4))
        for i, ln in enumerate(s["lanes"][:2]):
            col = ln.get("color", "#5B8CFF" if i == 0 else "#6F685E")
            inner += (f'<div class="pf-lane" id="{sid}-ln{i}" style="top:{520 + i * 270}px"><span class="nm">{esc(ln["name"])}</span>'
                      f'<span class="vb">{esc(ln.get("verb", ""))}</span><div class="trk"><div class="run" id="{sid}-run{i}" style="background:{col}"></div></div></div>')
            self.enter(f"#{sid}-ln{i}", at - 0.4 + 0.12 * i, "y: 40", 0.35)
            self.js.append(f'gsap.set("#{sid}-run{i}", {{ scaleX: 0.02 }});')
            # neck and neck: each lane surges in three seeded legs, so the lead changes and nobody has won yet
            x = 0.02
            for leg in range(3):
                x = min(0.97, x + rng.uniform(0.22, 0.34))
                self.js.append(f'tl.to("#{sid}-run{i}", {{ scaleX: {x:.3f}, duration: {dur / 3:.3f}, ease: "power2.inOut" }}, {t(at + leg * dur / 3)});')
        inner += f'<div class="pf-finish" style="top:540px;height:520px"></div>'
        if s.get("finish"):
            inner += f'<div class="pf-finlab" id="{sid}-fin" style="top:1110px">{esc(s["finish"])}</div>'
            self.enter(f"#{sid}-fin", s.get("finish_at", at), "y: 30", 0.3)
        self.clip_layer(sid, s, inner, "scene paper")
        self.lift_out(f"#{sid} > *", s)

    def checklist(self, sid, s):
        inner = self.header(sid, s)
        for i, it in enumerate(s["items"][:3]):
            devs = "".join(svg(d) for d in it.get("icons", []))
            inner += (f'<div class="pf-ck" id="{sid}-c{i}" style="top:{500 + i * 262}px"><div class="box"><svg viewBox="0 0 60 52">'
                      f'<path id="{sid}-tick{i}" d="M6 28 L22 44 L54 8" pathLength="1" style="stroke-dasharray:1;stroke-dashoffset:1"/></svg></div>'
                      f'<div class="tx">{esc(it["text"])}</div><div class="devs">{devs}</div></div>')
            self.enter(f"#{sid}-c{i}", it["at"], "y: 60", 0.4)
            self.js.append(f'tl.to("#{sid}-tick{i}", {{ strokeDashoffset: 0, duration: 0.35, ease: "power3.out" }}, {t(float(it["at"]) + 0.3)});')
            for j in range(len(it.get("icons", []))):
                ia = it.get("icon_at", [])
                if j < len(ia):
                    self.enter(f"#{sid}-c{i} .devs svg:nth-child({j + 1})", ia[j], "y: 20, scale: 0.7", 0.3)
        self.clip_layer(sid, s, inner, "scene paper")
        self.lift_out(f"#{sid} > *", s)

    def stack(self, sid, s):
        inner, y = "", 300
        for i, c in enumerate(s["cards"]):
            self.media.append(c["src"])
            h = int(c.get("h", 160))
            inner += f'<div class="pf-stk" id="{sid}-k{i}" style="top:{y}px"><img src="{esc(c["src"])}" alt="" /></div>'
            self.hidden.append(f"#{sid}-k{i}")
            self.js.append(f'tl.fromTo("#{sid}-k{i}", {{ opacity: 0, y: 220, rotation: {(-3 if i % 2 else 3)}, scale: 1.04 }}, {{ opacity: 1, y: 0, rotation: 0, scale: 1, duration: 0.42, ease: "expo.out", immediateRender: false }}, {t(c["at"])});')
            y += h + 22
        if s.get("credit"):
            inner += f'<div class="cx credit dark">{esc(s["credit"])}</div>'
        self.clip_layer(sid, s, inner, "scene paper")
        self.lift_out(f"#{sid} > *", s)


JOBS = {"tiles": "compare", "counter": "compare", "icons": "compare", "logo-wall": "structure", "squeeze": "change",
        "race": "structure", "checklist": "structure", "stack": "source"}


def lint(s, cue, errs):
    """Form-specific checks, called from build_composition.lint with its cue() and error list."""
    f, nm = s["form"], s.get("id", s["form"])
    if f in ("tiles", "counter", "icons", "logo-wall", "squeeze") and not (s.get("sub") or s.get("source")):
        errs.append(f"{nm}: numbers on screen need a source line (sub)")
    if f in ("tiles", "counter", "icons", "logo-wall", "squeeze", "race", "checklist") and not s.get("title"):
        errs.append(f"{nm}: {f} needs a title")
    if f == "tiles":
        if int(s.get("hits", 0)) > int(s.get("count", 1200)):
            errs.append(f"{nm}: more hits than tiles")
        cue(s, "hit_at", s.get("hit_at"))
        for st in s.get("stats", []):
            cue(s, "stat", st.get("at"))
        cue(s, "pin", (s.get("pin") or {}).get("at"))
    if f == "counter":
        cue(s, "count_at", s.get("count_at"))
        cue(s, "step", (s.get("step") or {}).get("at"))
    if f == "icons":
        if not 1 <= len(s.get("groups", [])) <= 2:
            errs.append(f"{nm}: icons takes 1 or 2 groups")
        for g in s.get("groups", []):
            if g.get("icon", "window") == "window" and int(g["count"]) > 10:
                errs.append(f"{nm}: more than 10 windows run into the caption band")
            cue(s, "group", g.get("at"))
            cue(s, "lit_at", g.get("lit_at"))
            cue(s, "label", g.get("label_at"))
    if f == "logo-wall":
        if not 1 <= len(s.get("logos", [])) <= 6:
            errs.append(f"{nm}: logo-wall takes 1 to 6 logos")
        if any(not l.get("logo") for l in s.get("logos", [])):
            errs.append(f"{nm}: every tile needs the company's real logo (shorts-profile: logos beside names)")
        for l in s.get("logos", []):
            cue(s, "logo", l.get("at"))
        cue(s, "counter", (s.get("counter") or {}).get("at"))
        cue(s, "kicker", (s.get("kicker") or {}).get("at"))
    if f == "squeeze":
        cue(s, "at", s.get("at"))
        cue(s, "squeeze_at", s.get("squeeze_at"))
    if f == "race":
        if len(s.get("lanes", [])) != 2:
            errs.append(f"{nm}: race takes exactly 2 lanes")
        cue(s, "at", s.get("at"))
    if f == "checklist":
        if not 1 <= len(s.get("items", [])) <= 3:
            errs.append(f"{nm}: checklist takes 1 to 3 items")
        for it in s.get("items", []):
            cue(s, "item", it.get("at"))
            for d in it.get("icons", []):
                if d not in DEVICES:
                    errs.append(f"{nm}: icon {d!r} is not drawn; icons: {', '.join(DEVICES)}")
    if f == "stack":
        if not s.get("credit"):
            errs.append(f"{nm}: a headline stack needs a credit line (where the headlines come from)")
        for c in s.get("cards", []):
            cue(s, "card", c.get("at"))
