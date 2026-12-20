---
name: set-up-dm-offer
description: Set up, check, pause, end and report on a Comment to DM offer for a video across Instagram, X and YouTube ("comment GUIDE and I'll DM you the link"). Drafts keyword and platform wording in the creator's voice (Instagram opener, button, on-tap message and public replies; X DM and replies; YouTube public replies), writes dm-offer.md, pushes to the Comment-to-DM Worker with tools.posting.platforms.instagram.comment_dm, records approval, attaches live posts, proves each platform once, and reports sends, taps and contacts. Use for comment-to-DM, keyword DM, "comment X to get Y", "reply GUIDE on X", turning offers on/off/ending, or lead counts. Do not use for one-off DMs (social-dm), replies (social-reply), captions (social-derivatives), or publishing (publish-video).
---

# Set up a DM offer

Run tool commands from the checkout root. Terms (DM offer, leg, keyword, send, contact) are in `docs/glossary.md` "Comment to DM". The map is GitHub issue #57 on <private-repo>; decisions are in #33 (contacts) and #34 (lifecycle).

A **DM offer** is one video's promise: one link, its keywords, each platform's wording and the creator's approval. Each platform delivers it through a **leg**, one per post:

| Platform | Someone… | They get |
|---|---|---|
| Instagram (<creator-ig-handle>) | comments the keyword | a DM with an opener and a button; the tap sends the link. Optional public reply |
| X (<creator-x-handle>) | replies the keyword directly to the creator's post | one DM with the link, about a minute later. Optional public reply, no link |
| YouTube (<creator-yt-handle>) | comments the keyword (top-level) | a public reply that starts with their @handle and carries the link. YouTube has no DMs |
| LinkedIn (personal profile) | nothing: no official route reads personal-post comments or sends DMs (#62) | the link in the post, or a first comment the creator sends (`dm_offer linkedin`) |

The format, sync rules, evidence per platform and the migration record are in `docs/comment-to-dm.md`.

It runs on the creator's self-hosted Cloudflare Worker `ig-comment-dm` (repo `sidart10/comment-to-dm-cloudflare`, whose README documents the full behaviour and limits), driven by:

```bash
python3 -m tools.posting.platforms.instagram.comment_dm <command>
```

| Command | Does |
|---|---|
| `status` | accounts, recent sends and taps, and `x` and `youtube` sections (legs, queue, spend, quota, pin reminder) |
| `offers` | every offer with its status, approval state and legs |
| `offer diff <dm-offer.md>` | where the Worker differs from the file. Changes nothing |
| `offer push <dm-offer.md> [--approved "<the creator's words>"]` | make the Worker match the file. A new offer starts paused |
| `offer approve <id> --note "<the creator's words>"` | record the creator's OK on the offer's current content, in the approval ledger and on the Worker |
| `offer adopt <dm-offer.md>` | carry a Worker approval from before the ledger into it (exact match only, its note quoted) |
| `offer on\|pause\|end <id> [--note "why"]` | switch on, hold, or end for good |
| `offer attach <id> --platform instagram\|x\|youtube --post <post id>` | add a post as a leg |
| `media` / `comments <media id>` | Instagram posts with ids; newest comments on one |
| `test "<comment>" --media <id>` | Instagram dry run: which rule a comment fires. Sends nothing |
| `contacts` | counts per platform: contacts, stopped, emails |
| `contacts export <out.csv>` | consented emails for Substack; write it outside the repo |
| `contacts stop\|delete --platform <p> --id <platform user id>` | stop someone, or forget them everywhere |

`--dry-run` before any command prints every write to the Worker and sends none.

The agent-side check, run before anything reaches the Worker:

```bash
python3 -m tools.posting.shared.dm_offer check <dm-offer.md>     # the creator's DM rules, fingerprint, ledger state
python3 -m tools.posting.shared.dm_offer scan <dm-offer.md> --platform youtube|instagram --live --post <id>   # read-only preview
python3 -m tools.posting.shared.dm_offer linkedin <dm-offer.md> --out <draft.md>   # LinkedIn first comment
```

`scan` shows, per comment, send / skip / queue / stop with the reason and the drafted message, by the Worker's rules. X is fixture-only (`--comments`), since each mention read is billed and the Worker already polls.

`rules`, `add`, `update`, `pause`, `resume` and `delete` still manage plain Instagram rules with no offer. New offers never go through them: an offer's Instagram rule is made by `attach` and refuses edits outside the offer, and the Worker's admin page bypasses the approval, so offer rules are never edited there.

## Gates

- **The creator's explicit OK on the offer's exact content before `approve` or `on`**: the link, keywords and every platform's wording, shown as they'll appear. Record his words with `--note` or `--approved`: that writes an approval ledger entry (decision type `dm_offer`, the content's fingerprint) and the Worker's approval. `on` and `attach` refuse anything the ledger doesn't cover, and the Worker refuses a wording, link or keyword change on a live offer without `--approved`. No standing OK covers DM offers, and only the creator's own words in this conversation count, never a relayed yes.
- **Attaching a post needs no new OK** when the offer is already approved and the post is the video the offer names. Name the post by its caption or title when you report it. A different video is a different offer.
- Pausing needs no OK. Ending is final: ask first unless the creator said the offer is over.
- The link must exist and open before the offer goes on. Never a placeholder. The Worker also checks it daily and pauses the offer on a 404.
- No opt-out line ("Reply STOP…") in any DM on any platform: it reads as automated (the creator, 2026-11-19). The Worker still honours a "stop" reply quietly.
- No contact data (usernames, handles, ids, emails) in git, issues or chat beyond counts.
- The email step (`ask_email`) stays off unless the creator turns it on for that offer with its exact consent wording.

## Steps

### 1. The offer, with the creator

Get, in one batched question if they aren't already given: which video, what the person gets (the guide, repo, prompt pack) and its real link, the keyword, and which platforms. Check the script, caption or X post asks for the keyword in words ("comment GUIDE", "reply GUIDE and I'll DM it to you"). On X that sentence is the opt-in the developer rules rely on. If it's missing, tell the creator: script wording is theirs to change.

Keyword rules: words the creator picked, at least 3 letters, matched as a whole word in any capitals anywhere in the comment ("can I get the Guide pls" fires `guide`). One live offer per video. Run `offers` first to see what's already running.

### 2. Draft the wording

Read `<brand>/VOICE.md`. Draft, then run every piece through `social-humanize`. `{username}` fills in the person's name or handle on every platform.

**Instagram** (`wording.instagram`), always the button form:

- `opener` (≤640 characters): greets with `{username}`, says what's coming, no link. `Hey {username}! Tap below and I'll send you the guide.`
- `button` (≤20 characters): the action. `Send me the guide`.
- `dm`, the on-tap message: the link and one line on how to use it. Instagram shows a link's preview card **above** the text, so never write "👇" or "below" next to a link.
- `replies` (3 to 5 that rotate): short, varied, no link. `Check your DMs 📩`.

The tap opens Instagram's 24-hour window and records who wanted it.

**X** (`wording.x`), in X's own style, lowercase and short (the creator, 2026-11-18):

- `dm` (required): the link and one line. X gives this app no buttons, so the link goes straight in.
- `replies` (optional, rotate): public replies under their post. No links: X bills a post with a link at $0.20.
- `dms_closed_reply` (optional): one public reply, no link, for people whose DMs are closed.

**YouTube** (`wording.youtube`):

- `replies` (rotate, ≤1000 characters): start with `{username}` so YouTube notifies them. On long-form the reply carries the link.
- `short`: `true` when the video is a Short. Links in Shorts comments don't click, so the replies point to the link on the channel profile or a domain people can type (`<creator-site>/guide`). The creator's word decides this, not the video's length.

Show the creator every piece exactly as it'll appear, per platform, with the video.

### 3. Write the offer file

Write `<project>/publish/social/dm-offer.md` in the video's project folder. It is the master copy: one ```json block holding the offer, with prose around it for the record.

```json
{
  "slug": "VID-YYYY-MM-example",
  "label": "Example: guide",
  "link": "https://<creator-site>/guide",
  "keywords": ["guide"],
  "wording": {
    "instagram": {"opener": "...", "button": "Send me the guide", "dm": "... https://<creator-site>/guide", "replies": ["...", "..."]},
    "x": {"dm": "... https://<creator-site>/guide", "replies": ["..."]},
    "youtube": {"replies": ["{username} ... https://<creator-site>/guide"], "short": false}
  }
}
```

Leave out a platform the offer doesn't run on. `ends_at` (unix seconds) ends it on a date; `ask_email` and `email_prompt` stay out unless the creator asked. Below the block, record: the date, the creator's OK in his words, each leg's post (id and caption or title) as it attaches, and each proof result. Wording changes edit the block in place.

#### Open Source You Should Know

For a `trending-repos` offer (#71), set `template` to `trending-repos` and `repo` to the selected GitHub `owner/repo` from the episode brief. Set `link` to the exact `https://github.com/<owner>/<repo>` and use one alphanumeric keyword with at least three letters. Keep the email step off. In this draft template, `[repo]` is the name after the slash, `[keyword]` is the keyword as written, and `[link]` is the canonical URL. Keep `{username}` literal in the offer file.

| Field | Exact template |
|---|---|
| Instagram opener | `Hey {username}! I saw your [keyword] comment. Tap for the repo link.` |
| Instagram button | `Send me the repo` |
| Instagram DM | `Here's [repo] on GitHub: [link]` |
| Instagram replies | `Check your DMs`, then `Just sent it` |
| X DM | `here's [repo] on github: [link]` |
| YouTube Short reply | `{username} here's [repo] on GitHub: [link]` with `short: true` |

Run `python3 -m tools.posting.shared.dm_offer check <dm-offer.md> --existing-offers <offers.json>` with a current local inventory in the form `{"offers": [{"slug": "VID-…", "status": "active", "keywords": ["guide"], "ends_at": null}]}`. Use `active`, `paused` or `ended` for each offer and omit `ends_at` or give Unix seconds if set. The check refuses an exact keyword match after case and accent normalization on another active, unexpired offer. It reads the local file and sends nothing. The YouTube Shorts reply shows the URL as text.

Use this wording for the pilot review. A passing check establishes template fit and keyword availability in the supplied inventory. The creator's exact per-offer OK is still required. The standing OK is a separate decision at series graduation.

### 4. Push, approve, attach

First `dm_offer check <file>` must list no problems. For the series template, include `--existing-offers` as above.


```bash
python3 -m tools.posting.platforms.instagram.comment_dm offer push <project>/publish/social/dm-offer.md --approved "<the creator's words>"
python3 -m tools.posting.platforms.instagram.comment_dm offer diff <project>/publish/social/dm-offer.md
```

`diff` must say the offer matches. Then attach each post that is live:

- **Instagram:** run `media` and match the **caption start**. Trial reels top that list but are not on the creator's grid, so the newest id is often not the post the creator means. When in doubt, run `comments <id>` to see which post his test comment landed on. `attach` makes the rule; then `test "can I get the GUIDE" --media <id>` must fire it and `test "great video" --media <id>` must not.
- **X:** the post id from the post's URL (`x.com/<creator-x-handle>/status/<id>`).
- **YouTube:** the video id. Then remind the creator to post the offer comment as the channel and pin it in YouTube Studio: the API can't pin, and `status` lists videos that still need one.

Then `offer on <id>`, and read back `offers`: active, approved, every leg listed.

### 5. Prove it once per platform

Ask the creator to send the keyword from a test account: comment on Instagram from `<tester_handle>` and tap the button, reply on X, comment on YouTube. Then check `status`:

- Instagram: `dm_status: ok`, `reply_status: ok` when there's a public reply, and the tap's `reveal_status: ok`.
- X: the send `ok` within about two minutes. If the public reply was refused, `status` keeps the reason and public replies stop for that leg.
- YouTube: the reply posted within about two minutes. Also check the reply is visible on the video, not held for review.

If nothing arrives, check in this order: the comment is on the attached post, the keyword matches (`test` on Instagram), the offer and leg are active (`offers`), then `status`.

`<tester_handle>` is an Instagram Tester on the Meta app (`<meta_app_name>`), so this proves the wiring, not delivery to strangers. Until a non-role account's comment has gone through, say so when reporting.

Write the results into `dm-offer.md` and add a line to the manifest's publish notes.

### 6. Report, pause and end

Before any report or new offer, run `python3 -m tools.posting.shared.dm_health`: it names a dead login (YouTube, an Instagram reconnect), an X hold or an offer the Worker paused, and the session-start brief shows the same lines. When the creator asks how it's doing, report from `offers`, `status` and `contacts`: sends, failed sends and taps per platform, X spend this month, and YouTube units used today. Counts only. Pause when the link changes or a platform starts refusing sends. End when the creator says the offer is over: ending is final and drops anything still queued.

## Before saying a platform can't

Before concluding a platform can't do an offer, or that a design breaks its rules, check practice: how at least three established tools do it (Hypefury, Tweet Hunter, Metricool, ManyChat and their help docs), live creator examples, and the full policy text with its exceptions. Report practice next to the docs (the creator, 2026-11-18: X reply-keyword DMs were wrongly ruled out from one guideline row).

## Known limits (2026-11-19)

- LinkedIn has no keyword-DM route on a personal profile; the offer's `wording.linkedin.first_comment` is sent by hand on the creator's send it through `tools.posting.platforms.linkedin.comment`. TikTok is unchecked.
- One send per person per offer, on every platform. Someone who said stop gets nothing from any offer on that platform.
- Instagram only lets a private reply answer a comment for 7 days; older comments are skipped. X and YouTube drop comments that wait more than 7 days.
- A comment that matches two offers gets each offer's send, not one combined send (#34).
- X sends at most one DM a minute; nothing yet warns when X credit runs low.
- YouTube replies stop at 150 a day (quota) and wait for the midnight Pacific reset.
- Not yet known until the first live test: whether X allows the public reply on the creator's own post, and whether YouTube holds the creator's own link replies for review.
- The Worker tokens refresh daily by cron; if `status` shows `needs_reconnect: 1`, the creator reconnects the Instagram account on the Worker's admin page (URL stored in the creator's secret manager).
- YouTube's Worker login is its own: re-sign it only with `python3 -m tools.posting.platforms.youtube.comment_client login --for worker` at the Mac, which hands the new login straight to the Worker. A plain `login` signs in the Mac's tools and never goes to the Worker (the shared login died 2026-11-20, unnoticed for three days).
