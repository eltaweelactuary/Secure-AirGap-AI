"""Tests for Secure-AirGap-AI. All Gemini calls are mocked; no API key is used."""

import base64
import io
import os
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

os.environ.setdefault("GEMINI_API_KEY", "")
os.environ.setdefault("APP_ACCESS_KEY", "")

import app  # noqa: E402


def make_b64_image(width: int = 80, height: int = 80, color: str = "red") -> str:
    image = Image.new("RGB", (width, height), color=color)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


@pytest.fixture
def client():
    with TestClient(app.fastapi_app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def access_key(monkeypatch):
    monkeypatch.setattr(app, "APP_ACCESS_KEY", "demo-key")
    yield "demo-key"


class TestOperationalEndpoints:
    def test_health_is_available_without_gemini_key(self, client):
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json()["status"] == "degraded"
        assert response.json()["ready_for_ai"] is False

    def test_public_configuration_never_contains_secret(self, client, access_key):
        response = client.get("/api/v1/public-config")
        assert response.status_code == 200
        assert response.json()["access_key_required"] is True
        assert "demo-key" not in response.text

    def test_metrics_expose_operational_and_quota_metrics(self, client):
        body = client.get("/metrics").text
        assert "airgap_requests_total" in body
        assert "airgap_gemini_requests_total" in body
        assert "airgap_gemini_throttled_total" in body

    def test_index_is_served(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert "SECURE-AIRGAP-AI" in response.text


class TestRestAuthentication:
    def test_chat_rejects_missing_key_when_enabled(self, client, access_key):
        response = client.post("/chat", json={"text": "مساعدة"})
        assert response.status_code == 401

    def test_chat_accepts_valid_key(self, client, access_key):
        with patch("app.generate_chat_reply_async", new=AsyncMock(return_value="أهلاً")):
            response = client.post(
                "/chat", headers={"X-App-Key": access_key}, json={"text": "مساعدة"}
            )
        assert response.status_code == 200
        assert response.json() == {"reply": "أهلاً"}

    def test_translate_rejects_missing_key_when_enabled(self, client, access_key):
        response = client.post("/api/v1/translate", json={"images_base64": [make_b64_image()]})
        assert response.status_code == 401

    def test_translate_returns_translation_for_valid_key(self, client, access_key):
        with patch("app.analyze_frames_async", new=AsyncMock(return_value=("شكراً", None, 200, 0))):
            response = client.post(
                "/api/v1/translate",
                headers={"X-App-Key": access_key},
                json={"images_base64": [make_b64_image()]},
            )
        assert response.status_code == 200
        assert response.json()["translation"] == "شكراً"
        assert response.json()["frames_analyzed"] == 1

    def test_chat_rejects_blank_or_oversized_text(self, client):
        blank = client.post("/chat", json={"text": " "})
        huge = client.post("/chat", json={"text": "x" * (app.MAX_CHAT_CHARACTERS + 1)})
        assert blank.status_code == 422
        assert huge.status_code == 422


class TestInputValidation:
    def test_decode_valid_frame(self):
        images = app.decode_images([make_b64_image()])
        assert len(images) == 1
        assert images[0].size[0] <= 512

    def test_decode_rejects_invalid_data_url(self):
        assert app.decode_images(["not-a-data-url"]) == []

    def test_decode_rejects_oversized_encoded_frame(self, monkeypatch):
        monkeypatch.setattr(app, "MAX_PAYLOAD_SIZE", 5)
        assert app.decode_images([make_b64_image()]) == []

    def test_translate_rejects_invalid_frame(self, client):
        response = client.post(
            "/api/v1/translate", json={"images_base64": ["data:image/png;base64,broken"]}
        )
        assert response.status_code == 400

    def test_translate_enforces_maximum_frame_count(self, client):
        response = client.post(
            "/api/v1/translate",
            json={"images_base64": [make_b64_image()] * (app.MAX_FRAMES_PER_REQUEST + 1)},
        )
        assert response.status_code == 422


class TestFreeTierGovernor:
    @pytest.mark.asyncio
    async def test_governor_enforces_minimum_interval(self, monkeypatch):
        governor = app.FreeTierGovernor()
        monkeypatch.setattr(app, "FREE_TIER_MODE", True)
        monkeypatch.setattr(app, "GEMINI_REQUESTS_PER_MIN", 20)
        monkeypatch.setattr(app, "GEMINI_MIN_INTERVAL_SECONDS", 30.0)
        assert await governor.reserve("translation") == 0
        assert await governor.reserve("translation") >= 1

    @pytest.mark.asyncio
    async def test_governor_can_be_disabled_for_non_demo_deployments(self, monkeypatch):
        governor = app.FreeTierGovernor()
        monkeypatch.setattr(app, "FREE_TIER_MODE", False)
        assert await governor.reserve("translation") == 0
        assert await governor.reserve("translation") == 0


class TestSocketAuthentication:
    @pytest.mark.asyncio
    async def test_socket_connect_rejects_invalid_initial_auth(self, monkeypatch, access_key):
        result = await app.connect("bad-sid", {"REMOTE_ADDR": "127.0.0.1"}, {})
        assert result is False

    @pytest.mark.asyncio
    async def test_socket_connect_accepts_valid_initial_auth(self, monkeypatch, access_key):
        sessions = {}

        async def save_session(sid, value):
            sessions[sid] = value

        monkeypatch.setattr(app.sio, "save_session", save_session)
        result = await app.connect(
            "good-sid", {"REMOTE_ADDR": "127.0.0.1"}, {"access_key": access_key}
        )
        assert result is None
        assert sessions["good-sid"]["client_id"] == "127.0.0.1"
        await app.disconnect("good-sid")

    @pytest.mark.asyncio
    async def test_socket_frame_uses_session_identity(self, monkeypatch):
        emitted = []

        async def get_session(_):
            return {"client_id": "test-client"}

        async def emit(event, payload, to):
            emitted.append((event, payload, to))

        monkeypatch.setattr(app.sio, "get_session", get_session)
        monkeypatch.setattr(app.sio, "emit", emit)
        monkeypatch.setattr(app, "is_rate_limited", lambda _: False)
        monkeypatch.setattr(
            app, "analyze_frames_async", AsyncMock(return_value=("سلام", None, 200, 0))
        )
        await app.frame("sid", {"image": make_b64_image()})
        assert emitted[0][0] == "translation_result"
        assert emitted[0][1]["translation"] == "سلام"


class TestGeminiFailures:
    @pytest.mark.asyncio
    async def test_missing_key_returns_safe_translation_error(self, monkeypatch):
        monkeypatch.setattr(app, "gemini_client", None)
        result, error, status, retry_after = await app.analyze_frames_async([])
        assert result is None
        assert status == 503
        assert retry_after == 0
        assert "not configured" in error

    @pytest.mark.asyncio
    async def test_chat_returns_quota_message(self, monkeypatch):
        monkeypatch.setattr(
            app,
            "_generate_content",
            AsyncMock(return_value=(None, "quota", 429, 12)),
        )
        reply = await app.generate_chat_reply_async("مساعدة")
        assert "12" in reply
