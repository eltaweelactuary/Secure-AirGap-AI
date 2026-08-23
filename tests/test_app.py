"""Tests for Secure-AirGap-AI. There is no AI provider and no API key in this
service: gesture recognition happens on-device in the browser, and the
backend only serves a local rule-based Egyptian-Arabic reply dictionary.
"""

import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("APP_ACCESS_KEY", "")

import app  # noqa: E402


@pytest.fixture
def client():
    with TestClient(app.fastapi_app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def access_key(monkeypatch):
    monkeypatch.setattr(app, "APP_ACCESS_KEY", "demo-key")
    yield "demo-key"


class TestOperationalEndpoints:
    def test_health_reports_on_device_engine(self, client):
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ready"
        assert body["engine"] == "on-device-tensor-dictionary"

    def test_public_configuration_never_contains_secret(self, client, access_key):
        response = client.get("/api/v1/public-config")
        assert response.status_code == 200
        assert response.json()["access_key_required"] is True
        assert "demo-key" not in response.text

    def test_metrics_expose_operational_metrics(self, client):
        body = client.get("/metrics").text
        assert "airgap_requests_total" in body
        assert "airgap_chat_messages_total" in body

    def test_index_is_served(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert "SECURE-AIRGAP-AI" in response.text


class TestRestAuthentication:
    def test_chat_rejects_missing_key_when_enabled(self, client, access_key):
        response = client.post("/chat", json={"text": "مساعدة"})
        assert response.status_code == 401

    def test_chat_accepts_valid_key(self, client, access_key):
        response = client.post("/chat", headers={"X-App-Key": access_key}, json={"text": "مساعدة"})
        assert response.status_code == 200
        body = response.json()
        assert body["matched"] is True
        assert "مساعدة" not in body["reply"]  # reply text, not an echo

    def test_chat_rejects_blank_or_oversized_text(self, client):
        blank = client.post("/chat", json={"text": " "})
        huge = client.post("/chat", json={"text": "x" * (app.MAX_CHAT_CHARACTERS + 1)})
        assert blank.status_code == 422
        assert huge.status_code == 422


class TestLocalReplyDictionary:
    def test_known_word_returns_matched_reply(self):
        reply, matched = app.generate_local_reply("سلام")
        assert matched is True
        assert reply == app.REPLY_DICTIONARY["سلام"]

    def test_unknown_word_returns_default_reply(self):
        reply, matched = app.generate_local_reply("جملة عشوائية بدون كلمات مفتاحية")
        assert matched is False
        assert reply == app.DEFAULT_REPLY

    def test_reply_lookup_is_substring_tolerant(self):
        reply, matched = app.generate_local_reply("شكرا جدا على المساعدة")
        assert matched is True
        assert reply in app.REPLY_DICTIONARY.values()


class TestRateLimiting:
    def test_client_is_rate_limited_after_threshold(self, monkeypatch):
        monkeypatch.setattr(app, "CLIENT_RATE_LIMIT_PER_MIN", 2)
        client_id = "test-client-rate-limit"
        assert app.is_rate_limited(client_id) is False
        assert app.is_rate_limited(client_id) is False
        assert app.is_rate_limited(client_id) is True


class TestAccessKeyAuthorization:
    def test_no_key_required_when_unset(self, monkeypatch):
        monkeypatch.setattr(app, "APP_ACCESS_KEY", "")
        assert app.is_authorized(None) is True

    def test_wrong_key_is_rejected(self, monkeypatch):
        monkeypatch.setattr(app, "APP_ACCESS_KEY", "correct-key")
        assert app.is_authorized("wrong-key") is False

    def test_correct_key_is_accepted(self, monkeypatch):
        monkeypatch.setattr(app, "APP_ACCESS_KEY", "correct-key")
        assert app.is_authorized("correct-key") is True
