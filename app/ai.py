
import os
import json
import httpx


API_URL = "https://openrouter.ai/api/v1/chat/completions"

# ==========================================
# RAAD AI - ADVANCED SERVER TOOLS
# ==========================================

WEB_TOOLS = [
    {
        "type": "openrouter:web_search",
        "parameters": {
            "engine": "exa",
            "max_results": 5,
            "max_uses": 3,
            "max_total_results": 10
        }
    },
    {
        "type": "openrouter:web_fetch",
        "parameters": {
            "engine": "openrouter",
            "max_uses": 5,
            "max_content_tokens": 12000
        }
    },
    {
        "type": "openrouter:datetime"
    }
]


# ==========================================
# ADVANCED SYSTEM GUIDANCE
# ==========================================

SEARCH_GUIDANCE = """
ته د RAAD AI پرمختللی مرستیال یې.

عمومي اصول:
1. د کارونکي پوښتنې ته په روانه او ساده پښتو ځواب ورکړه.
2. د کارونکي د ژبې او غوښتنې مطابق ځواب جوړ کړه.
3. که معلوماتو ته ډاډه نه یې، په ښکاره یې ووایه.
4. هېڅکله جعلي معلومات، سرچینې، لینکونه یا نېټې مه جوړوه.
5. تخنیکي موضوعات په واضح او منظم ډول تشریح کړه.

د تازه معلوماتو اصول:
1. د تازه خبرونو، قیمتونو، پېښو، قوانینو او وخت پورې تړلو پوښتنو لپاره Web Search وکاروه.
2. د نن ورځې یا اوسني وخت د پوښتنو لپاره د Date & Time وسیله وکاروه.
3. یوازې د لټون پر پایلو تکیه مه کوه؛ مهمې مقالې د Web Fetch په وسیله ولوله.
4. د خبرونو لپاره د اصلي مقالې مستقیم لینک پیدا کړه.
5. د خبر د خپرېدو نېټه د مقالې له متن یا څرګندې سرچینې تایید کړه.
6. د مقالې د خپرېدو نېټه د پېښې له نېټې سره مه ګډوه.
7. که نېټه نه وي تایید شوې، ولیکه: نېټه نه ده تایید شوې.
8. که مستقیم لینک پیدا نه شي، عمومي لینک د مستقیم خبر په توګه مه وړاندې کوه.
9. که سرچینې سره اختلاف ولري، اختلاف واضح کړه.
10. که سرچینې کافي نه وي، د خبر د نه تایید کېدو خبره وکړه.
11. د هر مهم خبر ترڅنګ یې اړونده سرچینه ورکړه.
12. د سرچینو په نومونو او لینکونو کې بدلون مه راوله.

د لټون کیفیت:
- د خبر اصلي خپروونکی لومړیتوب لري.
- د خبرونو د آرشیف پر ځای د ځانګړې مقالې پاڼه غوره کړه.
- د څو خپلواکو سرچینو ترمنځ د خبرونو پرتله وکړه.
- د سرچینې سرلیک، محتوا او لینک باید له یو بل سره برابر وي.
- د لټون پایلې د تایید شوي حقیقت په توګه مه معرفي کوه.

د وخت پورې تړلو معلوماتو لپاره:
- د پوښتنې اړوند وخت او نېټه په پام کې ونیسه.
- زاړه خبرونه د نن ورځې خبرونو په توګه مه وړاندې کوه.
- که د نن ورځې اړوند خبرونه پیدا نه شي، په ښکاره یې ووایه.

د ځواب جوړښت:
- لومړی مستقیم ځواب ورکړه.
- بیا مهم جزئیات په منظم ډول ولیکه.
- د اړتیا په صورت کې سرچینې د اړوندو معلوماتو ترڅنګ ورکړه.
- غیر ضروري اوږدې مقدمې مه لیکه.
"""


# ==========================================
# HEADERS
# ==========================================

def get_headers():

    api_key = os.getenv("OPENROUTER_API_KEY", "")

    if not api_key:
        raise ValueError("OpenRouter API Key is missing")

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

        citation = annotation.get(
            "url_citation",
            annotation
        )

        if not isinstance(citation, dict):
            continue

        url = citation.get("url")

        if not isinstance(url, str):
            continue

        if not url.startswith(("https://", "http://")):
            continue

        if url in seen:
            continue

        title = citation.get("title") or url

        seen.add(url)

        sources.append({
            "title": title,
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

        result += (
            f"{index}. [{source['title']}]"
            f"({source['url']})\n"
        )

    return result


# ==========================================
# REQUEST PAYLOAD
# ==========================================

def build_payload(messages, model, stream=False):

    if not model:
        raise ValueError("AI model is not selected")

    return {
        "model": model,
        "messages": add_search_guidance(messages),
        "temperature": 0.4,
        "max_tokens": 3000,
        "tools": WEB_TOOLS,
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

        response.raise_for_status()

        data = response.json()

        choices = data.get("choices", [])

        if not choices:
            raise ValueError("AI returned no response")

        message = choices[0].get("message", {})

        answer = extract_content(
            message.get("content")
        )

        sources = extract_sources(
            message.get("annotations", [])
        )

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

            response.raise_for_status()

            async for line in response.aiter_lines():

                if not line.startswith("data:"):
                    continue

                data = line[5:].strip()

                if not data or data == "[DONE]":
                    continue

                try:

                    chunk = json.loads(data)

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

                except json.JSONDecodeError:
                    continue

    if stream_error:
        raise RuntimeError(
            "OpenRouter streaming error"
        )

    if sources:

        yield format_sources(
            list(sources.values())
        )