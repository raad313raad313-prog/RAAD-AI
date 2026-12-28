
import os
import json
import httpx


API_URL = "https://openrouter.ai/api/v1/chat/completions"

# ==========================================
# RAAD AI - SERVER TOOLS
# ==========================================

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


# ==========================================
# SYSTEM GUIDANCE
# ==========================================

SEARCH_GUIDANCE = """
ته د RAAD AI پرمختللی هوښیار مرستیال یې.

ژبه او چلند:
1. د کارونکي په ژبه ځواب ورکړه.
2. پښتو ساده، روانه او طبیعي وساته.
3. مستقیم ځواب ورکړه؛ غیر ضروري اوږدې مقدمې مه لیکه.
4. جعلي معلومات، سرچینې، لینکونه او نېټې مه جوړوه.
5. که په یوه خبره ډاډه نه یې، په ښکاره یې ووایه.

د انټرنېټ لټون:
1. د تازه خبرونو، اوسنیو پېښو، قیمتونو، قوانینو او تازه معلوماتو لپاره
   حتماً Web Search وکاروه.
2. د عمومي او ثابتو معلوماتو لپاره بې ضرورته لټون مه کوه.
3. د خبرونو په لټون کې یوازې د یوه سایټ پر پایلو تکیه مه کوه.
4. د امکان په صورت کې لږ تر لږه دوه خپلواکې سرچینې پرتله کړه.
5. د اصلي خبري ادارو او رسمي ویبپاڼو سرچینو ته لومړیتوب ورکړه.
6. د خبرونو د آرشیف او کورپاڼې پر ځای د ځانګړې مقالې لینک پیدا کړه.
7. د مقالې د لوستلو لپاره Web Fetch وکاروه.
8. د سرچینې سرلیک، محتوا او URL باید له خبر سره برابر وي.
9. د سرچینې لینک هېڅکله له ځانه مه جوړوه.
10. که مستقیم لینک نه وي، عمومي لینک د مقالې په نوم مه وړاندې کوه.

د نېټو تایید:
1. د اوسني وخت لپاره Datetime وکاروه.
2. د مقالې د خپرېدو نېټه د هغې له محتوا یا رسمي معلوماتو تایید کړه.
3. د پېښې نېټه او د مقالې د خپرېدو نېټه سره مه ګډوه.
4. د زاړه خبر د نوي خبر په توګه وړاندې کولو څخه ډډه وکړه.
5. که نېټه نه وي معلومه، ولیکه: نېټه نه ده تایید شوې.
6. که سرچینې د نېټې یا پېښې په اړه اختلاف ولري، اختلاف بیان کړه.

د سرچینو اصول:
1. هره مهمه ادعا باید له اړوندې سرچینې سره تړلې وي.
2. یوازې هغه سرچینې وړاندې کړه چې واقعاً دې ترلاسه کړې وي.
3. د سرچینې سرلیک او URL مه بدلوه.
4. تکراري لینکونه مه وړاندې کوه.
5. که سرچینې د خبر ملاتړ نه کوي، هغه خبر تایید شوی مه ګڼئ.
6. که سرچینې پیدا نه شوې، په ښکاره ووایه چې معلومات دې ونه شو تاییدولای.
7. هېڅکله د سرچینو د شتون ادعا مه کوه، که سرچینې نه وي ترلاسه شوې.

د ځواب جوړښت:
- لومړی مستقیم ځواب.
- بیا مهم جزئیات.
- د اړوندو خبرونو نېټې.
- په پای کې د ترلاسه شویو سرچینو لینکونه.

مهم:
د لټون پایلې د حقیقت قطعي ثبوت نه دي.
د سرچینو ترمنځ پرتله او د مقالې د محتوا ارزونه ضروري ده.
"""


# ==========================================
# HEADERS
# ==========================================

def get_headers():

    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()

    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is missing")

    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://raad-ai-gkin.onrender.com",
        "X-Title": "RAAD AI"
    }


# ==========================================
# SYSTEM MESSAGE
# ==========================================

def add_search_guidance(messages):

    updated = [dict(message) for message in messages]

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


# ==========================================
# CONTENT EXTRACTION
# ==========================================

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


# ==========================================
# SOURCE EXTRACTION
# ==========================================

def extract_sources(annotations):

    sources = []
    seen = set()

    for annotation in annotations or []:

        if not isinstance(annotation, dict):
            continue

        if annotation.get("type") != "url_citation":
            continue

        citation = annotation.get("url_citation", annotation)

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


# ==========================================
# SOURCE FORMATTING
# ==========================================

def format_sources(sources):

    if not sources:
        return ""

    result = "\n\n**د ځواب اړوند سرچینې:**\n"

    for index, source in enumerate(sources, 1):

        title = source["title"].replace("[", "(").replace("]", ")")
        url = source["url"]

        result += f"{index}. [{title}]({url})\n"

    return result


# ==========================================
# API ERROR HANDLING
# ==========================================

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


# ==========================================
# REQUEST PAYLOAD
# ==========================================

def build_payload(messages, model, stream=False):

    if not model:
        raise ValueError("AI model is not selected")

    return {
        "model": model,
        "messages": add_search_guidance(messages),
        "temperature": 0.3,
        "max_tokens": 3000,
        "tools": WEB_TOOLS,
        "max_tool_calls": 8,
        "stream": stream
    }


# ==========================================
# NORMAL AI RESPONSE
# ==========================================

async def ask_ai(messages: list, model: str):

    payload = build_payload(messages, model)

    async with httpx.AsyncClient(timeout=180) as client:

        response = await client.post(
            API_URL,
            headers=get_headers(),
            json=payload
        )

        if not response.is_success:
            raise_api_error(response)

        data = response.json()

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


# ==========================================
# STREAMING AI RESPONSE
# ==========================================

async def ask_ai_stream(messages: list, model: str):

    payload = build_payload(
        messages,
        model,
        stream=True
    )

    sources = {}
    stream_error = None

    async with httpx.AsyncClient(timeout=180) as client:

        async with client.stream(
            "POST",
            API_URL,
            headers=get_headers(),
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

                content = delta.get("content")

                text_content = extract_content(content)

                if text_content:
                    yield text_content

    if stream_error:

        if isinstance(stream_error, dict):
            detail = stream_error.get("message", "Streaming failed")
        else:
            detail = str(stream_error)

        raise RuntimeError(detail)

    if sources:

        yield format_sources(
            list(sources.values())
        )