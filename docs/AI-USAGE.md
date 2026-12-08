# Where Informa AI uses AI (8 December 2026)

Informa AI is a discovery platform: it finds the latest news, engineering posts, articles and papers and sends
readers to the original publisher. It does not rewrite or summarize articles. Feeds, APIs, the publisher's own
metadata and rule-based processing come first; a model is called only where it adds clear value.

## No model calls

| Feature | What readers see now | Before |
| --- | --- | --- |
| Brief Builder (personal brief, email, export) | The publisher's excerpt (or the headline alone), in rule-based selection order with pins first | A model summarized every story and a second call ranked them; 60 briefs a day limit |
| Curiosity Cards (fresh discoveries) | The publisher's excerpt; saved cards from before show the excerpt too | Up to 40 model summaries per snapshot build |
| Brief "Why it matters" | The rule-based note quoting the publisher (`front_page.why_it_matters`) | A model wrote three lines per brief story (`app/brief_notes.py`, removed) |
| Daily research page (`/api/intelligence/daily`) | The publisher-evidence edition of the 24-hour brief | A model wrote a briefing every hour |
| Development update explanations | Written only when a reader asks | Two pre-written per hourly run |
| Editor agent and weekly editor recap | Off; the weekly recap is assembled by rules from stored coverage | A model reviewed the archive hourly and drafted the recap |
| Watch alerts (scheduled) | Matched by the watch's own phrases (keyword mode) | A model judged each candidate story |
| Narrated brief | The AI voice reads the headline, the publisher's first sentence and the publisher | A model rewrote each story as a host script first |
| New paper sources (OpenAlex top venues, Hugging Face Daily Papers, IEEE Xplore) | Headline and metadata only | n/a |

The "Reading style" and "Reader perspective" brief options and the story drawer's "Create AI brief" button were
removed, because nothing is rewritten any more.

## Where AI remains

- **Questions readers ask**: Ask, Deep Ask, Research Desk analysis (compare, explain, technology, project, catch-up
  summary) and story questions. Each runs only when a reader asks, answers from cited source evidence, and stays
  inside the daily spend ceiling (`ai_usage`).
- **Creating a watch from a sentence**: one small call when a reader writes a watch in plain language.
- **Narration voice**: text-to-speech for new brief stories (capped per run and per day; clips are reused).
- **Search index**: small embedding batches that power semantic search and semantic watches; lexical search
  works without them.

A test (`tests/test_research.py::test_hourly_job_makes_no_model_calls_beyond_the_search_index`) fails if the
hourly job starts calling a model again.
