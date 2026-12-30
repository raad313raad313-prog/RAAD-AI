import pytest
from fastapi.testclient import TestClient
from app.main import app
from app import advanced

@pytest.fixture(scope="module")
def c():
    with TestClient(app) as client:
        yield client

def auth(c, email):
    r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"})
    return {"Authorization": "Bearer " + r.json()["access_token"]}

def test_isolation_search_memory(c):
    a, b = auth(c, "a@x.io"), auth(c, "b@x.io")
    assert c.post("/chats", headers=a, json={"chat_id": "c1", "title": "secret plan"}).status_code == 200
    assert c.get("/search/chats?q=secret", headers=a).json()["results"]
    assert not c.get("/search/chats?q=secret", headers=b).json()["results"]
    assert c.get("/history/c1", headers=b).status_code == 404
    m = c.post("/memory", headers=a, json={"content": "likes tea"})
    mid = c.get("/memory", headers=a).json()
    mid = (mid.get("memories") or mid.get("items"))[0]["id"]
    assert c.patch(f"/memory/{mid}", headers=b, json={"content": "x"}).status_code == 404
    assert c.patch(f"/memory/{mid}", headers=a, json={"content": "coffee"}).status_code == 200

def test_agents_vision_image(c, monkeypatch):
    async def fake(messages, model):
        return "ok"
    monkeypatch.setattr(advanced, "ask_ai", fake)
    h = auth(c, "c@x.io")
    r = c.post("/api/agents/run", headers=h, json={"task": "plan", "parallel": True}).json()
    assert r["completed_agents"] == 3 and r["final"] == "ok"
    png = {"file": ("a.png", b"\x89PNG123", "image/png")}
    assert c.post("/api/vision/analyze", headers=h, files=png).json()["answer"] == "ok"
    assert c.post("/api/vision/analyze", headers=h, files={"file": ("a.png", b"nope")}).status_code == 415
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake")
    monkeypatch.delenv("IMAGE_MODEL", raising=False)
    assert c.post("/api/images/generate", headers=h, json={"prompt": "a cat"}).status_code == 503
    assert c.post("/api/agents/run", json={"task": "plan"}).status_code == 401
