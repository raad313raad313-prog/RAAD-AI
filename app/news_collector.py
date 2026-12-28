"""
RAAD AI - News Collector
Collects news from RSS and Atom feeds.
"""

import re
import html
import httpx
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from app.news_sources import get_active_sources


TIMEOUT = 20

HEADERS = {
    "User-Agent": "RAAD-AI-NewsBot/1.0 (+https://raad-ai-gkin.onrender.com)",
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
}


def clean_text(value):
    """Remove HTML tags and clean text."""
    if not value:
        return ""

    value = html.unescape(str(value))
    value = re.sub(r"<script.*?</script>", "", value, flags=re.I | re.S)
    value = re.sub(r"<style.*?</style>", "", value, flags=re.I | re.S)
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


def parse_date(value):
    """Convert RSS date to ISO format."""
    if not value:
        return None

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


def get_tag(element, names):
    """Find an XML element by local tag name."""
    for child in element.iter():
        tag = child.tag.split("}")[-1].lower()

        if tag in names and child.text:
            return child.text.strip()

    return None


def get_article_link(item):
    """Extract article URL from RSS or Atom item."""

    # RSS link
    for child in item:
        tag = child.tag.split("}")[-1].lower()

        if tag == "link" and child.text:
            return child.text.strip()

        # Atom link
        if tag == "link":
            href = child.attrib.get("href")
            rel = child.attrib.get("rel", "alternate")

            if href and rel == "alternate":
                return href.strip()

    # Atom fallback
    for child in item.iter():
        if child.tag.split("}")[-1].lower() == "link":
            href = child.attrib.get("href")

            if href:
                return href.strip()

    return None


def parse_feed(xml_content, source):
    """Parse RSS or Atom XML into normalized news items."""

    root = ET.fromstring(xml_content)

    items = []

    # RSS uses item; Atom uses entry
    entries = [
        element
        for element in root.iter()
        if element.tag.split("}")[-1].lower() in ("item", "entry")
    ]

    for entry in entries:

        title = get_tag(entry, {"title"})
        link = get_article_link(entry)

        description = get_tag(
            entry,
            {"description", "summary", "encoded", "content"}
        )

        published = get_tag(
            entry,
            {
                "pubdate",
                "published",
                "updated",
                "date",
                "issued",
            }
        )

        title = clean_text(title)
        description = clean_text(description)

        if not title or not link:
            continue

        if not link.startswith(("https://", "http://")):
            continue

        items.append({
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

    return items


def fetch_source(source):
    """Fetch and parse one news source."""

    feed_url = source.get("feed_url")

    if not feed_url:
        return {
            "source": source["name"],
            "status": "no_feed",
            "count": 0,
            "articles": [],
            "error": "RSS feed URL is not configured.",
        }

    try:
        with httpx.Client(
            timeout=TIMEOUT,
            headers=HEADERS,
            follow_redirects=True,
        ) as client:

            response = client.get(feed_url)
            response.raise_for_status()

            articles = parse_feed(
                response.content,
                source
            )

            return {
                "source": source["name"],
                "status": "success",
                "count": len(articles),
                "articles": articles,
                "error": None,
            }

    except Exception as error:

        return {
            "source": source["name"],
            "status": "failed",
            "count": 0,
            "articles": [],
            "error": str(error)[:500],
        }


def collect_news(limit_per_source=20):
    """
    Collect articles from all enabled RSS sources.

    Failed sources do not stop other sources.
    """

    all_articles = []
    source_results = []

    for source in get_active_sources():

        result = fetch_source(source)

        articles = result["articles"][:limit_per_source]

        all_articles.extend(articles)

        source_results.append({
            "source": result["source"],
            "status": result["status"],
            "count": len(articles),
            "error": result["error"],
        })

    # Remove duplicate article URLs
    unique_articles = []
    seen_urls = set()

    for article in all_articles:

        url = article["url"].rstrip("/")

        if url in seen_urls:
            continue

        seen_urls.add(url)
        unique_articles.append(article)

    # Newest published articles first.
    # Unknown dates go to the bottom.
    unique_articles.sort(
        key=lambda item: item["published_at"] or "",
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
