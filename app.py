"""Secure-AirGap-AI: on-device Egyptian Sign Language assistance platform.

Gesture recognition runs entirely in the browser using an on-device hand-landmark
tensor dictionary (see index.html / demo/index.html); no image, video frame, or
biometric data is ever sent to this backend or to any third-party AI API. This
service is the DevOps platform around that engine: authentication, rate limiting,
structured logging, Prometheus metrics, and a small rule-based Egyptian-Arabic
reply engine for the recognized word. There is no external AI dependency and no
API key of any kind is required to run this application.
"""

import hmac
import json
import logging
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, field_validator


class JsonFormatter(logging.Formatter):
    """Emit newline-delimited JSON logs that are ready for a log collector."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
_handler = logging.StreamHandler()
_handler.setFormatter(JsonFormatter())
logging.basicConfig(level=LOG_LEVEL, handlers=[_handler])
logger = logging.getLogger("secure_airgap_ai")

APP_VERSION = "3.0.0"
BASE_DIR = Path(__file__).resolve().parent

# The vendored MediaPipe engine (see static/mediapipe/, index.html, and
# tests/test_app.py::TestVendoredRecognitionEngine) is what recognition
# depends on at runtime. Checked once at import time against a read-only
# container filesystem, so a single startup check is sufficient.
_EXPECTED_VENDORED_ASSETS = (
    "static/mediapipe/vision_bundle.mjs",
    "static/mediapipe/wasm/vision_wasm_internal.js",
    "static/mediapipe/wasm/vision_wasm_internal.wasm",
    "static/mediapipe/models/hand_landmarker.task",
)


def _bool_env(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _parse_build_date() -> str:
    """ISO-8601 build timestamp baked in at Docker build time (see the
    Dockerfile's BUILD_DATE ARG/ENV and the `build` job in main.yml).

    Empty for local `python app.py` runs, where there is no real build
    event -- that's reported honestly as "unknown" rather than substituting
    the process start time, which would silently look like a fresh build to
    anyone alerting on this value.
    """
    return os.getenv("BUILD_DATE", "").strip()


def _build_timestamp_seconds(build_date: str) -> float:
    if not build_date:
        return 0.0
    try:
        return datetime.fromisoformat(build_date.replace("Z", "+00:00")).timestamp()
    except ValueError:
        logger.warning("BUILD_DATE=%r is not a valid ISO-8601 timestamp; ignoring", build_date)
        return 0.0


def _count_missing_vendored_assets() -> int:
    return sum(1 for rel in _EXPECTED_VENDORED_ASSETS if not (BASE_DIR / rel).is_file())


def _read_secret(name: str) -> str:
    """Read an optional local secret from NAME_FILE (Docker secret) or NAME.

    Only APP_ACCESS_KEY uses this. No AI provider key exists in this
    application: gesture recognition is fully on-device.
    """
    file_path = os.getenv(f"{name}_FILE", "").strip()
    if file_path:
        try:
            return Path(file_path).read_text(encoding="utf-8").strip()
        except OSError as error:
            logger.error("Unable to read secret file for %s: %s", name, error)
            return ""
    return os.getenv(name, "").strip()


APP_ACCESS_KEY = _read_secret("APP_ACCESS_KEY")
CLIENT_RATE_LIMIT_PER_MIN = int(os.getenv("CLIENT_RATE_LIMIT_PER_MIN", "30"))
MAX_CHAT_CHARACTERS = int(os.getenv("MAX_CHAT_CHARACTERS", "280"))
PORT = int(os.getenv("PORT", "8080"))
HOST = os.getenv("HOST", "127.0.0.1")
DEFAULT_ALLOWED_ORIGINS = "http://localhost:8080,http://127.0.0.1:8080"
ALLOWED_ORIGINS = [
    item.strip()
    for item in os.getenv("ALLOWED_ORIGINS", DEFAULT_ALLOWED_ORIGINS).split(",")
    if item.strip()
]

# Prometheus metrics: real operational signals for the DevOps observability demo.
REQUEST_COUNT = Counter(
    "airgap_requests_total", "Total HTTP requests", ["method", "endpoint", "status_code"]
)
REQUEST_LATENCY = Histogram(
    "airgap_request_latency_seconds",
    "HTTP request latency in seconds",
    ["endpoint"],
    buckets=[0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5],
)
ERROR_COUNT = Counter("airgap_errors_total", "Application errors", ["type"])
CHAT_MESSAGES_COUNT = Counter(
    "airgap_chat_messages_total", "Chat messages processed by the local reply engine", ["matched"]
)

# Freshness signals. This process cannot know whether a newer image exists
# anywhere else -- it has no network egress by design (see README, "Honest
# architecture") -- so it only ever reports what it actually knows about
# itself: when it was built, and whether its own vendored assets are intact.
# Deciding what "too old" means, and comparing against what's available on
# the low side, is the ingest gate's job at the next transport cycle (see
# ingest_gate/README.md), not something faked here.
BUILD_DATE = _parse_build_date()
BUILD_TIMESTAMP = Gauge(
    "airgap_build_timestamp_seconds",
    "Unix timestamp this running image was built (from BUILD_DATE); "
    "0 if unknown (e.g. a local `python app.py` run outside Docker).",
)
BUILD_TIMESTAMP.set(_build_timestamp_seconds(BUILD_DATE))
VENDORED_ASSETS_MISSING = Gauge(
    "airgap_vendored_engine_assets_missing",
    "Count of expected vendored MediaPipe engine assets not found at "
    "startup. 0 is healthy; nonzero means gesture recognition will fail "
    "even though this backend is up and healthy.",
)
VENDORED_ASSETS_MISSING.set(_count_missing_vendored_assets())

# A small, fully local, deterministic Egyptian-Arabic reply dictionary.
# No AI model or external API is involved; this is intentionally simple and
# auditable, matching the recognized-word tensor labels produced client-side.
REPLY_DICTIONARY: dict[str, str] = {
    "سلام": "وعليكم السلام، أهلًا بك! تحت أمرك في أي استفسار.",
    "مساعدة": "أهلًا بك، كيف يمكن لفريق الخدمة مساعدتك اليوم؟",
    "شكرا": "العفو، يسعدنا خدمتك دائمًا. نهارك سعيد.",
    "تمام": "رائع! يسعدنا أن كل شيء تمام.",
    "لا": "تمام، هل تحب نجرب طريقة تانية؟",
    "اتصل بيا": "بالطبع، فريق الدعم سيتواصل معك الآن.",
}
DEFAULT_REPLY = "لم أفهم طلبك بوضوح، برجاء إعادة المحاولة أو اختيار إشارة من القاموس."


def generate_local_reply(user_text: str) -> tuple[str, bool]:
    """Look up a deterministic local reply. No network call is made."""
    normalized = user_text.strip()
    for word, reply in REPLY_DICTIONARY.items():
        if word in normalized:
            return reply, True
    return DEFAULT_REPLY, False


_rate_windows: dict[str, deque[float]] = defaultdict(deque)


def client_ip_from_request(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def is_rate_limited(client_id: str) -> bool:
    now = time.monotonic()
    window = _rate_windows[client_id]
    while window and now - window[0] >= 60:
        window.popleft()
    if len(window) >= CLIENT_RATE_LIMIT_PER_MIN:
        ERROR_COUNT.labels(type="client_rate_limit").inc()
        return True
    window.append(now)
    return False


def is_authorized(supplied_key: object) -> bool:
    if not APP_ACCESS_KEY:
        return True
    return isinstance(supplied_key, str) and hmac.compare_digest(supplied_key, APP_ACCESS_KEY)


class ChatRequest(BaseModel):
    text: str

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("text must not be empty")
        if len(value) > MAX_CHAT_CHARACTERS:
            raise ValueError(f"text must not exceed {MAX_CHAT_CHARACTERS} characters")
        return value


class ChatResponse(BaseModel):
    reply: str
    matched: bool


class HealthResponse(BaseModel):
    status: str
    engine: str
    access_key_required: bool
    version: str
    build_date: str
    vendored_assets_ok: bool


async def verify_access_key(request: Request) -> None:
    if not is_authorized(request.headers.get("X-App-Key")):
        ERROR_COUNT.labels(type="auth_failure").inc()
        raise HTTPException(status_code=401, detail="Unauthorized")


async def enforce_client_rate_limit(request: Request) -> None:
    if is_rate_limited(client_ip_from_request(request)):
        raise HTTPException(status_code=429, detail="Too many requests. Retry in one minute.")


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info(
        "Service starting: version=%s engine=on-device-tensor-dictionary access_key_required=%s",
        APP_VERSION,
        bool(APP_ACCESS_KEY),
    )
    yield
    logger.info("Service stopped")


fastapi_app = FastAPI(
    title="Secure-AirGap-AI",
    description=(
        "On-device Egyptian Sign Language gesture recognition with a local, "
        "rule-based Egyptian-Arabic reply engine. No external AI API is used."
    ),
    version=APP_VERSION,
    lifespan=lifespan,
)
fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-App-Key"],
)
# Vendored MediaPipe runtime (JS bundle, WASM, hand-landmarker model). Served
# from this app so index.html never fetches anything from a CDN at runtime.
fastapi_app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@fastapi_app.middleware("http")
async def instrument_requests(request: Request, call_next):
    started = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        ERROR_COUNT.labels(type="unhandled_http_exception").inc()
        raise
    endpoint = request.url.path
    REQUEST_LATENCY.labels(endpoint=endpoint).observe(time.monotonic() - started)
    REQUEST_COUNT.labels(
        method=request.method, endpoint=endpoint, status_code=str(response.status_code)
    ).inc()
    return response


@fastapi_app.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    return Response(content=generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)


@fastapi_app.get("/api/v1/public-config", tags=["ops"])
async def public_config() -> dict:
    """Non-sensitive client settings; no secret values are ever returned."""
    return {
        "access_key_required": bool(APP_ACCESS_KEY),
        "engine": "on-device-tensor-dictionary",
    }


@fastapi_app.get("/api/v1/health", response_model=HealthResponse, tags=["ops"])
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="ready",
        engine="on-device-tensor-dictionary",
        access_key_required=bool(APP_ACCESS_KEY),
        version=APP_VERSION,
        build_date=BUILD_DATE or "unknown",
        vendored_assets_ok=_count_missing_vendored_assets() == 0,
    )


@fastapi_app.post(
    "/chat",
    response_model=ChatResponse,
    dependencies=[Depends(verify_access_key), Depends(enforce_client_rate_limit)],
    tags=["assistant"],
)
async def chat(request_data: ChatRequest) -> ChatResponse:
    reply, matched = generate_local_reply(request_data.text)
    CHAT_MESSAGES_COUNT.labels(matched=str(matched).lower()).inc()
    return ChatResponse(reply=reply, matched=matched)


@fastapi_app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index() -> HTMLResponse:
    return HTMLResponse((BASE_DIR / "index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    # Pass the app object directly (not an import string) so this module is
    # not re-imported as "app" by uvicorn, which would otherwise register
    # every Prometheus metric twice and crash on startup.
    uvicorn.run(
        fastapi_app,
        host=HOST,
        port=PORT,
        log_level=LOG_LEVEL.lower(),
        access_log=False,
    )
