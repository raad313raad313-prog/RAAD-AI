
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.ai import ask_ai

app = FastAPI(
    title="RAAD AI",
    description="Personal AI Agent",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

WEB_FILE = (
    Path(__file__).resolve().parent.parent
    / "web"
    / "index.html"
)


class ChatRequest(BaseModel):
    message: str
    model: str
    history: list[dict] = Field(default_factory=list)


@app.get("/")
async def home():
    if not WEB_FILE.exists():
        raise HTTPException(404, "Web interface not found")
    return FileResponse(WEB_FILE)


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/chat")
async def chat(request: ChatRequest):
    try:
        messages = [
            {
                "role": "system",
                "content": (
                    "You are RAAD AI, a helpful personal AI assistant. "
                    "Respond in the user's language. "
                    "Be accurate, clear and helpful."
                )
            }
        ]

        for item in request.history[-20:]:
            if (
                item.get("role") in ["user", "assistant"]
                and isinstance(item.get("content"), str)
            ):
                messages.append({
                    "role": item["role"],
                    "content": item["content"]
                })

        messages.append({
            "role": "user",
            "content": request.message
        })

        answer = await ask_ai(messages, request.model)

        return {"reply": answer}

    except ValueError as error:
        raise HTTPException(400, str(error))

    except Exception:
        raise HTTPException(
            502,
            "AI service is temporarily unavailable"
        )