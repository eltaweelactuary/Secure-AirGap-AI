"""
Secure-AirGap-AI — FastAPI Edition
====================================
Standalone, on-premises Egyptian Sign Language translation + chat assistant.
Powered directly by the Google Gemini API (no service account, no cloud SaaS hop).

DevOpsDays Cairo 2026 Hackathon — Team Takamol
Track: Accelerate Development with AI & DevOps / Automate Deployment & Operations

Key Engineering Pillars:
  - Zero mandatory external dependency besides the Google Gemini API itself.
  - FastAPI async backend for high-throughput, low-latency AI calls.
  - Prometheus /metrics endpoint for full Observability (DORA-aligned).
  - Structured JSON logging for production-grade log aggregation.
  - Defense-in-depth: rate limiting, payload validation, optional access-key gate.
  - WebSocket (Socket.IO via python-socketio) for real-time frame streaming.
"""

import asyncio
import base64
import io
import json
import logging
import os
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from PIL import Image
from prometheus_client import (
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    CONTENT_TYPE_LATEST,
    REGISTRY,
)
from pydantic import BaseModel, validator
import socketio

import google.genai as genai
from google.genai import types

# ═══════════════════════════════════════════════════════
#  Structured JSON Logger
# ═══════════════════════════════════════════════════════

class JSONFormatter(logging.Formatter):
    """Emit one JSON object per log record — ideal for log aggregation pipelines."""

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        payload = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "funcName": record.funcName,
            "lineno": record.lineno,
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
handler = logging.StreamHandler()
handler.setFormatter(JSONFormatter())
logging.basicConfig(level=LOG_LEVEL, handlers=[handler])
logger = logging.getLogger("secure-airgap-ai")

# ═══════════════════════════════════════════════════════
#  Configuration (environment-driven, never hardcoded)
# ═══════════════════════════════════════════════════════

GEMINI_API_KEY: str = os.environ.get("GEMINI_API_KEY", "")
APP_ACCESS_KEY: str = os.environ.get("APP_ACCESS_KEY", "")
TRANSLATION_MODEL: str = os.environ.get("TRANSLATION_MODEL", "gemini-2.0-flash")
CHAT_MODEL: str = os.environ.get("CHAT_MODEL", "gemini-2.0-flash")
RATE_LIMIT_PER_MIN: int = int(os.environ.get("RATE_LIMIT_PER_MIN", "30"))
MAX_PAYLOAD_SIZE: int = int(os.environ.get("MAX_PAYLOAD_SIZE_BYTES", "100000"))
MAX_FRAMES_PER_REQUEST: int = int(os.environ.get("MAX_FRAMES_PER_REQUEST", "5"))
PORT: int = int(os.environ.get("PORT", "8080"))

if not GEMINI_API_KEY:
    logger.warning(
        "GEMINI_API_KEY not set — translation/chat will fail until configured."
    )

gemini_client: Optional[genai.Client] = (
    genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None
)

# ═══════════════════════════════════════════════════════
#  Prometheus Metrics  (DORA-aligned Observability)
# ═══════════════════════════════════════════════════════

REQUEST_COUNT = Counter(
    "airgap_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status_code"],
)
REQUEST_LATENCY = Histogram(
    "airgap_request_latency_seconds",
    "HTTP request latency in seconds",
    ["endpoint"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
)
AI_LATENCY = Histogram(
    "airgap_ai_response_latency_seconds",
    "Gemini API call latency in seconds",
    ["operation"],
    buckets=[0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0],
)
ERROR_COUNT = Counter(
    "airgap_errors_total",
    "Total errors",
    ["type"],
)
ACTIVE_WEBSOCKET_CONNECTIONS = Gauge(
    "airgap_active_websocket_connections",
    "Currently active WebSocket connections",
)
TRANSLATION_COUNT = Counter(
    "airgap_translations_total",
    "Total sign language translations performed",
    ["result_type"],  # "word" | "no_gesture" | "error"
)
CHAT_MESSAGES_COUNT = Counter(
    "airgap_chat_messages_total",
    "Total chat messages processed",
)

# ═══════════════════════════════════════════════════════
#  Rate Limiter (in-memory sliding window)
# ═══════════════════════════════════════════════════════

_rate_windows: dict = defaultdict(list)


def is_rate_limited(client_id: str) -> bool:
    now = time.monotonic()
    window = [t for t in _rate_windows[client_id] if now - t < 60]
    _rate_windows[client_id] = window
    if len(window) >= RATE_LIMIT_PER_MIN:
        ERROR_COUNT.labels(type="rate_limit").inc()
        return True
    window.append(now)
    return False


# ═══════════════════════════════════════════════════════
#  Gemini Prompts
# ═══════════════════════════════════════════════════════

TRANSLATION_PROMPT = (
    "أنت خبير ومترجم للغة الإشارة المصرية (Egyptian Sign Language - ESL).\n"
    "انظر إلى هذا التسلسل الحركي للصور (Motion Sequence) لليد والجسم.\n"
    "هل يقوم الشخص بعمل إشارة معينة بلغة الإشارة؟\n"
    "إذا نعم: أجب فقط بمعنى الإشارة باللغة 'العربية' في كلمة واحدة أو كلمتين كحد أقصى "
    "(مثال: شكرا، نعم، لا، مساعدة، سلام).\n"
    "إذا لم تكن هناك إشارة واضحة: أجب بالضبط بـ: ...\n"
    "لا تكتب أي شرح، فقط الكلمة."
)

CHAT_SYSTEM_PROMPT = (
    "أنت موظف خدمة عملاء ذكي ولطيف.\n"
    "تتحدث بالعامية المصرية بأسلوب ودود ومحترف.\n"
    "المستخدم شخص أصم يتواصل معك عبر لغة الإشارة (تمت ترجمتها لك تلقائياً).\n"
    "مهمتك:\n"
    "- افهم طلبه من الجملة المترجمة حتى لو كانت مختصرة أو غير مكتملة.\n"
    "- رد بإجابة مفيدة ومختصرة (سطر أو سطرين).\n"
    "- لو الطلب غير واضح، اسأل سؤال بسيط للتوضيح.\n"
    "- كن إيجابي ومشجع دائماً."
)

# ═══════════════════════════════════════════════════════
#  Core AI Helpers (async)
# ═══════════════════════════════════════════════════════


def decode_images(b64_list: List[str]) -> List[Image.Image]:
    """Decode, validate, and resize a list of base64 image strings."""
    images = []
    for raw in b64_list:
        try:
            if len(raw) > MAX_PAYLOAD_SIZE:
                logger.warning("Frame rejected: payload %d bytes > limit", len(raw))
                ERROR_COUNT.labels(type="payload_too_large").inc()
                continue
            data = raw.split(",", 1)[1] if "," in raw else raw
            img = Image.open(io.BytesIO(base64.b64decode(data, validate=True)))
            img = img.convert("RGB")
            img.thumbnail((512, 512))
            images.append(img)
        except Exception as exc:
            logger.warning("Skipping corrupt frame: %s", exc)
            ERROR_COUNT.labels(type="corrupt_frame").inc()
    return images


async def analyze_frames_async(
    pil_images: List[Image.Image],
) -> tuple[Optional[str], Optional[str], int]:
    """Call Gemini asynchronously to translate a sign gesture."""
    if not gemini_client:
        return None, "GEMINI_API_KEY not configured", 503

    start = time.monotonic()
    try:
        contents = [TRANSLATION_PROMPT] + pil_images
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: gemini_client.models.generate_content(
                model=TRANSLATION_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(
                    max_output_tokens=20, temperature=0.1
                ),
            ),
        )
        elapsed = time.monotonic() - start
        AI_LATENCY.labels(operation="translation").observe(elapsed)
        result = (response.text or "...").strip()
        result_type = "word" if result != "..." and len(result) >= 2 else "no_gesture"
        TRANSLATION_COUNT.labels(result_type=result_type).inc()
        return result, None, 200
    except Exception as exc:
        elapsed = time.monotonic() - start
        AI_LATENCY.labels(operation="translation").observe(elapsed)
        msg = str(exc).lower()
        ERROR_COUNT.labels(type="gemini_translation").inc()
        if "resource" in msg and "exhaust" in msg:
            logger.error("Gemini quota exhausted: %s", exc)
            return None, "Quota Exceeded", 429
        logger.error("Gemini translation error: %s", exc)
        return None, "AI Processing Error", 500


async def generate_chat_reply_async(user_text: str) -> str:
    """Call Gemini asynchronously for a chat reply."""
    if not gemini_client:
        return "مفتاح Gemini API مفقود من إعدادات النظام."

    start = time.monotonic()
    try:
        loop = asyncio.get_event_loop()
        r = await loop.run_in_executor(
            None,
            lambda: gemini_client.models.generate_content(
                model=CHAT_MODEL,
                contents=[
                    CHAT_SYSTEM_PROMPT,
                    f"المستخدم قال (عبر لغة الإشارة): {user_text}",
                ],
                config=types.GenerateContentConfig(
                    max_output_tokens=150, temperature=0.7
                ),
            ),
        )
        elapsed = time.monotonic() - start
        AI_LATENCY.labels(operation="chat").observe(elapsed)
        CHAT_MESSAGES_COUNT.inc()
        return (r.text or "لم أفهم، ممكن تعيد تاني؟").strip()
    except Exception as exc:
        elapsed = time.monotonic() - start
        AI_LATENCY.labels(operation="chat").observe(elapsed)
        ERROR_COUNT.labels(type="gemini_chat").inc()
        logger.error("Gemini chat error: %s", exc)
        return "حصل مشكلة تقنية، جرب تاني."


# ═══════════════════════════════════════════════════════
#  Pydantic Request/Response Models
# ═══════════════════════════════════════════════════════


class TranslateRequest(BaseModel):
    images_base64: List[str]

    @validator("images_base64")
    def cap_frames(cls, v):  # noqa: N805
        return v[-MAX_FRAMES_PER_REQUEST:]


class TranslateResponse(BaseModel):
    translation: str
    processing_time_ms: int
    frames_analyzed: int


class ChatRequest(BaseModel):
    text: str


class ChatResponse(BaseModel):
    reply: str


class HealthResponse(BaseModel):
    status: str
    gemini_configured: bool
    translation_model: str
    chat_model: str
    access_key_required: bool
    version: str


# ═══════════════════════════════════════════════════════
#  Auth Dependency
# ═══════════════════════════════════════════════════════


async def verify_access_key(request: Request) -> None:
    """FastAPI dependency: enforce APP_ACCESS_KEY if configured."""
    if APP_ACCESS_KEY:
        supplied = request.headers.get("X-App-Key", "")
        if supplied != APP_ACCESS_KEY:
            ERROR_COUNT.labels(type="auth_failure").inc()
            raise HTTPException(status_code=401, detail="Unauthorized")


# ═══════════════════════════════════════════════════════
#  Socket.IO Server (real-time frame streaming)
# ═══════════════════════════════════════════════════════

sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins="*",
    ping_timeout=60,
    ping_interval=25,
)


@sio.event
async def connect(sid, environ):
    ACTIVE_WEBSOCKET_CONNECTIONS.inc()
    logger.info("WS client connected: %s", sid)
    await sio.emit(
        "status",
        {"connected": True, "auth_required": bool(APP_ACCESS_KEY)},
        to=sid,
    )


@sio.event
async def auth(sid, data):
    if not APP_ACCESS_KEY:
        await sio.emit("auth_result", {"ok": True}, to=sid)
        return
    supplied = (data or {}).get("access_key", "")
    if supplied != APP_ACCESS_KEY:
        ERROR_COUNT.labels(type="ws_auth_failure").inc()
        await sio.emit("auth_result", {"ok": False, "error": "Unauthorized"}, to=sid)
        await sio.disconnect(sid)
    else:
        await sio.emit("auth_result", {"ok": True}, to=sid)


@sio.event
async def frame(sid, data):
    """Receive a video frame, translate it with Gemini, return the result."""
    if is_rate_limited(sid):
        await sio.emit("translation_error", {"error": "rate_limited"}, to=sid)
        return

    image_b64 = (data or {}).get("image", "") if isinstance(data, dict) else ""
    if not image_b64:
        await sio.emit("translation_result", {"translation": "..."}, to=sid)
        return

    pil_images = decode_images([image_b64])
    if not pil_images:
        await sio.emit("translation_result", {"translation": "..."}, to=sid)
        return

    start = time.monotonic()
    result, error, status_code = await analyze_frames_async(pil_images)
    ms = int((time.monotonic() - start) * 1000)

    if status_code != 200:
        await sio.emit("translation_error", {"error": error}, to=sid)
    else:
        await sio.emit(
            "translation_result",
            {
                "translation": result,
                "processing_time_ms": ms,
                "frames_analyzed": len(pil_images),
            },
            to=sid,
        )


@sio.event
async def disconnect(sid):
    ACTIVE_WEBSOCKET_CONNECTIONS.dec()
    logger.info("WS client disconnected: %s", sid)


# ═══════════════════════════════════════════════════════
#  FastAPI Application
# ═══════════════════════════════════════════════════════

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "Secure-AirGap-AI starting up",
        extra={},
    )
    logger.info(
        "Config: translation_model=%s chat_model=%s rate_limit=%d/min",
        TRANSLATION_MODEL,
        CHAT_MODEL,
        RATE_LIMIT_PER_MIN,
    )
    yield
    logger.info("Secure-AirGap-AI shutting down")


fastapi_app = FastAPI(
    title="Secure-AirGap-AI",
    description=(
        "On-premises Egyptian Sign Language translation & chat assistant. "
        "DevOpsDays Cairo 2026 Hackathon — Team Takamol."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount the Socket.IO server at /ws
socket_app = socketio.ASGIApp(sio, other_asgi_app=fastapi_app, socketio_path="/socket.io")


# ─── Prometheus instrumentation middleware ────────────────────────────────────

@fastapi_app.middleware("http")
async def prometheus_middleware(request: Request, call_next):
    start = time.monotonic()
    response = await call_next(request)
    elapsed = time.monotonic() - start
    endpoint = request.url.path
    REQUEST_LATENCY.labels(endpoint=endpoint).observe(elapsed)
    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=endpoint,
        status_code=str(response.status_code),
    ).inc()
    return response


# ─── Routes ──────────────────────────────────────────────────────────────────


@fastapi_app.get("/metrics", include_in_schema=False)
async def metrics():
    """Prometheus scrape endpoint."""
    data = generate_latest(REGISTRY)
    return Response(content=data, media_type=CONTENT_TYPE_LATEST)


@fastapi_app.get("/api/v1/health", response_model=HealthResponse, tags=["ops"])
async def health_check():
    """Liveness/readiness probe for Docker HEALTHCHECK & orchestrators."""
    return HealthResponse(
        status="online",
        gemini_configured=bool(gemini_client),
        translation_model=TRANSLATION_MODEL,
        chat_model=CHAT_MODEL,
        access_key_required=bool(APP_ACCESS_KEY),
        version="2.0.0",
    )


@fastapi_app.post(
    "/api/v1/translate",
    response_model=TranslateResponse,
    tags=["ai"],
    dependencies=[Depends(verify_access_key)],
)
async def translate(req: TranslateRequest, request: Request):
    """
    REST endpoint for sign language translation.
    Send a list of base64-encoded image frames, receive the translated word.
    """
    client_id = request.headers.get("X-App-Key") or request.client.host or "anon"
    if is_rate_limited(client_id):
        raise HTTPException(
            status_code=429,
            detail={"error": "Too Many Requests", "retry_after_seconds": 10},
        )

    start = time.monotonic()
    pil_images = decode_images(req.images_base64)
    if not pil_images:
        raise HTTPException(status_code=400, detail="No valid images decoded")

    result, error, status_code = await analyze_frames_async(pil_images)
    ms = int((time.monotonic() - start) * 1000)

    if status_code == 204 or result == "...":
        return Response(status_code=204)
    if status_code != 200:
        raise HTTPException(status_code=status_code, detail=error)

    return TranslateResponse(
        translation=result,
        processing_time_ms=ms,
        frames_analyzed=len(pil_images),
    )


@fastapi_app.post(
    "/chat",
    response_model=ChatResponse,
    tags=["ai"],
    dependencies=[Depends(verify_access_key)],
)
async def chat(req: ChatRequest, request: Request):
    """Chat with the AI assistant using translated sign language text."""
    client_id = request.headers.get("X-App-Key") or request.client.host or "anon"
    if is_rate_limited(client_id):
        return ChatResponse(reply="في طلبات كتير دلوقتي، جرب بعد لحظات.")

    user_text = req.text.strip()
    if not user_text:
        return ChatResponse(reply="لم أفهم، ممكن تعيد الإشارة؟")

    reply = await generate_chat_reply_async(user_text)
    return ChatResponse(reply=reply)


@fastapi_app.get("/chat_stream", tags=["ai"])
async def chat_stream(
    text: str = "",
    app_key: Optional[str] = None,
):
    """SSE streaming chat — words stream progressively to the UI."""
    if APP_ACCESS_KEY and app_key != APP_ACCESS_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized")

    user_text = text.strip()

    async def event_generator():
        if not gemini_client:
            yield f"data: {json.dumps({'chunk': 'مفتاح Gemini API مفقود', 'done': True})}\n\n"
            return
        if not user_text:
            yield f"data: {json.dumps({'chunk': 'لم أفهم، ممكن تعيد الإشارة؟', 'done': True})}\n\n"
            return

        contents = [
            CHAT_SYSTEM_PROMPT,
            f"المستخدم قال (عبر لغة الإشارة): {user_text}",
        ]
        config = types.GenerateContentConfig(max_output_tokens=150, temperature=0.7)

        loop = asyncio.get_event_loop()
        try:
            # Try streaming first
            def _stream():
                return list(
                    gemini_client.models.generate_content_stream(
                        model=CHAT_MODEL, contents=contents, config=config
                    )
                )

            chunks = await loop.run_in_executor(None, _stream)
            for chunk in chunks:
                if chunk.text:
                    yield f"data: {json.dumps({'chunk': chunk.text})}\n\n"
            yield f"data: {json.dumps({'done': True})}\n\n"
        except Exception as exc:
            logger.error("Stream chat error: %s", exc)
            yield f"data: {json.dumps({'chunk': 'حصل مشكلة تقنية، جرب تاني.', 'done': True})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@fastapi_app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index():
    """Serve the embedded single-page UI."""
    with open(
        os.path.join(os.path.dirname(__file__), "index.html"),
        encoding="utf-8",
    ) as f:
        return HTMLResponse(content=f.read())


# ═══════════════════════════════════════════════════════
#  Entry Point
# ═══════════════════════════════════════════════════════

if __name__ == "__main__":
    uvicorn.run(
        "app:socket_app",
        host="0.0.0.0",
        port=PORT,
        log_level=LOG_LEVEL.lower(),
        access_log=True,
        workers=1,
    )
