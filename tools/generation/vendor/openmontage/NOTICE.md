# Code copied from OpenMontage

Everything in this folder was copied from OpenMontage (https://github.com/OpenMontageInc/OpenMontage) at commit
`e919f29169d0e62fb32cce6bf5da5cb031dff8ec` on 2026-12-17. OpenMontage is licensed under the GNU Affero General
Public License, version 3. The full text is in `LICENSE` beside this file, and these files stay under it.

Sid decided on 2026-12-17 (ADR 0002) to copy the adapters and keep this repository private. If the repository,
or a service built on it, is ever shared with anyone else, this folder must be shared under the AGPL-3.0 too, or
be replaced first with adapters written from the vendors' own documentation.

## What was copied

- `base_tool.py`, `provider_jobs.py`, `provider_pricing.py`, `fal_media.py`, `schema_media.py`,
  `google_credentials.py` (from `tools/`)
- `provider_contracts/fal_models.json` (from `tools/provider_contracts/`)
- `video/`: `_shared.py`, `seedance_video.py`, `kling_video.py`, `kling_o3_fal_video.py`, `veo_video.py`,
  `minimax_fal_video.py`, `gemini_omni_fal.py`, `wan_fal_video.py`, `happywan_fal_video.py`, `vidu_video.py`,
  `flux3_video.py`, `h3_max_video.py` (from `tools/video/`)

- `graphics/`: `bria_fal_image.py`, `flux3_fal_image.py`, `gemini_fal_image.py`, `ideogram_fal_image.py`,
  `kling_o3_fal_image.py`, `openai_fal_image.py` (from `tools/graphics/`, same commit, copied 2026-12-17 for phase 2)

## What we changed (2026-12-17)

1. Imports: `from tools.<module>` became `from tools.generation.vendor.openmontage.<module>`, and
   `from tools.video._shared` became `from tools.generation.vendor.openmontage.video._shared`, because `tools`
   is this repository's own package.
2. `base_tool.py`: the import-time `_load_dotenv()` call was removed. Keys come from the process environment
   only (`tools/workspace/with-secrets.sh`); this repository's `.env` is never read.
3. `graphics/gemini_fal_image.py`: one route added, `gemini-nano-banana-2` (`fal-ai/nano-banana-2` and its
   edit endpoint), with both endpoints' input schemas added to `provider_contracts/fal_models.json` from fal's
   public OpenAPI on 2026-12-17. OpenMontage does not carry this model; the sketchnote kit needs it.

Nothing else was edited. To add another OpenMontage adapter, copy its file here, apply change 1, add it to the
list above, and name its models in `tools/generation/models.json`. Local-model adapters are not copied
(cloud only, ADR 0002).

## How this code is used

Only through `tools/generation` (the registry and the `generate` command), which adds what OpenMontage leaves
to the agent: the spend gate, prices on file, the live test and the no-silent-swap rule. Do not call these
adapters directly, and do not run OpenMontage itself as a production route.
