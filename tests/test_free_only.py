import pytest

from app import providers
from app.ai import get_headers


def test_free_only_routes_exclusively_to_local_ollama(monkeypatch):
    monkeypatch.setenv("RAAD_FREE_ONLY", "true")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:7b")
    monkeypatch.setattr(providers.m, "SessionLocal", None)
    routes = providers.routes("some-paid-cloud-model")
    assert routes == [("http://127.0.0.1:11434/v1/chat/completions",
                      {"Content-Type": "application/json"}, "qwen2.5:7b")]


def test_free_only_blocks_environment_paid_api_headers(monkeypatch):
    monkeypatch.setenv("RAAD_FREE_ONLY", "true")
    monkeypatch.setenv("OPENROUTER_API_KEY", "must-not-be-used")
    with pytest.raises(ValueError, match="Free-only mode"):
        get_headers()


def test_paid_mode_requires_explicit_opt_out(monkeypatch):
    monkeypatch.setenv("RAAD_FREE_ONLY", "false")
    assert providers.free_only() is False
