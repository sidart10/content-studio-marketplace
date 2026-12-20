# Example project: "Zero Dollars in Subscriptions"

This folder is one complete Content Studio project for a 45-second vertical Short, from angle research to the publish gate. Every file here is what a skill wrote at that stage, so you can see the craft each step produces before you run it on your own idea.

**The Short:** a creator shows that four free, local tools made every frame of the video she's posting: Markdown for words, HTML and Canvas for motion, FFmpeg for the cut, and the `cs` CLI to run the steps.

> **Maya Lin** and **Nova Studio** are fictional. `novastudio.dev` is a placeholder link. No real person, account, audio, scene folder, or MP4 master ships in this directory — only the text artifacts that lead to it. Accordingly, the `seen_running` claim rows in `research/angle.md` and referenced paths like `visuals/scenes/stack-bars` are **illustrative demo fixtures** showing what a real project records.

## Lifecycle at a glance

| Phase | File | Skill that writes it | `cs` commands used | Gate |
|---|---|---|---|---|
| setup | `content-manifest.yaml` | `new-video-project` | `cs doctor`, `cs project new local-ai-stack --format youtube-short --style editorial` | none |
| research | [`research/angle.md`](research/angle.md) | `research-video-angle` | `cs recall "local stack"` (check for past projects first) | `approvals.topic_and_angle` |
| script | [`scripts/script.md`](scripts/script.md) | `write-short-script`, then `review-video-script` | `cs review page build` / `cs review page --self-test` | `approvals.script` |
| visuals | [`visuals/shot-plan.md`](visuals/shot-plan.md) | `plan-short-visuals`, `make-motion-graphics` | `cs motion render`, `cs review page build` | `approvals.visual_direction` |
| cut | `edit/` (not shipped) | `edit-vertical-short`, `review-video-cut` | `cs media caption`, `cs media mix-audio`, `cs media render-short`, `cs media contact-sheet`, `cs review page build` | `approvals.rough_cut` |
| package | [`publish/social/youtube-metadata.md`](publish/social/youtube-metadata.md) | `package-video` | none | `approvals.packaging` |
| package | [`publish/social/linkedin.md`](publish/social/linkedin.md), [`publish/social/x-thread.md`](publish/social/x-thread.md) | `social-derivatives` | `cs run tools.writing.clean_text`, `cs run tools.writing.check_text` | packaging |
| publish | [`publish/pre-publish-checklist.md`](publish/pre-publish-checklist.md) | `publish-video` | `cs media probe --lufs`, `cs publish check`, then `cs publish youtube --confirm-publish` | `approvals.publish` (null here) |

## Walkthrough

### 1. Set up and seed the project

```sh
cs doctor
cs project new local-ai-stack --format youtube-short --style editorial
```

`cs doctor` is a read-only check of Python, FFmpeg and your workspace. `cs project new` creates the project folder and a `content-manifest.yaml` with every approval set to `null`. The manifest here shows that same file after five phases: each phase adds an entry to `phase_history` and fills one approval.

`cs project new` puts `script.md` at the project root. This example keeps it in `scripts/` to make browsing easier.

### 2. Research: pick the angle before writing a word

[`research/angle.md`](research/angle.md) is the creator's take kept word for word, three different angles scored on the 8-dimension rubric, and the claim ledger.

What to look at:
- **The gate works.** Option 3 ("your editor owns your videos") scores well on tension but gets 2/5 on proof, so it's rejected no matter what its total is. Anything under 3 on Proof, or failing Truthfulness, is out.
- **Every claim has a tier.** `seen_running` (shown here as an illustrative demo fixture for claims a real project reproduces locally), `stated_by_docs` (FFmpeg, MDN, CommonMark, YouTube Help) and `said_by_others` (the -14 LUFS reference, which YouTube doesn't document). The script only says what its tier allows.

### 3. Script: result first, one idea, 116 words

[`scripts/script.md`](scripts/script.md) holds six beats, `B01` to `B06`, each with a target duration, a visual intent tag, on-screen text of six words or fewer, and the claim IDs it relies on.

What to look at:
- The result ("Zero dollars in subscriptions") is the first four words, so it's said by about 1.5 s.
- The caveat gets its own beat (B05) and is said once: setup took an afternoon, and hosted tools still win for live team review.
- Three alternate hooks (ownership, speed, honest cost) can be split-tested against the same body.

### 4. Visuals: a picture for every line

[`visuals/shot-plan.md`](visuals/shot-plan.md) maps each beat to a 9:16 layout, a picture sentence that works with the sound off, shots no longer than 4.0 s, sound effect cues with peak levels, and the tool that makes each asset (HyperFrames, FFmpeg, screen capture).

```sh
# Example motion render + local review page check/build (scene folder not shipped in this demo):
cs motion render visuals/scenes/stack-bars -o assets/motion/stack-bars.mp4 --fps 30 --contact-sheet visuals/sheets/stack-bars.png
cs review page --self-test
cs review page build visuals/review-board.html --out visuals/review-board.built.html
```

### 5. Cut

The edit folder isn't included, but these are the commands that build the master the checklist verifies:

```sh
cs media caption edit/narration.txt -o edit/captions.srt --duration 45 --max-words 4
cs media mix-audio edit/voice.wav -o edit/mix.wav --target-lufs -14
cs media render-short edit/picture.mp4 --audio edit/mix.wav --srt edit/captions.srt -o exports/master/local-ai-stack.mp4
cs media contact-sheet exports/master/local-ai-stack.mp4 -o edit/verification/master-sheet.png
```

### 6. Package: one idea, three surfaces

- [`youtube-metadata.md`](publish/social/youtube-metadata.md): three title and cover pairs (titles 60 characters or fewer, cover text 4 words or fewer), description with sources, chapters for the pinned comment, hashtags.
- [`linkedin.md`](publish/social/linkedin.md): a standalone post with an opener under 140 characters, the link moved to the first comment, and three opener alternates.
- [`x-thread.md`](publish/social/x-thread.md): four posts. Post 1 makes sense alone; posts 2 and 3 carry the proof; post 4 gives the honest cost and the question.

Extract the plain post body (excluding YAML frontmatter, headings, and alternate tables) before piping into the copy lint tools:

```sh
sed -n '/^## Post$/,/^## First comment$/p' publish/social/linkedin.md | sed '1d;$d' \
  | cs run tools.writing.clean_text - --json
sed -n '/^## Post$/,/^## First comment$/p' publish/social/linkedin.md | sed '1d;$d' \
  | cs run tools.writing.check_text -
```

### 7. Publish gate

[`publish/pre-publish-checklist.md`](publish/pre-publish-checklist.md) covers the master spec (1080x1920, 30 fps, H.264/AAC), loudness on the final MP4 (-14 LUFS integrated, -1 dBTP true-peak ceiling), caption placement, copy lint, and then stops for the creator.

`approvals.publish` stays `null` in the manifest. That's the default safety gate: `cs publish` is a dry run without `--confirm-publish`, and the agent never passes that flag until the creator says go for that exact master.

## Folder map

```
demo-short-local-ai-stack/
├── README.md
├── content-manifest.yaml
├── research/
│   └── angle.md
├── scripts/
│   └── script.md
├── visuals/
│   └── shot-plan.md
└── publish/
    ├── pre-publish-checklist.md
    └── social/
        ├── linkedin.md
        ├── x-thread.md
        └── youtube-metadata.md
```

## Reuse it

Copy this folder's layout, not its words. Run `cs project new <your-slug>`, then open each file here beside your own at the same phase.
