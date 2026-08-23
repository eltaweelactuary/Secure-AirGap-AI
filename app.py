"""Secure-AirGap-AI: local-first Egyptian Sign Language assistance service.

The application, user session, observability stack, and logs run locally. Minimal
inference payloads are sent directly to Google Gemini through a controlled egress
path; frames are decoded in memory and are never stored by this application.
"""

import asyncio
import base64
import hmac
import io
import json
import logging
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import socketio
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from google import genai
from google.genai import types
from PIL import Image, UnidentifiedImageError
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, Field, field_validator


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

APP_VERSION = "2.1.0"
BASE_DIR = Path(__file__).resolve().parent


def _read_secret(name: str) -> str:
    """Read a secret from NAME_FILE when supplied, otherwise from NAME.

    Docker secrets are mounted as files. This preserves a convenient local
    environment-variable option without baking a credential into the image.
    """
    file_path = os.getenv(f"{name}_FILE", "").strip()
    if file_path:
        try:
            return Path(file_path).read_text(encoding="utf-8").strip()
        except OSError as error:
            logger.error("Unable to read secret file for %s: %s", name, error)
            return ""
    return os.getenv(name, "").strip()


def _bool_env(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


GEMINI_API_KEY = _read_secret("GEMINI_API_KEY")
APP_ACCESS_KEY = _read_secret("APP_ACCESS_KEY")
TRANSLATION_MODEL = os.getenv("TRANSLATION_MODEL", "gemini-2.0-flash")
CHAT_MODEL = os.getenv("CHAT_MODEL", "gemini-2.0-flash-lite")
FREE_TIER_MODE = _bool_env("FREE_TIER_MODE", True)
GEMINI_REQUESTS_PER_MIN = int(os.getenv("GEMINI_REQUESTS_PER_MIN", "12"))
GEMINI_MIN_INTERVAL_SECONDS = float(os.getenv("GEMINI_MIN_INTERVAL_SECONDS", "3.5"))
CLIENT_RATE_LIMIT_PER_MIN = int(os.getenv("CLIENT_RATE_LIMIT_PER_MIN", "20"))
MAX_PAYLOAD_SIZE = int(os.getenv("MAX_PAYLOAD_SIZE_BYTES", "100000"))
MAX_FRAMES_PER_REQUEST = int(os.getenv("MAX_FRAMES_PER_REQUEST", "3"))
MAX_IMAGE_PIXELS = int(os.getenv("MAX_IMAGE_PIXELS", "262144"))
MAX_CHAT_CHARACTERS = int(os.getenv("MAX_CHAT_CHARACTERS", "280"))
PORT = int(os.getenv("PORT", "8080"))
HOST = os.getenv("HOST", "127.0.0.1")
DEFAULT_ALLOWED_ORIGINS = "http://localhost:8080,http://127.0.0.1:8080"
ALLOWED_ORIGINS = [
    item.strip()
    for item in os.getenv("ALLOWED_ORIGINS", DEFAULT_ALLOWED_ORIGINS).split(",")
    if item.strip()
]

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
if not GEMINI_API_KEY:
    logger.warning("GEMINI_API_KEY is not configured; AI endpoints will return a safe fallback.")

gemini_client: Optional[genai.Client] = (
    genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None
)

# Prometheus metrics: operational signals, not an unsupported claim of full DORA.
REQUEST_COUNT = Counter(
    "airgap_requests_total", "Total HTTP requests", ["method", "endpoint", "status_code"]
)
REQUEST_LATENCY = Histogram(
    "airgap_request_latency_seconds",
    "HTTP request latency in seconds",
    ["endpoint"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10],
)
AI_LATENCY = Histogram(
    "airgap_ai_response_latency_seconds",
    "Gemini response latency in seconds",
    ["operation", "model"],
    buckets=[0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30],
)
ERROR_COUNT = Counter("airgap_errors_total", "Application errors", ["type"])
GEMINI_REQUESTS = Counter(
    "airgap_gemini_requests_total", "Gemini requests reserved", ["operation", "model"]
)
GEMINI_THROTTLED = Counter(
    "airgap_gemini_throttled_total",
    "Requests rejected by local free-tier guard",
    ["operation"],
)
ACTIVE_WEBSOCKET_CONNECTIONS = Gauge(
    "airgap_active_websocket_connections", "Active authenticated Socket.IO connections"
)
TRANSLATION_COUNT = Counter(
    "airgap_translations_total", "Translations by result type", ["result_type"]
)
CHAT_MESSAGES_COUNT = Counter("airgap_chat_messages_total", "Chat messages processed")

TRANSLATION_PROMPT = """You are an Egyptian Sign Language (ESL) interpreter.
Analyze the supplied image frame. If there is a clear sign, return ONLY its Arabic
meaning in one or two words, for example: شكرا، نعم، لا، مساعدة، سلام.
If no sign is clear, return exactly: ...
Never add explanation or punctuation."""

CHAT_SYSTEM_PROMPT = """You are a concise Egyptian Arabic customer-service assistant.
The user is communicating through a sign-language translation layer. Infer intent
from short Arabic phrases, respond in one or two useful lines, ask one simple
clarifying question when needed, and stay respectful and encouraging."""


class FreeTierGovernor:
    """A process-local shared guard for a free-tier Gemini demonstration.

    Limits are configurable because Google applies limits by account, model, and
    tier. Rejecting locally prevents a webcam loop from exhausting the quota.
    """

    def __init__(self) -> None:
        self._calls: deque[float] = deque()
        self._next_allowed_at = 0.0
        self._lock = asyncio.Lock()

    async def reserve(self, operation: str) -> int:
        if not FREE_TIER_MODE:
            return 0
        now = time.monotonic()
        async with self._lock:
            while self._calls and now - self._calls[0] >= 60:
                self._calls.popleft()
            interval_wait = max(0.0, self._next_allowed_at - now)
            minute_wait = (
                max(0.0, 60 - (now - self._calls[0]))
                if len(self._calls) >= GEMINI_REQUESTS_PER_MIN
                else 0.0
            )
            wait = max(interval_wait, minute_wait)
            if wait > 0:
                GEMINI_THROTTLED.labels(operation=operation).inc()
                return max(1, int(wait) + 1)
            self._calls.append(now)
            self._next_allowed_at = now + GEMINI_MIN_INTERVAL_SECONDS
            return 0


free_tier_governor = FreeTierGovernor()
_rate_windows: dict[str, deque[float]] = defaultdict(deque)
_connected_sids: set[str] = set()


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


def decode_images(images_base64: list[str]) -> list[Image.Image]:
    """Strictly decode bounded image data without persisting user frames."""
    images: list[Image.Image] = []
    for raw in images_base64:
        try:
            if not raw.startswith("data:image/") or ";base64," not in raw:
                raise ValueError("unsupported image data URL")
            if len(raw) > MAX_PAYLOAD_SIZE:
                raise ValueError("payload exceeds configured limit")
            encoded = raw.split(";base64,", 1)[1]
            binary = base64.b64decode(encoded, validate=True)
            image = Image.open(io.BytesIO(binary))
            image.verify()
            image = Image.open(io.BytesIO(binary))
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("image exceeds configured pixel limit")
            image = image.convert("RGB")
            image.thumbnail((512, 512))
            images.append(image)
        except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError) as error:
            logger.warning("Rejected image frame: %s", error)
            ERROR_COUNT.labels(type="invalid_frame").inc()
    return images


async def _generate_content(
    operation: str, model: str, contents: list[object], config: types.GenerateContentConfig
) -> tuple[Optional[str], Optional[str], int, int]:
    """Reserve a free-tier slot and call the synchronous SDK outside the event loop."""
    if not gemini_client:
        return None, "AI service is not configured.", 503, 0
    retry_after = await free_tier_governor.reserve(operation)
    if retry_after:
        return (
            None,
            "Free-tier capacity is protecting the demo. Please retry shortly.",
            429,
            retry_after,
        )

    start = time.monotonic()
    GEMINI_REQUESTS.labels(operation=operation, model=model).inc()
    try:
        response = await asyncio.to_thread(
            gemini_client.models.generate_content,
            model=model,
            contents=contents,
            config=config,
        )
        AI_LATENCY.labels(operation=operation, model=model).observe(time.monotonic() - start)
        return (response.text or "").strip(), None, 200, 0
    except Exception as error:  # SDK exception types can change between versions.
        AI_LATENCY.labels(operation=operation, model=model).observe(time.monotonic() - start)
        message = str(error).lower()
        is_quota_error = any(
            term in message for term in ("429", "quota", "resource_exhausted", "rate limit")
        )
        error_type = "gemini_quota" if is_quota_error else f"gemini_{operation}"
        ERROR_COUNT.labels(type=error_type).inc()
        logger.error("Gemini %s failed: %s", operation, error)
        if is_quota_error:
            return (
                None,
                "Gemini free-tier quota is temporarily unavailable. Please retry shortly.",
                429,
                30,
            )
        return None, "AI processing is temporarily unavailable.", 503, 0


async def analyze_frames_async(
    images: list[Image.Image],
) -> tuple[Optional[str], Optional[str], int, int]:
    text, error, status_code, retry_after = await _generate_content(
        "translation",
        TRANSLATION_MODEL,
        [TRANSLATION_PROMPT, *images],
        types.GenerateContentConfig(max_output_tokens=12, temperature=0),
    )
    if status_code != 200:
        TRANSLATION_COUNT.labels(result_type="error").inc()
        return None, error, status_code, retry_after
    result = text or "..."
    result_type = "word" if result != "..." else "no_gesture"
    TRANSLATION_COUNT.labels(result_type=result_type).inc()
    return result, None, 200, 0


async def generate_chat_reply_async(user_text: str) -> str:
    text, error, status_code, retry_after = await _generate_content(
        "chat",
        CHAT_MODEL,
        [CHAT_SYSTEM_PROMPT, f"User sign-language translation: {user_text}"],
        types.GenerateContentConfig(max_output_tokens=90, temperature=0.4),
    )
    if status_code == 429:
        return f"الـAI في وضع حماية للـFree Tier. جرّب تاني بعد {retry_after} ثانية."
    if status_code != 200:
        return "الخدمة الذكية غير متاحة مؤقتاً. من فضلك جرّب بعد لحظات."
    CHAT_MESSAGES_COUNT.inc()
    return text or "لم أفهم الإشارة بوضوح، ممكن تعيدها؟"


class TranslateRequest(BaseModel):
    images_base64: list[str] = Field(min_length=1, max_length=MAX_FRAMES_PER_REQUEST)


class TranslateResponse(BaseModel):
    translation: str
    processing_time_ms: int
    frames_analyzed: int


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


class HealthResponse(BaseModel):
    status: str
    ready_for_ai: bool
    access_key_required: bool
    free_tier_mode: bool
    translation_model: str
    chat_model: str
    version: str


async def verify_access_key(request: Request) -> None:
    if not is_authorized(request.headers.get("X-App-Key")):
        ERROR_COUNT.labels(type="auth_failure").inc()
        raise HTTPException(status_code=401, detail="Unauthorized")


async def enforce_client_rate_limit(request: Request) -> None:
    if is_rate_limited(client_ip_from_request(request)):
        raise HTTPException(status_code=429, detail="Too many requests. Retry in one minute.")


sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins=ALLOWED_ORIGINS,
    ping_timeout=30,
    ping_interval=20,
)


@sio.event
async def connect(sid: str, environ: dict, auth: Optional[dict] = None):
    supplied_key = (auth or {}).get("access_key")
    if not is_authorized(supplied_key):
        ERROR_COUNT.labels(type="ws_auth_failure").inc()
        logger.warning("Rejected unauthenticated Socket.IO connection")
        return False
    client_id = environ.get("REMOTE_ADDR", sid)
    await sio.save_session(sid, {"client_id": client_id})
    _connected_sids.add(sid)
    ACTIVE_WEBSOCKET_CONNECTIONS.inc()
    logger.info("Authenticated Socket.IO client connected")


@sio.event
async def frame(sid: str, data: object):
    session = await sio.get_session(sid)
    client_id = session.get("client_id", sid)
    if is_rate_limited(client_id):
        await sio.emit(
            "translation_error",
            {"error": "client_rate_limit", "retry_after_seconds": 60},
            to=sid,
        )
        return
    image_b64 = data.get("image", "") if isinstance(data, dict) else ""
    images = decode_images([image_b64]) if isinstance(image_b64, str) else []
    if not images:
        await sio.emit("translation_error", {"error": "invalid_frame"}, to=sid)
        return
    started = time.monotonic()
    result, error, status_code, retry_after = await analyze_frames_async(images)
    if status_code != 200:
        await sio.emit(
            "translation_error",
            {"error": error, "status_code": status_code, "retry_after_seconds": retry_after},
            to=sid,
        )
        return
    await sio.emit(
        "translation_result",
        {
            "translation": result,
            "processing_time_ms": int((time.monotonic() - started) * 1000),
            "frames_analyzed": len(images),
        },
        to=sid,
    )


@sio.event
async def disconnect(sid: str):
    if sid in _connected_sids:
        _connected_sids.remove(sid)
        ACTIVE_WEBSOCKET_CONNECTIONS.dec()
    logger.info("Socket.IO client disconnected")


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info(
        "Service starting: version=%s free_tier_mode=%s gemini_rpm_guard=%s",
        APP_VERSION,
        FREE_TIER_MODE,
        GEMINI_REQUESTS_PER_MIN,
    )
    yield
    logger.info("Service stopped")


fastapi_app = FastAPI(
    title="Secure-AirGap-AI",
    description="Local-first Egyptian Sign Language assistant with controlled Gemini egress.",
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
socket_app = socketio.ASGIApp(sio, other_asgi_app=fastapi_app, socketio_path="/socket.io")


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
        "free_tier_mode": FREE_TIER_MODE,
        "recommended_frame_interval_ms": int(GEMINI_MIN_INTERVAL_SECONDS * 1000),
        "translation_model": TRANSLATION_MODEL,
    }


@fastapi_app.get("/api/v1/health", response_model=HealthResponse, tags=["ops"])
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="ready" if gemini_client else "degraded",
        ready_for_ai=bool(gemini_client),
        access_key_required=bool(APP_ACCESS_KEY),
        free_tier_mode=FREE_TIER_MODE,
        translation_model=TRANSLATION_MODEL,
        chat_model=CHAT_MODEL,
        version=APP_VERSION,
    )


@fastapi_app.post(
    "/api/v1/translate",
    response_model=TranslateResponse,
    dependencies=[Depends(verify_access_key), Depends(enforce_client_rate_limit)],
    tags=["ai"],
)
async def translate(request_data: TranslateRequest) -> TranslateResponse:
    images = decode_images(request_data.images_base64)
    if not images:
        raise HTTPException(status_code=400, detail="No valid image frames were supplied.")
    started = time.monotonic()
    result, error, status_code, retry_after = await analyze_frames_async(images)
    if status_code != 200:
        headers = {"Retry-After": str(retry_after)} if retry_after else None
        raise HTTPException(status_code=status_code, detail=error, headers=headers)
    if result == "...":
        raise HTTPException(status_code=422, detail="No clear sign detected.")
    return TranslateResponse(
        translation=result or "...",
        processing_time_ms=int((time.monotonic() - started) * 1000),
        frames_analyzed=len(images),
    )


@fastapi_app.post(
    "/chat",
    response_model=ChatResponse,
    dependencies=[Depends(verify_access_key), Depends(enforce_client_rate_limit)],
    tags=["ai"],
)
async def chat(request_data: ChatRequest) -> ChatResponse:
    return ChatResponse(reply=await generate_chat_reply_async(request_data.text))


@fastapi_app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index() -> HTMLResponse:
    return HTMLResponse((BASE_DIR / "index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    uvicorn.run(
        "app:socket_app",
        host=HOST,
        port=PORT,
        log_level=LOG_LEVEL.lower(),
        access_log=False,
    )
