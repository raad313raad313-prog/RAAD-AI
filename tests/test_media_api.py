import asyncio

from fastapi.testclient import TestClient

from app import multimodal
from app.main import app, _rate_windows


def test_images_are_private_to_the_chat_owner(monkeypatch):
    _rate_windows.clear()

    async def fake(model, messages):
        return "a bird"
    monkeypatch.setattr(multimodal, "see", fake)
    with TestClient(app) as c:
        def make(email):
            r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"}).json()
            return {"Authorization": "Bearer " + r["access_token"]}
        a, b = make("mm1@x.io"), make("mm2@x.io")
        png = {"files": ("a.png", b"\x89PNG\r\n\x1a\nxx")}
        r = c.post("/api/media/ask", headers=a, files=png, data={"question": "what?"})
        assert r.json()["answer"] == "a bird"
        again = {"question": "what?", "chat_id": r.json()["chat_id"]}
        assert c.post("/api/media/ask", headers=b, files=png, data=again).status_code == 404
        bad = c.post("/api/media/ask", headers=a, files={"files": ("a.exe", b"MZ")}, data={"question": "?"})
        assert bad.status_code == 415


def test_chat_taken_by_another_user_during_the_provider_call(monkeypatch):
    with TestClient(app) as c:
        def make(email):
            r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"}).json()
            return {"Authorization": "Bearer " + r["access_token"]}
        a, b = make("race1@x.io"), make("race2@x.io")

        async def fake(model, messages):
            # This fake runs on the app's event loop, so the sync test client must be called from another thread.
            taken = await asyncio.to_thread(c.post, "/chats", headers=b, json={"chat_id": "raced", "title": "b"})
            assert taken.status_code == 200
            return "a bird"
        monkeypatch.setattr(multimodal, "see", fake)
        r = c.post("/api/media/ask", headers=a, files={"files": ("a.png", b"\x89PNG\r\n\x1a\nxx")},
                   data={"question": "what?", "chat_id": "raced"})
        assert r.status_code == 404
        assert c.get("/history/raced", headers=b).json()["messages"] == []