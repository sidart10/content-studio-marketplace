# Capture recipes

Run from the workspace root. `S=studio-plugin/skills/gather-broll/scripts`, `EP=<projects>/<VID>`.
Every file that ends up in the cut is registered in `$EP/assets/broll/broll-manifest.json`.

## 1. Clip a time range from an official video

Check the upload first: channel, title, date, availability.

```bash
yt-dlp --no-playlist --skip-download --print "%(channel)s | %(title)s | %(upload_date)s | %(availability)s | %(webpage_url)s" "<url>"
yt-dlp --no-playlist -F "<url>"                       # available formats, if 1080p is missing
```

Dry run, then the real run (trim + 9:16 reframe + registration in one step):

```bash
python3 $S/clip_official_video.py "<url>" --episode $EP --start 1:05 --end 1:12 \
  --publisher "OpenAI" --official --attributed-to "OpenAI" --vertical crop --crop-x 0.5 \
  --id gpt5-demo-typing --plan-asset off-01 --dry-run
```

What it runs under the hood:

```bash
yt-dlp --no-playlist --no-cookies-from-browser \
  -f "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b" \
  --download-sections "*00:01:05-00:01:12" --force-keyframes-at-cuts \
  --merge-output-format mp4 -o "$EP/assets/broll/clips/gpt5-demo-typing.mp4" "<url>"
```

A press-kit file already on disk: add `--from-file <path>` and keep the page URL as the positional argument.

## 2. Reframe to 9:16 (1080x1920)

| Mode | Use when | ffmpeg filter |
|---|---|---|
| `crop` | The action sits in one part of the frame | `crop=trunc(ih*9/16/2)*2:ih:(iw-trunc(ih*9/16/2)*2)*X:0,scale=1080:1920` (X 0..1, 0.5 = centre) |
| `pad` | The whole frame matters (UI, chart) and a plain band is fine | `scale=1080:-2,pad=1080:1920:0:(oh-ih)/2:black` |
| `blur` | The whole frame matters and bands would look empty | blurred cover copy behind the fitted frame (see `VERTICAL_FILTERS` in the script) |

Pick the crop position by looking at a frame first:

```bash
ffmpeg -v error -ss 2 -i clip.mp4 -frames:v 1 /tmp/frame.png
```

A moving subject needs a keyframed crop; hand that to the edit stage instead of guessing one X.

## 3. Screenshots

**Public page, file on disk (preferred):** headless Chrome in a fresh empty profile, so no cookies or logins.

```bash
python3 $S/capture_page.py shot "https://www.anthropic.com/news/<post>" --episode $EP \
  --publisher "Anthropic" --official --id claude-launch-headline --size 1440x900 --scale 2
python3 $S/capture_page.py shot "<url>" ... --mobile                  # 390x844 phone view
```

**Full page:** read the page height in the in-app browser (`mcp__Claude_Browser__navigate`, then `javascript_tool` with `document.documentElement.scrollHeight`), then pass it as `--height`:

```bash
python3 $S/capture_page.py shot "<url>" --episode $EP --publisher "..." --official --size 1280x900 --height 5400 --id pricing-full
```

**Pages that need the creator's session, or cookie walls that headless cannot pass:** open them in the in-app browser or the creator's Chrome. The browser tools' screenshots come back to the agent, not to disk, so capture the screen region to a file:

```bash
screencapture -x -R <x>,<y>,<w>,<h> "$EP/assets/broll/shots/<id>.png"   # points, top-left origin
screencapture -x -w "$EP/assets/broll/shots/<id>.png"                     # click a window (the creator at the keyboard)
python3 $S/broll_manifest.py add $EP "$EP/assets/broll/shots/<id>.png" --kind screenshot \
  --source-url "<url>" --publisher "<company>" --official --usage-basis own-capture --attribution "Source: <domain>"
```

`screencapture` needs the same Screen Recording permission as section 5. Close cookie banners by declining non-essential cookies. Hide anything personal (account name, other tabs, notifications) before capturing.

**An X post:** capture the post on the company's official account (the `x.com/<account>/status/<id>` page), not a quote or repost. Record the post URL as `source_url`.

## 4. Scroll video from a tall screenshot

```bash
python3 $S/capture_page.py pan "$EP/assets/broll/shots/pricing-full.png" --episode $EP \
  --seconds 8 --hold 0.6 --frame 1080x1920 --publisher "..." --official --source-url "<url>" --id pricing-pan
```

The image is scaled to the frame width, holds at the top, eases down, and holds at the bottom. Use `--frame 1920x1080` for long-form. The pan is linked to its screenshot through `derived_from` when the screenshot is already registered.

**Stitching a page captured in steps** (session pages): scroll by exactly one viewport each time in the browser (`window.scrollTo(0, n * innerHeight)`), capture the same region each time, then stack:

```bash
ffmpeg -v error -i s0.png -i s1.png -i s2.png -filter_complex vstack=inputs=3 tall.png
```

## 5. Live screen recording of a product or site (macOS)

Permission: the app running the command (Terminal or Claude) needs **Screen Recording** in System Settings > Privacy & Security. The creator grants it; the agent never changes security settings. Without it the capture is black or fails.

```bash
ffmpeg -f avfoundation -list_devices true -i ""          # find "Capture screen 0"
ffmpeg -f avfoundation -capture_cursor 1 -framerate 30 -i "0:none" -t 20 \
  -vf "crop=2160:3840:400:0,scale=1080:1920" -c:v libx264 -crf 18 -pix_fmt yuv420p \
  "$EP/assets/broll/screen/<id>.mp4"
```

- The crop is in physical pixels; on a Retina display that is 2x the point values.
- For a Short, size the browser window to a 9:16 region (for example 540x960 points) and record that region, so nothing is reframed later.
- Drive the page by hand or with the browser tools while ffmpeg records; stop with `q`.
- Register with `--kind screen-recording --usage-basis own-capture`.
- Real product screens for the channel come from the creator's own accounts, never mockups.

**Click log for cursor zooms** (`tools/assets/broll/screen_record.py`). When the agent drives the page, it writes down each of
its own clicks, so `tools/editing/vertical/cursor_zoom.py` can zoom toward them later. Only the agent's own
clicks (in-app browser, Chrome, iPhone Mirroring); no system event tap, no keystroke logging (the creator, 2026-10-21).

```bash
S=tools/assets/broll/screen_record.py
python3 $S js                       # run the printed JS in the page: viewport origin (points), size, devicePixelRatio
python3 $S record "$EP/assets/broll/screen/<id>.mp4" --crop 400,0,2160,3840 --dpr 2 --window-origin 200,87 \
  [--size 1080x1920] [--max-seconds 120] [--dry-run]   # starts the ffmpeg above in the background + <id>.cursor.json
python3 $S click "$EP/assets/broll/screen/<id>.cursor.json" --x 412 --y 230 [--kind field] [--note "Name field"]
python3 $S stop "$EP/assets/broll/screen/<id>.cursor.json"      # ends ffmpeg, aligns the clock to the video length
```

- Call `click` right after each click, with the CSS coordinates the browser tool clicked (`--screen` for screen
  points from computer use). `--kind` is `click`, `double`, `select`, `field` or `dropdown`; the stronger kinds pull
  the zoom's focus. Recording by hand instead: `start <log> --crop X,Y,W,H --dpr 2 --window-origin X,Y` when ffmpeg
  starts, then `click` and `stop <log> --video <id>.mp4`.
- `python3 -m tools.assets.broll.broll_manifest add` picks up `<id>.cursor.json` beside the recording and stores its path and hash.
- Then `python3 -m tools.editing.vertical.cursor_zoom --log <id>.cursor.json --src <id>.mp4
  --out keys.json` and `python3 -m tools.editing.vertical.punch_in --src <id>.mp4 --keys keys.json --out <id>-zoom.mp4` (the `pan` mode in
  `plan-short-visuals/references/vertical-layouts.md`).

## 6. Logos from the kit

```bash
grep -i "<name>" <banks>/third-party-logos/brands.tsv
ls <banks>/third-party-logos/<slug>/
python3 -c "import json;m=json.load(open('<banks>/third-party-logos/manifest.json'));print(json.dumps(m['<slug>'],indent=1))"
python3 $S/broll_manifest.py add $EP <banks>/third-party-logos/<slug>/<slug>-color.png --kind logo \
  --source-url "<source from manifest.json>" --publisher "<brand>" --official --usage-basis nominative-trademark
```

Use the file in place; do not copy it into the episode. Missing brand: add a row to `brands.tsv` and run `tools/assets/brand/build_logo_kit.py ... --download --only <slug>`. Check fast-changing marks against the live site before publishing (see the kit README for aliases such as Grok Bot and Veo).

## 7. Check before handoff

```bash
python3 $S/broll_manifest.py list $EP
python3 $S/broll_manifest.py verify $EP
python3 $S/broll_manifest.py creator-ok $EP <id> --sid-said "<the creator's exact words>"   # only after he OKs it in chat
```

## Lessons from the Meta launch Short (2026-10-12)

- Newsroom launch films are plain MP4s on the post page (look for `video`/`source` src). Slow servers: `curl -s -C - -m 500 -o file URL` in a retry loop; compare the size with `curl -sI` Content-Length before probing (a partial MP4 has no moov atom).
- Launch films burn name captions into the opening seconds; choose ranges without them.
- `--crop-x` is a fraction of the leftover width: crop-x = (c*W - cropW/2) / (W - cropW) for a subject centred at fraction c.
- Headless captures can come back in the site's dark theme; it is still the real page.
- To zoom on one sentence, locate it with Apple Vision text recognition on the capture, then frame it above the caption band.
- Third-party leaderboards: rebuild values with a credit; register the screenshot as `reference-only`.
