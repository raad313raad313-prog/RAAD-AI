"""Turn-based voice chat over a WebSocket: speech -> text -> the normal chat -> speech."""
import asyncio
import base64
import logging
import os
import re
import time

import httpx
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Session

from urllib.parse import urlsplit

from app.security_core import PLACEHOLDER
from app import account, jobs, main as m, rbac, usage_tracking

logger = logging.getLogger("raad_ai.voice")
router = APIRouter()
LANGUAGES = {"en": "English", "ar": "Arabic", "fa": "Dari", "ps": "Pashto"}
MAX_AUDIO = 10 * 1024 * 1024
sessions: set[int] = set()  # one live session per user per web process


class VoiceUsage(m.Base):
    __tablename__ = "voice_usage"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    chat_id = Column(String(100), nullable=False)
    provider = Column(String(200), nullable=False)
    models = Column(String(200), nullable=False)
    stt_seconds = Column(Float)  # only when the provider reports it
    tts_characters = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), default=jobs.now)


def env(name, default):
    return os.getenv(name) or default


def config():
    return {"enabled": env("VOICE_ENABLED", "false").lower() == "true" and os.getenv("RAAD_FREE_ONLY", "true").strip().lower() in ("0", "false", "no", "off"),
            "provider": env("VOICE_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            "stt_model": env("VOICE_STT_MODEL", "whisper-1"), "tts_model": env("VOICE_TTS_MODEL", "tts-1"),
            "voice": env("VOICE_NAME", "alloy"), "max_session_seconds": int(env("VOICE_MAX_SESSION_SECONDS", "900"))}


class Provider:
    """Any OpenAI-compatible speech API. Replace this class to support another kind."""

    async def post(self, path, **kwargs):
        headers = {"Authorization": "Bearer " + os.getenv("VOICE_API_KEY", "")}
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(config()["provider"] + path, headers=headers, **kwargs)
        r.raise_for_status()
        return r

    async def stt(self, audio, ext, language):
        model = config()["stt_model"]
        data = {"model": model, "response_format": "verbose_json" if model == "whisper-1" else "json"}
        if language:
            data["language"] = language
        out = (await self.post("/audio/transcriptions", data=data, files={"file": ("speech." + ext, audio)})).json()
        return out.get("text", "").strip(), out.get("duration")

    async def tts(self, text):
        c = config()
        return (await self.post("/audio/speech", json={"model": c["tts_model"], "voice": c["voice"],
                                                       "input": text, "response_format": "mp3"})).content


provider = Provider()


def audio_type(data):
    for ext, ok in (("webm", data[:4] == b"\x1aE\xdf\xa3"), ("ogg", data[:4] == b"OggS"),
                    ("mp4", data[4:8] == b"ftyp"), ("wav", data[:4] == b"RIFF")):
        if ok:
            return ext
    return None


def sentences(text):
    out = [""]
    for part in re.split(r"(?<=[.!?؟۔\n])", text):
        for i in range(0, len(part), 1000):
            if len(out[-1]) + len(part[i:i + 1000]) > 1000 or len(out[-1]) > 200:
                out.append("")
            out[-1] += part[i:i + 1000]
    return [x for x in out if x.strip()]


def current_user(db, token, ws):
    # With cookie sign-in the browser only holds a placeholder; then require a same-origin page.
    if token == PLACEHOLDER and urlsplit(ws.headers.get("origin", "")).netloc != ws.headers.get("host"):
        raise HTTPException(401, "Invalid origin")
    return m.get_current_user(ws, HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db)


async def turn(ws, audio, start):
    usage = None
    try:
        ext = audio_type(audio)
        if not ext or len(audio) > MAX_AUDIO:
            raise HTTPException(415, "Unsupported or oversized audio")
        with m.SessionLocal() as db:
            user = current_user(db, start["token"], ws)  # expiry and sign-out apply to every turn
            m.count_request(user, db)  # verification and daily limit, before any paid call
            usage_tracking.current_user.set(user.id)
            await ws.send_json({"type": "status", "state": "transcribing"})
            language = start.get("language") if start.get("language") in LANGUAGES else ""
            text, seconds = await provider.stt(audio, ext, language)
            c = config()
            usage = VoiceUsage(user_id=user.id, chat_id=start["chat_id"], provider=c["provider"],
                               models=f"{c['stt_model']}, {c['tts_model']}", stt_seconds=seconds, tts_characters=0)
            if not text:
                return await ws.send_json({"type": "error", "detail": "No speech detected"})
            await ws.send_json({"type": "transcript", "text": text})
            await ws.send_json({"type": "status", "state": "thinking"})
            request = m.ChatRequest(message=text, chat_id=start["chat_id"], model=start["model"],
                                    reply_language=LANGUAGES.get(language, ""))
            reply = (await m.chat(request, user, db))["reply"]
        await ws.send_json({"type": "reply", "text": reply})
        for part in sentences(reply[:4000]):
            speech = await provider.tts(part)
            usage.tts_characters += len(part)
            await ws.send_json({"type": "audio", "data": base64.b64encode(speech).decode()})
        await ws.send_json({"type": "done"})
    except HTTPException as exc:
        await ws.send_json({"type": "error", "detail": str(exc.detail)})
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Voice turn failed")
        await ws.send_json({"type": "error", "detail": "Voice provider failed. Try again."})
    finally:
        if usage:
            with m.SessionLocal() as db:
                db.add(usage)
                db.commit()


@router.websocket("/ws/voice")
async def voice(ws: WebSocket):
    await ws.accept()
    user_id, task = None, None
    try:
        start = await asyncio.wait_for(ws.receive_json(), 10)  # token in a message, never in the URL
        try:
            with m.SessionLocal() as db:
                found = current_user(db, str(start["token"]), ws).id
            start["chat_id"], start["model"] = str(start["chat_id"])[:100], str(start["model"])[:150]
        except Exception:
            return await ws.close(4401)
        if not config()["enabled"] or found in sessions:
            return await ws.close(4403)
        user_id = found
        sessions.add(user_id)
        await ws.send_json({"type": "status", "state": "ready"})
        deadline = time.monotonic() + config()["max_session_seconds"]
        while (left := deadline - time.monotonic()) > 0:
            message = await asyncio.wait_for(ws.receive(), min(left, 180))
            if message["type"] == "websocket.disconnect":
                break
            if message.get("text") == "interrupt" and task:
                task.cancel()
                await ws.send_json({"type": "status", "state": "ready"})
            elif message.get("bytes"):
                if task and not task.done():
                    await ws.send_json({"type": "error", "detail": "Still answering; interrupt first"})
                else:
                    task = asyncio.create_task(turn(ws, message["bytes"], start))
        await ws.close(4408)
    except (asyncio.TimeoutError, WebSocketDisconnect):
        try:
            await ws.close(4408)
        except RuntimeError:
            pass
    finally:
        if task:
            task.cancel()
        sessions.discard(user_id)


@router.get("/admin/voice")
def voice_admin(_=Depends(rbac.require("voice.read")), db: Session = Depends(m.get_db)):
    turns, seconds, chars = db.query(func.count(VoiceUsage.id), func.sum(VoiceUsage.stt_seconds),
                                     func.sum(VoiceUsage.tts_characters)).one()
    cost = None
    if os.getenv("VOICE_STT_COST_PER_MINUTE") and os.getenv("VOICE_TTS_COST_PER_1K_CHARS"):
        cost = ((seconds or 0) / 60 * float(os.environ["VOICE_STT_COST_PER_MINUTE"])
                + (chars or 0) / 1000 * float(os.environ["VOICE_TTS_COST_PER_1K_CHARS"]))
    return {"config": config(), "languages": LANGUAGES, "turns": turns, "stt_seconds": seconds,
            "tts_characters": chars, "estimated_cost": cost}
