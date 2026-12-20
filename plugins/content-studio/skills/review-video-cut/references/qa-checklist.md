# Rough-cut quality gate

## Blocking

- Missing or failed mechanical render verification
- Missing post-edit transcript comparison
- Audio-only revision lacks exact video-stream, frame-count, lossless sample-count, or full-decode verification
- Changed dialogue lacks the creator's explicit listening approval for clarity and naturalness
- Material claim differs from the locked or verified script
- Personal, employer, credential, or private-account information appears
- Missing media, corrupt frames, broken screen capture, or inaudible speech
- Captions materially change meaning or miss key technical language
- Generated imagery is presented as product evidence
- B-roll, music, or graphics lack usable rights or provenance
- A reference's distinctive assets or sequence were copied instead of abstracting its grammar
- B-roll source range, loop, crop, or speed differs from the validated edit plan
- Missing `tools.editing.longform.cut_qa` report for this version, or an unresolved block flag in it (edit-youtube-video/references/verification-protocol.md)
- Missing independent cut review (`edit/verification/cut-review-vNN.md` by the cut-reviewer subagent), or a block in it left open
- A note of the creator's from an earlier version not verified in this one (`python3 -m tools.editing.longform.notes_ledger status vNN`)
- Graphics placed before the creator's plain-cut watch was recorded; a master rendered before his final watch
- Skin warmer or more saturated than the camera recorded (`tools.editing.longform.grade_check` block)

## Important

- Opening does not substantiate the packaging promise quickly
- Beat lacks visual or narrative progression
- On-screen text is illegible at phone size
- Audio level, color, or framing changes distract from meaning
- Dialogue sounds muffled, metallic, harsh, over-denoised, or fatiguing
- Face picture-in-picture obscures active UI, evidence, or captions
- B-roll decorates a factual beat without supplying proof, mechanism, evidence, example, or context
- Diagram motion obscures reading order
- Caption timing, line breaks, or safe-area placement reduce comprehension
- Review flags in the cut-QA report without a fix or a note, or the listen reel not heard
- Look-only notes accepted without saying what was checked

## Polish

- Minor pacing trim
- Transition consistency
- Repeated visual motif without additional meaning
- Small caption punctuation or styling issue

A cut passes only when blocking issues are zero and important issues are either resolved or explicitly accepted by the creator.
