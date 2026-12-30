from fastapi.testclient import TestClient
from app.main import app
import app.main as main


def test_project_context_and_isolation(monkeypatch):
    seen = []

    async def fake(messages, model):
        seen.append(messages[0]["content"])
        return "ok"
    monkeypatch.setattr(main, "ask_ai", fake)
    main._rate_windows.clear()
    with TestClient(app) as c:
        def auth(email):
            r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"})
            return {"Authorization": "Bearer " + r.json()["access_token"]}
        a, b = auth("p@x.io"), auth("q@x.io")
        c.post("/projects", headers=a, json={"name": "Apollo", "description": "Be brief"})
        rows = c.get("/projects", headers=a).json()
        pid = (rows["projects"] if isinstance(rows, dict) else rows)[0]["id"]
        c.post("/chats", headers=a, json={"chat_id": "pc1", "title": "t"})
        doc = c.post("/api/documents", headers=a, files={"file": ("p.txt", b"budget meeting Monday")}).json()
        assert c.post(f"/projects/{pid}/chats/pc1", headers=a).status_code == 200
        assert c.post(f"/projects/{pid}/documents/{doc['id']}", headers=a).status_code == 200
        c.post(f"/projects/{pid}/memory", headers=a, json={"content": "client is Sam"})
        assert c.get(f"/projects/{pid}", headers=b).status_code == 404
        assert c.post(f"/projects/{pid}/chats/pc1", headers=b).status_code == 404
        c.post("/chat", headers=a, json={"message": "when is the budget meeting?", "model": "m", "chat_id": "pc1"})
        assert all(t in seen[-1] for t in ("Be brief", "client is Sam", "Monday"))
        assert c.delete(f"/projects/{pid}", headers=a).status_code == 200
        c.post("/chat", headers=a, json={"message": "budget?", "model": "m", "chat_id": "pc1"})
        assert "Be brief" not in seen[-1]
