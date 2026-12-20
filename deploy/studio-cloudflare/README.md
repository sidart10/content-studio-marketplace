# Content Studio — Cloudflare Workers Self-Hosting Template

Deploy your own private **Content Studio** companion web app on Cloudflare Workers, D1, R2, and Cloudflare Access.

Studio gives you a mobile-first dashboard for your content inbox, approvals, calendar, cut review, performance checkpoints, and private media store—protected end-to-end by Cloudflare Access so it always fails closed.

## Prerequisites

- A Cloudflare account with **Workers**, **D1**, **R2**, and **Zero Trust (Cloudflare Access)** enabled
- Node.js 22+ and `npm`
- Wrangler CLI authenticated to your Cloudflare account:
  ```sh
  npx wrangler login
  ```
- Content Studio CLI (`cs`) installed in your local creator workspace

## 1. Copy the Wrangler Configuration

Start from the template config in this directory:

```sh
cp wrangler.example.jsonc wrangler.jsonc
```

Keep your populated `wrangler.jsonc` private (never commit real IDs or secrets to a public repository).

## 2. Create the D1 Database and Apply Migrations

Create the D1 database that stores Studio documents, approvals, and push state:

```sh
npx wrangler d1 create content-studio
```

Copy the returned `database_id` into `wrangler.jsonc` under `d1_databases[0].database_id` (replacing `YOUR_D1_DATABASE_ID`).

Apply the database migrations to your remote D1 instance:

```sh
npx wrangler d1 migrations apply content-studio --remote
```

## 3. Create the Private R2 Media Bucket

Create the R2 bucket bound to `MEDIA`:

```sh
npx wrangler r2 bucket create content-studio-media
```

Keep this bucket **strictly private** (do not enable public bucket access or an `r2.dev` subdomain). All Studio media streams through the Worker after Access identity verification.

## 4. Configure Cloudflare Access and a Service Token

Studio verifies the `Cf-Access-Jwt-Assertion` header on every request and fails closed if `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD`, or `OWNER_EMAIL` is missing.

1. In **Cloudflare Zero Trust -> Access -> Service Auth -> Service Tokens**, create a new service token (for example `content-studio-cli`). Save its **Client ID** and **Client Secret** in your password manager—Cloudflare displays the secret only once.
2. In **Cloudflare Zero Trust -> Access -> Applications -> Add an application -> Self-hosted**, protect your Worker hostname (for example `content-studio.your-subdomain.workers.dev` or a custom domain):
   - **Policy 1 (Owner):** Action `Allow`, Include Emails -> your owner sign-in email address.
   - **Policy 2 (CLI / Automation):** Action `Service Auth`, Include Service Token -> the token created in step 1.
3. Update `vars` in `wrangler.jsonc`:
   - `ACCESS_TEAM_DOMAIN`: your team domain (for example `your-team.cloudflareaccess.com`)
   - `ACCESS_AUD`: the Application Audience (`AUD`) tag shown on the Access application overview page
   - `OWNER_EMAIL`: the exact owner sign-in email address used in Policy 1
   - `SHARE_ORIGIN`: optional URL of the companion share-link Worker if you deploy `wrangler.share.jsonc` for short-lived Instagram Reels fetches (otherwise leave the placeholder or point it to your deployed share Worker)
   - `MEDIA_MAC_CLIENT_IDS` (optional): comma-separated Access service token client IDs allowed to write to `projects/`, `libraries/`, and `jobs/` when separating desktop and cloud tokens

## 5. Generate Web Push (VAPID) Secrets

Studio uses a 5-minute cron trigger (`*/5 * * * *`) to deliver held Web Push notifications and clean up expired share links.

Generate and upload your VAPID key pair as Worker secrets (values are never printed):

```sh
node scripts/vapid.mjs
```

Or set them manually via Wrangler secrets:

```sh
npx wrangler secret put VAPID_PUBLIC_KEY
npx wrangler secret put VAPID_PRIVATE_KEY
# Optional: VAPID_SUBJECT defaults to your Studio Worker URL
npx wrangler secret put VAPID_SUBJECT
```

## 6. Install Dependencies and Deploy

Verify that Cloudflare Access is active on your target hostname before deploying, then build and deploy:

```sh
npm install --legacy-peer-deps
npm run typecheck
npm test
npm run deploy
```

If you also use short-lived share links for Instagram Reels posting, deploy the companion share Worker (which serves only unguessable, expiring `/v/<token>.<ext>` objects from the same `MEDIA` R2 bucket):

```sh
npm run deploy:share
```

## 7. Connect Your Local Content Studio CLI

Run the interactive key setup **in your own terminal** (never paste secrets into agent chat):

```sh
cs keys set studio
```

Enter:
- `STUDIO_URL`: the base `https://...` URL of your deployed Studio Worker
- `STUDIO_ACCESS_CLIENT_ID`: your Cloudflare Access service token Client ID
- `STUDIO_ACCESS_CLIENT_SECRET`: your Cloudflare Access service token Client Secret

By default, `cs keys set` stores values in a git-ignored workspace `.env` file (`chmod 600`). You can alternatively pass `--backend keychain` (macOS Keychain / OS Credential Manager) or `--backend 1password`.

Verify readiness (read-only; secret values are never printed):

```sh
cs keys check studio
cs doctor
```

## Security Model

- **Fail-closed authentication:** Every HTML asset, API route, and private media request runs through the Worker first (`run_worker_first: true`) and requires a valid Cloudflare Access JWT.
- **Role separation:** Only the signed-in owner can open the app UI or record approvals (`POST /api/approvals`). Service tokens can sync workspace documents and upload media, and always receive `403` on approval routes.
- **Private storage:** D1 and R2 stay private behind the Worker; no Cloudflare API keys are stored in agent sessions.

## License

GNU Affero General Public License v3.0 (`AGPL-3.0-only`) — see [LICENSE.md](LICENSE.md).
