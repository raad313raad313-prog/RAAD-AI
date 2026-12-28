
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


def extract_sources(annotations):
    sources = []
    seen = set()

    for annotation in annotations or []:
        if annotation.get("type") != "url_citation":
            continue

        citation = annotation.get("url_citation", annotation)

        url = citation.get("url")
        title = citation.get("title") or url

        if not url or url in seen:
            continue

        seen.add(url)

        sources.append({
            "title": title,
            "url": url
        })

    return sources


def format_sources(sources):
    if not sources:
        return ""

    result = "\n\n**سرچینې:**\n"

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
        "messages": messages,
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
        "messages": messages,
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

                    content = delta.get("content")

                    annotations = delta.get("annotations", [])

                    for source in extract_sources(annotations):
                        sources[source["url"]] = source

                    if isinstance(content, str) and content:
                        yield content

                except json.JSONDecodeError:
                    continue

    if stream_error:
        raise RuntimeError("OpenRouter streaming error")

    if sources:
        yield format_sources(list(sources.values()))