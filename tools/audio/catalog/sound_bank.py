#!/usr/bin/env python3
"""Sound bank: trending and evergreen audio on TikTok, Instagram Reels and YouTube Shorts, where each sound was seen
(chart rank, use counts, the creator or roundup it came from), Sid's keep/reject in his words, where we used it and how
those posts did. Follows the bank contract (studio-plugin/references/bank-contract.md): an append-only history.jsonl is
the source of truth; catalog.md, catalog.json and sound-bank.db are generated from it.

Rights decide where a sound may go, and every sound carries one:
  in-app-only   a label song from the platform's own library. Pick it in the IG/TikTok music picker (Muse adds it on
                a hand-posted video only). Never burn it into a master; automated posts use one burned-in master.
  original      someone's original sound. In-app reuse only, same as above.
  cleared       royalty-free or licensed for us (kit beds, generated beds, a library we pay for). The only kind that
                may be burned into the one music master by add_music_bed.py.
  unverified    a downloaded file whose source shows no licence from the owner (meme clips ripped from videos). Kept
                because Sid asked for it; `use` warns and logs the rights with every use.

Downloaded files live in workspace/4-Resources/sound-library/ (audio gitignored). A sound with a file records its
path, sha256, duration, licence, licence URL and credit line; `verify` checks every file still matches.

Standard library only (the TikTok chart pull goes through tools.shared.treg_client, inside the $25 monthly treg cap, TikHub only).
Run from the workspace root:

  S=tools/audio/catalog/sound_bank.py
  python3 $S add --title "..." --artist "..." --kind trending|evergreen|meme --rights in-app-only|original|cleared
                 [--platform tiktok --platform instagram] [--mood ...] [--use "what it sits under"] [--tiktok-id N]
                 [--ig-audio-id N] [--source URL] [--id slug]
                 [--file <library path> --license "Mixkit Free License" --license-url URL --credit "..."]
  python3 $S import <manifest.json>                   # bulk add downloaded files (list of add fields); idempotent
  python3 $S verify                                   # every library file exists and matches its sha256
  python3 $S sight <sound-id> --source <chart-or-url> [--platform tiktok] [--rank 3] [--uses N] [--seen-on YYYY-MM-DD]
  python3 $S pull-tiktok                              # Top 50 + Viral 50 into the bank as sightings (about $0.002)
  python3 $S pull-niche dog --keyword "funny dog" --keyword "border collie" [--pages 2] [--days 30]
                                                      # sounds the most-liked recent videos for a niche use ($0.001 a page)
  python3 $S pull-niche-ig dog --keyword "dog" --keyword "border collie" [--pages 3]
                                                      # the same for Instagram reels search ($0.0015 a page, relevance-ranked)
  python3 $S annotate <sound-id> --source <url> [--mood ...] [--use ...] [--kind ...]   # what a roundup says about a sound
  python3 $S decide <sound-id> --verdict keep|reject --sid-said "his exact words"
  python3 $S use <sound-id> --video <VID> --platform instagram [--post URL]
  python3 $S result <sound-id> --video <VID> --platform instagram --at 24h|7d|28d [--views N] [--note ...]
  python3 $S drop <sound-id> --reason "evidence"
  python3 $S shortlist [--platform instagram] [--rights cleared] [--kind evergreen]   # read before picking a sound
  python3 $S rights <sound> --rights unverified --reason "..."   # correct rights after a licence check (append-only)
                       [--style pets-cute] [--energy high] [--bpm 110-130] [--tag dog] [--files]
  python3 $S show <sound-id> | list | catalog
  python3 $S --self-test
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout

import argparse, datetime as dt, hashlib, json, os, re, shutil, sqlite3, subprocess, sys, tempfile
from pathlib import Path

PLATFORMS = ["tiktok", "instagram", "shorts"]
KINDS = ["trending", "evergreen", "meme"]
RIGHTS = ["in-app-only", "original", "cleared", "unverified"]
CHECKPOINTS = ["24h", "7d", "28d"]
TIKTOK_CHART = "tikhub.x.tiktok-app-v3-fetch-music-chart-list"
TIKTOK_SEARCH = "tikhub.tiktok.search.videos"
IG_SEARCH = "anyapi.instagram.search.reels"

from tools.shared.io import now_local_seconds as now  # noqa: E402


def root_dir() -> str:
    if "ROOT" in globals():
        return str(globals()["ROOT"])
    layout = resolve_layout()
    return str(layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root)


def bank_dir() -> str:
    if "BANK" in globals():
        return str(globals()["BANK"])
    env = os.environ.get("SOUND_BANK_DIR")
    if env:
        return env
    return str(resolve_layout().banks_dir / "sound-bank")


def library_dir() -> str:
    if "LIBRARY" in globals():
        return str(globals()["LIBRARY"])
    return str(resolve_layout().banks_dir / "sound-library")


def __getattr__(name: str):
    loaders = {"ROOT": root_dir, "BANK": bank_dir, "LIBRARY": library_dir}
    if name in loaders:
        return loaders[name]()
    raise AttributeError(name)


def slug(*parts):
    return re.sub(r"[^a-z0-9]+", "-", " ".join(p for p in parts if p).lower()).strip("-")[:60]


def history():
    return os.path.join(bank_dir(), "history.jsonl")


def load():
    if not os.path.exists(history()):
        return []
    return [json.loads(l) for l in open(history(), encoding="utf-8") if l.strip()]


def append(ev):
    bdir = bank_dir()
    os.makedirs(bdir, exist_ok=True)
    ev = {"at": now(), **ev}
    with open(history(), "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def state():
    ev = load()
    sounds = {}
    for e in ev:
        if e["event"] == "sound":
            sounds[e["sound"]] = dict(sound=e["sound"], title=e["title"], artist=e.get("artist"), kind=e["kind"], rights=e["rights"],
                                      platforms=e.get("platforms") or [], mood=e.get("mood"), use=e.get("use"), ids=e.get("ids") or {},
                                      source=e.get("source"), file=e.get("file"), sha256=e.get("sha256"), duration_s=e.get("duration_s"),
                                      license=e.get("license"), license_url=e.get("license_url"), credit=e.get("credit"), tags=list(e.get("tags") or []),
                                      bpm=e.get("bpm"), energy=None, status="candidate", sid_said=None, sightings=[], uses=[], results=[], added=e["at"])
        elif e.get("sound") in sounds:
            s = sounds[e["sound"]]
            if e["event"] == "sighting":
                s["sightings"].append({k: e.get(k) for k in ("seen_on", "platform", "source", "rank", "uses", "niche_videos", "niche_plays", "examples")})
                if e.get("platform") and e["platform"] not in s["platforms"]:
                    s["platforms"].append(e["platform"])
            elif e["event"] == "annotate":
                for k in ("mood", "use", "kind", "bpm", "energy"):
                    if e.get(k):
                        s[k] = e[k]
                s["tags"] += [t for t in (e.get("tags") or []) if t not in s["tags"]]
            elif e["event"] == "relocate":
                s["file"] = e["file"]
                for k in ("sha256", "duration_s", "source", "license_url", "artist"):
                    if e.get(k):
                        s[k] = e[k]
            elif e["event"] == "decision":
                s["status"], s["sid_said"] = ("kept" if e["verdict"] == "keep" else "rejected"), e["sid_said"]
            elif e["event"] == "use":
                s["uses"].append({k: e.get(k) for k in ("at", "video", "platform", "post")})
            elif e["event"] == "result":
                s["results"].append({k: e.get(k) for k in ("at", "video", "platform", "checkpoint", "views", "note")})
            elif e["event"] == "drop":
                s["status"] = "dropped"
            elif e["event"] == "rights":
                s["rights"] = e["rights"]
                for k in ("license", "license_url", "credit"):
                    if e.get(k):
                        s[k] = e[k]
    for s in sounds.values():
        seen = sorted(x["seen_on"] for x in s["sightings"] if x.get("seen_on"))
        s["last_seen"] = seen[-1] if seen else None
        counts = [x["uses"] for x in sorted(s["sightings"], key=lambda x: x.get("seen_on") or "") if x.get("uses") is not None]
        s["latest_uses"] = counts[-1] if counts else None
        s["uses_growth"] = (counts[-1] - counts[0]) if len(counts) > 1 else None
        ranks = [x["rank"] for x in s["sightings"] if x.get("rank") is not None and x.get("seen_on") == s["last_seen"]]
        s["best_rank"] = min(ranks) if ranks else None
    return ev, list(sounds.values())


def need(sid):
    if sid not in {s["sound"] for s in state()[1]}:
        sys.exit(f"no sound '{sid}'; `list` shows the ids")


def c_add(a, quiet=False):
    sid = a.id or slug(a.title, a.artist)
    if sid in {s["sound"] for s in state()[1]}:
        return sid if quiet else sys.exit(f"already in the bank: {sid}")
    if not a.source:
        sys.exit("a sound needs the place it was found (--source): a chart, a roundup URL or a saved reel")
    ids = {k: v for k, v in (("tiktok", getattr(a, "tiktok_id", None)), ("instagram", getattr(a, "ig_audio_id", None))) if v}
    ev = dict(event="sound", sound=sid, title=a.title, artist=a.artist, kind=a.kind, rights=a.rights, platforms=a.platform or [],
              mood=a.mood, use=a.use, ids=ids, source=a.source)
    path = getattr(a, "file", None)
    if path:
        base_root = root_dir()
        full = path if os.path.isabs(path) else os.path.join(base_root, path)
        if not os.path.isfile(full):
            sys.exit(f"no file at {path}")
        if a.rights in ("in-app-only", "original"):
            sys.exit("an in-app-only or original sound is never stored as a file; file it as cleared or unverified")
        if a.rights == "cleared" and not getattr(a, "license", None):
            sys.exit("a cleared file needs its licence (--license, and --license-url where there is one)")
        ev.update(file=os.path.relpath(full, base_root), sha256=sha256(full), duration_s=duration(full), license=getattr(a, "license", None),
                  license_url=getattr(a, "license_url", None), credit=getattr(a, "credit", None))
    append(ev)
    quiet or print("added", sid)
    return sid


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def duration(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        return round(float(out), 2)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def c_import(a):
    rows = json.load(open(a.manifest, encoding="utf-8"))
    added = 0
    for r in rows:
        ns = argparse.Namespace(**{**dict(artist=None, platform=None, mood=None, use=None, tiktok_id=None, ig_audio_id=None, id=None,
                                          file=None, license=None, license_url=None, credit=None), **r})
        before = {s["sound"] for s in state()[1]}
        sid = c_add(ns, quiet=True)
        added += sid not in before
    print(f"import: {added} added, {len(rows) - added} already in the bank")


def c_verify(a):
    bad = 0
    files = [s for s in state()[1] if s.get("file") and s["status"] != "dropped"]
    for s in files:
        full = os.path.join(root_dir(), s["file"])
        if not os.path.isfile(full):
            print("MISSING", s["sound"], s["file"]); bad += 1
        elif sha256(full) != s["sha256"]:
            print("CHANGED", s["sound"], s["file"]); bad += 1
    print(f"verify: {len(files)} files, {bad} problems")
    if bad:
        raise SystemExit(1)


def c_sight(a):
    need(a.sound)
    append(dict(event="sighting", sound=a.sound, seen_on=a.seen_on or dt.date.today().isoformat(), platform=a.platform, source=a.source,
                rank=a.rank, uses=a.uses))
    print("sighting", a.sound)


def c_pull_tiktok(a, fetch=None):
    """Record this week's TikTok Top 50 and Viral 50 as sightings; new songs come in as in-app-only trending sounds."""
    if fetch is None:
        from tools.shared import treg_client

        def fetch(scene):
            return treg_client.call(TIKTOK_CHART, caller="sound_bank.pull-tiktok", method="GET", query={"scene": scene, "cursor": 0, "count": 50}).output
    known = {s["ids"].get("tiktok"): s["sound"] for s in state()[1] if s["ids"].get("tiktok")}
    added = sighted = 0
    for scene, chart in ((0, "tiktok-top-50"), (1, "tiktok-viral-50")):
        data = (fetch(scene) or {}).get("data") or {}
        updated = (data.get("chart_info") or {}).get("update_time")
        seen_on = dt.datetime.fromtimestamp(updated, dt.timezone.utc).date().isoformat() if updated else dt.date.today().isoformat()
        for rank, item in enumerate(data.get("music_list") or [], 1):
            m = item.get("music_info") or {}
            tid = str(m.get("id_str") or m.get("mid") or m.get("id") or "")
            if not tid or not m.get("title"):
                continue
            sid = known.get(tid)
            if not sid:
                rights = "original" if m.get("is_original") else "in-app-only"
                sid = c_add(argparse.Namespace(title=m["title"], artist=m.get("author"), kind="trending", rights=rights, platform=["tiktok"],
                                               mood=None, use=None, tiktok_id=tid, ig_audio_id=None, source=chart, id=None), quiet=True)
                known[tid] = sid
                added += 1
            if any(x.get("seen_on") == seen_on and x.get("source") == chart for s in state()[1] if s["sound"] == sid for x in s["sightings"]):
                continue
            append(dict(event="sighting", sound=sid, seen_on=seen_on, platform="tiktok", source=chart, rank=rank, uses=m.get("user_count"),
                        commercial_library=m.get("is_commerce_music")))
            sighted += 1
    print(f"pull-tiktok: {added} new sounds, {sighted} sightings")


def c_annotate(a):
    need(a.sound)
    if not a.source:
        sys.exit("an annotation needs the source that says it (--source)")
    append(dict(event="annotate", sound=a.sound, mood=a.mood, use=a.use, kind=a.kind, tags=getattr(a, "tags", None), bpm=getattr(a, "bpm", None), source=a.source))
    print("annotated", a.sound)


def c_pull_niche(a, fetch=None):
    """Search TikTok for a niche's most-liked recent videos and log the sounds they use, ranked by how many of them use it."""
    if fetch is None:
        from tools.shared import treg_client

        def fetch(keyword, offset):
            return treg_client.call(TIKTOK_SEARCH, caller=f"sound_bank.pull-niche.{a.niche}", method="GET",
                                    query={"keyword": keyword, "count": 30, "offset": offset, "sort_type": 1, "publish_time": a.days, "region": "US"}).output
    tally = {}
    for kw in a.keyword:
        for page in range(a.pages):
            data = (fetch(kw, page * 30) or {}).get("data") or {}
            for item in data.get("search_item_list") or data.get("aweme_list") or data.get("data") or []:
                v = item.get("aweme_info") or item
                m = v.get("music") or {}
                mid = str(m.get("id_str") or m.get("id") or "")
                if not mid or not m.get("title"):
                    continue
                t = tally.setdefault(mid, dict(title=m["title"], author=m.get("author"), uses=m.get("user_count"), original=m.get("is_original_sound") or m.get("is_original"),
                                              videos=0, plays=0, keywords=set(), examples=[]))
                t["videos"] += 1
                who = (v.get("author") or {}).get("unique_id")
                if who and v.get("aweme_id") and len(t["examples"]) < 3:
                    t["examples"].append(dict(url=f"https://www.tiktok.com/@{who}/video/{v['aweme_id']}", desc=(v.get("desc") or "")[:140],
                                              plays=(v.get("statistics") or {}).get("play_count")))
                t["plays"] += (v.get("statistics") or {}).get("play_count") or 0
                t["keywords"].add(kw)
    known = {s["ids"].get("tiktok"): s["sound"] for s in state()[1] if s["ids"].get("tiktok")}
    seen_on = dt.date.today().isoformat()
    ranked_ids = sorted(tally, key=lambda k: (-tally[k]["videos"], -tally[k]["plays"]))
    for rank, mid in enumerate(ranked_ids, 1):
        t = tally[mid]
        orig = bool(t["original"]) or (t["title"] or "").lower().startswith(("original sound", "som original", "sonido original"))
        sid = known.get(mid) or c_add(argparse.Namespace(title=t["title"], artist=t["author"], kind="trending", rights="original" if orig else "in-app-only",
                                                         platform=["tiktok"], mood=None, use=f"{a.niche} videos", tiktok_id=mid, ig_audio_id=None,
                                                         source=f"tiktok-search:{a.niche}", id=None), quiet=True)
        known[mid] = sid
        append(dict(event="sighting", sound=sid, seen_on=seen_on, platform="tiktok", source=f"tiktok-niche:{a.niche}", rank=rank, uses=t["uses"],
                    niche_videos=t["videos"], niche_plays=t["plays"], keywords=sorted(t["keywords"]), examples=t["examples"]))
        append(dict(event="annotate", sound=sid, tags=[a.niche], source=f"tiktok-niche:{a.niche}"))
    print(f"pull-niche {a.niche}: {len(tally)} sounds across {len(a.keyword)} keywords")
    for mid in ranked_ids[:25]:
        t = tally[mid]
        print(f"  {t['videos']:3d} videos  {t['plays']:>13,} plays  {t['uses'] or 0:>9,} uses  {t['title']} - {t['author']}")


def c_pull_niche_ig(a, fetch=None):
    """Search Instagram reels for a niche and log the audio they use, ranked by how many of the results use it, then likes."""
    if fetch is None:
        from tools.shared import treg_client

        def fetch(keyword, cursor):
            body = {"query": keyword}
            if cursor:
                body["cursor"] = cursor
            return treg_client.call(IG_SEARCH, caller=f"sound_bank.pull-niche-ig.{a.niche}", method="POST", data=body).output
    tally = {}
    for kw in a.keyword:
        cursor = None
        for _ in range(a.pages):
            out = (fetch(kw, cursor) or {})
            data = (out.get("output") or out).get("data") or {}
            for r in data.get("reels") or []:
                aid = str(r.get("audioId") or "")
                if not aid or not r.get("hasAudio", True):
                    continue
                t = tally.setdefault(aid, dict(title=r.get("soundTitle") or "Original audio", author=r.get("soundAuthor"), videos=0, likes=0,
                                              keywords=set(), examples=[]))
                t["videos"] += 1
                t["likes"] += r.get("likes") or 0
                t["keywords"].add(kw)
                if len(t["examples"]) < 3 and r.get("shortcode"):
                    t["examples"].append(dict(url=f"https://www.instagram.com/reel/{r['shortcode']}/", desc=(r.get("caption") or "")[:140], likes=r.get("likes")))
            cursor = data.get("nextCursor")
            if not cursor:
                break
    known = {s["ids"].get("instagram"): s["sound"] for s in state()[1] if s["ids"].get("instagram")}
    seen_on = dt.date.today().isoformat()
    ranked_ids = sorted(tally, key=lambda k: (-tally[k]["videos"], -tally[k]["likes"]))
    for rank, aid in enumerate(ranked_ids, 1):
        t = tally[aid]
        orig = (t["title"] or "").lower().startswith("original audio")
        title = t["title"] if not orig else f"Original audio - {t['author']}"
        sid = known.get(aid) or c_add(argparse.Namespace(title=title, artist=t["author"], kind="trending", rights="original" if orig else "in-app-only",
                                                         platform=["instagram"], mood=None, use=f"{a.niche} reels", tiktok_id=None, ig_audio_id=aid,
                                                         source=f"instagram-search:{a.niche}", id=None), quiet=True)
        known[aid] = sid
        append(dict(event="sighting", sound=sid, seen_on=seen_on, platform="instagram", source=f"instagram-niche:{a.niche}", rank=rank,
                    niche_videos=t["videos"], niche_plays=t["likes"], keywords=sorted(t["keywords"]), examples=t["examples"]))
        append(dict(event="annotate", sound=sid, tags=[a.niche], source=f"instagram-niche:{a.niche}"))
    print(f"pull-niche-ig {a.niche}: {len(tally)} sounds across {len(a.keyword)} keywords")
    for aid in ranked_ids[:25]:
        t = tally[aid]
        print(f"  {t['videos']:3d} reels  {t['likes']:>10,} likes  {t['title']} - {t['author']}")


def c_decide(a):
    need(a.sound)
    if not (a.sid_said or "").strip():
        sys.exit("a decision needs Sid's exact words (--sid-said); a data-backed drop is `drop`")
    append(dict(event="decision", sound=a.sound, verdict=a.verdict, sid_said=a.sid_said))
    print(a.verdict, a.sound)


def c_use(a):
    need(a.sound)
    s = next(s for s in state()[1] if s["sound"] == a.sound)
    if s["rights"] == "unverified":
        print(f"warning: {a.sound} has no licence from its owner (unverified); it may be muted or claimed", file=sys.stderr)
    elif s["rights"] != "cleared" and a.platform not in ("tiktok", "instagram"):
        sys.exit(f"{a.sound} is {s['rights']}: pick it in the TikTok or Instagram music picker only, never on {a.platform}")
    append(dict(event="use", sound=a.sound, video=a.video, platform=a.platform, post=a.post, rights=s["rights"]))
    print("use", a.sound, a.video, a.platform)


def c_result(a):
    need(a.sound)
    append(dict(event="result", sound=a.sound, video=a.video, platform=a.platform, checkpoint=a.at_, views=a.views, note=a.note))
    print("result", a.at_, a.sound)


def c_drop(a):
    need(a.sound)
    append(dict(event="drop", sound=a.sound, reason=a.reason))
    print("dropped", a.sound)


def c_rights(a):
    """Correct a sound's rights after a licence check (append-only, with the reason), e.g. a recording that turns out to
    be public domain only in Europe goes from cleared to unverified so add_music_bed.py and shortlists skip it."""
    need(a.sound)
    ev = dict(event="rights", sound=a.sound, rights=a.rights, reason=a.reason)
    ev.update({k: v for k, v in (("license", a.license), ("license_url", a.license_url), ("credit", a.credit)) if v})
    append(ev)
    print(f"{a.sound}: rights {a.rights}")


def ranked(sounds, platform=None, rights=None, kind=None):
    rows = [s for s in sounds if s["status"] != "dropped" and s["status"] != "rejected"
            and (not platform or platform in s["platforms"]) and (not rights or s["rights"] == rights) and (not kind or s["kind"] == kind)]
    rows = sorted(rows, key=lambda s: (s["best_rank"] if s["best_rank"] is not None else 999, -(s["latest_uses"] or 0)))
    rows = sorted(rows, key=lambda s: s["last_seen"] or "", reverse=True)  # stable: newest sighting first, then rank and uses
    return sorted(rows, key=lambda s: s["status"] != "kept")


def c_shortlist(a):
    _, sounds = state()
    rows = ranked(sounds, a.platform, a.rights, a.kind)
    style, energy, bpm, tag = getattr(a, "style", None), getattr(a, "energy", None), getattr(a, "bpm", None), getattr(a, "tag", None)
    if style:
        rows = [s for s in rows if s.get("file") and f"/{style}/" in s["file"]]
    if energy:
        rows = [s for s in rows if s.get("energy") == energy]
    if tag:
        rows = [s for s in rows if tag in (s.get("tags") or [])]
    if bpm:
        lo, _, hi = bpm.partition("-")
        lo, hi = float(lo), float(hi or lo)
        rows = [s for s in rows if s.get("bpm") and (lo <= s["bpm"] <= hi or lo <= s["bpm"] * 2 <= hi or lo <= s["bpm"] / 2 <= hi)]
    if getattr(a, "files", False):
        rows = [s for s in rows if s.get("file")]
    print("Sound shortlist. Kept by Sid first, then by chart rank and use count.")
    print("in-app-only/original = pick in the IG/TikTok music picker only; cleared = may be burned into the one music master (all platforms).\n")
    for s in rows[: a.limit]:
        if s.get("file"):
            print(f"{s['status']:9s} {s['rights']:11s} {str(s.get('bpm') or '-'):>6s} bpm {s.get('energy') or '-':6s} "
                  f"{round(s['duration_s'] or 0):4d}s  {s['title']} - {s['artist'] or ''}  {s['file']}" + (f"  credit: {s['credit']}" if s.get("credit") else ""))
            continue
        rank = f"#{s['best_rank']}" if s["best_rank"] else "-"
        uses = f"{s['latest_uses']:,}" if s["latest_uses"] else "-"
        print(f"{s['status']:9s} {s['rights']:11s} {s['kind']:9s} {rank:>4s} {uses:>10s}  {s['title']} - {s['artist'] or ''}"
              f"{'  [' + s['mood'] + ']' if s['mood'] else ''}  ({s['sound']})")


def c_list(a):
    for s in state()[1]:
        print(f"{s['status']:9s} {s['rights']:11s} {s['sound']}")


def c_show(a):
    need(a.sound)
    print(json.dumps(next(s for s in state()[1] if s["sound"] == a.sound), indent=1, ensure_ascii=False))


def c_catalog(a):
    ev, sounds = state()
    bdir = bank_dir()
    os.makedirs(bdir, exist_ok=True)
    json.dump(dict(generated=now(), sounds=sounds), open(os.path.join(bdir, "catalog.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    db = os.path.join(bdir, "sound-bank.db")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE events(at TEXT, event TEXT, sound TEXT, data TEXT)")
    con.executemany("INSERT INTO events VALUES (?,?,?,?)", [(e["at"], e["event"], e.get("sound"), json.dumps(e, ensure_ascii=False)) for e in ev])
    con.execute("CREATE TABLE sounds(sound TEXT PRIMARY KEY, title TEXT, artist TEXT, kind TEXT, rights TEXT, platforms TEXT, mood TEXT, use TEXT, bpm REAL, energy TEXT, tags TEXT, "
                "status TEXT, sid_said TEXT, last_seen TEXT, best_rank INTEGER, latest_uses INTEGER, tiktok_id TEXT, ig_audio_id TEXT, source TEXT, "
                "file TEXT, sha256 TEXT, duration_s REAL, license TEXT, license_url TEXT, credit TEXT)")
    con.executemany("INSERT INTO sounds VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(s["sound"], s["title"], s["artist"], s["kind"], s["rights"], ",".join(s["platforms"]), s["mood"], s["use"], s.get("bpm"), s.get("energy"),
                      ",".join(s.get("tags") or []), s["status"], s["sid_said"],
                      s["last_seen"], s["best_rank"], s["latest_uses"], s["ids"].get("tiktok"), s["ids"].get("instagram"), s["source"],
                      s["file"], s["sha256"], s["duration_s"], s["license"], s["license_url"], s["credit"]) for s in sounds])
    con.execute("CREATE TABLE sightings(sound TEXT, seen_on TEXT, platform TEXT, source TEXT, rank INTEGER, uses INTEGER)")
    con.executemany("INSERT INTO sightings VALUES (?,?,?,?,?,?)", [(s["sound"], x.get("seen_on"), x.get("platform"), x.get("source"), x.get("rank"), x.get("uses"))
                                                                   for s in sounds for x in s["sightings"]])
    con.execute("CREATE TABLE uses(sound TEXT, video TEXT, platform TEXT, post TEXT, at TEXT)")
    con.executemany("INSERT INTO uses VALUES (?,?,?,?,?)", [(s["sound"], u["video"], u["platform"], u.get("post"), u["at"]) for s in sounds for u in s["uses"]])
    con.commit(); con.close()

    def link(s):
        out = []
        if s["ids"].get("tiktok"):
            out.append(f"[TikTok](https://www.tiktok.com/music/x-{s['ids']['tiktok']})")
        if s["ids"].get("instagram"):
            out.append(f"[IG](https://www.instagram.com/reels/audio/{s['ids']['instagram']}/)")
        if not out and (s["source"] or "").startswith("http"):
            out.append(f"[source]({s['source']})")
        return " ".join(out)

    def row(s):
        rank = f"#{s['best_rank']}" if s["best_rank"] else ""
        uses = f"{s['latest_uses']:,}" if s["latest_uses"] else ""
        said = f'"{s["sid_said"]}"' if s["sid_said"] else ""
        return f"| {s['title']} | {s['artist'] or ''} | {s['rights']} | {', '.join(s['platforms'])} | {s['mood'] or ''} | {s['use'] or ''} | {rank} | {uses} | {s['last_seen'] or ''} | {s['status']} {said} | {link(s)} |"

    head = ["| Sound | Artist | Rights | Platforms | Mood | Sits under | Rank | Uses | Last seen | Status | Link |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    live = [s for s in sounds if s["status"] not in ("dropped",)]
    L = ["---", "type: catalog", "description: Generated by sound_bank.py catalog from history.jsonl. Do not edit by hand.", "---", "",
         "# Sound bank catalog", "", f"Generated {now()}. {len(live)} sounds: {sum(s['kind'] == 'trending' for s in live)} trending, "
         f"{sum(s['kind'] == 'evergreen' for s in live)} evergreen, {sum(s['kind'] == 'meme' for s in live)} meme. "
         f"{sum(s['status'] == 'kept' for s in live)} kept by Sid, {sum(len(s['uses']) for s in live)} uses logged.", "",
         "Rights: **in-app-only** and **original** go on through the TikTok or Instagram music picker only (hand-posted videos). "
         "Only **cleared** sounds may be burned into the `-music` master for X, YouTube and LinkedIn. Uses = the platform's own count of videos or reels using the sound at the last sighting.", ""]
    lib = [s for s in live if s.get("file")]
    if lib:
        def folder(s):
            parts = s["file"].split("/")
            i = parts.index("sound-library") if "sound-library" in parts else len(parts) - 3
            return "/".join(parts[i + 1:i + 3])
        groups = {}
        for s in lib:
            groups.setdefault(folder(s), []).append(s)
        L += ["## Downloaded library", "", f"{len(lib)} files in `workspace/4-Resources/sound-library/` "
              f"({sum(s['rights'] == 'cleared' for s in lib)} cleared, {sum(s['rights'] == 'unverified' for s in lib)} unverified), "
              f"{round(sum(s['duration_s'] or 0 for s in lib) / 3600, 1)} hours. Folders follow `<type>/<category>` from "
              "`studio-plugin/skills/edit-vertical-short/references/sound-taxonomy.json`; files are `<title>--<sound-id>`. "
              "BPM comes from `beat_grid.py` (beat times in `sound-library/beats/<sound-id>.json`). "
              "Credit lines go in the post description when the licence asks for one.", "",
              "How to pick: choose the folder by what the moment needs (its **Use it for** line), then BPM and energy; under narration "
              "prefer instrumentals; the one music master (every platform, Sid 2026-10-18) takes only `cleared` rows. "
              "`sound_bank.py shortlist --rights cleared` lists them in the terminal.", "",
              "| Folder | Files | Minutes | Sources |", "|---|---|---|---|"]
        for g in sorted(groups):
            rows = groups[g]
            srcs = sorted({r["sound"].split("-")[0] if not r["sound"].startswith("mixkit") else "-".join(r["sound"].split("-")[:2]) for r in rows})
            L.append(f"| `{g}/` | {len(rows)} | {round(sum(r['duration_s'] or 0 for r in rows) / 60, 1)} | {', '.join(srcs)} |")
        L.append("")
        taxonomy_path = (engine_root() / "studio-plugin/skills/edit-vertical-short/references/sound-taxonomy.json")
        use_for = json.load(open(taxonomy_path, encoding="utf-8")).get("use_for", {}) if os.path.exists(taxonomy_path) else {}
        for g in sorted(groups):
            L += [f"### {g}", ""]
            if use_for.get(g):
                L += [f"**Use it for:** {use_for[g]}", ""]
            L += ["| Sound | Artist | Seconds | BPM | Energy | Rights | Licence | Credit | File |", "|---|---|---|---|---|---|---|---|---|"]
            for s in sorted(groups[g], key=lambda s: ({"high": 0, "medium": 1, "low": 2}.get(s.get("energy"), 3), s["title"].lower())):
                lic = f"[{s['license']}]({s['license_url']})" if s.get("license_url") else (s.get("license") or "")
                secs = round(s["duration_s"]) if s.get("duration_s") else ""
                L.append(f"| {s['title']} | {s['artist'] or ''} | {secs} | {s.get('bpm') or ''} | {s.get('energy') or ''} | {s['rights']} | {lic} | {s['credit'] or ''} | `{os.path.basename(s['file'])}` |")
            L.append("")
    niche = {}
    for s in live:
        if s.get("file"):
            continue
        for x in s["sightings"]:
            src = str(x.get("source") or "")
            if src.startswith(("tiktok-niche:", "instagram-niche:")):
                plat = "TikTok" if src.startswith("tiktok") else "Instagram"
                niche.setdefault(f"{src.split(':', 1)[1]}|{plat}", {})[s["sound"]] = (s, x)
    for key, items in sorted(niche.items()):
        n, plat = key.split("|")
        rows = sorted(items.values(), key=lambda sx: sx[1].get("rank") or 999)
        L += [f"## Viral in {n} videos on {plat}", "", f"The sounds the top {n} videos on {plat} use, ranked by how many of them use it "
              "(`sound_bank.py pull-niche`). In-app only: add them in the TikTok or Instagram picker; BPM, where known, lets the edit be cut on the beat first.", "",
              "| Rank | Sound | Artist | Rights | Top videos using it | Total uses | BPM | Link |", "|---|---|---|---|---|---|---|---|"]
        for s, x in rows[:40]:
            uses = f"{x.get('uses'):,}" if x.get("uses") else ""
            L.append(f"| {x.get('rank')} | {s['title']} | {s['artist'] or ''} | {s['rights']} | {x.get('niche_videos') or ''} | {uses} | {s.get('bpm') or ''} | {link(s)} |")
        L.append("")
    live = [s for s in live if not s.get("file")]
    for title, kind in (("Kept by Sid", None), ("Evergreen background", "evergreen"), ("Trending now", "trending"), ("Meme sounds", "meme")):
        rows = [s for s in ranked(live) if (s["status"] == "kept" if kind is None else s["kind"] == kind and s["status"] != "kept")
                and not all(str(x.get("source") or "").startswith(("tiktok-niche:", "instagram-niche:")) for x in s["sightings"] or [{"source": ""}])]
        if not rows:
            continue
        L += [f"## {title}", ""] + head + [row(s) for s in rows] + [""]
    used = [s for s in live if s["uses"]]
    if used:
        L += ["## Where we used them", "", "| Sound | Video | Platform | Post |", "|---|---|---|---|"]
        L += [f"| {s['title']} | {u['video']} | {u['platform']} | {u.get('post') or ''} |" for s in used for u in s["uses"]]
    open(os.path.join(bank_dir(), "catalog.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("catalog:", len(sounds), "sounds,", sum(1 for s in sounds if s.get("file")), "with files")


def add_sound(entry: dict) -> dict:
    """Register a sound entry programmatically using the same append-only history contract."""
    rights_val = entry.get("rights") or ("cleared" if entry.get("commercial_ok") else "unverified")
    kind_val = entry.get("kind") or "evergreen"
    source_val = entry.get("source") or "own-recording"
    file_val = entry.get("file")
    sid = entry.get("id") or slug(entry.get("title", ""), entry.get("artist") or "")
    ns = argparse.Namespace(
        title=entry["title"],
        artist=entry.get("artist"),
        kind=kind_val,
        rights=rights_val,
        platform=entry.get("platform") or [],
        mood=entry.get("mood") or entry.get("role"),
        use=entry.get("use"),
        tiktok_id=entry.get("tiktok_id"),
        ig_audio_id=entry.get("ig_audio_id"),
        source=source_val,
        id=sid,
        file=file_val,
        license=entry.get("license"),
        license_url=entry.get("license_url"),
        credit=entry.get("credit"),
    )
    c_add(ns)
    row = next((s for s in state()[1] if s["sound"] == sid), {"sound": sid})
    return {**row, "id": row["sound"]}


def list_sounds() -> list[dict]:
    """Return all sounds currently recorded in the active bank."""
    return [{**s, "id": s["sound"]} for s in state()[1]]


def self_test():
    global BANK
    tmp = tempfile.mkdtemp(prefix="soundbank-selftest-")
    BANK = tmp
    checks = {}

    def ok(fn, **kw):
        try:
            fn(argparse.Namespace(**kw)); return True
        except SystemExit:
            return False
    base = dict(artist="A", kind="evergreen", rights="cleared", platform=["instagram"], mood="calm", use="talking head", tiktok_id=None, ig_audio_id="9", id=None)
    checks["add_needs_source"] = not ok(c_add, title="Bed", source=None, **base)
    checks["add"] = ok(c_add, title="Bed", source="https://x", **base)
    checks["add_duplicate_refused"] = not ok(c_add, title="Bed", source="https://x", **base)
    checks["decide_needs_words"] = not ok(c_decide, sound="bed-a", verdict="keep", sid_said=" ")
    checks["decide"] = ok(c_decide, sound="bed-a", verdict="keep", sid_said="that one")

    def fake(scene):
        return {"data": {"chart_info": {"update_time": 1792022400}, "music_list": [
            {"music_info": {"id_str": "111", "title": "Song", "author": "Band", "user_count": 1000 + scene, "is_original": False, "is_commerce_music": True}}]}}
    c_pull_tiktok(argparse.Namespace(), fetch=fake)
    c_pull_tiktok(argparse.Namespace(), fetch=fake)
    song = next(s for s in state()[1] if s["ids"].get("tiktok") == "111")
    checks["pull_dedupes"] = len(song["sightings"]) == 2 and song["rights"] == "in-app-only" and song["best_rank"] == 1
    checks["in_app_only_blocked_off_platform"] = not ok(c_use, sound=song["sound"], video="VID-x", platform="shorts", post=None)
    checks["in_app_only_ok_on_instagram"] = ok(c_use, sound=song["sound"], video="VID-x", platform="instagram", post=None)
    checks["cleared_ok_anywhere"] = ok(c_use, sound="bed-a", video="VID-x", platform="shorts", post=None)
    checks["result"] = ok(c_result, sound="bed-a", video="VID-x", platform="shorts", at_="7d", views=10, note=None)
    checks["annotate_needs_source"] = not ok(c_annotate, sound=song["sound"], source=None, mood="x", use=None, kind=None)
    checks["annotate"] = ok(c_annotate, sound=song["sound"], source="https://r", mood="soft", use="fall montages", kind=None) and \
        next(s for s in state()[1] if s["sound"] == song["sound"])["mood"] == "soft"
    def fake_search(keyword, offset):
        return {"data": {"search_item_list": [{"aweme_info": {"music": {"id_str": "222", "title": "Happy Dog", "author": "B", "user_count": 50},
                                                              "statistics": {"play_count": 1000}}}]}}
    c_pull_niche(argparse.Namespace(niche="dog", keyword=["dog", "puppy"], pages=1, days=30), fetch=fake_search)
    dog = next(s for s in state()[1] if s["ids"].get("tiktok") == "222")
    checks["pull_niche"] = dog["tags"] == ["dog"] and dog["rights"] == "in-app-only" and dog["best_rank"] == 1
    wav = os.path.join(tmp, "boom.wav")
    open(wav, "wb").write(b"RIFF0000WAVEfmt ")
    fbase = dict(artist=None, kind="meme", platform=None, mood="impact", use=None, tiktok_id=None, ig_audio_id=None, id=None, source="https://y", file=wav, license_url=None, credit=None)
    checks["cleared_file_needs_license"] = not ok(c_add, title="Boom", rights="cleared", license=None, **fbase)
    checks["in_app_file_refused"] = not ok(c_add, title="Boom", rights="in-app-only", license="x", **fbase)
    checks["unverified_file"] = ok(c_add, title="Boom", rights="unverified", license=None, **fbase) and \
        next(s for s in state()[1] if s["sound"] == "boom")["sha256"] == sha256(wav)
    checks["unverified_use_warns_not_blocks"] = ok(c_use, sound="boom", video="VID-x", platform="shorts", post=None)
    checks["verify_ok"] = ok(c_verify)
    open(wav, "ab").write(b"x")
    checks["verify_catches_change"] = not ok(c_verify)
    checks["catalog"] = ok(c_catalog) and "Kept by Sid" in open(os.path.join(tmp, "catalog.md")).read() and "Downloaded library" in open(os.path.join(tmp, "catalog.md")).read()
    shutil.rmtree(tmp)
    passed = all(checks.values())
    print(json.dumps({"passed": passed, "checks": checks}))
    return 0 if passed else 1


def main():
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("add"); s.add_argument("--title", required=True); s.add_argument("--artist"); s.add_argument("--kind", choices=KINDS, required=True)
    s.add_argument("--rights", choices=RIGHTS, required=True); s.add_argument("--platform", action="append", choices=PLATFORMS); s.add_argument("--mood")
    s.add_argument("--use"); s.add_argument("--tiktok-id"); s.add_argument("--ig-audio-id"); s.add_argument("--source"); s.add_argument("--id")
    s.add_argument("--file"); s.add_argument("--license"); s.add_argument("--license-url"); s.add_argument("--credit")
    s = sp.add_parser("import"); s.add_argument("manifest")
    sp.add_parser("verify")
    s = sp.add_parser("sight"); s.add_argument("sound"); s.add_argument("--source", required=True); s.add_argument("--platform", choices=PLATFORMS)
    s.add_argument("--rank", type=int); s.add_argument("--uses", type=int); s.add_argument("--seen-on")
    sp.add_parser("pull-tiktok")
    s = sp.add_parser("pull-niche"); s.add_argument("niche"); s.add_argument("--keyword", action="append", required=True)
    s.add_argument("--pages", type=int, default=2); s.add_argument("--days", type=int, default=30)
    s = sp.add_parser("pull-niche-ig"); s.add_argument("niche"); s.add_argument("--keyword", action="append", required=True)
    s.add_argument("--pages", type=int, default=3)
    s = sp.add_parser("annotate"); s.add_argument("sound"); s.add_argument("--source", required=True); s.add_argument("--mood"); s.add_argument("--use")
    s.add_argument("--tag", dest="tags", action="append"); s.add_argument("--bpm", type=float)
    s.add_argument("--kind", choices=KINDS)
    s = sp.add_parser("decide"); s.add_argument("sound"); s.add_argument("--verdict", choices=["keep", "reject"], required=True); s.add_argument("--sid-said", required=True)
    s = sp.add_parser("use"); s.add_argument("sound"); s.add_argument("--video", required=True); s.add_argument("--platform", choices=PLATFORMS + ["x", "linkedin"], required=True)
    s.add_argument("--post")
    s = sp.add_parser("result"); s.add_argument("sound"); s.add_argument("--video", required=True); s.add_argument("--platform", required=True)
    s.add_argument("--at", dest="at_", choices=CHECKPOINTS, required=True); s.add_argument("--views", type=int); s.add_argument("--note")
    s = sp.add_parser("drop"); s.add_argument("sound"); s.add_argument("--reason", required=True)
    s = sp.add_parser("rights"); s.add_argument("sound"); s.add_argument("--rights", required=True, choices=["in-app-only", "original", "cleared", "unverified"])
    s.add_argument("--reason", required=True); s.add_argument("--license"); s.add_argument("--license-url"); s.add_argument("--credit")
    s = sp.add_parser("shortlist"); s.add_argument("--platform", choices=PLATFORMS); s.add_argument("--rights", choices=RIGHTS)
    s.add_argument("--kind", choices=KINDS); s.add_argument("--limit", type=int, default=30)
    s.add_argument("--style", help="library folder name, e.g. pets-cute, anime-jrock, impact"); s.add_argument("--energy", choices=["low", "medium", "high"])
    s.add_argument("--bpm", help="tempo or range, e.g. 120 or 110-130 (half and double time count)"); s.add_argument("--tag", help="e.g. dog")
    s.add_argument("--files", action="store_true", help="only sounds with a downloaded file")
    sp.add_parser("list"); sp.add_parser("catalog")
    s = sp.add_parser("show"); s.add_argument("sound")
    a = p.parse_args()
    {"add": c_add, "sight": c_sight, "pull-tiktok": c_pull_tiktok, "pull-niche": c_pull_niche, "pull-niche-ig": c_pull_niche_ig, "import": c_import, "verify": c_verify, "annotate": c_annotate, "decide": c_decide, "use": c_use, "result": c_result, "drop": c_drop, "rights": c_rights,
     "shortlist": c_shortlist, "list": c_list, "show": c_show, "catalog": c_catalog}[a.cmd](a)


if __name__ == "__main__":
    main()
