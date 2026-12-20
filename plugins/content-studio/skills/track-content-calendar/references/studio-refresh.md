# Studio refresh

Studio is the creator's one content page: <studio-url> (the creator, 2026-10-18: "one studio page,
one permanent link"). Tabs: Ideas (new ideas waiting for a Make, Later or No), Picked (the ranked slate of Make ideas, then Later and Passed), Calendar, In production, Published, Analytics. Its layout is fixed; refreshes change only its
database. Never create another artifact for these views, and republish the page itself only when the creator asks for a change
to how it looks.

- Page source: `assets/studio-page.html` (review page kit). Build with
  `python3 -m tools.review.review_page build studio-plugin/skills/track-content-calendar/assets/studio-page.html --out .state/review-pages/studio.html`
  and publish that file with `url` set to the link above. Capabilities: `db` and `assets`.
- Ideas tab collections (`ideas`, `topics`, `slate`, `decisions`, `lanes`, `meta/run`): written by the ideas run
  (`research-creator-content/references/ideas-run.md`).
- Calendar, In production and Published collections (`pieces`, `projects`, `meta/studio`): written by this refresh.
- `requests/ideas-run`: the creator's **Refresh ideas** button on the Ideas tab (beside "Last run", read from `meta/run`, and
  "Next scheduled"). The hourly `ideas-refresh` routine does the ideas run itself from it and the run deletes it
  (`research-creator-content/references/ideas-run.md` "Started from Studio").
- **Posts are detected, never asked about** (the creator, 2026-11-23: "why do u constantly have me asking have i posted this
  thats too lame"). `python3 -m tools.posting.detect_posts run` (in `daily_refresh.sh`, so every refresh) reads the
  platforms read-only and ties each live post to the planned piece it fills; a piece it can't decide carries `check` and
  goes to the agent's detect log, which the daily check resolves. Studio has no "did you post this?" card and no "I
  posted this" button. `posted` documents from before 2026-11-23 are still applied and cleared by the daily check.
- Studio and the board show each project's title and stage from one read of its manifest
  (`tools/pipeline/project_view.py`); the manifest wins. `tools/workspace/tests/test_status_agree.py` fails when Studio's
  projects, its Make tab and the board disagree. A video live on a platform while its manifest is still before
  publish is moved by `phase.py reconcile` (detect_posts runs it), never shown live by a view's own guess.
- After a releases row changes its video (an unmatched post gets `--vid`), its calendar item id changes too: retire
  the old item with `python3 -m tools.planning.calendar.content_calendar retire <old id> --reason ...` so the post doesn't show twice.

- **When it runs** (the creator, 2026-10-18: the page sat 3 hours behind the records): the 9:00 daily check, every hourly
  post-queue run, and the same turn as any post, queue, cancel, delete or archive done by hand. A local
  `python3 -m tools.planning.calendar.studio_data build` alone changes nothing on the page; only the batch steps below do.
- Deleted or broken releases retire their calendar items on `python3 -m tools.planning.calendar.content_calendar sync`; queued posts
  (`post-queue.jsonl`) show as scheduled; each project document carries `files` (script and captions as text,
  masters and covers as names) for the project drawer that opens from In production and Published cards.

## The Studio app (#39)

Studio is becoming its own app: <STUDIO_URL> (`sidart10/content-studio-cloudflare`). One command
sends everything the steps below send, media included, as one versioned batch (a newer batch replaces the older one, so
no versions file or delete list is needed):

    python3 -m tools.planning.calendar.studio_api sync

It runs at the end of `daily_refresh.sh`. The creator's taps in the app are applied and cleared by the routines that already
handle them on the artifact: the daily post check (`studio_api read posted` + `ack`, `studio_api apply-picks`), the
hourly post-queue (`studio_api apply-postqueue`), the hourly ideas-refresh (`studio_api refresh-claim`) and the ideas run
(`studio_api apply-picks`, `studio_api push-batch $RUNS/$DAY-batch-*.json --writer ideas-run --replace-written`,
`studio_api finish-request ideas-run`). A machine can clear only `decisions`, `lanes`, `posted`, `postqueue` and
`requests`, pinned to the version it read; it can never write or clear `approvals`. Until the creator retires the artifact,
keep doing the steps below too.

## Steps (workspace root)

`S=tools.planning.calendar.studio_data`, `PAGE` = the link above.

1. `python3 -m "$S" build`: reads the content calendar, releases, project manifests and stand-alone posts; makes small JPEG
   copies of finished covers, thumbnails, carousel slides and quote cards in `.state/studio/media/`.
2. `python3 -m "$S" pending-media`: the images not uploaded yet. Upload them with the Artifact tool (`url` = PAGE,
   `asset: true`, `file_paths`, at most 25 per call). Write `{"<path relative to the workspace>": "<url>"}` from the
   result to `.state/studio/upload-map.json` and run `python3 -m "$S" record-media --map .state/studio/upload-map.json`.
   Images are only finished, already-public covers and the creator's approved channel profile picture.
3. `ArtifactData list` the `pieces` and `projects` collections and `get` `meta/studio` and `meta/analytics`, each
   with `out_dir: .state/studio/live` (so the output stays small and the live documents are on disk), and write
   `.state/studio/versions.json` as `{"pieces": {id: version}, "projects": {...}, "meta": {"studio": n, "analytics": n}}`.
   Every existing document needs its version: a write without one is refused.
4. `python3 -m "$S" sync-batch --versions .state/studio/versions.json --live .state/studio/live --out-prefix .state/studio/batch`
   (documents the page already has unchanged are skipped, so a quiet refresh sends only what changed) and send each batch
   file with one `ArtifactData batch`, in order, and stop at the first failure: `meta/studio` (the page's "updated"
   time) is in the last batch, so the time only moves when everything before it landed. A version conflict means
   the creator's page changed under you: list again and redo. `doc_too_large` from sync-batch names a document over 900 KB;
   trim it in studio_data.py rather than sending it. A `coverage_failed` warning on stderr means the project drawers'
   "Where each piece is" table will be empty; report it.
