
import os
from pathlib import Path
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from sqlalchemy import (
    create_engine, Column, Integer, String,
    Text, DateTime
)
from sqlalchemy.orm import declarative_base, sessionmaker

from app.ai import ask_ai


app = FastAPI(
    title="RAAD AI",
    description="Personal AI Agent",
    version="2.0.0"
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

# DATABASE CONNECTION
DATABASE_URL = os.getenv("DATABASE_URL", "")

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql+psycopg://",
        1
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://",
        "postgresql+psycopg://",
        1
    )

engine = (
    create_engine(DATABASE_URL, pool_pre_ping=True)
    if DATABASE_URL else None
)

Base = declarative_base()

SessionLocal = (
    sessionmaker(autocommit=False, autoflush=False, bind=engine)
    if engine else None
)


# DATABASE TABLE
class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(String(100), index=True, nullable=False)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )


# CREATE DATABASE TABLES
@app.on_event("startup")
def startup():
    if engine is None:
        raise RuntimeError("DATABASE_URL is missing")

    Base.metadata.create_all(bind=engine)


class ChatRequest(BaseModel):
    message: str
    model: str
    chat_id: str = "default"
    history: list[dict] = Field(default_factory=list)


@app.get("/")
async def home():
    if not WEB_FILE.exists():
        raise HTTPException(404, "Web interface not found")

    return FileResponse(WEB_FILE)


@app.get("/health")
async def health():
    return {"status": "healthy"}


# SEND MESSAGE AND SAVE IT
@app.post("/chat")
async def chat(request: ChatRequest):
    db = SessionLocal()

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

        db.add(ChatMessage(
            chat_id=request.chat_id,
            role="user",
            content=request.message
        ))

        db.add(ChatMessage(
            chat_id=request.chat_id,
            role="assistant",
            content=answer
        ))

        db.commit()

        return {"reply": answer}

    except ValueError as error:
        db.rollback()
        raise HTTPException(400, str(error))

    except Exception:
        db.rollback()
        raise HTTPException(
            502,
            "AI service or database is temporarily unavailable"
        )

    finally:
        db.close()


# GET SAVED CHAT HISTORY
@app.get("/history/{chat_id}")
def get_history(chat_id: str):
    db = SessionLocal()

    try:
        records = (
            db.query(ChatMessage)
            .filter(ChatMessage.chat_id == chat_id)
            .order_by(ChatMessage.id.asc())
            .all()
        )

        return {
            "chat_id": chat_id,
            "messages": [
                {
                    "role": item.role,
                    "content": item.content
                }
                for item in records
            ]
        }

    except Exception:
        raise HTTPException(500, "Could not load chat history")

    finally:
        db.close()