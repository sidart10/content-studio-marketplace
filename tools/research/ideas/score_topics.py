#!/usr/bin/env python3
"""Rank Short topic candidates into a 3-5 card shortlist. Deterministic, stdlib only.

The weights are a FIRST GUESS taken from shorts-pattern-analysis.md sections 6, 9 and 10.
They are not fitted to outcomes. Revise them in WEIGHTS below once Sid's own Shorts have
performance data, and record the change in references/scoring.md.

Usage:
  python3 score_topics.py --candidates <candidates.json> --out-json <shortlist.json> --out-md <shortlist.md> [--top 5]
  python3 score_topics.py --shortlist <shortlist.json> --card T2 --card-out <VID>/angle-brief.md
  python3 score_topics.py --self-test

Input schema: assets/candidates.template.json. Scoring: references/scoring.md.
"""
import argparse, json, sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root

HERE = Path(__file__).resolve().parent
FIXTURE = (plugin_root() / "skills/research-short-topics") / "assets/fixtures/candidates.sample.json"

# FIRST GUESS. Max 100 before penalties.
WEIGHTS = {
    "proof": {"tried": 30, "within_hour": 22, "needs_setup": 8, "none": 0},
    "result_3s": {"shown": 20, "told": 10, "none": 0},
    "stakes": {"save_fact": 15, "viewer_cost": 10, "none": 0},  # save_fact: free / open-source / price
    "footage": {"demo_possible": 10, "story_only": 5},
    "taste": {"tool-reveal": 15, "build-log": 15, "tutorial": 12, "concept-explainer": 9,
              "opinion": 7, "story": 7, "news-only": 4, "other": 5},
    "freshness": {"24h": 10, "72h": 7, "7d": 4, "older": 2, "unknown": 3},
}
PENALTY = {"sid_covered_2": -10, "creator_saturated": -5}
SAVE_FACTS = {"free", "open-source", "price"}
VIEWER_COSTS = {"time", "money", "risk"}
PROOF_STATES = set(WEIGHTS["proof"])
RESULT_STATES = set(WEIGHTS["result_3s"])
SOURCE_TYPES = {"launch", "creator-watch", "saved-reel", "own-work"}
SOURCE_KINDS = {"official", "docs", "demo-video", "creator", "saved-reel", "community", "press", "own-work"}


def validate(c):
    errs = []
    for f in ("id", "topic", "why_now", "source_type", "one_idea", "result", "hook_idea", "sources", "proof"):
        if not c.get(f):
            errs.append(f"missing {f}")
    if c.get("source_type") and c["source_type"] not in SOURCE_TYPES:
        errs.append(f"source_type must be one of {sorted(SOURCE_TYPES)}")
    for s in c.get("sources") or []:
        if s.get("kind") not in SOURCE_KINDS:
            errs.append(f"source kind {s.get('kind')!r} not in {sorted(SOURCE_KINDS)}")
        ref = s.get("url") or ""
        if s.get("kind") == "own-work":
            if not ref:
                errs.append("own-work source needs url (repo path or commit)")
        elif not ref.startswith(("http://", "https://")):
            errs.append(f"source needs an http(s) url: {ref!r}")
    p = c.get("proof") or {}
    if p and p.get("status") not in PROOF_STATES:
        errs.append(f"proof.status must be one of {sorted(PROOF_STATES)}")
    if p.get("status") == "tried" and not p.get("evidence"):
        errs.append("proof.status tried needs proof.evidence (where Sid said or showed it)")
    if c.get("result_in_3s", "none") not in RESULT_STATES:
        errs.append(f"result_in_3s must be one of {sorted(RESULT_STATES)}")
    return errs


def freshness_bucket(age):
    if age is None:
        return "unknown"
    return "24h" if age <= 24 else "72h" if age <= 72 else "7d" if age <= 168 else "older"


def score(c):
    w = WEIGHTS
    proof = (c.get("proof") or {}).get("status", "none")
    kinds = set((c.get("stakes") or {}).get("kinds") or [])
    stakes_key = "save_fact" if kinds & SAVE_FACTS else "viewer_cost" if kinds & VIEWER_COSTS else "none"
    demo_possible = bool(c.get("official_footage")) or proof in ("tried", "within_hour")
    taste = c.get("taste_fit") if c.get("taste_fit") in w["taste"] else "other"
    age = c.get("age_hours")
    fresh = freshness_bucket(age)
    parts = {
        "proof": w["proof"][proof],
        "result_3s": w["result_3s"][c.get("result_in_3s", "none")],
        "stakes": w["stakes"][stakes_key],
        "footage": w["footage"]["demo_possible" if demo_possible else "story_only"],
        "taste": w["taste"][taste],
        "freshness": w["freshness"][fresh],
    }
    flags, excluded = [], None
    sid_cov = int(c.get("sid_covered_this_week") or 0)
    if sid_cov >= 3:
        excluded = f"Sid already covered this topic {sid_cov} times this week (rule 15)"
    elif sid_cov == 2:
        parts["repeat_penalty"] = PENALTY["sid_covered_2"]
        flags.append("a third Short on this topic this week would break rule 15")
    if int(c.get("creators_covered_this_week") or 0) >= 3:
        parts["saturation_penalty"] = PENALTY["creator_saturated"]
        flags.append("3+ watched creators already posted this topic this week")
    if c.get("sponsored"):
        excluded = excluded or "sponsored or course promo (0 of 14 reached 2x)"
    kinds_src = {s.get("kind") for s in c.get("sources") or []}
    if c.get("source_type") == "launch" and not kinds_src & {"official", "docs", "demo-video"}:
        flags.append("no official source yet: verify who shipped what before scripting")
    if proof not in ("tried",):
        flags.append("untested claims must be credited in the spoken line ('X says')")
    if proof in ("within_hour", "needs_setup"):
        flags.append("ask Sid: will he try it before scripting?")
    lane = c.get("lane") or ("demo" if demo_possible else "story")
    if c.get("format"):
        fmt = c["format"]
    elif c.get("source_type") == "launch" and age is not None and age <= 72:
        fmt = "launch"
    elif taste == "opinion":
        fmt = "opinion"
    elif lane == "story":
        fmt = "story"
    else:
        fmt = "demo"
    fast_track = c.get("source_type") == "launch" and age is not None and age <= 24
    return {
        "id": c["id"], "topic": c["topic"], "why_now": c["why_now"], "source_type": c["source_type"],
        "score": 0 if excluded else sum(parts.values()), "breakdown": parts, "excluded": excluded,
        "lane": lane, "format": fmt, "launch_fast_track": fast_track,
        "official_footage": bool(c.get("official_footage")),
        "hook_idea": c["hook_idea"], "sources": c.get("sources") or [],
        "proof": c.get("proof") or {}, "stakes": c.get("stakes") or {},
        "angle_card": {"one_idea": c["one_idea"], "result": c["result"],
                       "proof": (c.get("proof") or {}).get("evidence") or (c.get("proof") or {}).get("needed") or "",
                       "stakes": (c.get("stakes") or {}).get("line", "")},
        "sid_has_tried": proof == "tried", "flags": flags,
    }


def rank(data, top):
    cards, invalid = [], []
    for c in data.get("candidates") or []:
        errs = validate(c)
        if errs:
            invalid.append({"id": c.get("id"), "errors": errs})
            continue
        cards.append(score(c))
    eligible = sorted([x for x in cards if not x["excluded"]], key=lambda x: (-x["score"], x["id"]))
    excluded = sorted([x for x in cards if x["excluded"]], key=lambda x: x["id"])
    shortlist = eligible[:top]
    for i, card in enumerate(shortlist, 1):
        card["rank"] = i
    warnings = []
    if len(shortlist) < 3:
        warnings.append(f"only {len(shortlist)} eligible candidates; the shortlist wants 3 to 5")
    return {"schema_version": 1, "run_date": data.get("run_date", ""), "weights": "first guess, see references/scoring.md",
            "shortlist": shortlist, "below_cut": [x["id"] for x in eligible[top:]],
            "excluded": [{"id": x["id"], "reason": x["excluded"]} for x in excluded],
            "invalid": invalid, "warnings": warnings}


def card_md(c, heading="##"):
    src = "\n".join(f"- {s.get('kind')}: {s.get('url')}" + (f" ({s['note']})" if s.get("note") else "")
                    for s in c["sources"])
    p = c["proof"]
    b = ", ".join(f"{k} {v:+d}" if v < 0 else f"{k} {v}" for k, v in c["breakdown"].items())
    flags = "\n".join(f"- {f}" for f in c["flags"]) or "- none"
    return (f"{heading} {c.get('rank', '-')}. {c['topic']} (score {c['score']})\n\n"
            f"- **Why now:** {c['why_now']}\n"
            f"- **One idea:** {c['angle_card']['one_idea']}\n"
            f"- **Result-first hook idea:** {c['hook_idea']}\n"
            f"- **Result to show in 3 s:** {c['angle_card']['result']}\n"
            f"- **Proof:** {p.get('status')}. Has: {p.get('evidence') or 'nothing yet'}. Needs: {p.get('needed') or 'nothing'}\n"
            f"- **Stakes:** {c['stakes'].get('line') or 'none stated'} ({', '.join(c['stakes'].get('kinds') or []) or 'none'})\n"
            f"- **Lane and format:** {c['lane']} / {c['format']}" + (" (launch fast track)" if c["launch_fast_track"] else "") + "\n"
            f"- **Official footage:** {'yes' if c['official_footage'] else 'no'}\n"
            f"- **Score breakdown:** {b}\n\n"
            f"Sources:\n{src}\n\nChecks:\n{flags}\n")


def shortlist_md(r):
    out = [f"# Short topics shortlist {r['run_date']}\n",
           "Ranked by score_topics.py (weights are a first guess). Pick one; nothing is committed until Sid picks.\n"]
    out += [card_md(c) for c in r["shortlist"]]
    if r["below_cut"]:
        out.append(f"Below the cut: {', '.join(r['below_cut'])}\n")
    for e in r["excluded"]:
        out.append(f"Excluded {e['id']}: {e['reason']}\n")
    for i in r["invalid"]:
        out.append(f"Invalid {i['id']}: {'; '.join(i['errors'])}\n")
    for w in r["warnings"]:
        out.append(f"Warning: {w}\n")
    return "\n".join(out)


def angle_brief(c):
    return ("---\ntype: angle-brief\nsource: research-short-topics\n"
            f"card_id: {c['id']}\nlane: {c['lane']}\nformat: {c['format']}\nsid_has_tried: {str(c['sid_has_tried']).lower()}\n---\n\n"
            f"# Angle card: {c['topic']}\n\n"
            f"- one_idea: {c['angle_card']['one_idea']}\n- result: {c['angle_card']['result']}\n"
            f"- proof: {c['angle_card']['proof']}\n- stakes: {c['angle_card']['stakes']}\n\n"
            + card_md(c, heading="##"))


def self_test():
    data = json.loads(FIXTURE.read_text())
    r = rank(data, 5)
    order = [c["id"] for c in r["shortlist"]]
    checks = {
        "order": order == data["_expected"]["order"],
        "excluded": [e["id"] for e in r["excluded"]] == data["_expected"]["excluded"],
        "invalid": [i["id"] for i in r["invalid"]] == data["_expected"]["invalid"],
        "below_cut": r["below_cut"] == data["_expected"]["below_cut"],
        "deterministic": rank(json.loads(FIXTURE.read_text()), 5) == r,
        "fast_track": [c["id"] for c in r["shortlist"] if c["launch_fast_track"]] == data["_expected"]["fast_track"],
        "markdown": "Score breakdown" in shortlist_md(r) and "one_idea:" in angle_brief(r["shortlist"][0]),
        "max_100": all(sum(v for v in c["breakdown"].values() if v > 0) <= 100 for c in r["shortlist"]),
    }
    ok = all(checks.values())
    print(json.dumps({"passed": ok, "checks": checks, "order": order}, indent=1))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", type=Path)
    ap.add_argument("--out-json", type=Path)
    ap.add_argument("--out-md", type=Path)
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--shortlist", type=Path, help="ranked JSON from a previous run (for --card)")
    ap.add_argument("--card", help="card id to write as angle-brief.md")
    ap.add_argument("--card-out", type=Path)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if a.card:
        if not (a.shortlist and a.card_out):
            ap.error("--card needs --shortlist and --card-out")
        r = json.loads(a.shortlist.read_text())
        match = [c for c in r["shortlist"] if c["id"] == a.card]
        if not match:
            ap.error(f"card {a.card} not in shortlist")
        a.card_out.write_text(angle_brief(match[0]))
        print(a.card_out)
        return 0
    if not a.candidates:
        ap.error("--candidates is required")
    if not 3 <= a.top <= 5:
        ap.error("--top must be 3 to 5")
    r = rank(json.loads(a.candidates.read_text()), a.top)
    js, md = json.dumps(r, indent=1), shortlist_md(r)
    if a.out_json:
        a.out_json.parent.mkdir(parents=True, exist_ok=True)
        a.out_json.write_text(js + "\n")
    if a.out_md:
        a.out_md.parent.mkdir(parents=True, exist_ok=True)
        a.out_md.write_text(md)
    if not (a.out_json or a.out_md):
        print(md)
    return 1 if r["invalid"] else 0


if __name__ == "__main__":
    sys.exit(main())
