import os
import json
import httpx


API_URL = "https://openrouter.ai/api/v1/chat/completions"

WEB_SEARCH_TOOLS = [
    {
        "type": "openrouter:web_search",
        "parameters": {
            "engine": "auto",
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


async def ask_ai(messages: list, model: str):
    if not model:
        raise ValueError("AI model is not selected")

    headers = get_headers()

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 2048,
        "tools": WEB_SEARCH_TOOLS
    }

    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.post(
            API_URL,
            headers=headers,
            json=payload
        )

        response.raise_for_status()
        data = response.json()

        return data["choices"][0]["message"]["content"]


async def ask_ai_stream(messages: list, model: str):
    if not model:
        raise ValueError("AI model is not selected")

    headers = get_headers()

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 2048,
        "stream": True,
        "tools": WEB_SEARCH_TOOLS
    }

    async with httpx.AsyncClient(timeout=120) as client:
        async with client.stream(
            "POST",
            API_URL,
            headers=headers,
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
                    choices = chunk.get("choices", [])

                    if not choices:
                        continue

                    content = choices[0].get(
                        "delta", {}
                    ).get("content")

                    if isinstance(content, str) and content:
                        yield content

                except json.JSONDecodeError:
                    continue
