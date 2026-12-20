# timeline

A dark editing-timeline panel sweeps in from the left into the headroom: a header (title, a running mono timecode),
a ruler, and two or three tracks (named clip blocks, a footage track cut at the same seams a beat later, an audio
waveform). The clips lay down track by track, then an accent playhead runs across the panel for the rest of the line
while the timecode counts with it. Optional razor cuts drop a white seam through the footage and audio at their cues.

Module: `tools/editing/editorial/th_effects/ui_apps.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

The line is about editing or a process with an order: "this is the edit", "I cut it into four parts", "the agent
assembled the timeline". It says "real work happened here" without a screen recording. Not for a list of named
items (use `deck` or `tree`) or a number (use `flap`).

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Cue in; the builder removes it at `out` (default: just before the next effect) |
| `label` | `"Timeline"` | The panel's header title (22 characters max); the kind places its own label |
| `clips` | `["intro", "cut", "b-roll", "end"]` | 1 to 6 names on the top video track; widths vary a little, like a real edit. Lint caps the name length by the block width (about 13 characters for 4 clips) |
| `tracks` | `3` | `3`: V2 named clips, V1 footage, A1 waveform. `2`: V1 named clips, A1 waveform |
| `cuts` | none | Up to 3 cue times (seconds, scene time). A white seam drops through the footage and audio where the playhead is at that moment; put it on a word like "cut" |
| `timecode` | `0` | Seconds the timecode and ruler start at |
| `span` | `20` | Seconds the ruler shows; the timecode runs from `timecode` to `timecode + span` across the playhead's run |
| `y` | from the head band | Panel top; leave unset so it sits in the headroom |

Size: 888 × 240 px, centred (x 96-984). Top = max(`ctx.safe_top`, head band − 250), so on a lean-in line with no
headroom it sits at the top of the safe box over the hair. Timing: sweep 0.42 s expo.out, clip blocks power3.out
staggered from +0.18 s, playhead from +0.45 s to `out` − 0.15 s (linear, it is a playhead). The moving playhead means
it never holds still.

## Example

```json
{"kind": "timeline", "at": 12.4, "label": "Timeline", "clips": ["hook", "proof", "demo", "ask"], "cuts": [14.1]}
```

Preview: `python3 -m tools.editing.editorial.effect_preview timeline [--start 19]`.

## Justyn reference and how ours differs

His NLE timeline (`2026-10-justyn-ai/raw/effects-reel/08-nle-timeline.jpg`, effects catalogue #8): a dark panel
across his chest with V3/V2/V1/A1/A2 tracks, numbered frame tiles, a waveform, a timecode and a moving playhead.

We take the device only. Ours sits in the headroom, because the creator's close-up crop has no chest room above the
captions. It is the creator's ink with his one accent (the playhead, the timecode, the named clips), Inter for words and a
system mono for numbers, never his forest green, gold or serif. Three tracks at most (five read as noise at
240 px), named clips instead of frame-number tiles, and razor cuts as an optional beat he does not have.
