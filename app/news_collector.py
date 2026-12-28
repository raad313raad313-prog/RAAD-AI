
"""
RAAD AI - Advanced News Intelligence Collector

Features:
- RSS and Atom support
- XML encoding and declaration recovery
- Direct feeds and Google News fallback feeds
- Concurrent source collection
- Article validation
- Duplicate detection
- Publication date normalization
- Per-source error isolation
- Deterministic source reporting
"""

import re
import html
import httpx
import logging
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote, urlsplit, urlunsplit, parse_qsl, urlencode

from app.news_sources import get_active_sources


# =================================================
# CONFIGURATION
# =================================================

TIMEOUT = 20
MAX_WORKERS = 10
MAX_RESPONSE_SIZE = 8 * 1024 * 1024

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; RAAD-AI-NewsBot/3.0; "
        "+https://raad-ai-gkin.onrender.com)"
    ),
    "Accept": (
        "application/rss+xml, application/atom+xml, "
        "application/xml, text/xml, application/json, */*"
    ),
    "Accept-Language": "en-US,en;q=0.9,ps;q=0.8,fa;q=0.7",
}

LOGGER = logging.getLogger("raad_ai.news")


# =================================================
# FALLBACK NEWS SEARCHES
# =================================================

FALLBACK_QUERIES = {
    "tolonews": "site:tolonews.com",
    "ariana_news": "site:ariananews.af",
    "pajhwok": "site:pajhwok.com",
    "etilaatroz": "site:8am.media",
}


def get_fallback_feeds(source):
    """
    Generate Google News RSS fallback feeds
    for selected publishers.
    """

    source_id = source.get("id")
    query = FALLBACK_QUERIES.get(source_id)

    feeds = []

    if query:
        feeds.append(
            "https://news.google.com/rss/search?q="
            + quote(query)
            + "&hl=en-US&gl=US&ceid=US:en"
        )

    # Optional fallback URLs configured in registry.
    for url in source.get("fallback_feed_urls", []):
        if url and url not in feeds:
            feeds.append(url)

    return feeds


# =================================================
# TEXT CLEANING
# =================================================

def clean_text(value):
    """Remove HTML and normalize article text."""

    if value is None:
        return ""

    value = html.unescape(str(value))

    value = re.sub(
        r"<script\b.*?</script>",
        " ",
        value,
        flags=re.I | re.S,
    )

    value = re.sub(
        r"<style\b.*?</style>",
        " ",
        value,
        flags=re.I | re.S,
    )

    value = re.sub(
        r"<!--.*?-->",
        " ",
        value,
        flags=re.S,
    )

    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


# =================================================
# DATE PARSING
# =================================================

def parse_date(value):
    """Convert common RSS and Atom dates to UTC ISO format."""

    if not value:
        return None

    value = str(value).strip()

    try:
        date = parsedate_to_datetime(value)

        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)

        return date.astimezone(timezone.utc).isoformat()

    except (TypeError, ValueError, OverflowError):
        pass

    try:
        normalized = value.replace("Z", "+00:00")

        date = datetime.fromisoformat(normalized)

        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)

        return date.astimezone(timezone.utc).isoformat()

    except (TypeError, ValueError, OverflowError):
        return None


# =================================================
# XML HELPERS
# =================================================

def local_name(tag):
    """Return XML tag name without namespace."""

    if not isinstance(tag, str):
        return ""

    return tag.split("}")[-1].split(":")[-1].lower()


def clean_xml_content(content):
    """
    Recover common XML issues:
    - UTF-8 BOM
    - Whitespace before XML declaration
    - Text before XML document
    - XML declaration on second line
    """

    if isinstance(content, bytes):
        content = content.decode(
            "utf-8-sig",
            errors="replace",
        )

    content = content.lstrip("\ufeff")

    # Find the first actual XML document element.
    patterns = [
        r"<\?xml\b",
        r"<rss\b",
        r"<feed\b",
        r"<rdf:RDF\b",
    ]

    positions = []

    for pattern in patterns:
        match = re.search(
            pattern,
            content,
            flags=re.I,
        )

        if match:
            positions.append(match.start())

    if positions:
        content = content[min(positions):]

    return content.strip()


def get_tag(element, names):
    """Find first matching element text."""

    for child in element.iter():

        if local_name(child.tag) not in names:
            continue

        if child.text and child.text.strip():
            return child.text.strip()

    return None


def get_article_link(item):
    """Extract article URL from RSS or Atom."""

    # Prefer Atom alternate links and RSS text links.
    for child in item:

        if local_name(child.tag) != "link":
            continue

        href = child.attrib.get("href")
        rel = child.attrib.get("rel", "alternate")

        if href and rel in ("alternate", ""):
            return href.strip()

        if child.text and child.text.strip():
            return child.text.strip()

    # Atom fallback.
    for child in item.iter():

        if local_name(child.tag) != "link":
            continue

        href = child.attrib.get("href")

        if href:
            return href.strip()

    return None


def get_entry_description(entry):
    """Extract a useful description without using the title."""

    preferred_names = (
        "description",
        "summary",
        "encoded",
        "content",
    )

    for name in preferred_names:

        value = get_tag(entry, {name})

        if value:
            return value

    return ""


def get_entry_date(entry):
    """Extract the first available publication date."""

    date_names = (
        "published",
        "pubdate",
        "updated",
        "date",
        "issued",
        "created",
    )

    for name in date_names:

        value = get_tag(entry, {name})

        if value:
            parsed = parse_date(value)

            if parsed:
                return parsed

    return None


# =================================================
# URL VALIDATION AND NORMALIZATION
# =================================================

def valid_article_url(url):
    """Allow only normal HTTP and HTTPS article URLs."""

    if not url:
        return False

    try:
        parsed = urlsplit(url.strip())

        return (
            parsed.scheme.lower() in ("http", "https")
            and bool(parsed.netloc)
            and not parsed.username
            and not parsed.password
        )

    except Exception:
        return False


def normalize_url(url):
    """Normalize URL for duplicate detection."""

    try:
        parsed = urlsplit(url.strip())

        ignored_parameters = {
            "utm_source",
            "utm_medium",
            "utm_campaign",
            "utm_term",
            "utm_content",
            "fbclid",
            "gclid",
        }

        query = [
            (key, value)
            for key, value in parse_qsl(
                parsed.query,
                keep_blank_values=True,
            )
            if key.lower() not in ignored_parameters
        ]

        normalized = urlunsplit((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            urlencode(query),
            "",
        ))

        return normalized

    except Exception:
        return url.strip().rstrip("/").lower()


# =================================================
# FEED PARSER
# =================================================

def parse_feed(xml_content, source, feed_type="direct"):
    """Parse RSS or Atom into normalized articles."""

    xml_content = clean_xml_content(xml_content)

    try:
        root = ET.fromstring(xml_content)

    except ET.ParseError as error:
        raise ValueError(
            f"Invalid XML feed: {str(error)[:200]}"
        )

    entries = [
        element
        for element in root.iter()
        if local_name(element.tag) in ("item", "entry")
    ]

    articles = []

    for entry in entries:

        title = clean_text(
            get_tag(entry, {"title"})
        )

        link = get_article_link(entry)

        description = clean_text(
            get_entry_description(entry)
        )

        published_at = get_entry_date(entry)

        if not title or not link:
            continue

        if not valid_article_url(link):
            continue

        # Identify Google News links honestly.
        host = urlsplit(link).netloc.lower()

        is_aggregator = (
            host == "news.google.com"
            or host.endswith(".news.google.com")
        )

        articles.append({
            "source_id": source["id"],
            "source_name": source["name"],
            "region": source["region"],
            "languages": list(source["languages"]),
            "title": title,
            "description": description[:2000],
            "url": link,
            "published_at": published_at,
            "collected_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "feed_type": feed_type,
            "is_aggregator_link": is_aggregator,
        })

    return articles


# =================================================
# FETCH FEED
# =================================================

def fetch_feed_url(feed_url, source, feed_type="direct"):
    """Download and parse one RSS/Atom feed."""

    with httpx.Client(
        timeout=TIMEOUT,
        headers=HEADERS,
        follow_redirects=True,
    ) as client:

        with client.stream("GET", feed_url) as response:

            response.raise_for_status()

            content_length = response.headers.get(
                "content-length"
            )

            if content_length:
                try:
                    if int(content_length) > MAX_RESPONSE_SIZE:
                        raise ValueError(
                            "Feed response exceeds size limit."
                        )
                except ValueError as error:
                    if "exceeds size limit" in str(error):
                        raise

            content = bytearray()

            for chunk in response.iter_bytes():

                content.extend(chunk)

                if len(content) > MAX_RESPONSE_SIZE:
                    raise ValueError(
                        "Feed response exceeds size limit."
                    )

        articles = parse_feed(
            bytes(content),
            source,
            feed_type=feed_type,
        )

        if not articles:
            raise ValueError(
                "Feed returned no valid articles."
            )

        return articles


# =================================================
# FETCH SOURCE
# =================================================

def fetch_source(source):
    """
    Try direct feed first.
    If it fails, try configured fallback feeds.
    """

    feed_url = source.get("feed_url")

    errors = []

    if feed_url:

        try:
            articles = fetch_feed_url(
                feed_url,
                source,
                feed_type="direct",
            )

            return {
                "source": source["name"],
                "status": "success",
                "count": len(articles),
                "articles": articles,
                "error": None,
                "feed_used": "direct",
            }

        except Exception as error:

            errors.append(
                "Direct feed: " + str(error)[:200]
            )

    else:
        errors.append("No direct feed configured.")

    # Try fallback feeds.
    for fallback_url in get_fallback_feeds(source):

        try:

            articles = fetch_feed_url(
                fallback_url,
                source,
                feed_type="fallback",
            )

            return {
                "source": source["name"],
                "status": "success",
                "count": len(articles),
                "articles": articles,
                "error": None,
                "feed_used": "fallback",
            }

        except Exception as error:

            errors.append(
                "Fallback feed: " + str(error)[:200]
            )

    return {
        "source": source["name"],
        "status": "failed",
        "count": 0,
        "articles": [],
        "error": " | ".join(errors)[:1000],
        "feed_used": None,
    }


# =================================================
# DEDUPLICATION
# =================================================

def deduplicate_articles(articles):
    """Remove duplicate article URLs."""

    unique = []
    seen = set()

    for article in articles:

        url = article.get("url", "")

        normalized = normalize_url(url)

        if not normalized or normalized in seen:
            continue

        seen.add(normalized)
        unique.append(article)

    return unique


# =================================================
# COLLECT ALL NEWS
# =================================================

def collect_news(limit_per_source=20):
    """
    Collect news from all active sources.

    A failed publisher does not stop other sources.
    """

    try:
        limit_per_source = max(
            1,
            min(int(limit_per_source), 100),
        )

    except (TypeError, ValueError):
        limit_per_source = 20

    sources = get_active_sources()

    all_articles = []
    results_by_id = {}

    if not sources:
        return {
            "total": 0,
            "sources_checked": 0,
            "sources": [],
            "articles": [],
            "collected_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

    # Fetch feeds concurrently.
    with ThreadPoolExecutor(
        max_workers=min(MAX_WORKERS, len(sources))
    ) as executor:

        futures = {
            executor.submit(fetch_source, source): source
            for source in sources
        }

        for future in as_completed(futures):

            source = futures[future]

            try:
                result = future.result()

            except Exception as error:

                LOGGER.exception(
                    "Unexpected source failure: %s",
                    source["name"],
                )

                result = {
                    "source": source["name"],
                    "status": "failed",
                    "count": 0,
                    "articles": [],
                    "error": str(error)[:500],
                    "feed_used": None,
                }

            source_id = source["id"]

            results_by_id[source_id] = result

            articles = result.get(
                "articles", []
            )[:limit_per_source]

            all_articles.extend(articles)

    # Keep source output in registry order.
    source_results = []

    for source in sources:

        result = results_by_id.get(source["id"])

        if not result:
            continue

        source_results.append({
            "source": result["source"],
            "status": result["status"],
            "count": len(
                result.get("articles", [])[:limit_per_source]
            ),
            "error": result.get("error"),
            "feed_used": result.get("feed_used"),
        })

    # Remove duplicates.
    unique_articles = deduplicate_articles(
        all_articles
    )

    # Newest publication date first.
    # Unknown dates remain at the bottom.
    unique_articles.sort(
        key=lambda article: (
            article.get("published_at") is not None,
            article.get("published_at") or "",
        ),
        reverse=True,
    )

    return {
        "total": len(unique_articles),
        "sources_checked": len(source_results),
        "sources": source_results,
        "articles": unique_articles,
        "collected_at": datetime.now(
            timezone.utc
        ).isoformat(),
    }