#!/usr/bin/env python3
"""Build a local reel/Short script corpus from creators' YouTube Shorts tabs.

For each channel: list the most recent Shorts, download audio only, transcribe
locally with whisper.cpp (word timings, not billed), and save a transcript with
metadata and simple pacing stats. Audio is cached under shorts/_audio/ (git-ignored
by extension). Re-running skips Shorts that already have a transcript.

Moved from workspace/4-Resources/research/youtube-channels/collect-shorts-corpus.py
(a stub there still runs this file). Output stays in that workspace corpus folder.

Usage:
  python3 collect_shorts_corpus.py                 # all channels, 12 each
  python3 collect_shorts_corpus.py --per 20 --only riley-brown
  python3 collect_shorts_corpus.py --ig-list <corpus>/instagram-saves/saved-reels.tsv
  python3 collect_shorts_corpus.py --recent 7      # list corpus Shorts uploaded in the last 7 days (offline)
  python3 collect_shorts_corpus.py --channel justyn-ai=channel/UCfxlsyfg7wZDTp6ykHAsBCQ \
      --per 500 --sleep 3 --out-root <study>/raw   # one-off creator study, whole Shorts tab
"""
import argparse, json, subprocess, sys, time
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.workspace_layout import resolve_layout


def _default_out() -> Path:
    return resolve_layout().banks_dir / "research/youtube-channels/shorts"


def __getattr__(name: str):
    if name == "ROOT":
        return resolve_layout().workspace_root
    if name == "OUT":
        return _default_out()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
VOCAB = ("Claude, Claude Code, Anthropic, OpenAI, ChatGPT, Codex, Gemini, Opus, Sonnet, GPT, "
         "MCP, Cursor, Blender, DaVinci Resolve, Figma, Perplexity, Grok, xAI, Nvidia, LLM, AI agents.")
MODEL = Path.home() / ".local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin"

# slug -> YouTube handle. These creators cross-post their Instagram reels as Shorts.
CHANNELS = {
    "varun-mayya": "@VarunMayya",
    "riley-brown": "@rileybrownai",
    "100xengineers": "@100xEngineers",
    "chase-h-ai": "@Chase-H-AI",
}


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def list_shorts(handle, n):
    out = run(["yt-dlp", "--socket-timeout", "20", "--flat-playlist", "--playlist-end", str(n),
               "-J", f"https://www.youtube.com/{handle}/shorts"]).stdout
    return [e for e in json.loads(out).get("entries", []) if e.get("id")]


def fetch_meta(vid):
    out = run(["yt-dlp", "--socket-timeout", "20", "-J", "--skip-download",
               f"https://www.youtube.com/shorts/{vid}"]).stdout
    m = json.loads(out)
    return {k: m.get(k) for k in ("id", "title", "description", "duration", "view_count",
                                   "like_count", "comment_count", "upload_date", "channel", "webpage_url")}


def fetch_audio(vid, audio_dir, url=None):
    wav = audio_dir / f"{vid}.wav"
    if wav.exists():
        return wav
    src = audio_dir / f"{vid}.m4a"
    run(["yt-dlp", "--socket-timeout", "20", "-f", "bestaudio[ext=m4a]/bestaudio/best", "-x", "--audio-format", "m4a",
         "-o", str(src), url or f"https://www.youtube.com/shorts/{vid}"])
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ar", "16000", "-ac", "1", str(wav)])
    src.unlink(missing_ok=True)
    return wav


def transcribe(wav, stem):
    run(["whisper-cli", "-m", str(MODEL), "-f", str(wav), "-l", "en", "-ml", "1", "-sow",
         "--prompt", VOCAB, "-oj", "-of", str(stem), "-np"])
    data = json.loads(Path(f"{stem}.json").read_text())
    words = []
    for seg in data.get("transcription", []):
        t = seg["text"].strip()
        if t:
            words.append({"w": t, "start": seg["offsets"]["from"] / 1000, "end": seg["offsets"]["to"] / 1000})
    Path(f"{stem}.json").unlink(missing_ok=True)
    return words


def stats(words, duration):
    text = " ".join(w["w"] for w in words)
    first3 = " ".join(w["w"] for w in words if w["start"] < 3.0)
    spoken = (words[-1]["end"] - words[0]["start"]) if words else 0
    return {
        "word_count": len(words),
        "words_per_second": round(len(words) / spoken, 2) if spoken else None,
        "first_word_at_s": words[0]["start"] if words else None,
        "first_3s_text": first3,
        "duration_s": duration,
    }, text


def collect_instagram(tsv, args, audio_dir):
    """Reels listed in a TSV (code, user, duration_s, plays, taken_at), e.g. Sid's saved reels
    exported through the in-app browser. Single reels download without logging in."""
    import csv, datetime
    out = tsv.parent
    for row in csv.DictReader(tsv.open(), delimiter="\t"):
        code, user = row["code"], row["user"]
        cdir = out / user
        cdir.mkdir(parents=True, exist_ok=True)
        out_json = cdir / f"{code}.json"
        if out_json.exists() and not args.redo:
            continue
        url = f"https://www.instagram.com/reel/{code}/"
        try:
            wav = fetch_audio(code, audio_dir, url)
            words = transcribe(wav, audio_dir / code)
        except subprocess.CalledProcessError as err:
            print(f"[ig:{user}] {code} failed: {err.stderr.strip()[-200:]}", file=sys.stderr)
            continue
        dur = float(row["duration_s"]) if row["duration_s"] else None
        meta = {"id": code, "title": f"@{user} reel {code}", "duration": dur,
                "view_count": int(row["plays"]) if row["plays"] else None, "channel": user,
                "upload_date": datetime.datetime.utcfromtimestamp(int(row["taken_at"])).strftime("%Y%m%d"),
                "webpage_url": url, "source": "instagram-saved"}
        st, text = stats(words, dur)
        out_json.write_text(json.dumps({"meta": meta, "stats": st, "words": words}, indent=1))
        (cdir / f"{code}.txt").write_text(f"# {meta['title']}\n{url} | {meta['view_count']} plays | {dur}s | "
                                          f"{meta['upload_date']}\n\n{text}\n")
        print(f"[ig:{user}] {code} {st['word_count']}w {dur}s {meta['view_count']}p")


def list_recent(out, days):
    """Offline: corpus Shorts uploaded in the last `days` days, with views against the creator median."""
    import datetime, statistics
    cutoff = (datetime.date.today() - datetime.timedelta(days=days)).strftime("%Y%m%d")
    rows = []
    for slug in CHANNELS:
        metas = []
        for f in sorted((out / slug).glob("*.json")):
            try:
                metas.append(json.loads(f.read_text())["meta"])
            except (ValueError, KeyError):
                continue
        views = [m["view_count"] for m in metas if m.get("view_count")]
        median = statistics.median(views) if views else None
        for m in metas:
            if (m.get("upload_date") or "") >= cutoff:
                v = m.get("view_count")
                rows.append({"creator": slug, "id": m.get("id"), "title": m.get("title"),
                             "upload_date": m.get("upload_date"), "views": v,
                             "x_creator_median": round(v / median, 2) if v and median else None,
                             "url": m.get("webpage_url")})
    rows.sort(key=lambda r: (r["x_creator_median"] or 0), reverse=True)
    print(json.dumps(rows, indent=1))


def main():
    default_out = _default_out()
    ap = argparse.ArgumentParser()
    ap.add_argument("--per", type=int, default=12)
    ap.add_argument("--only")
    ap.add_argument("--redo", action="store_true", help="re-transcribe Shorts that already have output")
    ap.add_argument("--ig-list", type=Path, help="TSV of Instagram reels to transcribe instead of YouTube channels")
    ap.add_argument("--out-root", type=Path, default=None, help=f"corpus folder (default {default_out})")
    ap.add_argument("--recent", type=int, metavar="DAYS", help="list corpus Shorts from the last DAYS days and exit (no network)")
    ap.add_argument("--channel", action="append", metavar="SLUG=HANDLE",
                    help="collect this channel instead of the corpus list (handle like @name or channel/UC...); repeatable")
    ap.add_argument("--sleep", type=float, default=0, help="seconds to wait between Shorts (avoids YouTube 429s on big runs)")
    args = ap.parse_args()
    out_root = args.out_root or default_out
    if args.recent is not None:
        return list_recent(out_root, args.recent)
    audio_dir = out_root / "_audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    if args.ig_list:
        return collect_instagram(args.ig_list, args, audio_dir)
    channels = dict(c.split("=", 1) for c in args.channel) if args.channel else CHANNELS
    for slug, handle in channels.items():
        if args.only and slug != args.only:
            continue
        cdir = out_root / slug
        cdir.mkdir(parents=True, exist_ok=True)
        try:
            entries = list_shorts(handle, args.per)
        except subprocess.CalledProcessError as e:
            print(f"[{slug}] listing failed: {e.stderr.strip()[-200:]}", file=sys.stderr)
            continue
        for e in entries:
            vid = e["id"]
            out_json = cdir / f"{vid}.json"
            if out_json.exists() and not args.redo:
                continue
            try:
                meta = fetch_meta(vid)
                wav = fetch_audio(vid, audio_dir)
                words = transcribe(wav, audio_dir / vid)
            except subprocess.CalledProcessError as err:
                print(f"[{slug}] {vid} failed: {err.stderr.strip()[-200:]}", file=sys.stderr)
                continue
            st, text = stats(words, meta.get("duration"))
            out_json.write_text(json.dumps({"meta": meta, "stats": st, "words": words}, indent=1))
            (cdir / f"{vid}.txt").write_text(f"# {meta['title']}\n{meta['webpage_url']} | {meta['view_count']} views | "
                                             f"{meta['duration']}s | {meta['upload_date']}\n\n{text}\n")
            print(f"[{slug}] {vid} {st['word_count']}w {meta['duration']}s {meta['view_count']}v  {meta['title'][:60]}")
            time.sleep(args.sleep)


if __name__ == "__main__":
    main()
