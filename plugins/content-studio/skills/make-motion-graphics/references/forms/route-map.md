# Route map

A real road drawn over a quiet map, with one camera that travels with the line and settles on the whole drive.

- **Status:** regional is `ready` (`tools/motion/runtime/forms/route_map.py`, recipe v1, Phase 0); national and local are
  `recipe-only`.
- **Renderer:** HyperFrames, through `tools/motion/runtime/project.py` and `tools/motion/runtime/render.py`.
- **Default style:** `vlog-family-v1-16x9` (trial). Opaque and full-frame: the map owns the frame. Export
  `mov-4444-alpha` for Resolve (opaque content in a 4444 file is fine), `mp4` for review.
- **Params:** `tools/motion/assets/forms/route-map/params.schema.json`. **Assertions:** `tools/motion/assets/forms/route-map/assertions.json`.

## Viewer jobs

- **Orient:** where the family is going, at the start of a leg. In the parents' trip the road is the plot
  (`edit-vlog/references/styles/family-v1.md`: "each leg opens on the route map").
- **Measure:** how far, shown as the route's own distance.
- Emotional job: warmth and scale, never spectacle.

## Variants and lanes

| Variant | Scale | Camera | Data |
|---|---|---|---|
| `regional` (default) | one drive, about 50 to 400 miles (starting city to Joshua Tree, 144 mi) | starts close on the start, travels with the tip, eases out to the whole drive | OSRM route between city centres |
| `national` (trip overview) | the whole trip over several states (CA, NV, AZ for the parents' trip) | opens on the trip or the current leg; driven legs drawn as done | OSRM per leg, Natural Earth admin-1 state lines |
| `local` | a town or a park, under about 30 miles | one slow push, no zoom-out | OSRM between public places; never a home or street address |

Leg maps (leg 2, leg 3 ...) are parameter runs of `regional` or `national`: `draw: [i, j]` draws stops i to j and
`done: k` shows the legs before stop k as already driven (not wired in `tools.motion.runtime.forms.route_map` v1 yet: `tools.motion.mmg` exits 3 while
`draw` or `done` is set). A new leg on the approved look gets a one-row board (data and labels check), not new
directions; one row needs `lineage.parent` naming a piece the creator approved as a video.

Board rows: `python3 -m tools.motion.mmg new` writes the Phase 0 board's four rows, A `sf-atlas` (paper atlas, ink route), B `sf-topo`
(quiet topo, slate route), C `sf-dusk` (low-key dusk, ivory route) and D `sf-dusk-tilt` (`{direction: dusk,
tilt_deg: 34}`), each built in `frames/<id>/build` and probed; two rows that render identical stills are refused.

Lanes (`lane`):
- `relief` (default): `tools/editing/vlog/map_base.py` hillshade from AWS Terrain Tiles plus Natural Earth, muted *(optional Wave 2, if installed)*
  palette, rendered at 2x (3840x2160) so the camera push stays sharp. Base used by the board:
  `<banks>/geo/relief/relief-muted-4k-socal.png` (+ `.json` with its Mercator bounds).
- `vector`: flat Natural Earth shapes, for a national overview when relief reads busy at that scale.
- `baked-basemap`: a MapLibre bake through `~/.claude/skills/motion-graphics/categories/maps/bake-basemap.mjs`
  (online tiles at bake time, Esri or CARTO terms, attribution on screen). Only with a stated reason.

## Renderer and starting blocks

- Builder: `route_map.page(route, base_png, base_meta, direction, tilt, seconds, title, miles, W, H, credit, title_at)` returns
  `(body, script, css, fonts, assets)` for `project.make(...)`; stills with `render.stills(...)`. Worked example:
  `<projects>/VID-YYYY-MM-example-vlog/edit/v10-sample/opening/make_board.py`.
- Read before changing the recipe: `~/.claude/skills/motion-graphics/categories/maps/module.md` (lanes, determinism,
  attribution and legibility rules; "Restraint (no cheese)"), `~/.claude/skills/hyperframes-animation/blueprints/camera-journey.md`
  (one continuous camera across one world), `~/.claude/skills/hyperframes-animation/rules/svg-path-draw.md`.
- Registry pieces for parts (exact catalog names):
  - component `svg-stroke-trace`: a path that draws from its measured length and holds with drift (the line).
  - component `offset-path-traveler`: something riding a path with tangent rotation (only if a marker other than the
    dot is ever wanted; the default tip is a plain dot).
  - block `us-map`: state shapes with GSAP reveals, for the `national` vector lane.
  - block `us-map-flow`: origin-destination arcs over a US base. Arcs are not roads: use only for a flight, never a drive.
  - block `nyc-paris-flight`: pacing reference for a long trip (plane flyer, marker, landing pop); its look and
    plane icon do not fit the vlog pack.
- Not for this form: block `north-korea-locked-down` (red scribble and editorial wash), block `world-map` (choropleth).

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| Route geometry | `tools/motion/runtime/route.py` `driving_route(stops, name)`: OSRM demo server, OpenStreetMap data, simplified (Douglas-Peucker 0.003 deg), cached in `<banks>/geo/routes/`; or a GPX/GeoJSON the creator supplies | Never hand waypoints and never model-drawn (the v10 sample's 8 hand-placed waypoints were the last). The creator chose the planned OSRM route over his GPS history on 2026-10-18. Raw GPX stays local and git-ignored. |
| Stops | public centres from `<banks>/geo/places.json` (USGS GNIS or Wikipedia coordinates, one source per entry): `python3 -m tools.motion.mmg new ... --stops "City A,City B"` writes each stop with its `source`, rounded to 4 decimals | The trip starts and ends at the starting city: public stops are city centres, never a street address. `python3 -m tools.motion.mmg validate` fails a stop without a `source`; a place not in `places.json` is added there with its source first. |
| Distance | `route["miles"]`, `route["legs"]` from the same call, or the car's trip log | The miles line shows only this number. `python3 -m tools.motion.mmg frames` and `build` fetch the route before L0, so the miles line is checked against it, and the builder fails a copy `sub` that disagrees with `route["miles"]`. Agent estimates (`edit/v05/facts-mileage.json`) are never shown as fact. |
| Base map | `tools.editing.vlog.map_base`, palette `muted` | "vibrant" exists only as the rejected option. *(optional Wave 2, if installed)* |
| Credits | `route["credit"]` ("Route © OpenStreetMap contributors (OSRM)") and the base's `credit` ("Terrain: Mapzen/AWS Terrain Tiles (SRTM, USGS); boundaries: Natural Earth") | On screen, small, low corner, `data-role="credit"`. ODbL needs the OSM credit; the terrain credit stays on screen. |
| Stop labels | place names in the creator's spelling | Short names ("starting city", "Joshua Tree"); one size while the camera moves. |

## Beats

Reference: the 6.5 s regional map in `tools.motion.runtime.forms.route_map` (T = duration).

| t (s) | What happens | Ease |
|---|---|---|
| 0.0 | Full frame: the map close on the start (zoom 1.25), the start pin and its label already on screen | none |
| 0.2 to T-1.0 | Camera zoom from 1.25 to the whole-drive framing (every vertex of the route inside about 62 % of the width, zoom clamped 0.45 to 1.4) | `sine.inOut` |
| 0.35 to T-1.55 | The line draws and the tip rides it; the same progress value drives the camera target | `power2.inOut` |
| 0.5 to 1.3 | Title and miles line rise 10 px and fade in, 0.15 s apart | `power2.out` |
| as the tip passes each stop | That stop's pin and label fade in over 0.5 s, just behind the tip | `power2.out` |
| T-1.55 | Arrival: the tip sits on the end pin | none |
| T-1.0 to T | Final hold breathes: zoom from the landing value up by 0.02 / 1.2 per second, an absolute `fromTo` that starts once the zoom has landed; `python3 -m tools.motion.mmg build` carries the same rate through the tail handle | `none` |

Lengths: 5 to 8 s for a regional or leg map, 6 to 10 s for the national overview. Render a tail handle (about 1 s
longer than used) so the editor can dissolve out of it (vlog lesson, 2026-10-18 v10s-e). No relative `"+="` tween
values: one overlapping the zoom read its start on first render, so a multi-worker render jumped (fixed 2026-10-18;
`python3 -m tools.motion.mmg check` L1 now fails them).

## Camera

- One continuous move. The camera target follows the tip until 55 % of the route, then eases (smoothstep) to the
  middle of the whole drive. Zoom runs on its own curve; nothing stops between moves.
- Labels and pins live in screen space at a constant size: they never grow or shrink with the camera.
- Flat by default. Tilt (`tilt_deg`, direction D on the board used 34°) tips the map back so the road recedes; the creator
  has not decided whether the map may tilt. A tilted map must still put the end pin on the end of the line.

## Sound

None by default; the leg's music bed carries the map. If one is wanted: a single soft hit at arrival from the kit SFX
(`tools/motion/explainer/assets/sketchnote-9x16-kit/sfx/click-soft.mp3`), 9 to 14 dB under the voice or bed, placed
by its peak (`tools/editing/longform/sfx_peaks.py`). No whoosh on the camera move, no sound on the line drawing.

## Default assertions

`tools/motion/assets/forms/route-map/assertions.json`, in short:
- L2: full frame at 0 s (base, start pin and start label); labels at least 44 px; labels at most 6 % and the title at
  most the pack's title limit; no halo, stroke or light shadow on any text; credit on screen.
- L3: the line follows the route input within 3 px at 50 samples; the tip reaches the end pin by T-1.4 s within
  4 px; each label appears 0 to 0.6 s after the tip passes its stop; the title and miles line stay in frame (stop
  labels may ride the camera off an edge mid-travel, but probe's safe-zone check blocks any label outside the safe box
  at the landing); no static window over 2.5 s; the final hold moves at least 0.5 px and at most 24 px.

## Knobs the creator may tweak

`direction` (`atlas`, `topo`, `dusk`), `tilt_deg`, label side per stop (`dx`, `dy`, `ax`, `ay`), duration, title and
miles line on or off. Not wired in `tools.motion.runtime.forms.route_map` v1 yet, so `python3 -m tools.motion.mmg frames` and `build` exit 3 while they are set:
the route colour (`route_color`, within the pack's muted set, never the accent `#C8643C`), label size (`label_px`; v1
draws 52 px), camera start zoom and end fill (`camera`), `timing`, `draw`, `done`, `states`, and any `style.overrides`.

## Approved examples

- No route map is approved as an animated piece yet. The first one has no approved video to be judged against: run
  the styleframes critic pre-screen, then `python3 -m tools.motion.mmg check <spec> --skip-critic "first route-map in vlog-family-v1-16x9"`
  (refused while a trusted critic's veto on the build is open), or compare against its own previous build.
- **Phase 0 styleframe board, 2026-10-18 (a styleframe approval, not an approved piece):**
  `<projects>/VID-YYYY-MM-example-vlog/analysis/opening-board/board.html` (stills in `img/A-0.png`
  to `img/D-2.png`; A paper atlas, B quiet topo, C low-key dusk, D dusk tilted 34°; route 144 mi via I-10 and CA-62).
  the creator: "Yeah, I love this. This is much better. Thank you so much. Please proceed." That approves the direction set,
  not one row; the pick and the tilt question are open, and the animation has not been watched. In-context reel:
  `edit/v10-sample/opening/opening-map-pick-reel.mp4`. In the graphics bank as
  `VID-YYYY-MM-example-vlog/opening-route-map`, whose only version is `board.jpg`; an agent note there
  (2026-10-18) records that the approval was of styleframes. `tools.motion.mmg` counts it under
  `references.styleframe_approvals`, never as `references.approved`, a critic comparator or a `lineage.parent`.
- **Base:** the muted relief the creator preferred on v10s (2026-10-18): the muted one "was better".

## Rejects (the creator's words)

- 2026-10-18, v10s-k, saturated relief: "Man, I feel like the previous one was better... This looks so cheap, like
  cheap, low quality. This is not what posh, the kind of videos that you watched, looks like."
- 2026-10-18, N007 on v10l (`tools.editing.vlog.graphics` `route_map`: accent-orange line, labels on a white paper halo): "Whatever you *(optional Wave 2, if installed)*
  have here is terrible, but even the previous one didn't look good. I like what you're going with here, but choose
  better colors, not a red line, and remove that white shading around the fonts and everything."
- 2026-10-18, N006 on v10s: "starting city and Joshua Tree still maybe are small." Labels stay at 44 px or more.
- 2026-10-18, v10s-e review: the route ran through its first label. The start label sits away from the direction of
  travel.
- Research (state of the art, 2026-10-18): a practitioner's first AI map had the right style and the wrong route.
  Geometry is data.

## Current tools

- `tools/motion/runtime/forms/route_map.py`: recipe v1 (regional, flat or tilted, directions `atlas`, `topo`, `dusk`).
- `tools/motion/runtime/route.py`: OSRM geometry, miles per leg, credit string, cache.
- `tools/motion/geo/relief.py`: the relief base; `tools/editing/vlog/map_base.py` forwards existing callers to it. *(optional Wave 2, if installed)*
- `tools/editing/vlog/graphics.py` kind `route_map` (kit `vlog-graphics-v7`): the N007-rejected look. Its `draw` and *(optional Wave 2, if installed)*
  `done` leg logic is the reference for leg maps until the recipe has it; the kind will delegate to the recipe.

## Known gaps before the first delivery

- The credit: `route_map.page(..., credit=...)` draws it (`#cr`, `data-role="credit"`, fading in with the title block)
  and `python3 -m tools.motion.mmg build` passes the card's `copy[]` credit verbatim. It is small and on screen; the creator has not seen it yet.
- Labels are timed from where the drawn line passes each stop (its nearest point on the path), so a middle stop on a
  three-stop map lands with the tip too; a label near the frame edge fades before the edge cuts it.
- L1 (`hyperframes check --strict`): fixed 2026-10-18. Label sizes now come from Pillow and the vendored font
  (`route_map.label_box`), not `offsetWidth` in the seek callback (`gsap_callback_dom_measurement`), and both maps
  pass `--strict` and the probe. Earlier fixes: the title block and credit start hidden with `gsap.set`
  (`gsap_timeline_set_initial_hide`), `#world` carries `data-layout-allow-overflow` (`escaped_container`), and
  `tools/motion/runtime/project.py` mounts the body in a plain `#stage` wrapper (`nested_structure_needs_subcomposition`).
  `followsGeometry` is still a review flag (not measured by probe.py v1).
- Tilted maps: pins are placed with a flat cosine approximation of the tilt. Probe of the board builds (2026-10-18):
  on D (tilt 34°) the tip ends 19 px from the Joshua Tree pin; flat C lands on it. `tip-reaches-end` (4 px) catches it.
- On the board builds the starting city label left the left edge from about 2.6 s while the camera followed the tip.
  Labels now fade near the frame edge (2026-10-18); leaving mid-travel is allowed, never at the landing.
- No `draw`/`done` legs, no `national` or `local` variant, no `vector` lane in the recipe yet.
