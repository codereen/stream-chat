from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def client_with_settings(monkeypatch, *, limit=10):
    settings = Settings()
    settings.chat_api_key = "test-secret"
    settings.rate_limit_requests = limit
    settings.rate_limit_window_seconds = 60
    settings.llm_api_key = ""
    monkeypatch.setattr("app.main.get_settings", lambda: settings)
    return TestClient(app), settings


def test_chat_requires_api_key(monkeypatch):
    client, _ = client_with_settings(monkeypatch)
    response = client.post("/chat", json={"message": "hello"})
    assert response.status_code == 401


def test_chat_streams_local_mock(monkeypatch):
    client, _ = client_with_settings(monkeypatch)
    response = client.post("/chat", headers={"X-API-Key": "test-secret"}, json={"message": "hello"})
    assert response.status_code == 200
    assert "event: token" in response.text
    assert "event: done" in response.text


def test_rate_limit_is_scoped_to_key(monkeypatch):
    client, _ = client_with_settings(monkeypatch, limit=1)
    headers = {"X-API-Key": "test-secret"}
    assert client.post("/chat", headers=headers, json={"message": "one"}).status_code == 200
    limited = client.post("/chat", headers=headers, json={"message": "two"})
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers


def test_chat_validates_message(monkeypatch):
    client, _ = client_with_settings(monkeypatch)
    response = client.post("/chat", headers={"X-API-Key": "test-secret"}, json={"message": ""})
    assert response.status_code == 422

