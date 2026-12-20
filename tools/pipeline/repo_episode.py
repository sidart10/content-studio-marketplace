#!/usr/bin/env python3
"""Bookkeeping for the overnight repo-episode routine (series trending-repos, "Open Source
You Should Know"). Deterministic only: which stage each picked repo is at, what runs next, where it stops and why.
The creative work (research reading, script, graphics, cut, reviews) is done by the agent following
studio-plugin/routines/repo-overnight.md; this tool never spends, posts, approves or calls a paid provider.

    E="python3 -m tools.pipeline.repo_episode"
    $E plan [--now ISO] [--ideas-file F] [--dry-run]    # today's picks -> episode files; tonight's run per episode
    $E status [--json]                                  # every episode and its stages
    $E next-stage <EP>                                  # run | resume | wait | failed | done, with the how
    $E mark <EP> <stage> started|done|failed|skipped|retry [--error T] [--artifact P]... [--cost provider=units]...
                                                        [--vid VID-...]   (project stage: the project it made)
    $E estimate <EP> [--elevenlabs N] [--heygen N] [--images N]          # from dry runs, for the spend card
    $E retry-failed [--max-attempts 2]                  # start of a run: a failed stage gets one more try per night
    $E card <EP>                                        # the Studio card this episode needs now (no network)
    $E notify <EP>                                      # send that card through tools.planning.calendar.studio_push
    $E buffer [--now ISO] [--json]                      # finished cuts ahead of the 09:00 and 18:00 PT slots

<EP> is the idea id (repo-shortlist-<github id>), the VID or owner/name.

Rules it holds (hub: `<content-area>/series/trending-repos.md`, "Approvals"; root AGENTS.md):
- Two modes, read live each call: `pre` (the series gate closed, or no standing publish OK in the approval ledger) and
  `post` (series_autonomy gate open and its standing OK live).
- Free stages run whenever their inputs are done. A billed stage (narration: ElevenLabs; avatar: HeyGen; cover:
  images) runs only when a live approval ledger entry covers that provider for the video (a per-episode OK from Sid
  before graduation; the series standing OK after) and the video is under the series cap (HeyGen 15 credits, images
  $5, from spend.jsonl). Otherwise the episode waits with one spend card in exact numbers. Video and music generation
  are never stages. This tool reads the ledger; it never writes an approval (spend_gate refuses fired runs anyway).
- Before graduation the script lock is Sid's (hook pick and lock); after it the routine takes the recommended hook.
- A failed stage stops its episode only; other episodes carry on. `retry-failed` gives it one more try on a later
  run (MAX_ATTEMPTS in all), then it waits for Sid.
- A stage marked done is never redone: a rerun resumes at the first stage not done (a `running` stage is resumed).
- Hand-off: before graduation, Studio's Make tab and a cut_ready card; after it, `post_queue add --series
  trending-repos --video VID`, which enforces the gate, the reviewer PASS and the 3-hour hold. Never posts.

Episode files: .state/repo-overnight/episodes/<key>.json (REPO_OVERNIGHT_DIR moves the folder; CONTENT_GATE_DIR
moves the approval, spend and series ledgers; POST_QUEUE_LOG the post queue). Mac-local working state: the project's
manifest and files stay the record.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.shared import spend_gate
from tools.shared.io import atomic_write_json
from tools.shared.workspace_layout import resolve_layout
from tools.workspace.decisions import series_autonomy as sa


def _root() -> Path:
    if "ROOT" in globals() and globals()["ROOT"] is not None:
        return Path(globals()["ROOT"])
    layout = resolve_layout()
    return layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root


def _projects() -> Path:
    if "PROJECTS" in globals() and globals()["PROJECTS"] is not None:
        return Path(globals()["PROJECTS"])
    return resolve_layout().projects_dir


def __getattr__(name: str):
    if name == "ROOT":
        return _root()
    if name == "PROJECTS":
        return _projects()
    raise AttributeError(name)
PT = ZoneInfo("America/Los_Angeles")
SERIES = "trending-repos"
MAX_ATTEMPTS = 2
BUFFER_TARGET = 2
SLOTS = (_dt.time(9, 0), _dt.time(18, 0))                 # posting slots, PT (hub, "The day")
CAPS = {"heygen": 15.0, "images": 5.0}                     # per video, the series standing OK's caps
NEVER = ("video", "music")                              # no video or music generation in this series
DECISION = {"elevenlabs": "narration", "heygen": "twin_render", "images": None}
# Expected spend when no dry run is recorded: the Yogurt pilot measured 9 HeyGen credits over five rounds of
# re-syncs and about $0.64 of images (cover); a first pass is the hook and close clips plus one re-sync each.
DEFAULT_EXPECT = {"heygen": 4.0, "images": 1.0, "elevenlabs_per_char": 3, "elevenlabs_fallback": 6000}
STATUSES = ("pending", "running", "done", "failed", "skipped")

W = "tools/workspace/with-secrets.sh"
STAGES: List[Dict[str, Any]] = [
    {"id": "project", "needs": [], "skill": "new-video-project",
     "how": "Recall first (python3 -m tools.workspace.recall search \"{repo}\" --json); reuse a matching project only if it "
            "is this repo's episode. Else new-video-project: {vid}, format youtube-short, visual_style editorial, "
            "series {{id: trending-repos, repo: {repo}, repo_url: https://github.com/{repo}}}. Link the idea: "
            "python3 -m tools.research.ideas.idea_bank promote {idea} --video {vid}. Then mark ... project done --vid {vid}."},
    {"id": "research", "needs": ["project"], "skill": "research-video-angle (repo research step, #68)",
     "how": "python3 -m tools.research.repos.repo_research run --repo {repo} --project {vid} (never --overwrite an "
            "existing brief; a brief already there means this stage already ran). Read the brief; write the mechanism "
            "and supported wording as the researcher. Could not run = state nothing unconfirmed."},
    {"id": "script", "needs": ["research"], "skill": "write-short-script (repo-episode mode, #69)",
     "how": "Copy studio-plugin/skills/write-short-script/assets/repo-episode.template.json to {vid}/short-script.json, "
            "draft from the brief with three hooks (recommended first) and a sayable keyword; python3 -m "
            "tools.writing.scripts.validate_short_script --packet {vid}/short-script.json --script {vid}/script.md "
            "--mode repo-episode must PASS; free read-along (python3 -m tools.presenter.voice.read_along {vid}/script.md); "
            "an independent editorial-reviewer pass. Never lock here."},
    {"id": "dm_offer", "needs": ["script"], "skill": "set-up-dm-offer (trending-repos template, #71)",
     "how": "Write {vid}/publish/social/dm-offer.md from the trending-repos template (repo {repo}, link "
            "https://github.com/{repo}, the script's keyword); python3 -m tools.posting.shared.dm_offer check "
            "{vid}/publish/social/dm-offer.md --existing-offers <current inventory JSON> must list no problems. Never "
            "push, approve or attach: the offer needs Sid's own OK (no standing OK covers DMs)."},
    {"id": "lock", "needs": ["script"], "skill": "write-short-script (lock)", "gate": "lock",
     "how_pre": "Sid picks the hook and locks the script in his own session; this stage completes when the manifest "
                "says script.locked: true.",
     "how_post": "Take the recommended hook (H1), record it with hook_bank as taken under the series standing OK, and "
                 "lock the script (script.locked: true with the wording hash)."},
    {"id": "captions", "needs": ["lock"], "skill": "social-derivatives + post-formats x-post.md \"Repo episodes\" (#74)",
     "how": "Instagram, YouTube and LinkedIn captions in publish/social/ (LinkedIn: link in the first comment, publish/social/linkedin-first-comment.txt; Sid 2026-11-26), X post publish/x/post.txt (short, lowercase, the keyword) "
            "and publish/x/link-reply.txt (the plain https://github.com/{repo}); social-humanize every draft. Nothing "
            "is queued here."},
    {"id": "narration", "needs": ["lock"], "skill": "narrate-and-integrate", "provider": "elevenlabs",
     "how": "{W} python3 -m tools.presenter.voice.presenter_voice --stitch --best-of 3 --check --video {vid} (ElevenLabs PVC, "
            "the series preset); python3 -m tools.presenter.voice.voice_qa <dir> must PASS on every chunk. Re-roll a "
            "failing chunk with --only N in the read's own folder on new seeds; never time-stretch, never dereverb a "
            "failing take; check the noise floor between words. No seed passes: mark failed. Then "
            "narration_timing -> timing.json."},
    {"id": "avatar", "needs": ["narration"], "skill": "make-avatar-video", "provider": "heygen",
     "how": "python3 -m tools.presenter.avatar.render_avatar_lines --audio-dir <hook and close slices> --out-dir "
            "{vid}/assets/presenter/twin-hook-close --dry-run, record the credits (estimate), then the same through {W} "
            "without --dry-run. Hook and close only; check lip-sync within a frame."},
    {"id": "graphics", "needs": ["narration"], "skill": "repo_kit (#70) + make-motion-graphics",
     "how": "Fill {vid}/assets/motion/kit.episode.json from the brief and timing.json; python3 -m "
            "tools.editing.editorial.repo_kit build|check|render|scenes <kit.episode.json>. Hook and one or two custom "
            "mechanism graphics through make-motion-graphics at full quality (styleframes, animator, motion-critic, up "
            "to two re-animates). Real material first. No paid image, video or music generation."},
    {"id": "cut", "needs": ["graphics", "avatar"], "skill": "compose-editorial-short",
     "how": "build_composition, render_picture, then mix_composition (a cleared sound-library bed about 16 dB under the "
            "voice, shorts-profile), then python3 -m tools.editing.editorial.verify_short_render <cut> --packet "
            "{vid}/short-script.json --probe <sheet.png>. The twin is in the hook and the close."},
    {"id": "checks", "needs": ["cut"], "skill": "cut-reviewer agent",
     "how": "verify_short_render PASS, then an independent cut-reviewer (not the maker) writes "
            "{vid}/edit/verification/cut-review-vNN.md with no open blockers (up to two fix passes)."},
    {"id": "cover", "needs": ["lock"], "skill": "design-video-thumbnail (route from repo_kit cover)", "provider": "images",
     "how": "python3 -m tools.editing.editorial.repo_kit cover <kit.episode.json> prints the route; follow "
            "design-video-thumbnail with likeness-ledger yes images only. spend_gate records the image cost."},
    {"id": "handoff", "needs": ["checks", "cover", "captions", "dm_offer"], "skill": "video-editor / post_queue",
     "how_pre": "python3 -m tools.editing.editorial.beat_review_data snapshot {vid} vNN --how \"overnight repo episode\"; "
                "python3 -m tools.review.cuts.beat_review artifact-build {vid} vNN --title \"<name>\" --order <n>; "
                "{W} python3 -m tools.planning.calendar.studio_make sync. Then notify (cut_ready card).",
     "how_post": "Promote the master (tools.posting.promote_master), an independent reviewer's verdict on it "
                 "(python3 -m tools.workspace.decisions.series_autonomy review {vid} --verdict PASS|FAIL --reviewer <agent> "
                 "--maker <agent> --master exports/master/<file> --project {vid}), then per platform "
                 "python3 -m tools.posting.post_queue add --spec '<spec>' --series trending-repos --video {vid} and the X "
                 "link reply with --reply-to <the X post's queue id>. A refusal goes to Sid; never retry around it."},
]
BY_ID = {s["id"]: s for s in STAGES}


class Refused(ValueError):
    """Nothing changed; the message says why."""


# ---------- files ----------

def state_dir() -> Path:
    return Path(os.environ.get("REPO_OVERNIGHT_DIR") or resolve_layout().state_dir / "repo-overnight") / "episodes"


def _now(now: Optional[_dt.datetime] = None) -> _dt.datetime:
    return (now or _dt.datetime.now(_dt.timezone.utc)).astimezone(PT)


def _iso(t: _dt.datetime) -> str:
    return t.astimezone(PT).isoformat(timespec="seconds")


def episodes() -> List[Dict[str, Any]]:
    folder = state_dir()
    eps = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))] if folder.is_dir() else []
    return sorted(eps, key=lambda e: (e.get("day") or "", e.get("created") or "", e["key"]))


def load(ref: str) -> Dict[str, Any]:
    low = ref.lower()
    for ep in episodes():
        if low in (ep["key"].lower(), (ep.get("vid") or "").lower(), (ep.get("repo") or "").lower()):
            return ep
    raise Refused(f"no episode {ref!r}; `status` lists them")


def save(ep: Dict[str, Any]) -> None:
    state_dir().mkdir(parents=True, exist_ok=True)
    atomic_write_json(state_dir() / f"{ep['key']}.json", ep, ensure_ascii=False)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "repo"


def new_episode(idea: Dict[str, Any], day: str, now: _dt.datetime) -> Dict[str, Any]:
    repo = (idea.get("title") or "").strip()
    ref = idea.get("source_ref") or ""
    m = re.search(r"github\.com/([^/\s]+/[^/\s#?]+)", ref)
    if m:
        repo = m.group(1)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", repo):
        raise Refused(f"idea {idea.get('idea')} names no owner/name repo")
    vid = f"VID-{day[:7]}-repo-{slug(repo.split('/', 1)[1])}"
    return {"key": idea["idea"], "idea": idea["idea"], "repo": repo, "vid": vid, "vid_confirmed": False, "day": day,
            "series": SERIES, "created": _iso(now), "estimates": {}, "pinged": [],
            "stages": {s["id"]: {"status": "pending", "attempts": 0, "started": None, "finished": None, "cost": {},
                                 "artifacts": [], "error": None} for s in STAGES}}


# ---------- live facts: graduation, script lock, spend ----------

def mode(vid: Optional[str], now: Optional[_dt.datetime] = None) -> str:
    st = sa.state(SERIES)
    return "post" if st["open"] and sa.standing_ok(SERIES, vid, now=now) else "pre"


def script_locked(vid: str) -> bool:
    path = _projects() / vid / "content-manifest.yaml"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    block = re.search(r"^script:\s*\n((?:[ \t]+.*\n?)*)", text, re.M)
    return bool(block and re.search(r"^[ \t]+locked:\s*true\b", block.group(1), re.M))


def spent(vid: str, provider: str) -> float:
    return sum(float(r.get("units") or 0) for r in spend_gate.spend_rows()
               if r.get("video") == vid and r.get("provider") == spend_gate.bucket(provider) and r.get("kind") != "estimate")


def cover(vid: str, provider: str, now: Optional[_dt.datetime] = None) -> Optional[Dict[str, Any]]:
    """The live approval entry that covers this provider for this video, read-only (never writes an ask)."""
    for entry in spend_gate.approvals():
        if spend_gate.expired(entry, now):
            continue
        if spend_gate._covers(entry, provider, vid, None, DECISION.get(provider)) is None:   # noqa: SLF001 - same rule as authorize
            return entry
    return None


def spend_block(vid: str, provider: str, now: Optional[_dt.datetime] = None) -> Optional[str]:
    """None when the billed stage may run; else why it waits."""
    if spend_gate.bucket(provider) in NEVER:
        return f"{provider} is never used in this series"
    cap = CAPS.get(provider)
    if cap is not None and spent(vid, provider) >= cap - 1e-9:
        return f"{provider} cap reached for {vid}: {spent(vid, provider):g} of {cap:g}"
    if not cover(vid, provider, now):
        return f"no live approval covers {provider} for {vid}"
    return None


# ---------- the next stage ----------

def _fmt(text: str, ep: Dict[str, Any]) -> str:
    return text.format(repo=ep["repo"], vid=ep["vid"], idea=ep["idea"], W=W)


def how(stage: Dict[str, Any], ep: Dict[str, Any], m: str) -> str:
    return _fmt(stage.get(f"how_{m}") or stage["how"], ep)


def next_stage(ep: Dict[str, Any], now: Optional[_dt.datetime] = None, *, live: bool = True) -> Dict[str, Any]:
    """What this episode does next. Pure apart from reading the ledgers and the manifest."""
    m = mode(ep["vid"], now)
    stages = ep["stages"]
    for s in STAGES:
        st = stages[s["id"]]
        if st["status"] == "failed":
            return {"action": "failed", "stage": s["id"], "mode": m, "error": st["error"], "attempts": st["attempts"],
                    "why": f"{s['id']} failed: {st['error']}; this episode stops, the others go on"}
    waits: List[Dict[str, Any]] = []
    for s in STAGES:
        st = stages[s["id"]]
        if st["status"] in ("done", "skipped"):
            continue
        if st["status"] == "running":
            return {"action": "resume", "stage": s["id"], "mode": m, "skill": s["skill"], "how": how(s, ep, m),
                    "why": f"{s['id']} started {st['started']} and never finished; redo it from its own artifacts"}
        if any(stages[d]["status"] not in ("done", "skipped") for d in s["needs"]):
            continue
        if s.get("gate") == "lock" and m == "pre":
            if live and script_locked(ep["vid"]):
                return {"action": "run", "stage": s["id"], "mode": m, "skill": s["skill"],
                        "how": "The manifest says script.locked: true (Sid locked it). Mark lock done.", "why": "locked by Sid"}
            waits.append({"stage": s["id"], "kind": "sid", "why": "Sid picks the hook and locks the script"})
            continue
        if s.get("provider"):
            block = spend_block(ep["vid"], s["provider"], now) if live else "no live approval (simulated)"
            if block:
                waits.append({"stage": s["id"], "kind": "spend", "provider": s["provider"], "why": block})
                continue
        return {"action": "run", "stage": s["id"], "mode": m, "skill": s["skill"], "how": how(s, ep, m),
                "provider": s.get("provider"), "why": "inputs done" + (" and spend covered" if s.get("provider") else "")}
    if all(stages[s["id"]]["status"] in ("done", "skipped") for s in STAGES):
        return {"action": "done", "stage": None, "mode": m,
                "why": "handed off to Sid in Studio's Make tab" if m == "pre" else "queued through the series gate"}
    return {"action": "wait", "stage": waits[0]["stage"] if waits else None, "mode": m, "waits": waits,
            "why": "; ".join(w["why"] for w in waits) or "waiting on an earlier stage"}


def walk(ep: Dict[str, Any], now: Optional[_dt.datetime] = None) -> Dict[str, Any]:
    """Tonight's run as a dry walk: every stage that would run in order (each assumed to succeed), then the stop."""
    sim = json.loads(json.dumps(ep))
    ran: List[str] = []
    for _ in range(len(STAGES) + 1):
        nxt = next_stage(sim, now)
        if nxt["action"] not in ("run", "resume"):
            return {"runs": ran, "stop": nxt}
        if nxt["stage"] == "lock" and nxt["mode"] == "pre":
            ran.append("lock (Sid locked it)")
        else:
            ran.append(nxt["stage"] + (f" [{nxt['provider']}]" if nxt.get("provider") else ""))
        sim["stages"][nxt["stage"]]["status"] = "done"
    return {"runs": ran, "stop": next_stage(sim, now)}


# ---------- marks ----------

def _costs(values: List[str]) -> Dict[str, float]:
    out = {}
    for v in values or []:
        k, _, n = v.partition("=")
        if spend_gate.bucket(k) in NEVER:
            raise Refused(f"{k} is never used in this series")
        out[k] = float(n)
    return out


def mark(ep: Dict[str, Any], stage: str, status: str, *, error: Optional[str] = None, artifacts: List[str] = (),
         cost: Optional[Dict[str, float]] = None, vid: Optional[str] = None, now: Optional[_dt.datetime] = None) -> Dict[str, Any]:
    if stage not in BY_ID:
        raise Refused(f"no stage {stage!r}; stages: {', '.join(BY_ID)}")
    s, st, t = BY_ID[stage], ep["stages"][stage], _iso(_now(now))
    if status in ("started", "done") and any(ep["stages"][d]["status"] not in ("done", "skipped") for d in s["needs"]):
        raise Refused(f"{stage} needs {', '.join(s['needs'])} done first")
    if status == "started":
        if st["status"] == "done":
            raise Refused(f"{stage} is already done; a rerun resumes, it does not redo")
        if s.get("provider"):
            why = spend_block(ep["vid"], s["provider"], now)
            if why:
                raise Refused(f"{stage} is billed and may not start: {why}")
        if s.get("gate") == "lock" and mode(ep["vid"], now) == "pre" and not script_locked(ep["vid"]):
            raise Refused("before graduation only Sid locks the script")
        st.update(status="running", started=t, error=None, attempts=st["attempts"] + 1)
    elif status == "done":
        if s.get("gate") == "lock" and mode(ep["vid"], now) == "pre" and not script_locked(ep["vid"]):
            raise Refused("the manifest does not say script.locked: true; Sid locks it before graduation")
        if stage == "project" and vid:
            if not re.fullmatch(r"VID-\d{4}-\d{2}-[a-z0-9][a-z0-9-]*", vid):
                raise Refused("--vid must be VID-YYYY-MM-slug")
            ep["vid"], ep["vid_confirmed"] = vid, True
        st.update(status="done", finished=t, error=None)
        if st["attempts"] == 0:
            st["attempts"] = 1
    elif status == "failed":
        if not (error or "").strip():
            raise Refused("a failed stage says why (--error)")
        st.update(status="failed", finished=t, error=error.strip()[:1000], attempts=max(st["attempts"], 1))
    elif status == "skipped":
        if s.get("provider") or stage in ("lock", "checks", "handoff"):
            raise Refused(f"{stage} can't be skipped")
        st.update(status="skipped", finished=t)
    elif status == "retry":
        if st["status"] != "failed":
            raise Refused(f"{stage} is {st['status']}, not failed")
        st.update(status="pending", error=None)
    else:
        raise Refused(f"status must be started, done, failed, skipped or retry")
    st["artifacts"] = sorted(set(st["artifacts"]) | set(artifacts or []))
    for k, v in (cost or {}).items():
        st["cost"][k] = round(st["cost"].get(k, 0) + v, 6)
    save(ep)
    return {"episode": ep["key"], "vid": ep["vid"], "stage": stage, **st}


def retry_failed(max_attempts: int = MAX_ATTEMPTS) -> List[Dict[str, Any]]:
    out = []
    for ep in episodes():
        for sid, st in ep["stages"].items():
            if st["status"] == "failed":
                if st["attempts"] < max_attempts:
                    st.update(status="pending", error=None)
                    out.append({"episode": ep["key"], "stage": sid, "retry": True, "attempt": st["attempts"] + 1})
                else:
                    out.append({"episode": ep["key"], "stage": sid, "retry": False,
                                "why": f"failed {st['attempts']} times; waits for Sid"})
        save(ep)
    return out


# ---------- cards (studio_push conventions: kind, stable id, title, body, url) ----------

def _script_chars(vid: str) -> Optional[int]:
    path = _projects() / vid / "script.md"
    if not path.is_file():
        return None
    text = re.sub(r"\A---\n.*?\n---\n", "", path.read_text(encoding="utf-8"), flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    spoken = [l for l in text.splitlines() if l.strip() and not l.lstrip().startswith(("#", ">", "|", "-", "*", "["))]
    return sum(len(l.strip()) for l in spoken) or None


def expected(ep: Dict[str, Any]) -> Dict[str, Any]:
    est = dict(ep.get("estimates") or {})
    chars = _script_chars(ep["vid"])
    if "elevenlabs" not in est:
        est["elevenlabs"] = chars * DEFAULT_EXPECT["elevenlabs_per_char"] if chars else DEFAULT_EXPECT["elevenlabs_fallback"]
    est.setdefault("heygen", DEFAULT_EXPECT["heygen"])
    est.setdefault("images", DEFAULT_EXPECT["images"])
    est["script_chars"] = chars
    return est


def card(ep: Dict[str, Any], now: Optional[_dt.datetime] = None) -> Optional[Dict[str, Any]]:
    from tools.planning.calendar import studio_push
    nxt = next_stage(ep, now)
    name = ep["repo"]
    if nxt["action"] == "failed":
        tries = nxt["attempts"]
        more = "It is tried once more on the next nightly run." if tries < MAX_ATTEMPTS else "It is not retried again."
        body = (f"{ep['vid']} stopped at {nxt['stage']} (attempt {tries} of {MAX_ATTEMPTS}): {nxt['error']}\n"
                f"The other episodes carry on. {more} To retry by hand: python3 -m tools.pipeline.repo_episode mark "
                f"{ep['vid']} {nxt['stage']} retry")
        return studio_push.ping("broke", f"Repo episode {name}: {nxt['stage']} failed",
                                id=studio_push.stable_id("broke", "repo-episode", ep["key"], nxt["stage"], str(tries)),
                                body=body, url="/#production")
    if nxt["action"] == "wait":
        spend = [w for w in nxt["waits"] if w["kind"] == "spend"]
        sid = [w for w in nxt["waits"] if w["kind"] == "sid"]
        if not spend and not sid:
            return None
        est = expected(ep)
        lines, budget, asks = [], [], []
        # The ask covers the episode's whole spend: every billed stage not done and not covered, not only the next one.
        seen = {w["stage"] for w in spend}
        for s in STAGES:
            if s.get("provider") and s["id"] not in seen and ep["stages"][s["id"]]["status"] not in ("done", "skipped"):
                why = spend_block(ep["vid"], s["provider"], now)
                if why:
                    spend.append({"stage": s["id"], "kind": "spend", "provider": s["provider"], "why": why})
        spend.sort(key=lambda w: [x["id"] for x in STAGES].index(w["stage"]))
        for w in spend:
            p = w["provider"]
            if "cap reached" in w["why"]:
                lines.append(f"- {w['stage']}: {w['why']}. Stopped at the series cap; raising it is your call.")
                continue
            asks.append(p)
            if p == "elevenlabs":
                chars = est.get("script_chars")
                lines.append(f"- narration, ElevenLabs PVC: about {int(est['elevenlabs']):,} characters"
                             + (f" (script {chars:,} x best-of {DEFAULT_EXPECT['elevenlabs_per_char']})" if chars and 'elevenlabs' not in (ep.get('estimates') or {}) else "")
                             + ", within the subscription")
                budget.append("--budget voice=subscription")
            elif p == "heygen":
                lines.append(f"- twin hook + close, HeyGen: about {est['heygen']:g} credits expected, budget "
                             f"{CAPS['heygen']:g} credits (the pilot used 9 over five re-syncs)")
                budget.append(f"--budget twin={CAPS['heygen']:g}")
            elif p == "images":
                lines.append(f"- cover, images: about ${est['images']:.2f} expected, budget ${CAPS['images']:.2f} "
                             f"(the pilot's cover cost $0.64)")
                budget.append(f"--budget image={CAPS['images']:g}")
        done = [s for s, st in ep["stages"].items() if st["status"] in ("done", "skipped")]
        head = f"{ep['vid']} ({name}). Done: {', '.join(done) or 'nothing yet'}."
        parts = [head]
        if sid:
            parts.append("Before any spend: pick the hook (H1 is recommended) and lock the script in a Claude session.")
        if lines:
            parts.append("Billed stages waiting:\n" + "\n".join(lines) + "\nNo video or music generation.")
        if asks:
            parts.append("To OK it, in a Claude session: python3 -m tools.shared.spend_gate approve --who sid_typed "
                         f"--words \"<your words>\" --scope video:{ep['vid']} " + " ".join(budget))
        if sid and not asks:
            title = f"Pick the hook and lock the script for {name}"
            kind = "decision"
        elif asks:
            bits = []
            if "elevenlabs" in asks:
                bits.append(f"voice ~{int(est['elevenlabs']):,} chars")
            if "heygen" in asks:
                bits.append(f"twin <= {CAPS['heygen']:g} credits")
            if "images" in asks:
                bits.append(f"images <= ${CAPS['images']:g}")
            title = f"Spend OK for {name}? " + ", ".join(bits)
            kind = "spend_ask"
        else:
            title, kind = f"{name} stopped at the spend cap", "broke"
        key = "|".join(sorted(f"{w['stage']}:{w['kind']}" for w in nxt["waits"]))
        # no url: there is no Studio card for this, and an "Open" button to the home screen led nowhere (2026-11-27)
        return studio_push.ping(kind, title, id=studio_push.stable_id(kind, "repo-episode", ep["key"], key),
                                body="\n".join(parts))
    if nxt["action"] == "done" and nxt["mode"] == "pre":
        return studio_push.ping("cut_ready", f"Repo episode {name} is ready in Make",
                                id=studio_push.stable_id("cut_ready", "repo-episode", ep["key"]),
                                body=f"{ep['vid']}: cut checked by the cut reviewer, cover, captions and the DM offer "
                                     "file ready. The DM offer and posting still need your own OK.")
    return None


def notify(ep: Dict[str, Any], send=None) -> Dict[str, Any]:
    from tools.planning.calendar import studio_push
    p = card(ep)
    if not p:
        return {"ok": True, "sent": None, "why": "nothing waits on Sid for this episode"}
    if p["id"] in ep.get("pinged", []):
        return {"ok": True, "sent": None, "why": f"{p['id']} already sent", "id": p["id"]}
    rc, res = (send or studio_push.send)(p)
    if rc in (0, 2):     # 2: Studio took it but no phone got it, or unreachable: the FALLBACK line says what to do
        ep.setdefault("pinged", []).append(p["id"])
        save(ep)
    return {"ok": rc == 0, "rc": rc, "card": p, "result": res}


# ---------- buffer ----------

def posted_videos() -> set:
    path = Path(os.environ.get("POST_QUEUE_LOG") or spend_gate.POST_QUEUE_DEFAULT)
    rows = spend_gate._rows(path)   # noqa: SLF001 - plain JSON-lines reader
    project = {r["id"]: (r.get("spec") or {}).get("project") or r.get("video") for r in rows if r.get("event") == "queued"}
    return {project.get(r["id"]) for r in rows if r.get("event") == "sent"} - {None}


def buffer(now: Optional[_dt.datetime] = None) -> Dict[str, Any]:
    at = _now(now)
    posted = posted_videos()
    finished, making, stopped = [], [], []
    for ep in episodes():
        if ep["vid"] in posted:
            continue
        nxt = next_stage(ep, now)
        (finished if nxt["action"] == "done" else stopped if nxt["action"] == "failed" else making).append(ep["vid"])
    slots, day = [], at.date()
    while len(slots) < BUFFER_TARGET * 2:
        for t in SLOTS:
            moment = _dt.datetime.combine(day, t, PT)
            if moment > at and len(slots) < BUFFER_TARGET * 2:
                slots.append(moment)
        day += _dt.timedelta(days=1)
    plan = [{"slot": _iso(s), "video": finished[i] if i < len(finished) else None} for i, s in enumerate(slots)]
    return {"now": _iso(at), "buffer": len(finished), "target": BUFFER_TARGET, "short_by": max(0, BUFFER_TARGET - len(finished)),
            "finished": finished, "in_production": making, "stopped": stopped, "slots": plan}


# ---------- plan ----------

def todays_ideas(ideas_file: Optional[str]) -> List[Dict[str, Any]]:
    if ideas_file:
        return json.loads(Path(ideas_file).read_text(encoding="utf-8"))
    from tools.research.ideas import idea_bank
    return idea_bank.state()[1]


def plan(*, now: Optional[_dt.datetime] = None, ideas_file: Optional[str] = None, dry_run: bool = False) -> Dict[str, Any]:
    at = _now(now)
    ideas = todays_ideas(ideas_file)
    p = sa.picks(ideas, series=SERIES, now=at)
    by_id = {i["idea"]: i for i in ideas}
    have = {e["key"] for e in episodes()}
    created, errors, new = [], [], []
    for idea_id in p["picks"]:
        if idea_id in have:
            continue
        try:
            ep = new_episode(by_id[idea_id], p["day"], at)
        except (Refused, KeyError) as exc:
            errors.append({"idea": idea_id, "error": str(exc)})
            continue
        new.append(ep)
        if not dry_run:
            save(ep)
        created.append(ep["key"])
    out = []
    for ep in [*episodes(), *(new if dry_run else [])]:
        w = walk(ep, now)
        out.append({"episode": ep["key"], "repo": ep["repo"], "vid": ep["vid"], "mode": w["stop"]["mode"],
                    "stages": {s: ep["stages"][s]["status"] for s in BY_ID}, "tonight_runs": w["runs"],
                    "then": {k: w["stop"].get(k) for k in ("action", "stage", "why")}})
    return {"day": p["day"], "picks": p, "created": created, "dry_run": dry_run, "errors": errors,
            "series_gate": {k: sa.state(SERIES)[k] for k in ("open", "count")}, "episodes": out, "buffer": buffer(now)}


# ---------- CLI ----------

def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("plan"); s.add_argument("--now"); s.add_argument("--ideas-file"); s.add_argument("--dry-run", action="store_true")
    s = sp.add_parser("status"); s.add_argument("--json", action="store_true")
    s = sp.add_parser("next-stage"); s.add_argument("episode")
    s = sp.add_parser("mark"); s.add_argument("episode"); s.add_argument("stage")
    s.add_argument("status", choices=["started", "done", "failed", "skipped", "retry"])
    s.add_argument("--error"); s.add_argument("--artifact", action="append", default=[]); s.add_argument("--cost", action="append", default=[])
    s.add_argument("--vid")
    s = sp.add_parser("estimate"); s.add_argument("episode")
    for p in ("elevenlabs", "heygen", "images"):
        s.add_argument(f"--{p}", type=float)
    s = sp.add_parser("retry-failed"); s.add_argument("--max-attempts", type=int, default=MAX_ATTEMPTS)
    s = sp.add_parser("card"); s.add_argument("episode")
    s = sp.add_parser("notify"); s.add_argument("episode")
    s = sp.add_parser("buffer"); s.add_argument("--now"); s.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    now = _dt.datetime.fromisoformat(a.now) if getattr(a, "now", None) else None
    try:
        if a.cmd == "plan":
            out = plan(now=now, ideas_file=a.ideas_file, dry_run=a.dry_run)
        elif a.cmd == "status":
            eps = episodes()
            if not a.json:
                for ep in eps:
                    nxt = next_stage(ep)
                    marks = " ".join(f"{s}:{ep['stages'][s]['status'][0].upper()}" for s in BY_ID)
                    print(f"{ep['vid']:<44} {nxt['mode']:<4} {nxt['action']:<7} {nxt.get('stage') or '-':<9} {marks}")
                return 0
            out = [{**ep, "next": next_stage(ep)} for ep in eps]
        elif a.cmd == "next-stage":
            ep = load(a.episode)
            out = {"episode": ep["key"], "vid": ep["vid"], "repo": ep["repo"], **next_stage(ep)}
        elif a.cmd == "mark":
            out = mark(load(a.episode), a.stage, a.status, error=a.error, artifacts=a.artifact, cost=_costs(a.cost), vid=a.vid)
        elif a.cmd == "estimate":
            ep = load(a.episode)
            for p in ("elevenlabs", "heygen", "images"):
                if getattr(a, p) is not None:
                    ep["estimates"][p] = getattr(a, p)
            save(ep)
            out = {"episode": ep["key"], "estimates": ep["estimates"]}
        elif a.cmd == "retry-failed":
            out = {"retries": retry_failed(a.max_attempts)}
        elif a.cmd == "card":
            out = {"card": card(load(a.episode))}
        elif a.cmd == "notify":
            out = notify(load(a.episode))
            if (out.get("result") or {}).get("fallback"):
                print(out["result"]["fallback"])
        else:
            out = buffer(now)
    except Refused as exc:
        print(json.dumps({"ok": False, "refused": str(exc)}))
        return 3
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
