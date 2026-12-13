import json

import pytest

from app.sources import BY_ID, DEFAULT_SOURCES, Source, validate_source
from scripts import promote_sources

# Promoted once, then removed when production showed they refuse access (see docs/SOURCE-NETWORK.md).
REMOVED_FOR_ACCESS_DENIED = frozenset({
    "kdnuggets", "arcticstartup", "dataquest-india", "doordash-engineering", "techfundingnews", "rcr-wireless",
    "horizon3-ai-attack-research",
})

PACK = "docs/research/source-candidates-2026-11-21.json"


def moved_urls():
    """Feed addresses corrected after review because the publisher moved them (dated record in docs/research)."""
    with open("docs/research/source-moves-2026-12-03.json", encoding="utf-8") as handle:
        return {row["id"]: row["url"] for row in json.load(handle)}


def load_rows():
    with open(PACK, encoding="utf-8") as handle:
        return json.load(handle)


def test_candidate_pack_is_valid_new_and_english():
    rows = load_rows()
    by_id = {source.id: source.url for source in DEFAULT_SOURCES}
    known_urls = {source.url.rstrip("/") for source in DEFAULT_SOURCES}
    with open("docs/research/source-candidates-2026-11-21-recheck.json", encoding="utf-8") as handle:
        rechecked = {row["id"]: row["url"] for row in json.load(handle)}
    assert len(rows) >= 150
    assert len({row["id"] for row in rows}) == len(rows) and len({row["url"] for row in rows}) == len(rows)
    for row in rows:
        # Either still a candidate, or promoted under the same id (unchanged, or corrected in the recheck pack).
        if row["id"] in by_id:
            assert by_id[row["id"]] in (row["url"], rechecked.get(row["id"]), moved_urls().get(row["id"]))
        else:
            assert row["url"].rstrip("/") not in known_urls
        assert row["language"] == "en" and row["url"].startswith("https://")
        validate_source(Source(**{key: tuple(value) if key in {"hosts", "article_paths"} else value
                                  for key, value in row.items()}))


def test_candidate_pack_covers_each_requested_area():
    rows = load_rows()
    kinds = {row["kind"] for row in rows}
    topics = {row["topic"] for row in rows}
    assert {"news", "engineering", "research", "video", "podcast"} <= kinds
    assert {"ai", "software", "security", "startups", "chips", "industry"} <= topics
    assert sum(row["coverage"] == "release" for row in rows) >= 40
    assert any(row["coverage"] == "preprint" for row in rows)


def test_promotion_adds_only_listed_candidates_and_validates(tmp_path):
    catalog = tmp_path / "catalog.json"
    catalog.write_text("[]", encoding="utf-8")
    rows = load_rows()
    added = promote_sources.promote(PACK, [rows[0]["id"], rows[1]["id"]], catalog=catalog, today="2026-11-21")
    saved = json.loads(catalog.read_text(encoding="utf-8"))
    assert added == [rows[0]["id"], rows[1]["id"]] and len(saved) == 2
    assert all(row["reviewed_at"] == "2026-11-21" and row["require_english"] for row in saved)
    assert promote_sources.promote(PACK, [rows[0]["id"]], catalog=catalog) == []  # Idempotent.
    with pytest.raises(SystemExit):
        promote_sources.promote(PACK, ["not-a-candidate"], catalog=catalog)


def test_language_policy_trusts_review_for_short_title_feeds_only():
    from types import SimpleNamespace
    from scripts.check_source_pack import english_enough, requires_english
    release = SimpleNamespace(coverage="release", kind="engineering")
    blog = SimpleNamespace(coverage="article", kind="engineering")
    video = SimpleNamespace(coverage="publisher", kind="video")
    # Release titles are version numbers, so the review decides; video keeps a loose check.
    assert english_enough(release, 10, 1, 0) and english_enough(release, 10, 0, 3)
    assert english_enough(video, 10, 1, 2) and not english_enough(video, 10, 0, 3)
    # A feed a reviewer confirmed as English passes even when short titles fool detection.
    assert not english_enough(blog, 10, 2, 2) and english_enough(blog, 10, 2, 2, reviewed=True)
    assert english_enough(blog, 20, 13, 1) and not english_enough(blog, 20, 11, 0) and not english_enough(blog, 20, 18, 3)
    assert not requires_english({"coverage": "release", "kind": "engineering"})
    assert not requires_english({"coverage": "publisher", "kind": "video"})
    assert requires_english({"coverage": "reporting", "kind": "news"})


def test_english_only_feeds_keep_undetectable_headlines_but_drop_foreign_ones():
    from app.article_language import is_not_foreign_article
    assert is_not_foreign_article({"title": "Bun 1.3", "description": ""})
    assert is_not_foreign_article({"title": "OpenAI releases a new reasoning model for developers", "description": ""})
    assert not is_not_foreign_article({"title": "Le gouvernement français annonce un nouveau plan pour l'intelligence artificielle",
                                       "description": ""})


def test_recheck_pack_is_valid_and_promoted_unchanged():
    with open("docs/research/source-candidates-2026-11-21-recheck.json", encoding="utf-8") as handle:
        rows = json.load(handle)
    by_id = {source.id: source.url for source in DEFAULT_SOURCES}
    known_urls = {source.url.rstrip("/") for source in DEFAULT_SOURCES}
    assert len(rows) == 50 and len({row["id"] for row in rows}) == 50
    for row in rows:
        if row["id"] in by_id:
            assert by_id[row["id"]] == row["url"]  # Promoted unchanged.
        else:
            assert row["url"].rstrip("/") not in known_urls
        validate_source(Source(**{key: tuple(value) if key in {"hosts", "article_paths"} else value
                                  for key, value in row.items()}))


def test_promoted_release_and_video_sources_do_not_filter_by_detected_language():
    from app.sources import BY_ID
    assert not BY_ID["release-oven-sh-bun"].require_english and not BY_ID["yt-openai"].require_english
    assert BY_ID["engadget"].require_english and BY_ID["engadget"].reviewed_at


def test_a_working_feed_without_recent_posts_is_quiet_and_promotable():
    from scripts.check_source_pack import PROMOTABLE, feed_status
    assert feed_status({"available": True}, recent=[]) == "quiet"
    assert feed_status({"available": True}, recent=[{}]) == "active"
    assert feed_status({"available": False, "error": "feed_not_found"}, recent=[]) == "unavailable"
    assert {"active", "quiet"} == PROMOTABLE


def test_second_wave_pack_is_new_valid_and_never_reproposes():
    with open("docs/research/source-candidates-2026-11-21b.json", encoding="utf-8") as handle:
        wave = json.load(handle)
    earlier = load_rows()
    with open("docs/research/source-candidates-2026-11-21-recheck.json", encoding="utf-8") as handle:
        earlier += json.load(handle)
    tried = {row["id"] for row in earlier} | {row["url"].rstrip("/") for row in earlier}
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    known_urls = {source.url.rstrip("/") for source in DEFAULT_SOURCES}
    assert len(wave) >= 150
    assert len({row["id"] for row in wave}) == len(wave) and len({row["url"] for row in wave}) == len(wave)
    retried = retried_in_round_nine()
    for row in wave:
        assert row["id"] not in tried and row["url"].rstrip("/") not in tried
        # Once promoted, a candidate keeps its id and URL; anything else must be new.
        # Round nine retried a few with corrected URLs.
        assert row["id"] in retried or promoted.get(row["id"], row["url"]) == row["url"]
        if row["id"] not in promoted:
            assert row["url"].rstrip("/") not in known_urls
        assert row["language"] == "en" and row["url"].startswith("https://")
        validate_source(Source(**{key: tuple(value) if key in {"hosts", "article_paths"} else value
                                  for key, value in row.items()}))
    coverage = {row["coverage"] for row in wave}
    assert {"release", "status", "advisory", "reporting", "publisher"} <= coverage
    assert {"ai", "software", "security", "chips", "startups", "outages"} <= {row["topic"] for row in wave}


def test_global_pack_2026_11_22_is_valid_and_its_checked_feeds_are_promoted():
    with open("docs/research/source-candidates-2026-11-22-global.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    assert len({row["id"] for row in pack}) == len(pack) and len({row["url"] for row in pack}) == len(pack)
    for row in pack:
        assert row["language"] == "en" and row["url"].startswith("https://")
        validate_source(Source(**{key: tuple(value) if key in {"hosts", "article_paths"} else value
                                  for key, value in row.items()}))
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    checked = {"game-developer", "gamesindustry-biz", "eighty-level", "graphics-programming-weekly", "josh-comeau",
               "overreacted", "tkdodo", "addy-osmani", "css-tricks", "posthog-blog", "vespa-blog",
               # Validation run #6 (active or quiet, English confirmed).
               "tailwind-blog", "tigerbeetle-blog", "snowflake-engineering", "motherduck-blog", "nextjs-blog",
               "dagster-blog", "hotstar-tech", "railway-blog", "airtable-engineering", "trivago-tech", "semiwiki",
               "unity-blog", "plausible-blog", "cookpad-sourcediving", "dream11-engineering", "high-scalability",
               "klarna-engineering", "vite-blog"}
    # Feed addresses repaired after production checks on November 23 (see docs/LAUNCH.md).
    repaired = {"graphics-programming-weekly": "https://www.jendrikillner.com/index.xml",
                "hotstar-tech": "https://medium.com/feed/hotstar",
                "cookpad-sourcediving": "https://medium.com/feed/sourcediving",
                "dream11-engineering": "https://medium.com/feed/dream11-tech-blog",
                "klarna-engineering": "https://medium.com/feed/klarna-engineering"}
    # DoorDash was removed on November 23: it denies automated access (HTTP 403) from production.
    assert "doordash-blog" not in promoted
    for row in pack:
        assert (row["id"] in checked - REMOVED_FOR_ACCESS_DENIED) == (row["id"] in promoted), row["id"]
        if row["id"] in promoted:
            assert promoted[row["id"]] == repaired.get(row["id"], row["url"])


def test_discovered_pack_2026_11_23_promotes_exactly_the_validated_feeds():
    with open("docs/research/source-candidates-2026-11-23-discovered.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    validated = {"remix-blog", "arize-blog", "mistral-news", "eurogamer-tech", "e2b-blog", "stripe-dev-blog", "tinybird-blog",
                 "zed-blog", "materialize-blog", "phonepe-engineering", "linear-now", "encore-blog", "netlify-blog",
                 "shreya-shankar"}
    for row in pack:
        assert (row["id"] in validated - REMOVED_FOR_ACCESS_DENIED) == (row["id"] in promoted), row["id"]
        if row["id"] in promoted:
            assert promoted[row["id"]] == row["url"]


def test_round_one_pack_2026_11_23_promotes_exactly_the_validated_feeds():
    with open("docs/research/source-candidates-2026-11-23-round1.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    # Validation run #8: active or quiet with English confirmed.
    validated = set("""engineer-s-codex,shrivu-shankar,transactional-alex-miller,circleci-blog,django-weblog,ee-times-asia,ruby-on-rails-blog,sans-internet-storm-center,sitepoint,influxdata-blog,singlestore-blog,duolingo-blog,metadata-murat-demirbas,o-reilly-radar,allegro-tech-blog,data-science-at-microsoft,all-things-distributed,coding-horror,myntra-engineering,strava-engineering,sean-goedecke,twilio-blog,drew-breunig,hellofresh-tech,ing-tech-blog,whatnot-engineering,daniel-lemire,techtrends-kenya,marc-brooker,monday-com-engineering,philipp-schmid,teads-engineering,the-hindu-businessline-info-tech,tech-world-with-milan,angular-blog,val-town-blog,wix-engineering,adevinta-tech-blog,answer-ai,asos-tech-blog,back-market-engineering,bbc-product-technology,bumble-tech,disney-streaming-technology,fasterthanli-me,guardian-engineering,joel-on-software,miro-engineering,olx-engineering,riskified-technology,square-developer-blog,squarespace-engineering,tokopedia-engineering,traveloka-engineering,trendforce-news,udemy-engineering,vue-js-blog""".split(","))
    assert len(validated) == 57
    retried = retried_in_round_three()
    for row in pack:
        if row["id"] in retried:
            continue  # Judged by the round three check below.
        assert (row["id"] in validated - REMOVED_FOR_ACCESS_DENIED) == (row["id"] in promoted), row["id"]
        if row["id"] in promoted:
            assert promoted[row["id"]] == row["url"]


def test_round_two_pack_2026_11_24_promotes_exactly_the_validated_feeds():
    with open("docs/research/source-candidates-2026-11-24-round2.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    # Validation run #9: active or quiet with English confirmed.
    validated = set("""crunchy-data-blog,release-coredns-coredns,release-lightning-ai-pytorch-lightning,release-longhorn-longhorn,release-redpanda-data-redpanda,databricks-blog,ettelecom,percona-blog,release-anchore-grype,release-anchore-syft,release-appwrite-appwrite,release-cloudflare-workerd,release-confident-ai-deepeval,release-dagster-io-dagster,release-elixir-lang-elixir,release-getsentry-sentry,release-grafana-mimir,release-honojs-hono,release-invoke-ai-invokeai,release-langchain-ai-langchainjs,release-meilisearch-meilisearch,release-open-policy-agent-opa,release-pingcap-tidb,release-rollup-rollup,release-semgrep-semgrep,release-sqlalchemy-sqlalchemy,release-strapi-strapi,release-sveltejs-kit,release-tikv-tikv,release-trufflesecurity-trufflehog,release-vitessio-vitess,release-webpack-webpack,release-zaproxy-zaproxy,xe-iaso,devclass,datadog-security-labs,drew-devault,jessie-frazelle,release-apache-doris,release-apache-hudi,release-apache-tvm,release-expressjs-express,release-hashicorp-packer,release-kedacore-keda,release-knative-serving,release-osquery-osquery,release-ossf-scorecard,release-questdb-questdb,the-information,itwire,release-bevyengine-bevy,release-celery-celery,release-crowdsecurity-crowdsec,release-gleam-lang-gleam,release-google-osv-scanner,release-huggingface-tokenizers,release-jestjs-jest,release-ml-explore-mlx-lm,release-onnx-onnx,release-payloadcms-payload,release-vercel-turborepo,release-goharbor-harbor,release-grafana-k6,release-kubernetes-sigs-cluster-api,release-kubernetes-sigs-karpenter,release-nextcloud-server,release-open-telemetry-opentelemetry-python,release-rancher-rancher,release-storybookjs-storybook,release-wazuh-wazuh,atlassian-engineering,eli-bendersky,release-huggingface-huggingface-hub,release-python-poetry-poetry,release-wandb-wandb,release-zenml-io-zenml,ken-shirriff,release-crossplane-crossplane,release-fastify-fastify,release-gohugoio-hugo,release-grafana-tempo,release-immich-app-immich,release-julialang-julia,release-mintplex-labs-anything-llm,release-prettier-prettier,release-risingwavelabs-risingwave,release-cockroachdb-cockroach,release-cypress-io-cypress,release-directus-directus,release-hoppscotch-hoppscotch,release-mattermost-mattermost,release-nodejs-node,release-nrwl-nx,release-prefecthq-prefect,release-timescale-timescaledb,release-authelia-authelia,release-pnpm-pnpm,release-keycloak-keycloak,release-pocketbase-pocketbase,release-surrealdb-surrealdb,release-swc-project-swc,release-tailscale-tailscale,bartosz-ciechanowski,brandur-leach,python-insider,release-airbytehq-airbyte,release-automatic1111-stable-diffusion-webui,release-calcom-cal-com,release-encode-httpx,release-evanw-esbuild,release-explodinggradients-ragas,release-facebook-react-native,release-gitleaks-gitleaks,release-godotengine-godot,release-helix-editor-helix,release-jetbrains-kotlin,release-kubernetes-ingress-nginx,release-lancedb-lancedb,release-lm-sys-fastchat,release-neondatabase-neon,release-oobabooga-text-generation-webui,release-ory-kratos,release-pallets-flask,release-prisma-prisma,release-psf-requests,release-typesense-typesense,russ-cox,soundcloud-backstage,the-korea-herald-tech,without-boats""".split(","))
    assert len(validated) == 130
    retried = retried_in_round_three()
    for row in pack:
        if row["id"] in retried:
            continue  # Judged by the round three check below.
        assert (row["id"] in validated - REMOVED_FOR_ACCESS_DENIED) == (row["id"] in promoted), row["id"]
        if row["id"] in promoted:
            assert promoted[row["id"]] == row["url"]


def retried_in_round_three():
    """Ids from earlier rounds that were checked again later: transient failures in round
    three, and feeds held back only by language detection in round seven (2026-11-24)."""
    ids = set()
    for name in ("round3", "round7"):
        with open(f"docs/research/source-candidates-2026-11-24-{name}.json", encoding="utf-8") as handle:
            ids |= {row["id"] for row in json.load(handle)}
    return ids | retried_in_round_nine()


def retried_in_round_nine():
    """Ids from earlier rounds proposed again in round nine (real-world engineering, 2026-11-24) or
    later, sometimes with a corrected feed URL. The later round's own test decides whether they were promoted."""
    with open("docs/research/source-candidates-2026-11-24-round9-real-world.json", encoding="utf-8") as handle:
        return {row["id"] for row in json.load(handle)} | retried_in_round_ten()


def retried_in_round_ten():
    """Indian engineering blogs re-checked in round ten with feed URLs that moved (Swiggy, Zepto) or recovered (Groww)."""
    with open("docs/research/source-candidates-2026-11-24-round10-india.json", encoding="utf-8") as handle:
        return {row["id"] for row in json.load(handle)} | retried_in_round_eleven()


def retried_in_round_eleven():
    """Round eleven (science and research, 2026-12-11) re-checked Dan Luu and Epoch AI; Epoch's feed moved to /atom.xml."""
    with open("docs/research/source-candidates-2026-12-11-round11-science.json", encoding="utf-8") as handle:
        return {row["id"] for row in json.load(handle)}


def test_round_three_pack_2026_11_24_promotes_exactly_the_validated_feeds():
    with open("docs/research/source-candidates-2026-11-24-round3.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    # Validation run #10: active or quiet with English confirmed (retries keep their id and URL).
    validated = set("""blablacar-tech,nyt-open,zerodha-tech,9to5linux,analytics-vidhya,cio-dive,linuxiac,canary-media,postman-blog,omg-ubuntu,bolt-labs,quintoandar-tech,thumbtack-engineering,wise-engineering,cio-com,ibm-research-blog,hubspot-product-blog,finextra,cleantechnica,appleinsider,daring-fireball,doctolib-engineering,six-colors,brex-engineering,coursera-engineering,ft-product-technology,ifood-engineering,intuit-engineering,khan-academy-engineering,mercado-libre-tech,sharechat-techbyte,vimeo-engineering""".split(","))
    assert len(validated) == 32
    retried = retried_in_round_nine()
    for row in pack:
        if row["id"] in retried:
            continue  # Judged by the round nine check below.
        assert (row["id"] in validated - REMOVED_FOR_ACCESS_DENIED) == (row["id"] in promoted), row["id"]
        if row["id"] in promoted:
            assert promoted[row["id"]] == row["url"]


def test_round_four_pack_2026_11_24_promotes_exactly_the_validated_feeds():
    with open("docs/research/source-candidates-2026-11-24-round4.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    # Validation run #11 (feeds found by publisher discovery run #4): active or quiet, English confirmed.
    validated = set("""jack-vanlightly,risc-v-international-news,arcticstartup,auth0-blog,it-brief-australia,it-brief-new-zealand,maddyness-uk,rappler-technology,sambanova-blog,surfing-complexity,tech-in-africa,vox-technology,writer-blog,mashable-tech,pcmag,qodo-blog,isovalent-blog,the-developing-dev,gitguardian-blog,pcworld,forbes-innovation,cilium-blog,gunnar-morling,istio-blog,voyage-ai-blog,digital-trends,politico-europe-technology,sierra-blog,elevenlabs-blog,theelec,tom-s-guide,chainguard-unchained,horizon3-ai-attack-research,euronews-next,increment""".split(","))
    assert len(validated) == 35
    retried = retried_in_round_three()
    for row in pack:
        if row["id"] in retried:
            continue  # Judged by the round seven check below.
        assert (row["id"] in validated - REMOVED_FOR_ACCESS_DENIED) == (row["id"] in promoted), row["id"]
        if row["id"] in promoted:
            assert promoted[row["id"]] == row["url"]


def test_round_five_pack_2026_11_24_promotes_exactly_the_validated_feeds():
    with open("docs/research/source-candidates-2026-11-24-round5.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    # Validation run #12 (feeds from publisher discovery runs #5 to #7): active or quiet, English confirmed.
    validated = set("""andrej-karpathy,buildkite-blog,digital-news-asia,elixir-blog,linux-kernel-releases,transformer-circuits,apache-software-foundation-news,cloud-native-now,dremio-blog,eclipse-foundation-news,electronics-for-you,emerging-europe,hackread,mariadb-foundation,meta-newsroom,new-scientist-technology,petri,popular-science-technology,propakistani,proton-blog,ruby-news,salesforce-news,singularity-hub,spacelift-blog,teslarati,the-logic,tor-project-blog,windows-latest,wordpress-news,zero-day-initiative-blog,ably-blog,coder-blog,tigris-blog,zuplo-blog,access-now,apollo-graphql-blog,sanity-blog,droid-life,element-blog,mux-blog,siliconera,the-diff,the-recursive,evil-martians-chronicles,metr,mobilesyrup,duckduckgo-spread-privacy,intercom-blog,kent-c-dodds,laion-blog,nomic-ai-blog,all-about-circuits,arn-australia,bgr,builder-io-blog,depot-blog,gsmarena,idownloadblog,kde-blogs,kotaku,liliputing,macworld,make-wordpress-core,newcomer,ovhcloud-blog,slashgear,france-24-technology,hothardware,daily-blog,the-drive-tech,businessworld-technology,city-am-technology,foojay,kitguru,sap-news-center,storagereview,techzim,android-headlines,spring-blog,centre-for-the-governance-of-ai,ghacks,gizmochina,quarkus-blog,live-science-technology,ibm-newsroom,khronos-group-news,vlad-mihalcea,android-central,edge-ai-and-vision-alliance,pc-gamer,popular-mechanics-technology,spring-security-advisories,cult-of-mac,nutanix-dev,new-atlas-technology,reddit-inc-news,symfony-blog,futurism,cisco-blogs,cloudinary-blog,rock-paper-shotgun,ghost-blog,margins,the-quint-tech-and-auto,total-typescript,trunk-blog""".split(","))
    assert len(validated) == 106
    retried = retried_in_round_three()
    for row in pack:
        if row["id"] in retried:
            continue  # Judged by the round seven check below.
        assert (row["id"] in validated - REMOVED_FOR_ACCESS_DENIED) == (row["id"] in promoted), row["id"]
        if row["id"] in promoted:
            assert promoted[row["id"]] == row["url"]


def test_catalog_can_grow_past_a_thousand_reviewed_sources():
    import json as _json
    from pathlib import Path
    from app.sources import load_source_pack
    rows = _json.loads(Path("app/source_catalog.json").read_text(encoding="utf-8"))
    assert len(rows) > 1000 and len(load_source_pack("app/source_catalog.json")) == len(rows)


def test_round_six_pack_2026_11_24_promotes_exactly_the_validated_feeds():
    with open("docs/research/source-candidates-2026-11-24-round6.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    # Validation run #13 (feeds from publisher discovery run #8): active or quiet, English confirmed.
    validated = set("""ben-kuhn,express-computer,asterisk,tahawultech,rakyll,yoshua-wuyts,construction-physics,techguide-australia,ciol,dataquest-india,digitimes-asia,deccan-chronicle-technology,dave-cheney,kalzumeus,materialized-view,nick-craver,writing-an-os-in-rust""".split(","))
    assert len(validated) == 17
    for row in pack:
        assert (row["id"] in validated - REMOVED_FOR_ACCESS_DENIED) == (row["id"] in promoted), row["id"]
        if row["id"] in promoted:
            assert promoted[row["id"]] == row["url"]

def test_reviewed_english_list_names_held_back_candidates_only():
    from scripts.check_source_pack import reviewed_english
    with open("docs/research/english-reviewed.json", encoding="utf-8") as handle:
        rows = json.load(handle)
    assert all(row["note"] and row["reviewed_at"] for row in rows)
    with open("docs/research/source-candidates-2026-11-24-round7.json", encoding="utf-8") as handle:
        round_seven = {row["id"]: row for row in json.load(handle)}
    assert reviewed_english() <= set(round_seven)
    # Everything else in round seven is a release feed, which takes its language from review.
    assert all(row["coverage"] == "release" for ident, row in round_seven.items() if ident not in reviewed_english())


def test_round_seven_pack_2026_11_24_promotes_every_rechecked_feed():
    with open("docs/research/source-candidates-2026-11-24-round7.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    # Validation run #15: all 30 feeds held back by language detection passed the revised check.
    assert len(pack) == 30
    for row in pack:
        assert promoted.get(row["id"]) == row["url"], row["id"]


def test_round_eight_pack_2026_11_24_promotes_exactly_the_validated_feeds():
    with open("docs/research/source-candidates-2026-11-24-round8.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    # Validation run #16 (video channels and podcasts from discovery run #9).
    validated = set("""sebastian-lague,pycon-us,anthonywritescode,arjancodes,aws-developers,coldfusion,ippsec,jeff-geerling,langchain-on-youtube,servethehome-on-youtube,marques-brownlee,sam-witteveen,shoptalk-show,stanford-online,black-hat,cncf-on-youtube,ndc-conferences,unity-on-youtube,unreal-engine-on-youtube,def-con,digital-foundry-on-youtube,gamers-nexus,goto-conferences,hardware-unboxed,let-s-get-rusty,level1techs,techtechpotato,tsoding-daily,vercel-on-youtube,dreams-of-code,infoq-on-youtube,javidx9,no-boilerplate,cyberwire-daily,the-cloudcast,ai-engineering-podcast,john-hammond,matt-pocock,no-priors,techaltar,the-cherno,weights-biases-on-youtube,cs50,david-bombal,web-dev-simplified,a16z-on-youtube,cloudflare-on-youtube,linus-tech-tips,nahamsec,cppcon,liveoverflow,microsoft-developer,devoxx,docker-on-youtube,kevin-powell,supabase-on-youtube,beyond-fireship,codeaesthetic,jack-herrington,jon-gjengset,mcoding,signals-and-threads,strange-loop-conference,umar-jamil""".split(","))
    assert len(validated) == 64
    for row in pack:
        assert (row["id"] in validated - REMOVED_FOR_ACCESS_DENIED) == (row["id"] in promoted), row["id"]
        if row["id"] in promoted:
            assert promoted[row["id"]] == row["url"]
            assert row["kind"] in {"video", "podcast"}


def test_round_nine_real_world_pack_promotes_exactly_the_validated_feeds():
    with open("docs/research/source-candidates-2026-11-24-round9-real-world.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    promoted = {source.id: source.url for source in DEFAULT_SOURCES}
    # Local validation (scripts.check_source_pack): active or quiet with English confirmed. Monzo's
    # feed stopped in 2019 and was dropped; incident.io and Nubank URLs were corrected for a re-check.
    validated = set("""github-availability,cloudflare-postmortems,doordash-engineering,heroku-engineering,zendesk-engineering,faire-craft,skyscanner-engineering,adyen-tech,deliveroo-engineering,mercari-engineering,cred-engineering""".split(","))
    assert len(validated) == 11
    assert all(row["collection"] == "Real-world engineering" and row["kind"] == "engineering" for row in pack)
    retried = retried_in_round_ten()
    for row in pack:
        if row["id"] in retried:
            continue  # Re-checked with a corrected feed URL in round ten.
        assert (row["id"] in validated - REMOVED_FOR_ACCESS_DENIED) == (row["id"] in promoted), row["id"]
        if row["id"] in promoted:
            assert promoted[row["id"]] in (row["url"], moved_urls().get(row["id"]))


def test_round_ten_india_pack_promotes_the_browser_checked_feeds():
    with open("docs/research/source-candidates-2026-11-24-round10-india.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    promoted = {source.id: source for source in DEFAULT_SOURCES}
    # Checked in a browser on 2026-11-24: each feed returned English engineering posts from November 2026.
    validated = {"swiggy-bytes", "zepto-engineering", "groww-engineering"}
    assert {row["id"] for row in pack} == validated
    for row in pack:
        source = promoted[row["id"]]
        assert source.url == row["url"] and source.region == "India" and source.kind == "engineering"
        assert source.require_english and source.enabled


def test_recorded_moves_match_the_catalog():
    current = {source.id: source.url for source in DEFAULT_SOURCES}
    for ident, url in moved_urls().items():
        assert current[ident] == url, ident


def test_science_and_research_pack_2026_12_11_is_promoted_without_duplicates():
    """Round 11: science reporting, universities, research institutes, arXiv lists and independent
    engineering writing. Each feed was opened in a browser on 11 December (status, parseable
    entries, recent dates and the hosts its links use) before promotion."""
    from app import curiosity

    with open("docs/research/source-candidates-2026-12-11-round11-science.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    assert len(pack) == 34
    by_id = {source.id: source for source in DEFAULT_SOURCES}
    removed = {"cacm"}  # Denied access in the 11 December full sweep.
    for row in pack:
        if row["id"] in removed:
            assert row["id"] not in by_id
            continue
        source = by_id[row["id"]]
        assert source.enabled and source.url == row["url"] and source.language == "en"
        assert source.integration == "rss", "plain feeds only: no model calls at ingestion"
    others = [source.url.rstrip("/") for source in DEFAULT_SOURCES if source.id not in {row["id"] for row in pack}]
    assert not {row["url"].rstrip("/") for row in pack} & set(others), "no feed is fetched twice"
    # Research and engineering feeds from this round can surface as Curiosity Cards.
    candidates = set(curiosity._candidate_sources())
    assert {"dan-luu", "fabien-sanglard", "phil-eaton", "epoch-ai", "spotify-research"} <= candidates
    # Science magazines are reporting; they appear in the news feed, not as engineering cards.
    assert "scientific-american" not in candidates


def test_round_twelve_promotes_the_feeds_that_passed_validation():
    """Round 12 (2026-12-11): 1,748 candidates checked by GitHub run 48792189089. Promoted: every
    active or quiet, English-verified feed from the curated and web packs, and only the active ones
    (entries in the last 90 days) from the two Hacker News personal-blog packs; six hosting,
    tutorial and travel feeds were then left out by hand."""
    with open("docs/research/round12-promoted-ids.txt", encoding="utf-8") as handle:
        promoted_ids = [line.strip() for line in handle if line.strip()]
    packs = {}
    for name in ("curated", "web", "hn-blogs-1", "hn-blogs-2"):
        with open(f"docs/research/source-candidates-2026-12-11-round12-{name}.json", encoding="utf-8") as handle:
            for row in json.load(handle):
                packs[row["id"]] = row
    by_id = {source.id: source for source in DEFAULT_SOURCES}
    assert len(promoted_ids) == len(set(promoted_ids)) == 624
    for ident in promoted_ids:
        source = by_id[ident]
        assert source.enabled and source.url == packs[ident]["url"] and source.integration == "rss"
    left_out = {"rosehosting", "hostinger", "thecrazyprogrammer", "toptal", "shielddigitaldesign", "digitalnomadder-micro"}
    assert not left_out & by_id.keys()
    # Nothing else from round 12 reached the catalog, and no new feed duplicates an existing one.
    assert {ident for ident in packs if ident in by_id} == set(promoted_ids)
    others = {source.url.rstrip("/") for source in DEFAULT_SOURCES if source.id not in packs}
    assert not {packs[ident]["url"].rstrip("/") for ident in promoted_ids} & others


def test_round_fourteen_promotes_only_the_english_feeds_that_passed_validation():
    """Run 48801636208: 22 active and 9 quiet of 93; 26 English-verified. Vector Institute returned 403 and stays out."""
    from pathlib import Path

    ids = Path("docs/research/round14-promoted-ids.txt").read_text().split()
    assert len(ids) == len(set(ids)) == 26
    packs = [json.loads(Path(f"docs/research/source-candidates-2026-12-11-round14-{name}.json").read_text())
             for name in ("blogs", "labs")]
    rows = {row["id"]: row for pack in packs for row in pack}
    for ident in ids:
        assert BY_ID[ident].enabled and BY_ID[ident].url == rows[ident]["url"], ident
    for ident in ("vector-institute", "astralcodexten", "chinatalk", "coupang-engineering", "neon", "addyo"):
        assert ident not in BY_ID, ident
    # The paced Medium re-check later promoted 14 more rows from the same blogs pack.
    retried = set(Path("docs/research/round14-medium-retry-promoted-ids.txt").read_text().split())
    assert {ident for ident in rows if ident in BY_ID} == set(ids) | retried


def test_host_pause_checks_one_feed_per_host_at_a_time(monkeypatch, tmp_path):
    """Medium rate-limits bursts; --host-pause checks its feeds one by one with a gap between them."""
    import sys
    import threading
    from scripts import check_source_pack

    rows = [{"id": f"pace-{n}", "group": f"pace-{n}", "label": f"Pace {n}", "url": f"https://medium.com/feed/pace-{n}",
             "hosts": ["medium.com"], "kind": "engineering", "topic": "software", "coverage": "article",
             "format": "blog", "language": "en"} for n in range(4)]
    pack = tmp_path / "pack.json"
    pack.write_text(json.dumps(rows), encoding="utf-8")
    lock, active, peak, pauses = threading.Lock(), [0], [0], []

    def read_feed(source):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        with lock:
            active[0] -= 1
        return [], {"available": True}

    monkeypatch.setattr(check_source_pack, "read_feed", read_feed)
    monkeypatch.setattr(check_source_pack.time, "sleep", pauses.append)
    report = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["check", str(pack), "--report", str(report), "--host-pause", "20"])
    check_source_pack.main()
    results = json.loads(report.read_text())["results"]
    assert [row["status"] for row in results] == ["quiet"] * 4
    assert peak[0] == 1 and pauses == [20.0] * 4


def test_paced_medium_retry_promotes_the_fourteen_feeds_that_answered():
    """Run 48838543823 (host_pause=20): 2 active and 12 quiet of 20. Six were not found or had no entries."""
    from pathlib import Path

    ids = Path("docs/research/round14-medium-retry-promoted-ids.txt").read_text().split()
    assert len(ids) == len(set(ids)) == 14
    rows = {row["id"]: row for row in
            json.loads(Path("docs/research/source-candidates-2026-12-11-round14-medium-retry.json").read_text())}
    for ident in ids:
        assert BY_ID[ident].enabled and BY_ID[ident].url == rows[ident]["url"], ident
    for ident in ("duolingo", "flutter", "gusto-engineering", "klaviyo-engineering", "the-atlantic-engineering",
                  "wealthfront-engineering"):
        assert ident not in BY_ID, ident


def test_round_sixteen_promotes_the_reviewed_feeds_that_passed_validation():
    """Round 16 (2026-12-13): 826 candidates checked by GitHub run 49113177957. Promoted: curated
    science, journal, university and engineering feeds that worked, and only active English feeds
    from the community lists, after leaving out tutorials, vendor marketing and hosting blogs."""
    with open("docs/research/round16-promoted-ids.txt", encoding="utf-8") as handle:
        promoted_ids = [line.strip() for line in handle if line.strip()]
    packs = {}
    for name in ("curated", "lists-1", "lists-2"):
        with open(f"docs/research/source-candidates-2026-12-13-round16-{name}.json", encoding="utf-8") as handle:
            for row in json.load(handle):
                packs[row["id"]] = row
    by_id = {source.id: source for source in DEFAULT_SOURCES}
    assert len(promoted_ids) == len(set(promoted_ids)) == 96
    for ident in promoted_ids:
        source = by_id[ident]
        assert source.enabled and source.url == packs[ident]["url"] and source.integration == "rss"
        assert source.require_english
    left_out = {"hacker-news-2", "lifehacker", "toptal", "hostinger", "rosehosting", "kali-linux-tutorials",
                "threatcluster-ransomware", "vulners-com-rss-feed", "inc-com"}
    assert not left_out & by_id.keys()
    others = {source.url.rstrip("/") for source in DEFAULT_SOURCES if source.id not in packs}
    assert not {packs[ident]["url"].rstrip("/") for ident in promoted_ids} & others


def test_round_seventeen_promotes_the_science_feeds_with_article_hosts():
    """Round 17 (2026-12-14), run 49121543533: science feeds whose entries link to another host pass once the
    article hosts are listed. Futurity was added after a manual language review."""
    with open("docs/research/round17-promoted-ids.txt", encoding="utf-8") as handle:
        promoted_ids = [line.strip() for line in handle if line.strip()]
    with open("docs/research/source-candidates-2026-12-14-round17-science-fixes.json", encoding="utf-8") as handle:
        pack = {row["id"]: row for row in json.load(handle)}
    by_id = {source.id: source for source in DEFAULT_SOURCES}
    assert len(promoted_ids) == len(set(promoted_ids)) == 14 and "futurity-r17" in promoted_ids
    for ident in promoted_ids:
        source = by_id[ident]
        assert source.url == pack[ident]["url"] and set(source.hosts) == set(pack[ident]["hosts"]), ident
        assert source.require_english, ident
    assert {"bbc.co.uk", "bbc.com"} <= set(by_id["bbc-science-environment-r17"].hosts)
    assert {"journals.aps.org"} <= set(by_id["physical-review-letters-r17"].hosts)
    assert not {"astrobites-r17", "the-daily-wtf-r17", "krasia-r17"} & by_id.keys()
