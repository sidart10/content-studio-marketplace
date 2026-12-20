# Avatar video options

Which voice preset, look and engine to use, and what each engine actually does with the creator's twin. IDs live in `presenter-profile.yaml`; preset settings in `voice-presets.yaml`. This page names them, it doesn't copy them.

## Pick by situation

| Situation | Voice preset | Look | Engine | Notes |
|---|---|---|---|---|
| Default presenter insert, calm explainer | `calm-steady` | primary (landscape) | `avatar_iii` | The creator's pick 2026-10-12; calm voice matches the twin's calm body |
| General voiceover, no avatar on screen | `natural` | — | — | The all-rounder |
| Story beat, vlog aside | `relaxed-conversational` | primary | `avatar_iii` | Slower and looser |
| Pickup next to real A-roll | `closest-likeness` | — | — | Sounds most like real the creator; usually audio-only over B-roll |
| Short, Reel, TikTok | `natural-brisk` or `natural` (never the retired turbo `light-fast`; the creator 2026-11-11, professional voice only) | primary (landscape), cropped 9:16 | `avatar_iii` | See 9:16 face shots below; the creator rejected the portrait look |
| Hook or high-energy intro | `relaxed-conversational` or `natural` (multilingual_v2: lower stability, higher style) | primary | `avatar_v` + eyes-on-lens prompt | Energetic voice needs livelier motion, or it looks out of sync |
| Most natural delivery | `performance-sts` | any | `avatar_iii` | The creator reads roughly, speech-to-speech re-voices it |
| Most authentic | The creator's own recording | any | `avatar_iii` | `--audio-dir`; approved "much much better" |
| Free scratch draft | VoiceStudio (OmniVoice / CosyVoice 3) | — | — | Local only; doesn't sound like the creator |

## What the engines do (tested 2026-10-11/12)

- **Avatar III** replays the twin's training footage from its first frame and re-syncs only the mouth. Eyes stay on the lens for roughly the first 10 seconds, then the footage reaches stretches where the creator looks down. So: one render per line, joined with cuts. Its body language is calm, so a high-energy voice looks out of sync. Cheapest: about 1 credit per 10 s.
- **Avatar V** generates new motion from the audio. Without a prompt it read as "a bit too aggressive"; a calm prompt drifted his gaze to the right. A `motion_prompt` that says "eyes locked on the camera lens" plus the energy level works best. Costs more per second and renders slower (minutes, not seconds).
- **Avatar IV** shows the most head movement. Its `expressiveness` setting only applies to photo avatars.
- **Photo avatars** (any engine): rejected as "scary". Don't use.

## Voice presets in one line each

`calm-steady` (stability 0.8, measured) · `natural` (0.6 + light style) · `relaxed-conversational` (0.55, more style, 5% slower) · `closest-likeness` (max similarity) · `light-fast` (turbo v2.5) · `performance-sts` (speech-to-speech from the creator's read). For more energy, stay on `eleven_multilingual_v2` and lower stability / raise style; `expressive-v3` (eleven_v3) is retired because it doesn't sound like the creator, and `tools/presenter/voice/presenter_voice.py` refuses it. Samples of each are in `voice-presets.yaml` → `samples_dir`.

## Costs

- ElevenLabs: characters of text per line, from the Creator plan's monthly allowance (about 123k).
- HeyGen: Creator subscription premium credits (600 per month, reset on the 11th) by default; `--wallet` bills the prepaid API wallet instead. Avatar III is about 1 credit per 10 s of output.
- Always run `--dry-run` and tell the creator the estimate first.

## 9:16 face shots (the creator, 2026-10-12)

Use the primary landscape look and crop it: 608x1080 at the face for a full 9:16 frame, 1215x1080 scaled to 1080x960 for the top of a split. The creator does not like the portrait look (it is also only 406x720 and goes soft when upscaled). Find the face centre first: `python3 -m tools.editing.shared.reframe track <clip>` measures it per shot with Apple Vision (on 2026-10-21 one twin test clip measured x 941 of 1920; another sat at about 970), and `edit-vertical-short` applies it with `twin_crop: "auto"` / `--auto-frame`. The centred crop (x 960) is only the fallback.
