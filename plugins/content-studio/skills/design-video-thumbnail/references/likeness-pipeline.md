# Likeness pipeline for images of the creator

Evidence is in the likeness ledger (`evaluate-presenter-likeness`). Run its `summary` for current numbers before choosing a route; the results below are as of 2026-10-12.

**The default thumbnail route (the creator, 2026-10-18):** each thumbnail is generated whole with GPT Image 2.5 from approved photos of the creator, style references and real logos: `python3 -m tools.thumbnails.generation.make_presenter_edit styled`, then `rebuild` on an approved base photo (see `../SKILL.md` step 6 and `prompt-guide.md`). The face lock puts his face back from that approved photo on every rebuild and variant, and only a ledger "yes" makes a result usable. The routes below are for a single change to an approved image and for making new base photos of the creator.

## Single-change variant of an approved image (2026-10-12)
`python3 -m tools.thumbnails.generation.make_presenter_edit variant`; method, models and look in `prompt-guide.md`.
- Start from a ledger "yes" image whose pose fits; make ONE change (the object in his hand, the page, the backdrop); feed logos and props as numbered references; four versions on GPT Image 2.5 at 2560×1440.
- It held his likeness across five ideas (Mac mini, printed timeline, big page, spot-the-difference page, nesting dolls, logo steps), while long whole-scene prompts from flat white-wall photos ("scene", round 4) were rejected as terrible.
- Never chain: a second change starts again from the approved base.
- Nano Banana Pro replaced him with a different man in one of two outputs; use it only as a second opinion.
- The result is still unrated: the creator's ledger "yes" is required before it becomes a thumbnail plate (`baked: true`).

## Making approved bases: edit a real photo
Automated as `tools/thumbnails/generation/make_presenter_edit.py` (`edit` → the creator rates → `black` → the creator rates → `upscale`); the prompts there are the ones below.

1. **Source.** A sharp, real photo from a planned shoot, retouched locally (under-eyes, mustache, chest fabric).
   - Curated real photos: `<banks>/thumbnail-studio/refs/real/`. The raw shoot is linked there.
   - Phone snapshots, tired selfies and mid-word video frames give bad results whatever the model.
2. **Edit.** GPT Image 2 (`gpt-image-2` via the Content Agent MCP / fal), one real photo as the only reference.
   - The prompt keeps face, eyes, nose, skin tone, expression, beard and hair exactly, and changes only clothes and background.
   - Add the creator's standing fixes: lighten dark circles under the eyes with a strong cleanup, and add a little natural hair volume at the crown.
   - Results: 6/6 "yes" in the bakeoff against Nano Banana Pro (1/6) and Seedream 4.5 (3/6); 12/12 on the variety round; 7/8 on the strong under-eye round.
3. **Register and rate.** `python3 -m tools.presenter.likeness.likeness_review add`, then the creator rates. Only "yes" images continue.
4. **Legacy, for compositing only** (rebuilds the memory video's finals; not for new thumbnails, the creator 2026-10-12: "stop editing over it"):
   - Ask GPT Image 2 to change only the background to pure flat black.
   - Register that too.
   - Upscale 4x with `fal-ai/esrgan`, `RealESRGAN_x4plus`, `face=False`. GPT Image 2 outputs are about 1088×608, too small to enlarge.
   - Register it: `python3 -m tools.thumbnails.thumbnail_studio add-compositing <4x.png> --from <ledger path>` (refuses non-"yes" sources).
5. **Place (legacy).** Set `subject:` in the concept spec and run `tools/thumbnails/composition/make_thumbnail.py` (it calls `compose_on_plate.compose`):
   - `lighten` mode where the plate is dark behind him (no matte, natural hair).
   - `matte` mode where the plate is busy (any edge contamination is then dark).
   - The halo check fails a light fringe in the hair (calibrated: 11.8% for a matted light-background photo, 0–0.1% for black sources).

## The creator's standing preferences
- Look: tasteful and professional (warm neutral backdrop, soft window light), with crisp detail and a large, close face. Saturated colour, neon and pink rim light were rejected on 2026-10-12, even though the image quality was liked.
- Dark circles cleaned up. A light touch was not enough; the strong "match the cheek tone" cleanup was approved.
- Hair not flat on top.
- Eyes awake and open. Heavy, half-closed lids read as "sleepy" (B and C v1, 2026-10-12). For shocked or surprised poses, lift the lids so the irises are fully visible.
- No light halo or white strands around the hair. Never matte a light-background photo onto a dark scene.
- No glow outlines around him by default. Make him large in frame.
- No tan textured knit shirt (from the 2026-10-10 A-roll).
- Leave the beard as it is: a beard fill under the lower lip was rejected as "too thick".
- No heavy "beauty polish" pass. It lowered likeness from yes to close.
- Shoot at 50–85 mm and step back. A 28 mm close-up made him say "I am not this fat".

## Retired routes (do not rerun without the creator asking)
| Route | Result |
|---|---|
| Multi-reference generation from casual crops (NB Pro, GPT Image 2, Seedream, FLUX.2 Pro) | Rejected 2026-10-10 |
| Phota profile trained on low-res previews | Rejected: "super ugly" |
| Nano Banana Pro generating from 4 of the creator's own picks | 0/14 |
| LoRA, FLUX.2 dev, 25 retouched photos, fal defaults | 0/6 |
| LoRA, FLUX.1 dev, same set | 1/6 |
| HeyGen photo avatars | "Scary" |

A LoRA retrain with tuned settings and varied outfits is the only untested identity route. Propose it only if the creator needs poses he never shot.

## Shoot checklist (one spec, 2026-10-13)
Face lock keeps the face only when the design's expression matches the base photo's, so the photo library decides which thumbnails are possible.
- **Setup:** plain dark grey or black background (it relights cleanly into any style), one soft key light plus a fill, camera at eye level, 50–85 mm (or a phone at 2–3×), Face/Eye AF on, full resolution. Check one frame at 100% before carrying on: in October autofocus missed the face for half the shoot.
- **Outfits (3):** a plain tee, the denim jacket, a dark hoodie.
- **Expressions, 2–3 frames each, each tight (head and shoulders) and waist-up, facing slightly left and slightly right:** shocked with mouth open, hands on cheeks, hands on head, sceptical (one eyebrow up), smirk, thinking (hand on chin), pointing at the lens, pointing to the side (both ways), "no way" hands up, laughing, deadpan, arms crossed, looking at a laptop, holding an object at chest height with both hands, holding an object up in one hand.
- **Plus 10 neutral headshots:** straight on, three-quarter left, three-quarter right. They become the face check's reference set.
- **Intake:** drop the photos into `<shoot-dir>/originals/`, run `tools/presenter/likeness/intake_shoot.py <folder> --register --backup`, fill in expression and outfit in `likeness/bases.yaml`, the creator rates the selects, then rerun optional Wave 2 face calibration (if installed).
- The visual pose guide (`thumbnail-studio/shoot-guide/`) still helps with poses; this list replaces its 24-pose, 4-outfit plan.
