from fastapi.testclient import TestClient
from app.main import app, engine, _rate_windows
from app import account, advanced, knowledge


def test_reset_admin_export_delete_and_auto_agents(monkeypatch):
    engine.dispose()
    _rate_windows.clear()
    mails = []
    monkeypatch.setattr(account, "send_mail", lambda to, body: mails.append(body))
    for k, v in {"SMTP_HOST": "smtp.invalid", "PUBLIC_URL": "https://example.com"}.items():
        monkeypatch.setenv(k, v)

    async def fake(messages, model):
        return "coder, critic" if "Pick 1 to 4" in messages[0]["content"] else "ok"
    monkeypatch.setattr(advanced, "ask_ai", fake)
    with TestClient(app) as c:
        def auth(email):
            r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"}).json()
            return r["user"]["id"], {"Authorization": "Bearer " + r["access_token"]}
        (boss, a), (uid, b) = auth("boss@x.io"), auth("z@x.io")
        r = c.post("/api/agents/run", headers=b, json={"task": "fix bug", "auto": True}).json()
        assert [x["agent_id"] for x in r["results"]] == ["coder", "critic"]

        c.post("/auth/forgot", json={"email": "z@x.io"})
        token = mails[0].split("#reset=")[1]
        assert c.get("/auth/me", headers={"Authorization": "Bearer " + token}).status_code == 401
        body = {"token": token, "new_password": "password999"}
        assert c.post("/auth/reset", json=body).status_code == 200
        assert c.post("/auth/reset", json=body).status_code == 400
        login = c.post("/auth/login", json={"email": "z@x.io", "password": "password999"}).json()
        b = {"Authorization": "Bearer " + login["access_token"]}

        assert c.get("/admin/users", headers=b).status_code == 403
        monkeypatch.setenv("ADMIN_USER_IDS", str(boss))
        c.patch(f"/admin/users/{uid}", headers=a, json={"disabled": True})
        assert c.get("/auth/me", headers=b).status_code == 401
        c.patch(f"/admin/users/{uid}", headers=a, json={"disabled": False})
        login = c.post("/auth/login", json={"email": "z@x.io", "password": "password999"}).json()
        b = {"Authorization": "Bearer " + login["access_token"]}

        c.post("/chats", headers=b, json={"chat_id": "z1", "title": "mine"})
        c.post("/memory", headers=b, json={"content": "tea"})
        c.post("/projects", headers=b, json={"name": "P", "description": ""})
        c.post("/api/documents", headers=b, files={"file": ("d.txt", b"hello")})
        assert c.get("/api/account/export", headers=b).json()["memories"] == ["tea"]
        assert c.post("/api/account/delete", headers=b, json={"password": "wrongpass"}).status_code == 400
        assert c.post("/api/account/delete", headers=b, json={"password": "password999"}).status_code == 200
        assert c.get("/auth/me", headers=b).status_code == 401
        assert c.get("/auth/me", headers=a).headers["X-Frame-Options"] == "DENY"
    engine.dispose()
    _rate_windows.clear()


def test_owner_of_a_knowledge_base_can_delete_the_account(monkeypatch):
    monkeypatch.setattr(knowledge, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    with TestClient(app) as c:
        r = c.post("/auth/register", json={"name": "Test", "email": "kbdel@x.io", "password": "password123"}).json()
        h = {"Authorization": "Bearer " + r["access_token"]}
        kb = c.post("/api/kb", headers=h, json={"name": "Mine"}).json()["id"]
        c.post(f"/api/kb/{kb}/documents", headers=h, files={"file": ("n.txt", b"heron")})
        assert c.post("/api/account/delete", headers=h, json={"password": "password123"}).status_code == 200
        assert c.get("/auth/me", headers=h).status_code == 401
