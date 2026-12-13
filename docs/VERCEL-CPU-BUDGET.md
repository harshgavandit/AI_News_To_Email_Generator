# Vercel CPU budget

Informa AI must stay comfortably inside Vercel's free allowance of **4 hours of Fluid Active CPU a month**.
That allowance is shared by every project on the account, so this site's target is **at most 5 minutes a day
(about 150 minutes a month)**. Read this before adding any feature that runs on Vercel, and check new work
against the checklist at the end.

## The rule

GitHub does the work; Vercel serves the result.

- **GitHub Actions** fetches publishers, builds every shared payload ("snapshots" in `app/snapshots.py`),
  sends mail, runs watches and the search index. It costs nothing on Vercel.
- **Vercel** answers reader requests, ideally from its CDN cache so Python does not run at all.
- Vercel never runs crons, sweeps, scraping, model calls on a schedule, or anything a reader did not ask for.
  GitHub workflows never call Vercel to start work (a test checks `refresh-feeds.yml`).

## Where Vercel CPU goes

Fluid Active CPU is billed while Python is running: importing the app on a cold start, building a response,
and serializing JSON. A response served from the CDN costs no CPU. Measured on 9 December 2026:

| Item | Measurement |
| --- | --- |
| Function invocations | About 750 per 12 hours (`/fastapi` route) |
| Active CPU per invocation | P75 149 ms |
| Cold starts | 12% of invocations |
| Cold-start import of `app.server` | 3.0 s before these fixes, 2.15 s after |
| Homepage visit | 3 API calls after PR #84 (was 8 to 10) |

Requests reach Python for three reasons: a CDN miss (first visitor in a region, or the cached copy expired),
a response the CDN may not cache (POST, private, per-reader), or a URL that was never cached (bots, unique
query strings). Each deployment empties the CDN cache, so avoid unnecessary production builds.

## How the site keeps CPU low

| Technique | Where |
| --- | --- |
| Shared payloads are built by GitHub hourly and only read on Vercel | `app/snapshots.py`, `shared_payload()` in `app/server.py` |
| CDN caching of every shared, cookie-free response: 30 minutes, then the last copy is served for a day while one request refreshes it | `snapshots.EDGE_CACHE` = `public, s-maxage=1800, stale-while-revalidate=86400` |
| Longer CDN caching where content changes rarely | card pages and card sitemap 1 day; RSS feeds 1 hour; technology pages 30 minutes |
| One combined homepage request | `/api/home/overview` (headlines, wire and trending in one cached response) |
| Feed pages never carry the 1,400-source directory | `/api/news?...&catalog=0`; the directory (`/api/sources`, one cached URL) loads only when a reader opens the filters, the source list or the brief builder |
| The homepage loads one script and one stylesheet, cached for a year by content hash, and starts its two data requests from `<head>` | `scripts/web-bundles.json`, `npm run build:bundles`, `/bundles/*` in `vercel.json` |
| Requests send no cookies when the answer is public | `credentials: "omit"` on public reads |
| One in-flight request per resource | `loadSignals()`, `readHomeOverview()`, `ensureSourceCatalog()` share their promise |
| Polling no more often than the data changes | homepage update check every 15 minutes (status probe cached 15 minutes); Research Desk watches at most every 15 minutes |
| Crawlers stay off per-query and per-reader endpoints | `public/robots.txt` disallows `/feeds/search.xml`, `/api/search/`, `/api/intelligence/`, `/api/mail/`, `/api/jobs/`, `/api/admin/` and `/mcp` |
| Cold starts import only what most requests need | `mcp` loads on the first `/mcp` request (`LazyMCPTransport`); `langsmith` loads inside the agent that uses it; `langgraph` inside the watch agent |
| Browser verification runs only on draft submission | BotID Basic loads when a reader submits an AI watch draft. Its Node function runs only for verification and never reads the archive or calls a model. |
| No scheduled model calls | `docs/AI-USAGE.md`; `tests/test_research.py::test_hourly_job_makes_no_model_calls_beyond_the_search_index` |
| Crawlers never start a function on server-only paths | `vercel.json` redirects known crawler user agents on `/mcp` and `/.well-known/*`, and AI and SEO crawlers on `/api/*`, to `/robots.txt` at the edge (search engines keep `/api/*` for rendering); `tests/test_security_controls.py` |
| Card pages stay cached until the next release | `/cards/*` and `/sitemap-cards.xml` send `s-maxage` of a year; each deployment clears the CDN |
| The homepage science shelf adds no request | `discoveries` is built into the GitHub `home-overview-v1` snapshot and served from the CDN with the rest of `/api/home/overview`; `tests/test_snapshots.py` |
| Support checkout runs on the payment provider | `/coffee.html` links to the hosted Buy Me a Coffee page and serves a static UPI QR. Existing PayPal and Razorpay webhooks verify provider notifications and send emails without storing payment records. |

## Checklist for every new feature

1. **Can GitHub build it?** If the result is the same for every reader, compute it in a GitHub job and store
   it as a snapshot. The Vercel route only reads it.
2. **Is it cacheable?** Public GET responses set `Vercel-CDN-Cache-Control` (use `snapshots.EDGE_CACHE` or
   longer). Never return `Set-Cookie` or `Vary: Cookie` on public data. Keep query strings stable (fixed
   parameter order, defaults left out) so readers share one cached URL.
3. **Is it on the first page load?** Prefer loading on interaction (opening a panel, pressing a button) or
   adding the data to `/api/home/overview` rather than a new request. Do not add a request that every visitor
   makes unless it is CDN-cached.
4. **Does it poll?** Poll no faster than the data changes (the archive changes hourly), pause while the tab is
   hidden, and share one timer.
5. **Is the response small?** Do not send directories or catalogs with every response; serialize only what
   the page shows.
6. **Does it import something heavy?** Import large libraries (`mcp`, `langsmith`, `langgraph`, `bs4`, AI SDKs)
   inside the function that needs them. `tests/test_web.py::test_cold_start_does_not_import_rarely_used_libraries`
   fails if `mcp`, `langsmith` or `langgraph` load at startup.
7. **Does it call a model or a third-party API on Vercel?** Only when a reader asks, behind a budget and a
   rate limit (`admit_expensive`). Never on a schedule.
8. **Does it need a database query per request?** Read a snapshot or a cached payload instead; add an index
   if a per-reader query is unavoidable.
9. **Did you measure it?** Before release, open the page in a fresh browser and list its API calls in the
   Network panel. After release, check Vercel → Observability → Functions (invocations, Active CPU, cold
   starts) and Usage → Fluid Active CPU the next day.

## Watching usage

- Vercel → Usage → Fluid Active CPU, filtered to `ai-news-to-email-generator`: target at most 5 minutes a day.
- Vercel → Observability → Functions → `/fastapi`: invocations and Active CPU per 12 hours.
- Vercel → Logs → Request Logs: every request with its path; `api_request` lines show the route and time.
- If a day goes over budget, look first for a new request on the homepage, an expired or missing CDN header,
  a deployment (it clears the cache), or crawler traffic on many distinct URLs. Vercel Firewall can block or
  challenge abusive bots.

## Measured 13 December 2026

Vercel Observability, last 12 hours: 282 function invocations, 23 s of Active CPU (about 46 s a day, roughly 24 minutes a month for this project). `/mcp` and its OAuth discovery path were the largest single source (115 requests, none cacheable), almost all from PerplexityBot, which ignores the `Disallow: /mcp` in robots.txt. The crawler redirects above move those requests to the CDN. Card pages (about 70 requests) were the next largest; they are long-tail URLs that each crawler fetches once, so the longer CDN lifetime helps only on repeat visits.
