#!/usr/bin/env python3
"""Promote an approved review cut to the project's upload file: exports/master/, episode-asset-v1 name, verify.json.

    promote_master.py <VID> --src exports/review/<cut>.mp4 --scene-id <id> [--aspect 9x16] [--lines <lines.json>]
                      [--cover cover.png [--cover alt-b.png ...]] [--supersedes <path>] [--note "..."]
                      [--captions <srt> [--lang en]] [--description <txt>] [--chapters <md|txt>] [--thumbnail <png>]
                      [--encode auto|always|never] [--hardlink] [--muse] [--allow-low-bitrate "why"] [--max-mb N]
    promote_master.py <VID> --attach-to exports/master/<scene-id>--publish-master--<aspect>--rNNN.mp4
                      [--captions ...] [--description ...] [--chapters ...] [--thumbnail ...] [--cover ...] [--muse]

Sid 2026-10-14: the final version gets one fixed place and name before it is posted, the same for every video.
- Place: <VID>/exports/master/ holds only upload files. Review cuts stay in exports/review/ (never moved: posting
  prompts or receipts may point at them).
- Name: <scene-id>--publish-master--<aspect>--rNNN.mp4 (produce-video-assets/references/episode-asset-ontology.md).
  One current master per (scene-id, aspect). A version with a different job gets its own scene-id, for example
  `explainer-part1` and `explainer-part2` (Shorts have one music master for every platform since 2026-10-18).
  rNNN is the next free revision for that name; an existing file is never overwritten.
- Checks, written to <name>.verify.json beside it: format, duration, integrated loudness and true peak (target
  -14 LUFS, at or below -1 dBTP), black runs, and, with --lines, a whisper transcript match against the script lines
  (narrate-and-integrate/scripts/align_master.py), and the picture bitrate (below). Exit 1 if a check fails; the file is
  still written for inspection. There is no size cap on the master (2026-12-02, below); --max-mb N adds one on request.
- Quality (Sid 2026-12-02: "the videos have poor quality ... the ones published on these platforms are also of poor
  quality"). Until then a 48 MB Muse cap made every Short master a two-pass 1.8-4 Mb/s re-encode of a 17-30 Mb/s
  review cut, and that file went to every platform. Now the master is the delivery file for YouTube, LinkedIn, X,
  TikTok and Instagram: 1080x1920 (or the cut's own 1080p+ size), H.264 High, 4:2:0, closed GOP, x264 -preset slow
  -crf 17 capped at 16 Mb/s (maxrate 16M, bufsize 32M), AAC 256k 48 kHz, moov atom first (faststart).
  --encode auto (default) byte-copies a cut that is already inside that spec and encodes any other; always encodes;
  never byte-copies (a backfill of an already published file; --hardlink implies it). A source whose picture is
  below 6 Mb/s at 1080p (a squeezed posting copy, not the review cut) fails the check unless --allow-low-bitrate "why".
- --muse: Muse can't move files of 50 MB or more. For a manual Muse post, a separate copy under 47 MB (same
  resolution, two-pass, checked to be the same video) is written to publish/muse/<master stem>--muse.mp4 and recorded
  in verify.json `muse_copy`. It is never the master, never in exports/master/, and never posted by our own tools.
- A loop Short (--loop, or a review cut whose verify.json has a `loop` block): the join is checked on the master itself
  (lib/motion/seam.py) and written as verify.json `loop`; releases.py record tags its posts with experiment loop-shorts.
- --cover copies the cover / thumbnail images next to the master (Sid 2026-10-14: the poster sits right beside the
  video): the first as <scene-id>--cover--<aspect>--rNNN.png (default cover on every platform), the rest as
  <scene-id>--cover-b/-c/...--<aspect>--rNNN.png (extra YouTube Test & Compare thumbnails). Covers shared by several
  masters go under the first scene-id; pass --cover only once.
- Registers the master in content-manifest.yaml render_outputs (asset_role publish-master, lifecycle current), and
  marks an earlier current master with the same scene-id and aspect as superseded.
- Upload attachments sit beside the master too (WC-18, 2026-10-15), each copied byte for byte and sha256'd into the
  verify.json `attachments` list: --captions as <scene-id>--captions--<lang>--<aspect>--rNNN.srt, --description as
  <scene-id>--description--rNNN.txt, --chapters as <scene-id>--chapters--rNNN.txt and --thumbnail (the 16:9 YouTube
  thumbnail, e.g. from thumbnail-studio/videos/<VID>/upload/) as <scene-id>--thumbnail--<aspect>--rNNN.png. Covers are
  hashed into the same list.
- --attach-to adds attachments to an already promoted master (same rNNN) without touching the video, its checks or
  the manifest. An existing attachment with the same bytes is kept; one with different bytes is refused.
- The master gate runs before anything is copied (2026-10-17 audit: a master was promoted with no cut QA and with one
  of Sid's notes still open). approvals.rough_cut must be approved; a long-form cut whose name carries an edit version
  (rough-cut-v26c.mp4) and whose project keeps edit/notes-ledger.json must pass qa_gate.py --master for that version
  (cut QA, cut review, every note verified including notes on that version, Sid's final watch); a Short's cut needs a
  passing verify or Short QA report for its version. Where the gate can't apply (a backfill of an already published
  file, a fully synthetic video with no edit ledger), pass --gate-waiver "why" --sid-said "his words"; both are written
  into verify.json. --dry-run runs the gate and the naming only, and writes nothing.
- Superseding marks the earlier master primary: false, historical: true with a historical_note, and every entry carries
  scene_id, so the validator sees one primary per scene and aspect. --fix-manifest applies the same to the entries
  already there (the Haiku r001/r004 records) and writes nothing else.
- With --encode never the master is a byte copy, so an already published file can be promoted as is (backfill).
  --hardlink links instead of copying when source and master share a volume (saves disk for multi-GB long-form
  masters; never edit the source in place afterwards) and implies --encode never. --max-mb N is an optional size
  check (off by default).
- A Hinglish language version (2026-11-23; Sid: Hinglish versions live inside the English project): its scene-id ends
  in -hinglish (short-hinglish, part3-hinglish, elon2008-p1-hinglish). Its gate reads the manifest's
  languages.hinglish.approvals.rough_cut (not the English approvals.rough_cut), needs a QA sidecar beside the cut
  (.qa.json or .verify.json) and, when languages.hinglish.review_render.sha256 is set, that the cut is that file.
  Captions default to --lang hi-Latn (Roman-script Hinglish). After promotion, languages.hinglish.master
  {scene_id, path, sha256} is written through tools/pipeline/language_version.py when it exists.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile
from datetime import date
from pathlib import Path

from tools.shared.paths import plugin_root

PLUGIN = plugin_root()
sys.path.insert(0, str(PLUGIN))
from tools.shared.hashing import sha256_file  # noqa: E402
from tools.editing.longform.qa_gate import check as qa_check, is_short, short_check, version_of  # noqa: E402

ALIGN = PLUGIN / "skills/narrate-and-integrate/scripts/align_master.py"
HINGLISH_SCENE_RE = re.compile(r"(?:^|-)hinglish(?:-|$)")   # same rule as releases.py language_for_asset


def is_hinglish(scene_id):
    return bool(scene_id and HINGLISH_SCENE_RE.search(scene_id))


def language_block(proj, lang="hinglish"):
    """The manifest's languages.<lang> block ({} when absent)."""
    man = proj / "content-manifest.yaml"
    if not man.is_file():
        return {}
    import yaml
    data = yaml.safe_load(man.read_text()) or {}
    block = ((data.get("languages") or {}).get(lang)) if isinstance(data, dict) else None
    return block if isinstance(block, dict) else {}


def hinglish_gate(proj, src):
    """(passed, blocked) for a Hinglish master: the language version's own approvals and QA, not the English ones."""
    blocked, passed = [], []
    block = language_block(proj)
    if block.get("parts"):
        matches = [part for part in block["parts"].values()
                   if part.get("review_render", {}).get("path")
                   and (proj / part["review_render"]["path"]).resolve() == src.resolve()]
        if len(matches) != 1:
            return [], ["Hinglish cut must match exactly one part's recorded review_render"]
        block = matches[0]
    if not block:
        return passed, ["no languages.hinglish block in content-manifest.yaml (scaffold the language version first: "
                        "tools/localize scaffold / tools/pipeline/language_version.py init)"]
    rough = (block.get("approvals") or {}).get("rough_cut") or ""
    rough = str(rough.get("status", "")) if isinstance(rough, dict) else str(rough)
    if rough.lower().startswith("approved"):
        passed.append("Hinglish rough cut approved")
    else:
        blocked.append(f"languages.hinglish.approvals.rough_cut is {rough or 'missing'!r}, not approved: Sid watches and "
                       "approves the Hinglish cut first")
    sidecars = [src.with_suffix(ext) for ext in (".qa.json", ".verify.json")]
    found = [p for p in sidecars if p.is_file()]
    if not found:
        blocked.append(f"no QA report beside {src.name} (.qa.json or .verify.json from the Hinglish QA profile)")
    else:
        report = json.loads(found[0].read_text())
        if (report.get("result") == "fail" or report.get("passed") is False
                or report.get("failures") or report.get("failed")):
            blocked.append(f"QA report {found[0].name} has failures")
        else:
            passed.append(f"QA report {found[0].name}")
    want = str(((block.get("review_render") or {}).get("sha256")) or "")
    if want:
        got = sha256_file(src)
        (passed if got == want else blocked).append(
            "cut is the recorded languages.hinglish.review_render" if got == want else
            f"{src.name} sha256 {got[:12]} is not the recorded languages.hinglish.review_render {want[:12]}")
    return passed, blocked


def record_language_master(proj, scene_id, rel_path, sha, src=None):
    """Write languages.hinglish.master through tools/pipeline/language_version.py (one writer for that block).
    Returns a note for the output; never edits the manifest itself."""
    try:
        from tools.pipeline import language_version as lv   # helper A's tool; absent until it is merged
    except ImportError:
        return "languages.hinglish.master not recorded: tools/pipeline/language_version.py isn't merged yet; record it there"
    fields = {"master.scene_id": scene_id, "master.path": str(rel_path), "master.sha256": sha}
    part = None
    parts = language_block(proj).get("parts", {})
    if parts:
        matches = [key for key, value in parts.items() if src is not None
                   and value.get("review_render", {}).get("path")
                   and (proj / value["review_render"]["path"]).resolve() == src.resolve()]
        if len(matches) != 1:
            raise ValueError("Hinglish master must match exactly one part's review_render")
        part = matches[0]
    for name in ("set_fields", "set_values", "set"):
        fn = getattr(lv, name, None)
        if callable(fn):
            try:
                fn(proj, "hinglish", fields, part=part)
                return "languages.hinglish.master recorded"
            except TypeError:
                continue
    return "languages.hinglish.master not recorded: language_version.py has no set_fields(project, lang, fields)"
ARCHIVED = ("superseded", "rejected", "archived")


def master_gate(proj, src, waiver=None, sid_said=None, scene_id=None):
    """The master gate for promoting `src`. Returns (ok, record); the record goes into verify.json."""
    if is_hinglish(scene_id):
        passed, blocked = hinglish_gate(proj, src)
        record = {"version": version_of(src.name), "language": "hinglish", "passed": passed, "blocked": blocked}
        if blocked and waiver:
            if not (sid_said or "").strip():
                sys.exit("--gate-waiver needs --sid-said with Sid's own words")
            record.update(waiver=waiver, sid_said=sid_said)
            return True, record
        return not blocked, record
    blocked, passed = [], []
    man = proj / "content-manifest.yaml"
    txt = man.read_text() if man.is_file() else ""
    rough = re.search(r"^  rough_cut:\s*(.*)$", txt, re.M)
    rough_value = rough.group(1).strip().strip("\"'") if rough else ""
    if rough_value.lower().startswith("approved"):
        passed.append("rough cut approved")
    else:
        blocked.append(f"approvals.rough_cut is {rough_value or 'missing'!r}, not approved: Sid approves the cut first")
    ver = version_of(src.name)
    if is_short(str(proj)):
        if not ver:
            blocked.append(f"the Short cut {src.name} has no -vN version, so its verify report can't be matched")
        else:
            ok, msg = short_check(str(proj), ver)
            (passed if ok else blocked).append(msg)
    elif (proj / "edit/notes-ledger.json").is_file():
        if not ver:
            blocked.append(f"the cut {src.name} has no -vNN version, so the edit gates can't be checked for it")
        else:
            ok, msg = qa_check(str(proj), ver, master=True)
            (passed if ok else blocked).append(msg)
    else:
        blocked.append("no edit/notes-ledger.json: the long-form master gate (cut QA, cut review, notes, final watch) "
                       "has nothing to check for this cut")
    record = {"version": ver, "passed": passed, "blocked": blocked}
    if blocked and waiver:
        if not (sid_said or "").strip():
            sys.exit("--gate-waiver needs --sid-said with Sid's own words")
        record.update(waiver=waiver, sid_said=sid_said)
        return True, record
    return not blocked, record


def rewrite_render_outputs(txt, fn):
    """Apply fn(entry_lines) -> entry_lines to each `- ` entry of the top-level render_outputs list (text edit, keeps comments)."""
    lines = txt.split("\n")
    try:
        start = next(i for i, l in enumerate(lines) if re.match(r"^render_outputs:\s*$", l))
    except StopIteration:
        return txt
    end = next((i for i in range(start + 1, len(lines)) if lines[i] and not lines[i].startswith((" ", "-", "#"))), len(lines))
    body, out, cur = lines[start + 1:end], [], None
    first = next((l for l in body if re.match(r"^ *- ", l)), "- ")
    ind = first[: len(first) - len(first.lstrip(" "))]      # "- id:" or "  - id:" list styles both occur
    for l in body:
        if l.startswith(ind + "- "):
            if cur is not None:
                out.extend(fn(cur))
            cur = [l]
        elif cur is not None:
            cur.append(l)
        else:
            out.append(l)
    if cur is not None:
        out.extend(fn(cur))
    return "\n".join(lines[:start + 1] + out + lines[end:])


def key_re(entry, key):
    """A top-level key of this list entry only ("- key:" on its first line or the entry's own key indent), never a nested one."""
    ind = " " * (len(entry[0]) - len(entry[0].lstrip(" ")))
    return re.compile(rf"^(?P<lead>{ind}- |{ind}  ){re.escape(key)}:\s*(?P<value>.*)$")


def field(entry, key):
    for l in entry:
        m = key_re(entry, key).match(l)
        if m:
            return m["value"].strip().strip("\"'")
    return None


def set_field(entry, key, value, after=None):
    for i, l in enumerate(entry):
        m = key_re(entry, key).match(l)
        if m:
            entry[i] = f"{m['lead']}{key}: {value}"
            return entry
    pad = " " * (len(entry[0]) - len(entry[0].lstrip(" ")) + 2)   # the entry's key indent, under "- "
    pos = len(entry)
    if after:
        pos = next((i + 1 for i, l in enumerate(entry) if key_re(entry, after).match(l)), pos)
    while pos > 0 and not entry[pos - 1].strip():   # keep trailing blank lines after the entry
        pos -= 1
    entry.insert(pos, f"{pad}{key}: {value}")
    return entry


def normalize_master_entry(entry, superseded_by=None):
    """One publish-master entry: add scene_id from its file name; a superseded/archived one stops being primary and is
    marked historical (it stays in exports/master/: Release records and receipts point at it)."""
    path = field(entry, "path") or ""
    m = MASTER_RE.match(Path(path).name)
    if not path.startswith("exports/master/") or not m:
        return entry
    if not field(entry, "scene_id"):
        set_field(entry, "scene_id", m["scene"], after="id")
    if superseded_by and field(entry, "lifecycle_status") == "current":
        set_field(entry, "lifecycle_status", "superseded")
    if field(entry, "lifecycle_status") in ARCHIVED:
        set_field(entry, "primary", "false")
        set_field(entry, "historical", "true", after="primary")
        if not field(entry, "historical_note"):
            note = (f"superseded by {superseded_by} on {date.today().isoformat()}" if superseded_by else
                    "superseded upload file; kept in exports/master/ because Release records and receipts point at it")
            set_field(entry, "historical_note", f"\"{note}\"", after="historical")
    return entry


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(p):
    d = json.loads(sh(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
                       "-of", "json", str(p)]).stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    return {"w": v["width"], "h": v["height"], "fps": v["r_frame_rate"], "duration_s": round(float(d["format"]["duration"]), 2),
            "audio": any(s["codec_type"] == "audio" for s in d["streams"])}


def loudness(p):
    """Integrated loudness and true peak, or None for both when the file has no audio (a silent clip)."""
    e = sh(["ffmpeg", "-hide_banner", "-i", str(p), "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
    lufs, peak = re.findall(r"I:\s+(-?[\d.]+) LUFS", e), re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e)
    return {"lufs": float(lufs[-1]) if lufs else None, "true_peak_db": float(peak[-1]) if peak else None}


def black_runs(p):
    return sh(["ffmpeg", "-hide_banner", "-i", str(p), "-vf", "blackdetect=d=0.1:pix_th=0.08", "-an", "-f", "null", "-"]).stderr.count("black_start")


# The delivery spec every platform gets (2026-12-02). YouTube asks 8 Mb/s for 1080p30 and 12 for 1080p60; Instagram
# allows 25 Mb/s and 300 MB; LinkedIn 500 MB; X 512 MB+. 16 Mb/s keeps fine text and gradients clean through each
# platform's own re-encode.
DELIVERY_MAXRATE_K = 16000
DELIVERY_VIDEO = ["-c:v", "libx264", "-preset", "slow", "-crf", "17", "-maxrate", f"{DELIVERY_MAXRATE_K}k",
                  "-bufsize", f"{DELIVERY_MAXRATE_K * 2}k", "-profile:v", "high", "-pix_fmt", "yuv420p",
                  "-x264-params", "open-gop=0"]
DELIVERY_AUDIO = ["-c:a", "aac", "-b:a", "256k", "-ar", "48000"]
LOW_BITRATE_K = 6000          # below this at 1080p the picture is a squeezed copy, not a review cut
MUSE_MAX_BYTES = 47 * 1000 * 1000


def stream_info(p):
    """Codec details for the delivery check: video codec, profile, pixel format, picture kb/s, audio codec and rate,
    and whether the moov atom is at the front."""
    d = json.loads(sh(["ffprobe", "-v", "error", "-show_entries",
                       "format=bit_rate:stream=codec_type,codec_name,profile,pix_fmt,bit_rate,sample_rate,width,height",
                       "-of", "json", str(p)]).stdout or "{}")
    streams = d.get("streams") or []
    v = next((x for x in streams if x.get("codec_type") == "video"), {})
    a = next((x for x in streams if x.get("codec_type") == "audio"), {})
    vk = int(v.get("bit_rate") or 0) or max(0, int((d.get("format") or {}).get("bit_rate") or 0) - int(a.get("bit_rate") or 0))
    with open(p, "rb") as f:
        head = f.read(1 << 16)
    moov, mdat = head.find(b"moov"), head.find(b"mdat")
    return {"vcodec": v.get("codec_name"), "profile": v.get("profile"), "pix_fmt": v.get("pix_fmt"),
            "w": int(v.get("width") or 0), "h": int(v.get("height") or 0), "video_kbps": vk // 1000,
            "acodec": a.get("codec_name"), "audio_kbps": int(a.get("bit_rate") or 0) // 1000,
            "sample_rate": int(a.get("sample_rate") or 0), "faststart": moov != -1 and (mdat == -1 or moov < mdat)}


def delivery_gaps(info):
    """Why a file is outside the delivery spec (empty: byte-copy it)."""
    out = []
    if info["vcodec"] != "h264" or (info["profile"] or "").lower() != "high":
        out.append(f"video {info['vcodec']} {info['profile']}, not H.264 High")
    if info["pix_fmt"] != "yuv420p":
        out.append(f"pixel format {info['pix_fmt']}")
    if info["video_kbps"] > DELIVERY_MAXRATE_K * 1.05:
        out.append(f"picture {info['video_kbps']} kb/s over {DELIVERY_MAXRATE_K}")
    if info["acodec"] and (info["acodec"] != "aac" or info["sample_rate"] > 48000 or info["audio_kbps"] > 330):
        out.append(f"audio {info['acodec']} {info['audio_kbps']} kb/s {info['sample_rate']} Hz")
    if not info["faststart"]:
        out.append("moov atom not at the front")
    return out


def encode_master(src, dst):
    """The delivery encode: x264 slow CRF 17 capped at 16 Mb/s, AAC 256k 48 kHz, faststart. Written to a temp name
    beside dst and renamed, so a failed encode leaves nothing in exports/master/."""
    tmp = dst.with_name(f".encoding-{dst.name}")
    try:
        r = sh(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?", *DELIVERY_VIDEO,
                *DELIVERY_AUDIO, "-movflags", "+faststart", str(tmp)])
        if r.returncode:
            raise RuntimeError(f"delivery encode failed: {r.stderr.strip()[-300:]}")
        tmp.replace(dst)
    finally:
        tmp.unlink(missing_ok=True)


def make_muse_copy(proj, master, max_bytes=MUSE_MAX_BYTES):
    """A Muse-sized copy of a master for manual posting: publish/muse/<master stem>--muse.mp4, same resolution, two-pass
    at the highest rate under max_bytes, checked to be the same video. Returns the verify.json `muse_copy` row."""
    from tools.posting.shared.transport import check_same_video
    out = proj / "publish/muse" / f"{master.stem}--muse.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    dur = probe(master)["duration_s"]
    vk = int(min(DELIVERY_MAXRATE_K, max_bytes * 8 * 0.95 / dur / 1000 - 192))
    if vk < 500:
        raise RuntimeError(f"{master.name} is too long for a {max_bytes // 1000000} MB Muse copy ({vk} kb/s)")
    with tempfile.TemporaryDirectory() as tmp:
        common = ["-c:v", "libx264", "-preset", "slow", "-b:v", f"{vk}k", "-maxrate", f"{int(vk * 1.3)}k",
                  "-bufsize", f"{vk * 2}k", "-profile:v", "high", "-pix_fmt", "yuv420p", "-passlogfile", str(Path(tmp) / "x264")]
        for cmd in (["-pass", "1", "-an", "-f", "mp4", os.devnull],
                    ["-pass", "2", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]):
            r = sh(["ffmpeg", "-v", "error", "-y", "-i", str(master), *common, *cmd])
            if r.returncode:
                raise RuntimeError(f"Muse copy failed: {r.stderr.strip()[-300:]}")
    if out.stat().st_size >= max_bytes:
        raise RuntimeError(f"Muse copy is {out.stat().st_size / 1e6:.1f} MB, not under {max_bytes / 1e6:.0f} MB")
    check_same_video(out, master)
    return {"file": str(out.relative_to(proj)), "sha256": sha256_file(out), "bytes": out.stat().st_size,
            "video_kbps": vk, "note": "Muse-only copy; the master is the upload file for every platform"}


MASTER_RE = re.compile(r"^(?P<scene>[a-z0-9]+(?:-[a-z0-9]+)*)--publish-master--(?P<aspect>[0-9x]+)--r(?P<rev>\d{3})\.mp4$")


def resolve(proj, value):
    return Path(value) if Path(value).is_absolute() else proj / value


def attachment_names(a, scene, aspect, rev):
    """(kind, source arg, destination file name) for every attachment flag given."""
    r = f"r{rev:03d}"
    out = []
    if a.captions:
        if not a.lang:
            a.lang = "hi-Latn" if is_hinglish(scene) else "en"
        if not re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9]+)?", a.lang):
            sys.exit("--lang must be a language code such as en, pt-br or hi-Latn")
        out.append(("captions", a.captions, f"{scene}--captions--{a.lang}--{aspect}--{r}{Path(a.captions).suffix.lower() or '.srt'}"))
    if a.description:
        out.append(("description", a.description, f"{scene}--description--{r}.txt"))
    if a.chapters:
        out.append(("chapters", a.chapters, f"{scene}--chapters--{r}.txt"))
    if a.thumbnail:
        out.append(("thumbnail", a.thumbnail, f"{scene}--thumbnail--{aspect}--{r}{Path(a.thumbnail).suffix.lower() or '.png'}"))
    return out


def place_attachments(proj, out_dir, items, problems):
    """Copy each attachment beside the master. Never overwrite different bytes; identical bytes are kept."""
    placed = []
    for kind, value, name in items:
        src = resolve(proj, value)
        if not src.is_file():
            problems.append(f"no such {kind}: {value}")
            continue
        dst = out_dir / name
        sha = sha256_file(src)
        if dst.exists():
            if sha256_file(dst) != sha:
                problems.append(f"{name} already exists with different bytes; promote a new revision instead")
                continue
        else:
            shutil.copy2(src, dst)
        placed.append({"kind": kind, "file": name, "sha256": sha,
                       "source": str(src.relative_to(proj)) if src.is_relative_to(proj) else str(src)})
    return placed


def merge_attachments(existing, new):
    by_file = {row["file"]: row for row in existing or []}
    for row in new:
        by_file[row["file"]] = row
    return sorted(by_file.values(), key=lambda row: row["file"])


def attach(a, proj):
    """--attach-to: add upload attachments to an already promoted master; the video and its checks are untouched."""
    master = resolve(proj, a.attach_to).resolve()
    m = MASTER_RE.match(master.name)
    if not master.is_file() or not m or master.parent != proj / "exports/master":
        sys.exit(f"--attach-to must be an existing exports/master/<scene-id>--publish-master--<aspect>--rNNN.mp4: {master}")
    scene, aspect, rev = m["scene"], m["aspect"], int(m["rev"])
    vpath = master.with_suffix(".verify.json")
    if not vpath.is_file():
        sys.exit(f"no verify.json beside the master: {vpath.name}")
    verify = json.loads(vpath.read_text())
    items = attachment_names(a, scene, aspect, rev)
    for i, c in enumerate(a.cover):
        role = "cover" if i == 0 else f"cover-{chr(ord('a') + i)}"
        items.append(("cover", c, f"{scene}--{role}--{aspect}--r{rev:03d}{Path(c).suffix.lower()}"))
    if not items and not a.muse:
        sys.exit("--attach-to needs at least one of --captions, --description, --chapters, --thumbnail, --cover, --muse")
    problems = []
    if a.muse:   # a Muse-sized copy of an existing master (publish/muse/), e.g. for a master promoted before 2026-12-02
        try:
            verify["muse_copy"] = make_muse_copy(proj, master)
        except RuntimeError as exc:
            problems.append(str(exc))
    placed = place_attachments(proj, master.parent, items, problems)
    verify["attachments"] = merge_attachments(verify.get("attachments"), placed)
    covers = [row["file"] for row in placed if row["kind"] == "cover"]
    if covers:
        verify["covers"] = sorted(set(verify.get("covers") or []) | set(covers))
    vpath.write_text(json.dumps(verify, indent=1))
    print(json.dumps({"master": str(master.relative_to(proj)), "verify": str(vpath.relative_to(proj)),
                      "attachments": [row["file"] for row in placed], "problems": problems}))
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path); ap.add_argument("--src", help="approved cut to promote (required unless --attach-to)")
    ap.add_argument("--scene-id", help="lowercase-kebab scene id (required unless --attach-to)"); ap.add_argument("--aspect", default="9x16")
    ap.add_argument("--lines", help="lines.json [{n, text}] for the transcript check")
    ap.add_argument("--cover", action="append", default=[], help="cover / thumbnail image; first = default, rest = test variants")
    ap.add_argument("--supersedes"); ap.add_argument("--note", default="")
    ap.add_argument("--captions", help="captions file (.srt/.vtt) to promote beside the master")
    ap.add_argument("--lang", help="captions language code (default en; hi-Latn for a -hinglish scene-id)")
    ap.add_argument("--description", help="upload description (.txt)")
    ap.add_argument("--chapters", help="chapters list (.md or .txt), promoted as .txt")
    ap.add_argument("--thumbnail", help="upload thumbnail image, e.g. thumbnail-studio/videos/<VID>/upload/<file>.png")
    ap.add_argument("--max-mb", type=float, default=0, help="optional size check in MB (default off; masters have no cap)")
    ap.add_argument("--encode", choices=("auto", "always", "never"), default="auto",
                    help="auto (default): byte-copy a cut already at the delivery spec, else encode it (x264 slow CRF 17, "
                         "16 Mb/s cap, AAC 256k, faststart); always; never (backfill of a published file)")
    ap.add_argument("--allow-low-bitrate", metavar="WHY", help="promote a source whose picture is under 6 Mb/s at 1080p")
    ap.add_argument("--muse", action="store_true", help="also write a <47 MB Muse copy to publish/muse/ (never the master)")
    ap.add_argument("--hardlink", action="store_true", help="hard-link the source instead of copying (same volume only; "
                    "implies --encode never)")
    ap.add_argument("--loop", action="store_true", help="a loop Short: check the join (lib/motion/seam.py) and record it; "
                    "automatic when the review cut's verify.json has a loop block. releases.py tags its posts loop-shorts")
    ap.add_argument("--attach-to", help="existing master in exports/master/ to add attachments to (no new revision)")
    ap.add_argument("--gate-waiver", help="why the master gate can't apply to this cut (needs --sid-said)")
    ap.add_argument("--sid-said", help="Sid's own words approving the waiver")
    ap.add_argument("--dry-run", action="store_true", help="run the gate and print the planned name; write nothing")
    ap.add_argument("--fix-manifest", action="store_true",
                    help="only normalize existing publish-master entries (scene_id; superseded ones not primary, historical)")
    a = ap.parse_args()
    proj = a.project.resolve()
    if a.fix_manifest:
        man = proj / "content-manifest.yaml"
        before = man.read_text()
        after = rewrite_render_outputs(before, normalize_master_entry)
        if after != before:
            man.write_text(after)
        print(json.dumps({"manifest": str(man.relative_to(proj)), "changed": after != before}))
        return 0
    if a.attach_to:
        return attach(a, proj)
    if not a.src or not a.scene_id:
        sys.exit("--src and --scene-id are required (or use --attach-to to add files to an existing master)")
    src = (proj / a.src) if not Path(a.src).is_absolute() else Path(a.src)
    if not src.is_file():
        sys.exit(f"no such cut: {src}")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", a.scene_id):
        sys.exit("--scene-id must be lowercase-kebab")
    if a.sid_said and not a.gate_waiver:
        sys.exit("--sid-said only goes with --gate-waiver")
    gate_ok, gate = master_gate(proj, src, a.gate_waiver, a.sid_said, a.scene_id)
    out_dir = proj / "exports/master"
    stem = f"{a.scene_id}--publish-master--{a.aspect}"
    rev = 1 + max([int(m.group(1)) for f in out_dir.glob(f"{stem}--r*.mp4") if (m := re.search(r"--r(\d{3})\.mp4$", f.name))] or [0])
    dst = out_dir / f"{stem}--r{rev:03d}.mp4"
    if a.dry_run or not gate_ok:
        print(json.dumps({"would_promote": str(dst.relative_to(proj)), "gate_ok": gate_ok, "gate": gate}, indent=1))
        if not gate_ok:
            print("Master gate: not promoted. Clear the blocked items above, or, where the gate can't apply, pass "
                  "--gate-waiver \"why\" --sid-said \"his words\".", file=sys.stderr)
        return 0 if gate_ok else 1
    out_dir.mkdir(parents=True, exist_ok=True)
    src_info = stream_info(src)
    gaps = delivery_gaps(src_info)
    mode = "never" if a.hardlink else a.encode
    encoded = mode == "always" or (mode == "auto" and bool(gaps))
    if encoded:
        print(f"encoding the delivery master ({'; '.join(gaps) or 'always'})", file=sys.stderr)
        encode_master(src, dst)
    else:
        linked = False
        if a.hardlink:
            try:
                os.link(src, dst)
                linked = True
            except OSError as exc:
                print(f"hardlink failed ({exc}); copying instead", file=sys.stderr)
        if not linked:
            shutil.copy2(src, dst)
    sha = sha256_file(dst)
    dst_info = stream_info(dst)
    fmt, loud, black = probe(dst), loudness(dst), black_runs(dst)
    problems = []
    # Any resolution with the right ratio passes (a 3840x2160 YouTube upload is 16x9); below 1080 on the short side does not.
    want = {"9x16": (9, 16), "16x9": (16, 9), "1x1": (1, 1)}.get(a.aspect)
    if want and (fmt["w"] * want[1] != fmt["h"] * want[0] or min(fmt["w"], fmt["h"]) < 1080):
        problems.append(f"size {fmt['w']}x{fmt['h']} is not {a.aspect} at 1080p or above")
    if not fmt["audio"]:
        problems.append("no audio stream")
    if loud["lufs"] is not None and abs(loud["lufs"] + 14) > 1:
        problems.append(f"loudness {loud['lufs']} LUFS, target -14 +/- 1")
    if loud["true_peak_db"] is not None and loud["true_peak_db"] > -1.0:
        problems.append(f"peak {loud['true_peak_db']} dB, above -1")
    if black:
        problems.append(f"{black} black run(s)")
    mb = dst.stat().st_size / 1e6
    if a.max_mb and mb > a.max_mb:
        problems.append(f"{mb:.1f} MB: over the {a.max_mb:g} MB size check")
    # 2026-12-02: a squeezed source can't be fixed by encoding it again; promote the review cut instead.
    if min(fmt["w"], fmt["h"]) >= 1080 and src_info["video_kbps"] and src_info["video_kbps"] < LOW_BITRATE_K and not a.allow_low_bitrate:
        problems.append(f"source picture {src_info['video_kbps']} kb/s is under {LOW_BITRATE_K} at 1080p: a squeezed copy, "
                        "not the review cut (promote the full-quality cut, or --allow-low-bitrate \"why\")")
    # (the bitrate is left out here: x264's VBV buffer lets a clip of a few seconds average above the cap)
    if encoded and [g for g in delivery_gaps(dst_info) if not g.startswith("picture")]:
        problems.append(f"delivery encode is outside its spec: {'; '.join(delivery_gaps(dst_info))}")
    transcript = None
    if a.lines:
        with tempfile.TemporaryDirectory() as tmp:
            wav, tl = Path(tmp) / "a.wav", Path(tmp) / "tl.json"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(dst), "-vn", "-ac", "1", "-ar", "48000", str(wav)], check=True)
            subprocess.run([sys.executable, str(ALIGN), str(wav), str(proj / a.lines if not Path(a.lines).is_absolute() else a.lines), str(tl)],
                           check=True, capture_output=True)
            transcript = json.loads(tl.read_text())["match_ratio"]
        if transcript < 0.95:
            problems.append(f"transcript match {transcript} < 0.95")
    loop = None
    review_verify = src.with_suffix(".verify.json")
    was_loop = review_verify.is_file() and bool(json.loads(review_verify.read_text()).get("loop"))
    if a.loop or was_loop:  # a loop Short (loop-shorts experiment): check the join on the upload file itself
        from tools.motion.runtime import seam
        lr = seam.check(dst, "short")
        loop = {"experiment": "loop-shorts", "passed": lr["passed"], "picture": lr["picture"], "audio": lr["audio"],
                "flags": [{k: f[k] for k in ("check", "severity", "detail", "fix")} for f in lr["flags"]]}
        problems += [f"loop seam: {f['detail']}" for f in lr["flags"] if f["severity"] == "block"]
    covers = []
    cover_rows = []
    for i, c in enumerate(a.cover):
        cp = (proj / c) if not Path(c).is_absolute() else Path(c)
        if not cp.is_file():
            problems.append(f"no such cover: {c}")
            continue
        role = "cover" if i == 0 else f"cover-{chr(ord('a') + i)}"
        cdst = out_dir / f"{a.scene_id}--{role}--{a.aspect}--r{rev:03d}{cp.suffix.lower()}"
        shutil.copy2(cp, cdst)
        covers.append(cdst.name)
        cover_rows.append({"kind": "cover", "file": cdst.name, "sha256": sha256_file(cdst),
                           "source": str(cp.relative_to(proj)) if cp.is_relative_to(proj) else str(cp)})
    attachments = merge_attachments(cover_rows, place_attachments(proj, out_dir, attachment_names(a, a.scene_id, a.aspect, rev), problems))
    verify = {"file": dst.name, "sha256": sha, "source": str(src.relative_to(proj)) if src.is_relative_to(proj) else str(src),
              "promoted": date.today().isoformat(), "format": fmt, "loudness": loud, "black_runs": black,
              "transcript_match": transcript, "covers": covers, "attachments": attachments, "problems": problems, "note": a.note,
              "gate": gate, **({"loop": loop} if loop else {}),
              "delivery": {"encoded": encoded, "mode": mode, "source_gaps": gaps,
                           "source_video_kbps": src_info["video_kbps"], "video_kbps": dst_info["video_kbps"],
                           "audio_kbps": dst_info["audio_kbps"], "faststart": dst_info["faststart"],
                           "profile": dst_info["profile"], "bytes": dst.stat().st_size,
                           **({"low_bitrate_waiver": a.allow_low_bitrate} if a.allow_low_bitrate else {})}}
    if a.muse:
        try:
            verify["muse_copy"] = make_muse_copy(proj, dst)
        except RuntimeError as exc:
            problems.append(str(exc))
    vpath = dst.with_suffix(".verify.json")
    vpath.write_text(json.dumps(verify, indent=1))
    # register in the manifest (text edit, keeps comments): supersede the earlier current master of this scene and aspect
    man = proj / "content-manifest.yaml"
    if man.is_file():
        txt = man.read_text()
        rel, aspect_ratio = dst.relative_to(proj), a.aspect.replace("x", ":")
        same = re.compile(rf"^exports/master/{re.escape(stem)}--r\d{{3}}\.mp4$")
        txt = rewrite_render_outputs(txt, lambda e: normalize_master_entry(e, dst.name) if same.match(field(e, "path") or "") else e)
        checks = (f"{fmt['w']}x{fmt['h']} {fmt['fps']} {fmt['duration_s']} s; picture {dst_info['video_kbps']} kb/s; "
                  f"{loud['lufs']} LUFS, peak {loud['true_peak_db']} dB; "
                  f"black runs {black}" + (f"; transcript {transcript}" if transcript is not None else ""))
        entry = (f"- id: {a.scene_id}-master\n  scene_id: {a.scene_id}\n  path: {rel}\n  sha256: {sha}\n  naming_contract: episode-asset-v1\n"
                 f"  lifecycle_status: current\n  asset_role: publish-master\n  aspect_ratio: '{aspect_ratio}'\n  revision: {rev}\n"
                 f"  primary: true\n  source: {verify['source']}\n  supersedes: {a.supersedes or 'null'}\n"
                 f"  verify: {vpath.relative_to(proj)}\n  checks: {checks}\n" + (f"  note: \"{a.note}\"\n" if a.note else ""))
        m_ind = re.search(r"^render_outputs:\n( +)- ", txt, re.M)
        if m_ind:   # match the manifest's own list indent ("  - id:")
            entry = "".join(m_ind.group(1) + l + "\n" for l in entry.rstrip("\n").split("\n"))
        if re.search(r"^render_outputs: \[\]\s*$", txt, re.M):
            txt = re.sub(r"^render_outputs: \[\]\s*$", "render_outputs:\n" + entry.rstrip("\n"), txt, count=1, flags=re.M)
        else:
            txt = re.sub(r"^render_outputs:\n", "render_outputs:\n" + entry, txt, count=1, flags=re.M)
        man.write_text(txt)
    language_note = record_language_master(proj, a.scene_id, dst.relative_to(proj), sha, src) if is_hinglish(a.scene_id) else None
    print(json.dumps({"master": str(dst.relative_to(proj)), "verify": str(vpath.relative_to(proj)),
                      "attachments": [row["file"] for row in attachments], "problems": problems,
                      **({"language": language_note} if language_note else {})}))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
