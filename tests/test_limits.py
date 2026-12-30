from fastapi.testclient import TestClient
from app.main import app, _rate_windows


def test_news_needs_login_and_limit_is_per_client(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    _rate_windows.clear()
    with TestClient(app) as c:
        assert c.get("/news/latest").status_code == 401
        assert c.get("/news/test").status_code == 401
        bad = {"email": "no@x.io", "password": "password123"}
        hit = lambda xff: c.post("/auth/login", json=bad, headers={"X-Forwarded-For": xff}).status_code
        assert [hit(f"spoof{i}, 1.1.1.1") for i in range(13)][-1] == 429
        assert hit("2.2.2.2") == 401
    _rate_windows.clear()
