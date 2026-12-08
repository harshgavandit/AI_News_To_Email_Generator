# AI usage in Informa AI

Informa AI helps readers discover technology news, engineering articles, research papers, videos, and podcasts. Use publisher feeds, official APIs, and original metadata first. Display the publisher's headline, attribution, short excerpt where available, and direct link. Use headline-only cards when the source provides no usable excerpt.

## Tasks that run without a model

| Area | How it works |
| --- | --- |
| Discovery and ingestion | Approved sources supply their own metadata. Rules handle language validation, categorization, duplicate detection, relevance, and source health. |
| Feed, Curiosity Cards, research papers, and personalized recommendations | Select and rank stored records with source metadata, topics, dates, publication signals, and reader preferences. |
| Daily and topic briefs, Catch Up, and Tech Radar | Show selected publisher excerpts, original links, and observed timeline changes. Previous AI brief snapshots and cached explanations are excluded from these views. |
| Brief Builder, email, and export | Build from publisher metadata in selection order, with pinned stories first. The legacy email CLI uses original titles and excerpts even for existing digest records. |
| Package and cloud impact checks | Show exact-version OSV matches and provider-reported incident scope with links to the original records. |
| Scheduled alerts and weekly recap | Match saved watch conditions, group coverage, and assemble the recap from the archive. Existing editor review records remain accessible. |
| Listen | Use browser speech synthesis for new material. Previously published audio clips remain playable where available. GitHub Actions no longer generates clips. |

## AI calls that remain

- **Reader questions and comparisons.** Ask Informa, Deep Ask, coverage comparisons, source conversations, and project or technology analysis use cited archive evidence. Article explanations and technical breakdowns require an explicit reader action.
- **Watch drafting.** A reader can ask AI to turn a sentence into editable watch conditions. Scheduled matching uses the confirmed conditions.
- **Optional semantic retrieval.** `NEWS_AI_VECTORS=1` enables bounded embedding batches and semantic queries. The default is keyword search. Feed sweeps and recap jobs receive no OpenAI credential. The hourly site job receives the key only when embeddings are explicitly enabled.
- **Manual live evaluations.** Regular checks use fixtures. Explicit live mode in the evaluation workflow or CLI can spend API credits.

The existing AI budget and usage counters still apply. The OpenAI client may use a fallback model when the provider explicitly rejects the first request and the fallback can help. It does not automatically replay timeouts or server errors that may already have incurred usage.
