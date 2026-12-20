# Comment-to-DM — Cloudflare Workers + D1 Deploy Template

Self-hosted keyword Comment-to-DM automation running as a single **Cloudflare Worker** and **Cloudflare D1** database on your own account. No third-party automation SaaS holds tokens to your social accounts.

Built on the MIT-licensed [CharanMN7/ig-comment-dm](https://github.com/CharanMN7/ig-comment-dm) architecture and extended for multi-platform **DM offers** across **Instagram**, **X**, and **YouTube**, controlled by Content Studio through an authenticated `/api/agent/*` API.

## How Offers Work Across Platforms

An **offer** is one video's promise: one verified destination link, one or more whole-word keywords, per-platform wording, and your explicit approval stored as a content fingerprint.

| Platform | Trigger | Delivery | Notes & Limits |
|---|---|---|---|
| **Instagram** | Comment contains keyword | Button-first DM opener -> postback tap reveals the link (+ optional rotating public reply) | Official Instagram API with Instagram Login; webhook fields `comments` and `messaging_postbacks`; 7-day private reply window; ~750 private replies/hr (queued at <=12/min); nightly 60-day token refresh. |
| **X (optional)** | Direct reply to your post contains keyword | One DM with the link (~1 min later) + optional link-free public reply or `dms_closed_reply` | Disabled until all 4 `X_*` secrets are set. Uses OAuth 1.0a Web Crypto signing, mentions timeline polling (X API v2 Owned Read), pay-per-use X API billing, max 1 DM/min & 14 per 15 min, quiet `stop` handling. Never put links in public replies. |
| **YouTube (optional)** | Top-level comment contains keyword | Public reply starting with `@handle` carrying the link (or profile/domain instruction on Shorts) | Disabled until all 3 `YOUTUBE_*` secrets are set. YouTube has no DM API. Respects 10,000 units/day quota (caps replies at 150/day), `"short": true` flag for non-clickable Shorts comments, manual pinned comment reminder, and 30-day contact retention cleanup. |
| **LinkedIn** | No official personal-profile comment-DM API | Manual post link or creator-approved first comment | Out of scope for Worker automation. |

## Prerequisites

1. A free or paid **Cloudflare** account with Workers and D1 enabled (`npx wrangler login`).
2. Node.js 20+ (22+ recommended).
3. Platform developer credentials only for the legs you want to enable:
   - **Instagram:** Professional (Creator or Business) account + Meta Developer App with *Instagram API with Instagram Login* (Live for public webhooks).
   - **X (optional):** X Developer Portal app with Read & Write permissions and DM scope (OAuth 1.0a).
   - **YouTube (optional):** Google Cloud project with *YouTube Data API v3* and an OAuth 2.0 Desktop client (`youtube.force-ssl`).

## 1. Configure & Deploy the Worker

```bash
# 1. Copy the starter Wrangler config
cp wrangler.example.toml wrangler.toml

# 2. Install dependencies and verify locally
npm install
npx tsc --noEmit
npx vitest run

# 3. Generate required random secrets (save copies in your password manager)
openssl rand -hex 16      # WEBHOOK_VERIFY_TOKEN
openssl rand -base64 32   # TOKEN_ENCRYPTION_KEY (32 bytes)
openssl rand -base64 32   # SESSION_SIGNING_KEY (separate 32 bytes)
openssl rand -hex 16      # ADMIN_URL_SECRET
openssl rand -hex 32      # AGENT_API_TOKEN

# 4. Upload required Worker secrets to Cloudflare
npx wrangler secret put META_APP_ID
npx wrangler secret put META_APP_SECRET
npx wrangler secret put FACEBOOK_APP_SECRET
npx wrangler secret put WEBHOOK_VERIFY_TOKEN
npx wrangler secret put TOKEN_ENCRYPTION_KEY
npx wrangler secret put SESSION_SIGNING_KEY
npx wrangler secret put ADMIN_URL_SECRET
npx wrangler secret put PUBLIC_BASE_URL
npx wrangler secret put AGENT_API_TOKEN

# 5. Optional: upload X leg secrets
npx wrangler secret put X_API_KEY
npx wrangler secret put X_API_SECRET
npx wrangler secret put X_ACCESS_TOKEN
npx wrangler secret put X_ACCESS_SECRET

# 6. Optional: upload YouTube leg secrets
npx wrangler secret put YOUTUBE_CLIENT_ID
npx wrangler secret put YOUTUBE_CLIENT_SECRET
npx wrangler secret put YOUTUBE_REFRESH_TOKEN

# 7. Apply D1 migrations and deploy
npx wrangler d1 migrations apply comment-to-dm --remote
npx wrangler deploy
```

Configure Meta's webhook callback URL to `https://<your-worker-subdomain>.workers.dev/webhook`, set the verify token to `WEBHOOK_VERIFY_TOKEN`, and subscribe to `comments` and `messaging_postbacks`.

## 2. Connect Your Content Studio Workspace

Never paste tokens into agent chat. In your terminal, save your Worker URL and agent token into your workspace credentials:

```bash
cs keys set comment-dm
cs keys check comment-dm
cs doctor
```

This stores `IGDM_BASE_URL` (matching `PUBLIC_BASE_URL`) and `IGDM_AGENT_API_TOKEN` (matching `AGENT_API_TOKEN`) in your workspace `.env` (`chmod 600`) or configured secret backend.

## 3. Safety, Approval & Privacy Guarantees

- **Paused until approved:** Every new offer starts paused and unapproved. Activating an offer or changing live wording, keywords, or links requires your explicit approval matching the offer's fingerprint.
- **One send per person per offer:** Duplicate triggers are suppressed, and anyone replying `stop` is opted out across offers.
- **Daily link check:** A daily cron verifies destination links and pauses an offer automatically if its link returns `404`.
- **Minimal retention & no PII in git:** Comment text is never stored, YouTube contact rows unseen for 30 days are purged automatically, and the agent API reports aggregate counts only (never commit contact handles, IDs, or exported CSVs to git).
- **Use the agent API for offer rules:** Do not edit offer-backed rules directly in the admin panel, as that bypasses fingerprint approval checks.

## Credits & License

This template is licensed under the **GNU Affero General Public License v3.0 (`AGPL-3.0-only`)** — see [LICENSE.md](LICENSE.md).

Built on the MIT-licensed [CharanMN7/ig-comment-dm](https://github.com/CharanMN7/ig-comment-dm) by Charan MN and contributors; the complete upstream MIT copyright and permission notice is preserved in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Not affiliated with, endorsed by, or sponsored by Meta, Instagram, X, or YouTube.
