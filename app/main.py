
import os
import json
import re
import logging

from pathlib import Path
from datetime import datetime, timezone

from fastapi import (
    FastAPI,
    HTTPException,
    Depends
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)
from pydantic import BaseModel, Field, ConfigDict

from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    inspect,
    text
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import (
    declarative_base,
    sessionmaker,
    Session
)

from app.ai import ask_ai, ask_ai_stream

from app.auth import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token
)

from app.news_routes import router as news_router


# ==================================================
# LOGGING
# ==================================================

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

logger = logging.getLogger("raad_ai.main")


# ==================================================
# FASTAPI APPLICATION
# ==================================================

app = FastAPI(
    title="RAAD AI",
    description="Personal AI Agent with News Intelligence",
    version="6.2.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(news_router)


# ==================================================
# WEB FILES
# ==================================================

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

WEB_FILE = WEB_DIR / "index.html"
MANIFEST_FILE = WEB_DIR / "manifest.json"
SERVICE_WORKER_FILE = WEB_DIR / "service-worker.js"

ICONS_DIR = WEB_DIR / "icons"

ASSET_LINKS_FILE = (
    WEB_DIR / ".well-known" / "assetlinks.json"
)


# ==================================================
# DATABASE CONFIGURATION
# ==================================================

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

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


engine = None
SessionLocal = None

if DATABASE_URL:

    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=5,
        max_overflow=10
    )

    SessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine
    )


Base = declarative_base()

security = HTTPBearer(auto_error=False)


# ==================================================
# DATABASE MODELS
# ==================================================

class User(Base):

    __tablename__ = "users"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    name = Column(
        String(100),
        nullable=False
    )

    email = Column(
        String(254),
        unique=True,
        index=True,
        nullable=False
    )

    password_hash = Column(
        String(255),
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )


class ChatSession(Base):

    __tablename__ = "chat_sessions"

    id = Column(
        String(100),
        primary_key=True
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
        index=True
    )

    title = Column(
        String(200),
        default="نوی چټ",
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )


class ChatMessage(Base):

    __tablename__ = "chat_messages"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    chat_id = Column(
        String(100),
        index=True,
        nullable=False
    )

    role = Column(
        String(20),
        nullable=False
    )

    content = Column(
        Text,
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )


class UserMemory(Base):

    __tablename__ = "user_memories"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        index=True,
        nullable=False
    )

    content = Column(
        Text,
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )


# ==================================================
# DATABASE STARTUP AND MIGRATIONS
# ==================================================

@app.on_event("startup")
def startup():

    if engine is None:

        logger.critical("DATABASE_URL is missing")

        raise RuntimeError(
            "DATABASE_URL is missing"
        )

    try:

        Base.metadata.create_all(bind=engine)

        inspector = inspect(engine)

        columns = {
            column["name"]
            for column in inspector.get_columns(
                "chat_sessions"
            )
        }

        if "user_id" not in columns:

            logger.info(
                "Adding user_id column to chat_sessions"
            )

            with engine.begin() as connection:

                connection.execute(
                    text(
                        "ALTER TABLE chat_sessions "
                        "ADD COLUMN user_id INTEGER "
                        "REFERENCES users(id)"
                    )
                )

        with engine.begin() as connection:

            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS "
                    "ix_chat_sessions_user_id "
                    "ON chat_sessions(user_id)"
                )
            )

            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS "
                    "ix_chat_messages_chat_id "
                    "ON chat_messages(chat_id)"
                )
            )

            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS "
                    "ix_user_memories_user_id "
                    "ON user_memories(user_id)"
                )
            )

        logger.info("RAAD AI database initialized")

    except Exception:

        logger.exception(
            "Database startup or migration failed"
        )

        raise


# ==================================================
# DATABASE DEPENDENCY
# ==================================================

def get_db():

    if SessionLocal is None:

        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )

    db = SessionLocal()

    try:

        yield db

    finally:

        db.close()


# ==================================================
# AUTHENTICATION
# ==================================================

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):

    if credentials is None:

        raise HTTPException(
            status_code=401,
            detail="Login required"
        )

    try:

        payload = decode_access_token(
            credentials.credentials
        )

        user_id = int(
            payload.get("sub", 0)
        )

        if user_id <= 0:
            raise ValueError("Invalid user ID")

    except Exception:

        raise HTTPException(
            status_code=401,
            detail="Invalid or expired login token"
        )

    user = (
        db.query(User)
        .filter(User.id == user_id)
        .first()
    )

    if not user:

        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    return user


# ==================================================
# REQUEST MODELS
# ==================================================

class RegisterRequest(BaseModel):

    name: str = Field(
        min_length=2,
        max_length=100
    )

    email: str = Field(
        min_length=5,
        max_length=254
    )

    password: str = Field(
        min_length=8,
        max_length=128
    )


class LoginRequest(BaseModel):

    email: str = Field(
        min_length=5,
        max_length=254
    )

    password: str = Field(
        min_length=8,
        max_length=128
    )


class ChatRequest(BaseModel):

    message: str = Field(
        min_length=1,
        max_length=20000
    )

    model: str = Field(
        min_length=1,
        max_length=150
    )

    chat_id: str = Field(
        default="default",
        min_length=1,
        max_length=100
    )

    history: list[dict] = Field(
        default_factory=list
    )

    model_config = ConfigDict(
        extra="ignore"
    )


class NewChatRequest(BaseModel):

    chat_id: str = Field(
        min_length=1,
        max_length=100
    )

    title: str = Field(
        default="نوی چټ",
        min_length=1,
        max_length=200
    )


class RenameChatRequest(BaseModel):

    title: str = Field(
        min_length=1,
        max_length=200
    )


class MemoryRequest(BaseModel):

    content: str = Field(
        min_length=1,
        max_length=3000
    )


# ==================================================
# HOME AND PWA FILES
# ==================================================

@app.get("/")
async def home():

    if not WEB_FILE.is_file():

        raise HTTPException(
            404,
            "Web interface not found"
        )

    return FileResponse(
        WEB_FILE,
        media_type="text/html",
        headers={
            "Cache-Control": "no-cache"
        }
    )


@app.get("/manifest.json")
async def manifest():

    if not MANIFEST_FILE.is_file():

        raise HTTPException(
            404,
            "PWA manifest not found"
        )

    return FileResponse(
        MANIFEST_FILE,
        media_type="application/manifest+json",
        headers={
            "Cache-Control": "no-cache"
        }
    )


@app.get("/service-worker.js")
async def service_worker():

    if not SERVICE_WORKER_FILE.is_file():

        raise HTTPException(
            404,
            "Service worker not found"
        )

    return FileResponse(
        SERVICE_WORKER_FILE,
        media_type="application/javascript",
        headers={
            "Cache-Control": "no-cache",
            "Service-Worker-Allowed": "/"
        }
    )


@app.get("/.well-known/assetlinks.json")
async def android_asset_links():

    if not ASSET_LINKS_FILE.is_file():

        raise HTTPException(
            404,
            "Android asset links not found"
        )

    return FileResponse(
        ASSET_LINKS_FILE,
        media_type="application/json",
        headers={
            "Cache-Control": "no-cache"
        }
    )


@app.get("/icons/{icon_name}")
async def app_icon(icon_name: str):

    if icon_name not in (
        "icon-192.png",
        "icon-512.png"
    ):

        raise HTTPException(
            404,
            "Icon not found"
        )

    icon_file = ICONS_DIR / icon_name

    if not icon_file.is_file():

        raise HTTPException(
            404,
            "Icon file not found"
        )

    return FileResponse(
        icon_file,
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=86400"
        }
    )


# ==================================================
# HEALTH CHECK
# ==================================================

@app.get("/health")
async def health(db: Session = Depends(get_db)):

    try:

        db.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
            "service": "RAAD AI",
            "version": "6.2.0"
        }

    except Exception:

        logger.exception("Health check failed")

        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "database": "unavailable"
            }
        )


# ==================================================
# REGISTER
# ==================================================

@app.post("/auth/register")
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db)
):

    name = request.name.strip()
    email = request.email.strip().lower()

    if len(name) < 2:

        raise HTTPException(
            400,
            "Name is required"
        )

    if not re.fullmatch(
        r"[^@\s]+@[^@\s]+\.[^@\s]+",
        email
    ):

        raise HTTPException(
            400,
            "Invalid email address"
        )

    existing = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if existing:

        raise HTTPException(
            409,
            "Email already registered"
        )

    try:

        user = User(
            name=name,
            email=email,
            password_hash=hash_password(
                request.password
            )
        )

        db.add(user)
        db.commit()
        db.refresh(user)

        token = create_access_token(user.id)

        return {
            "success": True,
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": user.id,
                "name": user.name,
                "email": user.email
            }
        }

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            409,
            "Email already registered"
        )

    except Exception:

        db.rollback()

        logger.exception("Registration failed")

        raise HTTPException(
            500,
            "Could not create account"
        )


# ==================================================
# LOGIN
# ==================================================

@app.post("/auth/login")
def login(
    request: LoginRequest,
    db: Session = Depends(get_db)
):

    email = request.email.strip().lower()

    user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if not user or not verify_password(
        request.password,
        user.password_hash
    ):

        raise HTTPException(
            401,
            "Incorrect email or password"
        )

    token = create_access_token(user.id)

    return {
        "success": True,
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email
        }
    }


# ==================================================
# CURRENT USER
# ==================================================

@app.get("/auth/me")
def current_user_info(
    user: User = Depends(get_current_user)
):

    return {
        "id": user.id,
        "name": user.name,
        "email": user.email
    }


# ==================================================
# PERSONAL MEMORY
# ==================================================

@app.get("/memory")
def get_memories(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    memories = (
        db.query(UserMemory)
        .filter(
            UserMemory.user_id == user.id
        )
        .order_by(
            UserMemory.id.desc()
        )
        .all()
    )

    return {
        "memories": [
            {
                "id": item.id,
                "content": item.content,
                "created_at": item.created_at
            }
            for item in memories
        ]
    }


@app.post("/memory")
def add_memory(
    request: MemoryRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    content = request.content.strip()

    if not content:

        raise HTTPException(
            400,
            "Memory cannot be empty"
        )

    memory = UserMemory(
        user_id=user.id,
        content=content
    )

    try:

        db.add(memory)
        db.commit()
        db.refresh(memory)

        return {
            "success": True,
            "id": memory.id,
            "content": memory.content
        }

    except Exception:

        db.rollback()

        logger.exception("Memory creation failed")

        raise HTTPException(
            500,
            "Could not save memory"
        )


@app.delete("/memory/{memory_id}")
def delete_memory(
    memory_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    memory = (
        db.query(UserMemory)
        .filter(
            UserMemory.id == memory_id,
            UserMemory.user_id == user.id
        )
        .first()
    )

    if not memory:

        raise HTTPException(
            404,
            "Memory not found"
        )

    db.delete(memory)
    db.commit()

    return {
        "success": True
    }


# ==================================================
# CHAT HELPERS
# ==================================================

def get_owned_chat(
    db: Session,
    chat_id: str,
    user_id: int
):

    return (
        db.query(ChatSession)
        .filter(
            ChatSession.id == chat_id,
            ChatSession.user_id == user_id
        )
        .first()
    )


def prepare_messages(
    db: Session,
    request: ChatRequest,
    user: User
):

    chat_id = request.chat_id.strip()

    if not chat_id:

        raise HTTPException(
            400,
            "Invalid chat ID"
        )

    chat = get_owned_chat(
        db,
        chat_id,
        user.id
    )

    if not chat:

        existing = (
            db.query(ChatSession)
            .filter(
                ChatSession.id == chat_id
            )
            .first()
        )

        if existing:

            raise HTTPException(
                404,
                "Chat not found"
            )

        chat = ChatSession(
            id=chat_id,
            user_id=user.id,
            title=request.message.strip()[:45] or "نوی چټ"
        )

        try:

            db.add(chat)
            db.commit()
            db.refresh(chat)

        except IntegrityError:

            db.rollback()

            chat = get_owned_chat(
                db,
                chat_id,
                user.id
            )

            if not chat:

                raise HTTPException(
                    409,
                    "Chat could not be created"
                )

    memories = (
        db.query(UserMemory)
        .filter(
            UserMemory.user_id == user.id
        )
        .order_by(
            UserMemory.id.desc()
        )
        .limit(30)
        .all()
    )

    memory_text = "\n".join(
        item.content
        for item in reversed(memories)
    )

    system_prompt = (
        "You are RAAD AI, a helpful personal AI assistant. "
        "Respond in the user's language. "
        "Be accurate, clear and helpful. "
        "Do not invent facts or sources."
    )

    if memory_text:

        system_prompt += (
            "\n\nThe following are saved facts about this user. "
            "Use them when relevant, but do not invent "
            "additional facts:\n"
            + memory_text
        )

    messages = [
        {
            "role": "system",
            "content": system_prompt
        }
    ]

    records = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.chat_id == chat_id
        )
        .order_by(
            ChatMessage.id.desc()
        )
        .limit(20)
        .all()
    )

    for item in reversed(records):

        if item.role in ("user", "assistant"):

            messages.append({
                "role": item.role,
                "content": item.content
            })

    messages.append({
        "role": "user",
        "content": request.message
    })

    return chat, messages


def save_chat_messages(
    db: Session,
    chat_id: str,
    user_message: str,
    answer: str
):

    db.add(
        ChatMessage(
            chat_id=chat_id,
            role="user",
            content=user_message
        )
    )

    db.add(
        ChatMessage(
            chat_id=chat_id,
            role="assistant",
            content=answer
        )
    )

    db.commit()


# ==================================================
# CREATE CHAT
# ==================================================

@app.post("/chats")
def create_chat(
    request: NewChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    chat_id = request.chat_id.strip()
    title = request.title.strip()

    if not chat_id or not title:

        raise HTTPException(
            400,
            "Chat ID and title are required"
        )

    existing = (
        db.query(ChatSession)
        .filter(
            ChatSession.id == chat_id
        )
        .first()
    )

    if existing:

        if existing.user_id != user.id:

            raise HTTPException(
                404,
                "Chat not found"
            )

        return {
            "success": True,
            "chat_id": existing.id
        }

    chat = ChatSession(
        id=chat_id,
        user_id=user.id,
        title=title[:200]
    )

    try:

        db.add(chat)
        db.commit()

        return {
            "success": True,
            "chat_id": chat.id
        }

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            409,
            "Chat already exists"
        )


# ==================================================
# LIST USER CHATS
# ==================================================

@app.get("/chats")
def get_chats(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    chats = (
        db.query(ChatSession)
        .filter(
            ChatSession.user_id == user.id
        )
        .order_by(
            ChatSession.created_at.desc()
        )
        .all()
    )

    return {
        "chats": [
            {
                "chat_id": chat.id,
                "title": chat.title,
                "created_at": chat.created_at
            }
            for chat in chats
        ]
    }


# ==================================================
# RENAME CHAT
# ==================================================

@app.patch("/chats/{chat_id}")
def rename_chat(
    chat_id: str,
    request: RenameChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    chat = get_owned_chat(
        db,
        chat_id,
        user.id
    )

    if not chat:

        raise HTTPException(
            404,
            "Chat not found"
        )

    title = request.title.strip()

    if not title:

        raise HTTPException(
            400,
            "Title cannot be empty"
        )

    chat.title = title[:200]

    db.commit()

    return {
        "success": True,
        "title": chat.title
    }


# ==================================================
# DELETE CHAT
# ==================================================

@app.delete("/chats/{chat_id}")
def delete_chat(
    chat_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    chat = get_owned_chat(
        db,
        chat_id,
        user.id
    )

    if not chat:

        raise HTTPException(
            404,
            "Chat not found"
        )

    try:

        db.query(ChatMessage).filter(
            ChatMessage.chat_id == chat_id
        ).delete(
            synchronize_session=False
        )

        db.delete(chat)
        db.commit()

        return {
            "success": True,
            "deleted_chat": chat_id
        }

    except Exception:

        db.rollback()

        logger.exception("Chat deletion failed")

        raise HTTPException(
            500,
            "Could not delete chat"
        )


# ==================================================
# NORMAL CHAT
# ==================================================

@app.post("/chat")
async def chat(
    request: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    try:

        chat_session, messages = prepare_messages(
            db,
            request,
            user
        )

        answer = await ask_ai(
            messages,
            request.model.strip()
        )

        if not answer:

            raise RuntimeError(
                "AI returned an empty response"
            )

        save_chat_messages(
            db,
            chat_session.id,
            request.message,
            answer
        )

        return {
            "reply": answer,
            "chat_id": chat_session.id
        }

    except HTTPException:
        raise

    except ValueError as error:

        db.rollback()

        raise HTTPException(
            400,
            str(error)
        )

    except Exception:

        db.rollback()

        logger.exception("Normal chat failed")

        raise HTTPException(
            502,
            "AI service or database is temporarily unavailable"
        )


# ==================================================
# STREAMING CHAT
# ==================================================

@app.post("/chat/stream")
async def chat_stream(
    request: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    try:

        chat_session, messages = prepare_messages(
            db,
            request,
            user
        )

        chat_id = chat_session.id

    except HTTPException:
        raise

    except Exception:

        db.rollback()

        logger.exception(
            "Could not prepare streaming chat"
        )

        raise HTTPException(
            500,
            "Could not prepare chat"
        )

    async def generate():

        full_answer = ""

        try:

            async for chunk in ask_ai_stream(
                messages,
                request.model.strip()
            ):

                if not chunk:
                    continue

                full_answer += chunk

                yield (
                    "data: "
                    + json.dumps(
                        {
                            "content": chunk
                        },
                        ensure_ascii=False
                    )
                    + "\n\n"
                )

            if not full_answer.strip():

                raise ValueError(
                    "AI returned an empty response"
                )

            save_chat_messages(
                db,
                chat_id,
                request.message,
                full_answer
            )

            yield "data: [DONE]\n\n"

        except Exception:

            db.rollback()

            logger.exception(
                "Streaming chat failed"
            )

            yield (
                "data: "
                + json.dumps(
                    {
                        "error": (
                            "AI service or database "
                            "is unavailable"
                        )
                    },
                    ensure_ascii=False
                )
                + "\n\n"
            )

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


# ==================================================
# CHAT HISTORY
# ==================================================

@app.get("/history/{chat_id}")
def get_history(
    chat_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    chat = get_owned_chat(
        db,
        chat_id,
        user.id
    )

    if not chat:

        raise HTTPException(
            404,
            "Chat not found"
        )

    records = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.chat_id == chat_id
        )
        .order_by(
            ChatMessage.id.asc()
        )
        .all()
    )

    return {
        "chat_id": chat_id,
        "messages": [
            {
                "role": item.role,
                "content": item.content,
                "created_at": item.created_at
            }
            for item in records
        ]
    }