
import re
import time
import logging
import concurrent.futures
import xml.etree.ElementTree as ET
import html

from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import (
    urlparse,
    urlunparse,
    parse_qsl,
    urlencode,
    urljoin,
)

import httpx

from app.news_sources import get_active_sources


logger = logging.getLogger("raad_ai.news")

MAX_WORKERS = 10
REQUEST_TIMEOUT = 18
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_RESOLVE_WORKERS = 5
MAX_RESOLVE_LINKS = 50

USER_AGENT = (
    "Mozilla/5.0 (compatible; RAAD-AI-NewsBot/1.0; "
    "+https://raad-ai-gkin.onrender.com)"
)


def now_utc():
    return datetime.now(timezone.utc)


# =========================================================
# GOOGLE NEWS FALLBACK FEEDS
# =========================================================

GOOGLE_FALLBACKS = {
    "tolonews": [
        "https://news.google.com/rss/search?q=site%3Atolonews.com&hl=en-US&gl=US&ceid=US%3Aen",
        "https://news.google.com/rss/search?q=TOLOnews+Afghanistan&hl=en-US&gl=US&ceid=US%3Aen",
    ],
    "ariana_news": [
        "https://news.google.com/rss/search?q=site%3Aariananews.af&hl=en-US&gl=US&ceid=US%3Aen",
    ],
    "khaama_press": [
        "https://news.google.com/rss/search?q=site%3Akhaama.com&hl=en-US&gl=US&ceid=US%3Aen",
    ],
    "pajhwok": [
        "https://news.google.com/rss/search?q=site%3Apajhwok.com&hl=en-US&gl=US&ceid=US%3Aen",
        "https://news.google.com/rss/search?q=Pajhwok+Afghanistan&hl=en-US&gl=US&ceid=US%3Aen",
    ],
    "etilaatroz": [
        "https://news.google.com/rss/search?q=site%3A8am.media&hl=fa&gl=AF&ceid=AF%3Afa",
    ],
    "bbc_pashto": [
        "https://news.google.com/rss/search?q=site%3Abbc.com%2Fpashto&hl=ps&gl=AF&ceid=AF%3Aps",
    ],
    "voa_pashto": [
        "https://news.google.com/rss/search?q=site%3Apashtovoa.com&hl=ps&gl=AF&ceid=AF%3Aps",
        "https://news.google.com/rss/search?q=VOA+Pashto+Afghanistan&hl=ps&gl=AF&ceid=AF%3Aps",
    ],
    "voa_dari": [
        "https://news.google.com/rss/search?q=site%3Adamvoa.com+OR+site%3Adarivoa.com&hl=fa&gl=AF&ceid=AF%3Afa",
    ],
    "radio_azadi": [
        "https://news.google.com/rss/search?q=site%3Aazadiradio.com+Afghanistan&hl=ps&gl=AF&ceid=AF%3Aps",
    ],
    "reuters": [
        "https://news.google.com/rss/search?q=site%3Areuters.com&hl=en-US&gl=US&ceid=US%3Aen",
    ],
    "associated_press": [
        "https://news.google.com/rss/search?q=site%3Aapnews.com&hl=en-US&gl=US&ceid=US%3Aen",
    ],
    "afp": [
        "https://news.google.com/rss/search?q=site%3Aafp.com&hl=en-US&gl=US&ceid=US%3Aen",
    ],
}


AFGHAN_SOURCE_IDS = {
    "tolonews",
    "ariana_news",
    "khaama_press",
    "pajhwok",
    "etilaatroz",
    "bbc_pashto",
    "voa_pashto",
    "voa_dari",
    "radio_azadi",
    "afghanistan_international",
    "shamshad",
    "amu_tv",
    "hasht_e_subh",
    "kabulnow",
}


# =========================================================
# AFGHANISTAN RELEVANCE KEYWORDS
# =========================================================

AFGHAN_KEYWORDS = [
    # English
    "afghanistan",
    "afghan",
    "kabul",
    "kandahar",
    "herat",
    "nangarhar",
    "jalalabad",
    "mazar-i-sharif",
    "mazar sharif",
    "badakhshan",
    "takhar",
    "kunduz",
    "baghlan",
    "balkh",
    "bamyan",
    "ghazni",
    "helmand",
    "farah",
    "paktia",
    "paktea",
    "paktuya",
    "khost",
    "logar",
    "parwan",
    "kapisa",
    "panjshir",
    "nuristan",
    "laghman",
    "kunar",
    "zabul",
    "uruzgan",
    "nimroz",
    "daykundi",
    "ghor",
    "faryab",
    "jawzjan",
    "samangan",
    "sar-e-pol",
    "taliban",
    "islamic emirate of afghanistan",
    "afghan government",
    "afghan authorities",
    "afghan refugees",
    "afghan migrants",

    # Pashto
    "افغانستان",
    "افغان",
    "افغانان",
    "افغانانو",
    "افغانستاني",
    "کابل",
    "کندهار",
    "هرات",
    "ننګرهار",
    "جلال اباد",
    "جلال‌آباد",
    "مزار شریف",
    "بدخشان",
    "تخار",
    "کندز",
    "بغلان",
    "بلخ",
    "بامیان",
    "غزني",
    "هلمند",
    "فراه",
    "پکتیا",
    "پکتیکا",
    "خوست",
    "لوګر",
    "میدان وردګ",
    "پروان",
    "کاپیسا",
    "پنجشېر",
    "نورستان",
    "لغمان",
    "کونړ",
    "زابل",
    "ارزګان",
    "نیمروز",
    "دایکندي",
    "غور",
    "فاریاب",
    "جوزجان",
    "سمنګان",
    "سرپل",
    "طالبان",
    "اسلامي امارت",
    "افغان حکومت",
    "افغان چارواکي",
    "کډوال",

    # Dari
    "افغان‌ها",
    "افغانستانی",
    "قندهار",
    "ننگرهار",
    "میدان وردک",
    "کنر",
    "ارزگان",
    "دایکندی",
    "امارت اسلامی",
    "حکومت افغانستان",
    "مقام‌های افغان",
    "مهاجران افغان",
]


# =========================================================
# TEXT AND URL HELPERS
# =========================================================

def clean_text(value):
    if not value:
        return ""

    value = str(value)

    value = re.sub(
        r"(?is)<(script|style).*?>.*?</\1>",
        " ",
        value,
    )

    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)

    value = re.sub(r"<!\[CDATA\[|\]\]>", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


def normalize_text(value):
    value = clean_text(value).lower()

    replacements = {
        "ي": "ی",
        "ك": "ک",
        "ۀ": "ه",
        "ة": "ه",
        "أ": "ا",
        "إ": "ا",
        "ؤ": "و",
        "ئ": "ی",
        "‌": " ",
    }

    for old, new in replacements.items():
        value = value.replace(old, new)

    value = re.sub(r"\s+", " ", value)

    return value.strip()


def safe_url(url):
    if not url:
        return None

    url = str(url).strip()

    if url.startswith("//"):
        url = "https:" + url

    try:
        parsed = urlparse(url)

        if parsed.scheme.lower() not in ("http", "https"):
            return None

        if not parsed.hostname:
            return None

        if parsed.username or parsed.password:
            return None

        return url

    except Exception:
        return None


def normalize_url(url):
    url = safe_url(url)

    if not url:
        return ""

    try:
        parsed = urlparse(url)

        host = (parsed.hostname or "").lower()

        if host.startswith("www."):
            host = host[4:]

        path = parsed.path.rstrip("/")

        ignored = {
            "utm_source",
            "utm_medium",
            "utm_campaign",
            "utm_content",
            "utm_term",
            "fbclid",
            "gclid",
            "oc",
            "ref",
        }

        query = [
            (key, value)
            for key, value in parse_qsl(parsed.query)
            if key.lower() not in ignored
        ]

        query_string = urlencode(query)

        return urlunparse((
            parsed.scheme.lower(),
            host,
            path,
            "",
            query_string,
            "",
        ))

    except Exception:
        return url


def is_google_news_url(url):
    try:
        host = (urlparse(url).hostname or "").lower()

        return (
            host == "news.google.com"
            or host.endswith(".news.google.com")
        )

    except Exception:
        return False


# =========================================================
# DATE HELPERS
# =========================================================

def parse_date(value):
    if not value:
        return None

    try:
        result = parsedate_to_datetime(str(value))

        if result.tzinfo is None:
            result = result.replace(tzinfo=timezone.utc)

        result = result.astimezone(timezone.utc)

    except Exception:
        try:
            result = datetime.fromisoformat(
                str(value).replace("Z", "+00:00")
            )

            if result.tzinfo is None:
                result = result.replace(tzinfo=timezone.utc)

            result = result.astimezone(timezone.utc)

        except Exception:
            return None

    current_time = now_utc()

    if result > current_time + timedelta(hours=24):
        return None

    if result < datetime(1990, 1, 1, tzinfo=timezone.utc):
        return None

    return result


def date_to_iso(value):
    if not value:
        return None

    return value.isoformat()


# =========================================================
# AFGHANISTAN RELEVANCE CLASSIFICATION
# =========================================================

def is_afghanistan_related(title, description=""):
    title_text = normalize_text(title)
    description_text = normalize_text(description)

    # سرلیک ته لومړیتوب ورکول کېږي.
    for keyword in AFGHAN_KEYWORDS:
        normalized_keyword = normalize_text(keyword)

        if not normalized_keyword:
            continue

        if re.fullmatch(r"[a-z0-9\s-]+", normalized_keyword):
            pattern = (
                r"(?<![a-z0-9])"
                + re.escape(normalized_keyword)
                + r"(?![a-z0-9])"
            )

            if re.search(pattern, title_text):
                return True

            if re.search(pattern, description_text):
                return True

        else:
            if normalized_keyword in title_text:
                return True

            if normalized_keyword in description_text:
                return True

    return False


def classify_priority(article):
    """
    Priority:
    1 = Afghanistan-related news
    2 = Other news from Afghan publishers
    3 = International news
    """

    related = is_afghanistan_related(
        article.get("title", ""),
        article.get("description", ""),
    )

    article["is_afghanistan_related"] = related

    if related:
        article["news_priority"] = "afghanistan"
        article["priority_rank"] = 1

    elif article.get("source_id") in AFGHAN_SOURCE_IDS:
        article["news_priority"] = "afghan_publisher"
        article["priority_rank"] = 2

    else:
        article["news_priority"] = "international"
        article["priority_rank"] = 3

    return article


# =========================================================
# RSS / ATOM XML PARSER
# =========================================================

def xml_child_text(element, names):
    for child in list(element):
        tag = child.tag.split("}")[-1].lower()

        if tag not in names:
            continue

        if tag == "link":
            href = child.attrib.get("href")

            if href:
                return href

        if child.text:
            return child.text.strip()

    return ""


def parse_feed(xml_content, source, feed_url, feed_type):
    articles = []

    try:
        root = ET.fromstring(xml_content)

    except (ET.ParseError, ValueError):
        logger.warning("Invalid XML feed: %s", feed_url)
        return articles

    items = []

    for element in root.iter():
        tag = element.tag.split("}")[-1].lower()

        if tag in ("item", "entry"):
            items.append(element)

    for item in items:
        title = xml_child_text(item, {"title"})

        description = xml_child_text(
            item,
            {
                "description",
                "summary",
                "content",
                "encoded",
            },
        )

        link = xml_child_text(item, {"link"})

        if not link:
            for child in list(item):
                if child.tag.split("}")[-1].lower() == "link":
                    href = child.attrib.get("href")

                    if href:
                        link = href
                        break

        published_raw = xml_child_text(
            item,
            {
                "pubdate",
                "published",
                "updated",
                "date",
            },
        )

        published = parse_date(published_raw)

        title = clean_text(title)
        description = clean_text(description)

        link = safe_url(urljoin(feed_url, link))

        if not title or not link:
            continue

        google_link = is_google_news_url(link)

        article = {
            "source_id": source["id"],
            "source_name": source["name"],
            "region": source["region"],
            "languages": source.get("languages", []),
            "title": title[:500],
            "description": description[:2500],
            "url": link,
            "published_at": date_to_iso(published),
            "collected_at": now_utc().isoformat(),
            "feed_type": feed_type,
            "is_aggregator_link": google_link,
            "link_resolution": (
                "pending" if google_link else "direct"
            ),
        }

        classify_priority(article)
        articles.append(article)

    return articles


# =========================================================
# FETCH RSS FEED
# =========================================================

def fetch_feed(url):
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": (
            "application/rss+xml, application/atom+xml, "
            "application/xml, text/xml, */*"
        ),
    }

    content = bytearray()

    with httpx.Client(
        timeout=REQUEST_TIMEOUT,
        follow_redirects=True,
        headers=headers,
    ) as client:

        with client.stream("GET", url) as response:
            response.raise_for_status()

            content_length = response.headers.get("content-length")

            if content_length:
                try:
                    if int(content_length) > MAX_RESPONSE_BYTES:
                        raise ValueError(
                            "Feed response exceeds size limit"
                        )
                except ValueError as error:
                    if "size limit" in str(error):
                        raise

            for chunk in response.iter_bytes():
                content.extend(chunk)

                if len(content) > MAX_RESPONSE_BYTES:
                    raise ValueError(
                        "Feed response exceeds size limit"
                    )

    return bytes(content)


# =========================================================
# FETCH ONE NEWS SOURCE
# =========================================================

def collect_one_source(source, limit_per_source):
    source_id = source["id"]
    feed_url = source.get("feed_url")

    report = {
        "source": source["name"],
        "status": "failed",
        "count": 0,
        "error": None,
        "feed_used": None,
    }

    feeds = []

    if feed_url:
        feeds.append((feed_url, "direct"))

    for fallback in GOOGLE_FALLBACKS.get(source_id, []):
        if fallback not in [item[0] for item in feeds]:
            feeds.append((fallback, "fallback"))

    last_error = None

    for url, feed_type in feeds:
        try:
            content = fetch_feed(url)

            articles = parse_feed(
                content,
                source,
                url,
                feed_type,
            )

            if not articles:
                last_error = "Feed returned no valid articles"
                continue

            # تازه خبرونه لومړی؛ بې‌نېټې خبرونه وروسته.
            articles.sort(
                key=lambda item: (
                    item.get("published_at") is None,
                    item.get("published_at") or "",
                )
            )

            selected = articles[:limit_per_source]

            report.update({
                "status": "success",
                "count": len(selected),
                "error": None,
                "feed_used": feed_type,
            })

            return selected, report

        except Exception as error:
            last_error = str(error)[:300]

            logger.warning(
                "News feed failed: %s | %s",
                source_id,
                last_error,
            )

            time.sleep(0.15)

    report["error"] = last_error or "No feed available"

    return [], report


# =========================================================
# GOOGLE NEWS LINK RESOLUTION
# =========================================================

def resolve_google_link(article):
    url = article.get("url")

    if not url or not is_google_news_url(url):
        return article

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,*/*",
    }

    try:
        with httpx.Client(
            timeout=12,
            follow_redirects=True,
            headers=headers,
        ) as client:

            response = client.get(url)

            final_url = safe_url(str(response.url))

            if final_url and not is_google_news_url(final_url):
                article["url"] = final_url
                article["is_aggregator_link"] = False
                article["link_resolution"] = "direct"
                return article

            html_content = response.text[:1_000_000]

            patterns = [
                r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)',
                r'<meta[^>]+property=["\']og:url["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:url["\']',
            ]

            for pattern in patterns:
                match = re.search(
                    pattern,
                    html_content,
                    flags=re.IGNORECASE,
                )

                if not match:
                    continue

                candidate = safe_url(
                    urljoin(url, html.unescape(match.group(1)))
                )

                if candidate and not is_google_news_url(candidate):
                    article["url"] = candidate
                    article["is_aggregator_link"] = False
                    article["link_resolution"] = "direct"
                    return article

    except Exception as error:
        logger.debug(
            "Google link resolution failed: %s",
            str(error)[:200],
        )

    # اصلي لینک نه وي موندل شوی، Google News لینک ساتل کېږي.
    article["is_aggregator_link"] = True
    article["link_resolution"] = "unresolved"

    return article


def resolve_google_links(articles):
    pending = [
        article
        for article in articles
        if article.get("is_aggregator_link")
    ][:MAX_RESOLVE_LINKS]

    if not pending:
        return articles

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=MAX_RESOLVE_WORKERS
    ) as executor:

        futures = [
            executor.submit(resolve_google_link, article)
            for article in pending
        ]

        for future in concurrent.futures.as_completed(futures):
            try:
                future.result()

            except Exception as error:
                logger.warning(
                    "Link resolution task failed: %s",
                    str(error)[:200],
                )

    return articles


# =========================================================
# DUPLICATE DETECTION
# =========================================================

def title_key(title):
    value = normalize_text(title)

    value = re.sub(r"[^\w\s]", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


def deduplicate_articles(articles):
    """
    Remove duplicate URLs.
    Keep separate publishers' reports when URLs differ.
    """

    unique = []
    seen_urls = set()

    for article in articles:
        url_key = normalize_url(article.get("url"))

        if not url_key:
            continue

        if url_key in seen_urls:
            continue

        seen_urls.add(url_key)
        unique.append(article)

    return unique


# =========================================================
# NEWS SORTING
# =========================================================

def article_sort_key(article):
    published = parse_date(article.get("published_at"))

    timestamp = published.timestamp() if published else 0

    return (
        article.get("priority_rank", 3),
        0 if published else 1,
        -timestamp,
    )


def sort_articles(articles):
    for article in articles:
        classify_priority(article)

    return sorted(
        articles,
        key=article_sort_key,
    )


# =========================================================
# MAIN NEWS COLLECTOR
# =========================================================

def collect_news(limit_per_source=20):
    try:
        limit_per_source = int(limit_per_source)
    except (TypeError, ValueError):
        limit_per_source = 20

    limit_per_source = max(
        1,
        min(limit_per_source, 100),
    )

    sources = get_active_sources()

    all_articles = []
    source_reports = []

    if not sources:
        return {
            "total": 0,
            "sources_checked": 0,
            "articles": [],
            "sources": [],
            "collected_at": now_utc().isoformat(),
        }

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        future_map = {
            executor.submit(
                collect_one_source,
                source,
                limit_per_source,
            ): source
            for source in sources
        }

        for future in concurrent.futures.as_completed(future_map):
            source = future_map[future]

            try:
                articles, report = future.result()

                all_articles.extend(articles)
                source_reports.append(report)

            except Exception as error:
                logger.exception(
                    "Unexpected source collection error: %s",
                    source.get("id", "unknown"),
                )

                source_reports.append({
                    "source": source.get("name", "Unknown"),
                    "status": "failed",
                    "count": 0,
                    "error": str(error)[:300],
                    "feed_used": None,
                })

    # Resolve Google News links where possible.
    all_articles = resolve_google_links(all_articles)

    # Remove duplicate URLs and sort by relevance/date.
    all_articles = deduplicate_articles(all_articles)
    all_articles = sort_articles(all_articles)

    # Keep source reports in registry order.
    source_order = {
        source["name"]: index
        for index, source in enumerate(sources)
    }

    source_reports.sort(
        key=lambda item: source_order.get(
            item["source"],
            999,
        )
    )

    return {
        "total": len(all_articles),
        "sources_checked": len(sources),
        "articles": all_articles,
        "sources": source_reports,
        "collected_at": now_utc().isoformat(),
    }