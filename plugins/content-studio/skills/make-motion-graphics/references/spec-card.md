# The spec card: `motion-spec.v1`

One `spec.json` per graphic, at `<VID>/assets/motion/<spec-id>/spec.json`. It is the contract between stages: the
builder implements the card, the checks test the card, the critic grades against the card. This page explains the
fields; `tools/motion/assets/motion-spec.v1.schema.json` is the source of truth for names and types, and `python3 -m tools.motion.mmg validate`
enforces it (L0).

**Time.** Every time is in seconds from the graphic's own start (t = 0 is its first frame). No frames, no master
seconds, no page-relative seconds. Frames appear only at render: `frame = round(t * canvas.fps)`. A cue on a spoken
word is converted once, at intake: `t = word_time_in_master - graphic_start_in_master`, using the caller's placement.

## Status

`status` moves forward one step at a time, and each step has an owner:

| Status | Set by | Means |
|---|---|---|
| `draft` | `python3 -m tools.motion.mmg new` | card written, not yet valid |
| `spec_ok` | `python3 -m tools.motion.mmg validate` | schema, params, sources, pack and rejects all pass |
| `frames` | `python3 -m tools.motion.mmg frames` (or `board`) | styleframe stills, a probe of each row and the board exist, ready for the creator; each row builds in `frames/<id>/build`, never in `build/`; two rows with identical stills are refused |
| `picked` | `python3 -m tools.motion.mmg log --pick` with the creator's words | a direction (or a mix) is chosen, from a board on disk, only once the status is `frames` or later and every picked row has its stills; an agent pick (`--agent-reason`) only when `styleframes.agent_pick_allowed` records the caller's permission |
| `built` | `python3 -m tools.motion.mmg build` | `build/` exists for the picked direction, a row with stills; a rebuild with the same content hash keeps a later status, a new hash goes back to `built` (`build --force` on an approved piece too) |
| `verified` | `python3 -m tools.motion.mmg check` | L0 to L4 passed on the build in `lineage.content_hash`, and the critic's latest proof judgement of this build (candidate `<variant>@<content_hash[:8]>`) has no open veto while the critic is `trusted` (otherwise its vetoes are advice), or `--skip-critic` with a reason (below) |
| `sid_review` | `python3 -m tools.motion.mmg log --place` (or `--verdict revise`) | placed in an edit and open in the cut player; `--place` needs a passing check of this build or `--unverified-reason` |
| `approved`, `rejected` | `python3 -m tools.motion.mmg log --verdict` with the creator's words only | final verdict, logged in the graphics bank; `approved` needs a passing check of this build or `--unverified-reason` (recorded as a bank note) |

`--skip-critic "<reason>"` is for an approved recipe batch-reviewed by one critic run, or for the first piece of a
form in a pack, when the bank holds no approved video of that form and pack to compare against: run the styleframes
pre-screen first (`python3 -m tools.motion.mmg critic-prep --mode styleframes`, the motion-critic on the board), then
`python3 -m tools.motion.mmg check <spec> --skip-critic "first <form> in <pack>"`. It is refused while a trusted critic's judgement of
this build has an open veto (`references/verification.md`, L5).

## Fields

**Identity**
- `schema`: always `"motion-spec.v1"`.
- `id`: the spec id, lowercase kebab, form first (`route-map-santa-monica-joshua-tree`). Same as the folder name.
- `project` (the VID folder name) and `created` (a date), written by `python3 -m tools.motion.mmg new`.
- `caller`: the calling skill (`edit-vlog`, `compose-editorial-short`, `design-explainer-motion`,
  `edit-vertical-short`, `social-derivatives`, `plan-short-visuals`, `plan-video-visuals`) or `sid`.
- `request`: the creator's words, verbatim. Never paraphrased.
- `status`: above.

**`viewer_job`**: one sentence saying what the viewer should take away, plus the emotional job (surprise, clarity,
scale, warmth, trust, tension or relief). Example: "We drove from the coast to the desert in one day", warmth.

**Form**
- `form`: one of the router's forms (`route-map`, `place-stamp`, `kinetic-number`, `title-card`, `photo-moment`,
  `chart`, `callout`, `post-card`, `ui-recreation`, `lower-third`, `transition`, `logo-reveal`).
- `variant`: the recipe's variant (route-map: `local`, `regional`, `national`; kinetic-number: `odometer`, `count-up`,
  `split-flap`; and so on per `forms/<form>.md`).
- `form_params`: the recipe's own parameters, validated against its params schema when the recipe has one.

**`placement`**: `kind` (`overlay`, `full-frame` or `sub-composition`), `sits_over` (`footage`, `paper` or
`presenter`; empty for an opaque full-frame piece) and `neighbours` (what plays just before and after, so
transitions and colour match). Optional: `captions` (`band` or `none`, on 9:16: whether a caption band runs under
it; the probe blocks text in the band only for `band`) and `cue` (what the whole graphic starts on, shaped like a
beat's cue).

**Canvas and duration**
- `canvas`: `aspect` (`16:9`, `9:16`, or `W:H` for a panel), `w`, `h`, `fps` (30 unless the pack says otherwise).
- `duration_s`: the graphic's length, holds included.
- `handles`: `head` and `tail` in seconds of extra material before and after, so the editor can dissolve. A dissolve
  needs a tail handle; the vlog learned this the hard way.

**Style**
- `style`: `pack` (a folder under `design-systems/<brand>/styles/`), `pack_sha` (sha256 of the pack's
  `tokens.json` when the card was validated) and `overrides` (allow-listed tokens only; anything else fails L0).
- `mood_words`: the creator's adjectives, kept as he said them; `intake.md` maps them to tokens.

**`inputs[]`**: every piece of data and media the graphic uses. Each entry has `role` (what it is for, such as
`route`, `stop`, `total-miles`, `photo`, `capture`), `kind` (`geojson`, `gpx`, `number`, `text`, `image`, `video`,
`capture`, `logo` or `audio`), `path` or `value`, `source` (where it came from: a tool, a file, a URL, a person),
`rights` (for example `ODbL, credit on screen`, `own footage`, `analysis-only`) and `verified` (true only when checked
against the source). Optional: `id` (kebab; `copy[].input` names it), `unit`, `said_by` (for a quote), `shoot` (the
footage-bank shoot an image or clip comes from) and `note`. An image or clip from a shoot (it names `shoot`, sits under a
registered shoot root, or sits under a project's `edit/`) is shown by `frames`, `critic-prep` and `sheet` only with the
shoot's recorded `agent_vision` consent.
Every on-screen number needs a source; an unverified number appears only as quoted words (copy role `quote` with
`said_by`). Road names (I-10, CA-62, Highway 1) are names, not numbers.

**`decisions[]`** (optional): the creator's recorded decisions on a number in the request, each with `about` (the number as
written, `3,000`), `decided` (`quote`: someone's attributed words; `measured`: a verified total), `sid_said`, `at`,
and optional `said_by` and `note`. Written by `python3 -m tools.motion.mmg new --decided` or `log --decided`; the router reads them on every
card of the project, so a number-led title routes to `quote` (or `kinetic` for `measured`) without asking again.

**`copy[]`**: the exact on-screen strings, each with a `role` (`title`, `label`, `number`, `sub`, `credit`,
`caption`, `quote`), optionally `input` (the `inputs[]` id or role its facts come from) and, for a quote, `said_by`.
Every string the recipe draws, including a title, miles line, credit or stop label set in `form_params`, must be here;
`python3 -m tools.motion.mmg validate` fails one that is missing. The build may not change a character.

**`layers[]`**: back to front. Each has `id`, `data_role` (the `data-role` attribute the probe reads: `title`,
`label`, `number`, `sub`, `credit`, `caption`, or a non-text role such as `route`, `base`, `pin`), `kind` (what it is
made of: `basemap`, `svg-path`, `text`, `image`, `video`, `block`) and `depth_plane` (0 is the back). At least three
depth planes reads as designed; one flat plane reads as a slide.

**`beats[]`**: the timed actions. Each has `t` (start), `targets` (layer ids), `action` (a plain verb: `draw`,
`reveal`, `land`, `count`, `travel`, `settle`, `drift`), `dur`, `ease` (a GSAP ease name from the craft canon) and an
optional `cue` with `kind` (`word`, `beat` or `time`) and `ref` (the word and its master time, the music beat, or
nothing for a plain time).

**`camera[]`**: moves, each with `t0`, `t1`, `from` and `to` (centre and zoom, plus tilt where the recipe allows it)
and `ease`. The `continuous` flag means the moves hand off without a stop: one continuous camera per graphic is the
default.

**`sound[]`**: hits, each with `t`, `sfx` (a path in the kit SFX) and `db_under_voice` (9 to 14). No sound on
writing or strokes; hits only on the big moments, about one every 6 s at most (craft-canon §8; brand or logo cards
dealt in are the exception). `validate` warns under 6 s.

**Cues on music:** a beat with `cue: {kind: "beat", ref: {"beat": n}}` (or `{"downbeat": n}`, 0-based, or the track
time in seconds) needs an input with role `beat-grid` whose `path` is the sound library grid
(`<banks>/sound-library/beats/<id>.json`) and whose `value` is the track time at the graphic's 0 s. The
beat must start or land within one frame of that grid time.

**Camera budget:** `validate` warns when discrete moves are under 2.6 s apart (`camera_gap`), more than 5 fall in
15 s (`camera_busy`), a zoom of 1.25x or more is faster than 0.55 s x |log2 ratio| (`camera_zoom_fast`), or, with a
timing input and `placement.cue.ref.t_master`, a move starts inside a spoken word (`camera_mid_word`). Continuous
moves and slow drifts (under 1.25x over 1.5 s or more) are not counted (craft-canon §5).

**`build`**: `renderer` (`hyperframes`, the default; `hyperframes` only for the July Core Video Kit; `resolve` only
when the piece must stay editable inside Resolve), `blocks[]` (registry blocks by their real catalog names, or the
recipe module such as `tools/motion/runtime/forms/route_map.py`) and `customize` (what changes from the block's defaults).

**`export`**: `format` (`mov-4444-alpha` for Resolve overlays, `mp4`, or `webm-alpha`) and `quality` (`draft`,
`looks` or `delivery`). A sub-composition exports nothing for delivery; the caller mounts `build/`.

**`assertions[]`**: the motion and layout facts L2 and L3 test. Three sources are merged, in this order, by `id`: the
pack's defaults (`styles/<pack>/assertions.json` or the `assertions` block of its `tokens.json`), the form's
(`assets/forms/<form>/assertions.json`) and the card's own. So a card lists only what changes:
- a full entry: `kind` plus that kind's fields, with optional `id`, `level` (`L2`, `L3`), `severity` (`error` blocks,
  `warn` is reported for review), `when` and `why`;
- a patch: an `id` without `kind`, changing fields of the default with that id (`{"id": "tip-reaches-end",
  "tolerancePx": 6}`);
- an off entry: `{"id": "...", "off": true, "reason": "..."}`; the reason goes in the check report and the creator sees it.

Kinds: HyperFrames' `appearsBy`, `before`, `staysInFrame`, `keepsMoving`, the studio's `reaches`, `followsGeometry`,
`labelTrailsTip`, `landsOnCue`, `noOvershoot`, `monotonic`, `finalHoldBreathes`, and the type checks `minTextPx`,
`maxTextPct`, `noHalo`. The schema owns each kind's field names (`bySec`, `tolerancePx`, `roles`, ...); `tools.motion.runtime.probe`
reads them as they are; `forms/index.md` says what each one passes on. Times are seconds, `"end"`, `"end-1.4"`,
`"param:<key>"` or `"param:<key>+0.2"`; numbers may be `{"token": "<path in tokens.json>", "default": n}`.
`python3 -m tools.motion.mmg build` resolves them into `build/spec.resolved.json` in composition seconds (plus `handles.head`).

**`references`**: `approved[]` (bank items of the same form and style the creator approved as a video), `rejects[]` (what he
turned down, with his words), `swipes[]` (outside references from study mode) and `styleframe_approvals[]` (items he
approved as a board or a still, such as the Phase 0 map board: a direction he liked, never an approved piece to match
or compare against), all filled from `python3 -m tools.motion.mmg find`; each is a bank key or `{id, path, sid_said, note}`. `reject_waivers[]` (`{phrase, sid_said}`) records a rejected look the creator asked for
again, in his words; only that lets `python3 -m tools.motion.mmg validate` pass it.

**`styleframes`**: `moments` (the three times shown: opening, signature, landing, in seconds; `python3 -m tools.motion.mmg new` writes
`[0.0, duration/2, duration - 0.3]` for an opaque piece, and for an overlay the first full frame after the pack's
entrance, the middle, and the last full frame before its exit. The landing is the start of the final hold, never a frame
inside an exit fade. Re-set the moments by hand when you change `duration_s`), `variants[]` (one entry per direction:
a descriptive `id` such as `sf-dusk`, the board `letter` the creator sees, `name`, `differs` (what differs from the other rows),
`params` (the `form_params` this direction overrides, e.g. `{"direction": "dusk"}`), `stills` (written by
`python3 -m tools.motion.mmg frames`, relative to the spec folder), `probe` (written by `python3 -m tools.motion.mmg frames`: the row's probe report and its
blocking flags, which the board note repeats) and `note` (the plain board note, rough edges included)), `board`
(`frames/board.html`), `agent_pick_allowed` (`{by, said, at}`: the caller's words letting the agent pick while the creator is
away, from `python3 -m tools.motion.mmg new --agent-may-pick`) and `pick` with `id` (the chosen variant id, or null for a mix), `mix` (the
variant ids combined, for a pick like "C's colours with A's labels", with what comes from each in `reason`), `by`
(`creator` or `agent`), `reason`, `sid_said` (his exact words; empty when the agent picked) and `at`. `python3 -m tools.motion.mmg log --pick`
writes it, and the same ids go into the critic's `sid_pick` lines.

**`knobs[]`**: the few parameters the creator may tweak late without a new board (line weight, label size, end zoom, hold
length), each with its current value and allowed range. Late changes are knob turns, not new directions. A knob the
builder does not read yet (route-map `label_px`, `route_color`, `camera`, `timing`, `draw`, `done`, `states`;
quote `position`, `eyebrow`, `sub`, `over`, `rule`, `hold_s`, `unit`; any `style.overrides`) makes `frames` and
`build` exit 3 rather than change nothing on screen.

**`budget`**: `tier` (`lean` or `full`), `agents_est` (stated before the run) and `paid[]` with `what`, `usd` and
`approved_by` (empty unless the creator said yes).

**`binding`** (optional, long-form): the design profile's sha, the `script.md` line range and the sha of its text, the
evidence class and the minimum type sizes. Carried over from `tools/motion/explainer/assets/motion-scene.schema.json`;
a bound card goes stale when the script lines change.

**`lineage`**: `parent` (the spec or version this came from), `version` (1, 2, ...), `recipe_version`, `hf_version`
(from `tools/motion/runtime/versions.py`) and `content_hash` (of the build inputs; render file names use it, so a change always
makes a new file).

**Written by `tools.motion.mmg`, not by hand**: `outputs` (`build`, `renders[]` with path, variant, quality, format and content
hash, `sheets[]`, `checks[]`), plus `style.pack_sha`, the stills and the board. Free fields: `notes[]`, and any key
starting `x-`.

## A worked example (abridged)

Abridged: the complete card that passes L0 is `example_spec()` in `tools/motion/mmg.py` (`python3 -m tools.motion.mmg --self-test` validates
it). This one leaves out `layers`, `knobs`, `references`, the `form_params` and the base-map input.

```json
{
  "schema": "motion-spec.v1",
  "id": "route-map-santa-monica-joshua-tree",
  "caller": "edit-vlog",
  "request": "animated route map from starting city to Joshua Tree, classy, muted",
  "status": "picked",
  "viewer_job": {"sentence": "We drove from the coast to the desert in one day", "emotion": "warmth"},
  "form": "route-map", "variant": "regional",
  "placement": {"kind": "full-frame", "sits_over": "", "neighbours": ["cold open", "first desert shot"]},
  "canvas": {"aspect": "16:9", "w": 1920, "h": 1080, "fps": 30},
  "duration_s": 6.5, "handles": {"head": 0.5, "tail": 1.0},
  "style": {"pack": "vlog-family-v1-16x9", "pack_sha": "<sha256>", "overrides": {}},
  "mood_words": ["classy", "muted"],
  "inputs": [
    {"role": "route", "kind": "geojson", "path": "<banks>/geo/routes/<cached>.json",
     "source": "tools/motion/runtime/route.py, OSRM demo server", "rights": "ODbL, credit on screen", "verified": true},
    {"id": "total-miles", "role": "total-miles", "kind": "number", "value": 144, "unit": "mi",
     "source": "OSRM route distance", "rights": "ODbL", "verified": true}
  ],
  "copy": [{"role": "label", "text": "starting city"}, {"role": "label", "text": "Joshua Tree"},
           {"role": "title", "text": "starting city to Joshua Tree"},
           {"role": "sub", "text": "144 miles", "input": "total-miles"},
           {"role": "credit", "text": "Route © OpenStreetMap contributors (OSRM)"}],
  "beats": [{"t": 0.35, "targets": ["route"], "action": "draw", "dur": 4.6, "ease": "power2.inOut"},
            {"t": 5.3, "targets": ["camera"], "action": "drift", "dur": 1.2, "ease": "none"}],
  "camera": [{"t0": 0.2, "t1": 5.3, "from": {"on": "start", "zoom": 1.25}, "to": {"on": "whole-route"},
              "ease": "sine.inOut", "continuous": true}],
  "assertions": [{"id": "tip-reaches-end", "tolerancePx": 6}],
  "styleframes": {"moments": [0.4, 3.3, 6.2],
                  "variants": [{"id": "sf-atlas", "letter": "A", "name": "Paper atlas, ink route", "params": {"direction": "atlas"}},
                               {"id": "sf-topo", "letter": "B", "name": "Quiet topo, slate route", "params": {"direction": "topo"}},
                               {"id": "sf-dusk", "letter": "C", "name": "Low-key dusk, ivory route", "params": {"direction": "dusk"}}],
                  "board": "frames/board.html",
                  "pick": {"id": "sf-dusk", "mix": [], "by": "sid", "reason": "", "sid_said": "<his exact words>"}},
  "budget": {"tier": "lean", "agents_est": 2, "paid": []},
  "lineage": {"parent": null, "version": 1, "recipe_version": "route-map-v1", "hf_version": "0.8.150",
              "content_hash": "<hash>"}
}
```
