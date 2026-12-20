# Prompt guide for thumbnails of the creator

Written 2026-10-12 after five rejected rounds and two that the creator liked on the AI-history video (VID-YYYY-MM-example). Research behind it: OpenAI's GPT Image 2.5 prompting guide, Google's Nano Banana guide, the last30days run `~/Documents/Last30Days/ai-youtube-thumbnail-prompts-with-nano-banana-pro-and-gpt-image-2-5-raw-v3.md`, and a study of GothamChess outliers (`~/Pictures/thumbnail-research-2026-10/gothamchess/`, study only).

## Face lock (2026-10-13)
- `rebuild` and `variant` put the creator's face back from the base photo on every output (`tools/presenter/likeness/face_restore.py`). A mismatched expression or head angle is rejected and the round repeats (`--want`, `--max-rounds`).
- So **choose the base photo for its expression first**, then design around it. The prompt now asks the model to keep Image 1's expression and head angle, keep his face large, and not tint his skin.
- Why: a face-recognition score (optional face-embedding check) rated the creator's "close" images as highly as his "yes" ones (calibration on 131 rated images), because his "close" verdicts are about eyes, nose, beard and grooming. Restoring the real face fixes those by construction; the creator confirmed it ("yes", 2026-10-13).
- First run: `<house-style>` "4 YEARS LATER" on the denim photo, 2 of 2 passed face lock in one round ($0.19 plus $0.24 for drafts). The creator: both look like him. He liked the calmer <house-style> look, but called the warm-glow A "the most compelling"; of the two new ones he preferred the less tight framing, and called the closer one "too zoomed in, but decent".
- So framing: head and shoulders about a third of the frame height, with some jacket and the logos at full size; not a tight face crop. Keep some of warm-glow's contrast (dark surround, warm light on him) for punch.

## The method (updated 2026-10-12, evening): style references, as Riley Brown and Brendan Jowett do it
`python3 -m tools.thumbnails.generation.make_presenter_edit styled --style <set> --brief "<one sentence>" --text "<exact headline>" --identity <yes> --ref <logo>`
- **The look comes from reference thumbnails, not from the prompt.** `thumbnail-studio/style-refs/style-sets.yaml` holds curated sets of proven outliers:
  - `warm-glow`: Riley Brown's dark studio, orange underglow, huge glossy logos, pill caption
  - `clean-studio`: Brendan Jowett's bright white desk set, bold condensed headline, 3D tiles
  - `dark-desk`: Brendan's dark version
  - `product-hero`: MKBHD's product huge in hand
  Eight of them go in with every request as style references, never to be copied.
- **The brief is one sentence** about "the presenter" (not "me"): what he is doing and the hero objects. Feed logos as kit tiles.
- **The model writes the exact headline** (GPT Image 2.5 is reliable with text). `tools/thumbnails/checks/text_ocr.py` (Apple Vision) checks the spelling of every output automatically.
- **The styled draft is only a design.** On its own it invents a lookalike: 0 of 4 looked like the creator on 2026-10-12 ("none of the faces look like me"). Always run **step 2, `python3 -m tools.thumbnails.generation.make_presenter_edit rebuild <approved photo> --design <draft>`**. His approved photo is the base image and the draft supplies the layout, light, logos and caption.
  - Result: the denim-on-black photo rebuilt into the warm-glow draft was 2 of 2 "yes", on GPT Image 2 and on Seedream 4.5 (Seedream outputs 4096×2304).
  - Pick a base whose pose and framing are close to the draft. The cream-sweater photo restaged into a seated desk scene was 0 of 2.
  - Second round, same night: Seedream rebuilds were 1 of 3 "yes" (only where the base photo already had the draft's exact expression, shocked hands-on-cheeks); the creator called the other two "closish but not good". Re-running those two on GPT Image 2.5 (`--model gpt25`) gave 3 of 4 "yes". **Use gpt25 for rebuilds by default; Seedream only when the base pose matches the draft exactly.** Rebuild from the earlier rebuild as the design: it keeps the layout the creator already liked.
- **Style:** `<house-style>` is the default house look from 2026-10-13 (Brendan's clean layouts, MKBHD's big product, a little Riley warmth, and the creator's own finals). `warm-glow` produced the AI-history finals.
- **When the secret backend is locked,** nothing changes: the workspace secret wrapper (or `cs keys`) reads the Keychain copy of the keys first. The Content Agent MCP `image_generate` tool is retired as a route (2026-12-17, a hook denies it); it ran other models on the creator's face outside the spend gate.
- **The folder improves over time:** each thumbnail the creator approves joins a `creator-own` set, so the channel's own look takes over from the borrowed ones. This follows Brendan Jowett's advice.
- **Sources:** Brendan Jowett, "How I Fully Automated YT Thumbnails With Claude Code" (youtu.be/o9byLiyuheQ); Riley Brown on X (pulls proven formats, swaps his face in with GPT Image 2 in Codex; he also has a human thumbnail designer).

## The single-change method (still useful for exact edits)
`python3 -m tools.thumbnails.generation.make_presenter_edit variant`: one approved ("yes") image of the creator, **one change**, references fed in by number, four versions, then the creator rates.

1. **Pick the base for its pose, not its scene.** Choose the approved image whose hands and expression already fit the idea:
   - holding something: `02147-navy-bottle`, `02183-cream-sweater-paper`
   - shocked: `02391-cheeks-*`, `02436-leather-shocked`
   - thinking: `02412-*`
   - pointing: `02433-*`
   Everything else can change; the pose barely can.
2. **Describe one change.** Say what replaces what, where, and how big ("replace the glass bottle in his hand with a small silver Mac mini held at the same height"). One change per call. A second change means a second call from the **same approved base**, never from the last result: chained edits drift away from his face.
3. **Feed real logos and props as references and name them by number.** For example "the lobster logo from Image 2, reproduced exactly". Use the logo kit tiles (`third-party-logos/<slug>/<slug>-tile.png`). The model then copies the real mark instead of inventing one.
4. **List what stays.** The `variant` command appends the keep list automatically: face, expression, hair, beard, clothing, camera, light.
5. **Ask for a real photograph with real skin texture.** Never use "cinematic", "hyper-realistic", "8K", "dramatic", "epic" or "stunning". They push the output toward the over-processed AI look.
6. **No text in the image** unless the change spells out exact words (file names on a page). Then pass `--allow-text` and read every letter afterwards.
7. **Four versions, then a contact sheet.** Reject any version where the man changed. On 2026-10-12, one Nano Banana Pro output was a different person. Only the creator's ledger rating makes an image usable.
8. **Headline typeset afterwards** with `tools/thumbnails/composition/make_thumbnail.py`, using the approved image as a baked plate (`subject: {source: <image>, baked: true}`).

## Models (2026-10-12)
| Model (fal) | Use | Notes |
|---|---|---|
| `openai/gpt-image-2.5/sunburst/edit` | **Default** | 2560×1440, quality high, about $0.086 per image with input; kept the likeness in every single-change round |
| `fal-ai/nano-banana-pro/edit` | Second opinion only | 4K, $0.30; one of two outputs replaced the creator with another man and wrong logos |
| `openai/gpt-image-2/edit` | Making new approved bases (`edit`) | Native output only about 1088×608; never ask it for 1280×720 and call it final |
| Nano Banana 2.1 | Not on fal yet | Released early October 2026; recheck fal before the next video |

## The house look
The creator wants **tasteful and professional, with GothamChess-level image quality**, not GothamChess colour.
- **Yes:**
  - a large, close face (head and shoulders filling about half the frame)
  - crisp detail and real skin
  - a warm neutral backdrop (greige or warm beige) with a soft vignette
  - soft window light
  - the logos as clean matte tiles with real shadows
- **No (rejected 2026-10-12):**
  - saturated blue or pink backgrounds
  - neon glow and coloured rim light
  - glowing arrows
  - flat white-wall light
  - beige-on-beige medium shots with a polite smile and nothing happening
- `--look tasteful` adds the house look when the change restages the background.
- **Colour pair (2026-11-05):** the house look still needs a second colour. The creator's first two live thumbnails were orange skin on black and grey, with nothing cool against them, and he said "our current thumbnails suck". Build every thumbnail on a field and a pop 120–180° apart (deep navy or teal against his warm skin and the hero object), not on black and grey. One deep field and one small strong pop is tasteful; two loud colours with neon (the rejected blue and pink) is not. Method: `colour-theory.md`.

## Concepts that earned a "this is better"
- **Printed page** with the real logos on it (ChatGPT → Claude Code → OpenClaw → Muse). Make the page big: it should fill about half the frame, so it reads on a phone.
- **Logo steps:** the same four icons climbing like stairs beside a close face. The creator liked the sizing and the climb.

## Concepts that failed, and why
| Concept | Why it failed |
|---|---|
| Generic cute robot at a desk; robot "march of progress" | Cheesy, not his channel; an abstract metaphor with no real object |
| Mac mini with the OpenClaw logo, "AI GOT A COMPUTER" | Factually off for this video: the agents' computers are in the cloud (Muse, Grok Bot, dots); the story is assistant to agent |
| Cut-outs of the creator pasted over plates | "Stop editing over it": looks fake; generate the whole image instead |
| Filing cabinet or drawer holding one folder (the memory video's live thumbnail, redone in blue and amber on 2026-11-11) | The creator, 2026-11-11: "the drawer thing is terrible, lets remove that all together". Never use a cabinet, drawer or folder-in-a-drawer again |
| Saturated "bold" version | Image quality was right, the art direction wasn't: too colourful |

Before generating, ask: is the object **true for this video**, and **does it raise a question** someone wants answered? "Here is a timeline" is clear but not compelling. Tension (the "Spot the difference" page with Muse's and OpenClaw's files) adds the click reason.

## Captions
- With `styled`, the model writes the caption and OCR checks it. The rules below apply to typeset captions.
- 0–4 words that add something the image and title don't already say. Options the creator saw: none; "FROM CHATBOT TO AGENT"; "4 YEARS LATER...".
- **Never use the "→" glyph in typeset captions.** It renders oddly in the headline font, and the creator called it "very weird". Write "TO".
- Tasteful colours: near-black `#1A1A1A` plus a deep red accent `#9E0B22` on neutral backdrops. A bright red failed the contrast check on greige.
- Keep the caption at least 84 px at 1280 wide, or it drops below 7 px at phone size.
- Every caption needs a claim with a script-line proof, and the claim text must match the caption exactly, glyphs included. Otherwise the honesty check fails.

## Making room without regenerating the creator
To shift him sideways for headline space, mirror the plain backdrop strip next to him (`magick ... -flop` on the edge strip, then `+append`), keeping 16:9. Never stretch the frame: it squashed him on 2026-10-12. This only works on plain backdrops.

## Operational notes
- **Run paid generations one at a time.** Parallel secret-wrapper calls can race, and one of them gets no `FAL_KEY`.
- **Keep reusable thumbnail scripts in the owning family under `tools/`.** The scratchpad was wiped mid-session on 2026-10-12, along with the one-off generation scripts.
- **Chrome renders:** Chrome 155 writes the screenshot and then crashes on teardown (exit 2), especially while other sessions render. `studio_lib.chrome_screenshot` judges success by the written file and uses a private profile per call.

## Better photos (next shoot)
The one shoot spec is in `likeness-pipeline.md` ("Shoot checklist"). Bring photos in with `tools/presenter/likeness/intake_shoot.py`.
