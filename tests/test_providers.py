from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import main as m, providers
from app.main import app, _rate_windows


def test_key_is_encrypted_hidden_and_fallback_works(monkeypatch):
    _rate_windows.clear()
    monkeypatch.setenv("RAAD_FREE_ONLY", "false")
    monkeypatch.setenv("PROVIDER_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(providers, "check_url", lambda url: None)
    with TestClient(app) as c:
        r = c.post("/auth/register", json={"name": "Test", "email": "prov@x.io", "password": "password123"}).json()
        h = {"Authorization": "Bearer " + r["access_token"]}
        assert c.get("/admin/providers", headers=h).status_code == 403
        monkeypatch.setenv("ADMIN_USER_IDS", str(r["user"]["id"]))
        body = {"name": "P1", "base_url": "https://api.example.com/v1", "api_key": "sk-secret-value"}
        pid = c.post("/admin/providers", headers=h, json=body).json()["id"]
        assert "sk-secret-value" not in c.get("/admin/providers", headers=h).text
        with m.SessionLocal() as db:
            assert "sk-secret" not in db.get(providers.Provider, pid).key_encrypted
        moved = {"name": "P1", "base_url": "https://evil.example.com/v1"}
        assert c.put(f"/admin/providers/{pid}", headers=h, json=moved).status_code == 400
        for model, fallback in (("t-backup", None), ("t-main", "t-backup")):
            assert c.post("/admin/models", headers=h, json={"provider_id": pid, "model_id": model,
                                                            "fallback": fallback}).status_code == 200
        assert [x[2] for x in providers.routes("t-main")] == ["t-main", "t-backup"]
        assert c.delete(f"/admin/providers/{pid}", headers=h).status_code == 200
        assert providers.routes("t-main") == [None]


def test_free_cloud_route_is_pinned_to_free_models(monkeypatch):
    monkeypatch.setenv("RAAD_FREE_ONLY", "true")
    monkeypatch.setenv("RAAD_FREE_CLOUD", "true")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("RAAD_FREE_CLOUD_MODEL", raising=False)
    route = providers.routes("ignored-user-model")
    assert route == [(
        "https://openrouter.ai/api/v1/chat/completions",
        {
            "Authorization": "Bearer test-key",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://raad-ai-gkin.onrender.com",
            "X-Title": "RAAD AI (Free)"
        },
        "openrouter/free"
    )]


def test_free_cloud_route_rejects_paid_models(monkeypatch):
    monkeypatch.setenv("RAAD_FREE_ONLY", "true")
    monkeypatch.setenv("RAAD_FREE_CLOUD", "true")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("RAAD_FREE_CLOUD_MODEL", "openai/gpt-4o")
    import pytest
    with pytest.raises(RuntimeError, match="ending in :free"):
        providers.routes("ignored-user-model")
