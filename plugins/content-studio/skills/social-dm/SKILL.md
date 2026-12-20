---
name: social-dm
description: Draft direct messages for the creator on Instagram, LinkedIn and X - the reply to someone who reached out or engaged first, the first message to someone he has been talking with in comments, a collab pitch to a specific creator, and the two follow-ups. Asks for the trigger first; no trigger, no message. Drafts only; the creator sends them by hand. Use when the creator says DM this person, what do I send them, help me reply to this DM, pitch a collab, or how do I follow up. Do not use for keyword comment-to-DM offers (set-up-dm-offer), public comment replies (social-reply), comments on other posts (social-comment), cold outreach sequences or bulk messages, or sending anything.
---

# Social DM

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

DMs are where conversations turn into work, and where most accounts burn the goodwill their content earned. The difference is who moved first.

Read first: `<brand>/VOICE.md` and `audience-profile.md`. That file has the consulting route for small businesses, still "Open for the creator" (#1): don't treat DMs as a sales funnel until he decides.

## The three DMs worth writing

1. **The reply to a raised hand.** They messaged, replied to a story, answered a poll, or asked in a comment. They moved first. This is most of the DMs worth sending.
2. **The warm first message.** Someone whose posts the creator has genuinely been commenting on (check `<ledgers>/engagement-log.md`). There is already a thread of conversation.
3. **The collab pitch.** A specific proposal to a specific creator, with the reason it's them.

Anything else is a cold DM. If the creator asks for one, say plainly it's the lowest-yield use of the hour and offer the alternative: two weeks of comments first (`social-comment`). Write it only if he still wants it.

## Before writing, ask once (batched)

1. **Who:** handle, what they do, and what they posted or said that started this.
2. **The trigger:** the actual reason to message today. A DM they sent, a story reply, a post. "They fit the audience" is not a trigger. No trigger, no message; say so.
3. **What the creator wants:** a conversation, a collab, a call, a referral.

## How to write each

- **Reply to a raised hand:** answer what they asked first, in full. One question at the end they can answer in a few words.
- **Warm first message:** 2 to 4 sentences. Reference the specific thing in their words. Give before asking (an answer, a template, a name). One small ask. No link and no calendar in message one. No voice note to someone who doesn't know the creator's voice.
- **Collab pitch:** four lines in order: what the creator has watched them do, the specific idea, what they get, what he needs from them. Concrete about who does what.
- **Keyword delivery** (someone commented a keyword for a resource): automated as a DM offer on Instagram, X and YouTube, set up by `set-up-dm-offer`, not drafted here. Elsewhere, by hand: send the thing first, no gate; one line on how to use it; an optional question.

## Follow-ups: two, then stop

- **+4 days:** add something new. Never "just bumping this"; with nothing new, there is no follow-up.
- **+10 days:** close the loop. Say he'll stop, and mean it.

## By platform

Evidence: `<banks>/research/creator-studies/2026-10-social-presence/` (sections per platform; tags PM official rules, CP creator counts, CREATOR the creator's numbers).

| Platform | Who can message whom | Notes |
|---|---|---|
| Instagram | Anyone can start a DM; non-followers land in Requests. A business can answer within 24 hours of someone's message. | Comment-to-DM (one private reply per comment, within 7 days, automated chats must say so) is allowed and is the most common tactic in the sample (8 of 18), and runs on the creator's own tool through `set-up-dm-offer` (built 2026-11-18), one offer per post with his OK. |
| LinkedIn | Basic members message only connections; InMail needs Premium. The creator has Premium and Open Profile, so anyone can message him. | Non-Premium connection notes: 3 a month, 200 characters. Outbound connection requests aren't a growth lever for the creator (his audience grows through Follow), and an unpublished limit can block invitations for a week. |
| X | Non-followers reach him only if he allows requests from everyone or verified users; a quality filter hides low-quality ones. | The creator's setting is a question for him: open it if X should be a door for consulting leads. |
| TikTok | Friends and accounts he follows message directly; everyone else sends a request (16+). | The creator follows 947 accounts, all of which can DM him directly. |
| YouTube | Messaging returned in the US (2026-06-10): invite-only, 18+, both sides opt in. | A chat between people who chose to connect, not an outreach channel. |

## Never

- Never send, schedule or automate a DM, and never message people who didn't interact (AGENTS.md rule 8; Instagram's terms). Approved DM offers are the one automation, and they belong to `set-up-dm-offer`.
- Never invent having watched something, a mutual, or a shared anything. Never mention his employer by name (VOICE.md).
- Never open with "Hey! Quick question" without a question. Never put the pitch in the same message as the compliment.

## Output

Each message copy-ready with its character count, plus the two follow-ups with the date each would go out. All of it goes through `social-humanize` first. The creator sends every one by hand.

Adapted from `ig-dm` in Jakeschincariol/instagram-agent-skill (MIT); see `studio-plugin/THIRD_PARTY_NOTICES.md`.
