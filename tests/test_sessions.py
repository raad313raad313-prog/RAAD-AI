from fastapi.testclient import TestClient
from app.main import app


def test_rotation_reuse_logout_and_admin(monkeypatch):
    with TestClient(app) as c:
        body = {"name": "Test", "email": "s@x.io", "password": "password123"}
        first = c.post("/auth/register", json=body).json()
        use = lambda t: c.post("/auth/refresh", json={"refresh_token": t})
        second = use(first["refresh_token"]).json()
        head = {"Authorization": "Bearer " + second["access_token"]}
        assert c.get("/auth/me", headers=head).status_code == 200
        assert use(first["refresh_token"]).status_code == 401   # reuse
        assert use(second["refresh_token"]).status_code == 401  # all revoked
        assert c.get("/auth/me", headers=head).status_code == 401
        third = c.post("/auth/login", json=body).json()
        head = {"Authorization": "Bearer " + third["access_token"]}
        assert c.get("/admin/audit", headers=head).status_code == 403
        monkeypatch.setenv("ADMIN_USER_IDS", str(third["user"]["id"]))
        events = [e["event"] for e in c.get("/admin/audit", headers=head).json()["events"]]
        assert "refresh_reuse" in events and "login" in events
        c.post("/auth/logout", json={"refresh_token": third["refresh_token"]})
        assert use(third["refresh_token"]).status_code == 401
        assert c.get("/auth/me", headers=head).status_code == 200
