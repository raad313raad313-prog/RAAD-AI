import app.main as m  # speech provider and AI are mocked
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from app import voice


def test_voice_auth_turn_and_usage(monkeypatch):
    monkeypatch.setenv("VOICE_ENABLED", "true")

    async def stt(audio, ext, language):
        return "سلام", 1.5

    async def tts(text):
        return b"mp3"

    async def ai(*a, **k):
        return "وعلیکم."

    monkeypatch.setattr(voice.provider, "stt", stt)
    monkeypatch.setattr(voice.provider, "tts", tts)
    monkeypatch.setattr(m, "ask_ai", ai)
    m._rate_windows.clear()
    with TestClient(m.app) as c:
        token = c.post("/auth/register", json={"name": "vo", "email": "vo@x.io", "password": "password123"}).json()["access_token"]
        start = {"token": token, "chat_id": "vc1", "model": "m", "language": "ps"}
        with pytest.raises(WebSocketDisconnect):
            with c.websocket_connect("/ws/voice") as ws:
                ws.send_json({**start, "token": "bad"})
                ws.receive_json()
        with c.websocket_connect("/ws/voice") as ws:
            ws.send_json(start)
            assert ws.receive_json()["state"] == "ready"
            ws.send_bytes(b"junk")
            assert ws.receive_json()["type"] == "error"
            ws.send_bytes(b"OggS" + bytes(20))
            seen = []
            while not seen or seen[-1]["type"] not in ("done", "error"):
                seen.append(ws.receive_json())
        assert [x["type"] for x in seen if x["type"] != "status"] == ["transcript", "reply", "audio", "done"], seen
    with m.SessionLocal() as db:
        row = db.query(voice.VoiceUsage).filter_by(chat_id="vc1").one()
        assert row.stt_seconds == 1.5 and row.tts_characters > 0
