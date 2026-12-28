
"""
RAAD AI - Advanced News Collector
RSS and Atom collection with XML recovery,
fallback feeds, concurrency and deduplication.
"""

import re
import html
import httpx
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

from app.news_sources import get_active_sources


TIMEOUT = 20
MAX_WORKERS = 10

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; RAAD-AI-NewsBot/2.0; "
        "+https://raad-ai-gkin.onrender.com)"
    ),
    "Accept": (
        "application/rss+xml, application/atom+xml, "
        "application/xml, text/xml, */*"
    ),
    "Accept-Language": "en-US,en;q=0.9,ps;q=0.8,fa;q=0.7",
}


# -------------------------------------------------
# TEXT CLEANING
# -------------------------------------------------

def clean_text(value):
    if not value:
        return ""

    value = html.unescape(str(value))

    value = re.sub(
        r"<script.*?</script>",
        "",
        value,
        flags=re.I | re.S,
    )

    value = re.sub(
        r"<style.*?</style>",
        "",
        value,
        flags=re.I | re.S,
    )

    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


# -------------------------------------------------
# DATE PARSING
# -------------------------------------------------

def parse_date(value):
    if not value:
        return None

    value = str(value).strip()

    try:
        date = parsedate_to_datetime(value)

        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)

        return date.astimezone(timezone.utc).isoformat()

    except Exception:
        pass

    try:
        date = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)

        return date.astimezone(timezone.utc).isoformat()

    except Exception:
        return None


# -------------------------------------------------
# XML HELPERS
# -------------------------------------------------

def local_name(tag):
    """Return XML tag without namespace."""
    if not isinstance(tag, str):
        return ""

    return tag.split("}")[-1].split(":")[-1].lower()


def get_tag(element, names):
    """Find the first matching XML text field."""

    for child in element.iter():

        if local_name(child.tag) not in names:
            continue

        if child.text and child.text.strip():
            return child.text.strip()

    return None


def clean_xml_content(content):
    """
    Recover XML documents that contain BOM,
    whitespace or unwanted text before XML declaration.
    """

    if isinstance(content, bytes):

        content = content.decode(
            "utf-8-sig",
            errors="replace",
        )

    content = content.lstrip("\ufeff \t\r\n")

    # Remove invalid text before the first XML element.
    first_tag = content.find("<")

    if first_tag > 0:
        content = content[first_tag:]

    return content.strip()


def get_article_link(item):
    """Extract RSS or Atom article URL."""

    for child in item:

        tag = local_name(child.tag)

        if tag != "link":
            continue

        href = child.attrib.get("href")
        rel = child.attrib.get("rel", "alternate")

        if href and rel in ("alternate", ""):
            return href.strip()

        if child.text and child.text.strip():
            return child.text.strip()

    # Atom fallback
    for child in item.iter():

        if local_name(child.tag) != "link":
            continue

        href = child.attrib.get("href")

        if href:
            return href.strip()

    return None


# -------------------------------------------------
# FEED PARSER
# -------------------------------------------------

def parse_feed(xml_content, source):

    xml_content = clean_xml_content(xml_content)

    try:
        root = ET.fromstring(xml_content)

    except ET.ParseError as error:
        raise ValueError(
            f"Invalid RSS/XML response: {str(error)[:200]}"
        )

    articles = []

    entries = [
        element
        for element in root.iter()
        if local_name(element.tag) in ("item", "entry")
    ]

    for entry in entries:

        title = get_tag(entry, {"title"})

        link = get_article_link(entry)

        description = get_tag(
            entry,
            {
                "description",
                "summary",
                "encoded",
                "content",
            },
        )

        published = get_tag(
            entry,
            {
                "pubdate",
                "published",
                "updated",
                "date",
                "issued",
            },
        )

        title = clean_text(title)
        description = clean_text(description)

        if not title or not link:
            continue

        if not link.startswith(("https://", "http://")):
            continue

        articles.append({
            "source_id": source["id"],
            "source_name": source["name"],
            "region": source["region"],
            "languages": source["languages"],
            "title": title,
            "description": description[:2000],
            "url": link,
            "published_at": parse_date(published),
            "collected_at": datetime.now(
                timezone.utc
            ).isoformat(),
        })

    return articles


# -------------------------------------------------
# FALLBACK FEEDS
# -------------------------------------------------

def get_fallback_feeds(source):
    """
    Provide Google News RSS fallback for selected
    Afghan publishers when their direct feed fails.
    """

    source_id = source.get("id")

    fallbacks = {

        "tolonews": (
            "https://news.google.com/rss/search?"
            "q=site%3Atolonews.com&hl=en-US&gl=US&ceid=US%3Aen"
        ),

        "ariana_news": (
            "https://news.google.com/rss/search?"
            "q=site%3Aariananews.af&hl=en-US&gl=US&ceid=US%3Aen"
        ),

    }

    result = []

    fallback = fallbacks.get(source_id)

    if fallback:
        result.append(fallback)

    # Optional additional fallback feeds in registry.
    for url in source.get("fallback_feed_urls", []):
        if url and url not in result:
            result.append(url)

    return result


# -------------------------------------------------
# FETCH ONE FEED
# -------------------------------------------------

def fetch_feed_url(feed_url, source):

    with httpx.Client(
        timeout=TIMEOUT,
        headers=HEADERS,
        follow_redirects=True,
    ) as client:

        response = client.get(feed_url)
        response.raise_for_status()

        articles = parse_feed(
            response.content,
            source,
        )

        if not articles:
            raise ValueError(
                "Feed responded but no valid articles were found."
            )

        return articles


def fetch_source(source):
    """Fetch direct feed, then try fallback feeds."""

    feed_url = source.get("feed_url")

    if not feed_url:
        return {
            "source": source["name"],
            "status": "no_feed",
            "count": 0,
            "articles": [],
            "error": "RSS feed URL is not configured.",
        }

    errors = []

    # Try official/direct RSS first.
    try:

        articles = fetch_feed_url(
            feed_url,
            source,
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
            f"Direct feed: {str(error)[:200]}"
        )

    # Try fallback RSS feeds.
    for fallback_url in get_fallback_feeds(source):

        try:

            articles = fetch_feed_url(
                fallback_url,
                source,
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
                f"Fallback: {str(error)[:200]}"
            )

    return {
        "source": source["name"],
        "status": "failed",
        "count": 0,
        "articles": [],
        "error": " | ".join(errors)[:500],
    }


# -------------------------------------------------
# COLLECT ALL SOURCES
# -------------------------------------------------

def collect_news(limit_per_source=20):

    sources = get_active_sources()

    all_articles = []
    source_results = []

    # Fetch sources concurrently.
    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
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

                result = {
                    "source": source["name"],
                    "status": "failed",
                    "count": 0,
                    "articles": [],
                    "error": str(error)[:500],
                }

            articles = result["articles"][
                :limit_per_source
            ]

            all_articles.extend(articles)

            source_results.append({
                "source": result["source"],
                "status": result["status"],
                "count": len(articles),
                "error": result["error"],
                "feed_used": result.get(
                    "feed_used",
                    None,
                ),
            })

    # -------------------------------------------------
    # DEDUPLICATE ARTICLES
    # -------------------------------------------------

    unique_articles = []
    seen_urls = set()

    for article in all_articles:

        url = article["url"].strip().rstrip("/")

        normalized_url = url.split("?")[0].lower()

        if normalized_url in seen_urls:
            continue

        seen_urls.add(normalized_url)

        unique_articles.append(article)

    # Newest known publication dates first.
    # Unknown dates stay at the bottom.
    unique_articles.sort(
        key=lambda item: (
            item["published_at"] is not None,
            item["published_at"] or "",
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