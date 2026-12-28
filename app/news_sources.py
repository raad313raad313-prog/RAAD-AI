
"""
RAAD AI - Central News Sources Registry
28 Afghan, regional, international and official news sources.

Enabled sources are eligible for RSS collection.
Google News RSS is used where a confirmed direct RSS feed
is unavailable.

Feed status describes the connection method, not a guarantee
that the feed is currently responding.
"""

NEWS_SOURCES = [

    # =================================================
    # AFGHANISTAN - DIRECT RSS
    # =================================================

    {
        "id": "tolonews",
        "name": "TOLOnews",
        "website": "https://tolonews.com/",
        "feed_url": "https://www.tolonews.com/rss.xml",
        "languages": ["ps", "fa", "en"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "needs_live_test",
    },
    {
        "id": "ariana_news",
        "name": "Ariana News",
        "website": "https://www.ariananews.af/",
        "feed_url": "https://www.ariananews.af/feed/",
        "languages": ["en"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "needs_live_test",
    },
    {
        "id": "khaama_press",
        "name": "Khaama Press",
        "website": "https://www.khaama.com/",
        "feed_url": "https://www.khaama.com/feed/",
        "languages": ["en"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "working_previous_test",
    },
    {
        "id": "pajhwok",
        "name": "Pajhwok Afghan News",
        "website": "https://pajhwok.com/",
        "feed_url": "https://pajhwok.com/feed/",
        "languages": ["ps", "fa", "en"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "needs_live_test",
    },
    {
        "id": "amu_tv",
        "name": "Amu TV",
        "website": "https://amu.tv/",
        "feed_url": "https://amu.tv/feed/",
        "languages": ["en", "ps", "fa"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "discovered_needs_live_test",
    },

    # =================================================
    # AFGHANISTAN - GOOGLE NEWS RSS
    # =================================================

    {
        "id": "etilaatroz",
        "name": "Etilaatroz",
        "website": "https://www.etilaatroz.com/",
        "feed_url": "https://news.google.com/rss/search?q=site%3Aetilaatroz.com&hl=fa&gl=AF&ceid=AF%3Afa",
        "languages": ["fa", "ps"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "aggregated_needs_live_test",
    },
    {
        "id": "hasht_e_subh",
        "name": "Hasht-e Subh",
        "website": "https://8am.media/",
        "feed_url": "https://news.google.com/rss/search?q=site%3A8am.media&hl=fa&gl=AF&ceid=AF%3Afa",
        "languages": ["fa", "ps", "en"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "aggregated_needs_live_test",
    },
    {
        "id": "afghanistan_international",
        "name": "Afghanistan International",
        "website": "https://www.afintl.com/",
        "feed_url": "https://news.google.com/rss/search?q=site%3Aafintl.com+Afghanistan&hl=en-US&gl=US&ceid=US%3Aen",
        "languages": ["ps", "fa", "en"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "aggregated_needs_live_test",
    },
    {
        "id": "kabulnow",
        "name": "KabulNow",
        "website": "https://kabulnow.com/",
        "feed_url": "https://news.google.com/rss/search?q=site%3Akabulnow.com&hl=en-US&gl=US&ceid=US%3Aen",
        "languages": ["en", "fa"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "aggregated_needs_live_test",
    },
    {
        "id": "bbc_pashto",
        "name": "BBC Pashto",
        "website": "https://www.bbc.com/pashto",
        "feed_url": "https://news.google.com/rss/search?q=site%3Abbc.com%2Fpashto&hl=ps&gl=AF&ceid=AF%3Aps",
        "languages": ["ps"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "aggregated_needs_live_test",
    },
    {
        "id": "voa_pashto",
        "name": "VOA Pashto",
        "website": "https://www.pashtovoa.com/",
        "feed_url": "https://news.google.com/rss/search?q=site%3Apashtovoa.com&hl=ps&gl=AF&ceid=AF%3Aps",
        "languages": ["ps"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "aggregated_needs_live_test",
    },
    {
        "id": "voa_dari",
        "name": "VOA Dari",
        "website": "https://www.darivoa.com/",
        "feed_url": "https://news.google.com/rss/search?q=site%3Adamvoa.com+OR+site%3Adarivoa.com&hl=fa&gl=AF&ceid=AF%3Afa",
        "languages": ["fa"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "aggregated_needs_live_test",
    },
    {
        "id": "radio_azadi",
        "name": "Radio Azadi",
        "website": "https://pa.azadiradio.com/",
        "feed_url": "https://news.google.com/rss/search?q=site%3Aazadiradio.com+Afghanistan&hl=ps&gl=AF&ceid=AF%3Aps",
        "languages": ["ps", "fa"],
        "region": "Afghanistan",
        "enabled": True,
        "feed_status": "aggregated_needs_live_test",
    },

    # =================================================
    # AFGHANISTAN - PENDING CONNECTION
    # =================================================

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

    # =================================================
    # INTERNATIONAL NEWS AGENCIES
    # =================================================

    {
        "id": "reuters",
        "name": "Reuters",
        "website": "https://www.reuters.com/",
        "feed_url": "https://news.google.com/rss/search?q=site%3Areuters.com&hl=en-US&gl=US&ceid=US%3Aen",
        "languages": ["en"],
        "region": "International",
        "enabled": True,
        "feed_status": "aggregated_needs_live_test",
    },
    {
        "id": "associated_press",
        "name": "Associated Press",
        "website": "https://apnews.com/",
        "feed_url": "https://news.google.com/rss/search?q=site%3Aapnews.com&hl=en-US&gl=US&ceid=US%3Aen",
        "languages": ["en"],
        "region": "International",
        "enabled": True,
        "feed_status": "aggregated_needs_live_test",
    },
    {
        "id": "afp",
        "name": "Agence France-Presse",
        "website": "https://www.afp.com/",
        "feed_url": "https://news.google.com/rss/search?q=site%3Aafp.com&hl=en-US&gl=US&ceid=US%3Aen",
        "languages": ["en", "fr"],
        "region": "International",
        "enabled": True,
        "feed_status": "aggregated_needs_live_test",
    },

    # =================================================
    # INTERNATIONAL BROADCASTERS - DIRECT RSS
    # =================================================

    {
        "id": "bbc_world",
        "name": "BBC News World",
        "website": "https://www.bbc.com/news",
        "feed_url": "https://feeds.bbci.co.uk/news/world/rss.xml",
        "languages": ["en"],
        "region": "International",
        "enabled": True,
        "feed_status": "discovered_needs_live_test",
    },
    {
        "id": "aljazeera",
        "name": "Al Jazeera",
        "website": "https://www.aljazeera.com/",
        "feed_url": "https://www.aljazeera.com/xml/rss/all.xml",
        "languages": ["en"],
        "region": "International",
        "enabled": True,
        "feed_status": "discovered_needs_live_test",
    },
    {
        "id": "dw",
        "name": "Deutsche Welle",
        "website": "https://www.dw.com/",
        "feed_url": "https://rss.dw.com/xml/rss-en-all",
        "languages": ["en"],
        "region": "International",
        "enabled": True,
        "feed_status": "discovered_needs_live_test",
    },
    {
        "id": "france24",
        "name": "France 24",
        "website": "https://www.france24.com/",
        "feed_url": "https://www.france24.com/en/rss",
        "languages": ["en", "fr"],
        "region": "International",
        "enabled": True,
        "feed_status": "discovered_needs_live_test",
    },
    {
        "id": "euronews",
        "name": "Euronews",
        "website": "https://www.euronews.com/",
        "feed_url": "https://www.euronews.com/rss",
        "languages": ["en"],
        "region": "International",
        "enabled": True,
        "feed_status": "discovered_needs_live_test",
    },
    {
        "id": "the_guardian",
        "name": "The Guardian",
        "website": "https://www.theguardian.com/",
        "feed_url": "https://www.theguardian.com/world/rss",
        "languages": ["en"],
        "region": "International",
        "enabled": True,
        "feed_status": "discovered_needs_live_test",
    },
    {
        "id": "npr",
        "name": "NPR",
        "website": "https://www.npr.org/",
        "feed_url": "https://feeds.npr.org/1001/rss.xml",
        "languages": ["en"],
        "region": "International",
        "enabled": True,
        "feed_status": "discovered_needs_live_test",
    },
    {
        "id": "sky_news",
        "name": "Sky News",
        "website": "https://news.sky.com/",
        "feed_url": "https://feeds.skynews.com/feeds/rss/world.xml",
        "languages": ["en"],
        "region": "International",
        "enabled": True,
        "feed_status": "discovered_needs_live_test",
    },

    # =================================================
    # OFFICIAL INTERNATIONAL ORGANIZATIONS - PENDING
    # =================================================

    {
        "id": "un_news",
        "name": "UN News",
        "website": "https://news.un.org/",
        "feed_url": None,
        "languages": ["en", "ar"],
        "region": "Official",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "who",
        "name": "World Health Organization",
        "website": "https://www.who.int/news",
        "feed_url": None,
        "languages": ["en"],
        "region": "Official",
        "enabled": False,
        "feed_status": "needs_connection",
    },
    {
        "id": "unicef",
        "name": "UNICEF",
        "website": "https://www.unicef.org/press-releases",
        "feed_url": None,
        "languages": ["en"],
        "region": "Official",
        "enabled": False,
        "feed_status": "needs_connection",
    },
]


# =================================================
# SOURCE ACCESS FUNCTIONS
# =================================================

def get_sources(region=None, language=None, enabled_only=False):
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
    """Return sources that are not yet enabled."""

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