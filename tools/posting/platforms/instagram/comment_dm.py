"""Comment to DM: manage keyword DM rules on a self-hosted comment-to-dm Cloudflare Worker from the agent.

The Worker (forked from CharanMN7/ig-comment-dm) watches comments and DMs anyone whose comment contains a rule's keyword.
Its /api/agent JSON API takes the admin form's fields and runs the same checks, so a rule this script saves is one the
admin page would accept.

Token: the Worker's AGENT_API_TOKEN (IGDM_AGENT_API_TOKEN in the environment, or the macOS login Keychain item
"ig-comment-dm:AGENT_API_TOKEN"). Never printed.

    python3 -m tools.posting.platforms.instagram.comment_dm status
    python3 -m tools.posting.platforms.instagram.comment_dm media
    python3 -m tools.posting.platforms.instagram.comment_dm rules
    python3 -m tools.posting.platforms.instagram.comment_dm comments <media id>   # newest comments on a post
    python3 -m tools.posting.platforms.instagram.comment_dm add --label "Guide" --keyword guide \\
        --dm "Hey {username}! Here's the guide 👇 https://..." --reply "Check your DMs 📩" [--media <id>] [--any-comment]
        [--button "Send me the guide" --opener "Hey {username}! Tap below and I'll send it."]
    python3 -m tools.posting.platforms.instagram.comment_dm subscribe   # re-subscribe to comments + button taps

With --button, the first DM is --opener with one button; the tap sends --dm (the link). Without it, --dm goes
straight out (Instagram then shows the link's preview card above the text).
    python3 -m tools.posting.platforms.instagram.comment_dm update <id> (same flags as add)
    python3 -m tools.posting.platforms.instagram.comment_dm pause|resume|delete <id>
    python3 -m tools.posting.platforms.instagram.comment_dm test "can I get the guide" [--media <id>]  # dry run

A rule sends real DMs to real people once saved and active: add or resume one only with Sid's OK for that offer.

DM offers (one per video, across Instagram, X and YouTube; issues #33, #34, #57). The master copy of what Sid approved
is the ```json block in the video's `<project>/publish/social/dm-offer.md` (slug, label, link, keywords, wording per
platform, ends_at, ask_email, email_prompt); the Worker holds what happens. `offer push` makes the Worker match the file:
    python3 -m tools.posting.platforms.instagram.comment_dm offers                      # every offer, approval state
    python3 -m tools.posting.platforms.instagram.comment_dm offer diff <dm-offer.md>  # drift, changes nothing
    python3 -m tools.posting.platforms.instagram.comment_dm offer push <dm-offer.md> [--approved "<Sid's words>"]
    python3 -m tools.posting.platforms.instagram.comment_dm offer approve <id> --note "<Sid's words>"
    python3 -m tools.posting.platforms.instagram.comment_dm offer on|pause|end <id>
    python3 -m tools.posting.platforms.instagram.comment_dm offer attach <id> --platform instagram|x|youtube --post <id>
    python3 -m tools.posting.platforms.instagram.comment_dm contacts                    # counts only
    python3 -m tools.posting.platforms.instagram.comment_dm contacts export <out.csv>   # consented emails, for Substack
    python3 -m tools.posting.platforms.instagram.comment_dm contacts stop|delete --platform <p> --id <platform user id>
A live offer refuses a wording, link or keyword change without --approved; the old wording keeps running until then.
Sid's OK is also kept in the approval ledger (tools/shared/spend_gate.py, decision type dm_offer, the offer's
fingerprint as spec_hash; tools/posting/shared/dm_offer.py): `--approved` / `approve --note` record it there first, and
`on` and `attach` refuse an offer the ledger doesn't cover. `push` refuses a file that breaks Sid's DM rules (no
"Reply STOP" line, real link, 3+ letter keywords). An offer the Worker approved before the ledger existed is carried
over with `offer adopt <dm-offer.md>` (its approval note, quoted; only when the file matches the Worker exactly).
    python3 -m tools.posting.platforms.instagram.comment_dm --dry-run offer ...   # print every write, send none
Contact data never goes into git, issues or chat: export files belong outside the repo.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

from tools.posting.shared import dm_offer

def _default_base_url() -> str:
    env = os.environ.get("IGDM_BASE_URL", "").strip()
    if env:
        return env
    from tools.shared.workspace_layout import creator_profile, is_split_mode
    return "" if is_split_mode() else str(creator_profile().get("comment_dm_base_url") or "")


BASE_URL = _default_base_url()
KEYCHAIN_SERVICE = "ig-comment-dm:AGENT_API_TOKEN"
DRY_RUN = os.environ.get("IGDM_DRY_RUN", "") == "1"


class CommentDMError(RuntimeError):
    pass


def token() -> str:
    t = os.environ.get("IGDM_AGENT_API_TOKEN", "").strip()
    if t:
        return t
    try:
        out = subprocess.run(["security", "find-generic-password", "-a", os.environ.get("USER", ""), "-s",
                              KEYCHAIN_SERVICE, "-w"], capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        raise CommentDMError(f"No agent API token: Keychain item '{KEYCHAIN_SERVICE}' is missing. Generate one, "
                             "`wrangler secret put AGENT_API_TOKEN` in ~/Desktop/ig-comment-dm, and store the same "
                             "value in that Keychain item.") from None


def call(method: str, path: str, body: dict | None = None) -> dict:
    if DRY_RUN and method != "GET":
        print(f"[dry run] {method} /api/agent{path} " + json.dumps(body or {}, ensure_ascii=False))
        return {"dry_run": True}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE_URL}/api/agent{path}", data=data, method=method, headers={
        "Authorization": f"Bearer {token()}", "Content-Type": "application/json",
        "User-Agent": "content-agent-comment-dm/1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:500]
        try:
            detail = json.loads(detail).get("error", detail)
        except ValueError:
            pass
        raise CommentDMError(f"{method} {path} -> HTTP {e.code}: {detail}") from None


def rule_body(a: argparse.Namespace) -> dict:
    body: dict = {"label": a.label, "dm_text": a.dm, "match_mode": a.match_mode}
    if a.any_comment:
        body["match_all"] = True
    else:
        body["keywords"] = a.keyword or []
    if a.exclude:
        body["exclude_keywords"] = a.exclude
    if a.reply:
        body["public_replies"] = a.reply
    if a.media:
        body["media_id"] = a.media
    if getattr(a, "no_button", False):
        body["clear_button"] = True
    elif a.button or a.opener:
        body["button_text"], body["opener_text"] = a.button or "", a.opener or ""
    return body


def show_rule(r: dict) -> str:
    kws = "every comment" if r.get("match_all") else ", ".join(json.loads(r.get("keywords") or "[]"))
    where = f"post {r['media_id']}" if r.get("media_id") else "all posts"
    state = "ACTIVE" if r.get("active") else "paused"
    head = f"#{r['id']} [{state}] {r['label']}: {kws} ({where})\n"
    if r.get("button_text"):
        return head + f"    Opener: {r['opener_text']}\n    Button: [{r['button_text']}]\n    On tap: {r['dm_text']}"
    return head + f"    DM: {r['dm_text']}"


OFFER_FIELDS = ("label", "link", "keywords", "wording", "ends_at", "ask_email", "email_prompt")


def load_offer_file(path: str) -> dict:
    """dm-offer.md (the master copy, #34/#64): the offer is its one ```json block; the prose around it is the record."""
    try:
        return dm_offer.load(path)
    except dm_offer.OfferError as e:
        raise CommentDMError(str(e)) from None


def gate(offer: dict) -> dict:
    """The ledger entry covering this exact content, or CommentDMError with what Sid must approve."""
    try:
        return dm_offer.require_approval(offer)
    except dm_offer.OfferError as e:
        raise CommentDMError(str(e)) from None


def record_ok(offer: dict, words: str, source: str) -> dict:
    try:
        return dm_offer.record_approval(offer, words, source=source)
    except (dm_offer.OfferError, ValueError) as e:
        raise CommentDMError(str(e)) from None


def live_offer_for(slug: str) -> dict | None:
    live = [o for o in call("GET", "/offers")["offers"] if o["slug"] == slug and o["status"] != "ended"]
    return live[0] if live else None


def offer_drift(file: dict, live: dict) -> list[str]:
    """Fields where the Worker differs from the approved file. Keywords compare lower-cased, as the Worker stores them."""
    out = []
    for k in OFFER_FIELDS:
        want = file.get(k, False if k == "ask_email" else None)
        have = live.get(k)
        if k == "keywords":
            want = sorted({str(x).strip().lower() for x in want or []})
            have = sorted(have or [])
        if k == "ask_email":
            want, have = bool(want), bool(have)
        if k == "wording":
            want, have = dm_offer.worker_wording(file), have or {}
        if want != have:
            out.append(f"{k}: worker {json.dumps(have, ensure_ascii=False)} -> file {json.dumps(want, ensure_ascii=False)}")
    return out


def show_offer(o: dict) -> str:
    ig = [f"ig rule #{r['id']} post {r['media_id']}{'' if r['active'] else ' (paused)'}" for r in o["legs"]["instagram"]]
    other = [f"{l['platform']} post {l['post_id']}{'' if l['active'] else ' (paused)'}" for l in o["legs"]["x_youtube"]]
    note = f" - {o['status_note']}" if o.get("status_note") else ""
    return (f"offer #{o['id']} [{o['status'].upper()}{note}] {o['label']} ({o['slug']})\n"
            f"    keywords: {', '.join(o['keywords'])}   link: {o['link']}   approval: {o['approval']}\n"
            f"    platforms worded: {', '.join(o['wording']) or 'none'}   email step: {'on' if o['ask_email'] else 'off'}\n"
            f"    legs: {'; '.join(ig + other) or 'none attached'}")


def get_offer(oid: int) -> dict:
    found = [o for o in call("GET", "/offers")["offers"] if o["id"] == oid]
    if not found:
        raise CommentDMError(f"no offer #{oid} on the Worker")
    return found[0]


def pause_offer(oid: int, note: str | None = None) -> dict:
    """Pause the offer across all attached platforms without changing its approval or legs."""
    return call("POST", f"/offers/{oid}/status", {"status": "paused", **({"note": note} if note else {})}).get("offer") or {}


def offer_cmd(a: argparse.Namespace) -> None:
    if a.action in ("diff", "push", "adopt"):
        file = load_offer_file(a.target)
        live = live_offer_for(file["slug"])
        if a.action == "adopt":
            adopt(a.target, file, live)
            return
        if a.action == "push":
            bad = dm_offer.problems(file)
            if bad:
                raise CommentDMError("refused, fix the file first: " + "; ".join(bad))
            if a.approved:
                entry = record_ok(file, a.approved, f"comment_dm offer push {a.target}")
                print(f"ledger: recorded {entry['id']} for {file['slug']}")
        if live is None:
            if a.action == "diff":
                print(f"no live offer for {file['slug']}: `push` creates it (paused, unapproved)")
                return
            body = {k: file[k] for k in ("slug", *OFFER_FIELDS) if k in file and file[k] is not None}
            body["wording"] = dm_offer.worker_wording(file)
            made = call("POST", "/offers", body).get("offer")
            if a.approved and made:
                made = call("POST", f"/offers/{made['id']}/approve", {"note": a.approved}).get("offer")
            print("created " + show_offer(made) if made else "created (dry run)")
            return
        drift = offer_drift(file, live)
        if a.action == "diff" or not drift:
            print("\n".join(drift) if drift else f"offer #{live['id']} matches {a.target}")
            if a.action == "diff":
                print(f"ledger: {dm_offer.approval_state(file)}")
            return
        body = {k: file.get(k) for k in OFFER_FIELDS if k in file}
        body["wording"] = dm_offer.worker_wording(file)
        if a.approved:
            body.update(approved=True, approval_note=a.approved)
        made = call("PUT", f"/offers/{live['id']}", body).get("offer")
        print("updated " + show_offer(made) if made else "updated (dry run)")
        return
    oid = int(a.target)
    if a.action == "approve":
        if not a.note:
            raise CommentDMError("approve needs --note with Sid's OK in his words.")
        entry = record_ok(get_offer(oid), a.note, f"comment_dm offer approve {oid}")
        print(f"ledger: recorded {entry['id']}")
        made = call("POST", f"/offers/{oid}/approve", {"note": a.note}).get("offer")
        print(show_offer(made) if made else "approved (dry run)")
    elif a.action in ("on", "attach"):
        live = get_offer(oid)
        entry = gate(live)
        if live.get("approval") != "approved":
            raise CommentDMError(f"offer #{oid}: the ledger has Sid's OK ({entry['id']}) but the Worker shows "
                                 f"'{live.get('approval')}'; run `offer approve {oid} --note \"<his words>\"` first")
        if a.action == "on":
            made = call("POST", f"/offers/{oid}/status", {"status": "active", **({"note": a.note} if a.note else {})})
            print(show_offer(made["offer"]) if made.get("offer") else "on (dry run)")
        else:
            if not (a.platform and a.post):
                raise CommentDMError("attach needs --platform and --post.")
            r = call("POST", f"/offers/{oid}/attach", {"platform": a.platform, "post_id": a.post})
            if r.get("offer"):
                print(show_offer(r["offer"]) + (f"\n    new rule #{r['rule_id']}" if r.get("rule_id")
                                               else f"\n    new leg #{r.get('leg_id')}"))
    elif a.action == "pause":
        paused = pause_offer(oid, a.note)
        print(show_offer(paused) if paused else "pause (dry run)")
    elif a.action == "end":
        made = call("POST", f"/offers/{oid}/status", {"status": "ended", **({"note": a.note} if a.note else {})})
        print(show_offer(made["offer"]) if made.get("offer") else f"{a.action} (dry run)")


def adopt(path: str, file: dict, live: dict | None) -> None:
    """#65: carry an approval the Worker recorded before the ledger existed into the ledger, quoting it. Writes only
    the ledger; refuses unless the file matches the Worker exactly and the Worker's approval is of this content."""
    if live is None:
        raise CommentDMError(f"no live offer for {file['slug']} to adopt")
    drift = offer_drift(file, live)
    if drift:
        raise CommentDMError("the file differs from the Worker; fix the file to the Worker's wording first:\n  "
                             + "\n  ".join(drift))
    if dm_offer.approval_for(file):
        print(f"ledger already covers {file['slug']}")
        return
    if not live.get("approved_fingerprint") or live["approved_fingerprint"] != dm_offer.fingerprint(file):
        raise CommentDMError(f"offer #{live['id']}'s Worker approval isn't of this content; it needs Sid's OK")
    note = (live.get("approved_note") or "").strip()
    if not note:
        raise CommentDMError(f"offer #{live['id']} has no approval note to carry over; it needs Sid's OK")
    import datetime as dt
    from zoneinfo import ZoneInfo
    when = dt.datetime.fromtimestamp(live.get("approved_at") or 0, ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")
    entry = record_ok(file, note, f"carried over from Worker offer #{live['id']} approval of {when} (#65)")
    print(f"ledger: recorded {entry['id']} for {file['slug']} (Worker approval of {when}, quoted)")


def contacts_cmd(a: argparse.Namespace) -> None:
    if a.action is None:
        print(json.dumps(call("GET", "/contacts/summary"), indent=2))
    elif a.action == "export":
        if not a.out:
            raise CommentDMError("export needs an output path (keep it outside the repo).")
        req = urllib.request.Request(f"{BASE_URL}/api/agent/contacts/export.csv", headers={
            "Authorization": f"Bearer {token()}", "User-Agent": "content-agent-comment-dm/1"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        with open(a.out, "wb") as f:
            f.write(data)
        print(f"wrote {max(0, data.count(b'\n') - 1)} emails to {a.out}")
    else:
        if not (a.platform and a.id):
            raise CommentDMError(f"{a.action} needs --platform and --id.")
        r = call("POST", f"/contacts/{a.action}", {"platform": a.platform, "platform_user_id": a.id})
        print(json.dumps(r))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="comment_dm", description=__doc__.split("\n\n")[0])
    p.add_argument("--dry-run", action="store_true", help="print every write to the Worker instead of sending it")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="connected account, recent webhooks and sends")
    sub.add_parser("media", help="recent posts and reels with their ids")
    sub.add_parser("rules", help="list rules")
    sub.add_parser("subscribe", help="re-subscribe the account to comments and button taps")
    sub.add_parser("comments", help="newest comments on one post").add_argument("media")
    for name in ("add", "update"):
        s = sub.add_parser(name)
        if name == "update":
            s.add_argument("id", type=int)
        s.add_argument("--label", required=True)
        s.add_argument("--keyword", action="append", help="repeat for several keywords")
        s.add_argument("--dm", required=True, help="DM text; {username} is filled in")
        s.add_argument("--reply", action="append", help="public reply; repeat to rotate several")
        s.add_argument("--media", help="post/reel id from `media`; omit for all posts")
        s.add_argument("--exclude", action="append", help="exclusion word; repeat for several")
        s.add_argument("--match-mode", choices=["word", "contains"], default="word")
        s.add_argument("--any-comment", action="store_true", help="every comment on --media gets the DM")
        s.add_argument("--button", help="button label (max 20 chars); the tap sends --dm")
        s.add_argument("--opener", help="first DM text shown with the button")
        if name == "update":
            s.add_argument("--no-button", action="store_true", help="drop the button; --dm goes straight out (an update "
                           "without button flags keeps the rule's button)")
    for name in ("pause", "resume", "delete"):
        sub.add_parser(name).add_argument("id", type=int)
    t = sub.add_parser("test", help="dry run: which rule a comment fires")
    t.add_argument("text")
    t.add_argument("--media", help="post/reel id the comment is on (needed for post-only rules)")
    sub.add_parser("offers", help="every DM offer with its approval state and legs")
    o = sub.add_parser("offer", help="manage one DM offer")
    o.add_argument("action", choices=["diff", "push", "adopt", "approve", "on", "pause", "end", "attach"])
    o.add_argument("target", help="dm-offer.md path (diff, push, adopt) or offer id")
    o.add_argument("--approved", help="push: Sid's OK in his words, for a new or changed live offer")
    o.add_argument("--note", help="approve: Sid's OK in his words; pause/end: why")
    o.add_argument("--platform", choices=["instagram", "x", "youtube"])
    o.add_argument("--post", help="attach: the post id on that platform")
    c = sub.add_parser("contacts", help="contact counts, the Substack export, stop and delete")
    c.add_argument("action", nargs="?", choices=["export", "stop", "delete"])
    c.add_argument("out", nargs="?", help="export: output CSV path")
    c.add_argument("--platform", choices=["instagram", "x", "youtube"])
    c.add_argument("--id", help="the person's id on that platform")
    a = p.parse_args(argv)
    global DRY_RUN
    DRY_RUN = DRY_RUN or a.dry_run

    try:
        if a.cmd == "status":
            print(json.dumps(call("GET", "/status"), indent=2, ensure_ascii=False))
        elif a.cmd == "media":
            for m in call("GET", "/media")["media"]:
                print(f"{m['id']}  {m['label'][:110]}")
        elif a.cmd == "subscribe":
            print(json.dumps(call("POST", "/subscribe"), indent=2))
        elif a.cmd == "comments":
            for x in call("GET", f"/comments?media_id={urllib.parse.quote(a.media)}")["comments"]:
                who = "@" + (x.get("username") or "?") + (" (you, skipped)" if x.get("self") else "")
                print(f"{x.get('timestamp', '')}  {who}: {x.get('text', '')}")
        elif a.cmd == "rules":
            rules = call("GET", "/rules")["rules"]
            print("\n".join(show_rule(r) for r in rules) or "no rules")
        elif a.cmd == "add":
            print("saved " + show_rule(call("POST", "/rules", rule_body(a))["rule"]))
        elif a.cmd == "update":
            print("updated " + show_rule(call("PUT", f"/rules/{a.id}", rule_body(a))["rule"]))
        elif a.cmd in ("pause", "resume"):
            r = call("POST", f"/rules/{a.id}/active", {"active": a.cmd == "resume"})["rule"]
            print(show_rule(r))
        elif a.cmd == "delete":
            call("DELETE", f"/rules/{a.id}")
            print(f"deleted #{a.id}")
        elif a.cmd == "offers":
            print("\n".join(show_offer(x) for x in call("GET", "/offers")["offers"]) or "no offers")
        elif a.cmd == "offer":
            offer_cmd(a)
        elif a.cmd == "contacts":
            contacts_cmd(a)
        elif a.cmd == "test":
            r = call("POST", "/test", {"text": a.text, **({"media_id": a.media} if a.media else {})})
            m = r.get("match")
            print(f"fires #{m['rule_id']} {m['label']}" if m else "no rule fires")
            for x in r.get("also", []):
                print(f"  also matches #{x['rule_id']} {x['label']}")
    except CommentDMError as e:
        print(f"comment_dm: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# ---------------------------------------------------------------------------
# Portable Comment-to-DM wrappers (used by `cs dm status|offers|plan|apply`)
# ---------------------------------------------------------------------------


def _dm_utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _dm_url(ctx) -> str:
    from tools.shared.http_safety import validate_companion_https_url

    override = getattr(ctx, "base_urls", {}).get("comment-dm")
    if override and override.strip():
        return validate_companion_https_url(override, "IGDM_BASE_URL")
    val = ctx.get_key("IGDM_BASE_URL")
    if val:
        return validate_companion_https_url(val, "IGDM_BASE_URL")
    return validate_companion_https_url(ctx.require_key("IGDM_BASE_URL", provider_hint="comment-dm"), "IGDM_BASE_URL")


def _dm_headers(ctx) -> dict[str, str]:
    token_val = ctx.require_key("IGDM_AGENT_API_TOKEN", provider_hint="comment-dm")
    return {"Accept": "application/json", "Authorization": f"Bearer {token_val}"}


def dm_status(ctx, *, http_fn=None) -> dict:
    """Verify `IGDM_AGENT_API_TOKEN` and fetch Worker status + rule inventory."""
    from tools.shared.http_safety import http_request

    req_fn = http_fn or http_request
    base_url = _dm_url(ctx)
    headers = _dm_headers(ctx)

    status_resp = req_fn("GET", f"{base_url}/api/agent/status", headers=headers)
    status_data = status_resp.json()

    rules_resp = req_fn("GET", f"{base_url}/api/agent/rules", headers=headers)
    rules_data = rules_resp.json()
    raw_rules = rules_data.get("rules") if isinstance(rules_data, dict) else None
    rules = [r for r in raw_rules if isinstance(r, dict)] if isinstance(raw_rules, list) else []

    return {
        "ok": True,
        "service": "comment-dm",
        "url": base_url,
        "endpoint": "/api/agent/status",
        "status_code": status_resp.status,
        "status": status_data,
        "rules": rules,
        "rule_count": len(rules),
        "data": status_data,
    }


def dm_offers(
    ctx,
    *,
    offer_id: int | None = None,
    status: str | None = None,
    http_fn=None,
) -> dict:
    """List DM offers from `GET /api/agent/offers` or fetch a single offer by id."""
    from tools.shared.http_safety import http_request

    req_fn = http_fn or http_request
    base_url = _dm_url(ctx)
    headers = _dm_headers(ctx)

    if offer_id is not None:
        endpoint = f"/api/agent/offers/{int(offer_id)}"
        resp = req_fn("GET", f"{base_url}{endpoint}", headers=headers)
        data = resp.json()
        offer = data.get("offer") if isinstance(data, dict) else data
        return {
            "ok": True,
            "service": "comment-dm",
            "url": base_url,
            "endpoint": endpoint,
            "status_code": resp.status,
            "offer": offer,
            "data": data,
        }

    endpoint = "/api/agent/offers"
    resp = req_fn("GET", f"{base_url}{endpoint}", headers=headers)
    data = resp.json()
    raw_offers = data.get("offers") if isinstance(data, dict) else None
    offers = [o for o in raw_offers if isinstance(o, dict)] if isinstance(raw_offers, list) else []
    if status:
        wanted_status = status.strip().lower()
        offers = [o for o in offers if str(o.get("status") or "").lower() == wanted_status]

    return {
        "ok": True,
        "service": "comment-dm",
        "url": base_url,
        "endpoint": endpoint,
        "status_code": resp.status,
        "count": len(offers),
        "offers": offers,
        "data": data,
    }


def dm_plan(
    ctx,
    *,
    post_id: str,
    keyword: str,
    dm_text: str,
    reply_text: str | None = None,
    label: str | None = None,
    match_mode: str = "contains",
    project_id: str | None = None,
    keywords: list[str] | tuple[str, ...] | None = None,
    public_replies: list[str] | tuple[str, ...] | None = None,
    ig_user_id: str | None = None,
    button_text: str | None = None,
    opener_text: str | None = None,
) -> dict:
    """Validate a Comment-to-DM rule locally and return the `/api/agent/rules` payload."""
    from tools.shared.http_safety import HttpSafetyError

    del ctx
    clean_post_id = post_id.strip() if isinstance(post_id, str) else ""
    if not clean_post_id:
        raise HttpSafetyError("invalid_rule", "post_id", hint="post_id (media_id) must be a non-empty string.")

    raw_keywords: list[str] = []
    if keywords is not None:
        raw_keywords = [str(k).strip() for k in keywords if str(k).strip()]
    elif isinstance(keyword, str):
        raw_keywords = [line.strip() for line in keyword.splitlines() if line.strip()]
    if not raw_keywords:
        raise HttpSafetyError("invalid_rule", "keyword", hint="At least one non-empty keyword is required.")

    clean_match_mode = (match_mode or "contains").strip().lower()
    if clean_match_mode not in ("word", "contains"):
        raise HttpSafetyError("invalid_rule", "match_mode", hint="match_mode must be 'word' or 'contains'.")

    clean_dm_text = dm_text.strip() if isinstance(dm_text, str) else ""
    if not clean_dm_text:
        raise HttpSafetyError("invalid_rule", "dm_text", hint="dm_text must be a non-empty string.")
    if len(clean_dm_text) > 1000:
        raise HttpSafetyError("invalid_rule", "dm_text", hint=f"dm_text must be at most 1000 characters (got {len(clean_dm_text)}).")

    replies: list[str] = []
    if public_replies is not None:
        for item in public_replies:
            clean_item = str(item).strip()
            if not clean_item:
                continue
            if len(clean_item) > 1000:
                raise HttpSafetyError("invalid_rule", "public_replies", hint=f"Each public reply must be at most 1000 characters (got {len(clean_item)}).")
            replies.append(clean_item)
    elif reply_text is not None:
        clean_reply = reply_text.strip()
        if len(clean_reply) > 1000:
            raise HttpSafetyError("invalid_rule", "reply_text", hint=f"reply_text must be at most 1000 characters (got {len(clean_reply)}).")
        if clean_reply:
            replies.append(clean_reply)

    clean_button = button_text.strip() if isinstance(button_text, str) else ""
    clean_opener = opener_text.strip() if isinstance(opener_text, str) else ""
    if bool(clean_button) != bool(clean_opener):
        raise HttpSafetyError("invalid_rule", "button_text", hint="A button DM requires both button_text and opener_text.")
    if clean_button and len(clean_button) > 20:
        raise HttpSafetyError("invalid_rule", "button_text", hint="Instagram buttons hold at most 20 characters.")
    if clean_opener and len(clean_opener) > 640:
        raise HttpSafetyError("invalid_rule", "opener_text", hint="opener_text holds at most 640 characters.")

    clean_label = label.strip() if isinstance(label, str) and label.strip() else ""
    if not clean_label:
        suffix = project_id.strip() if isinstance(project_id, str) and project_id.strip() else clean_post_id
        clean_label = f"{raw_keywords[0]} ({suffix})"

    rule: dict = {
        "label": clean_label,
        "keywords": raw_keywords,
        "match_mode": clean_match_mode,
        "media_id": clean_post_id,
        "dm_text": clean_dm_text,
    }
    if replies:
        rule["public_replies"] = replies
    if isinstance(ig_user_id, str) and ig_user_id.strip():
        rule["ig_user_id"] = ig_user_id.strip()
    if clean_button and clean_opener:
        rule["button_text"] = clean_button
        rule["opener_text"] = clean_opener

    return {
        "ok": True,
        "service": "comment-dm",
        "dry_run": True,
        "valid": True,
        "approval_required": True,
        "flag_to_execute": "--confirm",
        "endpoint": "/api/agent/rules",
        "rule": rule,
    }


def _load_dm_rules_state(path) -> list[dict]:
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        items = raw.get("rules") if isinstance(raw, dict) else None
        return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def dm_apply(
    ctx,
    *,
    post_id: str,
    keyword: str,
    dm_text: str,
    reply_text: str | None = None,
    label: str | None = None,
    match_mode: str = "contains",
    project_id: str | None = None,
    keywords: list[str] | tuple[str, ...] | None = None,
    public_replies: list[str] | tuple[str, ...] | None = None,
    ig_user_id: str | None = None,
    button_text: str | None = None,
    opener_text: str | None = None,
    confirm: bool = False,
    http_fn=None,
) -> dict:
    """Create a Comment-to-DM rule via `POST /api/agent/rules` (dry-run unless `confirm=True`)."""
    from tools.shared.http_safety import http_request

    plan = dm_plan(
        ctx,
        post_id=post_id,
        keyword=keyword,
        dm_text=dm_text,
        reply_text=reply_text,
        label=label,
        match_mode=match_mode,
        project_id=project_id,
        keywords=keywords,
        public_replies=public_replies,
        ig_user_id=ig_user_id,
        button_text=button_text,
        opener_text=opener_text,
    )
    if not confirm:
        return plan

    req_fn = http_fn or http_request
    base_url = _dm_url(ctx)
    headers = _dm_headers(ctx)
    rule = plan["rule"]
    resp = req_fn("POST", f"{base_url}/api/agent/rules", headers=headers, json_body=rule)
    response_data = resp.json()

    ctx.state_root.mkdir(parents=True, exist_ok=True)
    state_path = ctx.state_root / "comment-dm-rules.json"
    existing = _load_dm_rules_state(state_path)
    nested_rule = response_data.get("rule") if isinstance(response_data, dict) else None
    remote_id = (
        nested_rule.get("id")
        if isinstance(nested_rule, dict) and nested_rule.get("id") is not None
        else (response_data.get("id") if isinstance(response_data, dict) else None)
    )
    existing.append({
        "applied_at": _dm_utc_now(),
        "url": base_url,
        "remote_id": remote_id,
        "rule": rule,
        "response": response_data,
    })
    state_path.write_text(json.dumps({"version": 1, "rules": existing}, indent=2) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "service": "comment-dm",
        "dry_run": False,
        "url": base_url,
        "endpoint": "/api/agent/rules",
        "status_code": resp.status,
        "remote_id": remote_id,
        "rule": rule,
        "response": response_data,
        "state_path": str(state_path),
    }
