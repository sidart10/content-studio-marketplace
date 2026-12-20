#!/usr/bin/env python3
"""Platform events (#44): YouTube uploads and TikTok publish events, verified, stored once, and turned into a live
post on record, so a new upload starts its checkpoint clock by itself and nobody asks Sid whether it went up.

Read only on every platform: this never posts, uploads, schedules, edits or messages anything.

Where events come from:
  poll     YouTube's public channel feed (no key; the same Atom entries WebSub pushes). It lists public videos
           only, so a private or scheduled upload starts no clock until it goes public. (The OAuth uploads list also
           returns private and scheduled videos without saying so, so it is not an event source.) Hourly from the
           cloud post-queue routine; works with no keys at all.
  ingest   one delivery the Studio Worker's event receiver relayed (its hourly digest): the raw body and headers.
           YouTube WebSub: X-Hub-Signature `sha1=<hmac>` of the body with YOUTUBE_WEBSUB_SECRET. TikTok: the
           TikTok-Signature header `t=<unix>,s=<hmac-sha256 of "t.body">` with TIKTOK_CLIENT_SECRET. A bad or missing
           signature, another channel or app, or a YouTube upload the channel feed doesn't show, is rejected (logged,
           never stored as an event). Without the secret a delivery can't be verified, so it is rejected too.

Stored once: each event has the platform's own id (youtube:<video id>:upload, tiktok:<publish id>:<event>) in
ledgers/platform-events.jsonl; a second delivery of the same id is ignored.

What an upload event does (`apply`, run by poll and ingest): a post already in releases.yaml (the post queue and
post_content.py record their own) is `known` and its clock is already running. A new one goes to detect_posts.py
(studio-truth: ties it to its calendar piece and records it) when that tool is present; if it is still in no row,
it is recorded `unmatched` with its publish time (releases.py record --unmatched), which checkpoints_due lists as
"waiting for a match" until match_posts or the daily check ties it to its video. Either way the checkpoint windows
count from the platform's publish time.

    E=tools.posting.platform_events; W=tools/workspace/with-secrets.sh
    $W python3 -m $E poll [--dry-run]
    $W python3 -m $E ingest --provider youtube|tiktok --body FILE --headers FILE [--dry-run]
    python3 -m $E list [--since ISO]
    python3 -m $E sign --provider youtube|tiktok --body FILE      # the header a test delivery needs (tests only)
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.shared.paths import checkout_python_env, repo_root
from tools.shared.workspace_layout import resolve_layout
from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("yaml")

def _root_dir() -> Path:
    override = globals().get("ROOT")
    if override is not None:
        return Path(override)
    layout = resolve_layout()
    return layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root


def _ledger_path() -> Path:
    override = globals().get("LEDGER")
    if override is not None:
        return Path(override)
    return Path(os.environ.get("PLATFORM_EVENTS_LOG") or (resolve_layout().ledgers_dir / "platform-events.jsonl"))


def _registry_path() -> Path:
    override = globals().get("REGISTRY")
    if override is not None:
        return Path(override)
    return Path(os.environ.get("PLATFORM_EVENTS_REGISTRY") or resolve_layout().releases_path)


def _embedded_feed_defaults() -> tuple[str, dict[str, str]]:
    from tools.shared.workspace_layout import creator_profile
    try:
        p = creator_profile()
    except FileNotFoundError:
        return "", {}
    h = p.get("handles") or {}
    accts = {k: h[k] for k in ("youtube", "tiktok") if k in h}
    return str(p.get("youtube_channel_id") or ""), accts


def _channel_id() -> str:
    override = globals().get("CHANNEL_ID")
    return str(override) if override is not None else _embedded_feed_defaults()[0]


def _accounts() -> dict[str, str]:
    override = globals().get("ACCOUNTS")
    return dict(override) if override is not None else _embedded_feed_defaults()[1]


def _feed_url() -> str:
    override = globals().get("FEED")
    if override is not None:
        return str(override)
    cid = _channel_id()
    return f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}" if cid else ""


def __getattr__(name: str):
    if name == "ROOT":
        return _root_dir()
    if name == "LEDGER":
        return _ledger_path()
    if name == "REGISTRY":
        return _registry_path()
    if name == "CHANNEL_ID":
        return _channel_id()
    if name == "ACCOUNTS":
        return _accounts()
    if name == "FEED":
        return _feed_url()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "at": "http://purl.org/atompub/tombstones/1.0"}
TIKTOK_LIVE = ("post.publish.publicly_available",)   # the event that means the post is up; others are stored only
TIKTOK_EVENTS = ("post.publish.complete", "post.publish.publicly_available", "post.publish.failed",
                 "post.publish.inbox_delivered", "post.publish.no_longer_publicly_available")


def now_z() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ---------- the ledger ----------
def rows() -> list[dict]:
    ledger = _ledger_path()
    if not ledger.is_file():
        return []
    return [json.loads(l) for l in ledger.read_text(encoding="utf-8").splitlines() if l.strip()]


def events() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in rows():
        if r.get("op") == "event":
            out.setdefault(r["id"], dict(r))
        elif r.get("op") == "applied" and r.get("id") in out:
            out[r["id"]]["applied"] = r
    return out


def _append(row: dict) -> None:
    ledger = _ledger_path()
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": now_z(), **row}, ensure_ascii=False, sort_keys=True) + "\n")


def store(ev: dict, dry: bool = False) -> bool:
    """True when this event is new (and, unless dry, stored); False for a duplicate."""
    if ev["id"] in events():
        return False
    if not dry:
        _append({"op": "event", **ev})
    return True


def reject(provider: str, why: str, dry: bool = False, **detail) -> dict:
    out = {"op": "rejected", "provider": provider, "reason": why, **detail}
    if not dry:
        _append(out)
    return out


# ---------- YouTube ----------
def parse_atom(text: str, source: str) -> tuple[list[dict], list[str]]:
    """Upload events from a channel feed or a WebSub delivery, and the ids of deleted entries."""
    root = ET.fromstring(text)
    found, deleted = [], []
    for entry in root.findall("a:entry", NS):
        vid = entry.findtext("yt:videoId", default="", namespaces=NS).strip()
        channel = entry.findtext("yt:channelId", default="", namespaces=NS).strip()
        if not vid:
            continue
        published = entry.findtext("a:published", default="", namespaces=NS).strip()
        found.append({"id": f"youtube:{vid}:upload", "provider": "youtube", "kind": "upload", "video_id": vid,
                      "channel_id": channel, "title": entry.findtext("a:title", default="", namespaces=NS).strip(),
                      "published": published, "url": f"https://www.youtube.com/watch?v={vid}", "source": source})
    for gone in root.findall("at:deleted-entry", NS):
        ref = gone.get("ref", "")
        if ref.startswith("yt:video:"):
            deleted.append(ref.split(":", 2)[2])
    return found, deleted


def fetch_feed() -> str:
    """The public channel feed. PLATFORM_EVENTS_FEED_FILE replays a saved copy (tests)."""
    saved = os.environ.get("PLATFORM_EVENTS_FEED_FILE")
    if saved:
        return Path(saved).read_text(encoding="utf-8")
    req = urllib.request.Request(_feed_url(), headers={"User-Agent": "content-agent-events/1"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def verify_websub(body: bytes, headers: dict) -> str | None:
    """None when the delivery is signed with our WebSub secret, else why not."""
    secret = os.environ.get("YOUTUBE_WEBSUB_SECRET")
    if not secret:
        return "no YOUTUBE_WEBSUB_SECRET here, so the delivery can't be verified"
    sig = headers.get("x-hub-signature") or ""
    algo, _, given = sig.partition("=")
    if algo not in ("sha1", "sha256") or not given:
        return "missing or malformed X-Hub-Signature"
    want = hmac.new(secret.encode(), body, getattr(hashlib, algo)).hexdigest()
    return None if hmac.compare_digest(want, given.strip().lower()) else "X-Hub-Signature doesn't match"


# ---------- TikTok ----------
def verify_tiktok(body: bytes, headers: dict) -> str | None:
    secret = os.environ.get("TIKTOK_CLIENT_SECRET")
    if not secret:
        return "no TIKTOK_CLIENT_SECRET here, so the delivery can't be verified"
    parts = dict(p.split("=", 1) for p in (headers.get("tiktok-signature") or "").split(",") if "=" in p)
    if not parts.get("t") or not parts.get("s"):
        return "missing or malformed TikTok-Signature"
    want = hmac.new(secret.encode(), parts["t"].encode() + b"." + body, hashlib.sha256).hexdigest()
    return None if hmac.compare_digest(want, parts["s"].strip().lower()) else "TikTok-Signature doesn't match"


def parse_tiktok(body: bytes) -> dict:
    msg = json.loads(body)
    kind = msg.get("event")
    if kind not in TIKTOK_EVENTS:
        raise ValueError(f"not a publish event: {kind!r}")
    key = os.environ.get("TIKTOK_CLIENT_KEY")
    if key and msg.get("client_key") != key:
        raise ValueError("another app's event (client_key differs)")
    content = msg.get("content")
    content = json.loads(content) if isinstance(content, str) else (content or {})
    publish_id = content.get("publish_id")
    if not publish_id:
        raise ValueError("no publish_id in the event")
    post_id = content.get("post_id")
    created = msg.get("create_time")
    published = dt.datetime.fromtimestamp(int(created), dt.timezone.utc).isoformat().replace("+00:00", "Z") if created else ""
    return {"id": f"tiktok:{publish_id}:{kind}", "provider": "tiktok", "kind": "upload" if kind in TIKTOK_LIVE else kind,
            "event": kind, "publish_id": publish_id, "post_id": post_id, "published": published,
            "url": f"https://www.tiktok.com/{_accounts()['tiktok']}/video/{post_id}" if post_id else None, "source": "tiktok-webhook"}


# ---------- what an upload does ----------
def post_key(platform: str, url: str) -> str:
    pats = {"youtube": r"(?:youtu\.be/|v=|shorts/)([\w-]{11})", "tiktok": r"video/(\d+)"}
    m = re.search(pats.get(platform, r"$^"), str(url or ""))
    return f"{platform}:{m.group(1)}" if m else f"{platform}:{str(url or '').rstrip('/')}"


def registry_rows() -> list[dict]:
    reg = _registry_path()
    if not reg.is_file():
        return []
    import yaml
    return (yaml.safe_load(reg.read_text(encoding="utf-8")) or {}).get("rows") or []


def known_row(ev: dict) -> dict | None:
    key = post_key(ev["provider"], ev.get("url"))
    return next((r for r in registry_rows() if isinstance(r, dict) and r.get("platform") == ev["provider"]
                 and post_key(r["platform"], r.get("url")) == key), None)


def _run(*args: str) -> tuple[int, str]:
    out = subprocess.run([sys.executable, "-m", *args], capture_output=True, text=True, env=checkout_python_env())
    return out.returncode, (out.stdout.strip().splitlines() or out.stderr.strip().splitlines() or [""])[-1][:300]


def detect_posts_available() -> bool:
    import importlib.util
    return os.environ.get("PLATFORM_EVENTS_DETECT", "on") != "off" and importlib.util.find_spec("tools.posting.detect_posts") is not None


def apply(ev: dict, dry: bool = False) -> dict:
    """Make sure an upload is a post on record, so checkpoints count from its publish time."""
    if ev.get("kind") != "upload" or not ev.get("url"):
        return {"id": ev["id"], "result": "stored", "note": "not an upload of a public post"}
    row = known_row(ev)
    if row:
        return {"id": ev["id"], "result": "known", "release_id": row.get("release_id"), "status": row.get("status")}
    if dry:
        return {"id": ev["id"], "result": "would record", "via": "detect_posts" if detect_posts_available() else "unmatched"}
    steps = []
    if detect_posts_available():
        code, tail = _run("tools.posting.detect_posts", "run")
        steps.append(f"detect_posts run: exit {code} {tail}")
        row = known_row(ev)
        if row:
            return {"id": ev["id"], "result": "recorded", "via": "detect_posts", "release_id": row.get("release_id"), "steps": steps}
    title = (ev.get("title") or "")[:120]
    code, tail = _run("tools.posting.releases", "--registry", str(_registry_path()), "record", "--unmatched", "--platform", ev["provider"],
                      "--account", _accounts()[ev["provider"]], "--url", ev["url"], "--posted-at", ev.get("published") or now_z(),
                      "--posted-by", "unknown",
                      "--note", f"{ev['provider']} upload event ({ev.get('source')}){': ' + title if title else ''}; "
                                "the checkpoint clock runs from this publish time")
    steps.append(f"releases record --unmatched: exit {code} {tail}")
    row = known_row(ev)
    return {"id": ev["id"], "result": "recorded" if row else "failed", "via": "unmatched",
            "release_id": (row or {}).get("release_id"), "steps": steps}


def take(found: list[dict], dry: bool) -> dict:
    new, dupes, applied = [], 0, []
    for ev in found:
        if store(ev, dry):
            new.append(ev["id"])
            res = apply(ev, dry)
            applied.append(res)
            if not dry:
                _append({"op": "applied", "id": ev["id"], "result": res["result"], **{k: v for k, v in res.items() if k not in ("id", "result")}})
        else:
            dupes += 1
    return {"new": new, "duplicates": dupes, "applied": applied}


# ---------- commands ----------
def c_poll(a) -> int:
    found, notes = [], []
    try:
        feed, deleted = parse_atom(fetch_feed(), "youtube-feed")
        found += [e for e in feed if e["channel_id"] == _channel_id()]
    except (urllib.error.URLError, OSError, ET.ParseError) as exc:
        notes.append(f"channel feed failed: {str(exc)[:200]}")
    out = take(found, a.dry_run)
    print(json.dumps({"ok": True, "dry_run": a.dry_run, "seen": len(found), **out, "notes": notes}, ensure_ascii=False))
    return 0


def _headers(path: str | None) -> dict:
    if not path:
        return {}
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {str(k).lower(): str(v) for k, v in raw.items()}


def c_ingest(a) -> int:
    body = Path(a.body).read_bytes()
    headers = _headers(a.headers)
    if a.provider == "youtube":
        why = verify_websub(body, headers)
        if why:
            print(json.dumps({"ok": False, **reject("youtube", why, a.dry_run)}))
            return 4
        try:
            found, deleted = parse_atom(body.decode("utf-8"), "websub")
        except ET.ParseError as exc:
            print(json.dumps({"ok": False, **reject("youtube", f"not an Atom delivery: {exc}", a.dry_run)}))
            return 4
        good, bad = [], []
        try:
            live = {e["video_id"] for e in parse_atom(fetch_feed(), "youtube-feed")[0]}
        except (urllib.error.URLError, OSError, ET.ParseError):
            live = None   # can't confirm now: the next poll picks the upload up from the feed itself
        for e in found:
            if e["channel_id"] != _channel_id():
                bad.append(reject("youtube", "another channel's upload", a.dry_run, video_id=e["video_id"], channel_id=e["channel_id"]))
            elif live is None or e["video_id"] not in live:
                bad.append(reject("youtube", "the channel feed doesn't show this upload" if live is not None else
                                  "couldn't confirm against the channel feed; the next poll will see it if it is real",
                                  a.dry_run, video_id=e["video_id"]))
            else:
                good.append(e)
        out = take(good, a.dry_run)
        print(json.dumps({"ok": True, "dry_run": a.dry_run, **out, "rejected": bad, "deleted": deleted}, ensure_ascii=False))
        return 0
    why = verify_tiktok(body, headers)
    if why:
        print(json.dumps({"ok": False, **reject("tiktok", why, a.dry_run)}))
        return 4
    try:
        ev = parse_tiktok(body)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, **reject("tiktok", str(exc), a.dry_run)}))
        return 4
    out = take([ev], a.dry_run)
    print(json.dumps({"ok": True, "dry_run": a.dry_run, **out}, ensure_ascii=False))
    return 0


def c_list(a) -> int:
    got = [e for e in events().values() if not a.since or e.get("at", "") >= a.since]
    print(json.dumps(got, indent=1, ensure_ascii=False))
    return 0


def c_sign(a) -> int:
    body = Path(a.body).read_bytes()
    if a.provider == "youtube":
        secret = os.environ["YOUTUBE_WEBSUB_SECRET"]
        print(json.dumps({"X-Hub-Signature": "sha1=" + hmac.new(secret.encode(), body, hashlib.sha1).hexdigest()}))
    else:
        secret, t = os.environ["TIKTOK_CLIENT_SECRET"], a.t or str(int(dt.datetime.now().timestamp()))
        print(json.dumps({"TikTok-Signature": f"t={t},s=" + hmac.new(secret.encode(), t.encode() + b"." + body, hashlib.sha256).hexdigest()}))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("poll"); s.add_argument("--dry-run", action="store_true")
    s = sp.add_parser("ingest"); s.add_argument("--provider", choices=["youtube", "tiktok"], required=True)
    s.add_argument("--body", required=True); s.add_argument("--headers"); s.add_argument("--dry-run", action="store_true")
    s = sp.add_parser("list"); s.add_argument("--since")
    s = sp.add_parser("sign"); s.add_argument("--provider", choices=["youtube", "tiktok"], required=True)
    s.add_argument("--body", required=True); s.add_argument("--t")
    a = ap.parse_args(argv)
    return {"poll": c_poll, "ingest": c_ingest, "list": c_list, "sign": c_sign}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
