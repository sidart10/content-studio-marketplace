# Post craft

How to write each written format now lives in one guide per format, built from the 2026-10-18 post-writing study (the creator's own posts and outside writers, each scored against its account's median). Read the guide for the format you are writing:

| Format | Guide |
|---|---|
| X post (280 or fewer) | `studio-plugin/references/post-formats/x-post.md` |
| X long post (video captions on X too) | `studio-plugin/references/post-formats/x-long-post.md` |
| X thread | `studio-plugin/references/post-formats/x-thread.md` |
| X Article | `studio-plugin/references/post-formats/x-article.md` |
| LinkedIn post | `studio-plugin/references/post-formats/linkedin-post.md` |
| Carousel (Instagram, LinkedIn document): copy spec | `studio-plugin/references/post-formats/carousel.md` |
| Quote card: copy spec | `studio-plugin/references/post-formats/quote-card.md` |

Rules every format shares, the evidence tags and the stage table: `studio-plugin/references/post-formats/README.md`. The same guides drive stand-alone posts (`write-social-posts`), so a video's thread and a stand-alone thread meet one standard; check each piece with `python3 -m tools.writing.posts.validate_post text <file> --format <format> --platform <platform>`. Hooks: `studio-plugin/references/hook-principles.md` §10 "Written hooks" (themes, the curiosity and identification tests, the preview per platform; never call the audience out). Then the AI-tells pass (`ai-tells.md`) and the platform table (`platforms.md`).

Status: approved by the creator on 2026-10-18 ("Yes, I do approve"); `reel-caption.md` is still a draft.

## Choosing ideas from a video (what the creator has accepted and rejected)

- **Keep:** ideas that explain something concrete and checkable. On the AI memory video the creator liked the thread showing what is in front of the model, in order, with a source anyone can read.
- **Cut:** a hypothetical example from the script retold as a text story. The creator called the "say I'm making a video every week" font thread terrible: nothing really happened, so there is no payoff.
- **Explain abstract advice.** "Build a check" only landed once it said what a check looks like (show the sources, the changed lines, the passing tests). Mark examples that are not in the video so the creator can confirm them.
- **One topic per thread, and never knock a product.** On the AI-history video (2026-10-11), the creator rejected a package where every piece circled the cold open "is it just copying OpenClaw". It read as knocking OpenClaw, and the point of each post got lost. He wanted separate threads on Claude Code and bash, agent skills, cloud VMs and workspace folders, each with its own carousel. After rereading, he found several of the first posts good, so revise selectively.
- **Credit the right thing.** "Claude Code shipped the bash tool" was wrong: the tool already existed. What changed was how the agent used it. Check every "first" or "invented" claim.
- **Fewer, better.** Don't turn every section into a post. A video usually yields a main long post, two or three deeper pieces and a handful of single posts; a thread only when the creator asks or an approved plan slot says x-thread (post-formats README rule 13). Readers stop after post 1 of a thread (post 2 gets about 15% of its views), so a long post often beats a thread: see `x-thread.md`.

## Source

The earlier hook mechanism list, thread and LinkedIn structure in this file were adapted from the MIT-licensed social-media-skills plugin (`hook-writer`, `thread-writer`, `linkedin-post-writer`, `cross-platform-repurposing`). On 2026-10-18 they were replaced by the evidence-based format guides above; the plugin's "callout" hook mechanism is dropped (callouts are banned: hook-principles §3). See `studio-plugin/THIRD_PARTY_NOTICES.md`.
