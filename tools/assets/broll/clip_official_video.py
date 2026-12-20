#!/usr/bin/env python3
"""Fetch one time range from an official video, optionally reframe it to 9:16, and register both files in the
episode's broll-manifest.json.

  C=tools/assets/broll/clip_official_video.py
  python3 $C <url> --episode <VID dir> --start 1:05 --end 1:12 --publisher "OpenAI" --official \
      --usage-basis news-commentary [--vertical crop|pad|blur] [--crop-x 0.5] [--id gpt-demo-typing] [--dry-run]
  python3 $C --from-file <local official file> ...   # press-kit download already on disk; skips yt-dlp
  python3 $C --self-test                              # offline: reframe + register on a generated fixture

No cookies, no logins, no paywalled or private videos: yt-dlp runs without --cookies-from-browser on purpose.
Writes to <episode>/assets/broll/clips/. The source trim keeps its native frame; the reframe is a derived item.
--vertical crop --crop-x auto places the 9:16 window per shot on the largest face (lib/reframe.py; moves only at cuts
or eased inside a take); shots with no face get a centre zoom. 0.5 (the frame centre) stays the default.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse, json, os, re, shutil, subprocess, sys, tempfile

from tools.assets.broll import broll_manifest as bm  # noqa: E402

VERTICAL_FILTERS = {
    # crop: cut a 9:16 window out of the source; x is 0..1 across the spare width (0.5 = centre)
    "crop": "crop=trunc(ih*9/16/2)*2:ih:(iw-trunc(ih*9/16/2)*2)*{x}:0,scale=1080:1920:flags=lanczos,setsar=1",
    # pad: whole frame, scaled to width, black bars above and below
    "pad": "scale=1080:-2:flags=lanczos,pad=1080:1920:0:(oh-ih)/2:black,setsar=1",
    # blur: whole frame over a blurred, zoomed copy of itself
    "blur": ("split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:2[bg];"
             "[b]scale=1080:-2:flags=lanczos[fg];[bg][fg]overlay=0:(H-h)/2,setsar=1"),
}


AUTO_CROP = "crop={auto},scale=1080:1920:flags=lanczos,setsar=1"


def crop_x_arg(v):
    return v if v == "auto" else float(v)


def auto_crop_filter(raw):
    """The 9:16 crop filter for the trimmed file from tools.editing.shared.reframe's face track (moving x/y expressions)."""
    from tools.editing.shared import reframe
    track = reframe.track(raw)
    print(f"auto crop: {track['counts']} (shots from {track['shots_from']})")
    return AUTO_CROP.replace("{auto}", reframe.crop_expr(track, 9, 16))


def to_seconds(t):
    parts = [float(p) for p in str(t).split(":")]
    s = 0.0
    for p in parts:
        s = s * 60 + p
    return s


def hms(sec):
    sec = float(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}".rstrip("0").rstrip(".")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "clip"


def show(cmd):
    return " ".join(c if re.fullmatch(r"[\w@%+=:,./-]+", c) else "'" + c.replace("'", "'\\''") + "'" for c in cmd)


def run(cmd, dry):
    print("$ " + show(cmd))
    if not dry:
        subprocess.run(cmd, check=True)


def build_commands(a, start, end, out_dir, base):
    raw = os.path.join(out_dir, f"{base}.mp4")
    cmds = []
    if not a.from_file:
        cmds.append(["yt-dlp", "--no-playlist", "--no-cookies-from-browser",
                     "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
                     "--download-sections", f"*{hms(start)}-{hms(end)}", "--force-keyframes-at-cuts",
                     "--merge-output-format", "mp4", "-o", raw, a.url])
    else:
        cmds.append(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", a.from_file,
                     "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac",
                     "-b:a", "192k", "-movflags", "+faststart", raw])
    vert = None
    if a.vertical != "none":
        vert = os.path.join(out_dir, f"{base}--9x16-{a.vertical}.mp4")
        if a.crop_x == "auto" and a.vertical == "crop":
            vf = AUTO_CROP  # the face-tracked crop replaces {auto} once the trim exists (main)
        else:
            vf = VERTICAL_FILTERS[a.vertical].replace("{x}", f"{0.5 if a.crop_x == 'auto' else a.crop_x:.4f}")
        flag = "-filter_complex" if a.vertical == "blur" else "-vf"
        cmds.append(["ffmpeg", "-v", "error", "-y", "-i", raw, flag, vf, "-r", "30", "-c:v", "libx264", "-crf", "16",
                     "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                     "-movflags", "+faststart", vert])
    return raw, vert, cmds


def fetch_metadata(url):
    r = subprocess.run(["yt-dlp", "--no-playlist", "--skip-download", "--dump-single-json", url],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        sys.exit("yt-dlp metadata failed:\n" + r.stderr[-800:])
    d = json.loads(r.stdout)
    return {k: d.get(k) for k in ("id", "title", "channel", "uploader", "channel_url", "upload_date", "duration",
                                   "license", "availability", "webpage_url")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url", nargs="?", help="official video page URL (also recorded as source_url with --from-file)")
    ap.add_argument("--from-file", default=None, help="local official file instead of downloading")
    ap.add_argument("--episode", required=True, help="VID-* project directory")
    ap.add_argument("--start", required=True, help="seconds or [HH:]MM:SS")
    ap.add_argument("--end", required=True)
    ap.add_argument("--publisher", default=None, help="defaults to the video's channel name from yt-dlp")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--official", dest="official", action="store_true")
    g.add_argument("--third-party", dest="official", action="store_false")
    ap.add_argument("--usage-basis", default="news-commentary", choices=sorted(bm.USAGE_BASES))
    ap.add_argument("--attribution", default=None, help="on-screen credit; default 'Video: <publisher>'")
    ap.add_argument("--attributed-to", default=None, help="company that shipped what the clip shows (verified)")
    ap.add_argument("--vertical", default="none", choices=["none", "crop", "pad", "blur"])
    ap.add_argument("--crop-x", type=crop_x_arg, default=0.5,
                    help="crop window position 0..1 (0.5 = centre), or auto (per-shot face track, lib/reframe.py)")
    ap.add_argument("--id", default=None, help="base id and filename")
    ap.add_argument("--notes", default=None)
    ap.add_argument("--plan-asset", default=None, help="asset_id in short-visual-plan.json this fills")
    ap.add_argument("--max-seconds", type=float, default=30.0, help="refuse longer ranges (keep excerpts short)")
    ap.add_argument("--dry-run", action="store_true", help="print commands, download and write nothing")
    a = ap.parse_args(argv)

    if not a.url and not a.from_file:
        ap.error("give a URL or --from-file")
    if a.crop_x != "auto" and not 0.0 <= a.crop_x <= 1.0:
        ap.error("--crop-x must be between 0 and 1")
    start, end = to_seconds(a.start), to_seconds(a.end)
    if end <= start:
        ap.error("--end must be after --start")
    if end - start > a.max_seconds:
        ap.error(f"range is {end - start:.1f}s; excerpts over {a.max_seconds:.0f}s need a reason (raise --max-seconds)")
    for tool in (["ffmpeg", "ffprobe"] + ([] if a.from_file else ["yt-dlp"])):
        if not shutil.which(tool) and not a.dry_run:
            sys.exit(f"{tool} not found on PATH")

    meta = {}
    if a.url and not a.from_file and not a.dry_run:
        meta = fetch_metadata(a.url)
        if meta.get("availability") not in (None, "public", "unlisted"):
            sys.exit(f"refusing: video availability is {meta.get('availability')} (no private, members or paid)")
    publisher = a.publisher or meta.get("channel") or meta.get("uploader")
    if not publisher:
        if a.dry_run:
            publisher = "<channel from yt-dlp>"
        else:
            sys.exit("--publisher is required (could not read the channel name)")

    out_dir = os.path.join(os.path.abspath(a.episode), "assets", "broll", "clips")
    base = slug(a.id or f"{publisher}-{meta.get('id') or 'clip'}-{int(start)}")
    raw, vert, cmds = build_commands(a, start, end, out_dir, base)
    tr = f"{hms(start)}-{hms(end)}"
    attribution = a.attribution or f"Video: {publisher}"

    if a.dry_run:
        print(f"# dry run: {tr} ({end - start:.1f}s) from {a.url or a.from_file}")
        print(f"$ yt-dlp --no-playlist --skip-download --dump-single-json {a.url}" if a.url and not a.from_file else "")
        for c in cmds:
            print("$ " + show(c))
        print(f"# then register {os.path.basename(raw)}" + (f" and {os.path.basename(vert)}" if vert else "")
              + f" in {bm.MANIFEST_REL}: publisher={publisher!r} official={a.official} usage_basis={a.usage_basis}"
              + f" attribution={attribution!r}" + ("" if a.official else " sid_ok_required=True"))
        return
    os.makedirs(out_dir, exist_ok=True)
    for c in cmds:
        if AUTO_CROP in c:
            c[c.index(AUTO_CROP)] = auto_crop_filter(raw)
        run(c, False)
    notes = a.notes
    if meta:
        notes = (notes + " | " if notes else "") + json.dumps({k: v for k, v in meta.items() if v}, sort_keys=True)
    src = a.url or meta.get("webpage_url")
    rec = bm.add_item(a.episode, raw, "video-clip", src, publisher, a.official, a.usage_basis, attribution,
                      a.attributed_to, tr, None, base, notes, plan_asset_id=a.plan_asset)
    print(f"registered {rec['id']} ({rec['width']}x{rec['height']}, {rec['duration_s']}s)")
    if vert:
        v = bm.add_item(a.episode, vert, "video-clip", src, publisher, a.official, a.usage_basis, attribution,
                        a.attributed_to, tr, rec["id"], f"{base}--9x16-{a.vertical}", f"9:16 {a.vertical} reframe", plan_asset_id=a.plan_asset)
        print(f"registered {v['id']} ({v['width']}x{v['height']})")


def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        ep = os.path.join(tmp, "VID-test")
        os.makedirs(ep)
        src = os.path.join(tmp, "official.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30:duration=6",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-shortest", "-pix_fmt", "yuv420p",
                        src], check=True)
        for mode in ("crop", "pad", "blur"):
            main(["https://example.com/official-demo", "--from-file", src, "--episode", ep, "--start", "1",
                  "--end", "0:03.5", "--publisher", "Example Co", "--official", "--vertical", mode,
                  "--id", f"demo-{mode}", "--crop-x", "0.25"])
        data = bm.load(ep)
        assert len(data["items"]) == 6, len(data["items"])
        verts = [i for i in data["items"] if i["derived_from"]]
        assert all(i["width"] == 1080 and i["height"] == 1920 for i in verts), verts
        raws = [i for i in data["items"] if not i["derived_from"]]
        assert all(abs(i["duration_s"] - 2.5) < 0.15 for i in raws), [i["duration_s"] for i in raws]
        errors, _ = bm.check(ep)
        assert not errors, errors
    print("clip_official_video self-test: PASS (trim from file, crop/pad/blur 9:16, registered + verified)")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        main()
