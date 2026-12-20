# App UI reference

How the apps the creator names on camera look, at the level a graphic needs: page colour, heading, composer, send button,
chat bubbles. Any graphic that shows one of these apps uses this page, never a generic chat box. The creator on the effects
sampler (2026-10-19): "for Telegram you are using the same input as like Claude... it should look like Telegram...
if you're going to use them, might as well have the accurate ones."

Built as skins of the talking-head `ui-world` effect: `tools/editing/editorial/th_effects/_apps.py`
(`"app": "chatgpt" | "claude" | "grok" | "gemini" | "telegram"`). Logos always come from the logo kit
(`<banks>/third-party-logos/<slug>/`). Change this page first, then the skin.

**Checked** means seen in a capture in `shots/`: headless Chrome, a fresh profile, logged out, 2026-10-19. **Memory**
means described from how the app looks, not yet checked against a capture. Logged-in chat screens need the creator's signed-in
in-app browser or a phone screenshot from him. ChatGPT's site blocks headless Chrome with a Cloudflare check.

## ChatGPT (chatgpt.com), light theme

- Page: white. Heading centred, semibold: "What can I help with?" (memory).
- Composer: one wide white pill (radius about half its height), thin grey border, soft shadow. A "+" on the left,
  placeholder "Ask anything", then a mic, and a black circle on the right. The circle shows a voice waveform while
  the field is empty and an up arrow once there is text (memory; the `chatgpt-site-*.png` product shot agrees on the
  pill and the dark round button).
- Messages: the user's in a light grey bubble on the right; the answer as plain text with no bubble (memory).
- Logo: `openai` (black on white).

## Claude (claude.ai), light theme

- Page: warm cream `#FAF9F5`. The greeting is the orange spark plus a serif line, "How can I help you today?" or
  "Good evening, the creator" (memory; `claude-*.png` is the login page, which uses the same cream and serif voice in dark).
- Composer: a white rounded rectangle (radius about 28 px at our scale), hairline warm border, soft shadow. Text on
  the first row; underneath on the left "+" and a sliders icon, on the right the model name with a chevron and a
  square orange send button with an up arrow, pale until there is text (memory).
- Logo: `claude` (spark, colour).

## Grok (grok.com), dark

- Page: near black `#151515`. Heading centred, white semibold: "What should we explore?" (**checked**, `grok-*.png`).
- Composer: a dark grey rounded rectangle with a faint border. Placeholder "Type @ to search your apps"; under it "+"
  on the left and "Fast" with a chevron plus a round blue-grey send button with an up arrow on the right (**checked**).
- Logo: `grok`.

## Gemini (gemini.google.com), dark

- Page: near black `#131314` with a blue glow rising from the bottom centre (**checked**, `gemini-*.png`). Logged-out
  heading "Look what you can do with Gemini 4"; signed in it greets by name ("Hello, the creator"), in a light weight (memory
  for the signed-in line).
- Composer: a dark pill with a faint border. "+" on the left, placeholder "Ask Gemini" (logged out: "Type @ for
  connectors, skills and more"), the model name with a chevron ("Flash-Lite" logged out) and a mic on the right
  (**checked**). With text, an up-arrow send button replaces the mic (memory).
- Logo: `gemini` (the four-point star, colour).

## Telegram (iOS app), light

- Page: the default chat wallpaper, a soft green to teal to blue gradient under a faint doodle pattern (**checked**
  in the phone screenshots on telegram.org, `telegram-site-*.png`).
- Header: a light translucent bar with "‹ Chats" in iOS blue on the left, the chat name in the middle with
  "bot", "online" or "typing..." under it, and the round avatar on the right (memory; matches the site screenshots).
- Messages: outgoing in light green `#E1FFC7` on the right with the time and two green ticks; incoming in white on
  the left; rounded bubbles with a small tail (**checked** colours in the site screenshots).
- Composer: a light bar with a paperclip on the left, a white rounded "Message" field, and a mic on the right that
  becomes a round blue send arrow once there is text (memory).
- Logo: `telegram` (the paper plane on blue).

## Adding an app

Capture its logged-out page first (`shots/<app>-desktop.png`, `-mobile.png`), note what is checked and what is
memory here, add the skin in `tools.editing.editorial.th_effects._apps` (`APPS`, a skin function, the lint), then preview it with
`python3 -m tools.editing.editorial.effect_preview ui-world --effect '{"app": "<app>", "text": "..."}'`.
