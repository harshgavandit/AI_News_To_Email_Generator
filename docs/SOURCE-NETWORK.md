# Reviewed source network

## Technology collections

`/explore.html` links to filtered views of the shared archive. Readers can search,
filter and save those records in the Reading Room. Watch & Listen links to the
historical conference collection. The current 08:00 and 20:00 IST full sweeps
run the new source adapters through the same ingestion and health checks.

| Integration | Coverage and limits |
| --- | --- |
| [FOSDEM](https://archive.fosdem.org/2026/schedule/mobile/) | 2025 and 2026 conference talks with an official recording and an English schedule entry. Includes the speaker, track and scheduled duration. The event page links to the recording. |
| [IETF Datatracker](https://datatracker.ietf.org/api/) and [RFC Editor](https://www.rfc-editor.org/rfcrss.xml) | Up to 60 changes from the last two weeks and current published RFCs. Draft revisions and published RFCs have separate links. |
| [OpenAlex](https://help.openalex.org/api/) and [DBLP](https://sparql.dblp.org/) | Recent English computing papers from OpenAlex and a bounded DBLP query for ACM SOSP, USENIX OSDI and USENIX NSDI. Paper records carry bibliographic metadata and a DOI link where available. DBLP year-only records stay in archive views. |
| [OpenAlex top venues](https://help.openalex.org/api/), [Hugging Face Daily Papers](https://huggingface.co/papers) and [IEEE Xplore](https://developer.ieee.org/) | Added on 8 Dec 2026, on top of the sources above (nothing was removed or filtered). A second OpenAlex query covers 24 leading AI, systems, data, security and software-engineering venues over 60 days. Hugging Face Daily Papers adds the community's daily picks, linked to arXiv. IEEE Xplore adds conference papers twice a day when the `IEEE_XPLORE_API_KEY` GitHub secret is set; without it nothing is fetched. Semantic Scholar adds recent computing papers that are already being cited (one request per check, spaced at least 1.1 seconds apart to stay under the key's 1 request a second; the `SEMANTIC_SCHOLAR_API_KEY` secret is sent as a header). All four are headline and metadata only, so they never trigger model-written summaries. |
| [Hugging Face](https://huggingface.co/docs/hub/api) | Releases from reviewed model and dataset publishers. Only public, non-gated repositories qualify. The license is included when declared. |
| [MCP Registry](https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/api/official-registry-api.md) and [GitHub](https://docs.github.com/en/rest/releases/releases) | Active, latest-version developer tools and stable releases of tracked repositories. Links lead to the publisher or project page. |
| [SEC EDGAR](https://www.sec.gov/search-filings/edgar-application-programming-interfaces), [EUR-Lex](https://eur-lex.europa.eu/content/help/data-reuse/reuse-contents-eurlex-details.html) and [India PIB](https://www.pib.gov.in/ViewRss.aspx?lang=1&reg=1) | Selected filing types for five technology companies, English EU legal and preparatory documents on digital topics, and the official English technology feed from India. |
| [Stack Exchange](https://api.stackexchange.com/docs) | Bounded lookups of recent, answered and positively scored questions in Stack Overflow, Software Engineering and DevOps. |
| [Podcast Index](https://podcastindex-org.github.io/docs-api/) | The existing media discovery workflow runs up to four rotating public directory searches alongside Apple. Discovered feeds enter the existing candidate review process. |

The GitHub refresh job reads `OPENALEX_API_KEY` and `HF_TOKEN` from configured
repository secrets when present. It uses its read-only workflow token for GitHub
releases. Stack Exchange and Podcast Index use bounded public queries. All calls
use reviewed endpoints, and records link to original sources. The archive keeps
bounded historical collections alongside recent dated stories. No separate import
job or database migration is needed.

On November 29, 2026, DBLP's public SPARQL service supplied research metadata
after its search API challenged the test runner. India PIB denied access from
the test runner. EUR-Lex returned a known legal record for a historical window
and no eligible documents in the current window. Source health tracks a valid
empty result separately from a failed request.

## Earlier catalog expansions

Expanded November 17, 2026 from 191 to 477 source integrations. These are feed/API
integrations, not 477 independent publishers. The catalog currently has 326
publisher-family keys, seven formats and 18 language codes. Related official
Google, Microsoft, Amazon, NVIDIA and Meta feeds share a family for trend counts.
Community and aggregation platforms are grouped conservatively.

## Research and selection

[source-research-2026-11-17.json](source-research-2026-11-17.json) records 297
candidate configurations and point-in-time endpoint checks. Replacements were
found through publisher-declared feed links, including PyTorch, ClickHouse,
Socket and podcast sources. HTTP success alone was insufficient: feeds were
parsed, article hosts and paths checked, and dates inspected. Some candidates
were blocked, malformed, empty, outdated or moved and were not enabled.

The pack adds 198 integrations: 81 technical blogs, 51 release feeds, 30 news
feeds, 21 newsletters, six video channels, five podcasts and four scholarly
feeds/APIs. Twelve established but infrequent primary/practitioner feeds are
included with six-hour checks. A successful fetch of an infrequent feed does
not mean new content exists. The directory exposes this distinction.

Examples include Latent Space, Import AI, Interconnects, Ahead of AI, Hamel
Husain, Lilian Weng, Chip Huyen, Eugene Yan, BAIR, Microsoft Semantic Kernel,
PyTorch, major AI/framework releases, AWS engineering feeds, Grafana, Supabase,
Real Python, Julia Evans, specialist security researchers, regional technology
publications, Practical AI, Darknet Diaries, and Software Engineering Daily.
Existing Medium, Hashnode, DEV, engineering, mainstream reporting, advisories,
papers and status feeds remain available.

The second research pass examined 129 additional candidates and rechecked 18
recovered URLs. It enabled 88 integrations with eligible publications in the
preceding 90 days: 40 blogs, seven regional news feeds, seven research feeds,
25 project release feeds, seven video channels, one newsletter and one podcast.
The [validation evidence](research/source-validation-2026-11-17.json) records
each check, parsed/recent counts, sample original links, failures and approved IDs.
Checks are point-in-time evidence, not a publisher availability guarantee.

Additions include Modal, AMD ROCm, fast.ai, Nicholas Carlini, Sander Dieleman,
matklad, Hillel Wayne, Charity Majors, Will Larson, DuckDB, ScyllaDB, Tailscale,
Fly.io, Temporal, Confluent, Google Project Zero, OpenSSL, Wiz, Rapid7, Huntress,
Securelist, Qiita, NAVER D2, Kakao, LY Corporation, VnExpress, Sekurak, TechMoran,
Zoomit, The TWIML AI Podcast, and official Codex, Claude Code, Gemini CLI,
Playwright, DSPy, Langfuse and Apache project releases. New arXiv subject feeds
cover machine learning, language, vision, robotics, algorithms and databases.

Several endpoints were recovered from publisher-declared feed links or observed
canonical redirects. Unavailable endpoints and dormant feeds were left out of
this addition. A podcast URL that returned another show's feed was rejected.
Broad business/personal feeds use the technology relevance filter. The catalog
uses publisher-supplied language metadata; it does not translate every article.

The six new YouTube IDs were checked against their actual feed channel names:
3Blue1Brown, Computerphile, Fireship, freeCodeCamp.org, Google for Developers and
Y Combinator. Only supplied titles/descriptions and original links are indexed;
no videos or transcripts are downloaded or rehosted.

Crossref discovery uses reviewed journal ISSNs and public scholarly metadata.
The adapter accepts only complete publisher-supplied publication dates, preserves
day precision and canonical DOI identity, and never copies abstracts. It
serializes requests, spaces them and respects a shared 429 cooldown. This does
not independently establish a paper's accuracy or peer-review outcome.

## Runtime architecture

The November 19 additions bring the enabled catalog to 513 sources. They cover
Francophone and East African technology, Thai and Philippine news, Spanish-language
WIRED, EU digital policy, space, medical technology, and Gulf tech investment.
OpenAI and Vercel add first-party service status. Latitude Media contributes
technology-relevant videos from its official channel. WIRED en Español, The Circuit,
and Latitude Media are indexed as headlines with source links. The Circuit and
Latitude Media use the technology filter.

Core sources remain in `app/sources.py`. New reviewed entries live in
`app/source_catalog.json`. Pack loading performs no network requests and rejects
duplicate IDs/endpoints, non-public URLs, unsupported formats/types and invalid
polling configuration. Pack entries do not create arbitrary public URL fetching.

GitHub Actions starts publisher sweeps at 08:00 and 20:00 IST. Between them, it starts light checks at 02:00 and
14:00 IST that cover only the busiest newsrooms, advisories and status pages
(`run=priority`, open until 30 minutes before the next sweep), so breaking news waits at most about six hours. The worker checks up to two feeds concurrently per host
and fourteen overall. Manual recovery batches check up to 64 sources and twelve
feeds per host. A shared lease prevents overlapping sweeps. Feed workers reserve
one database connection at a time for claims and fetch in parallel. A continuation
can recover a claim with no recorded result using the same single retry allowance
as a transient fetch failure. Completed checks are skipped. Conditional RSS
requests and publisher backoff reduce traffic.
Readers reload the archive without contacting publishers.

The catalog's cadence values prioritize checks within a sweep. Directory rows
show the public schedule, last check, retry and retained-content state. The
public ingestion report tracks sweep progress, deferred checks and outstanding
claims. Subscriber delivery times are set separately.

`brief_feed_checks` stores bounded operational history for seven days: source,
check time, availability, item count, unchanged state, latency and error code.
No user identity or publisher body is stored in this history. The source health
API provides aggregated success counts and up to 50 recent checks.

`classification_version` supports an additive reclassification migration. New
facets cover agents, LLMs, Generative AI, machine learning/MLOps and DevOps.
Bounded technical identifiers from supplied feed text remain searchable even
when absent from the displayed short excerpt. SQL and portable ranking use the
same terms. Existing bookmarks, canonical IDs and reading permissions persist.

Summaries remain extractive or on-demand through the existing AI brief path.
New sources do not trigger a paid model call per article. Full-text reading
continues to require reviewed permission. New newsletter feeds do not subscribe
any person or transmit an email address.

## Adding and auditing sources

Follow the [English-language source policy](ENGLISH-SOURCE-POLICY.md) when reviewing candidates.

Discover only feed links declared on a publisher page:

```powershell
python -m scripts.discover_source_feeds https://publisher.example/blog
python -m scripts.discover_source_feeds --seeds app/discovery_seeds.json --report discovered-feeds.json
```

Review the publisher, format, article hosts, paths, region and content rights.
Use English-language feeds for new sources, including English editions from
publishers that serve multiple languages. Existing multilingual sources remain
available. Prepare a candidate JSON list using the existing catalog shape and
validate transport, parsing and recent records without activating it:

```powershell
python -m scripts.check_source_pack candidates.json --report source-audit.json
```

After reviewing the report, merge successful entries into the existing pack:

```powershell
python -m scripts.check_source_pack candidates.json --report source-audit.json --promote app/source_catalog.json
```

Promotion requires at least 80% verified English in the sampled recent entries
and zero detected non-English entries. Ambiguous samples count against the 80%
threshold. New feeds accept only verified English stories during ingestion.
Promotion validates an atomic merged file and preserves existing entries. It
does not enable failed candidates. For an existing-pack endpoint audit, add
`--recheck-existing`. Use normal tests and release review before deploying.

The manually dispatched `source-review.yml` workflow checks reviewed seed pages
and new additions and retains JSON evidence as a 30-day Actions artifact.
Publisher identity, permitted usage, content relevance and article hosts
require review before enabling a discovered URL. The scheduled sweeps maintain
the seven-day health history for existing sources.

Existing owner-authenticated source pause/resume remains available. Owner
refresh also accepts `{"source_ids":["reviewed-id"]}` batches of up to 12 IDs for
bootstrap or recovery during an open sweep. It uses the same lease and publisher
claims as the scheduler and accepts only catalog IDs.

## Public tools and verification

- Source directory: format filters, topic coverage, source URL checks, check
  history and OPML download.
- Coverage monitoring distinguishes missing source coverage, unsuccessful or
  overdue checks, and topics without retained publications in the past 24 hours.
  Regional counts describe configured coverage, not exhaustive international reporting.
- `GET /api/discovery/sources/{id}/health?hours=24`: bounded check history.
- `GET /api/discovery/sources.opml`: enabled RSS feeds only; APIs and sitemaps are
  omitted because they are not reader-compatible RSS subscriptions.
- `GET /api/news?kind=podcast`: podcast discovery; newsletter sources are
  discoverable through directory format filtering and publisher views.

The complete addition pack was ingested into a disposable SQLite archive:
198 attempted, 197 successful at that check, 4,984 retained records, and no
unattempted sources. The largest 128-source batch took 35.6 seconds; total
multi-wave checking took 90.5 seconds. This is a single local integration check,
not a load or availability SLA. One Webrazzi fetch failed after earlier success.
Current production health must be checked independently of this snapshot.

Regression coverage includes bounded/fair scheduling, host caps, backoff,
quiet-source cadence, history retention, authentication, format filters, OPML,
technical-term search parity, scholarly date precision, abstract exclusion,
publisher-family trend counts and safe source discovery.

The second-pass addition was also ingested into a separate disposable SQLite
archive: 88 attempted, 87 successful, 3,666 retained records, 28.9 seconds across
three host-bounded batches. VnExpress had a transport failure after its earlier
successful check and remains visible for retry. This exercise made no changes
to the production archive or subscriber mailboxes. Full regression verification
passed 244 backend tests (34 environment-gated tests skipped) and 34 client tests.

## Adding sources: candidate packs

New sources arrive as a reviewed candidate pack under `docs/research/`, never straight into the catalog. `scripts/source_candidates_2026_11_21.py` builds the November 21, 2026 pack (190 English candidates: AI labs and research, independent AI writing, arXiv categories, 54 GitHub release feeds for agent frameworks, LLM tooling, runtimes and infrastructure, company engineering blogs, documentation changelogs, Medium and DEV topic feeds, security research and news, DevOps, hardware, robotics, quantum, XR, startups, regional English outlets, podcasts and YouTube channels). The builder refuses any id or URL already in the catalog.

Run **Validate candidate sources** from the Actions tab (it needs no secrets and makes read-only feed requests from GitHub's runners). It runs `scripts.check_source_pack` with `--promote`, prints one line per candidate (status, English verification, recent entries, error) and a `PROMOTE_IDS=` line, writes a table to the job summary, and keeps the report as an artifact. Then add the approved sources locally:

```sh
uv run python -m scripts.promote_sources docs/research/source-candidates-2026-11-21.json --ids <PROMOTE_IDS>
```

Promotion appends only the listed candidates with `reviewed_at` and `require_english`, never changes existing entries, and validates the merged catalog with the application's loader. Dormant, unavailable, non-English or misconfigured candidates stay out until they are fixed and rechecked. Sweeps pick up promoted sources at the next 08:00 or 20:00 IST run; the follow-up job finishes any sources the Vercel batch does not reach.

### November 21, 2026 results

Validation run 44917117113 checked all 190 candidates: 97 were active and English-verified, 40 were active but failed the original English check, 30 had no entries in 90 days and 23 were unreachable. The English check then changed: release, video and podcast feeds rely on their reviewed language, and article feeds pass at 60% detected English with at most 10% confidently foreign. The 97 were promoted with six arXiv categories (empty only because arXiv publishes no RSS on weekends). Run 44917920438 rechecked 50 (the 40, two moved repositories and eight corrected URLs): 33 passed and were promoted. Ten more were active, well-known English publishers or projects that still fell short of the detector threshold on code-heavy or very short titles (Jane Street, LLVM, Slashdot, Node Weekly, Data Engineering Weekly, watchTowr Labs, AI as Normal Technology, Medium Kubernetes, the MCP TypeScript SDK and Unsloth); they were promoted after manual review, article feeds with `require_english` so any confidently foreign item is still dropped. Seven corrected URLs remained unreachable and stay out, as do the dormant and blocked candidates. Enabled sources: 518 before, 664 after.

### Source policy: quiet is not broken

Informa AI is a broad directory of reliable, mostly English technology sources. It shows headlines, short excerpts or summaries and direct links to the original publisher; it does not reproduce articles. A source is judged on whether its feed works, not on how often it publishes:

- **Active**: the feed was fetched and parsed and has entries from the last 90 days.
- **Quiet**: the feed was fetched and parsed but has no entries from the last 90 days. Quiet feeds are promoted and kept; their language is judged on whatever entries they have, or on the review when they have none. In production the same distinction appears as `content_status` (`recent`, `quiet`, `no_retained_content`), which never marks a source as failed.
- **Unavailable**: the feed could not be fetched or parsed (`feed_not_found`, `access_denied`, `invalid_feed`, repeated `fetch_failed`, `no_eligible_entries`). Only these are rejected or paused, with a recorded reason.

### Source policy: publishers that deny access are not fetched

A publisher that refuses automated access (HTTP 401 or 403, recorded as `access_denied`) is not part of the news feed. The candidate validator already reports such feeds as `unavailable`, so they are never promoted. Because GitHub's runners and Vercel's servers are blocked differently, production applies the same rule (`access_denied` in `app/ingestion.py`): a feed that has never worked stops being fetched after its first refusal, and a feed that has worked gets 14 days to recover from a passing block. It then appears as paused in the source catalog and leaves the "feeds up to date" count, and it is removed from the catalog at the next review. Rate limits (HTTP 429), timeouts and publisher outages are not refusals: those feeds stay, back off and are retried in every sweep.

Fresh daily news comes from ranking and the reader's time window, not from removing quieter publishers. On November 21, 2026 the 21 quiet candidates from run 44917117113 (for example Andrej Karpathy's blog, The Gradient, Stanford AI Lab, V8, AutoGen, Aider, Keras and Nuclei releases) were promoted on this basis; Google's Gemini cookbook release feed was left out because it is documentation, not news. Enabled sources: 685.

## Second wave (November 21, 2026)

`scripts/source_candidates_2026_11_21b.py` builds `docs/research/source-candidates-2026-11-21b.json`: 184 further English candidates chosen from the gaps that remained after the first wave. They include cloud and platform changelogs, service status pages (Anthropic, AWS Health, Fastly, Slack, Bitbucket), national CERT and vulnerability feeds (Canadian Centre for Cyber Security, HKCERT, Ubuntu security notices, Exploit-DB), security research (Citizen Lab, Sophos, Tenable, Objective-See, GitHub Security Lab), AI research and independent writing (LMSYS, Epoch AI, Hazy Research, Stanford HAI, Communications of the ACM, smol.ai AI News, Zvi Mowshowitz, Exponential View, TLDR AI), developer podcasts, company engineering blogs (DoorDash, Yelp, Figma, Canva, Swiggy, Flipkart, Mercari, Gojek, Meesho), electronics and hardware trade press, telecoms, regional English outlets (Techpoint Africa, Techweez, MyBroadband, MENAbytes, TechJuice, DailySocial, The Bridge, IT World Canada, The Hindu, Gadgets 360) and 76 more GitHub release feeds for agent frameworks, LLM serving and tooling, data platforms and cloud-native infrastructure. The builder refuses any id or URL that is already in the catalog or was proposed in the first wave, so failed candidates are not silently retried.

Validate the wave with **Validate candidate sources**, setting the pack input to `docs/research/source-candidates-2026-11-21b.json`, then promote the approved ids with `scripts.promote_sources` exactly as for the first wave.

The coverage report (`GET /api/discovery/coverage`) now also returns `subjects`: stories per subject over seven days, with `thin` (fewer than five) and `no_recent_stories` flags, repeated under `attention.subjects`. The Source Directory shows them as "Subjects this week" so thin subjects point to where new sources are needed. A thin subject is a prompt for source review, never a reason to drop an existing source.

Validation run 44932653878 checked all 184 second-wave candidates from GitHub's runners: 124 were active, 25 were quiet (reachable and parseable, nothing in 90 days) and 35 were unavailable (blocked, moved or not a feed, for example Gizmodo, Windows Central, The Register's security feed, Epoch AI, LMSYS and the Anthropic and Fastly status pages). The run approved 136. Eleven more were active, English publishers or projects whose short or code-heavy titles fell under the detector threshold (Ubuntu security notices, Exploit-DB, Honeycomb, Console.dev, and the Claude Agent SDK, Consul, AutoGPT, Streamlit, Kong, Delta Lake and Graphiti release feeds); they were promoted after manual review, article feeds with `require_english`. Toss Tech and HKCERT were left out because their feeds are not reliably English, and the Gradient Dissent podcast feed is dormant. Enabled sources: 685 before, 832 after. Unavailable candidates stay out until a working endpoint is found and rechecked.

## Curiosity engineering feeds (2026-11-21)

Two engineering blogs were added for Curiosity Cards discovery after their feeds were checked in a browser: Engineering@Microsoft (`engineering-at-microsoft`, `https://devblogs.microsoft.com/engineering-at-microsoft/feed/`) and Palo Alto Networks Engineering Blogs (`paloalto-engineering`, the community board RSS on `live.paloaltonetworks.com`). Both are English, kind `engineering`, coverage `publisher`, and are fetched in the existing 08:00 and 20:00 IST sweeps. That brings the catalog to 834 enabled sources. Uber Engineering stays disabled as a feed; its articles appear only as reviewed Curiosity seeds.

## Release feed filtering

Release feeds publish stable versions only. Alpha, beta, release-candidate, nightly, canary and dev builds are skipped at ingestion so they do not crowd out real releases. A feed that only posted prereleases still counts as working, not broken. CMS footers such as "The post … appeared first on …" and "Continue reading" links are stripped from excerpts when stored and when displayed.

## Game engineering sources (2026-11-22)

Six feeds were checked in a browser and added for Curiosity Cards discovery, in the collection `Game engineering`: Unreal Engine Blog (`unreal-engine-blog`), Godot Engine Blog (`godot-engine-blog`, articles only), AMD GPUOpen (`amd-gpuopen`), Factorio Friday Facts (`factorio-blog`), Aras Pranckevičius (`aras-p`) and the Box2D Blog (`box2d-blog`). The candidate pack is `docs/research/source-candidates-2026-11-22-game-engineering.json`; run **Validate candidate sources** on it to recheck from GitHub's runners. Riot Games, Rockstar, Roblox, GDC Vault and SIGGRAPH course pages publish no usable feed, so their best engineering pieces are reviewed Curiosity classics with checked links instead. Rockstar publishes little engineering detail; its card is a first-party SIGGRAPH talk, and the GTA V graphics study is labelled as independent analysis.

## Global expansion and feed health (2026-11-22)

Twelve feeds were opened in a browser and promoted, from `docs/research/source-candidates-2026-11-22-global.json`: Game Developer, GamesIndustry.biz, 80 Level, Graphics Programming Weekly, Josh W. Comeau, Overreacted, TkDodo, Addy Osmani, CSS-Tricks, PostHog, the Vespa blog and the DoorDash blog. The same pack holds 24 more candidates that have not been opened yet. They come from mid-sized companies and independent publishers worldwide: Klarna, trivago, JioHotstar, Dream11, PhonePe, Cookpad, Airtable, Snowflake, MotherDuck, Dagster, TigerBeetle, Turso, Railway, Replit, Plausible, High Scalability, LanceDB, Anyscale, Tailwind, Vite, Next.js, SemiWiki, Unity and Digital Foundry. To validate them, run **Validate candidate sources** on the pack, then promote the `PROMOTE_IDS` it prints. Candidates that an earlier pack had already tried and rejected were left out. `app/discovery_seeds.json` has 66 publisher pages, so **Review publisher discovery and source health** can find more publisher-declared feeds. It reads only each page's `<link rel="alternate">` tags and never adds a source on its own.

Every source now carries a `health` value, set in `source_health` in `app/ingestion.py`:

- `active`: the feed works and has new stories.
- `quiet`: the feed works but has nothing new for 30 days, or nothing retained at all. Silence is never a failure.
- `temporarily_unavailable`: the feed failed, but succeeded within the last 14 days, or failed with a transient error.
- `broken`: there has been no success for 30 days, or the feed failed with a lasting error (missing feed, access denied, DNS, TLS or unreadable response) and has not worked for 14 days.
- `pending` or `paused`.

The Sources page has a Feed health filter and badge. Source monitoring counts the temporarily unavailable and broken feeds.

Validation run #5 (22 November) rechecked `source-candidates-2026-11-21b.json`. Five feeds passed with English confirmed and were promoted: Electronics Weekly, Gizmodo, Don't Worry About the Vase (Zvi), The Chip Letter and THE BRIDGE (English edition). HKCERT and Toss Tech work but did not pass the English check. The Gradient Dissent podcast is quiet and also did not pass the English check, so it was not promoted. The workflow now checks `source-candidates-2026-11-22-global.json` by default.

Validation run #6 (22 November) checked `source-candidates-2026-11-22-global.json`. Eighteen feeds passed with English confirmed and were promoted. Thirteen are active: Tailwind CSS, TigerBeetle, Snowflake Engineering, MotherDuck, Next.js, Dagster, JioHotstar Tech, Railway, Airtable Engineering, trivago tech, SemiWiki, Unity and Plausible. Five are quiet, which means they work but have posted nothing recently: Cookpad Source Diving, Dream11 Engineering, High Scalability, Klarna Engineering and Vite. Six were unavailable and were not added: Anyscale and Digital Foundry (no valid feed at the listed address), LanceDB and Replit (could not be fetched), PhonePe and Turso (feed not found). The catalog now has 875 enabled sources.

## Agentic AI and AI-native engineering in Curiosity Cards (2026-11-23)

Curiosity Cards has two new themes, **AI agents** (multi-agent systems, orchestration, tool calling and MCP, context and memory, evals, sandboxing, prompt injection) and **AI-native engineering** (coding agents, AI-generated tests, migrations, code review and the "software factory"). Both rank a little higher among fresh feed articles. There are 23 new reviewed classics, each opened in a browser before it was written up. They come from Cognition, Manus, Simon Willison, Hamel Husain, Anthropic (MCP, code execution with MCP, Claude Code sandboxing), OpenAI's agents guide, Slack (long-running multi-agent security investigations, agentic E2E testing, multi-cloud LLM serving), Stripe Minions, Spotify Honk, Google, Meta ACH, Airbnb, Shopify Roast, Discord, Figma, Stripe DocDB, Pinterest, vLLM and ByteDance Monolith. Reviewed classics can carry a `question`, the engineering question the piece answers, which is shown and searchable on the card. Feed items never get a generated question. The discovery seeds now include 88 publisher pages, adding agent tooling, AI labs and fintech engineering blogs, for the **Review publisher discovery and source health** workflow.

Validation run #7 (23 November) checked `source-candidates-2026-11-23-discovered.json`, which was built from publisher discovery run #3. Fourteen feeds passed with English confirmed and were promoted:

- **Active (13):** Remix, Arize AI, Mistral AI News, Eurogamer Tech (Digital Foundry), E2B, Stripe Dot Dev Blog, Tinybird, Zed, Materialize, PhonePe Tech, Linear Now, Encore and Netlify.
- **Quiet (1):** Shreya Shankar.

The Syntax podcast feed could not be fetched and was not added. The publisher review workflow now prints discovered feeds on its run page.

Validation run #8 (23 November) checked `source-candidates-2026-11-23-round1.json`, 114 candidates covering company engineering blogs, regional English press, AI tooling, security, chips and independent engineers. Fifty-seven feeds passed with English confirmed and were promoted:

- **Active (37):** Engineer's Codex, Shrivu Shankar, Transactional (Alex Miller), CircleCI, Django, EE Times Asia, Ruby on Rails, SANS Internet Storm Center, SitePoint, InfluxData, SingleStore, Duolingo, Murat Demirbas, O'Reilly Radar, Allegro Tech, Data Science at Microsoft, All Things Distributed, Coding Horror, Myntra Engineering, Strava Engineering, Sean Goedecke, Twilio, Drew Breunig, HelloFresh Tech, ING Tech, Whatnot Engineering, Daniel Lemire, TechTrends Kenya, Marc Brooker, monday.com Engineering, Philipp Schmid, Teads Engineering, The Hindu BusinessLine Info-Tech, Tech World with Milan, Angular, Val Town and Wix Engineering.
- **Quiet (20):** Adevinta, Answer.AI, ASOS Tech, Back Market, BBC Product & Technology, Bumble Tech, Disney Streaming, fasterthanli.me, Guardian Engineering, Joel on Software, Miro Engineering, OLX Engineering, Riskified, Square Developer, Squarespace Engineering, Tokopedia, Traveloka, TrendForce, Udemy Engineering and Vue.js.

Ten working feeds were held back because their headlines could not be confirmed as English (mostly short or code-heavy titles): Maarten Grootendorst, Capital One Tech, Mitchell Hashimoto, Scattered Thoughts, Zig News, System Design One, Aphyr, Modular, Delivery Hero and Nikita Prokopov. Forty-seven were unavailable. Sixteen of these, mostly Medium publications, were rate limited during the run and can be retried in a later pack. The others returned no feed, denied access or could not be fetched.

## Vercel Active CPU (2026-11-23)

Vercel paused the project on 23 November until 23 December after it exceeded the Hobby plan's Fluid Active CPU allowance. Usage rose from a minute or two a day to 25–35 minutes a day from 15 November. GitHub's five-minute schedule called the morning-mail, mail-health and intelligence endpoints about 860 times a day, and each intelligence call re-ran monitoring, indexing and the brief. That schedule is now a three-hourly mail backup only. Vercel's hourly intelligence crons already release due briefs and update the index, and intelligence runs from GitHub only on manual dispatch.


## Round two (2026-11-24)

Validation run #9 checked `source-candidates-2026-11-24-round2.json`, which has 156 candidates. Most are GitHub release feeds of widely used languages, frameworks, databases, cloud-native, AI and security projects. The rest are security research, engineering writers, developer platforms and regional press. 130 passed with English confirmed and were promoted (102 active, 28 quiet). The catalog now has 1,072 enabled sources.

- **New blogs and news:** Databricks, Atlassian Engineering, Percona, Crunchy Data, Datadog Security Labs, DevClass, iTWire, ETTelecom, The Information, The Korea Herald Tech, Python Insider, SoundCloud Backstage, Eli Bendersky, Ken Shirriff, Xe Iaso, Drew DeVault, Jessie Frazelle, Russ Cox, Brandur Leach, Bartosz Ciechanowski and Without Boats.
- **New release feeds (109):** among them Node.js, Kotlin, React Native, Prisma, Hono, Fastify, Express, SvelteKit, webpack, Rollup, esbuild, SWC, Nx, pnpm, Turborepo, CockroachDB, TiDB, TiKV, Vitess, Neon, TimescaleDB, Redpanda, Doris, RisingWave, SurrealDB, Meilisearch, Typesense, Sentry, Grafana Tempo/Mimir/k6, KEDA, Knative, Crossplane, OPA, Harbor, Rancher, Karpenter, Tailscale, workerd, Hugging Face Hub and Tokenizers, ONNX, W&B, ZenML, Ragas, DeepEval, ZAP, Wazuh, osquery, CrowdSec, Grype, Syft, Gitleaks, TruffleHog, Semgrep, OSV-Scanner, Keycloak, Ory Kratos and Authelia.

Thirteen working feeds were held back because more than a fifth of their entries were not detected as English. They are mostly release feeds with version-number titles (Apache Pulsar, Fluent Bit, React Router, Vector, VictoriaMetrics, Drizzle, Crystal, ASP.NET Core, .NET Runtime, Teleport, StarRocks, Yarn) and Armin Ronacher's blog. Thirteen were unavailable. The Google blogs (Project Zero, Security, Developers, Android Developers), LangChain and NCC Group could not be fetched from GitHub's network. VideoCardz and BNamericas denied access. Japan Times, Taipei Times, Kevin Lynagh, Ted Unangst and Arabian Business returned no usable feed.

## Round three (2026-11-24)

Validation run #10 checked `source-candidates-2026-11-24-round3.json`, which has 72 candidates. It rechecked 32 feeds that had failed earlier rounds for transient reasons and added 40 new ones. 32 passed and were promoted, and the catalog now has 1,104 enabled sources.

- **Retries that now work (11):** BlaBlaCar, NYT Open, Bolt, QuintoAndar, Thumbtack, Wise, Doctolib, Coursera, FT Product & Technology, iFood and Vimeo.
- **New (21):** Intuit Engineering, Brex Engineering, Zerodha Tech, 9to5Linux, Linuxiac, OMG! Ubuntu, Analytics Vidhya, CIO Dive, CIO.com, Canary Media, CleanTechnica, Finextra, Postman, IBM Research, HubSpot Product, AppleInsider, Daring Fireball, Six Colors, Khan Academy Engineering, Mercado Libre Tech and ShareChat TechByte.

Several feeds failed from GitHub's network again, and GitHub now runs the production sweeps, so they are not added: the Google blogs (Project Zero, Security, Android Developers), Dan Luu, Heroku, Laravel News, LangChain, NCC Group, Elastic Security Labs and rachelbythebay. The Cooperpress newsletters (JavaScript, Golang, Ruby, Postgres Weekly, Frontend Focus) list issues without dates, so they had no eligible entries. Lawfare, Telecoms.com and Fintech Futures denied access.

## Round four from publisher discovery (2026-11-24)

Publisher discovery run #4 scanned 146 new publisher pages (`app/discovery_seeds.json`) and found 87 new feed links. Those were reduced to 40 candidates by dropping comment feeds, duplicate section feeds and site-wide feeds. Validation run #11 checked `source-candidates-2026-11-24-round4.json`, and 35 passed with English confirmed and were promoted. The catalog now has 1,139 enabled sources.

- **AI:** SambaNova, ElevenLabs, Voyage AI, Sierra, Writer and Qodo.
- **Cloud and security:** Istio, Cilium, Isovalent, Chainguard Unchained, Auth0, Horizon3.ai Attack Research and GitGuardian.
- **Regional press:** TheElec (Korea), Rappler Technology (Philippines), Tech In Africa, Euronews Next, ArcticStartup, Maddyness UK, IT Brief New Zealand, IT Brief Australia and Politico Europe Technology.
- **Consumer tech:** PCWorld, PCMag, Forbes Innovation, Vox Technology, Mashable Tech, Digital Trends and Tom's Guide.
- **Engineering writers:** Jack Vanlightly, Gunnar Morling, The Developing Dev, Surfing Complexity, Increment and RISC-V International News.

Five working feeds were held back because their entries could not be confirmed as English: Sakana AI, Honeybadger, BusinessKorea, Two Sigma and the morning paper.

## Round five from publisher discovery (2026-11-24)

Publisher discovery runs #5 to #7 scanned three new seed batches (133, 108 and 81 pages). Their new feed links were reduced to 114 candidates in `source-candidates-2026-11-24-round5.json`. Validation run #12 promoted 106 of them, and the catalog now has 1,245 enabled sources. The reviewed catalog file passed 1,000 entries, so the loader's sanity bound in `load_source_pack` was raised to 3,000.

- **Developer platforms:** Buildkite, Spacelift, Dremio, Tigris, Coder, Depot, Trunk, Zuplo, Ably, Apollo GraphQL, Daily, Mux, Cloudinary, Sanity, Builder.io, Ghost, Nutanix.dev, OVHcloud and Cisco Blogs.
- **Languages, frameworks and open source:** Ruby, Elixir, Spring (plus Spring security advisories), Quarkus, Symfony, foojay, WordPress News and Make WordPress Core, KDE, MariaDB Foundation, the Apache and Eclipse foundations, and Linux kernel releases.
- **AI and research:** Andrej Karpathy, Transformer Circuits, METR, the Centre for the Governance of AI, LAION, Nomic and Intercom.
- **Security and privacy:** Zero Day Initiative, Hackread, Tor Project, Proton, Element, DuckDuckGo Spread Privacy and Access Now.
- **Company newsrooms:** Meta, Reddit, Salesforce, SAP and IBM.
- **Consumer tech, hardware and games:** GSMArena, Android Central, Android Headlines, Droid Life, BGR, SlashGear, Macworld, Cult of Mac, iDownloadBlog, Gizmochina, Liliputing, KitGuru, HotHardware, StorageReview, All About Circuits, Edge AI and Vision, Electronics For You, PC Gamer, Rock Paper Shotgun, Kotaku, Siliconera and Khronos.
- **Science and technology:** New Scientist, Live Science, Popular Science, Popular Mechanics, New Atlas, Singularity Hub and Futurism.
- **Regional, trade and business press:** ProPakistani, Digital News Asia, BusinessWorld, Techzim, France 24, The Recursive, Emerging Europe, City AM, ARN, MobileSyrup, The Logic, The Quint, Petri, Windows Latest, gHacks, Cloud Native Now, Teslarati, The Drive, The Diff, Margins and Newcomer.
- **Engineering writers:** Kent C. Dodds, Total TypeScript, Vlad Mihalcea and Evil Martians.

Render and A List Apart were held back because English could not be confirmed. Green Car Reports, New Statesman, Stainless, thoughtbot, Tyk and Vivaldi were unavailable.

## Round six and the end of this expansion (2026-11-24)

Publisher discovery run #8 scanned 135 regional technology desks and engineering-writer pages. Most of the 80 new links it found were whole general-news feeds (national papers in Nigeria, Ghana, Morocco, Mexico, Argentina, Costa Rica, Ireland, Scotland, Wales, the Netherlands, Lithuania, Ukraine, Portugal, Spain and Italy). These were left out because the catalog lists technology coverage. The remaining 20 went into `source-candidates-2026-11-24-round6.json`, and validation run #13 promoted 17 of them. The catalog now has 1,262 enabled sources.

- **Added:** Deccan Chronicle Technology, Express Computer, Dataquest India, CIOL, DIGITIMES Asia, TahawulTech, TechGuide Australia, Materialized View, Nick Craver, Rakyll, Dave Cheney, Yoshua Wuyts, Writing an OS in Rust, Kalzumeus, Ben Kuhn, Construction Physics and Asterisk.
- **Not reachable from GitHub:** Baby Steps (Niko Matsakis), Korea Tech Desk and Punch Technology.

Yield across the six rounds fell from 130 per round to 17, and most well-known English technology publishers are now covered. Further growth should come from feeds that readers or reviewers notice are missing, not from broad sweeps.

## Language review for short-title feeds (2026-11-24)

Thirty working feeds had been held back only because language detection could not read their titles. The validator now handles these two cases:

- **Release feeds** (`coverage: release`) take their language from the review of the project. Titles such as "v2.4.1" or "1.18.0-rc.2" no longer count as foreign.
- **Reviewed English publications** are listed in `docs/research/english-reviewed.json`, with a note and date for each id. They pass the English check even when short titles fool detection. Promoted article feeds still set `require_english`, so a confidently non-English entry is dropped at ingestion (for example, Sakana AI's Japanese posts).

`source-candidates-2026-11-24-round7.json` rechecks those 30 feeds with their original ids and URLs. The tests for earlier rounds skip ids that appear in round three or round seven.

Validation run #15 passed all 30 rechecked feeds, and they were promoted. The catalog now has 1,292 enabled sources.

## Round eight: video channels and podcasts (2026-11-24)

Video and podcasts were the thinnest part of the catalog (29 video and 14 podcast sources in the reviewed catalog file). Publisher discovery run #9 scanned 69 YouTube channel pages and 30 podcast sites. YouTube channel pages declare their own feed, so the channel feeds came straight from discovery. Validation run #16 checked the 70 candidates in `source-candidates-2026-11-24-round8.json` and promoted 64. The catalog now has 1,356 enabled sources, including 98 video channels and 19 podcasts.

- **Conference talks:** CppCon, GOTO, InfoQ, Strange Loop, NDC, Devoxx, CNCF, PyCon US, Black Hat, DEF CON and Stanford Online.
- **Hardware and consumer technology:** Gamers Nexus, Hardware Unboxed, Jeff Geerling, Level1Techs, TechTechPotato, ServeTheHome, Marques Brownlee, Linus Tech Tips and TechAltar.
- **Programming:** Jon Gjengset, Matt Pocock, Kevin Powell, Jack Herrington, Web Dev Simplified, ArjanCodes, mCoding, anthonywritescode, No Boilerplate, Tsoding, Let's Get Rusty, Dreams of Code, CodeAesthetic, Beyond Fireship and CS50.
- **Game engines and graphics:** Unreal Engine, Unity, The Cherno, Sebastian Lague, javidx9 and Digital Foundry.
- **AI:** Umar Jamil, Sam Witteveen, LangChain, Weights & Biases, No Priors and the AI Engineering Podcast.
- **Security:** John Hammond, LiveOverflow, IppSec, NahamSec, David Bombal and CyberWire Daily.
- **Company channels and other shows:** Microsoft Developer, AWS Developers, Cloudflare, Vercel, Supabase, Docker, a16z, ColdFusion, Signals and Threads, ShopTalk Show and The Cloudcast.

der8auer and Acquired on YouTube were held back because their English could not be confirmed. Four podcast feeds could not be fetched from GitHub's network: Data Engineering Podcast, Python Podcast.__init__, Ruby on Rails Podcast and Front End Happy Hour.

## Technology archive

The **Archive** publication window searches the retained collection by topic, format, source, and publisher. Search results can be ordered by relevance, publication date, or technical highlights. Technical highlights favor engineering and research items with a substantial publisher excerpt and a recognized subject. Curiosity's Popular collection uses its existing opt-in readership counts. For You applies saved interests and source preferences to the selected publication window.

The news desk retains its existing 90-day window. Older English technical articles, research, videos, and podcasts from eligible sources can remain searchable at any age. The archive retains at most 60 older engineering or research entries, 150 older videos, or 400 older podcast episodes per source in addition to recent items. The separate editorial Curiosity library preserves its selected references. Historical backfills do not enter the Watch or Editor agent's new-arrival queue. A new parser revision makes the next due RSS check reprocess the available feed and restores conditional requests on subsequent checks. Podcast feeds are read up to 750 items, within the existing download limit. Feeds that expose only recent items still accumulate coverage over time.

### Discovering technology media

- The weekly pass inside the existing Sunday evening full sweep rotates eight technology queries across English-friendly Apple Podcasts storefronts. If the GitHub Actions secret `YOUTUBE_DATA_API_KEY` is present, the same pass searches for YouTube channels with the official Data API. Each pass makes at most eight searches per directory and considers at most two new candidates per search. Provider failures are isolated from the news sweep.
- The same pass rotates through reviewed publisher pages for new, publisher-declared engineering, research, and technology feeds. The review artifact includes the endpoints and declaring pages.
- Run **Validate candidate sources** with `discover_media` enabled for an on-demand pass. Review the `media-source-review` artifact or the manual workflow's candidate report before copying approved records into the reviewed catalog. Check channel identity, item language, technical relevance, and publisher rights. The next full sweep handles approved sources automatically.
- Search results are used to locate source feeds. The public archive reads metadata from verified publisher RSS or Atom and links directly to the source. It uses publisher-supplied durations where available. It does not archive YouTube Data API responses, fetch transcripts, or download audio or video.
- Historical coverage depends on what each publisher exposes. YouTube channel feeds have a short recent-upload window. A deeper integration using YouTube API results for permanent cross-publisher storage would need a separately approved approach. See the [YouTube Developer Policies](https://developers.google.com/youtube/terms/developer-policies) and [Apple Search API](https://performance-partners.apple.com/search-api).

## Joho no Todai (2026-12-10)

Added on the publisher's request (site feedback from Toru Misaki, Joho no Todai). Pack: `docs/research/source-candidates-2026-12-10-joho-todai.json`; source `joho-todai-en`, English edition only (`https://joho-todai.com/en/rss/`, `require_english`). Review on 2026-12-10: valid RSS with about 20 English stories a day on AI, semiconductors, security advisories, Linux and developer tools, and Japanese technology; articles cite and link primary sources; a published editorial policy covers sourcing, separating analysis from fact, corrections and ad labelling, and allows linking; `robots.txt` permits search-style use (Content-Signal `search=yes`) and forbids only AI training. The Japanese edition (`https://joho-todai.com/rss/`) is not added because the directory is English-first. GitHub's runners fetch the feed at the next sweep; if Cloudflare refuses them, the access-denied policy applies.

## Round 11: science, research institutes and independent engineering (11 December 2026)

Pack: `docs/research/source-candidates-2026-12-11-round11-science.json`, 34 sources, all promoted. Enabled sources: 1,418 → 1,452.

Each feed was opened in a browser before promotion: HTTP status, parseable RSS/Atom, entry count, the newest date, entries from the last 30 days and the hosts its links point to (so `hosts` matches what ingestion accepts). Feeds that redirected were recorded at their final address. All are plain RSS/Atom (`integration: rss`): ingestion keeps the publisher's own headline, date and link, makes no model call and stores no summaries.

- **Science and discovery reporting (18)**: Phys.org Physics and Space, Tech Xplore, Scientific American, The Conversation Science, NASA news releases, ESA Space Science, Knowable Magazine, Nautilus, Physics World, APS Physics Magazine (links resolve through `link.aps.org`), Quanta Magazine (all sections; Quanta Computer Science stays as its own source), Nature, Nature Portfolio Quantum Physics, Science News, ScienceDaily Top Technology and Top Science, Space.com.
- **Universities and institutes (7)**: MIT News Computing and Quantum Computing, Caltech News, UC Berkeley News (links outside the listed Berkeley hosts are skipped), Communications of the ACM, Epoch AI (feed moved to `/atom.xml` since round 3), Spotify Research.
- **arXiv lists (6)**: quant-ph, cs.GR, cs.CY, eess.SY, cs.PF, cs.CE. Research papers are only added, never filtered.
- **Independent engineering writing (3)**: Dan Luu, Fabien Sanglard, Phil Eaton. These and Epoch AI and Spotify Research are Curiosity Card candidates.

Checked and not added: EurekAlert! (`/rss/technology_engineering.xml` 404), CERN (no working feed URL), Science magazine news (entries carry no dates, so ingestion would drop them), ACM Queue (feed retired, HTTP 410), EleutherAI blog (404), Stanford HAI, Stanford Engineering, Cambridge, Imperial, ETH Zurich, EPFL, Mila and Harvard SEAS (no public RSS found), Instagram Engineering (blog moved, last post 2022), Justine Tunney (site moved). Ars Technica Science and MIT Technology Review topic feeds were not opened in this round.

Production keeps the usual guards: a feed that refuses access (HTTP 401/403) from the sweep runner and has never worked is dropped from fetching automatically; rate limits and outages are retried.

## Round 12: curated lists and web research (11 December 2026)

1,748 new candidate feeds in four packs, none already in the catalog (checked by feed URL and by publisher host, and against every earlier pack):

| Pack | Candidates | Where they came from |
|---|---|---|
| `source-candidates-2026-12-11-round12-curated.json` | 415 | kilimchoi/engineering-blogs (company engineering blogs), plenaryapp/awesome-rss-feeds (tech, science, programming, startups, Android, Apple, UX), vishalshar/awesome_ML_AI_RSS_feed, mrtouch93/awesome-security-feed, tuan3w/awesome-tech-rss. Podcasts, video channels, marketing, SEO, lifestyle and psychology feeds were removed by hand. |
| `source-candidates-2026-12-11-round12-web.json` | 118 | Web research in the browser (Feedspot topic rankings for AI, machine learning, cyber security, software engineering, data science, technology, DevOps, semiconductors, quantum computing, space, programming and science), reviewed by hand; tutorial farms and agency blogs left out. |
| `source-candidates-2026-12-11-round12-hn-blogs-1.json` / `-2.json` | 610 + 605 | outcoldman/hackernews-personal-blogs: personal blogs whose posts reached the Hacker News front page. Only feeds with entries in the last 90 days should be promoted from these two packs. |

Validate them from GitHub's runners with the "Validate candidate sources" workflow, which now accepts several packs at once (comma-separated) and allows 60 minutes. Promote the results with `scripts/promote_sources.py`.

**Validation and promotion.** GitHub run 48792189089 (Validate candidate sources, all four packs, 5 min 36 s) found 536 active, 687 quiet and 525 unavailable feeds; 1,040 were English-verified and promotable. Promoted: 624 (enabled sources 1,452 → 2,076), listed in `docs/research/round12-promoted-ids.txt`:
- every active or quiet, English-verified feed from the curated and web packs;
- from the two Hacker News personal-blog packs, only feeds with entries in the last 90 days (299), so dormant personal blogs are not added;
- six feeds were then left out by hand: two hosting companies, two tutorial or agency sites, a travel blog and a design agency.

Two promoted ids were renamed because earlier packs had used them for other URLs: `techradar-news` and `vinted-engineering-blog`. Test: `test_round_twelve_promotes_the_feeds_that_passed_validation`. After the next full sweep, check that the GitHub sweep still finishes inside its budget with about 2,100 sources.

## Round 13 — research papers (2026-12-11)

Added on top of the existing paper sources; no existing query was changed and no paper is filtered out.

- **24 more arXiv lists** (cs.CC, cs.CG, cs.DL, cs.DM, cs.ET, cs.FL, cs.GT, cs.IT, cs.LO, cs.MM, cs.MS, cs.NA, cs.SC, cs.SD, cs.SI, eess.SP, eess.AS, eess.IV, physics.app-ph, cond-mat.mtrl-sci, math.OC, q-bio.QM, physics.comp-ph, astro-ph.IM). Each returned entries when checked. cs.GL and cs.OH were left out (empty).
- **13 Crossref journals**: ACM TOCS, TOSEM, TOPLAS, PACMPL, PVLDB, VLDB Journal, TODS, TOPS, TACO, TOS, TIST, ACM Queue, Nature Computational Science. Each had day-dated journal articles from the last 90 days. IEEE journals on Crossref were left out: their records carry month-only dates, which the reader rightly skips.
- **`openalex-more-venues`**: a third OpenAlex query for 29 conferences not in `openalex-top-venues` (AAAI, IJCAI, EMNLP, NAACL, ICCV, SIGIR, WSDM, RecSys, ICSE, FSE, ASE, ISSTA, ASPLOS, ISCA, MICRO, HPCA, CGO, PPoPP, SC, PODC, HotOS, SoCC, DSN, MobiCom, IMC, NDSS, ICDE, UIST, SIGGRAPH). It covers the last 60 days (776 works when checked), and it is headline-only, so no model-written summaries.
- IEEE Xplore and Semantic Scholar stay off until their API keys are active.

Pack: `docs/research/source-candidates-2026-12-11-round13-papers.json`.

## Round 14 — blogs and labs (2026-12-11), candidates only

- `source-candidates-2026-12-11-round14-blogs.json`: 89 blogs not already in the catalog or any earlier pack: regional engineering blogs (Asia, Europe, India, Latin America), dev-tool blogs (Neon, Prisma, Redis, dbt, Clerk, WorkOS, vLLM and others), 15 newsletters, and Medium engineering publications. A first list of 266 was cut to 89 by URL, host and Medium-publication matching.
- `source-candidates-2026-12-11-round14-labs.json`: Mila, Vector Institute, EPFL and Cambridge. Their news pages don't link a feed, but each has a working RSS feed (checked in a browser). EPFL and Cambridge cover the whole university, so they are `tech_only`.
- Labs left out: MIT CSAIL and Oxford return 403, and Inria shows a bot challenge (access-denied rule). Stanford HAI, ETH Zurich, the Alan Turing Institute and UCL have no feed. Their pages have no machine-readable publish date, and a sitemap `lastmod` is not a publish date, so neither rule-based reader can index them honestly.
- Next: run **Validate candidate sources** with both packs, then promote the active and quiet English feeds.

### Round 14 promotion

Validation run 48801636208 checked 93 candidates: 22 active, 9 quiet and 62 unavailable. All 26 English-verified active and quiet feeds were promoted (ids in `docs/research/round14-promoted-ids.txt`), including Mila, EPFL, Cambridge, Prisma, Redis, dbt, Clerk, WorkOS, PostHog, Resend, Trigger.dev, Import AI and Computer Enhance. Vector Institute returned 403 to GitHub and stays out under the access-denied rule. Five feeds that weren't English-verified were left out: Astral Codex Ten, ChinaTalk, CyberAgent, Groww and Coupang.

### Removed after the 11 December full sweep

Full sweep run 48803980242 checked 2,083 feeds (2,052 healthy) in 18m 38s. Four feeds returned access_denied and were removed under the access-denied rule: Communications of the ACM, Don't Worry About the Vase, The Chip Letter and the Import AI Substack. Import AI is still covered through jack-clark.net. Rate-limited feeds (Netflix and Razorpay on Medium, and others) and Dan Luu's one fetch failure stay in the catalog.

### Paced re-check of rate-limited Medium feeds

In round 14, 20 Medium-hosted feeds were rate-limited (429) because the check reached Medium in a burst. That is not an access denial. The validator now takes `--host-pause` (workflow input `host_pause`): each host is checked one feed at a time, with that many seconds between requests. `source-candidates-2026-12-11-round14-medium-retry.json` holds those 20 feeds for a re-check with `host_pause` set to 20.

Result (run 48838543823, `host_pause=20`, 6m 32s): no feed was rate-limited this time. 14 of 20 passed and were promoted (2 active, 12 quiet; ids in `docs/research/round14-medium-retry-promoted-ids.txt`). Six were left out: Duolingo, The Atlantic and Wealthfront (feed not found), and Flutter, Gusto and Klaviyo (no eligible entries).

### Removed after the 13 December sweep

The 08:00 IST full sweep (run #462, the first with the connection-pool fix) checked 2,039 feeds: 1,984 healthy, none left over, refresh step 8m 15s. Production then listed 16 feeds as refusing access. Eight were removed:
- never fetched and already paused: KDnuggets, ArcticStartup, Dataquest India, DoorDash Engineering, India PIB Technology
- refused in every check for 9 to 12 days: Tech Funding News, RCR Wireless, Horizon3.ai

The other eight stay and are watched:
- healthy in the full sweep, refused only on a later light check: Indian Express Tech, Tech.eu, Electronics Weekly, The Bridge
- refused once after working the day before: Finextra, Gizmochina, IT Brief Australia, IT Brief New Zealand

### Round 16 (13 December): science, journals, universities and curated reading lists

Three candidate packs, deduplicated by feed URL and host against the 2,150 reviewed sources:
- `source-candidates-2026-12-13-round16-curated.json`: hand-picked feeds the catalog was missing: EurekAlert!, CERN, NASA JPL, Universe Today, BBC Science, NPR Science and other science newsrooms; Nature, Science Advances, PNAS, Cell, APS (PRL, PRX, PRX Quantum), PLOS, eLife, bioRxiv and medRxiv journal feeds; university newsrooms (Stanford, Berkeley, Harvard, CMU, Georgia Tech, ETH Zurich, EPFL, Imperial, UCL, NUS, Toronto, Max Planck, IISc, KAIST); research labs; engineering blogs; and regional tech news from Asia and Africa. Most well-known titles were already in the catalog.
- `source-candidates-2026-12-13-round16-lists-1.json` and `-2.json`: English feeds from public, community-maintained lists on GitHub (kilimchoi/engineering-blogs, plenaryapp/awesome-rss-feeds, daveverwer/iOSDevDirectory company and newsletter sections, zer0yu/CyberSecurityRSS, rushter/data-science-blogs, tuan3w/awesome-tech-rss). Reddit, YouTube and podcast entries, and feeds for hosts that refused access in earlier sweeps, were left out.

Feeds from the community lists are promoted only when the check finds recent entries ("active"); quiet ones from those lists are not added, since nobody reviewed them by hand. Curated feeds follow the usual rule (active or quiet).

Result (run 49113177957, 3m 38s, 826 candidates): 96 promoted (2,150 → 2,246 sources; ids in `docs/research/round16-promoted-ids.txt`).
- Curated pack, 30 added: Nature Physics, Nature Biotechnology, Nature Communications, Nature Photonics, Nature Nanotechnology, Nature Energy, Nature Astronomy, Nature Computational Science, npj Quantum Information, Science Advances, PNAS, Cell, PLOS Computational Biology and eLife; Universe Today, NASASpaceflight and Big Think; CMU, Harvard Gazette, UW, Georgia Tech, NUS, Princeton Engineering and MIT CSAIL newsrooms; three arXiv categories (q-bio.NC, astro-ph.EP, physics.optics); Jepsen, Julia and The Old New Thing.
- Community lists, 66 added: only feeds with recent English entries, after removing tutorials, vendor marketing, hosting companies, exploit-database firehoses, small app dev logs and a duplicate Hacker News feed.
- Not added: EurekAlert! (no RSS any more), CERN (no feed at the old address), bioRxiv/medRxiv subject feeds (not found), Stanford Report, NASA JPL, University of Toronto, The Scientist and The Batch (access denied), Imperial, UCL, ETH Zurich, Max Planck, IISc and KAIST (feed not found), BBC Science, NPR Science, PRL, PRX and PRX Quantum (no eligible entries), and 600-odd list feeds that were dead, redirected, quiet or not English.

### Round 17 (14 December): science feed fixes

Round 16 showed why BBC Science, NPR Science, PRL, PRX and PRX Quantum returned "no eligible entries": their feeds link to a different host than the feed itself (www.bbc.co.uk, www.npr.org, link.aps.org), so every entry was discarded. `source-candidates-2026-12-14-round17-science-fixes.json` re-checks them with the article hosts, adds Futurity (university research news, a substitute for newsrooms without RSS), ScienceBlog, SciTechDaily, Smithsonian Science, Nanowerk and Astrobites, and retries a few round 16 feeds at their current addresses. CERN, EurekAlert!, Imperial, UCL and ETH Zurich publish no RSS at present; bioRxiv sits behind a bot challenge, so it is not retried.

Validation run [49121543533](https://github.com/harshgavandit/AI_News_To_Email_Generator/actions/runs/49121543533) checked 20 feeds. Thirteen passed and were promoted (10 active and three quiet), including BBC Science & Environment, NPR Science, Physical Review Letters, Physical Review X and PRX Quantum. The approved IDs are in `docs/research/round17-promoted-ids.txt`. Futurity did not pass the English-language check, and six feeds were unavailable.

Futurity (`futurity-r17`) passed the round 17 check (10 recent entries) but the language detector did not confirm it, so it was held back. A reviewer read the feed: it is an English university-research news service, so it was added on 14 December. Like every promoted article feed it sets `require_english`, so any non-English entry would still be dropped at ingestion.

### Removed after the 13 December evening sweep

The 20:00 IST full sweep (run #477) checked 2,139 feeds: 2,114 healthy, none left over, refresh step 14m 5s. Finextra, Gizmochina, IT Brief Australia, IT Brief New Zealand and Electronics Weekly were healthy again and stay. Indian Express Technology, Tech.eu and The Bridge were refused on the 14:00 light check and again in this full sweep, so they were removed. ThePrint Tech was refused once after working that afternoon and is watched.
