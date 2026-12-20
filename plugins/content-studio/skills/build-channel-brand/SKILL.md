---
name: build-channel-brand
description: Build, revise, validate, and govern the creator's reusable YouTube channel identity and Core Video Kit. Use for channel-wide profile marks, wordmarks, banners, watermarks, typography, thumbnails, title cards, chapter transitions, lower thirds, captions, diagrams, evidence frames, screen-demo treatments, B-roll mounts, calls to action, end screens, motion language, or sonic identity. Do not use for episode-specific visuals or to publish anything.
---

# Build Channel Brand

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Treat the channel asset registry as the production queue. The channel's human-readable design document owns creative intent; its adjacent validated `design-system.json` owns executable colors, typography, stage modes, layout values, motion tokens, and recognition constraints.

Skills own method, routing, review criteria, and approval gates. Never encode a channel's palette, font names, surface treatment, signature accent, creator name, or timing values in `SKILL.md`. Renderers consume a manifest-selected design profile instead.

## Workflow

1. Read root Configuration, the Content Creation Area rules and memory, then the registry, human brand document, adjacent executable design profile, asset production plan, and current implementation kernel. Verify the profile with `python3 -m tools.assets.brand.sync_design_system <design-system.json> --check` when it is already active.
2. Identify the requested registry ID. Extend it instead of creating a competing logo, thumbnail system, intro, transition, diagram language, or template.
   - For core video templates, keep template IDs stable; separate template semantic versions from render revisions. Example props are preview copy, never implicit episode wording. Preserve earlier receipts and source snapshots, and record implementation changes before selecting a new review in the channel registry.
3. Verify dependencies. If a required decision is open, create the smallest controlled audition or proof that resolves it.
   - For `VD-003` diagrams, comparisons, timelines, evidence, and citations, require a sourced semantic diagram specification and route visual development through `design-explainer-motion`. A generic flow renderer is a low-level primitive, not a finished brand family.
   - For `VD-004` screen-demo treatments, require authentic capture plus explicit zoom, focus, cursor, annotation, and redaction states. An empty-media fallback is never review evidence.
4. Separate fixed rules from open variables. A provisional lock permits production testing but does not convert every detail into an immutable brand rule. Put executable changes in the design profile, version it, validate it, and rerun the affected proofs; do not patch the skill to change the look.
5. Assign one authoritative owner:
   - Deterministic static design for logo files, channel art, and thumbnail masters.
   - HyperFrames (the main motion renderer) for reusable motion, diagrams, captions, UI framing, cinematic sequences, transitions, website capture, channel kit pieces (title cards, chapter breaks, lower thirds, end screens), and audio-reactive treatments.
   - Image generation for text-free portrait, metaphor, texture, and keyframe ingredients.
   - Authentic screen capture for product behavior.
6. Keep reusable channel implementation, templates, and validation logic inside `youtube-content-studio`. Keep proofs and approval notes in the channel-system project. Use the configured coding root only if a renderer becomes an independently deployed product or repository. Do not promote drafts to Resources.
7. Validate the asset in every surface that can break it. Include small-size thumbnail review, circle-safe avatar review, banner crop review, 16:9 and 9:16 review, motion holds, contrast, typography, safe zones, and factual integrity as applicable.
8. Update the registry status and outputs only after the files exist and validation passes. Append the decision to project memory.
9. Stop at the creator's approval gate. Do not treat a generated proof as approval.
10. Promote a reusable asset to the approved design-system resource only after the creator approves it and the channel-system project names it canonical.

## Design profile contract

- Validate profiles against `assets/design-system.schema.json` and the bundled sync script.
- `DESIGN.md` explains the visual reasoning; `design-system.json` provides deterministic values. Neither replaces the asset registry or human approval receipt.
- Every schema-6 video manifest records `design_system.profile_id`, `release`, repository-local `source`, exact `sha256`, and an explicit `overrides` object.
- Overrides are episode-level exceptions, not silent brand mutations. Document and review each non-empty override in that video's visual plan.
- Any renderer runtime may hold a generated active projection for bundling. It is a disposable cache produced from the selected external profile, never the canonical design source.
- A new channel or future redesign supplies a different conforming profile; it does not require a new motion-design, thumbnail, editing, or packaging skill.

## Core Video Kit gate

Build the reusable scene families as one system: hook, micro-sting, title and premise, chapter transition, concept and claim frames, lower thirds, captions, diagrams, comparisons, timelines, evidence, citations, screen-demo framing, B-roll mounts, transitions, CTA, and end-screen bed.

For the Signal Cut bookends, read `assets/signal-cut-template-contract.yaml`. Treat the sting, chapter transition, and end screen as three independent reusable templates with shared typed inputs. A combined sequence is review-only and must never be presented as the deliverable.

For sonic identity, read `references/sonic-identity-contract.md`. Define the recognizable material and timing grammar here, then route local synthesis, recording, import, provenance, and technical validation to `produce-video-assets`. Keep every audition in `proofing` until the creator approves it against the complete motion and spoken sequence.

Test the kit in one two-minute sample sequence before marking its component families implemented. Isolated beautiful frames are insufficient if pacing, hierarchy, and transitions fail together.

For every explanatory or screen-led family, separate three gates:

1. **Runtime health:** lint, types, composition discovery, and deterministic render checks.
2. **Creative proof:** script-synchronized semantic brief, three visual routes, approved styleframes, continuous motion proof, authentic evidence, responsive behavior, and human review.
3. **Operational integration:** the two-minute sample using the exact approved components in sequence.

Runtime health may set `implementation_status: mechanically_verified`; it may not set the registry family to `verified`, `implemented`, or `approved`. A family advances only after its creative proof passes. If the component accepts only labels or empty placeholder media, mark it `development_primitive` and block it from approval boards.

## Boundaries

- Never place authoritative text, logos, UI, citations, or evidence inside a generated image.
- Never call a separately billed provider without showing the cost shape and receiving explicit approval.
- Never create a second status tracker beside the registry.
- Never combine distinct reusable screens in a way that obscures their individual purpose, inputs, or approval state.
- Never submit a diagram whose semantic model is only `steps: string[]`, or a screen-demo proof with empty or generated placeholder media, for approval.
- Never duplicate executable visual tokens in skill prose, templates, or renderer constants when the design profile can own them.
- Never publish, upload, schedule, or send.
