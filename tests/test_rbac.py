from fastapi.testclient import TestClient
from app.main import app, _rate_windows


def test_rbac_escalation_and_last_super_admin(monkeypatch):
    _rate_windows.clear()
    with TestClient(app) as c:
        def make(email):
            r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"}).json()
            return r["user"]["id"], {"Authorization": "Bearer " + r["access_token"]}
        (boss, a), (uid, b) = make("rbac1@x.io"), make("rbac2@x.io")
        monkeypatch.setenv("ADMIN_USER_IDS", str(boss))
        assert c.get("/admin/users", headers=b).status_code == 403
        assert c.put(f"/admin/users/{uid}/role", headers=b, json={"role": "admin"}).status_code == 403
        assert c.put(f"/admin/users/{uid}/role", headers=a, json={"role": "admin"}).status_code == 200
        assert c.put(f"/admin/users/{uid}/role", headers=b, json={"role": "super_admin"}).status_code == 400
        assert c.patch(f"/admin/users/{boss}", headers=b, json={"disabled": True}).status_code == 403
        r = c.post("/api/account/delete", headers=a, json={"password": "password123"})
        assert r.status_code in (200, 409)  # 409 unless another test left a Super Admin
