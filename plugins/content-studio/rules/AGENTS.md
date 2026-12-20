# Content Studio

Cross-harness content production system.

- Run `cs doctor` to check installed local tools, OS vision status, workspace config, and optional BYO API keys.
- Run `cs setup` or `/setup-content-studio` (or `cs init --dry-run`) to initialize a new creator workspace with `creator.json`, `DIRECTOR.md`, `brand/VOICE.md`, and empty banks.
- Read the workspace's `DIRECTOR.md` and `brand/VOICE.md` before drafting scripts or social posts.
- Keep all social posts, replies, comments, and DMs as drafts until the creator explicitly approves sending them.
- Never ask the creator to paste API keys, passwords, or tokens in chat; direct them to `cs connect <provider>` (or `cs keys set <provider>` / `cs auth <platform>`) in their terminal (see `docs/CONNECTORS.md`).
