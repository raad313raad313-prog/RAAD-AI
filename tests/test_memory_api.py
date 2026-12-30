from fastapi.testclient import TestClient

from app import main as m


def test_chat_memory_dedupe_extraction_and_isolation(monkeypatch):
    m._rate_windows.clear()
    monkeypatch.setenv("MEMORY_AUTO_EXTRACT", "1")

    async def fake(messages, model):
        return "ok"
    monkeypatch.setattr(m, "ask_ai", fake)
    with TestClient(m.app) as c:
        def make(email):
            r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"}).json()
            return {"Authorization": "Bearer " + r["access_token"]}
        a, b = make("mem1@x.io"), make("mem2@x.io")
        for text in ("I live in Kabul.", "I live in Herat."):
            r = c.post("/chat", headers=a, json={"message": text, "model": "x", "chat_id": "mem-chat"})
            assert r.status_code == 200
        saved = [x["content"] for x in c.get("/memory", headers=a).json()["memories"]]
        assert saved == ["Lives in: Herat"]
        assert c.post("/memory", headers=a, json={"content": "lives in herat"}).json()["duplicate"]
        assert c.get("/memory", headers=b).json()["memories"] == []
