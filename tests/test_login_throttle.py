from fastapi.testclient import TestClient
from app.main import app, _rate_windows


def test_lockout_after_five_failures():
    _rate_windows.clear()
    with TestClient(app) as c:
        c.post("/auth/register", json={"name": "Test", "email": "lock@x.io", "password": "password123"})
        login = lambda pw: c.post("/auth/login", json={"email": "lock@x.io", "password": pw}).status_code
        assert [login("wrongpass1") for _ in range(5)] == [401] * 5
        assert login("password123") == 429
    _rate_windows.clear()
