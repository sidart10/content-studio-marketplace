---
name: make-carousel
description: "Make Instagram and LinkedIn carousels (1080x1350 slides plus a PDF) from a proven format recipe: the archive photo story (real photos by year, a real document where the story turns, big quotes, every credit), with more formats added only after approval. Sources photos, real documents and screenshots, writes story.json, renders in the house post look (black + muted gold, mono alt) with render_story, checks fit, words and credits, and hands over a contact sheet. Use when asked for a carousel, photo story, slide post, 'turn this story into a carousel', or a carousel in a social package or stand-alone post. Not for quadrant charts (make-quadrant-chart), chart explainers (render_explainer), Short covers, thumbnails, standalone quote cards, captions only (social-derivatives, write-social-posts), or posting (publish-video)."
---

# Make carousel

Run tool commands from the checkout root. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; `references/` paths are relative to this skill.

One skill, one look, one renderer; each **format** is a recipe in `references/recipes/` that owns how its content is found, what order the slides go in and what it must pass. The look and the checks below are shared and never change per recipe.

## Recipes

| Recipe | Status | Use for |
|---|---|---|
| `recipes/photo-story.md` | **approved** (the creator, 2026-11-29: "yeah much much better") | a real story with people, a turning-point document and quotes: founding stories, splits, deals |
| `recipes/hidden-company.md` | **approved** (the creator, 2026-11-29, on the Ajinomoto carousel: "yes these are great thank you so much") | an unknown company or material that everything depends on |
| `recipes/quote-reversal.md` | **approved** (the creator, 2026-11-29, after the stand-alone rewrite: "yeah sounds good kay and contnue") | one person's decision that turned out the opposite way, told through their own words |
| `recipes/keyword-resource.md` | **approved** (the creator, 2026-11-29: "yes not bad") | a repo or tool with a live DM offer: steps, real screens, "comment KEYWORD" close |
| `recipes/same-frame.md` | **approved** (the creator, 2026-11-29, on the OpenAI leavers carousel: "sure this isnt so bad either"; less keen than on the other two) | a list of the same kind of thing in order: who left a company and what they built, model generations |
| `recipes/headline-chain.md` | **approved** (the creator, 2026-11-29: "yes sure looks decent") | same-fortnight news people half know: one bold sentence per press photo, headlines read as a paragraph |
| `recipes/decoded.md` | trial: first carousel not yet approved | a famous artifact (a landmark paper, keynote, memo) taken apart one real crop at a time |
| `recipes/real-conversation.md` | **rejected** (the creator, 2026-11-29: "this one is terrible"; don't use) | real logged AI runs shown as an escalating exchange: base vs chat, before vs after |
| `recipes/chart-hook.md` | trial: first carousel not yet approved | a number that moved unexpectedly: one striking real chart as the turn, photos around it |

A trial recipe may be used only to make its first carousel for the creator's review. It becomes approved when the creator approves that carousel; record his words in the table. New formats from the research (`<banks>/research/creator-studies/2026-11-carousels/teardown.md`, recipes R1-R9, ranked strongest first) join here the same way, one at a time, strongest first.

## Steps

0. **Find the finding first.** The creator, 2026-12-16, on our carousels: "all of our work and stories are very surface level and shallow and that doesnt help anyone". Before any slide, write three lines and show them to the creator with the cover:
   - **Question:** one real people already ask (look in the idea bank's `asks` table first) that the sources don't answer on their own. Say who asks it and what reaction the answer should get; no likely reaction, no carousel (the creator, 2026-12-16).
   - **Work:** what we did to answer it (added up, split, ranked, compared, put on one timeline), from which sources. Read the project's `research/` notes first; the finding is often already there and unused.
   - **Finding:** one sentence the reader couldn't get from a headline, plus what it doesn't show. Estimates are marked as estimates on the slide.
   If the finding line only restates a known fact, don't make the carousel; say so and offer the closest question that would work. A photo story or quote story passes when its documents show something most coverage leaves out. Analysis doesn't mean density: one finding, one main visual, the calm look.
1. **Pick the recipe** from the story's shape, not from its topic. If no approved or trial recipe fits, say so and suggest the closest format from the teardown; don't stretch a recipe.
2. **Find the content the recipe's way.** Every fact comes from the project's claim ledger or a primary source; disputed details are credited to who reported them or left out (the project's `AGENTS.md` lists them). Pictures, for every recipe:
   - A named person: a Google Images search for the name and the story's year in the browser (`aside`, or the T3 preview tab), then Google Lens on the best hit to find its original page and photographer. A clear, front-facing face at about the right age (`photos-match-the-year`). Never crop a face out of a panel, group or projected slide when portraits exist (the creator, 2026-11-29: "why not you do a simple google search"). The clearest front-facing face at the right age wins whatever the source; a Commons search by name and year is a fine second look. A press photo whose page names no photographer is credited "Press photo via <outlet>".
   - Size: a full-bleed cover photo needs at least about 1100 px on its short side and a crop that keeps the whole face (forehead to chin); a soft or tight crop gets a better photo, not a bigger zoom.
   - Keep the whole head with room above it; hair cut off at the top edge looks awkward (the creator, 2026-11-29, on a tight Dario crop). Auto focus leaves that room, but it can't add what the file lacks: take the uncropped original over a tight `(cropped)` Commons copy.
   - Every picture shows the person or the real thing the slide names. No abstract stand-ins: a satellite map for "a private dinner" meant nothing to the creator.
   - File each picture in the project's `assets/broll/` with a JSON sidecar (source page, file URL, creator, date, licence or `news-commentary` basis, credit line, sha256). Commons files come from `python3 -m tools.assets.broll.fetch_archive get`; a press photo is registered third-party with its on-slide credit.
3. **Write `story.json`** (scratch files go in your own subfolder of the scratchpad; other sessions share it) in `<project>/publish/social/carousel-<recipe>/` (spec format in `tools/writing/posts/render_story.py`'s docstring: cover (`"layout": "top"` puts a busy screenshot above the title), photo, headline (full-bleed photo + one sentence), email, command (a mono card per step), quote, text, stat, close; `[[phrase]]` sets the key words in gold). The words are a draft for the creator; quote his script lines where they fit. At most 10 slides, about 35 words on a photo slide.
4. **Render both looks:** `python3 -m tools.writing.posts.render_story <story.json> --out <dir>/gold --palette gold --pdf <slug>` and again with `--palette mono` into `<dir>/mono`. Fix every fit problem by cutting words, never by shrinking type.
5. **Check before the creator sees it:** open the contact sheet and every slide at phone size. Check alignment by eye too: the fit check flags text past the side margins, but uneven columns or a lopsided block still need a look (the creator, 2026-11-29: "things are not aligned"). Each photo shows a clear face or the named thing, placed by `"focus": "auto"` (the default: Apple Vision finds the largest face and puts it at the same spot and size on every slide; set `focus`/`zoom` by hand only for objects or when auto picks the wrong face); every photo carries its credit and the close lists them all; no slide repeats the one before; the cover makes one claim with a stake; the carousel stands alone, so no slide or caption says "part N" or points at a part (the creator, 2026-11-29: "what is the part 6 here means? these are separate from the video"); name the series instead ("a Short series on my profile: How Anthropic began"), and every line reads plainly to someone who never saw the Short; the payoff sits on one of the two slides before the close. Date order beats the recipe's slide order when the story has an epilogue. The small page counter in the footer stays; what recipes forbid is "01/08" style labels and "save this". Captions: when a calling skill (`social-derivatives`, `write-social-posts`) writes them, leave them to it; when the creator asked for the carousel directly, draft `caption.md` (Instagram and LinkedIn: line 1 the cover claim in plain words under 80 characters, then two or three lines, the credits line) and run it through `social-humanize`.
6. **Show the creator** the contact sheet and cover, say which recipe, what's sourced where, and which words are drafts. His notes go back into the recipe's "the creator's notes" section the same turn (plus the memory note and `python3 -m tools.analytics.learnings fold`).

## Shared look

Black + muted gold (`gold`, default) or mono, Inter Tight / Inter, JetBrains Mono for emails, black-and-white photos (`studio-plugin/references/post-styles/README.md`). Email cards sit centred with a plain gold underline on the key line. Don't invent new looks per recipe; a recipe that needs a new slide kind adds it to `render_story.py` for everyone.

## Gates

- Nothing is posted, scheduled or sent without the creator's "send it"; posts go out from `exports/master/` through `publish-video`.
- Every carousel also gets an X version (creator 2026-11-30: "why hasn't the demis carousel [gone] on X? i saw it on instagram"). X takes 4 images per post, so it goes out as a thread: slides 1-4 on the first post, the rest 3-4 per self-reply (`post_content send --in-reply-to <first post> --images ...`), lowercase text with acronyms in capitals (`x-1.txt`, `x-2.txt`... beside the carousel's captions). Queue it with the Instagram and LinkedIn posts under the same "send it".
- No paid image generation without the creator's OK per batch; real photos first.
- Only likeness-ledger "yes" images of the creator; never his name, handle or email in outside requests.
- Instagram carousels cap at 10 slides in our posting code.

## Who hands work here

`social-derivatives` (a video's social package) and `write-social-posts` (stand-alone posts) send every carousel here and keep the captions. One-page chart explainers stay with `tools.writing.posts.render_explainer` (`post-styles/README.md`).
