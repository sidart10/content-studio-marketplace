#!/usr/bin/env python3
"""Deterministic page captures for B-roll, registered in the episode's broll-manifest.json.

  P=tools/assets/broll/capture_page.py
  # Screenshot a PUBLIC page with headless Chrome in a fresh, empty profile (no cookies, no logins)
  python3 $P shot <url> --episode <VID dir> --publisher "Anthropic" --official --id claude-launch-post \
      [--size 1440x900 | --mobile] [--height 6000 for a full page] [--scale 2]
  # Turn a tall screenshot into a slow scroll video (pan top to bottom)
  python3 $P pan <tall.png> --episode <VID dir> --seconds 8 [--frame 1080x1920] [--hold 0.6] --publisher ... --official
  python3 $P --self-test

Pages that need Sid's existing session are captured in the in-app browser or his Chrome instead (see
references/capture-recipes.md) and registered with broll_manifest.py add.
Outputs: <episode>/assets/broll/shots/<id>.png and <episode>/assets/broll/pans/<id>.mp4.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse, glob, os, shutil, subprocess, sys, tempfile, time

from tools.assets.broll import broll_manifest as bm  # noqa: E402

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome") or "", shutil.which("chromium") or "",
]
# Try the chrome-headless-shell HyperFrames installs first (same lookup as lib/motion/probe.py): on the new Mac
# (2026-11-11) the Chrome app exits headless with "FATAL path_service ... 1001" and writes nothing, while the shell
# works. The shell is already headless, so it takes plain --headless rather than --headless=new.
for _base in ("~/.cache/puppeteer", "~/.hyperframes/chrome", "~/.cache/hyperframes/chrome"):
    CHROME_CANDIDATES[:0] = sorted(glob.glob(os.path.expanduser(_base + "/chrome-headless-shell/*/*/chrome-headless-shell")),
                                key=os.path.getmtime, reverse=True)
MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
             "Version/18.0 Mobile/15E148 Safari/604.1")


def chrome():
    for c in CHROME_CANDIDATES:
        if c and os.path.isfile(c):
            return c
    sys.exit("Chrome not found; use the in-app browser recipe instead")


def wh(text):
    w, h = text.lower().split("x")
    return int(w), int(h)


def add_common(p):
    p.add_argument("--episode", required=True)
    p.add_argument("--publisher", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--official", dest="official", action="store_true")
    g.add_argument("--third-party", dest="official", action="store_false")
    p.add_argument("--usage-basis", default="own-capture", choices=sorted(bm.USAGE_BASES))
    p.add_argument("--attribution", default=None)
    p.add_argument("--attributed-to", default=None)
    p.add_argument("--source-url", default=None)
    p.add_argument("--id", default=None)
    p.add_argument("--notes", default=None)
    p.add_argument("--plan-asset", default=None, help="asset_id in short-visual-plan.json this fills")
    p.add_argument("--dry-run", action="store_true")


def shot(a):
    w, h = (390, 844) if a.mobile else wh(a.size)
    if a.height:
        h = a.height
    out_dir = os.path.join(os.path.abspath(a.episode), "assets", "broll", "shots")
    item_id = bm.slug(a.id or a.url.split("//")[-1])
    out = os.path.join(out_dir, f"{item_id}.png")
    with tempfile.TemporaryDirectory() as profile:
        exe = chrome()
        cmd = [exe, "--headless" if "headless-shell" in exe else "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
               "--no-default-browser-check", f"--user-data-dir={profile}", f"--window-size={w},{h}",
               f"--force-device-scale-factor={a.scale}", f"--virtual-time-budget={int(a.wait * 1000)}",
               f"--screenshot={out}"]
        if a.mobile:
            cmd.append(f"--user-agent={MOBILE_UA}")
        cmd.append(a.url)
        print("$ " + " ".join(cmd))
        if a.dry_run:
            return
        os.makedirs(out_dir, exist_ok=True)
        if os.path.exists(out):
            sys.exit(f"{out} exists; pick a new --id (captures are never overwritten)")
        # Headless Chrome on macOS can write the PNG and then not exit; wait for the file, then stop it.
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline, last = time.time() + 120, -1
        while time.time() < deadline:
            if proc.poll() is not None and not os.path.isfile(out):
                break
            if os.path.isfile(out):
                size = os.path.getsize(out)
                if size > 0 and size == last:
                    break
                last = size
            time.sleep(0.5)
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
    if not os.path.isfile(out):
        sys.exit("Chrome wrote no screenshot")
    rec = bm.add_item(a.episode, out, "screenshot", a.source_url or a.url, a.publisher, a.official, a.usage_basis,
                      a.attribution or f"Source: {a.publisher}", a.attributed_to, None, None, item_id,
                      a.notes or f"headless Chrome {w}x{h} @{a.scale}x, fresh profile", plan_asset_id=a.plan_asset)
    print(f"registered {rec['id']} ({rec['width']}x{rec['height']})")


def pan(a):
    fw, fh = wh(a.frame)
    src = os.path.abspath(a.image)
    out_dir = os.path.join(os.path.abspath(a.episode), "assets", "broll", "pans")
    item_id = bm.slug(a.id or os.path.splitext(os.path.basename(src))[0] + "-pan")
    out = os.path.join(out_dir, f"{item_id}.mp4")
    move = max(a.seconds - 2 * a.hold, 0.1)
    # Scale to frame width, then slide a frame-sized window from top to bottom with ease-in-out.
    y = (f"(ih-{fh})*if(lt(t,{a.hold}),0,if(gt(t,{a.hold + move}),1,"
         f"(1-cos(PI*(t-{a.hold})/{move}))/2))")
    vf = f"scale={fw}:-2:flags=lanczos,pad={fw}:max(ih\\,{fh}):0:0:white,crop={fw}:{fh}:0:'{y}',format=yuv420p"
    cmd = ["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", "30", "-i", src, "-t", f"{a.seconds}",
           "-vf", vf, "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-movflags", "+faststart", out]
    print("$ " + " ".join(cmd))
    if a.dry_run:
        return
    os.makedirs(out_dir, exist_ok=True)
    subprocess.run(cmd, check=True)
    parent = None
    for it in bm.load(a.episode)["items"]:
        if os.path.normpath(os.path.join(os.path.abspath(a.episode), it["local_path"])) == src:
            parent = it["id"]
    rec = bm.add_item(a.episode, out, "scroll-pan", a.source_url, a.publisher, a.official, a.usage_basis,
                      a.attribution or f"Source: {a.publisher}", a.attributed_to, None, parent, item_id,
                      a.notes or f"scroll pan of {os.path.basename(src)}, {a.seconds}s", plan_asset_id=a.plan_asset)
    print(f"registered {rec['id']} ({rec['width']}x{rec['height']}, {rec['duration_s']}s)")


def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        ep = os.path.join(tmp, "VID-test")
        os.makedirs(ep)
        tall = os.path.join(tmp, "tall.png")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=720x3000:duration=1",
                        "-frames:v", "1", tall], check=True)
        main(["pan", tall, "--episode", ep, "--seconds", "3", "--publisher", "Example Co", "--official",
              "--source-url", "https://example.com/post", "--id", "post-pan"])
        it = bm.load(ep)["items"][0]
        assert (it["width"], it["height"]) == (1080, 1920) and abs(it["duration_s"] - 3) < 0.1, it
        have_chrome = any(c and os.path.isfile(c) for c in CHROME_CANDIDATES)
        if have_chrome:
            page = os.path.join(tmp, "page.html")
            with open(page, "w") as f:
                f.write("<html><body style='margin:0;background:#f4f1ea;font:48px sans-serif'>"
                        "<h1>Fixture launch post</h1><p>Self-test page.</p></body></html>")
            main(["shot", "file://" + page, "--episode", ep, "--publisher", "Example Co", "--official",
                  "--size", "800x600", "--scale", "1", "--wait", "0.5", "--id", "fixture-shot"])
            s = bm.load(ep)["items"][1]
            assert (s["width"], s["height"]) == (800, 600), s
        errors, _ = bm.check(ep)
        assert not errors, errors
    print("capture_page self-test: PASS (scroll pan 1080x1920" + (", headless Chrome shot" if have_chrome else
                                                                 ", Chrome shot skipped: no Chrome") + ")")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("shot", help="headless Chrome screenshot of a public page")
    p.add_argument("url")
    p.add_argument("--size", default="1440x900")
    p.add_argument("--mobile", action="store_true", help="390x844 phone viewport with an iPhone user agent")
    p.add_argument("--height", type=int, default=None, help="taller window for a full-page capture")
    p.add_argument("--scale", type=float, default=2.0)
    p.add_argument("--wait", type=float, default=4.0, help="seconds of page time before the capture")
    add_common(p)
    p.set_defaults(fn=shot)
    p = sub.add_parser("pan", help="scroll video from a tall screenshot")
    p.add_argument("image")
    p.add_argument("--seconds", type=float, default=8.0)
    p.add_argument("--frame", default="1080x1920")
    p.add_argument("--hold", type=float, default=0.6, help="still seconds at top and bottom")
    add_common(p)
    p.set_defaults(fn=pan)
    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except ValueError as e:
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        main()
