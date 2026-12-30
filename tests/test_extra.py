from fastapi.testclient import TestClient
from app.main import app
from app import extra


def test_documents_usage_revocation_and_redo(monkeypatch):
    async def fake(messages, model):
        return "found"
    monkeypatch.setattr(extra, "ask_ai", fake)
    with TestClient(app) as c:
        def auth(email):
            r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"})
            return {"Authorization": "Bearer " + r.json()["access_token"]}
        a, b = auth("d@x.io"), auth("e@x.io")
        doc = c.post("/api/documents", headers=a, files={"file": ("n.txt", b"the launch date is Friday")}).json()
        ask = {"question": "launch date?"}
        assert c.post("/api/documents/ask", headers=a, json=ask).json()["sources"] == ["n.txt"]
        assert c.post("/api/documents/ask", headers=b, json=ask).json()["sources"] == []
        assert c.delete(f"/api/documents/{doc['id']}", headers=b).status_code == 404
        assert c.get("/api/usage", headers=a).json()["days"][0]["requests"] == 1
        monkeypatch.setenv("DAILY_AI_LIMIT", "1")
        assert c.post("/api/documents/ask", headers=a, json=ask).status_code == 429
        c.post("/chats", headers=a, json={"chat_id": "r1", "title": "t"})
        assert c.delete("/chats/r1/last", headers=a).status_code == 404
        assert c.get("/chats/r1/export", headers=b).status_code == 404
        new = c.post("/auth/password", headers=a, json={"current_password": "password123", "new_password": "password456"}).json()
        assert c.get("/auth/me", headers=a).status_code == 401
        a = {"Authorization": "Bearer " + new["access_token"]}
        assert c.get("/auth/me", headers=a).status_code == 200
        login = c.post("/auth/login", json={"email": "d@x.io", "password": "password456"}).json()
        assert c.get("/auth/me", headers={"Authorization": "Bearer " + login["access_token"]}).status_code == 200
