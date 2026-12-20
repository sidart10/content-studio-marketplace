# Portrait and ingredient providers

> Current production route (since 2026-10-12): `styled` style drafts, then `rebuild` on a ledger-approved photo with the face lock, on GPT Image 2.5 (`openai/gpt-image-2.5/sunburst/edit`, 2560×1440); single-change `variant`s of approved images for exact edits; new approved bases come from GPT Image 2 edits of real, retouched shoot photos. See `prompt-guide.md` and `likeness-pipeline.md`. Nano Banana Pro is a second opinion only (it once swapped the creator for another man); Nano Banana 2.1 was not yet on fal on 2026-10-12. The trained-identity sections below are historical research; their pilots failed the creator's likeness check.

Provider capability is not likeness proof. Prices and availability drift; verify the official model page at execution time.

## Legacy — literal-photo cutout (memory video finals only; the creator rejected composited thumbnails 2026-10-12)

- Keep the creator's facial pixels from an approved real photograph.
- Remove or replace the background, crop, color grade, and add deterministic shadow or rim-light treatment.
- Use generated models for the environment, metaphor, evidence plate, or non-person ingredients.
- This is the default whenever an existing pose can carry the thumbnail story.

## Approval-gated identity benchmark

Use only real Tier 1 and compatible Tier 2 references. Never include illustrated or previously generated portraits as identity evidence. Compare providers on the same fixed scenes, prompts, crops, and seeds where supported. Identity is a human veto.

### PhotoMaker V1 — cheap face-specific control

- Official Tencent identity adapter using multiple reference photographs without per-person training.
- Replicate's official `tencentarc/photomaker` wrapper accepts up to four references and is typically about $0.003 per run; it exposes the older V1 implementation.
- FAL also hosts `fal-ai/photomaker`, bills by compute time, and labels the endpoint commercial-use.
- Use as a cheap control, not as the assumed final model: V1 is 1024-square and older SDXL-era output.
- Official references: https://github.com/TencentARC/PhotoMaker and https://replicate.com/tencentarc/photomaker

### Nano Banana 2 / Pro — current no-training multi-reference benchmark

- Google's Gemini image models support multiple character references. Current Google documentation lists up to four character references for Gemini 3.1 Flash Image and up to five for Gemini 3 Pro Image.
- The existing FAL companion route may expose Nano Banana 2. Verify the exact endpoint, resolution, retention behavior, and live price before use.
- Multi-reference consistency is useful but is not a biometric identity guarantee.
- Official references: https://ai.google.dev/gemini-api/docs/image-generation and https://ai.google.dev/gemini-api/docs/pricing

### FLUX.2 Pro / Max — scene composition candidate

- Strong multi-reference generation and editing for a complete thumbnail scene.
- Treat as a general composition model, not a dedicated face-identity model.
- Official references: https://bfl.ai/pricing?category=flux.2 and https://replicate.com/black-forest-labs/flux-2-pro/readme

### GPT Image 2 — high-fidelity edit candidate

- The current API supports image editing and high-fidelity image inputs, including extra effort to match facial features.
- The OpenMontage `openai_image` adapter currently exposes generation only, so its presence does not make this edit route available there.
- Generating the creator from scratch with casual references failed. Editing ONE sharp real photo with GPT Image 2 (clothes and background only) passed 18/18 blind ratings. This is the default route.
- Official reference: https://developers.openai.com/api/docs/models/gpt-image-2

## Long-term trained options

### FAL Phota profile

- Purpose-built persistent personal profile; current public workflow asks for 30–50 photographs.
- Current FAL pricing lists $2.90 per profile training and separate per-image generation/editing charges.
- Requires a privacy and deletion/retention review before uploading a permanent likeness dataset.
- Official references: https://fal.ai/models/fal-ai/phota/create-profile and https://fal.ai/phota

### FLUX subject LoRA

- Consider only after collecting a varied, high-quality dataset and approving training-data handling.
- Captions, trigger words, wardrobe leakage, overfitting, model version, and commercial terms become part of the asset manifest.
- Official references: https://replicate.com/docs/get-started/fine-tune-with-flux and https://fal.ai/models/fal-ai/flux-lora-fast-training

## Face model in use
- **optional Wave 2 face-embedding check** (fal, Apache-2.0): the face check in optional Wave 2 face-embedding check (if installed). Commercial use is fine; it replaces InsightFace/ArcFace weights for this job.
- The face itself is protected by face lock (`tools/presenter/likeness/face_restore.py`), which needs no model.

## Do not adopt for monetized thumbnails without licensing resolution

- **InstantID:** official checkpoints and associated InsightFace models are research-only.
- **IP-Adapter FaceID:** official model card is research-only because of pretrained InsightFace models.
- **PuLID / PuLID-FLUX:** hosted versions may lag upstream, some male-face fidelity warnings remain, and InsightFace dependency terms require separate review.
- A provider page saying `commercial use` does not automatically clear every underlying pretrained face-recognition model.
- Official references: https://github.com/instantX-research/InstantID, https://huggingface.co/h94/IP-Adapter-FaceID, https://github.com/ToTheBeginning/PuLID, and https://github.com/deepinsight/insightface#license

## OpenMontage boundary

OpenMontage contributes provider selection, cost disclosure, provenance, generic image generation, face restoration, and face enhancement. It does not currently provide a dedicated still-image identity system for thumbnails. CodeFormer/GFPGAN can reconstruct or sharpen detail but cannot correct a generated person who is not the creator. Do not copy OpenMontage code for this capability.

## Cost, privacy, and consent gate

Before a first external run, state:

- provider and exact model/version;
- source photographs leaving the machine and their retention/deletion policy;
- output count, resolution, estimated per-output price, and maximum batch cost;
- training or persistent-profile behavior, if any;
- commercial-use basis and unresolved third-party model terms;
- fixed test scenes and the failure/stop rule;
- project destination for inputs, outputs, provenance, and rejected evidence.

Obtain the creator's explicit approval for that disclosed route. Never place credentials in a prompt, manifest, project file, plugin asset, command output, or git history.
