import time

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import security_core as core
from app.main import app, _rate_windows

PH = core.PLACEHOLDER


def register(c, email, **headers):
    return c.post("/auth/register", headers=headers,
                  json={"name": "Test", "email": email, "password": "password123"})


def test_cookie_mode_csrf_and_single_logout():
    _rate_windows.clear()
    mode = {"X-Auth-Mode": "cookie"}
    with TestClient(app, base_url="https://testserver") as c:
        r = register(c, "cookie@x.io", **mode)
        assert r.json()["access_token"] == PH and r.json()["refresh_token"] == PH
        assert "HttpOnly" in r.headers["set-cookie"] and "samesite=strict" in r.headers["set-cookie"].lower()
        assert c.get("/auth/me").status_code == 200
        assert c.post("/memory", json={"content": "x"}).status_code == 403  # no CSRF header
        ok = {"X-CSRF-Token": c.cookies["raad_csrf"]}
        assert c.post("/memory", headers=ok, json={"content": "x"}).status_code == 200
        assert c.post("/auth/refresh", json={"refresh_token": PH}).status_code == 401  # no mode header
        assert c.post("/auth/refresh", headers=mode, json={"refresh_token": PH}).status_code == 200
        access = c.cookies["raad_access"]
        assert c.post("/auth/logout", headers=mode, json={"refresh_token": PH}).status_code == 200
        c.cookies.clear()
        assert c.get("/auth/me", headers={"Authorization": "Bearer " + access}).status_code == 401
    _rate_windows.clear()


def test_mfa_login_replay_recovery_and_session_ownership(monkeypatch):
    _rate_windows.clear()
    monkeypatch.setenv("PROVIDER_ENCRYPTION_KEY", Fernet.generate_key().decode())
    with TestClient(app) as c:
        head = {"Authorization": "Bearer " + register(c, "mfa@x.io").json()["access_token"]}
        other = {"Authorization": "Bearer " + register(c, "other@x.io").json()["access_token"]}
        secret = c.post("/auth/mfa/setup", headers=head, json={"password": "password123"}).json()["secret"]
        code = core.totp(secret, int(time.time() // 30))
        codes = c.post("/auth/mfa/enable", headers=head, json={"code": code}).json()["recovery_codes"]

        def login(**extra):
            return c.post("/auth/login", json={"email": "mfa@x.io", "password": "password123", **extra})
        assert login().json()["detail"] == "MFA code required"
        assert login(code=code).status_code == 401  # replay
        assert login(code="wrong-recovery").status_code == 401
        assert login(code=codes[0]).status_code == 200
        assert login(code=codes[0]).status_code == 401  # single use
        sid = c.get("/auth/sessions", headers=head).json()["sessions"][0]["id"]
        assert c.delete(f"/auth/sessions/{sid}", headers=other).status_code == 404
    _rate_windows.clear()
