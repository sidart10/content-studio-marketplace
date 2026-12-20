# Canvas engine page

Use the `canvas` form and `page` variant for a graphic drawn by an HTML engine that exposes `window.render(seconds)`. The root composition sizes a borderless iframe to the frame and drives its page with the shared HyperFrames clock.

| Spec field | What to supply |
|---|---|
| `form_params.engine_dir` | A dedicated folder beside the spec, such as `engine/`. Include the engine's scripts, fonts, images, data and licence notices. The build copies the tree to `assets/engine/` with relative paths intact. |
| `form_params.entry_html` | HTML path relative to that folder, such as `pages/scene.html`. Use local relative URLs for dependencies. |
| `duration_s`, `canvas` | Designed duration in seconds, plus the existing head and tail handles if needed. The default Shorts pack supplies 1080×1920 at 30 fps. The engine receives composition seconds including handles. Size its drawing surface and camera for the chosen aspect. |
| `form_params.engine_credit`, `form_params.license` | Record the author, source and pinned revision for third-party code, and its licence identifier. For an MIT engine, ship the original copyright and permission notice, retain the file headers, and credit the port in `studio-plugin/THIRD_PARTY_NOTICES.md`. Credit other assets under their own terms. |
| `copy[]` | Every word drawn on screen, so the render can be checked at phone width. |

Define `window.render` before initialization ends. For asynchronous fonts, data or images, expose `window.canvasReady` as a promise that resolves after all required inputs load. Each call to `render(seconds)` must paint the complete requested frame. Reset seeded random generators at the beginning of **each draw**. Derive positions and camera state from the supplied time so a direct jump reproduces the same picture.

Use the usual `mmg new`, styleframe pick, `build`, `render` and `check` commands. Styleframe variants can select a different engine folder or entry page. See [verification](../verification.md) for the pixel checks.
