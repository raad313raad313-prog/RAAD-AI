from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import agents, providers
from app.main import app, _rate_windows


def test_access_isolation_memory_and_failure(monkeypatch):
    _rate_windows.clear()
    monkeypatch.setenv("PROVIDER_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(providers, "check_url", lambda url: None)
    seen = []

    async def fake(messages, model):
        seen.append(messages)
        if messages[-1]["content"] == "fail":
            raise RuntimeError("secret detail")
        return "answer"
    monkeypatch.setattr(agents, "ask_ai", fake)
    with TestClient(app) as c:
        def make(email):
            r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"}).json()
            return r["user"]["id"], {"Authorization": "Bearer " + r["access_token"]}
        (boss, a), (uid, b) = make("ag1@x.io"), make("ag2@x.io")
        monkeypatch.setenv("ADMIN_USER_IDS", str(boss))
        pid = c.post("/admin/providers", headers=a, json={"name": "AgentP", "base_url": "https://api.example.com/v1",
                                                          "api_key": "k"}).json()["id"]
        c.post("/admin/models", headers=a, json={"provider_id": pid, "model_id": "agent-model"})
        aid = c.post("/admin/agents", headers=a, json={"name": "Helper", "instructions": "hidden rules",
                                                       "model": "agent-model", "memory_turns": 2,
                                                       "active": True, "daily_limit": 2}).json()["id"]
        url = f"/api/my-agents/{aid}/run"
        assert c.post(url, headers=b, json={"message": "hi"}).status_code == 404
        assert c.get("/admin/agents", headers=b).status_code == 403
        c.put(f"/admin/agents/{aid}/access", headers=a, json={"user_ids": [uid]})
        assert "hidden rules" not in c.get("/api/my-agents", headers=b).text
        c.post(url, headers=a, json={"message": "boss private"})
        c.post(url, headers=b, json={"message": "mine"})
        assert "boss private" not in str(seen[-1])
        r = c.post(url, headers=b, json={"message": "fail"})
        assert r.status_code == 502 and "secret detail" not in r.text
        assert c.post(url, headers=b, json={"message": "over"}).status_code == 429
        assert c.get("/admin/agent-stats", headers=a).json()["failed"] >= 1
