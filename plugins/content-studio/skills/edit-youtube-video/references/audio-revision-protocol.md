# Audio revision protocol

Use this protocol when the creator asks to clean dialogue, reduce pauses, make speech sound faster, remove room sound, fix muffled voice, or tune an already-approved review cut.

## Preserve the approved picture

- Treat the currently approved review cut as the picture lock for an audio-only revision.
- Do not rebuild the edit from source, replace authentic screen evidence, alter zooms, or change captions unless the creator separately requests a picture change.
- Create a new review path. Preserve every prior review as a rollback.
- Copy the H.264 video stream instead of re-encoding it.
- Verify equality with the elementary video-stream SHA-256 and frame count, not only the container hash.

## Diagnose before processing

Choose the smallest treatment that matches the complaint:

| Complaint | First response |
|---|---|
| Long stops or dead air | Tighten only measured silence; do not accelerate spoken words |
| Room noise or light reverb | Test conservative local denoise or dereverb |
| Muffled after denoise | Reduce the treatment or restore gentle presence and air; do not add more denoise |
| Harsh or sibilant | Reduce presence or air before adding another de-esser |
| Too quiet or inconsistent | Normalize after tone and noise work |

Never use global time-stretch as the default way to make a speaker feel faster. Preserve pitch, articulation, and natural short pauses.

## Run a fair A/B

1. Select the same representative 20–30 second speech interval for every candidate.
2. Keep sample rate and timing identical.
3. Level-match the baseline and every treatment to the same integrated loudness and true-peak ceiling.
4. Label candidates by treatment, not by a claim such as “best.”
5. Ask the creator to judge intelligibility, naturalness, room reduction, and fatigue.
6. Apply the chosen treatment to the full lossless audio only after that listening decision.

When a local model is tested:

- prefer local inference when it can satisfy the gate;
- record package, model variant, version, license, and dependency audit;
- keep model mastering bypassed when the plugin will perform delivery normalization;
- preserve 48 kHz processing and require the exact input/output sample count;
- do not integrate a model with unresolved licensing or dependency-risk concerns merely because a one-off test worked;
- never upload voice or call a billed provider without explicit approval.

## Tune conservatively

Treat these as starting ranges, not fixed presets:

- low-mid cleanup: roughly `180–300 Hz`, usually no more than `-0.5` to `-2 dB`;
- presence recovery: roughly `2.5–4 kHz`, usually `+0.5` to `+2 dB`;
- air recovery: roughly `7–10 kHz`, usually `+0.5` to `+1.5 dB`.

If the denoised result is clearer but muffled, prefer one mild EQ revision over another enhancement-model pass. Re-level the output after EQ so the comparison is not biased by volume.

## Render without changing timing

Use the deterministic helper rather than hand-written shell interpolation:

```bash
python3 -m tools.editing.longform.render_audio_revision \
  <picture-locked-review.mp4> \
  <chosen-lossless-audio.wav> \
  <new-review.mp4> \
  --mastered-audio <new-mastered-audio.wav> \
  --report <edit/verification/audio-revision-render.json> \
  --delivery-channels 2
```

Add the gentle EQ flags only when listening feedback supports them:

```bash
  --low-mid-gain-db -1.3 \
  --presence-gain-db 1.8 \
  --air-gain-db 1.0
```

The helper refuses overwrites, performs two-pass loudness normalization, preserves the lossless sample count, copies the video stream, and fails if the video-stream hash or frame count changes. It does not use `-shortest`, which can trim picture to the processed-audio duration.

## Verify after delivery encoding

Measure the finished AAC review, not only the lossless master or the first-pass prediction:

```bash
python3 -m tools.editing.longform.verify_audio_revision \
  <picture-locked-review.mp4> \
  <new-review.mp4> \
  --baseline-audio <lossless-audio-before-treatment.wav> \
  --revised-audio <new-mastered-audio.wav> \
  --expected-transcript <approved-render-transcript.json> \
  --revised-transcript <new-render-transcript.json> \
  --report <edit/verification/audio-revision-verification.json>
```

Require:

- exact video-stream SHA-256 and frame-count equality;
- exact lossless sample-rate and sample-count equality;
- full decode;
- `-14 LUFS` within `2 LU` unless the delivery contract says otherwise;
- true peak at or below `-1 dBTP`;
- no silence at or above the project maximum, normally `0.85` seconds at `-35 dB`;
- expected-versus-rendered transcript continuity.

Denoising can lower the room floor enough for `silencedetect` to reveal pauses that already existed. Do not claim the model inserted gaps when the sample count and transcript timing are unchanged; report the new threshold behavior and keep the duration policy authoritative.

## Keep the human gate explicit

Mechanical verification creates a listening-review artifact. It does not approve voice tone.

- Record `human_listening_review: pending` until the creator listens.
- Mark review-ready only after transcript continuity passes and the creator explicitly approves naturalness.
- If the creator says “better but muffled,” retain the better version and make one separate, conservative clarity revision.
- Do not promote, upload, schedule, or publish from this protocol.
