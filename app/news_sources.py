"""
RAAD AI - Central News Sources Registry
All sources are registered here.
Only sources with enabled=True are eligible for RSS collection.
"""

NEWS_SOURCES = [
    # -------------------------------------------------
    # AFGHANISTAN - RSS FEEDS
    # -------------------------------------------------
    {
        "id": "tolonews",
        "name": "TOLOnews",
        "website": "https://tolonews.com/",
        "feed_url": "https://www.tolonews.com/rss.xml",
        "languages": ["ps", "fa", "en"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "discovered",
    },
    {
        "id": "ariana_news",
        "name": "Ariana News",
        "website": "https://www.ariananews.af/",
        "feed_url": "https://www.ariananews.af/feed/",
        "languages": ["en"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "discovered",
    },
    {
        "id": "khaama_press",
        "name": "Khaama Press",
        "website": "https://www.khaama.com/",
        "feed_url": "https://www.khaama.com/feed/",
        "languages": ["en"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "discovered",
    },

    # -------------------------------------------------
    # AFGHANISTAN - NEED RSS/API CONNECTION
    # -------------------------------------------------
    {
        "id": "pajhwok",
        "name": "Pajhwok Afghan News",
        "website": "https://pajhwok.com/",
        "feed_url": "https://pajhwok.com/feed/",
        "languages": ["ps", "fa", "en"],
        "region": "Afghanistan",
        "enabled": False,
        "feed_status": "needs_live_test",
    },
    {
        "id": "azadi_radio",
        "name": "Radio Azadi",
        "website": "https://pa.azadiradio.com/",
        "feed_url": None,
        "languages": ["ps", "fa"],
        "region": "Afghanistan",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "bbc_pashto",
        "name": "BBC Pashto",
        "website": "https://www.bbc.com/pashto",
        "feed_url": None,
        "languages": ["ps"],
        "region": "Afghanistan",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "voa_pashto",
        "name": "VOA Pashto",
        "website": "https://www.pashtovoa.com/",
        "feed_url": None,
        "languages": ["ps"],
        "region": "Afghanistan",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "voa_dari",
        "name": "VOA Dari",
        "website": "https://www.darivoa.com/",
        "feed_url": None,
        "languages": ["fa"],
        "region": "Afghanistan",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "afghanistan_international",
        "name": "Afghanistan International",
        "website": "https://www.afintl.com/",
        "feed_url": None,
        "languages": ["ps", "fa"],
        "region": "Afghanistan",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "8am",
        "name": "Etilaatroz",
        "website": "https://8am.media/",
        "feed_url": None,
        "languages": ["ps", "fa"],
        "region": "Afghanistan",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "shamshad",
        "name": "Shamshad TV",
        "website": "https://shamshad.tv/",
        "feed_url": None,
        "languages": ["ps"],
        "region": "Afghanistan",
        "enabled": False,
        "feed_status": "needs_connection",
    },

    # -------------------------------------------------
    # INTERNATIONAL NEWS AGENCIES
    # -------------------------------------------------
    {
        "id": "reuters",
        "name": "Reuters",
        "website": "https://www.reuters.com/",
        "feed_url": None,
        "languages": ["en"],
        "region": "International",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "associated_press",
        "name": "Associated Press (AP)",
        "website": "https://apnews.com/",
        "feed_url": None,
        "languages": ["en"],
        "region": "International",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "afp",
        "name": "Agence France-Presse (AFP)",
        "website": "https://www.afp.com/",
        "feed_url": None,
        "languages": ["en", "fr"],
        "region": "International",
        "enabled": False,
        "feed_status": "needs_connection",
    },

    # -------------------------------------------------
    # INTERNATIONAL BROADCASTERS
    # -------------------------------------------------
    {
        "id": "bbc_world",
        "name": "BBC News",
        "website": "https://www.bbc.com/news",
        "feed_url": None,
        "languages": ["en"],
        "region": "International",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "aljazeera",
        "name": "Al Jazeera",
        "website": "https://www.aljazeera.com/",
        "feed_url": None,
        "languages": ["en", "ar"],
        "region": "International",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "dw",
        "name": "Deutsche Welle",
        "website": "https://www.dw.com/",
        "feed_url": None,
        "languages": ["en", "de", "fa"],
        "region": "International",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "france24",
        "name": "France 24",
        "website": "https://www.france24.com/",
        "feed_url": None,
        "languages": ["en", "fr", "ar"],
        "region": "International",
        "enabled": False,
        "feed_status": "needs_connection",
    },

    # -------------------------------------------------
    # OFFICIAL INTERNATIONAL ORGANIZATIONS
    # -------------------------------------------------
    {
        "id": "un_news",
        "name": "UN News",
        "website": "https://news.un.org/",
        "feed_url": None,
        "languages": ["en", "ar", "fa"],
        "region": "International",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "who",
        "name": "World Health Organization",
        "website": "https://www.who.int/news",
        "feed_url": None,
        "languages": ["en"],
        "region": "International",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "unicef",
        "name": "UNICEF",
        "website": "https://www.unicef.org/press-releases",
        "feed_url": None,
        "languages": ["en"],
        "region": "International",
        "enabled": False,
        "feed_status": "needs_connection",
    },
]


def get_sources(
    region=None,
    language=None,
    enabled_only=False,
):
    """Return news sources with optional filters."""

    results = []

    for source in NEWS_SOURCES:
        if enabled_only and not source["enabled"]:
            continue

        if region and source["region"].lower() != region.lower():
            continue

        if language and language.lower() not in source["languages"]:
            continue

        results.append(source.copy())

    return results


def get_active_sources():
    """Return sources eligible for RSS collection."""
    return [
        source.copy()
        for source in NEWS_SOURCES
        if source["enabled"] and source["feed_url"]
    ]


def get_pending_sources():
    """Return sources that still need connection or testing."""
    return [
        source.copy()
        for source in NEWS_SOURCES
        if not source["enabled"]
    ]


def get_source_by_id(source_id):
    """Find one source by its unique ID."""
    for source in NEWS_SOURCES:
        if source["id"] == source_id:
            return source.copy()

    return None


def get_source_count():
    """Return source registry statistics."""
    return {
        "total": len(NEWS_SOURCES),
        "enabled": len(get_active_sources()),
        "pending": len(get_pending_sources()),
    }
