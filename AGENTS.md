# AGENTS.md: Informa AI for AI coding agents

Read this first. It is the quick orientation for any AI model or agent working in this repository (Codex,
Claude, Copilot and others). Details live in `docs/`; this file points to them.

## What the product is

Informa AI ([getinformdaily.com](https://getinformdaily.com)) is a **technology discovery platform** for curious
readers and engineers. It collects news, engineering blogs, research papers, release notes, security
advisories, videos and podcasts from about 1,400 reviewed sources, shows headlines with the publisher's own
excerpt, and **sends readers to the original source**. It is not a content recreation platform: it never
rewrites, summarizes with AI, or republishes articles, and it never bypasses paywalls.

Main areas:

| Area | Page | Purpose |
| --- | --- | --- |
| Reading Room | `/` (`public/index.html`, `public/app.js`) | Search and filter 90 days of stories, headlines, daily brief, Catch up |
| Brief Builder | `/` composer | Pin stories, export or email a brief with original links (no AI) |
| Curiosity Cards | `/curiosity.html`, `/cards/{id}` | Engineering deep dives, postmortems, talks and Research Papers by field |
| Research Desk | `/research.html` | Evidence search, watches, Inbox; AI answers only when a reader asks |
| Trackers, recap, feeds | `/trackers.html`, `/recap.html`, `/feeds/*.xml` | AI models, incidents, security, releases; weekly recap; RSS out |
| Sources | `/sources.html` | The reviewed source directory and feed health |

## Architecture in one paragraph

Python 3.12 FastAPI app (`app/server.py` holds most routes) with SQLAlchemy on PostgreSQL (Neon) in production
and SQLite locally. The frontend is static HTML, CSS and vanilla JavaScript in `public/`, bundled by
`scripts/build-web.mjs` (esbuild); no framework. **GitHub Actions does all scheduled work** (publisher sweeps,
snapshots, mail, watches, search index); **Vercel only serves pages and API reads**, mostly from its CDN.
No Vercel crons.

## Key files

| Concern | Files |
| --- | --- |
| Sources and ingestion | `app/sources.py`, `app/source_catalog.json`, `app/ingestion.py`, `app/news.py`, `app/provider_ingestion.py` (APIs: OpenAlex, DBLP, Hugging Face, IEEE Xplore, Semantic Scholar, GitHub releases…) |
| Archive and storage | `app/launch_store.py` (`Store`) |
| Shared payloads built on GitHub | `app/snapshots.py`; read through `shared_payload()` in `app/server.py` |
| Ranking and editions | `app/briefing.py`, `app/headlines.py`, `app/trending.py`, `app/front_page.py`, `app/selection.py` |
| Curiosity Cards | `app/curiosity.py` (seeds, themes, Research Papers), `app/curiosity_api.py`, `app/curiosity_pages.py` |
| Briefs and mail | `app/web_digest.py`, `app/public_mail.py`, `app/mail_schedule.py` |
| AI (on demand only) | `app/agent/openai_client.py` (gateway, budget), `app/ask.py`, `app/deep_ask.py`, `app/research.py` |
| Scheduled jobs | `.github/workflows/refresh-feeds.yml`, `scripts/run_publisher_sweep.py`, `scripts/run_site_jobs.py` |
| Frontend | `public/app.js` (Reading Room), `public/curiosity-page.js`, `public/research.js`, `public/system.css` (loaded last) |

## Non-negotiable rules

1. **Vercel CPU budget.** Keep Vercel Fluid Active CPU under 5 minutes a day. Follow
   [`docs/VERCEL-CPU-BUDGET.md`](docs/VERCEL-CPU-BUDGET.md) for every change: build shared data on GitHub,
   CDN-cache public reads, no new per-visit requests, no polling faster than hourly data, no heavy imports at
   startup.
2. **AI only where it adds real value.** No scheduled or automatic model calls, no AI summaries of articles.
   AI runs only when a reader asks a question (Ask, Deep Ask, Research Desk analysis). See
   [`docs/AI-USAGE.md`](docs/AI-USAGE.md).
3. **Original sources first.** Show headlines, the publisher's excerpt and a link to the original. Never
   republish full text or abstracts. Label where every text comes from.
4. **Sources.** A quiet source is not a failed one. New sources go through a candidate pack and the
   "Validate candidate sources" workflow ([`docs/SOURCE-NETWORK.md`](docs/SOURCE-NETWORK.md)). Publishers that
   refuse automated access are not fetched. Add papers and sources on top; do not filter existing ones out
   without the owner's approval.
5. **Secrets.** Never put keys or tokens in code, URLs that get logged, responses or chat. API keys live in
   GitHub secrets (and the owner's local `.env`). The owner creates and rotates keys.
6. **Release flow.** Work on the `Staging` branch; the owner opens and merges the PR to `main` and starts the
   Vercel build by hand (automatic deployments are off). Never push to `main`. See
   [`docs/RELEASE-FLOW.md`](docs/RELEASE-FLOW.md).
7. **Reader-facing text** is plain, specific product language, never internal or test jargon.
8. **Homepage bundle.** `index.html` loads `/bundles/home.js` and `/bundles/home.css`, built from the source
   files listed in `scripts/web-bundles.json`. After editing any of those files (for example `public/app.js`
   or `public/styles.css`), run `npm run build:bundles` and commit the regenerated `public/bundles/*` and
   `public/index.html`; `npm run build` (and CI) fails while the bundle is stale. Never edit `public/bundles/`
   by hand.
9. **Frontend constraints.** CSP forbids inline scripts and styles and external assets
   (`connect-src` allows `https://harshgavandit.github.io`). Keep each file's line endings (several files use
   CRLF).

## Commands

```sh
uv sync --frozen && npm ci
NEWS_DATABASE_URL=sqlite:///./informa.db uv run uvicorn app.server:app --reload
uv run pytest -q                      # add TEST_NEWS_POSTGRES_URL=... to include PostgreSQL tests
uv run ruff check app tests scripts main.py
npm run lint && npm test && npm run build
npm run build:bundles                 # after editing homepage JS or CSS
```

Do not run publisher sweeps or `scripts.check_sources` without a reason: they contact real publishers.

## Before you finish a change

- Tests, Ruff, frontend lint, build and client tests pass; mypy may not exceed `scripts/mypy-baseline.json`.
- New feature checked against the CPU checklist in `docs/VERCEL-CPU-BUDGET.md`.
- Docs that describe the changed behaviour are updated (README, `docs/API.md`, `docs/SOURCE-NETWORK.md`,
  `docs/AI-USAGE.md`, `docs/VERCEL-CPU-BUDGET.md`).
