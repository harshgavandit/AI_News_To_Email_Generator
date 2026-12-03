"""Bounded first-party metadata ingestion for the technology archive."""

import asyncio
from datetime import UTC, datetime, timedelta
from functools import partial
import hashlib
import json
import os
import re
from urllib.parse import quote, urlencode, urlsplit
from xml.etree import ElementTree

import httpx

from app.article_language import is_english_article, is_not_foreign_article
from app.article_metadata import metadata_for, public_link
from app.news import canonical_url, fetch_with_deadline, http_failure
from app.sanitation import sanitize_story_excerpt, sanitize_text
from app.scholarly import DOI

RESEARCH_TYPES = {"article", "preprint", "conference-paper"}
SEC_FORMS = {"8-K", "10-K", "10-Q", "6-K", "20-F", "S-1", "F-1", "424B4"}
STACK_OVERFLOW_TAGS = ("python", "typescript", "postgresql", "kubernetes")
TECH_TOOLS = re.compile(
    r"developer|programming|software|repository|code |coding|database|cloud|kubernetes|testing|agent|observability|devops|analysis",
    re.I,
)
RELEASE_TAG = re.compile(r"[\w.()+@/-]{1,100}", re.ASCII)


def query_url(url, **params):
    return url + ("&" if "?" in url else "?") + urlencode(params)


def json_payload(fetch, url, key=""):
    return json.loads(
        fetch(url, headers={"Authorization": f"Bearer {key}"}) if key else fetch(url)
    )


def records(payload, *keys):
    for key in keys:
        if not isinstance(payload, dict) or key not in payload:
            raise ValueError("Unexpected response structure")
        payload = payload[key]
    if not isinstance(payload, list) or any(
        not isinstance(item, dict) for item in payload
    ):
        raise ValueError("Unexpected provider record format")
    return payload


def safe_url(source, url):
    if not public_link(url):
        return ""
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    return canonical_url(url) if host in source.hosts else ""


def date_value(value):
    if type(value) is int:
        return datetime.fromtimestamp(value, UTC)
    if not isinstance(value, str) or not value:
        raise ValueError("Missing publication date")
    value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def entry(
    source,
    now,
    *,
    title,
    url,
    date,
    description="",
    category="",
    author="",
    publisher="",
    tags=(),
    precision="",
    duration=None,
    english=False,
    references=(),
    author_url="",
):
    title = sanitize_text(title, 500)
    url = safe_url(source, url)
    published = date_value(date)
    if not url or not title or published > now or published.year < 1990:
        return None
    excerpt = (
        ""
        if source.headline_only
        else sanitize_story_excerpt(
            description, source.group, title, video_fallback=False
        )
    )
    row = {
        "id": hashlib.sha256(url.encode()).hexdigest()[:20],
        "title": title,
        "url": url,
        "published_at": published.isoformat(),
        "description": excerpt,
        "source_id": source.id,
        "source": source.group,
        "publisher": sanitize_text(publisher, 120) or source.label,
        "kind": source.kind,
        "category": sanitize_text(category, 100) or source.collection,
    }
    # Declared English still cannot overrule a confidently foreign item.
    if not (is_not_foreign_article(row) if english else is_english_article(row)):
        return None
    return {
        **row,
        **metadata_for(
            {
                "author": author,
                "author_url": author_url,
                "tags": tags,
                "duration_seconds": duration,
                "references": references,
                "publication_date_precision": precision,
            }
        ),
    }


def recorded_talks(source, now, body):
    xml = body.decode("utf-8-sig")
    if not xml or re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", xml, re.I):
        raise ValueError("Invalid conference document")
    root = ElementTree.fromstring(xml)
    if root.tag != "schedule":
        raise ValueError("Unexpected conference document")
    year = source.id.removeprefix("fosdem-")
    items = []
    for event in root.iter("event"):
        if event.findtext("language") not in {"en", "eng", "en-us", "en-gb"}:
            continue
        slug = event.findtext("slug", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,180}", slug):
            continue
        media = [link.attrib.get("href", "") for link in event.findall("links/link")]
        if not any(
            public_link(url)
            and urlsplit(url).hostname == "video.fosdem.org"
            and urlsplit(url).path.startswith(f"/{year}/")
            and urlsplit(url).path.endswith((".webm", ".mp4"))
            for url in media
        ):
            continue
        timing = event.findtext("duration", "")
        duration = (
            (int(timing[:2]) * 3600 + int(timing[3:]) * 60)
            if re.fullmatch(r"\d\d:[0-5]\d", timing)
            else None
        )
        track = event.findtext("track", "") or "Conference talk"
        try:
            row = entry(
                source,
                now,
                title=event.findtext("title"),
                url=f"https://archive.fosdem.org/{year}/schedule/event/{slug}/",
                date=event.findtext("date"),
                description=event.findtext("abstract", ""),
                author=", ".join(
                    person.text or "" for person in event.findall("persons/person")[:6]
                ),
                category=track,
                tags=[track, f"FOSDEM {year}"],
                duration=duration,
                english=True,
            )
        except (ValueError, TypeError, OverflowError):
            continue
        if row:
            items.append(row)
    return items


def read_conference(source, now, validators, fetch):
    if validators is None:
        return recorded_talks(source, now, fetch(source.url)), None
    result = asyncio.run(fetch_with_deadline(source.url, validators))
    if result.body is None:
        return [], {"unchanged": True}
    saved = {
        "resource_url": result.url,
        "etag": result.etag,
        "last_modified": result.last_modified,
    }
    return recorded_talks(source, now, result.body), {
        "validators": saved
    } if result.etag or result.last_modified else None


def paper_url(doi, fallback):
    if isinstance(doi, str):
        ident = doi.removeprefix("https://doi.org/").lower()
        if DOI.fullmatch(ident):
            return "https://doi.org/" + ident
    return fallback


def read_openalex(source, now, fetch):
    start = (now.date() - timedelta(days=21)).isoformat()
    url = query_url(
        source.url,
        filter=f"language:en,primary_topic.field.id:17,from_publication_date:{start},"
        f"to_publication_date:{now.date()},type:article|preprint|conference-paper",
        sort="publication_date:desc",
        **{"per-page": 50},
        select="id,doi,display_name,publication_date,language,type,primary_topic,primary_location,authorships",
    )
    for item in records(
        json_payload(fetch, url, os.getenv("OPENALEX_API_KEY", "")), "results"
    ):
        if item.get("language") != "en" or item.get("type") not in RESEARCH_TYPES:
            continue
        venue = ((item.get("primary_location") or {}).get("source") or {}).get(
            "display_name"
        )
        topic = (item.get("primary_topic") or {}).get("display_name")
        authors = [
            sanitize_text((person.get("author") or {}).get("display_name"), 80)
            for person in (item.get("authorships") or [])[:5]
            if isinstance(person, dict)
        ]
        yield dict(
            title=item.get("display_name"),
            date=item.get("publication_date"),
            precision="day",
            url=paper_url(item.get("doi"), item.get("id")),
            publisher=venue,
            english=True,
            author=", ".join(filter(None, authors)),
            category=item["type"],
            tags=[topic, venue],
        )


def read_dblp(source, now, fetch):
    query = """PREFIX dblp: <https://dblp.org/rdf/schema#>
    PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
    SELECT ?paper ?title ?year ?doi ?venue WHERE {
      VALUES (?stream ?venue) {
        (<https://dblp.org/streams/conf/sosp> "ACM SOSP")
        (<https://dblp.org/streams/conf/osdi> "USENIX OSDI")
        (<https://dblp.org/streams/conf/nsdi> "USENIX NSDI")
      }
      ?paper dblp:publishedInStream ?stream; dblp:title ?title; dblp:yearOfPublication ?year.
      FILTER(?year >= "%d"^^xsd:gYear)
      OPTIONAL { ?paper dblp:doi ?doi }
    } ORDER BY DESC(?year) ?paper LIMIT 50""" % (now.year - 2)
    body = fetch(query_url(source.url, query=query, format="json"))
    if body.lstrip().lower().startswith((b"<!doctype html", b"<html")):
        raise PermissionError("Provider did not return its public metadata")
    for item in records(json.loads(body), "results", "bindings"):
        year = item.get("year", {}).get("value", "")
        if (
            not re.fullmatch(r"20\d\d", year)
            or not now.year - 2 <= int(year) <= now.year
        ):
            continue
        venue = item.get("venue", {}).get("value")
        yield dict(
            title=item.get("title", {}).get("value"),
            date=f"{year}-01-01",
            precision="year",
            url=paper_url(
                item.get("doi", {}).get("value"), item.get("paper", {}).get("value")
            ),
            publisher=venue,
            category="Systems research",
            tags=[venue],
        )


def read_ietf(source, now, fetch):
    url = query_url(
        source.url,
        type="draft",
        **{"time__gte": (now - timedelta(days=14)).date().isoformat()},
        limit=60,
        format="json",
    )
    for item in records(json_payload(fetch, url), "objects"):
        name, revision = item.get("name", ""), item.get("rev", "")
        if not re.fullmatch(r"draft-[a-z0-9-]{1,150}", name) or not re.fullmatch(
            r"\d{2,3}", revision
        ):
            continue
        yield dict(
            title=item.get("title"),
            date=item.get("time"),
            url=f"https://datatracker.ietf.org/doc/{name}/{revision}/",
            description=item.get("abstract"),
            english=True,
            category=f"IETF Internet-Draft · rev {revision}",
            tags=["Internet-Draft", name],
        )


def read_hub(source, now, fetch):
    url = query_url(source.url, sort="createdAt", direction=-1, limit=15)
    is_dataset = urlsplit(source.url).path.endswith("/datasets")
    label = "Dataset" if is_dataset else "Model"
    for item in records(json_payload(fetch, url, os.getenv("HF_TOKEN", ""))):
        name = item.get("id", "")
        if (
            item.get("private") is not False
            or item.get("disabled")
            or item.get("gated")
            or not re.fullmatch(r"[\w.-]+/[\w.-]+", name, re.ASCII)
        ):
            continue
        tags = [tag for tag in item.get("tags", []) if isinstance(tag, str)]
        if any(tag.startswith("language:") for tag in tags) and not any(
            tag == "language:en" for tag in tags
        ):
            continue
        license_tag = next(
            (
                tag.removeprefix("license:")
                for tag in tags
                if tag.startswith("license:")
            ),
            "",
        )
        owner, _, short_name = name.partition("/")
        route = "datasets/" if is_dataset else ""
        yield dict(
            title=f"{label} release: {short_name}",
            date=item.get("createdAt"),
            url=f"https://huggingface.co/{route}{name}",
            author=owner,
            publisher=f"{owner} on Hugging Face",
            description=f"Stated license: {license_tag}." if license_tag else "",
            category=f"Hugging Face {label}",
            tags=[label, *([license_tag] if license_tag else []), *tags[:8]],
            english=True,
        )


def read_mcp(source, now, fetch):
    url = query_url(
        source.url,
        version="latest",
        limit=60,
        updated_since=(now - timedelta(days=7)).isoformat(),
    )
    for item in records(json_payload(fetch, url), "servers"):
        server = item.get("server") or {}
        meta = (item.get("_meta") or {}).get(
            "io.modelcontextprotocol.registry/official"
        ) or {}
        name, version = server.get("name", ""), server.get("version", "")
        desc = sanitize_text(server.get("description"), 400)
        if (
            meta.get("status") != "active"
            or not meta.get("isLatest")
            or not re.fullmatch(r"[\w.-]+/[\w.-]+", name, re.ASCII)
            or not re.fullmatch(r"[\w.+-]{1,100}", version, re.ASCII)
            or not TECH_TOOLS.search(f"{name} {desc}")
        ):
            continue
        url = f"{source.url}/{quote(name, safe='')}/versions/{quote(version, safe='')}"
        repository = (server.get("repository") or {}).get("url")
        yield dict(
            title=f"{server.get('title') or name} · {version}",
            url=url,
            date=meta.get("publishedAt"),
            description=desc,
            category="MCP server release",
            tags=["MCP", version],
            english=True,
            references=[{"url": repository, "label": "Project repository"}]
            if public_link(repository)
            else [],
        )


def read_sec(source, now, fetch):
    payload = json.loads(
        fetch(
            source.url,
            headers={"User-Agent": "InformaAI/1.1 (+https://getinformdaily.com/)"},
        )
    )
    recent = payload.get("filings", {}).get("recent", {})
    fields = ("accessionNumber", "filingDate", "form", "primaryDocument")
    if any(not isinstance(recent.get(key), list) for key in fields):
        raise ValueError("Invalid SEC filings response")
    match = re.fullmatch(r"/submissions/CIK(\d{10})\.json", urlsplit(source.url).path)
    if not match:
        raise ValueError("Unexpected SEC issuer")
    cik = int(match[1])
    company = source.label.partition(" · ")[0]
    for accession, date, form, document in zip(*(recent[key][:125] for key in fields)):
        if (
            form in SEC_FORMS
            and re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,140}", document)
        ):
            yield dict(
                title=f"{company} files Form {form}",
                date=date,
                precision="day",
                category=f"SEC Form {form}",
                url=f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{document}",
                tags=["SEC filing", form, company],
                english=True,
            )


def read_eu(source, now, fetch):
    dates = " ".join(
        f'"{now.date() - timedelta(days=days)}"^^xsd:date' for days in range(15)
    )
    query = (
        """PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
    PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
    SELECT DISTINCT ?celex ?date ?title WHERE {
      VALUES ?date { %s }
      ?work cdm:work_date_document ?date; cdm:resource_legal_id_celex ?celex.
      FILTER(STRSTARTS(STR(?celex), "3") || STRSTARTS(STR(?celex), "5"))
      ?expression cdm:expression_belongs_to_work ?work;
       cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/ENG>;
       cdm:expression_title ?title.
      FILTER(REGEX(STR(?title), "artificial intelligence|semiconductor|cybersecurity|digital markets|digital services|data act", "i"))
    } ORDER BY DESC(?date) LIMIT 40"""
        % dates
    )
    url = query_url(source.url, query=query, format="application/sparql-results+json")
    for item in records(json_payload(fetch, url), "results", "bindings"):
        celex = item.get("celex", {}).get("value", "")
        if not re.fullmatch(r"[35]\d{4}[A-Z]{1,3}\d{4}(?:\(\d{2}\))?", celex):
            continue
        yield dict(
            title=item.get("title", {}).get("value"),
            date=item.get("date", {}).get("value"),
            url=f"https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:{celex}",
            category="EU legal act" if celex[0] == "3" else "EU preparatory document",
            tags=["EU policy", celex],
            precision="day",
            english=True,
        )


def stack_rows(source, now, fetch):
    params = {
        "pagesize": 30,
        "sort": "votes",
        "order": "desc",
        "min": 1,
        "fromdate": int((now - timedelta(days=45)).timestamp()),
    }
    # The tagged parameter requires every tag. Use one rotating review topic per sweep.
    if source.id == "stack-stackoverflow":
        params["tagged"] = STACK_OVERFLOW_TAGS[
            (now.toordinal() * 2 + now.hour // 12) % len(STACK_OVERFLOW_TAGS)
        ]
    # The bounded public lookup needs no key. Stack Exchange app keys belong in
    # query strings, where HTTP client logging can expose them.
    payload = json_payload(fetch, query_url(source.url, **params))
    backoff = payload.get("backoff", 0)
    retry = (
        86400
        if payload.get("quota_remaining") == 0
        else min(backoff, 86400)
        if type(backoff) is int and backoff > 0
        else 0
    )
    return records(payload, "items"), retry


def question(item):
    if not item.get("is_answered"):
        return None
    owner = item.get("owner") or {}
    tags = item.get("tags") or []
    return dict(
        title=item.get("title"),
        date=item.get("creation_date"),
        url=item.get("link"),
        category="Engineering Q&A",
        author=owner.get("display_name"),
        author_url=owner.get("link"),
        tags=[*tags, item.get("content_license")],
    )


# Repositories that moved, mapped to the path their stored release links use. GitHub permanently
# redirects the old path, so those links still open the release, and keeping them stops a move
# from storing every release a second time under a new link.
MOVED_REPOSITORIES = {"/react/react/": "/facebook/react/"}


def github_releases(source, now, fetch):
    for item in records(
        json_payload(fetch, source.url, os.getenv("INFORMA_GITHUB_RELEASE_TOKEN", ""))
    ):
        tag = item.get("tag_name", "")
        if (
            item.get("draft")
            or item.get("prerelease")
            or not RELEASE_TAG.fullmatch(tag)
        ):
            continue
        url = item.get("html_url", "")
        for moved, stored in MOVED_REPOSITORIES.items():
            if isinstance(url, str) and url.startswith("https://github.com" + moved):
                url = "https://github.com" + stored + url.removeprefix("https://github.com" + moved)
        if not urlsplit(url).path.startswith(source.article_paths):
            continue
        yield dict(
            title=f"{source.label} {tag}",
            date=item.get("published_at"),
            url=url,
            category="Stable release",
            tags=["Software release", tag],
            english=True,
        )


ADAPTERS = {
    "ietf-api": read_ietf,
    "openalex-api": read_openalex,
    "dblp-api": read_dblp,
    "hugging-face-api": read_hub,
    "mcp-registry-api": read_mcp,
    "sec-api": read_sec,
    "eur-lex-api": read_eu,
    "github-releases-api": github_releases,
}


def read_provider(source, fetch, *, validators=None, now=None):
    now = now or datetime.now(UTC)
    status = dict(source.public(), available=False, count=0)
    try:
        extras = {}
        if source.integration == "fosdem-api":
            items, extras = read_conference(source, now, validators, fetch)
        else:
            if source.integration == "stack-exchange-api":
                rows, retry = stack_rows(source, now, fetch)
                extras = (
                    {"retry_after": retry, "rate_limit_host": "api.stackexchange.com"}
                    if retry
                    else {}
                )
                candidates = map(question, rows)
            else:
                candidates = ADAPTERS[source.integration](source, now, fetch)
            items = []
            make_entry = partial(entry, source, now)
            for candidate in candidates:
                if candidate:
                    try:
                        if row := make_entry(**candidate):
                            items.append(row)
                    except (ValueError, TypeError, OverflowError):
                        continue
        unique = {item["id"]: item for item in items}
        return list(unique.values()), dict(
            status, available=True, count=len(unique), **(extras or {})
        )
    except httpx.HTTPStatusError as error:
        return [], {**status, **http_failure(error)}
    except PermissionError:
        return [], dict(status, error="access_denied")
    except (httpx.HTTPError, TimeoutError):
        return [], dict(status, error="upstream_unavailable")
    except (
        ElementTree.ParseError,
        ValueError,
        TypeError,
        AttributeError,
        KeyError,
        OSError,
    ):
        return [], dict(status, error="invalid_metadata")
