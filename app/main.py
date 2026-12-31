from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
MODEL = os.getenv("RAAD_FREE_MODEL", "openrouter/free").strip()
SYSTEM_PROMPT = os.getenv(
    "RAAD_SYSTEM_PROMPT",
    "ته RAAD AI یې، یو ګټور، رښتینی او باادبه نړیوال مرستیال. د کاروونکي په ژبه ځواب ورکوه؛ که پښتو وي، روانه او ساده پښتو وکاروه. که په څه نه پوهېږې، په ښکاره ووایه او معلومات مه جوړوه. ځوابونه لنډ او منظم وساته، مګر د تفصیل غوښتنه شوې وي.",
)

app = FastAPI(title="RAAD AI", version="1.0.0")


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=30)


_limits: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(request: Request) -> None:
    host = request.client.host if request.client else "unknown"
    now = time.monotonic()
    hits = _limits[host]
    while hits and now -hits[0] > 60:
        hits.popleft()
    if len(hits) >= 15:
        raise HTTPException(429, "؈ېر�� غوښتچې� وشوې؛ لږ وروسته بیا هڅه وکړه.")
    hits.append(now)


@app.get("/health")
async def health():
    return {"status": "ok", "app": "RAAD AI", "ai_configured": bool(API_KEY), "model": MODEL}


@app.get("/")
async def home():
    return FileResponse(WEB / "index.html")


@app.post("/api/chat")
async def chat(payload: ChatRequest, request: Request):
    rate_limit(request)
    if not API_KEY:
        raise HTTPException(503, "د AI خدمت لا نه دی تنظیم شوی. د سرور OPENROUTER_API_KEY ته اړتیا ده.")
    if MODEL != "openrouter/free" and not MODEL.endswith(":free"):
        raise HTTPException(503, "یوازې وړیا AI ماډل اجازه لري.")

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend({"role": item.role, "content": item.content.strip()} for item in payload.messages)
    body = {"model": MODEL, "messages": messages, "temperature": 0.65}
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": os.getenv("PUBLIC_URL", "https://raad-ai-gkin.onrender.com"),
        "X-Title": "RAAD AI",
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=15.0)) as client:
            response = await client.post("https://openrouter.ai/api/v1/chat/completions", json=body, headers=headers)
        if response.status_code == 429:
            raise HTTPException(503, "وړیا AI خدمت اوس بوخت دی؛ لږ وروسته بیا هڅه وکړه.")
        response.raise_for_status()
        data = response.json()
        answer = data["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Empty model response")
        return {"reply": answer.strip(), "model": data.get("model", MODEL)}
    except HTTPException:
        raise
    except (httpx.TimeoutException, httpx.NetworkError):
        raise HTTPException(503, "له AI خدمت سره اړیکه پرې شوه؛ بیا هڅه وکړه.")
    except (httpx.HTTPStatusError, ValueError, KeyError, IndexError):
        raise HTTPException(502, "AI خدمت سم ځواب ورنه کړ؛ لږ وروسته بیا هڅه وکړه.")


@app.get("/{asset_path:path}")
async def static_asset(asset_path: str):
    candidate = (WEB / asset_path).resolve()
    if WEB.resolve() not in candidate.parents or not candidate.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(candidate)
