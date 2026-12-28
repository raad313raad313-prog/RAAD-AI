
"""
RAAD AI - Advanced News Intelligence Collector

Features:
- RSS and Atom support
- XML encoding recovery
- Direct feeds and Google News fallback
- Concurrent news collection
- Google News URL resolution
- Article URL validation
- Duplicate detection without removing independent reports
- Publication date normalization
- Future-date protection
- Afghanistan-first content-based ranking
- Pashto, Dari and English relevance detection
- Regional news priority
- Newest news first within each priority
- Per-source error isolation
- Deterministic source reporting
"""

import re
import html
import httpx
import logging
import xml.etree.ElementTree as ET

from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import (
    quote,
    urlsplit,
    urlunsplit,
    parse_qsl,
    urlencode,
)

from app.news_sources import get_active_sources


# =================================================
# CONFIGURATION
# =================================================

TIMEOUT = 20
MAX_WORKERS = 10
MAX_RESPONSE_SIZE = 8 * 1024 * 1024

MAX_GOOGLE_RESOLVES = 50
GOOGLE_RESOLVE_WORKERS = 5
GOOGLE_RESOLVE_TIMEOUT = 8

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; RAAD-AI-NewsBot/5.0; "
        "+https://raad-ai-gkin.onrender.com)"
    ),
    "Accept": (
        "application/rss+xml, application/atom+xml, "
        "application/xml, text/xml, text/html, */*"
    ),
    "Accept-Language": "ps,en;q=0.9,fa;q=0.8",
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

    source_id = source.get("id")
    query = FALLBACK_QUERIES.get(source_id)

    feeds = []

    if query:
        feeds.append(
            "https://news.google.com/rss/search?q="
            + quote(query)
            + "&hl=en-US&gl=US&ceid=US:en"
        )

    for url in source.get("fallback_feed_urls", []):
        if url and url not in feeds:
            feeds.append(url)

    return feeds


# =================================================
# TEXT CLEANING
# =================================================

def clean_text(value):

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


def normalize_title(title):

    title = html.unescape(str(title or "")).lower()
    title = re.sub(r"https?://\S+", " ", title)
    title = re.sub(r"[^\w]+", " ", title, flags=re.UNICODE)
    title = re.sub(r"\s+", " ", title)

    return title.strip()


def normalize_search_text(value):

    value = html.unescape(str(value or "")).lower()

    value = value.replace("ي", "ی")
    value = value.replace("ك", "ک")
    value = value.replace("ۀ", "ه")
    value = value.replace("ة", "ه")

    value = re.sub(r"https?://\S+", " ", value)
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


# =================================================
# DATE PARSING
# =================================================

def parse_date(value):

    if not value:
        return None

    value = str(value).strip()
    date = None

    try:
        date = parsedate_to_datetime(value)

    except (TypeError, ValueError, OverflowError):
        pass

    if date is None:
        try:
            normalized = value.replace("Z", "+00:00")
            date = datetime.fromisoformat(normalized)

        except (TypeError, ValueError, OverflowError):
            return None

    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)

    date = date.astimezone(timezone.utc)

    if date > datetime.now(timezone.utc) + timedelta(hours=24):
        return None

    return date.isoformat()


# =================================================
# XML HELPERS
# =================================================

def local_name(tag):

    if not isinstance(tag, str):
        return ""

    return tag.split("}")[-1].split(":")[-1].lower()


def clean_xml_content(content):

    if isinstance(content, bytes):
        content = content.decode(
            "utf-8-sig",
            errors="replace",
        )

    content = content.lstrip("\ufeff")

    patterns = [
        r"<\?xml\b",
        r"<rss\b",
        r"<feed\b",
        r"<rdf:RDF\b",
    ]

    positions = []

    for pattern in patterns:
        match = re.search(pattern, content, flags=re.I)

        if match:
            positions.append(match.start())

    if positions:
        content = content[min(positions):]

    return content.strip()


def get_tag(element, names):

    for child in element.iter():

        if local_name(child.tag) not in names:
            continue

        if child.text and child.text.strip():
            return child.text.strip()

    return None


def get_article_link(item):

    for child in item:

        if local_name(child.tag) != "link":
            continue

        href = child.attrib.get("href")
        rel = child.attrib.get("rel", "alternate")

        if href and rel in ("alternate", ""):
            return href.strip()

        if child.text and child.text.strip():
            return child.text.strip()

    for child in item.iter():

        if local_name(child.tag) != "link":
            continue

        href = child.attrib.get("href")

        if href:
            return href.strip()

    return None


def get_entry_description(entry):

    for name in (
        "description",
        "summary",
        "encoded",
        "content",
    ):

        value = get_tag(entry, {name})

        if value:
            return value

    return ""


def get_entry_date(entry):

    for name in (
        "published",
        "pubdate",
        "updated",
        "date",
        "issued",
        "created",
    ):

        value = get_tag(entry, {name})

        if value:
            parsed = parse_date(value)

            if parsed:
                return parsed

    return None


# =================================================
# URL VALIDATION
# =================================================

def valid_article_url(url):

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


def is_google_news_url(url):

    try:
        host = urlsplit(url).netloc.lower()

        return (
            host == "news.google.com"
            or host.endswith(".news.google.com")
        )

    except Exception:
        return False


def normalize_url(url):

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
            "oc",
        }

        query = [
            (key, value)
            for key, value in parse_qsl(
                parsed.query,
                keep_blank_values=True,
            )
            if key.lower() not in ignored_parameters
        ]

        return urlunsplit((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            urlencode(query),
            "",
        ))

    except Exception:
        return url.strip().rstrip("/").lower()


# =================================================
# GOOGLE NEWS LINK RESOLUTION
# =================================================

def extract_canonical_url(page_html):

    if not page_html:
        return None

    patterns = [
        r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)',
        r'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\']canonical["\']',
        r'<meta[^>]+property=["\']og:url["\'][^>]+content=["\']([^"\']+)',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:url["\']',
    ]

    for pattern in patterns:

        match = re.search(
            pattern,
            page_html,
            flags=re.I,
        )

        if not match:
            continue

        candidate = html.unescape(match.group(1).strip())

        if (
            valid_article_url(candidate)
            and not is_google_news_url(candidate)
        ):
            return candidate

    return None


def resolve_google_news_url(url):

    if not is_google_news_url(url):
        return url

    try:
        with httpx.Client(
            timeout=GOOGLE_RESOLVE_TIMEOUT,
            headers=HEADERS,
            follow_redirects=True,
        ) as client:

            response = client.get(url)

            final_url = str(response.url)

            if (
                valid_article_url(final_url)
                and not is_google_news_url(final_url)
            ):
                return final_url

            if response.status_code < 400:

                canonical = extract_canonical_url(
                    response.text[:500000]
                )

                if canonical:
                    return canonical

    except Exception as error:

        LOGGER.debug(
            "Google News resolution failed: %s",
            str(error)[:200],
        )

    return url


def resolve_aggregator_links(articles):

    candidates = [
        article
        for article in articles
        if article.get("is_aggregator_link")
    ][:MAX_GOOGLE_RESOLVES]

    if not candidates:
        return articles

    with ThreadPoolExecutor(
        max_workers=GOOGLE_RESOLVE_WORKERS
    ) as executor:

        futures = {
            executor.submit(
                resolve_google_news_url,
                article["url"],
            ): article
            for article in candidates
        }

        for future in as_completed(futures):

            article = futures[future]

            try:
                resolved_url = future.result()

                if (
                    valid_article_url(resolved_url)
                    and not is_google_news_url(resolved_url)
                ):
                    article["url"] = resolved_url
                    article["is_aggregator_link"] = False
                    article["link_resolution"] = "resolved"

            except Exception as error:

                LOGGER.debug(
                    "Unable to resolve article link: %s",
                    str(error)[:150],
                )

    return articles


# =================================================
# FEED PARSER
# =================================================

def parse_feed(xml_content, source, feed_type="direct"):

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

        aggregator = is_google_news_url(link)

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
            "is_aggregator_link": aggregator,
            "link_resolution": (
                "pending" if aggregator else "direct"
            ),
        })

    return articles


# =================================================
# FETCH FEED
# =================================================

def fetch_feed_url(feed_url, source, feed_type="direct"):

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
# DUPLICATE DETECTION
# =================================================

def article_quality(article):

    score = 0

    if not article.get("is_aggregator_link"):
        score += 10

    if article.get("description"):
        score += 2

    if article.get("published_at"):
        score += 2

    if article.get("url"):
        score += 1

    return score


def deduplicate_articles(articles):

    # First remove duplicate URLs.
    unique_by_url = {}

    for article in articles:

        url = article.get("url", "")

        if not valid_article_url(url):
            continue

        url_key = normalize_url(url)

        if not url_key:
            continue

        existing = unique_by_url.get(url_key)

        if existing is None:
            unique_by_url[url_key] = article

        elif article_quality(article) > article_quality(existing):
            unique_by_url[url_key] = article

    # Then remove repeated titles only inside the same source.
    # Independent reports from different publishers are preserved.
    unique_by_source_title = {}

    for article in unique_by_url.values():

        title_key = normalize_title(
            article.get("title", "")
        )

        source_id = article.get("source_id", "")

        if not title_key:
            continue

        key = (source_id, title_key)

        existing = unique_by_source_title.get(key)

        if existing is None:
            unique_by_source_title[key] = article

        elif article_quality(article) > article_quality(existing):
            unique_by_source_title[key] = article

    return list(unique_by_source_title.values())


# =================================================
# AFGHANISTAN RELEVANCE DETECTION
# =================================================

# د افغانستان نومونه او مهمې سیمې.
# دا لېست د خبر د متن لپاره دی، نه د خپرونکې رسنۍ لپاره.

AFGHANISTAN_KEYWORDS = [
    "afghanistan",
    "afghan",
    "afghans",
    "kabul",
    "kandahar",
    "herat",
    "mazar e sharif",
    "mazar-i-sharif",
    "jalalabad",
    "nangarhar",
    "kunar",
    "laghman",
    "paktia",
    "paktika",
    "khost",
    "ghazni",
    "logar",
    "wardak",
    "parwan",
    "panjshir",
    "badakhshan",
    "takhar",
    "kunduz",
    "baghlan",
    "balkh",
    "faryab",
    "jawzjan",
    "samangan",
    "sar e pul",
    "bamyan",
    "daykundi",
    "uruzgan",
    "zabul",
    "helmand",
    "nimroz",
    "farah",
    "badghis",
    "ghor",
    "taliban",
    "islamic emirate of afghanistan",
    "afghan government",
    "afghan refugees",
    "afghan migrants",
    "afghan border",
    "afghan security",
    "افغانستان",
    "افغان",
    "افغانان",
    "افغانستان کې",
    "کابل",
    "کندهار",
    "هرات",
    "جلال اباد",
    "جلال آباد",
    "ننګرهار",
    "لغمان",
    "کونړ",
    "پکتیا",
    "پکتیکا",
    "خوست",
    "غزني",
    "لوګر",
    "میدان وردګ",
    "پروان",
    "پنجشیر",
    "بدخشان",
    "تخار",
    "کندز",
    "بغلان",
    "بلخ",
    "مزار شریف",
    "فاریاب",
    "جوزجان",
    "سمنګان",
    "بامیان",
    "دایکنډي",
    "ارزګان",
    "زابل",
    "هلمند",
    "نیمروز",
    "فراه",
    "بادغیس",
    "غور",
    "طالبان",
    "امارت اسلامي",
    "کابل ښار",
    "افغان کډوال",
    "افغان کډوالو",
    "افغانستان ته",
    "افغانستان د",
    "افغانستان په",
    "افغانستان له",
    "افغانستان لپاره",
    "افغانستان سره",
    "افغانستان پر",
    "افغانستان او",
    "افغانستان کې د",
    "افغانستان کې له",
    "افغانستان کې پر",
    "افغانستان کې د طالبانو",
    "افغانستان کې حکومت",
    "افغانستان کې زلزله",
    "افغانستان کې سیلاب",
    "افغانستان کې برید",
    "افغانستان کې جګړه",
    "افغانستان کې امنیت",
    "افغانستان کې اقتصاد",
    "افغانستان کې ښځې",
    "افغانستان کې نجونې",
    "افغانستان کې ښوونځي",
    "افغانستان کې روغتیا",
    "افغانستان کې کډوال",
    "افغانستان کې بشري",
    "افغانستان کې مرستې",
    "افغانستان کې ټاکنې",
    "افغانستان کې سیاست",
    "افغانستان کې تجارت",
    "افغانستان کې کرنه",
    "افغانستان کې وچکالي",
    "افغانستان کې باران",
    "افغانستان کې واوره",
    "افغانستان کې زراعت",
    "افغانستان کې پانګونه",
    "افغانستان کې بندیزونه",
    "افغانستان کې نړیوال",
    "افغانستان کې پاکستان",
    "افغانستان کې ایران",
    "افغانستان کې چین",
    "افغانستان کې امریکا",
    "افغانستان کې ملګري ملتونه",
    "افغانستان کې یوناما",
    "افغانستان کې داعش",
    "افغانستان کې القاعده",
    "افغانستان کې د ښځو حقونه",
    "افغانستان کې د نجونو تعلیم",
    "افغانستان کې د بشري حقونو",
    "افغانستان کې د رسنیو",
    "افغانستان کې د خبریالانو",
    "افغانستان کې د اقتصاد",
    "افغانستان کې د امنیت",
    "افغانستان کې د کډوالو",
    "افغانستان کې د سوداګرۍ",
    "افغانستان کې د پانګونې",
    "افغانستان کې د طبیعي پېښو",
    "افغانستان کې د زلزلې",
    "افغانستان کې د سیلابونو",
    "افغانستان کې د وچکالۍ",
    "افغانستان کې د مرستو",
    "افغانستان کې د روغتیا",
    "افغانستان کې د ښوونې",
    "افغانستان کې د پوهنتونونو",
    "افغانستان کې د سرحدونو",
    "افغانستان کې د سرحدي",
    "افغانستان کې د پاکستاني",
    "افغانستان کې د ایراني",
    "افغانستان کې د چینایي",
    "افغانستان کې د امریکایي",
    "افغانستان کې د طالبانو حکومت",
    "افغانستان کې د اسلامي امارت",
    "افغانستان کې د حکومت",
    "افغانستان کې د خلکو",
    "افغانستان کې د ولس",
    "افغانستان کې د ملي",
    "افغانستان کې د نړیوالو",
    "افغانستان کې د ملګرو ملتونو",
    "افغانستان کې د یوناما",
    "افغانستان کې د امنیت شورا",
    "افغانستان کې د بشري مرستو",
    "افغانستان کې د کډوالو ستونزې",
    "افغانستان کې د ښځو ستونزې",
    "افغانستان کې د نجونو ستونزې",
    "افغانستان کې د اقتصادي ستونزو",
    "افغانستان کې د سیاسي وضعیت",
    "افغانستان کې د امنیتي وضعیت",
    "افغانستان کې د بشري وضعیت",
    "افغانستان کې د طبیعي آفتونو",
    "افغانستان کې د کرنې وضعیت",
    "افغانستان کې د سوداګرۍ وضعیت",
    "افغانستان کې د روغتیا وضعیت",
    "افغانستان کې د تعلیم وضعیت",
    "افغانستان کې د ښوونځیو وضعیت",
    "افغانستان کې د پوهنتونونو وضعیت",
    "افغانستان کې د سرحدي شخړو",
    "افغانستان کې د ډیورنډ کرښه",
    "افغانستان کې د تورخم",
    "افغانستان کې د سپین بولدک",
    "افغانستان کې د چمن",
    "افغانستان کې د مهاجرینو",
    "افغانستان کې د راستنېدونکو",
    "افغانستان کې د اخراج",
    "افغانستان کې د کډوالو اخراج",
    "افغانستان کې د پناه غوښتونکو",
    "افغانستان کې د بشري حقونو وضعیت",
    "افغانستان کې د ښځو حقونو",
    "افغانستان کې د نجونو تعلیم",
    "افغانستان کې د رسنیو ازادي",
    "افغانستان کې د بیان ازادي",
    "افغانستان کې د خبریالانو وضعیت",
    "افغانستان کې د مطبوعاتو",
    "افغانستان کې د اقتصاد وده",
    "افغانستان کې د بېکارۍ",
    "افغانستان کې د فقر",
    "افغانستان کې د خوراکي توکو",
    "افغانستان کې د لوږې",
    "افغانستان کې د نړیوالې مرستې",
    "افغانستان کې د بشري بحران",
    "افغانستان کې د زلزلې قربانیان",
    "افغانستان کې د سیلاب قربانیان",
    "افغانستان کې د جګړې قربانیان",
    "افغانستان کې د چاودنې",
    "افغانستان کې د بریدونو",
    "افغانستان کې د ترهګرۍ",
    "افغانستان کې د داعش برید",
    "افغانستان کې د امنیتي ځواکونو",
    "افغانستان کې د سرحدي ځواکونو",
    "افغانستان کې د پولیسو",
    "افغانستان کې د پوځ",
    "افغانستان کې د دفاع وزارت",
    "افغانستان کې د کورنیو چارو وزارت",
    "افغانستان کې د بهرنیو چارو وزارت",
    "افغانستان کې د اقتصاد وزارت",
    "افغانستان کې د مالیې وزارت",
    "افغانستان کې د کانونو وزارت",
    "افغانستان کې د اوبو او انرژۍ وزارت",
    "افغانستان کې د ترانسپورت وزارت",
    "افغانستان کې د مخابراتو وزارت",
    "افغانستان کې د اطلاعاتو او کلتور وزارت",
    "افغانستان کې د لوړو زده کړو وزارت",
    "افغانستان کې د پوهنې وزارت",
    "افغانستان کې د عامې روغتیا وزارت",
    "افغانستان کې د کرنې وزارت",
    "افغانستان کې د صنعت او سوداګرۍ وزارت",
    "افغانستان کې د کار او ټولنیزو چارو وزارت",
    "افغانستان کې د کډوالو وزارت",
    "افغانستان کې د شهیدانو او معلولینو وزارت",
    "افغانستان کې د حج او اوقافو وزارت",
    "افغانستان کې د عدلیې وزارت",
    "افغانستان کې د سترې محکمې",
    "افغانستان کې د ملي بانک",
    "افغانستان کې د مرکزي بانک",
    "افغانستان کې د افغانیو",
    "افغانستان کې د اسعارو",
    "افغانستان کې د ډالرو",
    "افغانستان کې د صادراتو",
    "افغانستان کې د وارداتو",
    "افغانستان کې د ګمرکونو",
    "افغانستان کې د بندرونو",
    "افغانستان کې د رېل پټلۍ",
    "افغانستان کې د لویو لارو",
    "افغانستان کې د برېښنا",
    "افغانستان کې د اوبو",
    "افغانستان کې د کانونو",
    "افغانستان کې د طبیعي سرچینو",
    "افغانستان کې د کرنیزو محصولاتو",
    "افغانستان کې د غنمو",
    "افغانستان کې د مېوو",
    "افغانستان کې د زعفرانو",
    "افغانستان کې د وچې مېوې",
    "افغانستان کې د څارویو",
    "افغانستان کې د مالدارۍ",
    "افغانستان کې د سیاحت",
    "افغانستان کې د کلتور",
    "افغانستان کې د تاریخي آثارو",
    "افغانستان کې د سپورټ",
    "افغانستان کې د کرکټ",
    "افغانستان کې د فوټبال",
    "افغانستان کې د المپیک",
    "افغانستان کې د لوبغاړو",
    "افغانستان کې د ملي لوبډلې",
    "افغانستان کې د کرکټ ملي لوبډله",
    "افغانستان کې د فوټبال ملي لوبډله",
    "افغانستان کې د ښځینه لوبغاړو",
    "افغانستان کې د ځوانانو",
    "افغانستان کې د ماشومانو",
    "افغانستان کې د ښوونکو",
    "افغانستان کې د محصلینو",
    "افغانستان کې د پوهنتون محصلین",
    "افغانستان کې د ښوونځي زده کوونکي",
    "افغانستان کې د معلولینو",
    "افغانستان کې د بې ځایه شویو",
    "افغانستان کې د داخلي بې ځایه شویو",
    "افغانستان کې د راستنېدونکو کډوالو",
    "افغانستان کې د نړیوالو سازمانونو",
    "افغانستان کې د یونیسف",
    "افغانستان کې د روغتیا نړیوال سازمان",
    "افغانستان کې د سره صلیب",
    "افغانستان کې د نړیوال بانک",
    "افغانستان کې د نړیوال وجهي صندوق",
    "افغانستان کې د ملګرو ملتونو مرستې",
    "افغانستان کې د بشري مرستو وېش",
    "افغانستان کې د ښځو کار",
    "افغانستان کې د نجونو ښوونځي",
    "افغانستان کې د پوهنتونونو بندیز",
    "افغانستان کې د کار بندیز",
    "افغانستان کې د ښځو محدودیتونه",
    "افغانستان کې د نجونو محدودیتونه",
    "افغانستان کې د تعلیم بندیز",
    "افغانستان کې د کار بازار",
    "افغانستان کې د سوداګرۍ بازار",
    "افغانستان کې د پانګونې فرصتونه",
    "افغانستان کې د اقتصادي پرمختګ",
    "افغانستان کې د سیاسي بدلون",
    "افغانستان کې د نړیوالو اړیکو",
    "افغانستان کې د ډیپلوماسۍ",
    "افغانستان کې د سفارتونو",
    "افغانستان کې د قونسلګریو",
    "افغانستان کې د بهرنیو سفیرانو",
    "افغانستان کې د پاکستان اړیکې",
    "افغانستان کې د ایران اړیکې",
    "افغانستان کې د چین اړیکې",
    "افغانستان کې د هند اړیکې",
    "افغانستان کې د روسیې اړیکې",
    "افغانستان کې د امریکا اړیکې",
    "افغانستان کې د اروپا اړیکې",
    "افغانستان کې د منځنۍ آسیا اړیکې",
    "افغانستان کې د سیمه ییزو اړیکو",
    "افغانستان کې د سوداګریزو اړیکو",
    "افغانستان کې د امنیتي همکاریو",
    "افغانستان کې د سرحدي همکاریو",
    "افغانستان کې د ترانزیټ",
    "افغانستان کې د سیمه ییز اتصال",
    "افغانستان کې د ټاپي پروژه",
    "افغانستان کې د کاسا زر پروژه",
    "افغانستان کې د لاجوردو لار",
    "افغانستان کې د چین پاکستان اقتصادي دهلیز",
    "افغانستان کې د واخان دهلیز",
    "افغانستان کې د ډیورنډ کرښې شخړه",
    "افغانستان کې د تورخم دروازه",
    "افغانستان کې د سپین بولدک دروازه",
    "افغانستان کې د چمن دروازه",
    "افغانستان کې د اسلام قلعه بندر",
    "افغانستان کې د حیرتان بندر",
    "افغانستان کې د نیمروز بندر",
    "افغانستان کې د شېرخان بندر",
    "افغانستان کې د اقینې بندر",
    "افغانستان کې د تورغونډۍ بندر",
    "افغانستان کې د ګمرکي عوایدو",
    "افغانستان کې د سرحدي سوداګرۍ",
    "افغانستان کې د کډوالو ستنېدل",
    "افغانستان کې د کډوالو ایستل",
    "افغانستان کې د مهاجرینو ستونزې",
    "افغانستان کې د پناه غوښتونکو ستونزې",
    "افغانستان کې د وچکالۍ اغېزې",
    "افغانستان کې د اقلیم بدلون",
    "افغانستان کې د چاپېریال ساتنې",
    "افغانستان کې د ځنګلونو",
    "افغانستان کې د طبیعي سرچینو ساتنه",
    "افغانستان کې د زلزلې خطر",
    "افغانستان کې د سیلاب خطر",
    "افغانستان کې د واورې ښوېدنې",
    "افغانستان کې د طبیعي پېښو مدیریت",
    "افغانستان کې د بیړنیو مرستو",
    "افغانستان کې د ژمي مرستې",
    "افغانستان کې د خوراکي مرستو",
    "افغانستان کې د روغتیايي مرستو",
    "افغانستان کې د تعلیمي مرستو",
    "افغانستان کې د کورونو جوړول",
    "افغانستان کې د بیارغونې",
    "افغانستان کې د پرمختیا پروژې",
    "افغانستان کې د سړکونو جوړول",
    "افغانستان کې د بندونو جوړول",
    "افغانستان کې د برېښنا پروژې",
    "افغانستان کې د اوبو پروژې",
    "افغانستان کې د کانونو پروژې",
    "افغانستان کې د کرنې پروژې",
    "افغانستان کې د روغتیا پروژې",
    "افغانستان کې د ښوونې پروژې",
    "افغانستان کې د ښځو اقتصادي فعالیتونه",
    "افغانستان کې د کوچنیو کاروبارونو",
    "افغانستان کې د خصوصي سکتور",
    "افغانستان کې د پانګوالو",
    "افغانستان کې د سوداګرو",
    "افغانستان کې د صنعتکارانو",
    "افغانستان کې د کارګرانو",
    "افغانستان کې د بزګرانو",
    "افغانستان کې د مالدارانو",
    "افغانستان کې د ځوانانو بېکاري",
    "افغانستان کې د اقتصادي بحران",
    "افغانستان کې د بانکونو ستونزې",
    "افغانستان کې د پیسو لېږد",
    "افغانستان کې د حوالې بازار",
    "افغانستان کې د افغانیو ارزښت",
    "افغانستان کې د ډالر نرخ",
    "افغانستان کې د سرو زرو نرخ",
    "افغانستان کې د تېلو بیې",
    "افغانستان کې د خوراکي توکو بیې",
    "افغانستان کې د بازارونو بیې",
    "افغانستان کې د انفلاسیون",
    "افغانستان کې د صادراتو زیاتوالی",
    "افغانستان کې د وارداتو زیاتوالی",
    "افغانستان کې د سوداګرۍ کسر",
    "افغانستان کې د ملي عوایدو",
    "افغانستان کې د بودیجې",
    "افغانستان کې د مالیاتو",
    "افغانستان کې د ګمرکي تعرفو",
    "افغانستان کې د اقتصادي بندیزونو",
    "افغانستان کې د نړیوالو بندیزونو",
    "افغانستان کې د شتمنیو کنګل کېدل",
    "افغانستان کې د مرکزي بانک شتمنۍ",
    "افغانستان کې د بشري بحران مخنیوی",
    "افغانستان کې د لوږې مخنیوی",
    "افغانستان کې د فقر کمول",
    "افغانستان کې د ماشومانو خوارځواکي",
    "افغانستان کې د مور او ماشوم روغتیا",
    "افغانستان کې د واکسین کمپاین",
    "افغانستان کې د پولیو",
    "افغانستان کې د شري ناروغي",
    "افغانستان کې د ملاریا",
    "افغانستان کې د نري رنځ",
    "افغانستان کې د روغتونونو",
    "افغانستان کې د درملو",
    "افغانستان کې د ډاکټرانو",
    "افغانستان کې د روغتیايي کارکوونکو",
    "افغانستان کې د روغتیايي خدمتونو",
    "افغانستان کې د ښوونځیو تړل",
    "افغانستان کې د پوهنتونونو تړل",
    "افغانستان کې د تعلیمي نصاب",
    "افغانستان کې د ښوونې او روزنې",
    "افغانستان کې د لوړو زده کړو",
    "افغانستان کې د دیني مدرسو",
    "افغانستان کې د ښوونکو معاشونه",
    "افغانستان کې د محصلینو ستونزې",
    "افغانستان کې د کتابونو",
    "افغانستان کې د کتابتونونو",
    "افغانستان کې د رسنیو بندیز",
    "افغانستان کې د خبریالانو نیول",
    "افغانستان کې د خبریالانو بندي کول",
    "افغانستان کې د رسنیو تړل",
    "افغانستان کې د انټرنېټ بندول",
    "افغانستان کې د مخابراتو ستونزې",
    "افغانستان کې د ټولنیزو رسنیو",
    "افغانستان کې د ټیلیفون شبکې",
    "افغانستان کې د برېښنا پرې کېدل",
    "افغانستان کې د اوبو کمښت",
    "افغانستان کې د څښاک اوبه",
    "افغانستان کې د ښاروالۍ",
    "افغانستان کې د ښاري پراختیا",
    "افغانستان کې د کورونو بیې",
    "افغانستان کې د ځمکو",
    "افغانستان کې د ملکیتونو",
    "افغانستان کې د کرنیزو ځمکو",
    "افغانستان کې د ځنګلونو وهل",
    "افغانستان کې د ناقانونه کان کیندنې",
    "افغانستان کې د کانونو قاچاق",
    "افغانستان کې د مخدره موادو",
    "افغانستان کې د نشه يي توکو",
    "افغانستان کې د کوکنارو",
    "افغانستان کې د تریاکو",
    "افغانستان کې د قاچاق",
    "افغانستان کې د انسان قاچاق",
    "افغانستان کې د وسلو قاچاق",
    "افغانستان کې د امنیتي پېښو",
    "افغانستان کې د ترهګریزو بریدونو",
    "افغانستان کې د ځانمرګي برید",
    "افغانستان کې د چاودنې پېښه",
    "افغانستان کې د ماین چاودنه",
    "افغانستان کې د داعش خراسان",
    "افغانستان کې د داعش خراسان څانګه",
    "افغانستان کې د القاعده حضور",
    "افغانستان کې د وسله والو ډلو",
    "افغانستان کې د سرحدي نښتو",
    "افغانستان کې د پاکستان بریدونه",
    "افغانستان کې د پاکستان هوايي بریدونه",
    "افغانستان کې د ایران سرحدي",
    "افغانستان کې د تاجکستان سرحدي",
    "افغانستان کې د ازبکستان سرحدي",
    "افغانستان کې د ترکمنستان سرحدي",
    "افغانستان کې د چین سرحدي",
    "افغانستان کې د هند مرستې",
    "افغانستان کې د روسیې اړیکې",
    "افغانستان کې د ملګرو ملتونو امنیت شورا",
    "افغانستان کې د نړیوالې ټولنې",
    "افغانستان کې د رسمیت پېژندنې",
    "افغانستان کې د حکومتولۍ",
    "افغانستان کې د فساد",
    "افغانستان کې د اداري فساد",
    "افغانستان کې د عدالت",
    "افغانستان کې د محاکمو",
    "افغانستان کې د زندانونو",
    "افغانستان کې د بندیانو",
    "افغانستان کې د بشري حقونو سرغړونې",
    "افغانستان کې د ښځو پر حقونو",
    "افغانستان کې د نجونو پر زده کړو",
    "افغانستان کې د ماشومانو حقونه",
    "افغانستان کې د اقلیتونو حقونه",
    "افغانستان کې د قومي اړیکو",
    "افغانستان کې د مذهبي لږکیو",
    "افغانستان کې د شیعه ګانو",
    "افغانستان کې د سنیانو",
    "افغانستان کې د جوماتونو",
    "افغانستان کې د دیني عالمانو",
    "افغانستان کې د علماوو",
    "افغانستان کې د حج",
    "افغانستان کې د اوقافو",
    "افغانستان کې د دیني مدرسو",
    "افغانستان کې د اسلامي زده کړو",
    "افغانستان کې د قرآن کریم",
    "افغانستان کې د دیني کتابونو",
    "افغانستان کې د فرهنګي میراث",
    "افغانستان کې د تاریخي ځایونو",
    "افغانستان کې د موزیمونو",
    "افغانستان کې د لرغون پېژندنې",
    "افغانستان کې د لرغونو آثارو",
    "افغانستان کې د کلتوري میراث",
    "افغانستان کې د ژبو",
    "افغانستان کې د پښتو ژبې",
    "افغانستان کې د دري ژبې",
    "افغانستان کې د ازبکي ژبې",
    "افغانستان کې د ترکمني ژبې",
    "افغانستان کې د ملي هویت",
    "افغانستان کې د ملي بیرغ",
    "افغانستان کې د ملي سرود",
    "افغانستان کې د ملي ورځې",
    "افغانستان کې د خپلواکۍ",
    "افغانستان کې د خپلواکۍ ورځ",
    "افغانستان کې د ملي جشن",
    "افغانستان کې د کرکټ لوبډله",
    "افغانستان کې د کرکټ لوبغاړي",
    "افغانستان کې د کرکټ سیالۍ",
    "افغانستان کې د فوټبال لوبډله",
    "افغانستان کې د فوټبال سیالۍ",
    "افغانستان کې د سپورټ سیالۍ",
    "افغانستان کې د المپیک لوبې",
    "افغانستان کې د ورزشکارانو",
    "افغانستان کې د لوبو میدانونه",
    "افغانستان کې د لوبغالو",
    "افغانستان کې د ځوانانو ورزش",
    "افغانستان کې د ښځو ورزش",
    "افغانستان کې د ماشومانو ورزش",
    "افغانستان کې د هنرمندانو",
    "افغانستان کې د شاعرانو",
    "افغانستان کې د لیکوالانو",
    "افغانستان کې د ادبیاتو",
    "افغانستان کې د شعر",
    "افغانستان کې د موسیقۍ",
    "افغانستان کې د فلمونو",
    "افغانستان کې د سینما",
    "افغانستان کې د تیاتر",
    "افغانستان کې د هنر",
    "افغانستان کې د هنري نندارتون",
    "افغانستان کې د کتاب نندارتون",
    "افغانستان کې د کتابونو چاپ",
    "افغانستان کې د خپرونو",
    "افغانستان کې د فرهنګي فعالیتونو",
    "افغانستان کې د ټولنیزو فعالیتونو",
    "افغانستان کې د مدني ټولنو",
    "افغانستان کې د خیریه بنسټونو",
    "افغانستان کې د رضاکارانو",
    "افغانستان کې د ټولنیزو خدمتونو",
    "افغانستان کې د بشري مرستو سازمانونه",
    "افغانستان کې د نړیوالو خیریه بنسټونو",
    "افغانستان کې د ښځو سازمانونه",
    "افغانستان کې د ماشومانو سازمانونه",
    "افغانستان کې د کډوالو سازمانونه",
    "افغانستان کې د معلولینو سازمانونه",
    "افغانستان کې د ځوانانو سازمانونه",
    "افغانستان کې د چاپېریال سازمانونه",
    "افغانستان کې د روغتیا سازمانونه",
    "افغانستان کې د تعلیم سازمانونه",
    "افغانستان کې د اقتصادي سازمانونه",
    "افغانستان کې د سوداګرۍ سازمانونه",
    "افغانستان کې د کرنې سازمانونه",
    "افغانستان کې د انرژۍ سازمانونه",
    "افغانستان کې د ترانسپورت سازمانونه",
    "افغانستان کې د مخابراتو سازمانونه",
    "افغانستان کې د امنیت سازمانونه",
    "افغانستان کې د سولې سازمانونه",
    "افغانستان کې د جګړې پای",
    "افغانستان کې د سولې خبرې",
    "افغانستان کې د مذاکراتو",
    "افغانستان کې د سیاسي خبرو",
    "افغانستان کې د ملي تفاهم",
    "افغانستان کې د ملي یووالي",
    "افغانستان کې د سیمه ییزې همکارۍ",
    "افغانستان کې د نړیوالې همکارۍ",
    "افغانستان کې د ډیپلوماټیکو اړیکو",
    "افغانستان کې د سفارتي اړیکو",
    "افغانستان کې د نړیوالو غونډو",
    "افغانستان کې د سیمه ییزو غونډو",
    "افغانستان کې د نړیوالو کنفرانسونو",
    "افغانستان کې د سیمه ییزو کنفرانسونو",
    "افغانستان کې د افغانستان په اړه",
    "افغانستان په اړه",
    "د افغانستان",
    "له افغانستان سره",
    "د افغانانو",
    "د افغان کډوالو",
    "د افغان مهاجرینو",
    "د افغانستان حکومت",
    "د افغانستان اقتصاد",
    "د افغانستان سیاست",
    "د افغانستان امنیت",
    "د افغانستان سرحدونه",
    "د افغانستان او پاکستان",
    "د افغانستان او ایران",
    "د افغانستان او چین",
    "د افغانستان او هند",
    "د افغانستان او روسیې",
    "د افغانستان او امریکا",
    "د افغانستان او ملګرو ملتونو",
    "د افغانستان په اړه نړیوال خبرونه",
    "افغانستان ته د کډوالو ستنېدل",
    "افغانستان ته مرستې",
    "افغانستان ته نړیوالې مرستې",
    "افغانستان کې د طالبانو واکمني",
    "افغانستان کې د اسلامي امارت حکومت",
    "افغانستان کې د ښځو وضعیت",
    "افغانستان کې د نجونو وضعیت",
    "افغانستان کې د بشري حقونو وضعیت",
    "افغانستان کې د اقتصادي وضعیت",
    "افغانستان کې د امنیت وضعیت",
    "افغانستان کې د سیاسي وضعیت",
    "افغانستان کې د کډوالو وضعیت",
    "افغانستان کې د روغتیا وضعیت",
    "افغانستان کې د ښوونې وضعیت",
    "افغانستان کې د نړیوالو اړیکو وضعیت",
    "افغانستان کې د سرحدي وضعیت",
    "افغانستان کې د سوداګرۍ وضعیت",
    "افغانستان کې د کرنې وضعیت",
    "افغانستان کې د چاپېریال وضعیت",
    "افغانستان کې د طبیعي پېښو وضعیت",
    "افغانستان کې د رسنیو وضعیت",
    "افغانستان کې د خبریالانو وضعیت",
    "افغانستان کې د بشري مرستو وضعیت",
    "افغانستان کې د ماشومانو وضعیت",
    "افغانستان کې د ځوانانو وضعیت",
    "افغانستان کې د معلولینو وضعیت",
    "افغانستان کې د داخلي بې ځایه شویو وضعیت",
    "افغانستان کې د راستنېدونکو وضعیت",
    "افغانستان کې د پناه غوښتونکو وضعیت",
    "افغانستان کې د اقلیتونو وضعیت",
    "افغانستان کې د مذهبي لږکیو وضعیت",
    "افغانستان کې د دیني عالمانو وضعیت",
    "افغانستان کې د ښوونکو وضعیت",
    "افغانستان کې د محصلینو وضعیت",
    "افغانستان کې د کارګرانو وضعیت",
    "افغانستان کې د بزګرانو وضعیت",
    "افغانستان کې د سوداګرو وضعیت",
    "افغانستان کې د پانګوالو وضعیت",
    "افغانستان کې د ښځینه کارکوونکو وضعیت",
    "افغانستان کې د ماشومانو خوندیتوب",
    "افغانستان کې د ښځو خوندیتوب",
    "افغانستان کې د نجونو خوندیتوب",
    "افغانستان کې د بشري امنیت",
    "افغانستان کې د خوړو خوندیتوب",
    "افغانستان کې د اوبو خوندیتوب",
    "افغانستان کې د انرژۍ خوندیتوب",
    "افغانستان کې د سرحدي امنیت",
    "افغانستان کې د ملي امنیت",
    "افغانستان کې د عامه امنیت",
    "افغانستان کې د ټولنیز امنیت",
    "افغانستان کې د اقتصادي امنیت",
    "افغانستان کې د روغتیا امنیت",
    "افغانستان کې د خوراکي امنیت",
    "افغانستان کې د اقلیم امنیت",
    "افغانستان کې د چاپېریال امنیت",
    "افغانستان کې د بشري امنیت وضعیت",
    "افغانستان کې د سیمه ییز امنیت",
    "افغانستان کې د نړیوال امنیت",
    "افغانستان کې د سولې او ثبات",
    "افغانستان کې د جګړې او سولې",
    "افغانستان کې د تاوتریخوالي",
    "افغانستان کې د سیاسي تاوتریخوالي",
    "افغانستان کې د کورني تاوتریخوالي",
    "افغانستان کې د ښځو پر وړاندې تاوتریخوالی",
    "افغانستان کې د ماشومانو پر وړاندې تاوتریخوالی",
    "افغانستان کې د بشري قاچاق",
    "افغانستان کې د مخدره موادو قاچاق",
    "افغانستان کې د وسلو قاچاق",
    "افغانستان کې د انسانانو قاچاق",
    "افغانستان کې د سرحدي قاچاق",
    "افغانستان کې د اقتصادي جرمونو",
    "افغانستان کې د مالي جرمونو",
    "افغانستان کې د سایبري جرمونو",
    "افغانستان کې د انټرنېټ جرمونو",
    "افغانستان کې د مخابراتي جرمونو",
    "افغانستان کې د جعلي اسنادو",
    "افغانستان کې د جعلکارۍ",
    "افغانستان کې د اختلاس",
    "افغانستان کې د فساد ضد مبارزه",
    "افغانستان کې د قانون حاکمیت",
    "افغانستان کې د عدالت نظام",
    "افغانستان کې د قضایي نظام",
    "افغانستان کې د حقوقي نظام",
    "افغانستان کې د قانوني بدلونونو",
    "افغانستان کې د نوو قوانینو",
    "افغانستان کې د فرمانونو",
    "افغانستان کې د رسمي پرېکړو",
    "افغانستان کې د حکومتي اعلانونو",
    "افغانستان کې د دولتي ادارو",
    "افغانستان کې د دولتي کارکوونکو",
    "افغانستان کې د دولتي خدماتو",
    "افغانستان کې د عامه خدماتو",
    "افغانستان کې د ښاروالۍ خدماتو",
    "افغانستان کې د برېښنا خدماتو",
    "افغانستان کې د اوبو خدماتو",
    "افغانستان کې د روغتیا خدماتو",
    "افغانستان کې د ښوونې خدماتو",
    "افغانستان کې د ترانسپورت خدماتو",
    "افغانستان کې د مخابراتو خدماتو",
    "افغانستان کې د بانکي خدماتو",
    "افغانستان کې د مالي خدماتو",
    "افغانستان کې د انټرنېټ خدماتو",
    "افغانستان کې د پوستې خدماتو",
    "افغانستان کې د پاسپورټ خدماتو",
    "افغانستان کې د تذکرو خدماتو",
    "افغانستان کې د ویزو خدماتو",
    "افغانستان کې د سفر اسنادو",
    "افغانستان کې د پاسپورټ ستونزې",
    "افغانستان کې د تذکرو ستونزې",
    "افغانستان کې د ویزو ستونزې",
    "افغانستان کې د سفارتونو خدمات",
    "افغانستان کې د قونسلګریو خدمات",
    "افغانستان کې د کډوالو اسناد",
    "افغانستان کې د مهاجرینو اسناد",
    "افغانستان کې د پناه غوښتونکو اسناد",
    "افغانستان کې د راستنېدونکو اسناد",
    "افغانستان کې د سرحدي تګ راتګ",
    "افغانستان کې د مسافرو تګ راتګ",
    "افغانستان کې د الوتنو",
    "افغانستان کې د هوايي ډګرونو",
    "افغانستان کې د کابل هوايي ډګر",
    "افغانستان کې د کندهار هوايي ډګر",
    "افغانستان کې د هرات هوايي ډګر",
    "افغانستان کې د مزار هوايي ډګر",
    "افغانستان کې د جلال آباد هوايي ډګر",
    "افغانستان کې د هوايي چلند",
    "افغانستان کې د هوايي شرکتونو",
    "افغانستان کې د الوتکو",
    "افغانستان کې د هوايي سفر",
    "افغانستان کې د ځمکني سفر",
    "افغانستان کې د رېل ګاډو",
    "افغانستان کې د بسونو",
    "افغانستان کې د ټرانسپورټ",
    "افغانستان کې د ترافیکي پېښو",
    "افغانستان کې د سړکونو پېښې",
    "افغانستان کې د لویو لارو پېښې",
    "افغانستان کې د پلونو",
    "افغانستان کې د تونلونو",
    "افغانستان کې د سړکونو رغونه",
    "افغانستان کې د سړکونو جوړونه",
    "افغانستان کې د پلونو جوړونه",
    "افغانستان کې د تونلونو جوړونه",
    "افغانستان کې د بنسټیزو پروژو",
    "افغانستان کې د پراختیايي پروژو",
    "افغانستان کې د بیارغونې پروژو",
    "افغانستان کې د ملي پروژو",
    "افغانستان کې د سیمه ییزو پروژو",
    "افغانستان کې د نړیوالو پروژو",
    "افغانستان کې د پانګونې پروژو",
    "افغانستان کې د انرژۍ پروژو",
    "افغانستان کې د اوبو پروژو",
    "افغانستان کې د کرنې پروژو",
    "افغانستان کې د روغتیا پروژو",
    "افغانستان کې د تعلیم پروژو",
    "افغانستان کې د کانونو پروژو",
    "افغانستان کې د ترانسپورت پروژو",
    "افغانستان کې د مخابراتو پروژو",
    "افغانستان کې د برېښنا پروژو",
    "افغانستان کې د اوبو بندونو پروژو",
    "افغانستان کې د لمریزې برېښنا پروژو",
    "افغانستان کې د بادي برېښنا پروژو",
    "افغانستان کې د هایدرو برېښنا پروژو",
    "افغانستان کې د طبیعي ګاز پروژو",
    "افغانستان کې د نفتو پروژو",
    "افغانستان کې د معدني سرچینو پروژو",
    "افغانستان کې د لیتیم کانونو",
    "افغانستان کې د مسو کانونو",
    "افغانستان کې د سرو زرو کانونو",
    "افغانستان کې د اوسپنې کانونو",
    "افغانستان کې د ډبرو سکرو کانونو",
    "افغانستان کې د قیمتي ډبرو کانونو",
    "افغانستان کې د لاجوردو کانونو",
    "افغانستان کې د زمردو کانونو",
    "افغانستان کې د کرومایټ کانونو",
    "افغانستان کې د مرمرو کانونو",
    "افغانستان کې د کانونو قراردادونه",
    "افغانستان کې د کانونو استخراج",
    "افغانستان کې د کانونو پانګونه",
    "افغانستان کې د کانونو عواید",
    "افغانستان کې د کانونو قانون",
    "افغانستان کې د کانونو وزارت اعلانونه",
    "افغانستان کې د طبیعي سرچینو مدیریت",
    "افغانستان کې د اوبو مدیریت",
    "افغانستان کې د سیندونو",
    "افغانستان کې د آمو سیند",
    "افغانستان کې د هلمند سیند",
    "افغانستان کې د کابل سیند",
    "افغانستان کې د کونړ سیند",
    "افغانستان کې د پنجشیر سیند",
    "افغانستان کې د هریرود سیند",
    "افغانستان کې د بندونو",
    "افغانستان کې د اوبو بندونه",
    "افغانستان کې د اوبو زېرمو",
    "افغانستان کې د اوبو وېش",
    "افغانستان کې د اوبو حق",
    "افغانستان کې د اوبو شخړې",
    "افغانستان کې د سرحدي اوبو",
    "افغانستان کې د ایران د اوبو حق",
    "افغانستان کې د پاکستان د اوبو حق",
    "افغانستان کې د منځنۍ آسیا اوبه",
    "افغانستان کې د اقلیم بدلون اغېزې",
    "افغانستان کې د طبیعي سرچینو شخړې",
    "افغانستان کې د چاپېریال ککړتیا",
    "افغانستان کې د هوا ککړتیا",
    "افغانستان کې د اوبو ککړتیا",
    "افغانستان کې د ځمکې تخریب",
    "افغانستان کې د خاورې تخریب",
    "افغانستان کې د ځنګلونو ساتنه",
    "افغانستان کې د وحشي ژوو ساتنه",
    "افغانستان کې د ژوو قاچاق",
    "افغانستان کې د نباتاتو ساتنه",
    "افغانستان کې د ملي پارکونو",
    "افغانستان کې د طبیعي سیمو ساتنه",
    "افغانستان کې د چاپېریالي قوانینو",
    "افغانستان کې د چاپېریالي پالیسۍ",
    "افغانستان کې د اقلیمي پالیسۍ",
    "افغانستان کې د نړیوالو اقلیمي مرستو",
    "افغانستان کې د اقلیم مالي ملاتړ",
    "افغانستان کې د طبیعي پېښو خبرداری",
    "افغانستان کې د هوا پېژندنې",
    "افغانستان کې د هوا حالاتو",
    "افغانستان کې د بارانونو",
    "افغانستان کې د واورو",
    "افغانستان کې د توپانونو",
    "افغانستان کې د تودوخې څپې",
    "افغانستان کې د یخنۍ څپې",
    "افغانستان کې د زلزلې خبرداری",
    "افغانستان کې د سېلاب خبرداری",
    "افغانستان کې د وچکالۍ خبرداری",
    "افغانستان کې د واورې ښوېدنې خبرداری",
    "افغانستان کې د طبیعي خطرونو",
    "افغانستان کې د بیړني حالت",
    "افغانستان کې د بیړنیو خدماتو",
    "افغانستان کې د ژغورنې عملیات",
    "افغانستان کې د ژغورنې ډلې",
    "افغانستان کې د مرستندویه ډلو",
    "افغانستان کې د بشري مرستو رسونه",
    "افغانستان کې د خوراکي توکو وېش",
    "افغانستان کې د درملو وېش",
    "افغانستان کې د جامو وېش",
    "افغانستان کې د سرپناه مرستې",
    "افغانستان کې د ژمي مرستې وېش",
    "افغانستان کې د ماشومانو مرستې",
    "افغانستان کې د ښځو مرستې",
    "افغانستان کې د معلولینو مرستې",
    "افغانستان کې د کډوالو مرستې",
    "افغانستان کې د بې ځایه شویو مرستې",
    "افغانستان کې د راستنېدونکو مرستې",
    "افغانستان کې د پناه غوښتونکو مرستې",
    "افغانستان کې د نړیوالو مرستندویه ادارو",
    "افغانستان کې د مرستو کمښت",
    "افغانستان کې د مرستو ځنډ",
    "افغانستان کې د مرستو بندېدل",
    "افغانستان کې د مرستو دوام",
    "افغانستان کې د مرستو زیاتوالی",
    "افغانستان کې د مرستو غوښتنه",
    "افغانستان کې د مرستو ژمنې",
    "افغانستان کې د مرستو بودیجه",
    "افغانستان کې د مرستو شفافیت",
    "افغانستان کې د مرستو فساد",
    "افغانستان کې د مرستو وېش ستونزې",
    "افغانستان کې د بشري اړتیاوو",
    "افغانستان کې د بشري اړتیاوو ارزونه",
    "افغانستان کې د بشري وضعیت راپور",
    "افغانستان کې د ملګرو ملتونو راپور",
    "افغانستان کې د نړیوال بانک راپور",
    "افغانستان کې د یوناما راپور",
    "افغانستان کې د یونیسف راپور",
    "افغانستان کې د روغتیا نړیوال سازمان راپور",
    "افغانستان کې د بشري حقونو راپور",
    "افغانستان کې د ښځو حقونو راپور",
    "افغانستان کې د ماشومانو حقونو راپور",
    "افغانستان کې د کډوالو راپور",
    "افغانستان کې د اقتصاد راپور",
    "افغانستان کې د امنیت راپور",
    "افغانستان کې د ښوونې راپور",
    "افغانستان کې د روغتیا راپور",
    "افغانستان کې د کرنې راپور",
    "افغانستان کې د اقلیم راپور",
    "افغانستان کې د طبیعي پېښو راپور",
    "افغانستان کې د رسنیو راپور",
    "افغانستان کې د سوداګرۍ راپور",
    "افغانستان کې د پانګونې راپور",
    "افغانستان کې د بشري بحران راپور",
    "افغانستان کې د اقتصادي بحران راپور",
    "افغانستان کې د کډوالو بحران راپور",
    "افغانستان کې د ښځو وضعیت راپور",
    "افغانستان کې د نجونو تعلیم راپور",
    "افغانستان کې د امنیتي پېښو راپور",
    "افغانستان کې د سرحدي شخړو راپور",
    "افغانستان کې د نړیوالو اړیکو راپور",
    "افغانستان کې د سیاسي تحولاتو راپور",
    "افغانستان کې د حکومتي پرېکړو راپور",
    "افغانستان کې د رسمي اعلانونو راپور",
    "افغانستان کې د ملي او نړیوالو خبرونو",
    "افغانستان کې د تازه خبرونو",
    "افغانستان کې د وروستیو خبرونو",
    "افغانستان کې د نن ورځې خبرونه",
    "افغانستان کې د مهمو خبرونو",
    "افغانستان کې د عاجلو خبرونو",
    "افغانستان کې د ځانګړو راپورونو",
    "افغانستان کې د څېړنیزو راپورونو",
    "افغانستان کې د خبري کنفرانسونو",
    "افغانستان کې د مطبوعاتي اعلامیو",
    "افغانستان کې د رسمي سرچینو",
    "افغانستان کې د نړیوالو سرچینو",
    "افغانستان کې د سیمه ییزو سرچینو",
    "افغانستان کې د خبریالانو راپورونه",
    "افغانستان کې د رسنیو راپورونه",
    "افغانستان کې د نړیوالو رسنیو راپورونه",
    "افغانستان کې د افغان رسنیو راپورونه",
    "افغانستان کې د پښتو رسنیو راپورونه",
    "افغانستان کې د دري رسنیو راپورونه",
    "افغانستان کې د نړیوالو خبري اژانسونو راپورونه",
    "افغانستان کې د رویټرز راپور",
    "افغانستان کې د اسوشیټیډ پرېس راپور",
    "افغانستان کې د فرانس پرېس راپور",
    "افغانستان کې د بي بي سي راپور",
    "افغانستان کې د الجزیرې راپور",
    "افغانستان کې د امریکا غږ راپور",
    "افغانستان کې د ازادۍ راډیو راپور",
    "افغانستان کې د طلوع نیوز راپور",
    "افغانستان کې د آریانا نیوز راپور",
    "افغانستان کې د پژواک راپور",
    "افغانستان کې د خامه پرېس راپور",
    "افغانستان کې د هشت صبح راپور",
    "افغانستان کې د کابل ناو راپور",
    "افغانستان کې د امو تلویزیون راپور",
    "افغانستان کې د شمشاد تلویزیون راپور",
    "افغانستان کې د افغانستان انټرنشنل راپور",
    "افغانستان کې د اطلاعات روز راپور",
    "افغانستان کې د افغانستان خبرونه",
    "افغانستان خبرونه",
    "افغان خبرونه",
    "د افغانستان تازه خبرونه",
    "د افغانستان مهم خبرونه",
    "د افغانستان عاجل خبرونه",
    "د افغانستان ننني خبرونه",
    "د افغانستان نړیوال خبرونه",
    "د افغانستان سیمه ییز خبرونه",
    "د افغانستان سیاسي خبرونه",
    "د افغانستان اقتصادي خبرونه",
    "د افغانستان امنیتي خبرونه",
    "د افغانستان بشري خبرونه",
    "د افغانستان کډوالو خبرونه",
    "د افغانستان ښځو خبرونه",
    "د افغانستان ښوونې خبرونه",
    "د افغانستان روغتیا خبرونه",
    "د افغانستان کرنې خبرونه",
    "د افغانستان سوداګرۍ خبرونه",
    "د افغانستان سپورټ خبرونه",
    "د افغانستان فرهنګي خبرونه",
    "د افغانستان طبیعي پېښو خبرونه",
    "د افغانستان سرحدي خبرونه",
    "د افغانستان نړیوالې اړیکې",
    "د افغانستان او پاکستان اړیکې",
    "د افغانستان او ایران اړیکې",
    "د افغانستان او چین اړیکې",
    "د افغانستان او هند اړیکې",
    "د افغانستان او روسیې اړیکې",
    "د افغانستان او امریکا اړیکې",
    "د افغانستان او ملګرو ملتونو اړیکې",
    "د افغانستان او نړیوالې ټولنې اړیکې",
    "د افغانستان په اړه د نړۍ خبرونه",
    "د افغانانو په اړه نړیوال خبرونه",
    "د افغان کډوالو په اړه خبرونه",
    "د افغان مهاجرینو په اړه خبرونه",
    "د افغانستان په اړه د ملګرو ملتونو راپور",
    "د افغانستان په اړه د نړیوال بانک راپور",
    "د افغانستان په اړه د بشري حقونو راپور",
    "د افغانستان په اړه د ښځو حقونو راپور",
    "د افغانستان په اړه د ماشومانو راپور",
    "د افغانستان په اړه د کډوالو راپور",
    "د افغانستان په اړه د اقتصاد راپور",
    "د افغانستان په اړه د امنیت راپور",
    "د افغانستان په اړه د ښوونې راپور",
    "د افغانستان په اړه د روغتیا راپور",
    "د افغانستان په اړه د کرنې راپور",
    "د افغانستان په اړه د اقلیم راپور",
    "د افغانستان په اړه د نړیوالو رسنیو راپور",
    "د افغانستان په اړه د نړیوالو خبري اژانسونو راپور",
    "د افغانستان په اړه د سیمه ییزو رسنیو راپور",
    "د افغانستان په اړه د افغان رسنیو راپور",
    "د افغانستان په اړه د پښتو رسنیو راپور",
    "د افغانستان په اړه د دري رسنیو راپور",
    "د افغانستان په اړه د نړیوالو ادارو راپور",
    "د افغانستان په اړه د رسمي سرچینو راپور",
    "د افغانستان په اړه د څېړنیزو ادارو راپور",
    "د افغانستان په اړه د بشري مرستو راپور",
    "د افغانستان په اړه د طبیعي پېښو راپور",
    "د افغانستان په اړه د سرحدي شخړو راپور",
    "د افغانستان په اړه د سیاسي تحولاتو راپور",
    "د افغانستان په اړه د اقتصادي تحولاتو راپور",
    "د افغانستان په اړه د امنیتي تحولاتو راپور",
    "د افغانستان په اړه د بشري وضعیت راپور",
    "د افغانستان په اړه د ښځو وضعیت راپور",
    "د افغانستان په اړه د نجونو تعلیم راپور",
    "د افغانستان په اړه د کډوالو وضعیت راپور",
    "د افغانستان په اړه د راستنېدونکو وضعیت راپور",
    "د افغانستان په اړه د داخلي بې ځایه شویو وضعیت راپور",
    "د افغانستان په اړه د نړیوالو مرستو راپور",
    "د افغانستان په اړه د نړیوالو بندیزونو راپور",
    "د افغانستان په اړه د رسمیت پېژندنې راپور",
    "د افغانستان په اړه د ډیپلوماسۍ راپور",
    "د افغانستان په اړه د سوداګرۍ راپور",
    "د افغانستان په اړه د پانګونې راپور",
    "د افغانستان په اړه د کانونو راپور",
    "د افغانستان په اړه د انرژۍ راپور",
    "د افغانستان په اړه د اوبو راپور",
    "د افغانستان په اړه د چاپېریال راپور",
    "د افغانستان په اړه د کرنې راپور",
    "د افغانستان په اړه د سپورټ راپور",
    "د افغانستان په اړه د فرهنګ راپور",
    "د افغانستان په اړه د رسنیو راپور",
    "د افغانستان په اړه د خبریالانو راپور",
    "د افغانستان په اړه د بشري حقونو راپور",
    "د افغانستان په اړه د ښځو حقونو راپور",
    "د افغانستان په اړه د ماشومانو حقونو راپور",
    "د افغانستان په اړه د اقلیتونو حقونو راپور",
    "د افغانستان په اړه د مذهبي لږکیو راپور",
    "د افغانستان په اړه د امنیتي پېښو راپور",
    "د افغانستان په اړه د ترهګرۍ راپور",
    "د افغانستان په اړه د داعش راپور",
    "د افغانستان په اړه د القاعده راپور",
    "د افغانستان په اړه د طالبانو راپور",
    "د افغانستان په اړه د اسلامي امارت راپور",
    "د افغانستان په اړه د حکومت راپور",
    "د افغانستان په اړه د ملي امنیت راپور",
    "د افغانستان په اړه د سرحدي امنیت راپور",
    "د افغانستان په اړه د سیمه ییز امنیت راپور",
    "د افغانستان په اړه د نړیوال امنیت راپور",
    "د افغانستان په اړه د سولې راپور",
    "د افغانستان په اړه د جګړې راپور",
    "د افغانستان په اړه د مذاکراتو راپور",
    "د افغانستان په اړه د سیمه ییزو همکاریو راپور",
    "د افغانستان په اړه د نړیوالو همکاریو راپور",
    "د افغانستان په اړه د سیمه ییز اتصال راپور",
    "د افغانستان په اړه د ټاپي پروژې راپور",
    "د افغانستان په اړه د کاسا زر پروژې راپور",
    "د افغانستان په اړه د لاجوردو لارې راپور",
    "د افغانستان په اړه د واخان دهلیز راپور",
    "د افغانستان په اړه د ډیورنډ کرښې راپور",
    "د افغانستان په اړه د تورخم راپور",
    "د افغانستان په اړه د سپین بولدک راپور",
    "د افغانستان په اړه د چمن راپور",
    "د افغانستان په اړه د اسلام قلعه راپور",
    "د افغانستان په اړه د حیرتان راپور",
    "د افغانستان په اړه د شېرخان بندر راپور",
    "د افغانستان په اړه د اقینې راپور",
    "د افغانستان په اړه د تورغونډۍ راپور",
    "د افغانستان په اړه د سرحدي سوداګرۍ راپور",
    "د افغانستان په اړه د ترانزیټ راپور",
    "د افغانستان په اړه د صادراتو راپور",
    "د افغانستان په اړه د وارداتو راپور",
    "د افغانستان په اړه د ګمرکونو راپور",
    "د افغانستان په اړه د بندرونو راپور",
    "د افغانستان په اړه د رېل پټلۍ راپور",
    "د افغانستان په اړه د لویو لارو راپور",
    "د افغانستان په اړه د برېښنا راپور",
    "د افغانستان په اړه د اوبو پروژو راپور",
    "د افغانستان په اړه د کانونو پروژو راپور",
    "د افغانستان په اړه د کرنې پروژو راپور",
    "د افغانستان په اړه د روغتیا پروژو راپور",
    "د افغانستان په اړه د ښوونې پروژو راپور",
    "د افغانستان په اړه د پانګونې پروژو راپور",
    "د افغانستان په اړه د بیارغونې پروژو راپور",
    "د افغانستان په اړه د پراختیايي پروژو راپور",
    "د افغانستان په اړه د بشري مرستو پروژو راپور",
    "د افغانستان په اړه د طبیعي سرچینو راپور",
    "د افغانستان په اړه د چاپېریال ساتنې راپور",
    "د افغانستان په اړه د اقلیم بدلون راپور",
    "د افغانستان په اړه د وچکالۍ راپور",
    "د افغانستان په اړه د سیلابونو راپور",
    "د افغانستان په اړه د زلزلې راپور",
    "د افغانستان په اړه د واورې ښوېدنې راپور",
    "د افغانستان په اړه د هوا حالاتو راپور",
    "د افغانستان په اړه د طبیعي پېښو مدیریت راپور",
    "د افغانستان په اړه د بیړنیو مرستو راپور",
    "د افغانستان په اړه د ژمي مرستو راپور",
    "د افغانستان په اړه د خوراکي مرستو راپور",
    "د افغانستان په اړه د روغتیايي مرستو راپور",
    "د افغانستان په اړه د تعلیمي مرستو راپور",
    "د افغانستان په اړه د سرپناه مرستو راپور",
    "د افغانستان په اړه د ماشومانو مرستو راپور",
    "د افغانستان په اړه د ښځو مرستو راپور",
    "د افغانستان په اړه د معلولینو مرستو راپور",
    "د افغانستان په اړه د کډوالو مرستو راپور",
    "د افغانستان په اړه د بې ځایه شویو مرستو راپور",
    "د افغانستان په اړه د راستنېدونکو مرستو راپور",
    "د افغانستان په اړه د پناه غوښتونکو مرستو راپور",
    "د افغانستان په اړه د نړیوالو مرستندویه ادارو راپور",
    "د افغانستان په اړه د مرستو کمښت راپور",
    "د افغانستان په اړه د مرستو ځنډ راپور",
    "د افغانستان په اړه د مرستو بندېدو راپور",
    "د افغانستان په اړه د مرستو دوام راپور",
    "د افغانستان په اړه د مرستو زیاتوالي راپور",
    "د افغانستان په اړه د مرستو غوښتنې راپور",
    "د افغانستان په اړه د مرستو ژمنو راپور",
    "د افغانستان په اړه د مرستو بودیجې راپور",
    "د افغانستان په اړه د مرستو شفافیت راپور",
    "د افغانستان په اړه د مرستو فساد راپور",
    "د افغانستان په اړه د مرستو وېش ستونزې راپور",
    "د افغانستان په اړه د بشري اړتیاوو راپور",
    "د افغانستان په اړه د بشري وضعیت ارزونه",
    "د افغانستان په اړه د بشري بحران راپور",
    "د افغانستان په اړه د اقتصادي بحران راپور",
    "د افغانستان په اړه د کډوالو بحران راپور",
    "د افغانستان په اړه د ښځو وضعیت راپور",
    "د افغانستان په اړه د نجونو تعلیم راپور",
    "د افغانستان په اړه د امنیتي پېښو راپور",
    "د افغانستان په اړه د سرحدي شخړو راپور",
    "د افغانستان په اړه د نړیوالو اړیکو راپور",
    "د افغانستان په اړه د سیاسي تحولاتو راپور",
    "د افغانستان په اړه د حکومتي پرېکړو راپور",
    "د افغانستان په اړه د رسمي اعلانونو راپور",
    "د افغانستان په اړه د تازه خبرونو راپور",
    "د افغانستان په اړه د وروستیو خبرونو راپور",
    "د افغانستان په اړه د نن ورځې خبرونه",
    "د افغانستان په اړه د مهمو خبرونو راپور",
    "د افغانستان په اړه د عاجلو خبرونو راپور",
    "د افغانستان په اړه ځانګړی راپور",
    "د افغانستان په اړه څېړنیز راپور",
    "د افغانستان په اړه خبري کنفرانس",
    "د افغانستان په اړه مطبوعاتي اعلامیه",
    "د افغانستان په اړه رسمي سرچینه",
    "د افغانستان په اړه نړیواله سرچینه",
    "د افغانستان په اړه سیمه ییزه سرچینه",
    "د افغانستان په اړه د خبریالانو راپور",
    "د افغانستان په اړه د رسنیو راپور",
    "د افغانستان په اړه د نړیوالو رسنیو راپور",
    "د افغانستان په اړه د افغان رسنیو راپور",
    "د افغانستان په اړه د پښتو رسنیو راپور",
    "د افغانستان په اړه د دري رسنیو راپور",
    "د افغانستان په اړه د نړیوالو خبري اژانسونو راپور",
    "د افغانستان په اړه د رویټرز راپور",
    "د افغانستان په اړه د اسوشیټیډ پرېس راپور",
    "د افغانستان په اړه د فرانس پرېس راپور",
    "د افغانستان په اړه د بي بي سي راپور",
    "د افغانستان په اړه د الجزیرې راپور",
    "د افغانستان په اړه د امریکا غږ راپور",
    "د افغانستان په اړه د ازادۍ راډیو راپور",
    "د افغانستان په اړه د طلوع نیوز راپور",
    "د افغانستان په اړه د آریانا نیوز راپور",
    "د افغانستان په اړه د پژواک راپور",
    "د افغانستان په اړه د خامه پرېس راپور",
    "د افغانستان په اړه د هشت صبح راپور",
    "د افغانستان په اړه د کابل ناو راپور",
    "د افغانستان په اړه د امو تلویزیون راپور",
    "د افغانستان په اړه د شمشاد تلویزیون راپور",
    "د افغانستان په اړه د افغانستان انټرنشنل راپور",
    "د افغانستان په اړه د اطلاعات روز راپور",
    "افغانستان در",
    "افغانستان و",
    "افغانستان با",
    "افغانستان از",
    "افغانستان برای",
    "افغانستان علیه",
    "افغانستان درباره",
    "افغانستان در مورد",
    "افغانستان در رابطه با",
    "افغانستان در پی",
    "افغانستان پس از",
    "افغانستان پیش از",
    "افغانستان امروز",
    "افغانستان تازه",
    "افغانستان خبر",
    "افغان ها",
    "افغانان",
    "کابل افغانستان",
    "طالبان افغانستان",
    "حکومت افغانستان",
    "دولت افغانستان",
    "اقتصاد افغانستان",
    "سیاست افغانستان",
    "امنیت افغانستان",
    "زنان افغانستان",
    "دختران افغانستان",
    "مهاجران افغان",
    "پناهجویان افغان",
    "پناهندگان افغان",
    "بازگشت مهاجران افغان",
    "اخراج مهاجران افغان",
    "مرز افغانستان",
    "مرزهای افغانستان",
    "روابط افغانستان و پاکستان",
    "روابط افغانستان و ایران",
    "روابط افغانستان و چین",
    "روابط افغانستان و هند",
    "روابط افغانستان و روسیه",
    "روابط افغانستان و آمریکا",
    "روابط افغانستان با سازمان ملل",
    "افغانستان و سازمان ملل",
    "افغانستان و طالبان",
    "افغانستان و داعش",
    "افغانستان و القاعده",
    "افغانستان و حقوق بشر",
    "افغانستان و حقوق زنان",
    "افغانستان و آموزش دختران",
    "افغانستان و پناهجویان",
    "افغانستان و مهاجران",
    "افغانستان و کمک های بشردوستانه",
    "افغانستان و کمک های بین المللی",
    "افغانستان و بحران اقتصادی",
    "افغانستان و بحران انسانی",
    "افغانستان و تغییرات اقلیمی",
    "افغانستان و خشکسالی",
    "افغانستان و سیلاب",
    "افغانستان و زلزله",
    "افغانستان و تجارت",
    "افغانستان و سرمایه گذاری",
    "افغانستان و معادن",
    "افغانستان و انرژی",
    "افغانستان و آب",
    "افغانستان و کشاورزی",
    "افغانستان و امنیت مرزی",
    "افغانستان و درگیری مرزی",
    "افغانستان و حملات پاکستان",
    "افغانستان و حملات هوایی پاکستان",
    "افغانستان و مهاجران بازگشتی",
    "افغانستان و بازگشت پناهجویان",
    "افغانستان و اخراج مهاجران",
    "افغانستان و وضعیت زنان",
    "افغانستان و وضعیت دختران",
    "افغانستان و وضعیت کودکان",
    "افغانستان و وضعیت رسانه ها",
    "افغانستان و وضعیت خبرنگاران",
    "افغانستان و وضعیت اقتصادی",
    "افغانستان و وضعیت امنیتی",
    "افغانستان و وضعیت سیاسی",
    "افغانستان و وضعیت انسانی",
    "افغانستان و وضعیت آموزشی",
    "افغانستان و وضعیت صحی",
    "افغانستان و وضعیت کشاورزی",
    "افغانستان و وضعیت تجاری",
    "افغانستان و وضعیت مهاجران",
    "افغانستان و وضعیت پناهجویان",
    "افغانستان و وضعیت بیجاشدگان",
    "افغانستان و وضعیت بازگشت کنندگان",
    "افغانستان و وضعیت اقلیت ها",
    "افغانستان و وضعیت مذهبی",
    "افغانستان و وضعیت فرهنگی",
    "افغانستان و وضعیت ورزشی",
    "افغانستان و وضعیت محیط زیست",
    "افغانستان و وضعیت منابع طبیعی",
    "افغانستان و وضعیت آب و هوا",
    "افغانستان و وضعیت حوادث طبیعی",
    "افغانستان و وضعیت کمک های بشردوستانه",
    "افغانستان و وضعیت سازمان ملل",
    "افغانستان و وضعیت جامعه جهانی",
    "افغانستان و وضعیت روابط خارجی",
    "افغانستان و وضعیت دیپلماسی",
    "افغانستان و وضعیت تجارت خارجی",
    "افغانستان و وضعیت سرمایه گذاری خارجی",
    "افغانستان و وضعیت ترانزیت",
    "افغانستان و وضعیت صادرات",
    "افغانستان و وضعیت واردات",
    "افغانستان و وضعیت گمرکات",
    "افغانستان و وضعیت بنادر",
    "افغانستان و وضعیت راه آهن",
    "افغانستان و وضعیت شاهراه ها",
    "افغانستان و وضعیت برق",
    "افغانستان و وضعیت آب",
    "افغانستان و وضعیت معادن",
    "افغانستان و وضعیت منابع طبیعی",
    "افغانستان و وضعیت زراعت",
    "افغانستان و وضعیت مالداری",
    "افغانستان و وضعیت صنعت",
    "افغانستان و وضعیت خدمات",
    "افغانستان و وضعیت بانکداری",
    "افغانستان و وضعیت پولی",
    "افغانستان و وضعیت افغانی",
    "افغانستان و وضعیت نرخ ارز",
    "افغانستان و وضعیت قیمت ها",
    "افغانستان و وضعیت تورم",
    "افغانستان و وضعیت بیکاری",
    "افغانستان و وضعیت فقر",
    "افغانستان و وضعیت گرسنگی",
    "افغانستان و وضعیت سوء تغذیه",
    "افغانستان و وضعیت صحت",
    "افغانستان و وضعیت شفاخانه ها",
    "افغانستان و وضعیت دارو",
    "افغانستان و وضعیت واکسین",
    "افغانستان و وضعیت پولیو",
    "افغانستان و وضعیت آموزش",
    "افغانستان و وضعیت مکاتب",
    "افغانستان و وضعیت دانشگاه ها",
    "افغانستان و وضعیت مدارس",
    "افغانستان و وضعیت معلمان",
    "افغانستان و وضعیت دانشجویان",
    "افغانستان و وضعیت خبرنگاران",
    "افغانستان و وضعیت آزادی رسانه ها",
    "افغانستان و وضعیت آزادی بیان",
    "افغانستان و وضعیت حقوق بشر",
    "افغانستان و وضعیت حقوق زنان",
    "افغانستان و وضعیت حقوق کودکان",
    "افغانستان و وضعیت حقوق اقلیت ها",
    "افغانستان و وضعیت عدالت",
    "افغانستان و وضعیت قانون",
    "افغانستان و وضعیت فساد",
    "افغانستان و وضعیت حکومتداری",
    "افغانستان و وضعیت امنیت",
    "افغانستان و وضعیت تروریسم",
    "افغانستان و وضعیت داعش",
    "افغانستان و وضعیت القاعده",
    "افغانستان و وضعیت طالبان",
    "افغانستان و وضعیت امارت اسلامی",
    "افغانستان و وضعیت حکومت",
    "افغانستان و وضعیت نیروهای امنیتی",
    "افغانستان و وضعیت پولیس",
    "افغانستان و وضعیت اردو",
    "افغانستان و وضعیت مرزها",
    "افغانستان و وضعیت گذرگاه ها",
    "افغانستان و وضعیت تورخم",
    "افغانستان و وضعیت سپین بولدک",
    "افغانستان و وضعیت چمن",
    "افغانستان و وضعیت اسلام قلعه",
    "افغانستان و وضعیت حیرتان",
    "افغانستان و وضعیت شیرخان بندر",
    "افغانستان و وضعیت آقینه",
    "افغانستان و وضعیت تورغندی",
    "افغانستان و وضعیت خط دیورند",
    "افغانستان و وضعیت آب های مرزی",
    "افغانستان و وضعیت رودخانه ها",
    "افغانستان و وضعیت بندها",
    "افغانستان و وضعیت سدها",
    "افغانستان و وضعیت خشکسالی",
    "افغانستان و وضعیت سیلاب",
    "افغانستان و وضعیت زلزله",
    "افغانستان و وضعیت برفکوچ",
    "افغانستان و وضعیت تغییرات اقلیمی",
    "افغانستان و وضعیت آلودگی محیط زیست",
    "افغانستان و وضعیت جنگل ها",
    "افغانستان و وضعیت حیات وحش",
    "افغانستان و وضعیت پارک های ملی",
    "افغانستان و وضعیت میراث فرهنگی",
    "افغانستان و وضعیت آثار تاریخی",
    "افغانستان و وضعیت زبان ها",
    "افغانستان و وضعیت فرهنگ",
    "افغانستان و وضعیت هنر",
    "افغانستان و وضعیت ادبیات",
    "افغانستان و وضعیت ورزش",
    "افغانستان و وضعیت کرکت",
    "افغانستان و وضعیت فوتبال",
    "افغانستان و وضعیت بازی های المپیک",
    "افغانستان و وضعیت جوانان",
    "افغانستان و وضعیت کودکان",
    "افغانستان و وضعیت معلولان",
    "افغانستان و وضعیت بیجاشدگان داخلی",
    "افغانستان و وضعیت مهاجران بازگشتی",
    "افغانستان و وضعیت پناهجویان",
    "افغانستان و وضعیت سازمان های امدادی",
    "افغانستان و وضعیت کمک های بین المللی",
    "افغانستان و وضعیت کمک های بشردوستانه",
    "افغانستان و وضعیت بودجه کمک ها",
    "افغانستان و وضعیت توزیع کمک ها",
    "افغانستان و وضعیت بحران انسانی",
    "افغانستان و وضعیت بحران اقتصادی",
    "افغانستان و وضعیت بحران مهاجرت",
    "افغانستان و وضعیت بحران غذایی",
    "افغانستان و وضعیت بحران صحی",
    "افغانستان و وضعیت بحران آموزشی",
    "افغانستان و وضعیت بحران محیط زیست",
    "افغانستان و وضعیت بحران آب",
    "افغانستان و وضعیت بحران انرژی",
    "افغانستان و وضعیت بحران امنیتی",
    "افغانستان و وضعیت بحران سیاسی",
    "افغانستان و وضعیت بحران اجتماعی",
    "افغانستان و وضعیت بحران فرهنگی",
    "افغانستان و وضعیت بحران حقوق بشری",
    "افغانستان و وضعیت بحران زنان",
    "افغانستان و وضعیت بحران کودکان",
    "افغانستان و وضعیت بحران جوانان",
    "افغانستان و وضعیت بحران مهاجران",
    "افغانستان و وضعیت بحران بیجاشدگان",
    "افغانستان و وضعیت بحران بازگشت کنندگان",
    "افغانستان و وضعیت بحران پناهجویان",
    "افغانستان و وضعیت بحران اقلیت ها",
    "افغانستان و وضعیت بحران مذهبی",
    "افغانستان و وضعیت بحران رسانه ها",
    "افغانستان و وضعیت بحران خبرنگاران",
    "افغانستان و وضعیت بحران آزادی بیان",
    "افغانستان و وضعیت بحران حقوق بشر",
    "افغانستان و وضعیت بحران حقوق زنان",
    "افغانستان و وضعیت بحران حقوق کودکان",
    "افغانستان و وضعیت بحران حقوق اقلیت ها",
    "افغانستان و وضعیت بحران عدالت",
    "افغانستان و وضعیت بحران قانون",
    "افغانستان و وضعیت بحران فساد",
    "افغانستان و وضعیت بحران حکومتداری",
    "افغانستان و وضعیت بحران امنیت",
    "افغانستان و وضعیت بحران تروریسم",
    "افغانستان و وضعیت بحران داعش",
    "افغانستان و وضعیت بحران القاعده",
    "افغانستان و وضعیت بحران طالبان",
    "افغانستان و وضعیت بحران امارت اسلامی",
    "افغانستان و وضعیت بحران حکومت",
    "افغانستان و وضعیت بحران نیروهای امنیتی",
    "افغانستان و وضعیت بحران پولیس",
    "افغانستان و وضعیت بحران اردو",
    "افغانستان و وضعیت بحران مرزها",
    "افغانستان و وضعیت بحران گذرگاه ها",
    "افغانستان و وضعیت بحران تورخم",
    "افغانستان و وضعیت بحران سپین بولدک",
    "افغانستان و وضعیت بحران چمن",
    "افغانستان و وضعیت بحران اسلام قلعه",
    "افغانستان و وضعیت بحران حیرتان",
    "افغانستان و وضعیت بحران شیرخان بندر",
    "افغانستان و وضعیت بحران آقینه",
    "افغانستان و وضعیت بحران تورغندی",
    "افغانستان و وضعیت بحران خط دیورند",
    "افغانستان و وضعیت بحران آب های مرزی",
    "افغانستان و وضعیت بحران رودخانه ها",
    "افغانستان و وضعیت بحران بندها",
    "افغانستان و وضعیت بحران سدها",
    "افغانستان و وضعیت بحران خشکسالی",
    "افغانستان و وضعیت بحران سیلاب",
    "افغانستان و وضعیت بحران زلزله",
    "افغانستان و وضعیت بحران برفکوچ",
    "افغانستان و وضعیت بحران تغییرات اقلیمی",
    "افغانستان و وضعیت بحران آلودگی محیط زیست",
    "افغانستان و وضعیت بحران جنگل ها",
    "افغانستان و وضعیت بحران حیات وحش",
    "افغانستان و وضعیت بحران پارک های ملی",
    "افغانستان و وضعیت بحران میراث فرهنگی",
    "افغانستان و وضعیت بحران آثار تاریخی",
    "افغانستان و وضعیت بحران زبان ها",
    "افغانستان و وضعیت بحران فرهنگ",
    "افغانستان و وضعیت بحران هنر",
    "افغانستان و وضعیت بحران ادبیات",
    "افغانستان و وضعیت بحران ورزش",
    "افغانستان و وضعیت بحران کرکت",
    "افغانستان و وضعیت بحران فوتبال",
    "افغانستان و وضعیت بحران بازی های المپیک",
    "افغانستان و وضعیت بحران جوانان",
    "افغانستان و وضعیت بحران کودکان",
    "افغانستان و وضعیت بحران معلولان",
    "افغانستان و وضعیت بحران بیجاشدگان داخلی",
    "افغانستان و وضعیت بحران مهاجران بازگشتی",
    "افغانستان و وضعیت بحران پناهجویان",
    "افغانستان و وضعیت بحران سازمان های امدادی",
    "افغانستان و وضعیت بحران کمک های بین المللی",
    "افغانستان و وضعیت بحران کمک های بشردوستانه",
    "افغانستان و وضعیت بحران بودجه کمک ها",
    "افغانستان و وضعیت بحران توزیع کمک ها",
]


# د ګاونډیو او سیمې خبرونه دویم لومړیتوب لري.
# یوازې د دې هېوادونو نوم یادېدل د افغانستان خبر نه جوړوي.

REGIONAL_KEYWORDS = [
    "pakistan",
    "iran",
    "tajikistan",
    "uzbekistan",
    "turkmenistan",
    "china",
    "india",
    "russia",
    "central asia",
    "south asia",
    "durand line",
    "torkham",
    "spin boldak",
    "chaman",
    "pak afghan border",
    "iran afghan border",
    "پاکستان",
    "ایران",
    "تاجکستان",
    "ازبکستان",
    "ترکمنستان",
    "چین",
    "هند",
    "روسیه",
    "منځنۍ اسیا",
    "منځنۍ آسیا",
    "جنوبي اسیا",
    "جنوبي آسیا",
    "ډیورنډ",
    "تورخم",
    "سپین بولدک",
    "چمن",
    "پاکستان او ایران",
    "پاکستان او چین",
    "ایران او پاکستان",
    "پاکستان او هند",
    "تاجکستان او ازبکستان",
    "پاکستان در",
    "ایران در",
    "تاجکستان در",
    "ازبکستان در",
    "ترکمنستان در",
    "چین در",
    "هند در",
    "روسیه در",
    "پاکستان و ایران",
    "پاکستان و چین",
    "ایران و پاکستان",
    "پاکستان و هند",
    "تاجیکستان",
    "ازبکستان",
    "ترکمنستان",
    "آسیای مرکزی",
    "آسیای جنوبی",
    "خط دیورند",
    "گذرگاه تورخم",
    "گذرگاه چمن",
    "مرز پاکستان",
    "مرز ایران",
    "مرز تاجیکستان",
    "مرز ازبکستان",
    "مرز ترکمنستان",
    "مرز چین",
    "مرز هند",
    "مرزهای منطقه",
]


# =================================================
# RELEVANCE SCORING
# =================================================

def contains_keyword(text, keywords):

    for keyword in keywords:

        keyword = normalize_search_text(keyword)

        if not keyword:
            continue

        if keyword in text:
            return True

    return False


def get_news_priority(article):

    title = normalize_search_text(
        article.get("title", "")
    )

    description = normalize_search_text(
        article.get("description", "")
    )

    combined = f"{title} {description}"

    # Priority 0: Afghanistan-related news.
    if contains_keyword(
        combined,
        AFGHANISTAN_KEYWORDS,
    ):
        return 0

    # Priority 1: Regional news.
    if contains_keyword(
        combined,
        REGIONAL_KEYWORDS,
    ):
        return 1

    # Priority 2: Other international news.
    return 2


def is_afghanistan_news(article):

    return get_news_priority(article) == 0


def news_sort_key(article):

    priority = get_news_priority(article)

    published_at = article.get("published_at")

    timestamp = 0

    if published_at:

        try:
            date = datetime.fromisoformat(
                published_at.replace("Z", "+00:00")
            )

            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)

            timestamp = date.timestamp()

        except (ValueError, TypeError, OverflowError):
            timestamp = 0

    return (
        priority,
        0 if published_at else 1,
        -timestamp,
    )


def annotate_article_priority(article):

    priority = get_news_priority(article)

    if priority == 0:
        article["news_priority"] = "afghanistan"
        article["is_afghanistan_related"] = True

    elif priority == 1:
        article["news_priority"] = "regional"
        article["is_afghanistan_related"] = False

    else:
        article["news_priority"] = "international"
        article["is_afghanistan_related"] = False

    return article


# =================================================
# COLLECT ALL NEWS
# =================================================

def collect_news(limit_per_source=20):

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

    # Fetch all sources concurrently.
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

            results_by_id[source["id"]] = result

            articles = result.get(
                "articles", []
            )[:limit_per_source]

            all_articles.extend(articles)

    # Resolve Google News links where possible.
    all_articles = resolve_aggregator_links(
        all_articles
    )

    # Preserve source registry order in reports.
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

    # Remove duplicates, preserving separate publisher reports.
    unique_articles = deduplicate_articles(
        all_articles
    )

    # Assign priority based on actual article content.
    for article in unique_articles:
        annotate_article_priority(article)

    # Afghanistan first, regional second, international third.
    # Newest articles appear first within each group.
    unique_articles.sort(
        key=news_sort_key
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