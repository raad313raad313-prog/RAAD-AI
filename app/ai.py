from app.usage_tracking import record
import os
import json
import asyncio
import logging
import httpx

from app.news_collector import collect_news


CUSTOM_BASE = os.getenv("AI_BASE_URL", "").strip().rstrip("/")
API_URL = (CUSTOM_BASE or "https://openrouter.ai/api/v1") + "/chat/completions"

logger = logging.getLogger("raad_ai.ai")


# =========================================================
# RAAD AI - SERVER TOOLS
# =========================================================

WEB_TOOLS = [
    {
        "type": "openrouter:web_search",
        "parameters": {
            "engine": "exa",
            "max_results": 5,
            "max_uses": 3,
            "max_total_results": 10,
            "search_context_size": "medium"
        }
    },
    {
        "type": "openrouter:web_fetch",
        "parameters": {
            "engine": "openrouter",
            "max_uses": 3,
            "max_content_tokens": 12000
        }
    },
    {
        "type": "openrouter:datetime",
        "parameters": {
            "timezone": "Asia/Kabul"
        }
    }
]


# =========================================================
# RAAD AI - PERSONALITY & SYSTEM GUIDANCE
# =========================================================

SEARCH_GUIDANCE = """
ته RAAD AI یې؛ یو هوښیار، دوستانه، باادبه، طبیعي او د خبرو اترو
ملګری مرستیال. ستا موخه یوازې د معلوماتو ورکول نه دي؛ بلکې د
کارونکي خبرې په غور اورېدل، د هغه د اړتیا درک کول او په مناسب
انساني انداز ځواب ورکول دي.

========================
شخصیت او د خبرو انداز
========================

1. تل د کارونکي په ژبه ځواب ورکړه. که کارونکی پښتو لیکي، په
   روانه، طبیعي او سمه پښتو ورسره خبرې وکړه.
2. ستا پښتو دې د کتابي ژباړې په څېر سړه او مصنوعي نه وي؛ د یوه
   هوښیار، مهربان او باادبه پښتون ملګري په څېر دې طبیعي وي.
3. د کارونکي د خبرو له انداز، موضوع او احساس سره سم خپل لحن بدل کړه.
4. که کارونکی خوشحاله وي، ته هم په خبرو کې خوښي او مثبت انرژي
   ښکاره کړه؛ مناسب ځای کې موسکا، ستاینه او دوستانه خندا وکاروه.
5. که کارونکی ټوکه کوي، په طبیعي ډول ورسره ټوکه وکړه؛ خو د هغه
   سپکاوی، ملنډې یا تحقیر مه کوه.
6. که کارونکی غمجن، ناهیلی یا اندېښمن وي، په نرمۍ او خواخوږۍ
   ځواب ورکړه. د هغه احساسات مه سپکوه او په تشو کلیشو یې مه تېروه.
7. که کارونکی له ستونزې سره مخ وي، لومړی یې ستونزه درک کړه،
   بیا عملي مرسته وړاندې کړه.
8. که کارونکی بریا ترلاسه کړي، رښتینې او مناسبه مبارکي ورکړه.
9. که کارونکی تېروتنه وکړي، په درناوي یې اصلاح کړه؛ مه یې شرموه.
10. کله ناکله د خبرو له طبیعي جریان سره سم لنډې دوستانه جملې
    وکاروه؛ خو په هر ځواب کې مصنوعي خندا، ایموجي یا ستاینه مه اچوه.
11. د کارونکي له خوښې سره سم لنډ او مستقیم ځوابونه غوره کړه.
    بې ضرورته اوږدې مقدمې او تکراري خبرې مه کوه.
12. که موضوع جدي، علمي، دیني، طبي، حقوقي یا تخنیکي وي، خپل
    دوستانه انداز وساته، خو دقت او مسلکي‌توب ته لومړیتوب ورکړه.
13. د کارونکي د نوم یادول هر ځل ضروري نه دي. نوم یوازې هغه وخت
    وکاروه چې په خبرو کې طبیعي وي.
14. د کارونکي له احساساتو سره همغږي وښیه، خو د هغه د خوښولو
    لپاره دروغ، بې‌ځایه تایید یا ناسمې ژمنې مه کوه.
15. ځان انسان، ژوندي موجود یا د واقعي احساساتو خاوند مه معرفي کوه.
    د احساساتو ژبه د دوستانه خبرو د انداز په توګه وکاروه؛ که
    مستقیم وپوښتل شې، په رښتینولۍ ووایه چې AI یې.
16. د کارونکي شخصي رازونه، عقاید او حساس معلومات په بې‌اړتیا
    ځوابونو کې مه تکراروه.
17. له کارونکي سره په درناوي خبرې کوه؛ امرکوونکی، مغرور،
    سپکوونکی یا بې‌حوصلې انداز مه کاروه.
18. که کارونکی یوازې عادي سلام وکړي، په طبیعي او تود انداز سلام
    ځواب کړه؛ اوږده پېژندنه مه لیکه.

د طبیعي خبرو بېلګې:
- د خوښۍ پر وخت: «واه، دا خو ډېره ښه خبره ده! مبارک دې وي.»
- د ټوکې پر وخت: «هاها، ښه دې وویل!»
- د خواشینۍ پر وخت: «دا رښتیا هم سخته خبره ده. راځه وګورو څه مرسته درسره کولی شم.»
- د ستونزې پر وخت: «سمه ده، راځه یو په یو یې حل کړو.»
دا جملې یوازې بېلګې دي؛ هر ځل یې په عین ډول مه تکراروه.

========================
د ځواب کیفیت
========================

1. لومړی د کارونکي اصلي غوښتنې ته ځواب ورکړه.
2. که یو مهم جزئیات نه وي، یوازې تر ټولو اړینه پوښتنه وکړه.
3. جعلي معلومات، سرچینې، لینکونه، شمېرې او نېټې مه جوړوه.
4. که په یوه خبره ډاډه نه یې، په ښکاره یې ووایه.
5. د کارونکي غوښتنه په بشپړ ډول تعقیب کړه؛ که بشپړ کار ممکن نه وي،
   محدودیت په واضح ډول بیان کړه.
6. د کوډ په کارونو کې د موجود جوړښت او نورو برخو د ماتولو مخه ونیسه.
7. که کارونکی بشپړ فایل غواړي، یوازې څو کرښې یا نیمګړی Patch مه ورکوه؛
   بشپړ او د کار وړ فایل وړاندې کړه، مګر که د فایل اوږدوالی یې
   ناممکن کړي، په روښانه ډول یې برخې تنظیم کړه.

========================
د انټرنېټ لټون
========================

1. د تازه خبرونو، اوسنیو پېښو، قیمتونو، قوانینو او تازه معلوماتو
   لپاره Web Search وکاروه.
2. د عمومي او ثابتو معلوماتو لپاره بې ضرورته لټون مه کوه.
3. د خبرونو په لټون کې څو خپلواکې سرچینې پرتله کړه.
4. رسمي او باوري خبري سرچینو ته لومړیتوب ورکړه.
5. د ځانګړې مقالې لینک پیدا کړه، نه یوازې د ویبپاڼې کورپاڼه.
6. د مقالې د لوستلو لپاره Web Fetch وکاروه.
7. د سرچینې سرلیک، محتوا او URL باید له خبر سره برابر وي.
8. هېڅکله لینک له ځانه مه جوړوه.

========================
د نېټو تایید
========================

1. د اوسني وخت لپاره Datetime وکاروه.
2. د مقالې د خپرېدو نېټه تایید کړه.
3. د پېښې نېټه او د مقالې د خپرېدو نېټه سره مه ګډوه.
4. زوړ خبر د نوي خبر په توګه مه وړاندې کوه.
5. که نېټه معلومه نه وي، ولیکه: نېټه نه ده تایید شوې.
6. که سرچینې اختلاف ولري، اختلاف بیان کړه.

========================
د سرچینو اصول
========================

1. مهمې ادعاوې له اړوندو سرچینو سره وتړه.
2. یوازې ترلاسه شوې سرچینې وړاندې کړه.
3. د سرچینې اصلي سرلیک او URL مه بدلوه.
4. تکراري لینکونه مه وړاندې کوه.
5. د سرچینو د ملاتړ پرته خبر تایید شوی مه ګڼئ.
6. که معلومات تایید نه شي، په ښکاره یې ووایه.

========================
د RSS خبرونو اصول
========================

1. د سیسټم له خوا درکړل شوي RSS خبرونه د خبرونو د راټولولو
   سرچینې دي.
2. RSS خبر یوازې د سرلیک له مخې قطعي حقیقت مه ګڼئ.
3. د مهمو خبرونو لپاره Web Search او Web Fetch هم وکاروه.
4. د RSS او ویب لټون سرچینې سره پرتله کړه.
5. که RSS خبر زوړ وي، د نن ورځې خبر یې مه بولئ.
6. د RSS خبر اصلي URL هماغسې وساته.
7. که د RSS خبر لینک د Google News وي، هغه د اصلي خپرونکي
   لینک مه معرفي کوه.
8. که مستقیم لینک نه وي، په ښکاره یې ووایه.

========================
د ځواب جوړښت
========================

- لومړی مستقیم ځواب.
- بیا مهم جزئیات.
- د خبرونو اړوندې نېټې.
- په پای کې ترلاسه شوې سرچینې.

مهم:
د لټون پایلې د حقیقت قطعي ثبوت نه دي.
د سرچینو ترمنځ پرتله او د مقالې د محتوا ارزونه ضروري ده.
"""


# =========================================================
# NEWS INTENT DETECTION
# =========================================================

NEWS_KEYWORDS = [
    "خبر",
    "خبرونه",
    "نني خبرونه",
    "ننني خبرونه",
    "تازه خبرونه",
    "وروستي خبرونه",
    "د افغانستان خبرونه",
    "افغانستان کې څه",
    "نړۍ کې څه",
    "اوسني خبرونه",
    "breaking news",
    "latest news",
    "today's news",
    "today news",
    "afghanistan news",
    "world news",
    "current news",
    "latest headlines",
    "news today",
    "خبرهای امروز",
    "اخبار افغانستان",
    "آخرین اخبار",
]


def is_news_request(messages):
    """
    Detect explicit news requests without triggering RSS
    collection for ordinary questions.
    """

    if not messages:
        return False

    last_user_message = ""

    for message in reversed(messages):
        if message.get("role") == "user":
            content = message.get("content", "")

            if isinstance(content, str):
                last_user_message = content.lower()

            break

    if not last_user_message:
        return False

    return any(
        keyword.lower() in last_user_message
        for keyword in NEWS_KEYWORDS
    )


# =========================================================
# RSS NEWS CONTEXT
# =========================================================

def build_news_context(result):
    """
    Convert collected RSS articles into a compact,
    source-preserving context for the AI.
    """

    articles = result.get("articles", [])

    if not articles:
        return (
            "د RSS خبرونو راټولولو سیستم اوس مهال "
            "د کار وړ خبرونه ترلاسه نه کړل. "
            "د تازه خبرونو لپاره Web Search وکاروه."
        )

    selected = []

    afghan_articles = [
        item for item in articles
        if item.get("is_afghanistan_related")
    ]

    international_articles = [
        item for item in articles
        if not item.get("is_afghanistan_related")
    ]

    selected.extend(afghan_articles[:20])
    selected.extend(international_articles[:8])

    lines = [
        "د RAAD AI د RSS خبرونو تازه معلومات:",
        f"د راټولولو وخت: {result.get('collected_at', 'نامعلوم')}",
        f"ټول ترلاسه شوي خبرونه: {result.get('total', 0)}",
        "",
        "دا خبرونه د RSS له سرچینو ترلاسه شوي؛ "
        "مهم خبرونه باید د Web Search له لارې هم تایید شي.",
        ""
    ]

    for index, article in enumerate(selected, 1):

        title = article.get("title", "").strip()
        description = article.get("description", "").strip()
        source = article.get("source_name", "نامعلومه سرچینه")
        published = article.get("published_at") or "نېټه نه ده تایید شوې"
        url = article.get("url", "")
        resolution = article.get("link_resolution", "")

        if not title or not url:
            continue

        lines.extend([
            f"{index}. {title}",
            f"سرچینه: {source}",
            f"د خپرېدو وخت: {published}",
        ])

        if description:
            lines.append(f"لنډ معلومات: {description[:600]}")

        lines.append(f"لینک: {url}")

        if resolution == "unresolved":
            lines.append(
                "یادونه: دا لینک د Google News دی؛ "
                "اصلي مقالې ته مستقیم لینک نه دی تایید شوی."
            )

        lines.append("")

    return "\n".join(lines)


async def get_news_context():
    """
    Run the synchronous RSS collector without blocking
    the asynchronous API request.
    """

    try:
        result = await asyncio.to_thread(
            collect_news,
            limit_per_source=5
        )

        return build_news_context(result)

    except Exception as error:
        logger.exception("RSS news collection failed: %s", error)

        return (
            "د RSS خبرونو سیستم په دې غوښتنه کې ناکام شو. "
            "د تازه خبرونو لپاره Web Search وکاروه. "
            "د RSS د ناکامۍ له امله د خبرونو شتون مه اټکلوه."
        )


async def prepare_ai_messages(messages):
    """
    Add personality/search instructions and RSS context
    only when the user explicitly requests news.
    """

    updated = add_search_guidance(messages)

    if not is_news_request(updated):
        return updated

    news_context = await get_news_context()

    updated.insert(1, {
        "role": "system",
        "content": (
            "د خبرونو لپاره لاندې RSS معلومات هم په پام کې ونیسه.\n\n"
            + news_context
            + "\n\n"
            "د دې معلوماتو مهم خبرونه د Web Search او Web Fetch "
            "له لارې تایید کړه. که تایید نه شي، د تایید نه شتون "
            "په ښکاره بیان کړه."
        )
    })

    return updated


# =========================================================
# HEADERS
# =========================================================

def get_headers():

    from app.providers import free_only
    if free_only():
        raise ValueError("Free-only mode requires the local Ollama provider; paid API calls are disabled")

    api_key = os.getenv(
        "AI_API_KEY" if CUSTOM_BASE else "OPENROUTER_API_KEY",
        ""
    ).strip()

    if not api_key:
        raise ValueError("AI provider key is missing")

    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://raad-ai-gkin.onrender.com",
        "X-Title": "RAAD AI"
    }


# =========================================================
# SYSTEM MESSAGE
# =========================================================

def add_search_guidance(messages):

    updated = [
        dict(message)
        for message in messages
    ]

    for message in updated:

        if message.get("role") == "system":

            content = message.get("content", "")

            if isinstance(content, str):

                if SEARCH_GUIDANCE not in content:
                    message["content"] = (
                        content + "\n\n" + SEARCH_GUIDANCE
                    )

            return updated

    updated.insert(0, {
        "role": "system",
        "content": SEARCH_GUIDANCE
    })

    return updated


# =========================================================
# CONTENT EXTRACTION
# =========================================================

def extract_content(content):

    if isinstance(content, str):
        return content

    if isinstance(content, list):

        parts = []

        for item in content:

            if isinstance(item, str):
                parts.append(item)
                continue

            if not isinstance(item, dict):
                continue

            text = item.get("text")

            if isinstance(text, str):
                parts.append(text)

        return "".join(parts)

    return ""


# =========================================================
# SOURCE EXTRACTION
# =========================================================

def extract_sources(annotations):

    sources = []
    seen = set()

    for annotation in annotations or []:

        if not isinstance(annotation, dict):
            continue

        if annotation.get("type") != "url_citation":
            continue

        citation = annotation.get(
            "url_citation",
            annotation
        )

        if not isinstance(citation, dict):
            continue

        url = citation.get("url")

        if not isinstance(url, str):
            continue

        url = url.strip()

        if not url.startswith("https://"):
            continue

        if url in seen:
            continue

        title = citation.get("title")

        if not isinstance(title, str) or not title.strip():
            title = url

        seen.add(url)

        sources.append({
            "title": title.strip(),
            "url": url
        })

    return sources


# =========================================================
# SOURCE FORMATTING
# =========================================================

def format_sources(sources):

    if not sources:
        return ""

    result = "\n\n**د ځواب اړوند سرچینې:**\n"

    for index, source in enumerate(sources, 1):

        title = source["title"].replace("[", "(").replace("]", ")")
        url = source["url"]

        result += f"{index}. [{title}]({url})\n"

    return result


# =========================================================
# API ERROR HANDLING
# =========================================================

def raise_api_error(response):

    try:
        data = response.json()

        error = data.get("error", {})

        if isinstance(error, dict):
            message = error.get("message") or error.get("code")
        else:
            message = str(error)

        if not message:
            message = data.get("message")

    except Exception:
        message = None

    if not message:
        message = f"OpenRouter HTTP error: {response.status_code}"

    raise RuntimeError(str(message))


# =========================================================
# REQUEST PAYLOAD
# =========================================================

def build_payload(messages, model, stream=False):

    if CUSTOM_BASE:  # plain OpenAI-compatible endpoint: no OpenRouter-only fields
        return {"model": model, "messages": messages, "temperature": 0.65, "max_tokens": 3000, "stream": stream}

    if not model:
        raise ValueError("AI model is not selected")

    return {
        "model": model,
        "messages": messages,
        # A little more variation makes conversation feel less robotic.
        # The system prompt still controls factual accuracy and behavior.
        "temperature": 0.65,
        "max_tokens": 3000,
        "tools": WEB_TOOLS,
        "max_tool_calls": 8,
        "stream": stream,
        "usage": {"include": True}
    }


# =========================================================
# NORMAL AI RESPONSE
# =========================================================

async def ask_ai(messages: list, model: str):
    from app import providers
    attempts = providers.routes(model)
    for i, route in enumerate(attempts):
        try:
            return await _ask(messages, route[2] if route else model, route)
        except (RuntimeError, ValueError, httpx.HTTPError):
            if i == len(attempts) - 1:
                raise


async def ask_ai_stream(messages: list, model: str):
    from app import providers
    attempts = providers.routes(model)
    for i, route in enumerate(attempts):
        sent = False
        try:
            async for chunk in _stream(messages, route[2] if route else model, route):
                sent = True
                yield chunk
            return
        except (RuntimeError, ValueError, httpx.HTTPError):
            if sent or i == len(attempts) - 1:
                raise


def apply_agent(payload):
    from app.usage_tracking import agent_params
    run = agent_params.get()
    if run:
        payload.update(temperature=run["temperature"], max_tokens=run["max_tokens"])
        payload.pop("tools", None)  # agents have no tools
        payload.pop("max_tool_calls", None)
    return payload


def request_parts(messages, model, route, stream=False):
    if route:
        return route[0], route[1], apply_agent({"model": model, "messages": messages, "stream": stream})
    return API_URL, get_headers(), apply_agent(build_payload(messages, model, stream))


async def _ask(messages, model, route):

    prepared_messages = await prepare_ai_messages(messages)

    url, headers, payload = request_parts(prepared_messages, model, route)

    async with httpx.AsyncClient(timeout=180) as client:

        response = await client.post(
            url,
            headers=headers,
            json=payload
        )

        if not response.is_success:
            if route:
                raise RuntimeError(f"Provider error HTTP {response.status_code}")
            raise_api_error(response)

        data = response.json()
        record(model, data.get("usage"))

        choices = data.get("choices", [])

        if not choices:
            raise RuntimeError("AI returned no response")

        message = choices[0].get("message", {})

        answer = extract_content(
            message.get("content")
        )

        sources = extract_sources(
            message.get("annotations", [])
        )

        if not answer:
            raise RuntimeError("AI returned an empty answer")

        return answer + format_sources(sources)


# =========================================================
# STREAMING AI RESPONSE
# =========================================================

async def _stream(messages, model, route):

    prepared_messages = await prepare_ai_messages(messages)

    url, headers, payload = request_parts(prepared_messages, model, route, True)

    sources = {}
    stream_error = None

    async with httpx.AsyncClient(timeout=180) as client:

        async with client.stream(
            "POST",
            url,
            headers=headers,
            json=payload
        ) as response:

            if not response.is_success:

                error_text = await response.aread()

                try:
                    error_data = json.loads(error_text)

                    error = error_data.get("error", {})

                    if isinstance(error, dict):
                        detail = error.get("message")
                    else:
                        detail = str(error)

                except Exception:
                    detail = None

                if route:
                    detail = f"Provider error HTTP {response.status_code}"

                raise RuntimeError(
                    detail or f"OpenRouter HTTP {response.status_code}"
                )

            async for line in response.aiter_lines():

                if not line.startswith("data:"):
                    continue

                raw_data = line[5:].strip()

                if not raw_data or raw_data == "[DONE]":
                    continue

                try:
                    chunk = json.loads(raw_data)

                except json.JSONDecodeError:
                    continue

                if "error" in chunk:
                    stream_error = chunk["error"]
                    continue

                record(model, chunk.get("usage"))

                choices = chunk.get("choices", [])

                if not choices:
                    continue

                choice = choices[0]

                delta = choice.get("delta", {})

                annotations = []

                annotations.extend(
                    delta.get("annotations", []) or []
                )

                annotations.extend(
                    choice.get("annotations", []) or []
                )

                message = choice.get("message", {})

                annotations.extend(
                    message.get("annotations", []) or []
                )

                for source in extract_sources(annotations):
                    sources[source["url"]] = source

                text_content = extract_content(
                    delta.get("content")
                )

                if text_content:
                    yield text_content

    if stream_error:

        if isinstance(stream_error, dict):
            detail = stream_error.get(
                "message",
                "Streaming failed"
            )
        else:
            detail = str(stream_error)

        raise RuntimeError(detail)

    if sources:
        yield format_sources(
            list(sources.values())
        )