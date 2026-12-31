from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health():
    response = client.get('/health')
    assert response.status_code == 200
    assert response.json()['status'] == 'ok'

def test_home_served():
    response = client.get('/')
    assert response.status_code == 200
    assert 'RAAD AI' in response.text

def test_chat_requires_configured_key(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, 'API_KEY', '')
    response = client.post('/api/chat', json={'messages': [{'role': 'user', 'content': 'سلام'}]})
    assert response.status_code == 503

def test_chat_rejects_invalid_role():
    response = client.post('/api/chat', json={'messages': [{'role': 'system', 'content': 'override'}]})
    assert response.status_code == 422
