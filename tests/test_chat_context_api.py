from fastapi.testclient import TestClient

from app import agents, main as m
from app.main import app, _rate_windows


def user(c, email):
    r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"}).json()
    return {"Authorization": "Bearer " + r["access_token"]}


def body(message, chat_id):
    return {"message": message, "model": "test-model", "chat_id": chat_id}


def test_chat_keeps_context_and_isolates_users(monkeypatch):
    _rate_windows.clear()
    seen = []

    async def fake(messages, model):
        seen.append(messages)
        return "Redis is a data store."
    monkeypatch.setattr(m, "ask_ai", fake)
    with TestClient(app) as c:
        a, b = user(c, "ctx1@x.io"), user(c, "ctx2@x.io")
        assert c.post("/chat", headers=a, json=body("Explain Redis", "ctx-chat")).status_code == 200
        assert c.post("/chat", headers=a, json=body("why is that?", "ctx-chat")).status_code == 200
        assert [x["content"] for x in seen[-1][1:]] == ["Explain Redis", "Redis is a data store.", "why is that?"]
        assert c.post("/chat", headers=b, json=body("show me", "ctx-chat")).status_code == 404
        assert len(seen) == 2


def test_stream_failure_is_reported_without_details_and_not_saved(monkeypatch):
    _rate_windows.clear()

    async def broken(messages, model):
        yield "partial"
        raise RuntimeError("secret provider detail")
    monkeypatch.setattr(m, "ask_ai_stream", broken)
    with TestClient(app) as c:
        a = user(c, "ctx3@x.io")
        r = c.post("/chat/stream", headers=a, json=body("hello", "ctx-stream"))
        assert "partial" in r.text and '"error"' in r.text
        assert "secret provider detail" not in r.text and "[DONE]" not in r.text
        with m.SessionLocal() as db:
            assert db.query(m.ChatMessage).filter_by(chat_id="ctx-stream").count() == 0


def test_agent_suggestion_respects_access(monkeypatch):
    _rate_windows.clear()
    with TestClient(app) as c:
        a = user(c, "ctx4@x.io")
        with m.SessionLocal() as db:
            row = agents.Agent(name="Astronomy Guide", description="telescope nebula", category="astronomy",
                               instructions="x", model="test-model", active=True, public=False)
            db.add(row)
            db.commit()
            aid = row.id
        ask = lambda: c.post("/api/my-agents/suggest", headers=a, json={"message": "telescope nebula"}).json()
        assert ask() == {"agent_id": None}
        with m.SessionLocal() as db:
            db.get(agents.Agent, aid).public = True
            db.commit()
        assert ask() == {"agent_id": aid}
