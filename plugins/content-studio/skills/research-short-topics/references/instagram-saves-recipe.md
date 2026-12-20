# Instagram saved reels: agent recipe

Read only. The scripts cannot drive a browser, so the agent runs this in the in-app browser (`mcp__Claude_Browser__*`), where the creator is logged into Instagram. Load the `built-in-browser` skill first.

## Rules

- Read only. Never like, follow, comment, save, unsave, message or change any setting.
- Only Instagram's own endpoint, from an instagram.com page, with the creator's existing session. Never copy cookies or tokens out of the browser, and never send the data anywhere else.
- About 1.2 s between pages. Stop at the first reel already in the TSV (saves come newest first), or after 10 pages.
- If the page shows a login wall, a challenge or a CAPTCHA, stop and tell the creator. Do not solve it.

## Steps

1. Known codes: `python3 -m tools.research.creators.merge_saved_reels --known-codes` (prints a JSON array).
2. Navigate the in-app browser to `https://www.instagram.com/` and confirm the creator is logged in (read the page, no clicks).
3. Run with `javascript_tool`, pasting the known-codes array into `KNOWN`:

```js
const KNOWN = new Set([/* paste known codes */]);
const rows = []; let maxId = null, pages = 0, hitKnown = false;
while (pages < 10 && !hitKnown) {
  const url = '/api/v1/feed/saved/posts/' + (maxId ? `?max_id=${encodeURIComponent(maxId)}` : '');
  const r = await fetch(url, {headers: {'X-IG-App-ID': '936619743392459'}, credentials: 'include'});
  if (!r.ok) { rows.push({error: r.status}); break; }
  const j = await r.json(); pages++;
  for (const it of (j.items || [])) {
    const m = it.media || {};
    if (KNOWN.has(m.code)) { hitKnown = true; break; }
    if (m.media_type !== 2) continue;            // video reels only; the collector needs audio
    rows.push({code: m.code, user: (m.user || {}).username, duration_s: m.video_duration ?? null,
               plays: m.play_count ?? m.ig_play_count ?? m.view_count ?? null, taken_at: m.taken_at});
  }
  if (!j.more_available || !j.next_max_id) break;
  maxId = j.next_max_id;
  await new Promise(res => setTimeout(res, 1200));
}
JSON.stringify({pages, hitKnown, rows});
```

4. Save `rows` to a scratch JSON file and merge: `python3 -m tools.research.creators.merge_saved_reels --rows <scratch>/pulled.json`. It appends new rows to `<banks>/research/youtube-channels/shorts/instagram-saves/saved-reels.tsv` (columns `code, user, duration_s, plays, taken_at`), dedupes by code, and never rewrites old rows.
5. Transcribe the new reels locally (free, whisper.cpp), from the content-agent root: `python3 -m tools.research.creators.collect_shorts_corpus --ig-list <banks>/research/youtube-channels/shorts/instagram-saves/saved-reels.tsv`. It skips reels that already have a transcript. Output lands in `instagram-saves/<username>/<code>.json` and `.txt`.
6. If a field name changed (empty `code` or `user`), report schema drift instead of guessing. `hitKnown: false` after 10 pages means more new saves than one pull covers; say so.

Saved reels are a taste signal, not a factual source. A topic found here still needs an official source before it becomes a claim.
