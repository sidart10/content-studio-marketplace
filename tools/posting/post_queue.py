#!/usr/bin/env python3
"""The post queue: posts Sid has said to send at a set time (or now), sent by post_content.py when they are due.
An append-only log, workspace/4-Resources/content-calendar/post-queue.jsonl (queued / sending / sent / failed /
cancelled / refused / late), so what was asked, by whom and what happened is kept in git.

    Q=tools.posting.post_queue
    python3 -m $Q add --spec '{"project": "VID-...", "platform": "tiktok", "master": "exports/master/...", "caption_file": "publish/muse/tiktok.txt", "ai_generated": "yes"}' \
        --at 2026-10-20T09:00:00-07:00 --sid-said "his words" [--piece <calendar item id>] [--source chat|studio]
    python3 -m $Q list [--open]
    tools/workspace/with-secrets.sh python3 -m $Q run-due        # sends due posts one at a time, paced per platform; over 6 h late -> `late`
    python3 -m $Q cancel <id> --sid-said "his words"

`add` checks the post with `post_content.py plan` first and refuses one that would fail. With --piece it also logs
the calendar's `schedule` event, so the post shows on the calendar at its time. `run-due` passes the queued words to
`post_content.py send --send-it`; a failed send is logged with its error and not retried until Sid re-queues it.
The hourly background job runs it (tools.posting.queue_sender, launchd); Studio's Post now / Schedule buttons feed it.

Never twice (2026-11-17): a second copy of the hourly run may exist, so two `run-due` runs can
start together. `run-due` takes an exclusive lock (.state/posting/post-queue.lock; a second run exits at once) and logs
a `sending` claim before each send. A post left at `sending` (the run died mid-send) is never resent automatically:
`list --open` shows it, and Sid checks the platform and re-queues it if it didn't go out.

Approvals (#40): a post from Studio names the approval entry that covers it (`--approval`, from the approval ledger,
tools/shared/spend_gate.py). `add` refuses a Studio app post (source studio or studio-slate) without a live entry
that covers exactly that post (exit 3), and `run-due` checks again before sending, so a tap Sid withdrew or that lapsed
never posts (logged `refused`). A slate post also carries the date and time the week's approval listed
(`--slate-date`, `--slate-time`). Chat posts keep Sid's typed words as their authority; `--approval` is optional there.
The old claude.ai Studio artifact's buttons (source studio-artifact) keep their "[Studio] ..." words until it retires.

Hook tests (2026-11-17, tools.analytics.checkpoints.trial_hooks): a hook's Instagram Trial Reel is queued with
`--hook-test <id> --variant <label>`, so the test can find its post. A post that should carry the winning hook is queued with
`--after-hook-test <id> --variant-masters '{"H1": "exports/master/a.mp4", "V1": "exports/master/b.mp4"}'` and the first
choice's master in the spec: it waits until the test is decided (and --at has passed), then goes out with the winner's
master. If the test is still open at --latest (default --at + 7 days), it goes out with the first choice. `run-due` runs
the test's `tick` first, so a decision and its held posts land in the same hourly run.

From the cloud (#44, tools/posting/cloud_posting.py): every post names its runner (`--runner mac|cloud`, default
where `add` runs; older posts are mac), and `run-due` sends only its own side's posts, so the Mac and the cloud never
send the same one. A cloud post needs a recorded send it: an approval ledger entry covering exactly that post
(a chat post queued for the cloud records Sid's typed words as a `sid_typed` item entry, which a fired run can't
do), sent once. In the cloud `run-due` fetches the post's media from the media store mirror (or waits), checks it
against the sha256 queued with it, and claims each post by pushing its `sending` line to main before sending; then
pushes the `sent` line and the Release records. `run-due --dry-run` plans each due post (post_content.py plan) and
changes nothing: no queue lines, no git, no sends.

Series autonomy (#73, tools/workspace/decisions/series_autonomy.py): once Sid has opened a series' gate and written
its standing OK into the approval ledger, a post for a video of that series can be queued without a per-video send it:
`add --series trending-repos --video VID` (no --sid-said; the standing OK's words are its authority, Mac only). `add`
refuses it unless the gate is open, an independent reviewer passed that master and the standing OK is live, and
queues it three hours ahead at the earliest (the hold). Before sending such a post `run-due` asks the gate again
(`send_block`): it waits out the hold, logs a stopped video's post `cancelled`, and logs `refused` when the gate
closed, the review or master changed or the standing OK lapsed. `cancel` on such a post also writes the series stop
(a pulled video: the series drops back to Sid's approval).

Delayed X self-reply (#74, a repo episode's github link an hour after the video): `add --reply-to <parent queue id>`
queues an X text reply tied to a queued X post, once per parent, on the parent's runner, at --at (default the parent's
--at plus --reply-delay minutes, default 60). It goes out only after the parent is `sent`, no sooner than that delay
after the parent's send, under the parent's live post id (post_content.py --in-reply-to). A reply whose parent was
cancelled, stopped, failed or refused is logged `refused` by the next run-due and never sent. `add` plans it with the
placeholder `queued:<parent id>`; under a series post it carries the parent's standing OK when --sid-said is left out.
`run-due --dry-run` also lists replies still waiting on their parent.

Series order (2026-11-27): `add --after <queue id>` holds a post until that earlier post is `sent`, so a series part
never goes out ahead of the part before it. On Nov 25 How AI Learns Part 6's repost failed (treg's daily hosting
quota, HTTP 429) and Part 7 went out on time anyway. A held post waits past its --at while its parent is queued or
sending. When the parent failed, was refused or went `late`, the held post and everything after it keep waiting
(Sid, 2026-12-16: "later posts wait instead of cancelling"; on Dec 16 one late post had refused 19 agents-series posts
behind it): run-due logs a `waiting` line once for each and reports the chain under `stopped_chains`, so he is pinged
once. Sid re-queues the stuck part with `add --replaces <its id>`: the new post takes its place, everything that
waited on it (later parts, X replies) now follows the new post, and each of their times moves by as much as the
part's did, so the chain keeps its spacing. Only a parent Sid cancelled or a series stop still refuses the chain.

Pacing and late posts (2026-12-10, after the Dec 7 catch-up burst sent 30 overdue posts in 4 h and X locked the
account): `run-due` sends at most one post per platform per run, and none on a platform until PACE_GAP (X 90 min,
others 30 min) has passed since that platform's last `sent` line; a paced post stays queued and is listed
under `paced`. X self-replies are not paced: they belong to the post above them. A post more than LATE_AFTER (6 h)
past its time is never sent automatically (Sid's decision, 2026-12-10): it is logged `late` once, listed under `late`
so the hourly task pings him and frees its calendar slot; its later parts wait behind it (above). Sid re-queues it
with new dates (`add --replaces`). A held hook-test post counts from its --latest, a reply from when it became due.
"""
from __future__ import annotations

import argparse
import datetime
import fcntl
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from tools.posting import cloud_posting
from tools.posting.shared.context import posting_state_dir
from tools.shared.paths import checkout_python_env
from tools.shared.workspace_layout import resolve_layout


def _queue_path() -> Path:
    if "QUEUE" in globals() and globals()["QUEUE"] is not None:
        return Path(globals()["QUEUE"])
    override = os.environ.get("POST_QUEUE_LOG")
    return Path(override) if override else resolve_layout().post_queue_path


def _lock_path() -> Path:
    if "LOCK" in globals() and globals()["LOCK"] is not None:
        return Path(globals()["LOCK"])
    override = os.environ.get("POST_QUEUE_LOCK")
    return Path(override) if override else (posting_state_dir() / "post-queue.lock")


def _projects_dir() -> Path:
    if "PROJECTS" in globals() and globals()["PROJECTS"] is not None:
        return Path(globals()["PROJECTS"])
    override = os.environ.get("POST_QUEUE_PROJECTS")
    return Path(override) if override else resolve_layout().projects_dir


def _registry_dir() -> Path:
    if "REGISTRY_DIR" in globals() and globals()["REGISTRY_DIR"] is not None:
        return Path(globals()["REGISTRY_DIR"])
    override = os.environ.get("POST_QUEUE_REGISTRY_DIR")
    return Path(override) if override else resolve_layout().releases_path.parent


def __getattr__(name: str):
    if name == "QUEUE":
        return _queue_path()
    if name == "LOCK":
        return _lock_path()
    if name == "PROJECTS":
        return _projects_dir()
    if name == "REGISTRY_DIR":
        return _registry_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
# Tests only: a stand-in for post_content.py that never contacts a platform. Unset, plan and send are post_content's.
SENDER = os.environ.get("POST_QUEUE_SENDER") or "tools.posting.post_content"
HOLD_DEFAULT = datetime.timedelta(days=7)
TRIAL_HOOKS = "tools.analytics.checkpoints.trial_hooks"
ARGS = ("project", "platform", "account", "master", "images", "document", "caption_file", "title_file", "channel", "publish_at", "ai_generated", "cover", "trial", "via", "reply_file",
        "format", "alt_text", "in_reply_to")   # in_reply_to: an X reply's parent post id (#74); planner format (a Short whose post.yaml says otherwise), LinkedIn image alt text


def now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def load() -> list[dict]:
    queue = _queue_path()
    return [json.loads(l) for l in queue.read_text(encoding="utf-8").splitlines() if l.strip()] if queue.exists() else []


def append(ev: dict) -> None:
    queue = _queue_path()
    queue.parent.mkdir(parents=True, exist_ok=True)
    with queue.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"logged_at": now().isoformat(timespec="seconds"), **ev}, ensure_ascii=False) + "\n")


def state() -> dict:
    items = {}
    for e in load():
        i = items.setdefault(e["id"], {"id": e["id"]})
        if e["event"] == "queued":
            i.update(spec=e["spec"], at=e["at"], sid_said=e["sid_said"], piece=e.get("piece"), source=e.get("source"), status="queued",
                     **{k: e[k] for k in ("hook_test", "variant", "after_hook_test", "variant_masters", "latest", "approval", "slate_date", "slate_time", "runner", "media_sha256",
                                       "series", "video", "standing_ok", "hold_until", "reply_to", "reply_delay_min", "after", "dm_offer") if e.get(k)})
        elif e["event"] == "set-dm-offer":   # link a queued post to its DM offer after the fact; status unchanged
            i.update(dm_offer=e["dm_offer"])
        elif e["event"] == "waiting":   # held behind a part that will not go out until Sid re-queues it; still queued
            i.update(waiting_on=e.get("behind"))
        elif e["event"] == "relinked":   # its part was re-queued with --replaces: follow the new post, at the moved time
            i.update({k: e[k] for k in ("after", "reply_to", "at") if e.get(k)})
            i.pop("waiting_on", None)
        else:
            i.update(status=e["event"], last=e)
    return items


def argv(spec: dict) -> list[str]:
    out = []
    for k in ARGS:
        v = spec.get(k)
        if v in (None, "", []):
            continue
        out += [f"--{k.replace('_', '-')}"] + (list(v) if isinstance(v, list) else [str(v)])
    return out


APPROVAL_REFUSED = 3   # exit code: no live approval covers this post (Studio shows it for a one-word confirm)
SLOT_TAKEN = 4         # exit code: another post already holds this calendar slot


def cover(i: dict) -> str | None:
    """None when the post's approval still covers it; otherwise why not."""
    from tools.shared import spend_gate
    try:
        spend_gate.post_cover(i.get("piece"), i["spec"], i.get("approval"), slate_date=i.get("slate_date"), slate_time=i.get("slate_time"))
    except spend_gate.PostRefused as exc:
        return str(exc)
    return None


def series_block(i: dict) -> dict | None:
    """For a post queued through a series gate: what to do instead of sending (wait / cancel / refuse), or None."""
    if not i.get("series"):
        return None
    from tools.workspace.decisions import series_autonomy
    sha = (i.get("media_sha256") or {}).get(i["spec"].get("master")) or cloud_posting.master_sha(_projects_dir() / i["spec"]["project"], i["spec"].get("master"))
    return series_autonomy.send_block(i["series"], i["video"], i["id"], sha)


def series_queue(a, spec: dict, at: datetime.datetime, qid: str) -> tuple[datetime.datetime, dict]:
    """Queue a post through the series gate: the standing OK's words stand in for send it, the hold sets the earliest time."""
    from tools.workspace.decisions import series_autonomy
    if not a.video or a.source != "chat" or a.approval or a.hook_test or a.after_hook_test:
        sys.exit("--series needs --video and takes no --approval, --source, hook test or slate options")
    if (a.runner or cloud_posting.where()) != "mac":
        sys.exit("a series post is sent from the Mac")
    sha = cloud_posting.master_sha(_projects_dir() / spec["project"], spec.get("master"))
    try:
        row = series_autonomy.queue(a.series, a.video, queue_id=qid, master_sha256=sha)
    except series_autonomy.Refused as exc:
        print(json.dumps({"ok": False, "error": "series_gate", "reason": str(exc)}))
        print(f"not queued: {exc}", file=sys.stderr)
        sys.exit(APPROVAL_REFUSED)
    ok = series_autonomy.standing_ok(a.series, a.video)
    a.sid_said = f"[standing OK {ok['id']} for {a.series}] {ok['words']}"
    a.source = "series-autonomy"
    hold = datetime.datetime.fromisoformat(row["hold_until"].replace("Z", "+00:00"))
    return max(at, hold), {"series": a.series, "video": a.video, "standing_ok": ok["id"], "hold_until": row["hold_until"]}


def c_add(a) -> int:
    spec = json.loads(a.spec)
    if getattr(a, "series", None):
        from tools.workspace.decisions import series_autonomy   # refuse before the plan check, so nothing is half-done
        why = series_autonomy.queue_refusal(a.series, a.video or "", cloud_posting.master_sha(_projects_dir() / spec.get("project", ""), spec.get("master")))
        if why:
            print(json.dumps({"ok": False, "error": "series_gate", "reason": why}))
            print(f"not queued: {why}", file=sys.stderr)
            return APPROVAL_REFUSED
    if a.source in ("studio", "studio-slate") or a.approval:
        why = cover({"piece": a.piece, "spec": spec, "approval": a.approval, "slate_date": a.slate_date, "slate_time": a.slate_time})
        if why:
            print(json.dumps({"ok": False, "error": "approval", "reason": why}))
            print(f"not queued: {why}", file=sys.stderr)
            return APPROVAL_REFUSED
    holder = slot_holder(state(), a.piece)
    if holder:   # one post per slot: cancel the one holding it first to replace it
        why = f"slot {a.piece} is already held by {holder['id']} ({holder['status']}, {holder.get('source')}); cancel it first to replace it"
        print(json.dumps({"ok": False, "error": "slot_taken", "reason": why, "holder": holder["id"]}))
        print(f"not queued: {why}", file=sys.stderr)
        return SLOT_TAKEN
    unknown = set(spec) - set(ARGS)
    if unknown:
        sys.exit(f"unknown spec fields: {', '.join(sorted(unknown))}")
    if not getattr(a, "series", None) and not getattr(a, "reply_to", None) and not (a.sid_said or "").strip():
        sys.exit("a queued post needs Sid's words (--sid-said)")
    at = datetime.datetime.fromisoformat(a.at) if a.at else now()
    if at.tzinfo is None:
        sys.exit("--at needs a time zone, e.g. 2026-10-20T09:00:00-07:00")
    extra = {}
    if bool(a.hook_test) != bool(a.variant):
        sys.exit("--hook-test and --variant go together")
    if a.hook_test:
        extra.update(hook_test=a.hook_test, variant=a.variant)
    masters = json.loads(a.variant_masters) if a.variant_masters else None
    if bool(a.after_hook_test) != bool(masters):
        sys.exit("--after-hook-test and --variant-masters go together")
    if a.after_hook_test:
        if a.hook_test:
            sys.exit("a post is either one of the test's hooks (--hook-test) or waits for its winner (--after-hook-test)")
        if not spec.get("master") or spec["master"] not in masters.values():
            sys.exit("a held post's spec master must be the first choice's master, one of --variant-masters")
        latest = datetime.datetime.fromisoformat(a.latest) if a.latest else at + HOLD_DEFAULT
        if latest.tzinfo is None:
            sys.exit("--latest needs a time zone")
        extra.update(after_hook_test=a.after_hook_test, variant_masters=masters, latest=latest.isoformat(timespec="seconds"))
    old = None
    if getattr(a, "replaces", None):
        old = state().get(a.replaces)
        if not old or old.get("status") not in WAIT_BEHIND + ("cancelled",):
            sys.exit(f"--replaces {a.replaces}: not a failed, refused, late or cancelled post"
                     + (f" (it is {old['status']})" if old else ""))
    if getattr(a, "after", None):
        prev = state().get(a.after)
        if not prev:
            sys.exit(f"--after {a.after}: no queued or sent post with that id")
        if prev.get("status") in NEVER_OUT:
            sys.exit(f"--after {a.after}: that post is {prev['status']} and will never go out; re-queue it first")
        extra.update(after=a.after)
    if getattr(a, "dm_offer", None):   # attach the post to this approved keyword DM offer once it is live (2026-11-30)
        if spec.get("platform") not in ("instagram", "x"):
            sys.exit("--dm-offer attaches Instagram and X posts only")
        extra.update(dm_offer=str(a.dm_offer))
    runner = a.runner or cloud_posting.where()
    plan_spec = spec
    if getattr(a, "reply_to", None):
        parent = reply_parent(a, spec, extra)
        runner, plan_spec = cloud_posting.runner_of(parent), dict(spec, in_reply_to=f"queued:{a.reply_to}")
        if a.runner and a.runner != runner:
            sys.exit(f"a reply goes from its parent's side ({runner}), not --runner {a.runner}")
        if not a.at:
            at = datetime.datetime.fromisoformat(parent["at"]) + datetime.timedelta(minutes=a.reply_delay)
    for master in (masters or {}).values() or [None]:
        s = dict(plan_spec, master=master) if master else plan_spec
        check = subprocess.run([sys.executable, "-m", SENDER, "plan", *argv(s)], capture_output=True, text=True, env=checkout_python_env())
        if check.returncode:
            sys.exit(f"post_content.py plan refused it{f' ({master})' if master else ''}: {(check.stderr or check.stdout).strip()[-300:]}")
    qid = "q-" + uuid.uuid4().hex[:10]
    if getattr(a, "series", None):
        at, series_extra = series_queue(a, spec, at, qid)
        extra.update(series_extra)
        runner = "mac"
    approval = a.approval
    if runner == "cloud" and not approval:
        if a.source != "chat" or extra:
            sys.exit("a cloud post needs --approval (the ledger entry that covers it); a hook test post stays on the Mac")
        approval = record_typed(a, spec, qid)
    sums = {}
    for master in [spec.get("master"), *(masters or {}).values()]:
        if master and master not in sums:   # the file Sid approved, so a cloud copy that differs is never sent
            got = cloud_posting.master_sha(_projects_dir() / spec["project"], master)
            if got:
                sums[master] = got
    append({"event": "queued", "id": qid, "spec": spec, "at": at.isoformat(timespec="seconds"), "sid_said": a.sid_said,
            "piece": a.piece, "source": a.source, "runner": runner, **extra, **({"media_sha256": sums} if sums else {}),
            **{k: v for k, v in (("approval", approval), ("slate_date", a.slate_date), ("slate_time", a.slate_time)) if v}})
    if a.piece and a.piece != qid:
        subprocess.run([sys.executable, "-m", "tools.planning.calendar.content_calendar", "schedule", a.piece, "--date", at.astimezone().date().isoformat(),
                        "--time", at.astimezone().strftime("%H:%M"), "--sid-said", a.sid_said], capture_output=True, text=True, env=checkout_python_env())
    moved = relink(a.replaces, qid, at, a.sid_said) if old else []
    print(json.dumps({"ok": True, "id": qid, "at": at.isoformat(timespec="seconds"), "runner": runner,
                      **({"approval": approval} if approval else {}), **({"replaces": a.replaces, "relinked": moved} if old else {})}))
    return 0


def relink(old_id: str, new_id: str, new_at: datetime.datetime, words: str | None) -> list[dict]:
    """`add --replaces`: what waited on the old post (later parts by --after, X replies by --reply-to, and everything
    queued below them) now follows the new one, each moved later by as much as the replaced post moved."""
    items = state()
    shift = max(datetime.timedelta(0), new_at - datetime.datetime.fromisoformat(items[old_id]["at"]))
    out, todo, seen = [], [old_id], set()
    while todo:
        cur = todo.pop(0)
        for j in sorted(items.values(), key=lambda j: j.get("at") or ""):
            if j.get("status") != "queued" or j["id"] in seen or cur not in (j.get("after"), j.get("reply_to")):
                continue
            seen.add(j["id"])
            todo.append(j["id"])
            ev = {"event": "relinked", "id": j["id"], "replaces": old_id, "sid_said": words}
            if cur == old_id:
                ev["after" if j.get("after") == old_id else "reply_to"] = new_id
            if shift:
                ev["at"] = (datetime.datetime.fromisoformat(j["at"]) + shift).isoformat(timespec="seconds")
            append(ev)
            out.append({k: ev[k] for k in ("id", "after", "reply_to", "at") if k in ev})
    return out


NEVER_OUT = ("failed", "cancelled", "refused", "stopped", "late")   # a parent in one of these never goes out by itself
WAIT_BEHIND = ("failed", "refused", "late")   # its later parts and replies wait for Sid's re-queue (--replaces), not refused
HOLDS_SLOT = ("queued", "sending", "sent")   # a calendar slot (piece) holds one post; these keep it taken (late frees it)
DUP_WINDOW = datetime.timedelta(days=7)
LATE_AFTER = datetime.timedelta(hours=6)   # decision 1 (b), 2026-12-10: later than this waits for new dates from Sid
PACE_GAP = {"x": datetime.timedelta(minutes=90)}   # min gap since the platform's last send; X locked the account on Dec 7
PACE_DEFAULT = datetime.timedelta(minutes=30)


def due_since(i: dict, items: dict) -> datetime.datetime:
    """When a due post became due: its --at; a held hook-test post's --latest (it may wait for the test until then);
    a reply's own time or its parent's send plus the delay, whichever is later."""
    at = datetime.datetime.fromisoformat(i["at"])
    if i.get("after_hook_test") and i.get("latest"):
        return max(at, datetime.datetime.fromisoformat(i["latest"]))
    if i.get("reply_to"):
        last = (items.get(i["reply_to"]) or {}).get("last") or {}
        if last.get("logged_at"):
            return max(at, datetime.datetime.fromisoformat(last["logged_at"]) + datetime.timedelta(minutes=i.get("reply_delay_min") or 60))
    if i.get("after"):   # a part that waited past its time for the part before it counts from that part's send
        last = (items.get(i["after"]) or {}).get("last") or {}
        if (items.get(i["after"]) or {}).get("status") == "sent" and last.get("logged_at"):
            return max(at, datetime.datetime.fromisoformat(last["logged_at"]))
    return at


def late_reason(i: dict, items: dict, at: datetime.datetime) -> str | None:
    """Why a due post must not go out automatically any more (over LATE_AFTER past its time), or None."""
    since = due_since(i, items)
    if at - since <= LATE_AFTER:
        return None
    hours = (at - since).total_seconds() / 3600
    return (f"late: due {since.isoformat(timespec='minutes')}, {hours:.0f} h ago (over {LATE_AFTER.total_seconds() / 3600:.0f} h); "
            "not sent automatically, re-queue with new dates (Sid's OK)")


def last_sends() -> dict[str, datetime.datetime]:
    """Per platform, the time of its last `sent` line."""
    items, out = state(), {}
    for e in load():
        if e["event"] != "sent" or not e.get("logged_at"):
            continue
        plat = ((items.get(e["id"]) or {}).get("spec") or {}).get("platform")
        when = datetime.datetime.fromisoformat(e["logged_at"])
        if plat and (plat not in out or when > out[plat]):
            out[plat] = when
    return out


def pace_reason(i: dict, sent_now: set, last: dict, at: datetime.datetime) -> str | None:
    """Why this post waits for a later run (one send per platform per run, PACE_GAP since the last), or None.
    An X self-reply is never paced: it is part of the post above it, timed by its own delay."""
    if i.get("reply_to"):
        return None
    plat = i["spec"]["platform"]
    if plat in sent_now:
        return f"one {plat} post per run; it goes in a later run"
    gap = PACE_GAP.get(plat, PACE_DEFAULT)
    if plat in last and at - last[plat] < gap:
        return f"{plat} sent at {last[plat].isoformat(timespec='minutes')}; waits until {(last[plat] + gap).isoformat(timespec='minutes')}"
    return None


def slot_holder(items: dict, piece: str | None, skip: str | None = None) -> dict | None:
    """The queued, sending or sent post that already holds this calendar slot, if any (2026-12-01: three slate
    approvals of one week plus a chat-queued post sent one noon slot 4x)."""
    if not piece:
        return None
    return next((i for i in items.values() if i["id"] != skip and i.get("piece") == piece and i.get("status") in HOLDS_SLOT), None)


def same_post_key(i: dict) -> tuple:
    s = i.get("spec") or {}
    return (s.get("project"), s.get("platform"), s.get("master"), s.get("caption_file"), s.get("text"))


def duplicate_of(i: dict, items: dict, at: datetime.datetime) -> str | None:
    """Why this due post would repeat one already out: its slot is taken by a sent/sending post, or the same
    video, platform, file and caption went out in the last 7 days. None when it is new."""
    holder = slot_holder({k: v for k, v in items.items() if v.get("status") in ("sending", "sent")}, i.get("piece"), skip=i["id"])
    if holder:
        return f"duplicate: slot {i['piece']} already went out as {holder['id']}"
    if not (i.get("spec") or {}).get("master"):
        return None
    key = same_post_key(i)
    for o in items.values():
        if o["id"] == i["id"] or o.get("status") not in ("sending", "sent") or same_post_key(o) != key:
            continue
        when = (o.get("last") or {}).get("logged_at")
        try:
            recent = not when or at - datetime.datetime.fromisoformat(when) < DUP_WINDOW
        except ValueError:
            recent = True
        if recent:
            return f"duplicate: the same video, file and caption already went to {key[1]} as {o['id']}"
    return None


def reply_parent(a, spec: dict, extra: dict) -> dict:
    """#74: check a delayed X self-reply against its parent post in the queue; one reply per parent."""
    items = state()
    parent = items.get(a.reply_to)
    if not parent or parent.get("status") in NEVER_OUT or not parent.get("spec"):
        sys.exit(f"--reply-to {a.reply_to}: no queued or sent post with that id")
    # a reply may sit under another queued reply: a carousel goes to X as a thread, each part under the one before
    # (2026-11-30); still one reply per parent
    if spec.get("platform") != "x" or parent["spec"].get("platform") != "x":
        sys.exit("--reply-to is an X self-reply under an X post in the queue")
    if spec.get("in_reply_to") or spec.get("master") or spec.get("reply_file"):
        sys.exit("a queued reply is its caption file only (plus 1 to 4 images): the parent's post id is filled in when the parent has gone out")
    if a.hook_test or a.after_hook_test or getattr(a, "series", None):
        sys.exit("a queued reply takes no hook test or --series: it follows its parent post")
    taken = [i["id"] for i in items.values() if i.get("reply_to") == a.reply_to and i.get("status") not in NEVER_OUT]
    if taken:
        sys.exit(f"{a.reply_to} already has its reply queued ({taken[0]}); cancel that one first")
    if not (a.sid_said or "").strip():
        if not parent.get("series"):
            sys.exit("a queued reply needs Sid's words (--sid-said); only a series post's reply carries its standing OK")
        a.sid_said = parent["sid_said"]
    extra.update(reply_to=a.reply_to, reply_delay_min=a.reply_delay)
    return parent


def parent_post_id(parent: dict) -> str | None:
    url = ((parent.get("last") or {}).get("result") or {}).get("url") or ""
    tail = url.rstrip("/").rsplit("/status/", 1)
    return tail[1] if len(tail) == 2 and tail[1].isdigit() else None


def resolve_reply(i: dict, items: dict, at: datetime.datetime) -> dict | None:
    """A queued reply with its parent's live post id once the parent is sent and the delay has passed, else None."""
    parent = items.get(i["reply_to"]) or {}
    pid = parent_post_id(parent) if parent.get("status") == "sent" else None
    if not pid:
        return None
    sent_at = datetime.datetime.fromisoformat(parent["last"]["logged_at"])
    if at < max(datetime.datetime.fromisoformat(i["at"]), sent_at + datetime.timedelta(minutes=i.get("reply_delay_min") or 60)):
        return None
    return dict(i, spec=dict(i["spec"], in_reply_to=pid), hold_note=f"reply under {i['reply_to']} (X post {pid})")


def orphan_replies(items: dict, runner: str) -> list[dict]:
    """Queued replies on this side whose post will never go out, or went out with no X post id to reply under."""
    out = []
    for i in items.values():
        if i.get("status") != "queued" or not i.get("reply_to") or cloud_posting.runner_of(i) != runner:
            continue
        parent = items.get(i["reply_to"]) or {}
        st = parent.get("status")
        if parent and st in WAIT_BEHIND:   # waits for Sid's re-queue of its post (--replaces); noted once
            if i.get("waiting_on") != i["reply_to"]:
                out.append({"id": i["id"], "wait": True, "behind": i["reply_to"],
                            "reason": f"held until {i['reply_to']} goes out (it is {st}); re-queue it with --replaces and this follows"})
        elif not parent or st in NEVER_OUT:
            out.append({"id": i["id"], "reason": f"its post {i['reply_to']} never went out ({st or 'missing'})"})
        elif st == "sent" and not parent_post_id(parent):
            out.append({"id": i["id"], "reason": f"its post {i['reply_to']} was sent but left no X post id to reply under"})
        elif parent.get("series") and st == "sent":   # a series stop after the post went out still stops its reply
            blk = _series_stopped(parent)
            if blk:
                out.append({"id": i["id"], "reason": f"its post {i['reply_to']}: {blk['reason']}"})
    return out


def _series_stopped(parent: dict) -> dict | None:
    from tools.workspace.decisions import series_autonomy
    v = series_autonomy.state(parent["series"])["videos"].get(parent["video"]) or {}
    if v.get("stopped") or v.get("outcome") in ("rejected", "pulled", "stopped"):
        return {"action": "cancel", "reason": f"{parent['video']} was {v.get('outcome') or 'stopped'}"}
    return None


def drop_orphan_replies(runner: str) -> list[dict]:
    out = orphan_replies(state(), runner)
    for o in out:
        if o.get("wait"):
            append({"event": "waiting", "id": o["id"], "behind": o["behind"], "reason": o["reason"]})
        else:
            append({"event": "refused", "id": o["id"], "reason": o["reason"]})
    done = [{"id": o["id"], "platform": "x", "ok": False, "waiting": bool(o.get("wait")),
             "error": f"{'not sent yet' if o.get('wait') else 'not sent'}: {o['reason']}"} for o in out]
    return done + drop_broken_chain(runner)


def broken_chain(items: dict, runner: str) -> list[dict]:
    """Queued posts on this side held --after a post that will not go out by itself: those behind a failed, refused or
    late part wait (noted once, `wait`); those behind a part Sid cancelled or a series stop are refused."""
    out = []
    for i in items.values():
        if i.get("status") != "queued" or not i.get("after") or cloud_posting.runner_of(i) != runner:
            continue
        st = (items.get(i["after"]) or {}).get("status")
        if st in WAIT_BEHIND:
            if i.get("waiting_on") != i["after"]:
                out.append({"id": i["id"], "platform": i["spec"]["platform"], "wait": True, "behind": i["after"],
                            "reason": f"held until {i['after']} goes out (it is {st}); re-queue it with --replaces and this follows"})
        elif st is None or st in NEVER_OUT:
            out.append({"id": i["id"], "platform": i["spec"]["platform"],
                        "reason": f"held until {i['after']} went out, and it is {st or 'missing'}; re-queue from that post"})
    return out


def drop_broken_chain(runner: str) -> list[dict]:
    done = []
    while True:   # a chain: once 7 is refused, 8 (after 7) is refused in the next pass; a waiting 7 leaves 8 queued behind it
        out = broken_chain(state(), runner)
        if not out:
            return done
        for o in out:
            if o.get("wait"):
                append({"event": "waiting", "id": o["id"], "behind": o["behind"], "reason": o["reason"]})
                done.append({"id": o["id"], "platform": o["platform"], "ok": False, "waiting": True, "error": f"not sent yet: {o['reason']}"})
            else:
                append({"event": "refused", "id": o["id"], "reason": o["reason"]})
                done.append({"id": o["id"], "platform": o["platform"], "ok": False, "error": f"not sent: {o['reason']}"})


def record_typed(a, spec: dict, qid: str) -> str:
    """Sid's typed send it for a chat post the cloud will send, as a sid_typed item entry for exactly this post.
    spend_gate refuses it inside a fired run, so a routine can never approve its own post."""
    from tools.shared import spend_gate
    try:
        entry = spend_gate.add_approval(who="sid_typed", words=a.sid_said, scope_type="item", scope_id=a.piece or qid,
                                        budget={}, decision_types=["publish"], expires_when="item_done",
                                        source="post_queue add --runner cloud", spec_hash_=spend_gate.spec_hash(spec))
    except ValueError as exc:
        sys.exit(f"not queued for the cloud: {exc}")
    if not a.piece:
        a.piece = qid   # the entry's scope is this queue id; post_cover checks the piece against it
    return entry["id"]


def c_list(a) -> int:
    rows = [i for i in state().values() if not a.open or i["status"] in ("queued", "sending")]
    print(json.dumps(sorted(rows, key=lambda i: i.get("at", "")), indent=1, ensure_ascii=False))
    return 0


def c_cancel(a) -> int:
    i = state().get(a.id)
    if not i or i["status"] != "queued":
        sys.exit(f"{a.id} is not queued")
    append({"event": "cancelled", "id": a.id, "sid_said": a.sid_said})
    if i.get("series"):   # Sid pulled a held series post: the stop drops the series back to his approval
        from tools.workspace.decisions import series_autonomy
        series_autonomy.stop(i["series"], i["video"], why=a.sid_said, who="agent" if series_autonomy.fired() else "sid_typed", queue_id=a.id)
    print(json.dumps({"ok": True, "cancelled": a.id}))
    return 0


def c_run_due(a) -> int:
    if getattr(a, "dry_run", False):
        return _dry_run()
    lock_path = _lock_path()
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({"ok": True, "due": 0, "results": [], "skipped": "another run-due is sending; nothing done"}))
            return 0
        return _run_due_locked()


def _trial(*args: str) -> dict:
    out = subprocess.run([sys.executable, "-m", TRIAL_HOOKS, *args], capture_output=True, text=True, env=checkout_python_env())
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": (out.stderr or out.stdout).strip()[-300:]}


def resolve_held(i: dict, at: datetime.datetime) -> tuple[dict, str] | None:
    """A held post's spec with the winning hook's master once it may go out, else None."""
    if datetime.datetime.fromisoformat(i["at"]) > at:
        return None
    w = _trial("winner", i["after_hook_test"])
    if w.get("decided") and w.get("winner") in i["variant_masters"]:
        return dict(i["spec"], master=i["variant_masters"][w["winner"]]), f"hook test {i['after_hook_test']}: {w['winner']} ({w.get('reason')})"
    if datetime.datetime.fromisoformat(i["latest"]) <= at:
        return i["spec"], f"hook test {i['after_hook_test']} still open at --latest; first choice sent"
    return None


def due_items(items: dict, at: datetime.datetime) -> list[dict]:
    due = []
    for i in items.values():
        if i["status"] != "queued":
            continue
        if i.get("after") and (items.get(i["after"]) or {}).get("status") != "sent":
            continue   # series order: waits for the post before it
        if i.get("after_hook_test"):
            got = resolve_held(i, at)
            if got:
                due.append(dict(i, spec=got[0], hold_note=got[1]))
        elif i.get("reply_to"):
            got = resolve_reply(i, items, at)
            if got:
                due.append(got)
        elif datetime.datetime.fromisoformat(i["at"]) <= at:
            due.append(i)
    return sorted(due, key=lambda i: i["at"])


def _dry_run() -> int:
    """What run-due would do here, sending and writing nothing."""
    here = cloud_posting.where()
    items = state()
    rows, would_send, last = [], set(), last_sends()
    for i in due_items(items, now()):
        row = {"id": i["id"], "platform": i["spec"]["platform"], "runner": cloud_posting.runner_of(i)}
        if row["runner"] != here:
            rows.append({**row, "would": f"leave it: the {row['runner']} sends it"})
            continue
        late = late_reason(i, items, now())
        if late:
            rows.append({**row, "would": "hold as late", "reason": late})
            continue
        pace = pace_reason(i, would_send, last, now())
        if pace:
            rows.append({**row, "would": "wait (paced)", "reason": pace})
            continue
        why = cloud_posting.cloud_refusal(i, items, cover) if here == "cloud" else (cover(i) if i.get("approval") else None)
        if why:
            rows.append({**row, "would": "refuse", "reason": why})
            continue
        blk = series_block(i)
        if blk:
            rows.append({**row, "would": blk["action"], "reason": blk["reason"]})
            continue
        if here == "cloud":
            ok, note = cloud_posting.stage_media(i, _projects_dir())
            if not ok:
                rows.append({**row, "would": "wait", "reason": note})
                continue
        out = subprocess.run([sys.executable, "-m", SENDER, "plan", *argv(i["spec"])], capture_output=True, text=True, env=checkout_python_env())
        rows.append({**row, "would": "send" if out.returncode == 0 else "fail the plan check",
                     **({} if out.returncode == 0 else {"reason": (out.stderr or out.stdout).strip()[-300:]})})
        if out.returncode == 0 and not i.get("reply_to"):
            would_send.add(row["platform"])
    due_ids = {r["id"] for r in rows}
    gone = {o["id"]: o["reason"] for o in orphan_replies(items, here)}
    for i in items.values():   # #74: replies still waiting on their post, or that will be refused
        if i.get("status") == "queued" and i.get("reply_to") and i["id"] not in due_ids:
            parent = items.get(i["reply_to"]) or {}
            rows.append({"id": i["id"], "platform": "x", "runner": cloud_posting.runner_of(i), "reply_to": i["reply_to"],
                         **({"would": "refuse", "reason": gone[i["id"]]} if i["id"] in gone else
                            {"would": "wait", "reason": f"its post {i['reply_to']} is {parent.get('status')}; the reply goes "
                             f"{i.get('reply_delay_min') or 60} minutes after that post is sent, and not before {i['at']}"})})
    print(json.dumps({"ok": True, "dry_run": True, "where": here, "due": len(due_ids), "results": rows}, ensure_ascii=False))
    return 0


def attach_offer(i: dict, res: dict) -> dict:
    """Attach a just-sent post to its approved DM offer (tools.posting.platforms.instagram.comment_dm offer attach)."""
    plat, url = i["spec"]["platform"], res.get("url") or ""
    pid = res.get("platform_id") or res.get("media_id")
    if not pid and plat == "x":
        pid = url.rstrip("/").rsplit("/status/", 1)[-1] if "/status/" in url else None
    if not pid and plat == "instagram" and url:   # the send logs the container id; the offer needs the live media id
        try:
            from tools.posting.platforms.instagram import client as ig
            pid = (ig.find_media(url) or {}).get("id")
        except Exception as e:  # attach by hand rather than fail the queue run
            return {"ok": False, "error": f"instagram media id lookup failed: {str(e)[:160]}"}
    if not pid:
        return {"ok": False, "error": f"no {plat} post id in the send result; attach by hand"}
    r = subprocess.run([sys.executable, "-m", "tools.posting.platforms.instagram.comment_dm", "offer", "attach", i["dm_offer"],
                        "--platform", plat, "--post", pid], capture_output=True, text=True, env=checkout_python_env())
    return {"ok": r.returncode == 0, "offer": i["dm_offer"], "post": pid, "output": (r.stdout or r.stderr).strip()[-300:]}


def _send(i: dict) -> dict:
    out = subprocess.run([sys.executable, "-m", SENDER, "send", *argv(i["spec"]), "--send-it", i["sid_said"]], capture_output=True, text=True, env=checkout_python_env())
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": (out.stderr or out.stdout).strip()[-400:]}


def _release_paths(spec: dict) -> list[Path]:
    """What post_content's release record writes in git: the registry and its history (the Release JSON beside the
    master is force-added separately)."""
    reg_dir = _registry_dir()
    return [reg_dir / "releases.yaml", reg_dir / "history.jsonl"]


def _run_due_cloud() -> int:
    """The cloud's run-due: its own posts only, each on a recorded send it, claimed through git before it is sent."""
    queue = _queue_path()
    projects = _projects_dir()
    repo = queue.parent
    ok, why = cloud_posting.sync(repo)
    if not ok:
        print(json.dumps({"ok": False, "where": "cloud", "error": f"couldn't fetch the queue, nothing sent: {why}"}))
        return 1
    state_, pushed = cloud_posting.commit_push(repo, [queue], "Post queue: posts queued in the cloud")
    if state_ in ("lost", "error"):
        print(json.dumps({"ok": False, "where": "cloud", "error": f"couldn't push the queue, nothing sent: {pushed or state_}"}))
        return 1
    orphans = drop_orphan_replies("cloud")   # #74: a reply whose post never went out
    if orphans:
        cloud_posting.commit_push(repo, [queue], "Post queue: replies whose post never went out refused")
    items = state()
    trial = _trial("tick") if any(i.get("hook_test") or i.get("after_hook_test") for i in items.values() if cloud_posting.runner_of(i) == "cloud") else None
    done, waiting, other, late, paced, sent_now, last = list(orphans), [], 0, [], [], set(), last_sends()
    for i in due_items(items, now()):
        if cloud_posting.runner_of(i) != "cloud":
            other += 1
            continue
        why = cloud_posting.cloud_refusal(i, items, cover) or ("a series post is sent from the Mac" if i.get("series") else None) \
            or duplicate_of(i, state(), now())
        if why:
            append({"event": "refused", "id": i["id"], "reason": why, "where": "cloud"})
            cloud_posting.commit_push(repo, [queue], f"Post queue: {i['id']} refused")
            done.append({"id": i["id"], "platform": i["spec"]["platform"], "ok": False, "error": f"not sent: {why}"})
            continue
        why = late_reason(i, state(), now())
        if why:   # decision 1 (b): never sent automatically; Sid re-queues with new dates
            append({"event": "late", "id": i["id"], "reason": why, "where": "cloud"})
            cloud_posting.commit_push(repo, [queue], f"Post queue: {i['id']} late, held for Sid")
            late.append({"id": i["id"], "platform": i["spec"]["platform"], "video": i["spec"].get("project"), "at": i["at"], "reason": why})
            continue
        why = pace_reason(i, sent_now, last, now())
        if why:   # stays queued; a later run sends it
            paced.append({"id": i["id"], "platform": i["spec"]["platform"], "reason": why})
            continue
        ready, note = cloud_posting.stage_media(i, projects)
        if not ready:
            waiting.append({"id": i["id"], "platform": i["spec"]["platform"], "reason": note})
            continue
        claimed = None
        for _ in range(2):   # one retry after losing a push race
            items = state()
            if items[i["id"]]["status"] != "queued":
                break
            append({"event": "sending", "id": i["id"], "where": "cloud", **({"spec": i["spec"], "note": i["hold_note"]} if i.get("hold_note") else {})})
            claimed, detail = cloud_posting.commit_push(repo, [queue], f"Post queue: sending {i['id']} ({i['spec']['platform']})")
            if claimed != "lost":
                break
        if claimed != "pushed":
            done.append({"id": i["id"], "platform": i["spec"]["platform"], "ok": False,
                         "error": "not sent: another run claimed it" if claimed in (None, "lost") else f"not sent: claim failed ({detail})"})
            continue
        if not i.get("reply_to"):
            sent_now.add(i["spec"]["platform"])
        res = _send(i)
        append({"event": "sent" if res.get("ok") else "failed", "id": i["id"], "result": res, "where": "cloud"})
        pushed, detail = cloud_posting.commit_push(repo, [queue, *_release_paths(i["spec"])],
                                                   f"Post queue: {'sent' if res.get('ok') else 'failed'} {i['id']} ({i['spec']['platform']})",
                                                   force=cloud_posting.release_receipts(projects / i["spec"]["project"]))
        done.append({"id": i["id"], "platform": i["spec"]["platform"], "ok": bool(res.get("ok")), "url": res.get("url"),
                     "error": res.get("error"), "recorded": res.get("recorded"), "pushed": pushed, **({"push_error": detail} if pushed == "error" else {})})
    held = drop_broken_chain("cloud")   # a part refused or late in this run holds its later parts now, not next hour
    if held:
        cloud_posting.commit_push(repo, [queue], "Post queue: chain parts held behind a post that won't go out")
        done += held
    stuck = [x["id"] for x in state().values() if x["status"] == "sending"]
    chains = stopped_chains(done)
    print(json.dumps({"ok": True, "where": "cloud", "due": len(done) + len(waiting) + len(late) + len(paced), "results": done,
                      "waiting": waiting, "left_for_mac": other, "stuck_sending": stuck,
                      **({"late": late} if late else {}), **({"paced": paced} if paced else {}),
                      **({"stopped_chains": chains} if chains else {}),
                      **({"hook_tests": trial} if trial else {})}, ensure_ascii=False))
    return 0


def _run_due_locked() -> int:
    if cloud_posting.where() == "cloud":
        return _run_due_cloud()
    orphans = drop_orphan_replies("mac")   # #74: a reply whose post never went out
    items = state()
    trial = _trial("tick") if any(i["status"] == "queued" and i.get("after_hook_test") for i in items.values()) \
        or any(i.get("hook_test") for i in items.values()) else None
    due = [i for i in due_items(items, now()) if cloud_posting.runner_of(i) == "mac"]   # a cloud post is the cloud's
    stuck = [i["id"] for i in items.values() if i["status"] == "sending"]
    done, late, paced, sent_now, last = list(orphans), [], [], set(), last_sends()
    for i in due:
        blk = series_block(i)
        if blk:   # a series post: the hold, Sid's stop and the gate are checked again right before sending
            if blk["action"] == "wait":
                continue
            append({"event": "cancelled" if blk["action"] == "cancel" else "refused", "id": i["id"], "reason": blk["reason"]})
            done.append({"id": i["id"], "platform": i["spec"]["platform"], "ok": False, "error": f"not sent: {blk['reason']}"})
            continue
        why = late_reason(i, items, now())
        if why:   # decision 1 (b), 2026-12-10: over 6 h late is never sent automatically; Sid re-queues with new dates
            append({"event": "late", "id": i["id"], "reason": why})
            late.append({"id": i["id"], "platform": i["spec"]["platform"], "video": i["spec"].get("project"), "at": i["at"], "reason": why})
            continue
        if i.get("series"):   # its authority is the live standing OK, whatever words the queue line carries
            from tools.workspace.decisions import series_autonomy
            ok = series_autonomy.standing_ok(i["series"], i["video"])
            i = dict(i, sid_said=f"[standing OK {ok['id']} for {i['series']}] {ok['words']}")
        if i.get("approval"):   # posts queued before #40 carry none and keep their recorded words
            why = cover(i)
            if why:   # withdrawn or lapsed since it was queued: never sent
                append({"event": "refused", "id": i["id"], "reason": why})
                done.append({"id": i["id"], "platform": i["spec"]["platform"], "ok": False, "error": f"not sent: {why}"})
                continue
        dup = duplicate_of(i, state(), now())   # re-read: a post sent earlier in this run counts
        if dup:
            append({"event": "refused", "id": i["id"], "reason": dup})
            done.append({"id": i["id"], "platform": i["spec"]["platform"], "ok": False, "error": f"not sent: {dup}"})
            continue
        pace = pace_reason(i, sent_now, last, now())
        if pace:   # stays queued, nothing logged; a later run sends it
            paced.append({"id": i["id"], "platform": i["spec"]["platform"], "reason": pace})
            continue
        if not i.get("reply_to"):
            sent_now.add(i["spec"]["platform"])
        append({"event": "sending", "id": i["id"], **({"spec": i["spec"], "note": i["hold_note"]} if i.get("hold_note") else {})})   # claim first: a crash after this never resends
        res = _send(i)
        offer = attach_offer(i, res) if res.get("ok") and i.get("dm_offer") else None
        append({"event": "sent" if res.get("ok") else "failed", "id": i["id"], "result": res, **({"dm_offer_attach": offer} if offer else {})})
        done.append({"id": i["id"], "platform": i["spec"]["platform"], "ok": bool(res.get("ok")), "url": res.get("url"), "error": res.get("error")})
    done += drop_broken_chain("mac")   # a part refused or late in this run holds its later parts now, not next hour
    chains = stopped_chains(done)
    print(json.dumps({"ok": True, "due": len(due), "results": done, "stuck_sending": stuck,
                      **({"late": late} if late else {}), **({"paced": paced} if paced else {}),
                      **({"stopped_chains": chains} if chains else {}),
                      **({"hook_tests": trial} if trial else {})}, ensure_ascii=False))
    return 0


def stopped_chains(done: list[dict]) -> list[dict]:
    """One line per failed post that just stopped a chain, with every later post it held. 2026-12-03 to 12-10: one
    YouTube failure held eight agents-series Shorts, and Instagram and X chains stopped the same way; each held post
    was only a quiet `refused` line, so nobody re-queued for a week. The hourly task pings each of these once."""
    items = state()

    def held(i: dict) -> bool:   # refused, or waiting, only because the part before it never went out
        if i.get("status") == "queued" and i.get("waiting_on"):
            return True
        return i.get("status") == "refused" and str((i.get("last") or {}).get("reason") or "").startswith("held until")

    def root(qid: str) -> str:   # the first part up the chain that stopped for its own reason (failed, late, refused...)
        seen = set()
        while qid in items and (items[qid].get("after") or items[qid].get("reply_to")) and held(items[qid]) and qid not in seen:
            seen.add(qid)
            qid = items[qid].get("after") or items[qid]["reply_to"]
        return qid

    def below(qid: str) -> list[str]:   # every queued part and reply further down the chain (they wait too)
        out, todo = [], [qid]
        while todo:
            cur = todo.pop(0)
            for j in items.values():
                if j.get("status") == "queued" and cur in (j.get("after"), j.get("reply_to")) and j["id"] not in out:
                    out.append(j["id"])
                    todo.append(j["id"])
        return out
    groups: dict[str, list[str]] = {}
    for d in done:
        if "held until" in (d.get("error") or ""):
            groups.setdefault(root(d["id"]), []).append(d["id"])
    out = []
    for r, held in groups.items():
        held = list(dict.fromkeys(held + below(r)))
        i = items.get(r) or {}
        err = ((i.get("last") or {}).get("result") or {}).get("error") or (i.get("last") or {}).get("reason") or ""
        out.append({"failed": r, "platform": (i.get("spec") or {}).get("platform"),
                    "video": (i.get("spec") or {}).get("project"), "status": i.get("status"),
                    "error": str(err)[:300], "held": held,
                    "fix": (f"fix the cause, then re-queue {r} with `add --replaces {r}` (Sid's OK); the {len(held)} after it follow"
                            if i.get("status") in WAIT_BEHIND else f"re-queue {r} and the {len(held)} held after it (Sid's OK)")})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("add"); s.add_argument("--spec", required=True); s.add_argument("--at"); s.add_argument("--sid-said", help="Sid's words (required unless --series)")
    s.add_argument("--piece"); s.add_argument("--source", choices=["chat", "studio", "studio-slate", "studio-artifact"], default="chat")
    s.add_argument("--approval", help="the approval ledger entry that covers this post (required for Studio posts)")
    s.add_argument("--slate-date"); s.add_argument("--slate-time", help="with a slate approval: the post's date and time as approved")
    s.add_argument("--hook-test", help="this post is one hook of a hook test (an Instagram Trial Reel)"); s.add_argument("--variant")
    s.add_argument("--after-hook-test", help="hold this post until the hook test is decided, then send the winner's master")
    s.add_argument("--variant-masters", help='JSON {"H1": "exports/master/a.mp4", ...} for --after-hook-test')
    s.add_argument("--latest", help="with --after-hook-test: send the first choice by this time if the test is still open")
    s.add_argument("--runner", choices=list(cloud_posting.RUNNERS), help="which side sends it (default: where this runs); a cloud post needs a recorded send it")
    s.add_argument("--series", help="queue through this series' autonomy gate (#73) instead of a per-video send it")
    s.add_argument("--video", help="with --series: the video this post is")
    s.add_argument("--reply-to", help="X: queue this caption as a self-reply under that queued X post (its queue id), sent after it (#74)")
    s.add_argument("--reply-delay", type=int, default=60, help="with --reply-to: minutes after the post is sent (default 60)")
    s.add_argument("--dm-offer", help="the approved comment-to-DM offer id (dm-offer.md) to attach this post to once it is live")
    s.add_argument("--after", help="hold this post until that queued post (its queue id) is sent; it waits while that post is failed or late")
    s.add_argument("--replaces", help="re-queue a failed, refused, late or cancelled post: what waited on it follows this one, moved by as much")
    s = sp.add_parser("list"); s.add_argument("--open", action="store_true")
    s = sp.add_parser("cancel"); s.add_argument("id"); s.add_argument("--sid-said", required=True)
    s = sp.add_parser("run-due"); s.add_argument("--dry-run", action="store_true", help="plan each due post here; send and write nothing")
    a = ap.parse_args(argv)
    return {"add": c_add, "list": c_list, "cancel": c_cancel, "run-due": c_run_due}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
