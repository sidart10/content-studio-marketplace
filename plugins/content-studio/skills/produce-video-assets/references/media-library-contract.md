# Shared media library contract

Use this contract whenever planning, producing, reusing, validating, or packaging B-roll, motion graphics, diagrams, transitions, textures, or audio intended for more than one video.

## Sources of truth

- Episode `content-manifest.yaml`: the episode's search receipt, asset classification, exact library version used, scene, narrative role, source range, transformations, and reuse reason.
- `4-Resources/media-library/records/<asset-id>--vNNN.json`: reusable identity, immutable master checksum, prompt or production recipe, provenance, rights, reuse policy, freshness, and the creator approval. The origin may be a `VID-*` episode project or the canonical `PROJ-*` channel-system project when the asset is a channel-level template.
- Generated `catalog.json` and `catalog.md`: search views built from records.
- Generated `usage-index.json`: `used_by` view built from active and archived `VID-*` manifests.

Never hand-maintain `used_by`, usage counts, generated catalogs, or a parallel Sheet approval field.

## Episode manifest block

Every newly scaffolded video includes:

```yaml
media_library:
  schema_version: 1
  library_root: <banks>/media-library
  search:
    status: not_started
    searched_at: null
    queries: []
    matched_asset_ids: []
    selection_notes: null
  promotion_review:
    status: not_started
    reviewed_at: null
    candidate_asset_ids: []
    promoted_asset_ids: []
    rejected_asset_ids: []
```

Search with `python3 -m tools.assets.manage_media_library search --query "..."` (keywords) or add `--semantic` to rank by meaning (EmbeddingGemma 2 through `tools.shared.semantic`; the output's `mode` says which ran). Planning must set `search.status: completed` and record at least one non-empty query. Zero matches are valid and remain explicit. *(optional Wave 2, if installed)*

Before packaging, set `promotion_review.status: completed`. Every `library-candidate` asset must appear in either `promoted_asset_ids` or `rejected_asset_ids`. Approval to reuse or promote remains the creator's decision.

## Episode asset fields

Every manifest asset must carry `reuse_classification`: `episode-only`, `library-candidate`, or `shared-library`.

A `shared-library` asset also requires:

```yaml
library_asset_id: ytlib-motion-context-window-bottle-leak
library_version: 1
reuse_reason: Reuses the approved context-capacity mechanism.
scene_id: SC-006
narrative_role: mechanism
script_beat: context-window-overflow
source_range:
  in_s: 0
  out_s: 11.4
transformations:
  crop: none
  speed: 1.0
```

The library ID and version resolve to an approved record. Do not infer a version from a filename or silently substitute a newer version.

## Library record

Use `assets/media-library-record.json.template` for visual media and `assets/audio-library-record.json.template` for sound. The immutable identity is `(asset_id, version)`. Register revisions as a new version; never overwrite a master already referenced by a video.

Required groups:

- identity: schema version, asset ID, version, status, title, description, and asset type;
- discovery: concepts, narrative roles, visual metaphors, style, formats, aspect ratios, renderer, and aliases;
- origin: source project, owning registry or episode asset ID, and scene when applicable;
- production: renderer/provider/model/version/seed, prompt or prompt reference, reference asset IDs, generation date, and disclosed cost;
- files: project-relative library master and optional preview, each with checksum and technical metadata;
- provenance and rights;
- reuse policy, including derivative and exact-reuse permission plus loop policy;
- freshness and review, including explicit creator approval for `approved` status.

Audio records use `asset_type` `sound-effect`, `sonic-identity`, `music`, `ambience`, `room-tone`, or `voice`. They also require:

- an `audio_profile` with family, category, narrative roles, character tags, timing anchor, tail behavior, dialogue safety, recommended gain, and a repeat-density limit;
- master duration, sample rate, bit depth, channel count, codec, integrated loudness, and true peak;
- an empty `aspect_ratios` list, because screen shape is not a sound discovery property.

Search audio by role and character (`title-land`, `chapter-land`, `paper`, `soft`) rather than filename alone. A cue that passes technical validation remains a candidate until the creator approves that exact version for channel reuse.

Never store API keys, bearer tokens, credentials, private provider payloads, or unapproved likeness references.

## Lifecycle gates

1. **Plan:** run library search and write the receipt before requesting new B-roll or motion production.
2. **Produce:** classify every real asset. Keep candidates in the source video project until review.
3. **Promote:** after the creator approves reuse, copy the immutable master into the library, create the versioned record, verify its checksum, and rebuild catalog views.
4. **Edit:** record the exact library ID/version and episode-specific source range, transformation, narrative role, and reuse reason.
5. **Package:** audit the manifest at the packaging gate. Block unresolved library versions and undisposed candidates.
6. **Archive:** do not rewrite the central usage view manually; rebuilding scans both active and archived video manifests.

## Deterministic commands

Resolve the installed `produce-video-assets` directory, then use `tools/assets/manage_media_library.py`:

```bash
python3 <skill-dir>/scripts/manage_media_library.py search \
  --workspace-root <workspace-root> --query "context window mechanism"

python3 <skill-dir>/scripts/manage_media_library.py register \
  --workspace-root <workspace-root> --record <approved-record.json> --master <master-file> \
  --preview <optional-preview>

python3 <skill-dir>/scripts/manage_media_library.py audit \
  --workspace-root <workspace-root> --manifest <VID-project/content-manifest.yaml> --gate production

python3 <skill-dir>/scripts/manage_media_library.py rebuild \
  --workspace-root <workspace-root>
```

`register` copies and refuses to overwrite. `audit` is read-only. `rebuild` rewrites only generated catalog and usage views.
