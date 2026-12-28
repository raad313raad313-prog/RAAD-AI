
import os
import httpx


async def ask_ai(message: str, model: str):
    api_key = os.getenv("OPENROUTER_API_KEY", "")

    if not api_key:
        raise ValueError("OpenRouter API Key is missing")

    if not model:
        raise ValueError("AI model is not selected")

    url = "https://openrouter.ai/api/v1/chat/completions"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://raad-ai.onrender.com",
        "X-Title": "RAAD AI"
    }

    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": message
            }
        ],
        "temperature": 0.7,
        "max_tokens": 2048
    }

    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.post(
            url,
            headers=headers,
            json=payload
        )

        response.raise_for_status()
        data = response.json()

        return data["choices"][0]["message"]["content"]