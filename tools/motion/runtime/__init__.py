"""Shared motion-graphics runtime for every studio skill that renders with HyperFrames.

    versions   pinned HyperFrames version, vendored GSAP and font files (one place, never an episode folder)
    project    scaffold a HyperFrames project from a page body (fonts, GSAP, hyperframes.json, no `hyperframes init`)
    render     render (draft|looks|delivery; mov = ProRes 4444 alpha), snapshot stills at exact times, verify output
    board      styleframe board on the review-page kit, for creator picks
    route      real road geometry from OSRM (OpenStreetMap), simplified and cached, with miles and the credit
    probe      L2 measured layout and L3 motion assertions in one Chrome seek pass (probe.py + probe.js)
    forms/     recipe code: route_map.py (route-map regional, approved v1), quote_title.py (title-card quote)

Contact sheets are made by make-motion-graphics/scripts/mmg.py `sheet` (a shared sheet.py is Phase 2).
The front door that drives all of this is studio-plugin/skills/make-motion-graphics (scripts/mmg.py).
Plan: workspace/4-Resources/research/motion-system/2026-10-18-motion-system-plan.md.
"""
