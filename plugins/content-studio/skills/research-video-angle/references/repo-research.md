# Repo research step (Open Source You Should Know)

The research step for one repo-series episode (`series.id: trending-repos`; design in `<ledgers>/series/trending-repos.md`). It reads the repo, tries it in a throwaway sandbox for up to 20 minutes, collects what people say, and writes an evidence brief plus a claim ledger. Callable by the overnight routine; ticket #68.

## Run it

```bash
# into the episode project (refuses to overwrite an existing research/evidence-brief.md without --overwrite)
python3 -m tools.research.repos.repo_research run --repo owner/name --project VID-YYYY-MM-repo-<slug>

# a dry run anywhere else
python3 -m tools.research.repos.repo_research run --repo owner/name --out <scratch folder>

# what isolation this Mac has, and the containment probe
python3 -m tools.research.repos.repo_research sandbox-check
```

Options: `--no-run` (outcome `skipped`), `--cap-minutes` (default 20), `--steps steps.json` (a JSON list of `{"name", "command"}` to run instead of the planned steps, still inside the sandbox), `--run-anyway` (ignore the planner's blockers, still inside the sandbox), `--x-posts posts.json` (X posts collected elsewhere).

It needs no keys: GitHub through read-only `gh api` GETs, Hacker News through the free Algolia API, Reddit through its public JSON. It calls nothing paid.

## What it writes (in `research/` or `--out`)

- `evidence-brief.md`: run outcome and run table, what it is, entry points and layout, seen running, who made it, what people say (people who used it, issues, promo waves kept apart), risks, wording to avoid, unresolved, access and cost log. The mechanism, contradictions and supported wording are left for the researcher: read the source at the recorded commit and fill them in before the script.
- `claim-ledger.json` (`schema: repo-claim-ledger/1`): one row per claim with the field names of `short-script.json` `claims`, plus `evidence`:
  - `seen_running`: observed in this step's sandbox run. That is an agent's run, not the creator's: `tested_by_sid` stays false; never write "I tried it" from it.
  - `stated_by_docs`: the README, licence or GitHub's metadata says so (`basis: github_api` rows are GitHub's own numbers).
  - `said_by_others`: a named third party (Hacker News, Reddit, X, an issue). Quotes carry `quote: true`.
  The scriptwriter copies a row into the packet, adds its beat and the screen credit (`credited_on_screen`, `screen_credit`), and keeps `evidence_brief_ids`.
- `repo-research.json`: everything collected, with the sandbox report (probe, hosts reached and blocked, cleanup) and step output tails.

## Run outcomes

- `ran`: installed and at least one command ran. The run table lists exactly what was seen; state nothing beyond it.
- `could_not_run`, with why. Before any sandbox is built, the planner stops on: desktop apps (Electron, Tauri, Xcode, DMG/EXE/AppImage installs), microphone, system-audio or privacy-permission needs, GPU/CUDA needs, Docker services, model downloads of 2 GB or more, and Rust/Go/Swift/Java projects (no toolchain inside). Also: no sandbox available, the containment probe failed, the source could not be fetched, install failed, or the 20-minute or 3 GB cap was hit. Script from the docs and state nothing unconfirmed as fact.
- `skipped`: `--no-run`.

## The sandbox

`tools/research/repos/sandbox.py`. On the creator's Mac (checked 2026-11-26) the only isolation present is macOS Seatbelt (`/usr/bin/sandbox-exec`); no Docker, Podman, Colima, OrbStack, Lima or Apple `container`. The profile denies by default:

- reads: system and toolchain folders (`/usr`, `/System`, `/opt/homebrew`, uv's managed Pythons) and the throwaway work folder in `$TMPDIR`; the home folder, this checkout, `.env` and Keychain files are unreadable;
- writes: the work folder only; no Mach service lookups (so no Keychain or pasteboard);
- network: only a localhost proxy run by the tool, which lets through PyPI, npm, crates.io and the Go proxy and logs every other host it blocks (a model download from Hugging Face shows up as blocked);
- environment built from scratch: no keys or tokens; `HOME` is inside the work folder;
- before any untrusted step, a probe must fail to read a canary outside the work folder, write outside it, list the home folder, read the checkout and reach the network directly; if any succeeds nothing runs;
- on exit every process using the work folder is killed and the folder deleted; the brief records what was left (nothing, when it worked).

Seatbelt shares the kernel and the creator's user account: a sandbox escape would land on his account. It is the same mechanism Claude Code's own sandbox uses on macOS. A VM-backed runtime is stronger; if the creator installs one, wire it as a second backend in `sandbox.py` and prefer it.

Python repos install into a venv made from a uv-managed 3.12; Node repos run `npm ci`/`npm install` (install scripts run, inside the sandbox). Planned steps: install, `<command> --help` for each declared entry point, and up to three README usage lines (placeholder paths become the repo folder; `install`, `login`, `serve`, `start`, `watch`, `dev` subcommands are skipped).

## Promo waves

Three or more accounts posting near-identical copy (3-word shingle overlap of 0.5 or more) within four days, none reporting use. Wave posts are never quoted as reactions; a post that reports use stays `used_it` even when its wording matches. The repo's owner and top contributors are labelled `maintainer`, not users. Waves mostly live on X, which this step does not search (paid): pass posts collected with the creator's OK through `--x-posts` (a JSON list with `author`, `text`, `created`, `url`, optionally `likes`, `followers`). The `XSearch` class in `tools/research/repos/sources.py` is the place to wire configured transport's `anyapi.x.search.posts` once the creator approves the spend, through `tools.shared.spend_gate`.
