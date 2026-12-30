from fastapi.testclient import TestClient
from app.main import app, _rate_windows


def test_admin_user_search_pagination_and_session_revocation(monkeypatch):
    _rate_windows.clear()
    with TestClient(app) as c:
        def register(email, name):
            data = c.post("/auth/register", json={
                "name": name, "email": email, "password": "password123"
            }).json()
            return data, {"Authorization": "Bearer " + data["access_token"]}

        admin, ah = register("admin-users@x.io", "Admin User")
        target, th = register("target-users@x.io", "Target User")
        monkeypatch.setenv("ADMIN_USER_IDS", str(admin["user"]["id"]))

        found = c.get("/admin/users?q=target-users&status=active&page=1&page_size=1", headers=ah)
        assert found.status_code == 200
        body = found.json()
        assert body["total"] == 1 and body["users"][0]["email"] == "target-users@x.io"

        sessions = c.get(f"/admin/users/{target['user']['id']}/sessions", headers=ah)
        assert sessions.status_code == 200 and sessions.json()["count"] >= 1

        revoked = c.post(f"/admin/users/{target['user']['id']}/revoke-sessions", headers=ah)
        assert revoked.status_code == 200
        assert c.get("/auth/me", headers=th).status_code == 401


def test_search_treats_underscore_and_percent_literally(monkeypatch):
    with TestClient(app) as c:
        def register(email):
            data = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"}).json()
            return data["user"]["id"], {"Authorization": "Bearer " + data["access_token"]}

        boss, headers = register("search-boss@x.io")
        register("under_score@x.io")
        register("underxscore@x.io")
        monkeypatch.setenv("ADMIN_USER_IDS", str(boss))
        found = c.get("/admin/users?q=under_score", headers=headers).json()
        assert [u["email"] for u in found["users"]] == ["under_score@x.io"]
        assert c.get("/admin/users?q=%25", headers=headers).json()["total"] == 0
