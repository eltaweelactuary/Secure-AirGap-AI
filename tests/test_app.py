"""Tests for Secure-AirGap-AI. There is no AI provider and no API key in this
service: gesture recognition happens on-device in the browser, and the
backend only serves a local rule-based Egyptian-Arabic reply dictionary.
"""

import os
import re
from collections import deque

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("APP_ACCESS_KEY", "")

import app  # noqa: E402

# --- egress invariant detection -------------------------------------------
# Shared by the live guard (against the served page) and by the self-tests
# that prove the guard catches known-bad input. Same code path both ways:
# a guard that is never shown to fail is not evidence of anything.

FETCHING_CONSTRUCTS = (
    (r'from\s+"([^"]+)"', "ES module import"),
    (r'fetch\(\s*"([^"]+)"', "fetch() call"),
    (r'src\s*=\s*"([^"]+)"', "src attribute"),
    (r'href\s*=\s*"([^"]+)"', "href attribute"),
    (r'modelAssetPath\s*:\s*"([^"]+)"', "MediaPipe model path"),
    (r'forVisionTasks\(\s*"([^"]+)"', "MediaPipe WASM fileset path"),
)


def _strip_html_comments(html: str) -> str:
    """HTML comments never cause a fetch, so a doc link in one is harmless."""
    return re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)


def external_origins(html: str) -> list[str]:
    """Every absolute http(s) URL outside an HTML comment."""
    return re.findall(r"https?://[^\s\"'`<>)]+", _strip_html_comments(html))


def offsite_fetch_urls(html: str) -> list[tuple[str, str]]:
    """(label, url) for any fetching construct that is not same-origin.

    Catches protocol-relative URLs (//evil.com/x) too, which carry no scheme
    and would otherwise slip past external_origins().
    """
    body = _strip_html_comments(html)
    bad = []
    for pattern, label in FETCHING_CONSTRUCTS:
        for url in re.findall(pattern, body):
            if url.startswith("//") or not (url.startswith("/") or url.startswith("#")):
                bad.append((label, url))
    return bad


def count_fetch_constructs(html: str) -> int:
    body = _strip_html_comments(html)
    return sum(len(re.findall(p, body)) for p, _ in FETCHING_CONSTRUCTS)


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
        assert isinstance(body["build_date"], str)
        assert body["vendored_assets_ok"] is True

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


class TestVendoredRecognitionEngine:
    """Guard tests: the recognition engine must never regain a CDN dependency.

    These assets used to be fetched from cdn.jsdelivr.net / storage.googleapis.com
    at page-load time; they are now vendored and served by this app so the
    engine loads with zero runtime network egress beyond the browser-to-backend
    request itself. A regression back to a CDN reference should fail CI, the
    same way tests/test_static_demo.py guards the static demo page.
    """

    VENDORED_ASSETS = (
        "/static/mediapipe/vision_bundle.mjs",
        "/static/mediapipe/wasm/vision_wasm_internal.js",
        "/static/mediapipe/wasm/vision_wasm_internal.wasm",
        "/static/mediapipe/models/hand_landmarker.task",
    )

    def test_vendored_engine_assets_are_served(self, client):
        for path in self.VENDORED_ASSETS:
            response = client.get(path)
            assert (
                response.status_code == 200
            ), f"{path} did not serve (status {response.status_code})"
            assert len(response.content) > 0, f"{path} served an empty body"

    def test_index_has_no_external_origin_anywhere(self, client):
        """Positive invariant, not a denylist of known-bad hosts.

        This replaced a three-string denylist (cdn.jsdelivr.net,
        storage.googleapis.com, window.vision). That guard passed cleanly
        while the vendored import was swapped to unpkg.com, because unpkg
        simply was not on the list -- the project's central zero-egress claim
        was effectively unenforced. Asserting the absence of ANY absolute URL
        cannot be defeated by picking a different host.
        """
        offenders = external_origins(client.get("/").text)
        assert not offenders, (
            "index.html must not contain any absolute URL -- the recognition "
            "engine is vendored and the page must be fully same-origin. "
            f"Found: {sorted(set(offenders))}"
        )

    def test_every_fetching_construct_in_index_is_same_origin(self, client):
        html = client.get("/").text
        offsite = offsite_fetch_urls(html)
        assert not offsite, f"non-same-origin fetch constructs in index.html: {offsite}"
        assert count_fetch_constructs(html), (
            "found no fetching constructs at all -- the FETCHING_CONSTRUCTS "
            "patterns have gone stale and this guard is no longer checking anything"
        )


class TestEgressGuardActuallyCatchesRegressions:
    """The guard must be shown to fail, not just to pass.

    Each sample below is a real regression this project has already seen or
    could plausibly see. If any of these stops being detected, the guard has
    silently become decorative -- which is exactly what happened to the
    denylist it replaced.
    """

    def test_catches_the_unpkg_regression_that_defeated_the_old_denylist(self):
        html = (
            '<script type="module">import { X } from '
            '"https://unpkg.com/@mediapipe/tasks-vision@0.10.0/vision_bundle.mjs";</script>'
        )
        assert external_origins(html)
        assert offsite_fetch_urls(html)

    def test_catches_jsdelivr(self):
        html = '<script src="https://cdn.jsdelivr.net/npm/thing.js"></script>'
        assert external_origins(html)
        assert offsite_fetch_urls(html)

    def test_catches_a_host_nobody_thought_to_denylist(self):
        html = '<script type="module">import { X } from "https://esm.sh/some-package";</script>'
        assert external_origins(html), "an arbitrary new CDN host must still be caught"

    def test_catches_protocol_relative_url_with_no_scheme(self):
        html = '<script src="//evil.example.com/payload.js"></script>'
        assert not external_origins(html), "no scheme, so the URL scan cannot see it"
        assert offsite_fetch_urls(html), "the same-origin check must catch it instead"

    def test_catches_a_remote_model_asset_path(self):
        html = 'modelAssetPath: "https://storage.googleapis.com/mediapipe-models/x.task",'
        assert external_origins(html)

    def test_does_not_fire_on_a_url_inside_an_html_comment(self):
        html = (
            "<!-- see https://example.com/docs for background -->"
            '<script src="/static/x.js"></script>'
        )
        assert not external_origins(html)
        assert not offsite_fetch_urls(html)

    def test_does_not_fire_on_the_current_same_origin_page(self):
        html = (
            '<script type="module">import { X } from "/static/mediapipe/vision_bundle.mjs";'
            'fetch("/chat");</script><a href="#samples">x</a>'
        )
        assert not external_origins(html)
        assert not offsite_fetch_urls(html)
        assert count_fetch_constructs(html) >= 3


class TestFreshnessSignals:
    """This process has no network egress, so it can only ever report what it
    knows about itself (build time, its own vendored assets) -- never
    anything about what's available elsewhere. See app.py's comment above
    BUILD_TIMESTAMP for why that's a deliberate boundary, not a gap.
    """

    def test_build_timestamp_parses_valid_iso8601(self):
        assert app._build_timestamp_seconds("2026-01-01T00:00:00Z") == pytest.approx(1767225600.0)

    def test_build_timestamp_is_zero_when_unset(self):
        assert app._build_timestamp_seconds("") == 0.0

    def test_build_timestamp_is_zero_on_malformed_input(self):
        assert app._build_timestamp_seconds("not-a-date") == 0.0

    def test_no_vendored_assets_are_missing_in_this_repo(self):
        assert app._count_missing_vendored_assets() == 0

    def test_missing_vendored_asset_is_detected(self, monkeypatch):
        monkeypatch.setattr(
            app,
            "_EXPECTED_VENDORED_ASSETS",
            app._EXPECTED_VENDORED_ASSETS + ("static/mediapipe/does-not-exist.bin",),
        )
        assert app._count_missing_vendored_assets() == 1

    def test_health_reports_unknown_build_date_when_unset(self, client, monkeypatch):
        monkeypatch.setattr(app, "BUILD_DATE", "")
        body = client.get("/api/v1/health").json()
        assert body["build_date"] == "unknown"

    def test_metrics_expose_freshness_gauges(self, client):
        body = client.get("/metrics").text
        assert "airgap_build_timestamp_seconds" in body
        assert "airgap_vendored_engine_assets_missing" in body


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


@pytest.fixture
def clean_rate_limiter():
    """_rate_windows is process-global; isolate tests that flood it."""
    app._rate_windows.clear()
    yield
    app._rate_windows.clear()


class TestRateLimiting:
    def test_client_is_rate_limited_after_threshold(self, monkeypatch, clean_rate_limiter):
        monkeypatch.setattr(app, "CLIENT_RATE_LIMIT_PER_MIN", 2)
        client_id = "test-client-rate-limit"
        assert app.is_rate_limited(client_id) is False
        assert app.is_rate_limited(client_id) is False
        assert app.is_rate_limited(client_id) is True

    def test_window_expires_and_allows_traffic_again(self, monkeypatch, clean_rate_limiter):
        """The sliding window must actually slide, not latch closed forever."""
        monkeypatch.setattr(app, "CLIENT_RATE_LIMIT_PER_MIN", 2)
        client_id = "test-window-expiry"
        assert app.is_rate_limited(client_id) is False
        assert app.is_rate_limited(client_id) is False
        assert app.is_rate_limited(client_id) is True
        # Age every timestamp past the 60s window instead of sleeping.
        app._rate_windows[client_id] = deque(stamp - 61 for stamp in app._rate_windows[client_id])
        assert app.is_rate_limited(client_id) is False


class TestChatEndpointContracts:
    """Contract tests for the controls the README advertises, at the HTTP layer.

    TestRateLimiting above calls app.is_rate_limited() directly. That unit
    test passed cleanly while Depends(enforce_client_rate_limit) was removed
    from the /chat route: the function still worked perfectly, it was just no
    longer wired to anything. README.md advertises "Per-client sliding-window
    rate limiting on /chat", so the contract worth testing is the endpoint's
    observable behaviour, not the helper's.

    These tests drive real requests, so unwiring a dependency fails CI.
    """

    def test_chat_returns_429_once_the_client_limit_is_exceeded(
        self, client, monkeypatch, clean_rate_limiter
    ):
        monkeypatch.setattr(app, "CLIENT_RATE_LIMIT_PER_MIN", 3)
        codes = [client.post("/chat", json={"text": "سلام"}).status_code for _ in range(6)]
        assert codes[:3] == [200, 200, 200], f"first requests should succeed, got {codes}"
        assert 429 in codes, (
            "POST /chat is not rate limited at the endpoint -- the "
            f"enforce_client_rate_limit dependency is not wired to the route. Got {codes}"
        )

    def test_chat_requires_the_access_key_at_the_endpoint(
        self, client, access_key, clean_rate_limiter
    ):
        """Same reasoning for the auth gate: assert the wire, not the helper."""
        assert client.post("/chat", json={"text": "سلام"}).status_code == 401
        ok = client.post("/chat", headers={"X-App-Key": access_key}, json={"text": "سلام"})
        assert ok.status_code == 200

    def test_rate_limited_response_is_counted_as_an_error_metric(
        self, client, monkeypatch, clean_rate_limiter
    ):
        """A 429 that never reaches Prometheus is invisible to the dashboard."""
        monkeypatch.setattr(app, "CLIENT_RATE_LIMIT_PER_MIN", 1)
        for _ in range(4):
            client.post("/chat", json={"text": "سلام"})
        metrics = client.get("/metrics").text
        assert 'airgap_errors_total{type="client_rate_limit"}' in metrics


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
