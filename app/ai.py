
import os
import json
import httpx


API_URL = "https://openrouter.ai/api/v1/chat/completions"

WEB_SEARCH_TOOLS = [
    {
        "type": "openrouter:web_search",
        "parameters": {
            "engine": "exa",
            "max_results": 5,
            "max_uses": 2,
            "max_total_results": 8
        }
    }
]

SEARCH_GUIDANCE = """
د تازه او وخت پورې تړلو پوښتنو لپاره Web Search وکاروه.

د خبرونو او معلوماتو په وړاندې کولو کې دا اصول مراعت کړه:

1. یوازې هغه معلومات وړاندې کړه چې د پلټنې له پایلو ملاتړ ولري.
2. د خبر د عمومي پاڼې پر ځای د اصلي مقالې مستقیم لینک وکاروه.
3. د هر خبر د خپرېدو نېټه یوازې هغه وخت ولیکه چې سرچینه یې تاییدوي.
4. که نېټه نه وي معلومه، ولیکه: نېټه نه ده تایید شوې.
5. هېڅکله سرچینه، لینک، خبر یا نېټه له ځانه مه جوړوه.
6. که سرچینې سره اختلاف ولري، اختلاف واضح کړه.
7. ځواب په روانه پښتو ولیکه.
8. د خبرونو په پای کې د سرچینو لینکونه هم ورکړه.
9. که Web Search پایلې ترلاسه نه شوې، په ښکاره ووایه.
"""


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


def add_search_guidance(messages):
    updated = [dict(message) for message in messages]

    for message in updated:
        if message.get("role") == "system":
            content = message.get("content", "")

            if isinstance(content, str):
                message["content"] = (
                    content + "\n\n" + SEARCH_GUIDANCE
                )
            return updated

    updated.insert(0, {
        "role": "system",
        "content": SEARCH_GUIDANCE
    })

    return updated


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


def format_sources(sources):
    if not sources:
        return ""

    result = "\n\n**د Web Search تایید شوې سرچینې:**\n"

    for index, source in enumerate(sources, 1):
        result += (
            f"{index}. [{source['title']}]"
            f"({source['url']})\n"
        )

    return result


async def ask_ai(messages: list, model: str):
    if not model:
        raise ValueError("AI model is not selected")

    payload = {
        "model": model,
        "messages": add_search_guidance(messages),
        "temperature": 0.7,
        "max_tokens": 2048,
        "tools": WEB_SEARCH_TOOLS
    }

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

        answer = message.get("content") or ""

        if isinstance(answer, list):
            answer = "".join(
                item.get("text", "")
                for item in answer
                if isinstance(item, dict)
            )

        sources = extract_sources(
            message.get("annotations", [])
        )

        return answer + format_sources(sources)


async def ask_ai_stream(messages: list, model: str):
    if not model:
        raise ValueError("AI model is not selected")

    payload = {
        "model": model,
        "messages": add_search_guidance(messages),
        "temperature": 0.7,
        "max_tokens": 2048,
        "stream": True,
        "tools": WEB_SEARCH_TOOLS
    }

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

                    if isinstance(content, str) and content:
                        yield content

                except json.JSONDecodeError:
                    continue

    if stream_error:
        raise RuntimeError("OpenRouter streaming error")

    if sources:
        yield format_sources(list(sources.values()))