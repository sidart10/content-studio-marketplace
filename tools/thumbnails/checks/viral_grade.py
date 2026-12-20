#!/usr/bin/env python3
"""Virality pre-screen for thumbnail drafts: blind ranking against real hits and flops.

Sid, 2026-11-23: "do we have grading criteria based on virality?" We had technical checks and an opinion scorecard,
nothing anchored to what actually got clicked. This grader anchors it:

1. `bank` pulls real thumbnails from reference channels: hits (views at least 2x the channel median) and flops
   (at most 0.6x, never one of the newest uploads, which have not had time). Public data via yt-dlp.
2. `prep` puts each draft in a set of three with one hit and one flop from the SAME channel (so channel style and
   audience cancel out), faceless references when the bank has enough, shuffled to X/Y/Z, plus 20 control sets
   (one hit, two flops, one channel, no draft). The thumbnail-critic agent ranks every set blind and scores
   each image on the rubric in studio-plugin/agents/thumbnail-critic.md.
3. `score` unblinds (merging blind-part*.json when critics split the run). Controls give the critic's hit rate
   against chance (33%) with a binomial p-value: usable only at 60%+ and p < 0.05.
   Each draft gets its rubric total, its place against the hit and the flop, and a grade.
4. `pick` records Sid's choices on the run; `calibrate` reports how often the critic's top drafts are the ones Sid
   picks, and, once thumbnail_studio has Test & Compare results, how often it ranked the winner first.

`metrics BANK` measures six free phone-size signals (brightness, contrast, colourfulness, dark share, clutter,
centre separation) and how well each separates hits from flops. On the 2026-11-23-faceless bank none did (AUC
0.35-0.54 over 211 same-channel pairs; hits leaned slightly darker), so they are recorded as information, never
graded.

A pre-screen only: it never picks for Sid and never blocks a render. Bank images are third-party, local study only
(gitignored under inspo/_viral/, never published or sent to an image model).

Usage (from the checkout root):
  python -m tools.thumbnails.checks.viral_grade bank LogicallyAnswered ModernMBA NewMind TheB1M --name 2026-11-23-faceless --last 60 --per 5
  python -m tools.thumbnails.checks.viral_grade metrics 2026-11-23-faceless --faceless
  python -m tools.thumbnails.checks.viral_grade prep props/_candidates/variety-2026-11-22 --bank 2026-11-23-faceless
  python -m tools.thumbnails.checks.viral_grade score <run>
  python -m tools.thumbnails.checks.viral_grade pick <run> A1-neon-always-on R1-highway-sign --said "..."
  python -m tools.thumbnails.checks.viral_grade calibrate
Paths after prep are relative to the thumbnail studio, or absolute.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse
import datetime as dt
import glob
import json
import os
import random
import statistics

from tools.thumbnails import studio_lib as L

def _paths():
    studio = L.studio_dir()
    return (
        os.path.join(studio, "inspo", "_viral"),
        os.path.join(studio, "research", "viral-grades"),
        os.path.join(studio, "research", "viral-grades", "critic.jsonl"),
    )


def __getattr__(name: str):
    bank_root, runs, critic_log = _paths()
    mapping = {"BANK_ROOT": bank_root, "RUNS": runs, "CRITIC_LOG": critic_log}
    if name in mapping:
        return mapping[name]
    raise AttributeError(name)
TRAITS = ["glance", "question", "stakes", "novelty", "anchor", "pop", "words", "craft"]
CRITIC_VERSION = 2
HIT, FLOP, SKIP_NEWEST = 2.0, 0.6, 5
FULL, PHONE = (1280, 720), (320, 180)


# ---------- measured phone signals (free, local)

METRICS = ["luma", "contrast", "colourful", "dark_share", "clutter", "separation"]


def phone_metrics(path):
    """What a 320x180 phone tile shows, measured. luma: mean brightness 0-255. contrast: RMS luma contrast.
    colourful: Hasler-Suesstrunk colourfulness. dark_share: share of pixels under luma 40. clutter: mean edge
    strength. separation: |centre luma - border luma|, how far the middle stands off its surround."""
    from PIL import Image, ImageFilter, ImageOps
    im = ImageOps.fit(Image.open(path).convert("RGB"), PHONE, Image.LANCZOS)
    px = list(im.get_flattened_data()) if hasattr(im, "get_flattened_data") else list(im.getdata())
    lum = [0.299 * r + 0.587 * g + 0.114 * b for r, g, b in px]
    n = len(lum)
    mean = sum(lum) / n
    rg = [r - g for r, g, _ in px]
    yb = [0.5 * (r + g) - b for r, g, b in px]
    colourful = statistics.pstdev(rg) ** 2 + statistics.pstdev(yb) ** 2
    colourful = colourful ** 0.5 + 0.3 * ((sum(rg) / n) ** 2 + (sum(yb) / n) ** 2) ** 0.5
    e = im.convert("L").filter(ImageFilter.FIND_EDGES)
    edges = list(e.get_flattened_data()) if hasattr(e, "get_flattened_data") else list(e.getdata())
    w, h = PHONE
    centre = [lum[y * w + x] for y in range(h // 4, 3 * h // 4) for x in range(w // 4, 3 * w // 4)]
    border = [lum[y * w + x] for y in range(h) for x in range(w)
              if not (h // 4 <= y < 3 * h // 4 and w // 4 <= x < 3 * w // 4)]
    return {"luma": round(mean, 1), "contrast": round(statistics.pstdev(lum), 1), "colourful": round(colourful, 1),
            "dark_share": round(sum(v < 40 for v in lum) / n, 3), "clutter": round(sum(edges) / n, 1),
            "separation": round(abs(sum(centre) / len(centre) - sum(border) / len(border)), 1)}


def largest_face(path):
    """Largest face height as a share of the frame (Apple Vision), 0.0 for none, None if Vision is missing."""
    try:
        from tools.thumbnails.checks.face_metrics import analyze
    except Exception:
        return None
    try:
        res = analyze(path)
        if res.get("status") == "skipped_platform_unsupported":
            return None
        f = res["faces"]
    except Exception:
        return None
    return max((x["height_share"] for x in f if x["confidence"] >= 0.6), default=0.0)


def auc(pos, neg):
    """Probability a random hit scores higher than a random flop (0.5 = no signal)."""
    if not pos or not neg:
        return None
    wins = sum((p > q) + 0.5 * (p == q) for p in pos for q in neg)
    return wins / (len(pos) * len(neg))


def within_channel_auc(bank, metric):
    """AUC over hit/flop pairs from the same channel only, so channel style cancels out."""
    wins = n = 0
    for h in {b["handle"] for b in bank}:
        hs = [b["metrics"][metric] for b in bank if b["handle"] == h and b["tier"] == "hit"]
        fs = [b["metrics"][metric] for b in bank if b["handle"] == h and b["tier"] == "flop"]
        for p in hs:
            for q in fs:
                wins += (p > q) + 0.5 * (p == q)
                n += 1
    return (wins / n, n) if n else (None, 0)


def tag(bank):
    for b in bank:
        p = os.path.join(L.STUDIO, b["file"])
        if "metrics" not in b:
            b["metrics"] = phone_metrics(p)
        if b.get("face") is None:
            b["face"] = largest_face(p)
    return bank


# ---------- bank

def _flops_and_hits(rows):
    """rows: [(id, views, title)] newest first. Returns (median, hits, flops)."""
    med = statistics.median(v for _, v, _ in rows)
    hits = [r for r in rows if r[1] >= HIT * med]
    flops = [r for r in rows[SKIP_NEWEST:] if r[1] <= FLOP * med]
    return med, sorted(hits, key=lambda r: -r[1]), sorted(flops, key=lambda r: r[1])


def cmd_bank(a):
    from tools.thumbnails.collect_outlier_thumbnails import fetch, uploads
    out = os.path.join(_paths()[0], a.name)
    os.makedirs(out, exist_ok=True)
    bp = os.path.join(out, "bank.json")
    bank = json.load(open(bp)) if os.path.exists(bp) else []
    have = {b["id"] for b in bank}
    for h in a.handles:
        rows = uploads(h, a.last)
        if len(rows) < 12:
            print(f"{h}: only {len(rows)} uploads read, skipped")
            continue
        med, hits, flops = _flops_and_hits(rows)
        took = 0
        for tier, pool in (("hit", hits[: a.per]), ("flop", flops[: a.per])):
            for vid, views, title in pool:
                if vid in have:
                    continue
                p = os.path.join(out, h.lower(), f"{vid}.jpg")
                os.makedirs(os.path.dirname(p), exist_ok=True)
                if not (os.path.exists(p) or fetch(vid, p)):
                    continue
                bank.append({"id": vid, "handle": h, "tier": tier, "views": views, "x_median": round(views / med, 2),
                             "title": title, "file": os.path.relpath(p, L.STUDIO)})
                have.add(vid)
                took += 1
        print(f"{h}: median {int(med)}, {len(hits)} hits, {len(flops)} flops, {took} new")
    json.dump(tag(bank), open(bp, "w"), indent=1)
    n = {t: sum(b["tier"] == t for b in bank) for t in ("hit", "flop")}
    print(f"{bp}: {n['hit']} hits, {n['flop']} flops")


# ---------- prep

def _img(src, dst, size):
    from PIL import Image, ImageOps
    ImageOps.fit(Image.open(src).convert("RGB"), size, Image.LANCZOS).save(dst)


def _sheet(paths, dst):
    from PIL import Image, ImageDraw, ImageFont
    try:
        f = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 40)
    except OSError:
        f = ImageFont.load_default()
    w, h = 640, 360
    sh = Image.new("RGB", (3 * w + 40, h + PHONE[1] + 110), (24, 24, 24))  # feed-like dark grey
    d = ImageDraw.Draw(sh)
    for i, (lab, p) in enumerate(paths):
        from PIL import Image as I
        im = I.open(p)
        x = 10 + i * (w + 10)
        sh.paste(im.resize((w, h)), (x, 10))
        sh.paste(im.resize(PHONE), (x, h + 60))
        d.text((x, h + 14), lab, fill=(240, 240, 240), font=f)
    sh.save(dst, quality=88)


def plan_sets(drafts, bank, controls, rng, faceless=True):
    """drafts: [(id, path)]. Returns [{set, members: [{kind, id, path, ...}]}], members shuffled.

    Every set takes its references from ONE channel, so channel style and audience cancel out and only the
    thumbnail differs: a draft set is one hit and one flop from the same channel; a control is one hit and two
    flops from the same channel. With faceless, references with a face (Apple Vision, 5%+ of frame height) are
    left out when enough faceless ones remain, so a faceless draft does not stand out by having no face."""
    pool = bank
    if faceless:
        fl = [b for b in bank if b.get("face") is not None and b["face"] < 0.05]
        if sum(b["tier"] == "hit" for b in fl) >= 4 and sum(b["tier"] == "flop" for b in fl) >= 6:
            pool = fl
    by = {}
    for b in pool:
        by.setdefault(b["handle"], {"hit": [], "flop": []})[b["tier"]].append(b)
    used = set()

    def pick(need_flops):
        ok = [h for h, t in by.items() if t["hit"] and len(t["flop"]) >= need_flops]
        if not ok:
            raise SystemExit(f"bank too small: no channel with a hit and {need_flops} flops")
        fresh = lambda h: sum(b["id"] not in used for b in by[h]["hit"] + by[h]["flop"])
        top = max(fresh(h) for h in ok)
        h = rng.choice([c for c in ok if fresh(c) == top])

        def take(xs, k):
            xs = sorted(xs, key=lambda b: (b["id"] in used, rng.random()))[:k]
            used.update(b["id"] for b in xs)
            return xs
        return take(by[h]["hit"], 1) + take(by[h]["flop"], need_flops)

    def ref(b):
        return {"kind": b["tier"], "id": b["id"], "path": os.path.join(L.STUDIO, b["file"]),
                "x_median": b["x_median"], "handle": b["handle"], "face": b.get("face")}

    sets = [[{"kind": "draft", "id": did, "path": path}] + [ref(b) for b in pick(1)] for did, path in drafts]
    sets += [[ref(b) for b in pick(2)] for _ in range(controls)]
    rng.shuffle(sets)
    out = []
    for i, m in enumerate(sets, 1):
        rng.shuffle(m)
        out.append({"set": f"s{i:02d}", "members": m})
    return out


def cmd_prep(a):
    src = a.drafts if os.path.isabs(a.drafts) else os.path.join(L.STUDIO, a.drafts)
    files = sorted(glob.glob(os.path.join(src, "*.png"))) if os.path.isdir(src) else [src]
    drafts = [(os.path.splitext(os.path.basename(p))[0], p) for p in files]
    if a.only:
        drafts = [d for d in drafts if d[0] in set(a.only.split(","))]
    bank = json.load(open(os.path.join(_paths()[0], a.bank, "bank.json")))
    seed = a.seed if a.seed is not None else random.SystemRandom().randrange(1 << 30)
    sets = plan_sets(drafts, bank, a.controls, random.Random(seed), faceless=not a.with_faces)
    run = a.run or f"{dt.date.today().isoformat()}-{os.path.basename(src.rstrip('/'))}"
    rd = os.path.join(_paths()[1], run)
    if os.path.exists(os.path.join(rd, "sealed", "key.json")):
        raise SystemExit(f"{rd} already prepared; pass --run NEW")
    os.makedirs(os.path.join(rd, "sealed"), exist_ok=True)
    key = {"version": CRITIC_VERSION, "seed": seed, "source": L.rel(src),
           "bank": a.bank, "sets": {}}
    for s in sets:
        sd = os.path.join(rd, s["set"])
        os.makedirs(sd, exist_ok=True)
        tiles = []
        for lab, m in zip("XYZ", s["members"]):
            _img(m["path"], os.path.join(sd, f"{lab}.png"), FULL)
            _img(m["path"], os.path.join(sd, f"{lab}-phone.png"), PHONE)
            tiles.append((lab, os.path.join(sd, f"{lab}.png")))
        _sheet(tiles, os.path.join(rd, f"{s['set']}.jpg"))
        key["sets"][s["set"]] = {lab: {**{k: v for k, v in m.items() if k != "path"}, "metrics": phone_metrics(m["path"])}
                                 for lab, m in zip("XYZ", s["members"])}
    json.dump(key, open(os.path.join(rd, "sealed", "key.json"), "w"), indent=1)
    json.dump({"sets": [s["set"] for s in sets], "labels": ["X", "Y", "Z"], "critic_version": CRITIC_VERSION},
              open(os.path.join(rd, "sets.json"), "w"), indent=1)
    print(f"{rd}: {len(sets)} sets ({len(drafts)} drafts, {a.controls} controls). Run the thumbnail-critic on it.")


# ---------- score

def _total(scores):
    return sum(int(scores.get(t, 0)) for t in TRAITS)


def grade_run(key, blind):
    """Pure: returns (drafts, controls) summaries from the sealed key and the critic's blind.json."""
    drafts, controls = [], []
    for sid, members in key["sets"].items():
        j = blind["sets"].get(sid)
        if not j:
            continue
        rank = j["rank"]  # e.g. ["Y", "X", "Z"], most clickable first
        kinds = {lab: m["kind"] for lab, m in members.items()}
        if "draft" not in kinds.values():
            controls.append({"set": sid, "hit_first": kinds[rank[0]] == "hit"})
            continue
        dl = next(lab for lab, k in kinds.items() if k == "draft")
        hl = next(lab for lab, k in kinds.items() if k == "hit")
        fl = next(lab for lab, k in kinds.items() if k == "flop")
        sc = j["images"][dl]
        total = _total(sc["scores"])
        place = rank.index(dl) + 1
        beat_hit, beat_flop = place < rank.index(hl) + 1, place < rank.index(fl) + 1
        vetoes = sc.get("vetoes", [])
        if vetoes:
            g = "veto"
        elif beat_hit and total >= 30:
            g = "A"
        elif beat_flop and total >= 26:
            g = "B"
        elif beat_flop or total >= 24:
            g = "C"
        else:
            g = "D"
        drafts.append({"set": sid, "id": members[dl]["id"], "grade": g, "total": total, "place": place,
                       "beat_hit": beat_hit, "beat_flop": beat_flop, "click": sc.get("click"),
                       "hit_total": _total(j["images"][hl]["scores"]), "flop_total": _total(j["images"][fl]["scores"]),
                       "metrics": members[dl].get("metrics"), "scores": sc["scores"], "why": sc.get("why", ""), "fix": sc.get("fix", ""), "vetoes": vetoes})
    order = {"A": 0, "B": 1, "C": 2, "D": 3, "veto": 4}
    drafts.sort(key=lambda d: (order[d["grade"]], -d["total"], d["place"]))
    return drafts, controls


def chance_p(k, n, p=1 / 3):
    """One-sided binomial p-value: the chance of k or more hits first out of n by guessing among three."""
    from math import comb
    return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def cmd_metrics(a):
    bp = os.path.join(_paths()[0], a.bank, "bank.json")
    bank = tag(json.load(open(bp)))
    json.dump(bank, open(bp, "w"), indent=1)
    sub = [b for b in bank if b.get("face") is not None and b["face"] < 0.05] if a.faceless else bank
    print(f"{a.bank}: {len(sub)} thumbnails ({sum(b['tier'] == 'hit' for b in sub)} hits). AUC 0.5 = no signal; "
          "above = hits score higher, below = hits score lower.")
    for m in METRICS:
        w, n = within_channel_auc(sub, m)
        print(f"  {m:11s} across channels {auc([b['metrics'][m] for b in sub if b['tier'] == 'hit'], [b['metrics'][m] for b in sub if b['tier'] == 'flop']):.2f}"
              f"   within a channel {w:.2f} over {n} pairs")


def cmd_score(a):
    rd = a.run if os.path.isabs(a.run) else os.path.join(_paths()[1], a.run)
    bj = os.path.join(rd, "blind.json")
    parts = sorted(glob.glob(os.path.join(rd, "blind-part*.json")))
    if not os.path.exists(bj) and parts:  # critics split a long run; merge their parts
        blind = {"critic_version": None, "blind_leak": False, "sets": {}}
        for q in parts:
            d = json.load(open(q))
            blind["critic_version"] = d.get("critic_version")
            blind["blind_leak"] = blind["blind_leak"] or d.get("blind_leak", False)
            blind["sets"].update(d["sets"])
        json.dump(blind, open(bj, "w"), indent=1)
    blind = json.load(open(bj))
    key = json.load(open(os.path.join(rd, "sealed", "key.json")))
    drafts, controls = grade_run(key, blind)
    k = sum(c["hit_first"] for c in controls)
    acc = k / len(controls) if controls else None
    p = chance_p(k, len(controls)) if controls else None
    if acc is None:
        trust = "no controls"
    elif acc >= 0.6 and p < 0.05:
        trust = f"usable (p={p:.3f} against chance)"
    else:
        trust = f"advisory only (needs 60%+ and better than chance; p={p:.2f})"
    res = {"run": os.path.basename(rd), "critic_version": key.get("version"), "control_hit_rate": acc,
           "controls": len(controls), "trust": trust, "blind_leak": blind.get("blind_leak", False), "drafts": drafts}
    json.dump(res, open(os.path.join(rd, "grades.json"), "w"), indent=1)
    lines = [f"# Virality grades, {res['run']}", "",
             f"Critic v{res['critic_version']}, references from one channel per set. Controls: hit ranked first in "
             f"{sum(c['hit_first'] for c in controls)} of {len(controls)} (chance 33%): {trust}."
             + (" The critic said it could tell drafts from references (blind_leak)." if res["blind_leak"] else ""), "",
             "| Grade | Draft | Score /40 | Place of 3 | Beat hit | Beat flop | Click % | Why | Fix |",
             "|---|---|---|---|---|---|---|---|---|"]
    for d in drafts:
        lines.append(f"| {d['grade']} | {d['id']} | {d['total']} | {d['place']} | {'yes' if d['beat_hit'] else 'no'} | "
                     f"{'yes' if d['beat_flop'] else 'no'} | {d['click'] if d['click'] is not None else '-'} | "
                     f"{d['why']} | {d['fix'] or ('veto: ' + ', '.join(d['vetoes']) if d['vetoes'] else '')} |")
    lines += ["", "A: beat the real hit and scored 30+. B: beat the flop and 26+. C: beat the flop or 24+. D: neither. "
              "A pre-screen; Sid picks."]
    open(os.path.join(rd, "grades.md"), "w").write("\n".join(lines) + "\n")
    critic_log = _paths()[2]
    os.makedirs(os.path.dirname(critic_log), exist_ok=True)
    with open(critic_log, "a") as fh:
        fh.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), "event": "run", "run": res["run"],
                             "critic_version": res["critic_version"], "control_hit_rate": acc,
                             "controls": len(controls), "blind_leak": res["blind_leak"],
                             "drafts": [{k: d[k] for k in ("id", "grade", "total", "place")} for d in drafts]}) + "\n")
    print("\n".join(lines))


# ---------- pick / calibrate

def cmd_pick(a):
    rd = a.run if os.path.isabs(a.run) else os.path.join(_paths()[1], a.run)
    g = json.load(open(os.path.join(rd, "grades.json")))
    known = {d["id"] for d in g["drafts"]}
    bad = [i for i in a.ids if i not in known]
    if bad:
        raise SystemExit(f"not in this run: {bad}")
    critic_log = _paths()[2]
    with open(critic_log, "a") as fh:
        fh.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), "event": "sid_pick",
                             "run": g["run"], "ids": a.ids, "sid_said": a.said}) + "\n")
    print(f"recorded Sid's picks on {g['run']}: {a.ids}")


def calibration(lines):
    runs = {l["run"]: l for l in lines if l["event"] == "run"}
    picks = [l for l in lines if l["event"] == "sid_pick"]
    ctrl = [l for l in runs.values() if l.get("controls")]
    hit_rate = (sum(l["control_hit_rate"] * l["controls"] for l in ctrl) / sum(l["controls"] for l in ctrl)) if ctrl else None
    agree = n = 0
    for p in picks:
        r = runs.get(p["run"])
        if not r:
            continue
        ranked = [d["id"] for d in r["drafts"]]
        top = set(ranked[: max(1, len(ranked) // 3)])
        for i in p["ids"]:
            n += 1
            agree += i in top
    return {"runs": len(runs), "control_hit_rate": hit_rate, "sid_picks": n,
            "sid_picks_in_critic_top_third": (agree / n) if n else None}


def cmd_calibrate(_):
    critic_log = _paths()[2]
    lines = [json.loads(x) for x in open(critic_log)] if os.path.exists(critic_log) else []
    c = calibration(lines)
    c["test_and_compare_results"] = len(L.events(kind="ab-result"))
    print(json.dumps(c, indent=1))
    if c["sid_picks"] >= 20 and (c["sid_picks_in_critic_top_third"] or 0) < 0.5:
        print("Under 50% of Sid's picks land in the critic's top third after 20 picks: treat grades as advisory only.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bank")
    b.add_argument("handles", nargs="+")
    b.add_argument("--name", default=dt.date.today().isoformat())
    b.add_argument("--last", type=int, default=40)
    b.add_argument("--per", type=int, default=3, help="hits and flops kept per channel")
    p = sub.add_parser("prep")
    p.add_argument("drafts", help="a folder of draft PNGs or one PNG")
    p.add_argument("--bank", required=True)
    p.add_argument("--controls", type=int, default=20)
    p.add_argument("--with-faces", action="store_true", help="allow references with faces even if faceless ones suffice")
    p.add_argument("--only", help="comma-separated draft ids")
    p.add_argument("--run")
    p.add_argument("--seed", type=int)
    s = sub.add_parser("score")
    s.add_argument("run")
    k = sub.add_parser("pick")
    k.add_argument("run")
    k.add_argument("ids", nargs="+")
    k.add_argument("--said", required=True, help="Sid's exact words")
    sub.add_parser("calibrate")
    m = sub.add_parser("metrics", help="how well each measured phone signal separates hits from flops in a bank")
    m.add_argument("bank")
    m.add_argument("--faceless", action="store_true")
    a = ap.parse_args()
    {"bank": cmd_bank, "metrics": cmd_metrics, "prep": cmd_prep, "score": cmd_score, "pick": cmd_pick, "calibrate": cmd_calibrate}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
