---
type: reference
description: The one note format every review surface uses (script docs, the local cut player, the content calendar), so the creator's comments are recorded, answered and closed the same way wherever he leaves them.
---

# Review note contract

The creator reviews work in three places:
- a Claude Doc of the script (`review-video-script`);
- the local cut player (`tools/review/cuts/cut_player.py`) and, for editorial Shorts, the video editor page
  (`tools/review/cuts/beat_review.py`);
- the content calendar doc (`track-content-calendar`).

Wherever he comments, the comment becomes a **note** in a ledger file. Docs and the player are views. The files they
show (`script.md`, the edit plan and render, the manifest, social drafts) stay the source of truth, and nothing in a doc
changes a file until a script here writes it.

## A note
| Field | Rule |
|---|---|
| `id` | `N001`… per ledger, never reused. |
| `surface` | `script`, `cut` or `social`. |
| `anchor` | Where the note points. The shape depends on the surface (below). |
| `creator_said` (or legacy `sid_said`) | The creator's exact words, never paraphrased. |
| `kind` | Script: `wording`, `cut`, `add`, `fact`, `question`, `other`. Cut: `speech`, `picture`, `graphics`, `audio`, `grade`, `other`. Social: `copy`, `visual`, `timing`, `platform`, `question`, `other`. |
| `status` | `open`, then `proposed` (Claude replied with a before → after), then `accepted` or `declined` (the creator's call, in his words), then `done` (the file changed and was checked). Cut notes keep the existing `fixed`, `verified`, `needs-look` and `wontfix` from `tools.editing.longform.notes_ledger`. |
| `history` | Append-only events: `{at, event, by: creator|agent, ...}`. `accepted` and `declined` events carry `creator_said` (or legacy `sid_said`). |
| `thread` | The Claude Doc comment thread id when the note came from a doc. Claude replies there. |

A note is closed only by evidence: the changed file's new hash, a validator result, or `python3 -m tools.editing.longform.notes_ledger verify`. Saying
"fixed" is never enough. Claude never accepts a note on the creator's behalf.

## Anchors
- **Script:** `{beat, quote, script_sha256}`.
  - `beat` is the heading id. Shorts use their `B1`… ids.
  - Long-form headings get computed section ids: `S0` is the first section (usually the cold open), `S1`… are the
    numbered sections in file order, and `close` is a heading named "Close". `script.md` is never edited to add ids.
  - `quote` is the highlighted words, exactly as in the script.
- **Cut:** `{version: vNN, t, t_end}` in seconds of that version's timeline. `tools.editing.longform.notes_ledger` maps a note to later
  versions through source time. A note on an editorial Short from the video editor page also carries `beat` (the
  scene id in `scenes.json`, which stays the same across rounds) and, for a sound note, `cue` (`"<sound>@<time>"`
  from `mix-short.json`), so the fix re-renders only that beat.
- **Social:** `{post_id, platform, date}`. `post_id` is the manifest's `packaging.social` id, or a calendar slot id
  (`slot-YYYYMMDD-platform-n`).

## Ledgers
| Surface | Ledger | Tool |
|---|---|---|
| script | `<project>/reviews/script-notes.json` | `tools/review/scripts/script_notes.py` |
| cut | `<project>/edit/notes-ledger.json` | `tools/editing/longform/notes_ledger.py` (the player calls it) |
| social | `<banks>/content-calendar/history.jsonl` (`note` events) | `tools.planning.calendar.content_calendar` |

## Shared words
- **Platforms:** `youtube`, `youtube-shorts`, `x`, `linkedin`, `instagram`, `tiktok`, `threads`.
- **Versions:** `vNN` (with an optional letter, `v26b`) for cuts; `vN` for script locks.
- **Linked docs:** a project's linked docs live in `<project>/reviews/review-docs.json` as
  `{script|cut: {doc_id, url, synced_sha256, synced_at}}`. The manifest is not edited for this.
- **Calendar doc:** its id lives in the calendar bank's `catalog.json`.
- **Times in docs:** `M:SS.ss` for cut times, `YYYY-MM-DD` for dates, America/Los_Angeles for clock times.

## How Claude works a note
1. Record it (`add`), with the thread id when it came from a doc.
2. A question gets an answer in its thread. A change gets a reply in its thread with before → after, and the note is
   marked `proposed`. Locked words are never changed at this step.
3. The creator answers. Record `accept` or `decline` with his words.
4. Change the file, run that surface's check, and record `done` with the evidence. Then update the doc and reply in the
   thread with what changed.
