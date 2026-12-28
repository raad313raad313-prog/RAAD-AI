
import os
import json
from pathlib import Path
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from sqlalchemy import (
    create_engine, Column, Integer, String,
    Text, DateTime
)
from sqlalchemy.orm import declarative_base, sessionmaker

from app.ai import ask_ai, ask_ai_stream


app = FastAPI(
    title="RAAD AI",
    description="Personal AI Agent",
    version="4.0.0"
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

DATABASE_URL = os.getenv("DATABASE_URL", "")

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql+psycopg://", 1
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://", 1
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


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(String(100), primary_key=True)
    title = Column(String(200), default="نوی چټ", nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )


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


class NewChatRequest(BaseModel):
    chat_id: str
    title: str = "نوی چټ"


class RenameChatRequest(BaseModel):
    title: str


@app.get("/")
async def home():
    if not WEB_FILE.exists():
        raise HTTPException(404, "Web interface not found")

    return FileResponse(WEB_FILE)


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/chats")
def create_chat(request: NewChatRequest):
    db = SessionLocal()

    try:
        existing = db.query(ChatSession).filter(
            ChatSession.id == request.chat_id
        ).first()

        if existing:
            return {"success": True, "chat_id": existing.id}

        new_chat = ChatSession(
            id=request.chat_id,
            title=request.title
        )

        db.add(new_chat)
        db.commit()

        return {"success": True, "chat_id": request.chat_id}

    except Exception:
        db.rollback()
        raise HTTPException(500, "Could not create chat")

    finally:
        db.close()


@app.get("/chats")
def get_chats():
    db = SessionLocal()

    try:
        chats = (
            db.query(ChatSession)
            .order_by(ChatSession.created_at.desc())
            .all()
        )

        return {
            "chats": [
                {
                    "chat_id": chat.id,
                    "title": chat.title
                }
                for chat in chats
            ]
        }

    finally:
        db.close()


@app.patch("/chats/{chat_id}")
def rename_chat(chat_id: str, request: RenameChatRequest):
    db = SessionLocal()

    try:
        chat = db.query(ChatSession).filter(
            ChatSession.id == chat_id
        ).first()

        if not chat:
            raise HTTPException(404, "Chat not found")

        title = request.title.strip()

        if not title:
            raise HTTPException(400, "Title cannot be empty")

        chat.title = title[:200]
        db.commit()

        return {"success": True, "title": chat.title}

    finally:
        db.close()


@app.delete("/chats/{chat_id}")
def delete_chat(chat_id: str):
    db = SessionLocal()

    try:
        db.query(ChatMessage).filter(
            ChatMessage.chat_id == chat_id
        ).delete(synchronize_session=False)

        db.query(ChatSession).filter(
            ChatSession.id == chat_id
        ).delete(synchronize_session=False)

        db.commit()

        return {"success": True, "deleted_chat": chat_id}

    except Exception:
        db.rollback()
        raise HTTPException(500, "Could not delete chat")

    finally:
        db.close()


# NORMAL CHAT
@app.post("/chat")
async def chat(request: ChatRequest):
    db = SessionLocal()

    try:
        session = db.query(ChatSession).filter(
            ChatSession.id == request.chat_id
        ).first()

        if not session:
            session = ChatSession(
                id=request.chat_id,
                title=request.message[:45] or "نوی چټ"
            )
            db.add(session)
            db.flush()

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


# STREAMING CHAT
@app.post("/chat/stream")
async def chat_stream(request: ChatRequest):

    async def generate():
        db = SessionLocal()

        try:
            session = db.query(ChatSession).filter(
                ChatSession.id == request.chat_id
            ).first()

            if not session:
                session = ChatSession(
                    id=request.chat_id,
                    title=request.message[:45] or "نوی چټ"
                )
                db.add(session)
                db.flush()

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

            full_answer = ""

            async for chunk in ask_ai_stream(
                messages,
                request.model
            ):
                full_answer += chunk

                yield (
                    "data: "
                    + json.dumps(
                        {"content": chunk},
                        ensure_ascii=False
                    )
                    + "\n\n"
                )

            db.add(ChatMessage(
                chat_id=request.chat_id,
                role="user",
                content=request.message
            ))

            db.add(ChatMessage(
                chat_id=request.chat_id,
                role="assistant",
                content=full_answer
            ))

            db.commit()

            yield "data: [DONE]\n\n"

        except Exception:
            db.rollback()

            yield (
                "data: "
                + json.dumps(
                    {"error": "AI service or database is unavailable"},
                    ensure_ascii=False
                )
                + "\n\n"
            )

        finally:
            db.close()

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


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