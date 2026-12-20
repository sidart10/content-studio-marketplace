---
project_id: VID-2026-12-local-ai-stack
skill: publish-video
master: exports/master/local-ai-stack.mp4
status: waiting_on_creator
---

# Pre-publish checklist

Nothing goes out until every box below is checked **and** the creator gives an explicit go in the last section. `cs publish` is a dry run unless `--confirm-publish` is passed.

> This example ships without the MP4, so the readouts below show the pass criteria and the shape of the output, not a recorded measurement. Run the commands on your own master and paste the real numbers.

## 1. Master file

Run `cs media probe --lufs` for core stream metrics and integrated loudness, plus `ffprobe` / `ffmpeg` for pixel format, colour tags, constant-FPS check, true peak, and black-frame detection:

```sh
cs media probe exports/master/local-ai-stack.mp4 --lufs
ffprobe -v error -select_streams v:0 -show_entries stream=pix_fmt,color_space,color_primaries,color_transfer,avg_frame_rate,r_frame_rate -of json exports/master/local-ai-stack.mp4
ffmpeg -hide_banner -i exports/master/local-ai-stack.mp4 -vf blackdetect=d=0.1:pix_th=0.10 -an -f null -
```

| Check | Pass when | Checked by | Result |
|---|---|---|---|
| Resolution | exactly `1080x1920` | `cs media probe --lufs` (`video.width`, `video.height`) | [ ] |
| Frame rate | constant `30 fps` (`avg_frame_rate == r_frame_rate`) | `cs media probe --lufs` (`video.fps`) + `ffprobe` | [ ] |
| Video codec & colour tags | H.264 (`h264`), `yuv420p`, `bt709` | `cs media probe --lufs` (`video.codec`) + `ffprobe` | [ ] |
| Audio codec | AAC (`aac`), 48 kHz, stereo (2 ch) | `cs media probe --lufs` (`audio.*`) | [ ] |
| Duration | `45.0 s` +/- 0.2 s (matches the beat sheet sum) | `cs media probe --lufs` (`duration_s`) | [ ] |
| Black frames / dropouts | none | `ffmpeg -vf blackdetect` | [ ] |

## 2. Loudness (measured on the final MP4, not the WAV)

```sh
# Integrated LUFS is reported by `cs media probe --lufs`; measure true peak (`input_tp`) with FFmpeg loudnorm:
ffmpeg -hide_banner -nostats -i exports/master/local-ai-stack.mp4 -vn -af loudnorm=I=-14:TP=-1:LRA=11:print_format=json -f null -
```

| Check | Target | Pass band | Checked by | Result |
|---|---|---|---|---|
| Integrated loudness | **-14 LUFS** | -15.0 to -13.0 LUFS | `cs media probe --lufs` (`integrated_lufs`) | [ ] |
| True peak | **-1 dBTP** ceiling | at or below -1.0 dBTP | `ffmpeg -af loudnorm=...:print_format=json` (`input_tp`) | [ ] |

If either fails, re-run the mix and probe again:

```sh
cs media mix-audio edit/voice.wav --target-lufs -14 -o edit/mix.wav
cs media render-short edit/picture.mp4 --audio edit/mix.wav --srt edit/captions.srt -o exports/master/local-ai-stack.mp4
cs media probe exports/master/local-ai-stack.mp4 --lufs
```

## 3. Burned-in captions

```sh
cs media contact-sheet exports/master/local-ai-stack.mp4 -o edit/verification/master-sheet.png --cols 4 --rows 3
```

- [ ] Every caption sits inside its band (`y 1380..1580` on full frames, the `y 880` seam on the split close, `[150, 1000, 930, 1160]` on the B01 PIP frame)
- [ ] Nothing past `x > 930` between `y 900..1580` (right-rail buttons)
- [ ] Each caption shows 4 words or fewer, readable on the contact sheet at phone width
- [ ] Caption words match the spoken words (spot-check B01, B04, B06)
- [ ] On-screen text never collides with a caption

## 4. Copy lint

Extract the plain post body (excluding YAML frontmatter, headings, and alternate tables) before running `clean_text` and `check_text` so metadata does not skew the report:

```sh
sed -n '/^## Post$/,/^## First comment$/p' publish/social/linkedin.md | sed '1d;$d' \
  | cs run tools.writing.clean_text - --json
sed -n '/^## Post$/,/^## First comment$/p' publish/social/linkedin.md | sed '1d;$d' \
  | cs run tools.writing.check_text -
sed -n '/^## Post 1/,/^## Character counts$/p' publish/social/x-thread.md | sed '$d' | grep -v '^##' \
  | cs run tools.writing.clean_text - --json
sed -n '/^## Post 1/,/^## Character counts$/p' publish/social/x-thread.md | sed '$d' | grep -v '^##' \
  | cs run tools.writing.check_text -
cs publish check youtube --caption-file publish/social/youtube-metadata.md --media exports/master/local-ai-stack.mp4
cs publish check linkedin --caption-file publish/social/linkedin.md --media exports/master/local-ai-stack.mp4
cs publish check x --caption-file publish/social/x-thread.md --media exports/master/local-ai-stack.mp4
```

- [ ] `clean_text` report on each extracted post body lists no invisible characters, dashes, stock phrases or structural tells
- [ ] `check_text` second-opinion score reviewed on each extracted post body (any weak signal addressed)
- [ ] `cs publish check` passes for each platform (caption length, media spec, credentials present)
- [ ] Every number in the copy maps to a claim in `research/angle.md`
- [ ] Title is 60 characters or fewer; cover text is 4 words or fewer
- [ ] Links sit only where planned (LinkedIn first comment, YouTube description)

## 5. Creator confirmation gate

The agent stops here. It does not upload, post or schedule on its own judgement, even when every check above passes.

- [ ] Creator watched the full master with sound on
- [ ] Creator approved the title and cover pair (`content-manifest.yaml` > `approvals.packaging`)
- [ ] Creator said go for **this** master, **this** platform, **now** (`approvals.publish` set with name and time)

Only then:

```sh
cs publish youtube exports/master/local-ai-stack.mp4 \
  --title "This Short Cost \$0 in Subscriptions" \
  --description "$(sed -n '/^## Description/,/^## Chapters/p' publish/social/youtube-metadata.md | sed '1d;$d')" \
  --tags "ffmpeg,creator tools,local first" \
  --privacy unlisted \
  --project VID-2026-12-local-ai-stack \
  --confirm-publish
```

Uploads land as `unlisted`. Switching to public is a second, separate yes from the creator.
