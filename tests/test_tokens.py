from fastapi.testclient import TestClient
from app.main import app, _rate_windows
from app import extra, usage_tracking


def test_tokens_are_recorded_per_user(monkeypatch):
    async def fake(messages, model):
        usage_tracking.record(model, {"prompt_tokens": 10, "completion_tokens": 5})
        return "ok"
    monkeypatch.setattr(extra, "ask_ai", fake)
    _rate_windows.clear()
    with TestClient(app) as c:
        def auth(email):
            r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"})
            return {"Authorization": "Bearer " + r.json()["access_token"]}
        a, b = auth("t@x.io"), auth("u@x.io")
        c.post("/api/documents", headers=a, files={"file": ("p.txt", b"budget meeting Monday")})
        c.post("/api/documents/ask", headers=a, json={"question": "budget meeting?", "model": "m1"})
        row = c.get("/api/usage", headers=a).json()["month"][0]
        assert (row["prompt_tokens"], row["completion_tokens"], row["reported_cost"]) == (10, 5, None)
        assert c.get("/api/usage", headers=b).json()["month"] == []
