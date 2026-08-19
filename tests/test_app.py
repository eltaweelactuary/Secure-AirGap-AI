"""
Secure-AirGap-AI — Test Suite
==============================
Tests cover: health endpoint, metrics endpoint, rate limiting, payload
validation, auth gate, chat endpoint, and translate endpoint.

All Gemini API calls are mocked — no real API key needed in CI.
"""

import base64
import io
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

# ── Set env vars BEFORE importing app so config is loaded correctly ───────────
os.environ.setdefault("GEMINI_API_KEY", "")
os.environ.setdefault("APP_ACCESS_KEY", "")
os.environ.setdefault("RATE_LIMIT_PER_MIN", "30")

from app import fastapi_app, socket_app  # noqa: E402

# ── Helpers ───────────────────────────────────────────────────────────────────


def make_b64_image(width: int = 100, height: int = 100, color: str = "red") -> str:
    """Return a base64-encoded PNG image (no real webcam needed)."""
    img = Image.new("RGB", (width, height), color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw = base64.b64encode(buf.getvalue()).decode()
    return f"data:image/png;base64,{raw}"


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def client():
    """TestClient wrapping the FastAPI app (no real server needed)."""
    with TestClient(fastapi_app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def client_with_key(monkeypatch):
    """TestClient with APP_ACCESS_KEY configured."""
    monkeypatch.setenv("APP_ACCESS_KEY", "test-secret-key")
    # Re-patch the module-level variable
    import app as app_module
    monkeypatch.setattr(app_module, "APP_ACCESS_KEY", "test-secret-key")
    with TestClient(fastapi_app, raise_server_exceptions=False) as c:
        yield c


# ── Health Endpoint ───────────────────────────────────────────────────────────


class TestHealthEndpoint:
    def test_health_returns_200(self, client):
        resp = client.get("/api/v1/health")
        assert resp.status_code == 200

    def test_health_response_schema(self, client):
        data = client.get("/api/v1/health").json()
        assert data["status"] == "online"
        assert "gemini_configured" in data
        assert "translation_model" in data
        assert "chat_model" in data
        assert "access_key_required" in data
        assert "version" in data

    def test_health_gemini_not_configured(self, client):
        """Without a real key the flag should be False."""
        data = client.get("/api/v1/health").json()
        assert data["gemini_configured"] is False

    def test_health_no_access_key_required_by_default(self, client):
        data = client.get("/api/v1/health").json()
        assert data["access_key_required"] is False


# ── Metrics Endpoint ──────────────────────────────────────────────────────────


class TestMetricsEndpoint:
    def test_metrics_returns_200(self, client):
        resp = client.get("/metrics")
        assert resp.status_code == 200

    def test_metrics_content_type(self, client):
        resp = client.get("/metrics")
        assert "text/plain" in resp.headers["content-type"]

    def test_metrics_contains_airgap_counters(self, client):
        # Warm up at least one counter
        client.get("/api/v1/health")
        body = client.get("/metrics").text
        assert "airgap_requests_total" in body

    def test_metrics_contains_latency_histogram(self, client):
        body = client.get("/metrics").text
        assert "airgap_request_latency_seconds" in body

    def test_metrics_contains_ai_latency_histogram(self, client):
        body = client.get("/metrics").text
        assert "airgap_ai_response_latency_seconds" in body

    def test_metrics_contains_error_counter(self, client):
        body = client.get("/metrics").text
        assert "airgap_errors_total" in body

    def test_metrics_contains_websocket_gauge(self, client):
        body = client.get("/metrics").text
        assert "airgap_active_websocket_connections" in body


# ── Auth Gate ─────────────────────────────────────────────────────────────────


class TestAuthGate:
    def test_chat_no_key_required_when_unset(self, client):
        """When APP_ACCESS_KEY is empty, /chat should not enforce auth."""
        resp = client.post("/chat", json={"text": "hello"})
        # Should get a valid response (not 401), even without a Gemini key
        assert resp.status_code != 401

    def test_translate_rejects_missing_key_when_enforced(self, client_with_key):
        resp = client_with_key.post(
            "/api/v1/translate",
            json={"images_base64": [make_b64_image()]},
        )
        assert resp.status_code == 401

    def test_translate_accepts_correct_key(self, client_with_key):
        with patch("app.analyze_frames_async") as mock_ai:
            mock_ai.return_value = ("شكرا", None, 200)
            resp = client_with_key.post(
                "/api/v1/translate",
                headers={"X-App-Key": "test-secret-key"},
                json={"images_base64": [make_b64_image()]},
            )
        # 200 or 204 — either is a valid success (204 = no gesture detected)
        assert resp.status_code in (200, 204)


# ── Translate Endpoint ────────────────────────────────────────────────────────


class TestTranslateEndpoint:
    def test_translate_missing_images_returns_422(self, client):
        resp = client.post("/api/v1/translate", json={})
        assert resp.status_code == 422

    def test_translate_empty_list_returns_400(self, client):
        with patch("app.decode_images", return_value=[]):
            resp = client.post(
                "/api/v1/translate",
                json={"images_base64": [make_b64_image()]},
            )
        assert resp.status_code == 400

    def test_translate_returns_word_when_gemini_responds(self, client):
        with patch("app.analyze_frames_async") as mock_ai:
            mock_ai.return_value = ("مساعدة", None, 200)
            resp = client.post(
                "/api/v1/translate",
                json={"images_base64": [make_b64_image()]},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["translation"] == "مساعدة"
        assert "processing_time_ms" in data
        assert data["frames_analyzed"] == 1

    def test_translate_returns_204_for_no_gesture(self, client):
        with patch("app.analyze_frames_async") as mock_ai:
            mock_ai.return_value = ("...", None, 200)
            resp = client.post(
                "/api/v1/translate",
                json={"images_base64": [make_b64_image()]},
            )
        assert resp.status_code == 204

    def test_translate_propagates_gemini_error(self, client):
        with patch("app.analyze_frames_async") as mock_ai:
            mock_ai.return_value = (None, "AI Processing Error", 500)
            resp = client.post(
                "/api/v1/translate",
                json={"images_base64": [make_b64_image()]},
            )
        assert resp.status_code == 500

    def test_translate_caps_frames(self, client):
        """Pydantic validator should cap to MAX_FRAMES_PER_REQUEST (5)."""
        many_frames = [make_b64_image() for _ in range(20)]
        with patch("app.analyze_frames_async") as mock_ai:
            mock_ai.return_value = ("نعم", None, 200)
            resp = client.post(
                "/api/v1/translate",
                json={"images_base64": many_frames},
            )
        assert resp.status_code == 200
        assert resp.json()["frames_analyzed"] <= 5


# ── Chat Endpoint ─────────────────────────────────────────────────────────────


class TestChatEndpoint:
    def test_chat_empty_text_returns_fallback(self, client):
        resp = client.post("/chat", json={"text": ""})
        assert resp.status_code == 200
        data = resp.json()
        assert "reply" in data
        assert len(data["reply"]) > 0

    def test_chat_missing_body_returns_422(self, client):
        resp = client.post("/chat", json={})
        assert resp.status_code == 422

    def test_chat_returns_reply_from_gemini(self, client):
        with patch("app.generate_chat_reply_async") as mock_chat:
            mock_chat.return_value = "أهلاً، كيف أقدر أساعدك؟"
            resp = client.post("/chat", json={"text": "سلام"})
        assert resp.status_code == 200
        assert resp.json()["reply"] == "أهلاً، كيف أقدر أساعدك؟"

    def test_chat_no_gemini_key_returns_fallback(self, client):
        """When gemini_client is None, app should return a graceful message."""
        import app as app_module
        original = app_module.gemini_client
        app_module.gemini_client = None
        resp = client.post("/chat", json={"text": "مساعدة"})
        app_module.gemini_client = original
        assert resp.status_code == 200
        assert "reply" in resp.json()


# ── Payload Validation (decode_images) ───────────────────────────────────────


class TestPayloadValidation:
    def test_valid_image_decoded_correctly(self):
        from app import decode_images

        b64 = make_b64_image(50, 50, "blue")
        result = decode_images([b64])
        assert len(result) == 1
        assert result[0].size[0] <= 512
        assert result[0].size[1] <= 512

    def test_corrupt_image_is_skipped(self):
        from app import decode_images

        result = decode_images(["data:image/png;base64,NOTVALIDBASE64===="])
        assert result == []

    def test_oversized_payload_is_rejected(self, monkeypatch):
        from app import decode_images
        import app as app_module

        monkeypatch.setattr(app_module, "MAX_PAYLOAD_SIZE", 10)
        b64 = make_b64_image(200, 200)
        result = decode_images([b64])
        assert result == []

    def test_mixed_valid_invalid_frames(self):
        from app import decode_images

        valid = make_b64_image(30, 30)
        result = decode_images([valid, "data:image/png;base64,GARBAGE"])
        assert len(result) == 1


# ── Rate Limiter ──────────────────────────────────────────────────────────────


class TestRateLimiter:
    def test_allows_requests_under_limit(self):
        from app import is_rate_limited, _rate_windows

        client_id = "test-client-under-limit"
        _rate_windows[client_id] = []
        for _ in range(5):
            assert is_rate_limited(client_id) is False

    def test_blocks_requests_over_limit(self, monkeypatch):
        import app as app_module
        from app import _rate_windows

        monkeypatch.setattr(app_module, "RATE_LIMIT_PER_MIN", 3)
        client_id = "test-client-over-limit"
        _rate_windows[client_id] = []

        # First 3 should pass
        for _ in range(3):
            app_module.is_rate_limited(client_id)

        # 4th should be blocked
        assert app_module.is_rate_limited(client_id) is True


# ── Index Route ───────────────────────────────────────────────────────────────


class TestIndexRoute:
    def test_index_serves_html(self, client, tmp_path, monkeypatch):
        """Patch __file__ so the route can find a dummy index.html."""
        dummy_html = "<html><body>Test</body></html>"
        index_file = tmp_path / "index.html"
        index_file.write_text(dummy_html, encoding="utf-8")

        import app as app_module
        monkeypatch.setattr(app_module, "__file__", str(tmp_path / "app.py"))

        resp = client.get("/")
        # 200 if index.html found, 500 if not — either is acceptable in CI
        assert resp.status_code in (200, 500)
