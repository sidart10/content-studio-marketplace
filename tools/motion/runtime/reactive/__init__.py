"""Reactive effects: graphics that answer something in the footage (hands now; head, body, beat, words next).

Owner: studio-plugin/skills/make-reactive-effects (SKILL.md; references/recipe.md says how to add a reactor or a
signal). Three parts, each grown by adding one file:

  signals   trackers in make-reactive-effects/scripts/ (hand_track.py, ...) that all write the track format in
            tracks.py; tracks.resample() turns one into a row per frame for a reactor
  reactors  one module each here (swarm.py, ...). A reactor exports:
              NAME, SIGNALS (the tracks it reads), GAIN (the cfg key that scales its answer; the probe sets it to 0
              for its no-signal run), RUNTIME ("pixi"), FPS, EXAMPLE, config(...) -> C, lint(e, i),
              SIM_JS (C -> {P, S, N, FR}: x, y, z first and alpha last, S numbers per element per frame),
              DRAW_JS ((C, sim, back, fore) -> renderAt(u)),
              PRESENT_JS ((C, f) -> should it be answering the signal live at frame f),
              MUTE_JS ((C, f0, f1) -> a copy of C with the signal removed from those frames),
              and optionally PROBE_JS ((C, sim) -> {name: {value, pass, note}}) for its own measurements
  stage     stage.py: the two canvases (behind the cut-out, in front), simulated once, redrawn per seek

A builder places a reactor (compose-editorial-short's th_effects/swarm.py for talking-head Shorts). The gate is
make-reactive-effects/scripts/reactive.py probe: the reactor must visibly answer its signal.
"""
from . import swarm

REACTORS = {m.NAME: m for m in (swarm,)}   # add a new reactor module here
