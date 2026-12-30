from fastapi.testclient import TestClient
from app.main import app, _rate_windows


def test_roles_dashboard_and_admin_deletion(monkeypatch):
    _rate_windows.clear()
    with TestClient(app) as c:
        def make(email):
            r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"}).json()
            return r["user"]["id"], {"Authorization": "Bearer " + r["access_token"]}
        (boss, a), (mod, b), (victim, v) = make("pa1@x.io"), make("pa2@x.io"), make("pa3@x.io")
        monkeypatch.setenv("ADMIN_USER_IDS", str(boss))
        for url in ("/admin/overview", "/admin/security", f"/admin/users/{victim}/activity"):
            assert c.get(url, headers=v).status_code == 403
            assert c.get(url, headers=a).status_code == 200
        assert c.put(f"/admin/users/{mod}/role", headers=a, json={"role": "moderator"}).status_code == 200
        assert c.get("/admin/security", headers=b).status_code == 200
        assert c.delete(f"/admin/users/{victim}", headers=b).status_code == 403
        assert c.delete(f"/admin/users/{boss}", headers=a).status_code == 400
        assert c.delete(f"/admin/users/{victim}", headers=a).status_code == 200
        assert c.get("/auth/me", headers=v).status_code == 401
    _rate_windows.clear()
