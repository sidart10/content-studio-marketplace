# Recipe format

What `tools.research.references.study_reference` measures, and how a measurement becomes a lexicon device. The lexicon is
`studio-plugin/references/edit-devices/lexicon.json`; a device is named by its `name` and its row id `studio.i`
(shown as `lex:<id>`). The studio status (`have`, `partial`, `missing`, `not-wanted`) is read from the lexicon at run
time, so the recipe follows the device library as it grows.

## recipe.json

| field | what it is |
|---|---|
| `source` | the input, and for a URL the public metadata yt-dlp reports (title, uploader, date, counts) |
| `media` | whether the copy was deleted or kept, whether `raw/` is git-ignored, the contact sheet path |
| `measured.cuts`, `cut_times`, `cuts_per_min` | hard shot changes from edit_forensics `find_cuts` (scene score peaks above 0.12 and 5x the rolling median; catches same-background jump cuts) |
| `measured.cut_scene_scores` | the scene score at each cut; under 0.3 means little of the frame changed (`low_change_cuts`) |
| `measured.shot_s` | shot length mean, median, 10th and 90th percentile, shortest, longest |
| `measured.first_cut_s`, `cuts_in_first_3s` | how fast the hook moves |
| `measured.montage_bursts` | runs of 4 or more shots each under 1 s |
| `measured.internal_silences` | pauses of 0.5 s or more inside the video (silencedetect at -35 dB) |
| `measured.black_segments` | black frames (blackdetect); mid-video ones are dips, edge ones fades |
| `measured.crop_box` | the area that is ever not black (cropdetect over 1 fps); smaller than the frame means bars |
| `measured.colour` | median saturation, luma, darkest and brightest tenth (signalstats at 2 fps), single bright frames |
| `measured.motion` | share of frame steps that zoom, zoom-ins and zoom-outs per minute, median shake (ORB, within shots) |
| `measured.text` | on-screen text share, caption boxes (lower half, 7 words or fewer), their size, position and words, title share (top third) |
| `pace_histogram` | shot counts in 0-0.5, 0.5-1, 1-2, 2-3, 3-5, 5-8 and 8+ s bins |
| `pace_curve` | cuts in each 10 s window |
| `devices.have` / `need` / `needs_probe` / `not_wanted` | lexicon devices the evidence supports, with status, owner, effort, the evidence line and recipe pages |
| `stages` | which stages ran, were skipped (and why) or failed |

## Evidence to devices

Measured evidence goes to `have` or `need` by the device's studio status. Hints always go to `needs_probe`. A
`not-wanted` device is listed on its own so the creator sees the reference leans on something he turned down.

| device (lexicon name) | rule | kind |
|---|---|---|
| Hard cut | any cuts | measured |
| Fast cutting | median shot under 1.5 s | measured |
| Long take | a shot of 8 s or more | measured |
| Montage cutting | a burst of 4+ shots under 1 s | measured |
| Beat-synced cut | a burst, with sound (beat alignment is not measured) | probe |
| Jump cut | 30% or more of cuts are low-change (measured at 50% or more) | measured or probe |
| Punch-in | low-change cuts (scale change not measured) | probe |
| Silence beat | an internal pause of 0.5 s or more | probe |
| Dip to black / dip to white | black frames mid-video | measured |
| Fade in / fade out | black at the start or end | measured |
| Letterbox, Pillarbox | picture box under 88% of the height or width | measured |
| Windowbox | picture box smaller on both sides | probe |
| Black and white | median saturation under 3 | measured |
| Muted look | median saturation under 20 | probe |
| Matte look | darkest tenth above 30 (lifted blacks) | probe |
| Flash transition | single bright frames between darker ones | probe |
| Push-in / pull-out | 20% or more of frame steps zoom | measured |
| Zoom pulse (beat zoom) | 20 or more zoom-in steps per minute | probe |
| Camera shake | median frame shift of 6 px or more | probe |
| Word-by-word captions | 5+ caption boxes, median 3 words or fewer | measured |
| Hormozi-style captions | the same, mostly upper case | probe |
| Burned-in subtitles | 5+ caption boxes, longer lines | measured |
| Title card | top-third text on 15% or more of sampled frames | probe |
| anything Gemini names (`--gemini`) | a lexicon name or alias in its breakdown | probe (model claim) |

What the numbers cannot see: transition styles beyond dips and flashes, type faces and animation, sound design,
graphics and layering. Those come from the contact sheet, a watch in the in-app browser, or a Gemini breakdown with
The creator's OK on cost.
