# ─────────────────────────────────────────────────────────────────────────────
# Secure-AirGap-AI  —  Production Dockerfile
# Multi-stage build: builder installs deps, runtime image is lean & non-root.
# Base: python:3.11-slim  (minimal attack surface, no unnecessary OS packages)
# ─────────────────────────────────────────────────────────────────────────────

# ── Stage 1: dependency builder ───────────────────────────────────────────────
FROM python:3.11-slim AS builder

# Prevent Python from writing .pyc files and buffering stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

# Install only what pip needs to compile wheels (no build tools leak into runtime)
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Install into an isolated prefix so we can COPY only this tree into runtime
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# ── Stage 2: lean runtime image ───────────────────────────────────────────────
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PORT=8080

# Copy compiled packages from builder — no gcc, no build tools in final image
COPY --from=builder /install /usr/local

WORKDIR /app

# Copy application source
COPY app.py .
COPY index.html .

# ── Security: non-root user ───────────────────────────────────────────────────
RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --no-create-home --shell /bin/false appuser \
    && chown -R appuser:appgroup /app

USER appuser

EXPOSE 8080

# ── Health check (used by Docker engine & compose) ────────────────────────────
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "\
import urllib.request, os, sys; \
url = f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8080\")}/api/v1/health'; \
urllib.request.urlopen(url, timeout=4)" || exit 1

# ── Runtime: uvicorn (ASGI) serves FastAPI + Socket.IO ───────────────────────
CMD ["python", "-m", "uvicorn", "app:socket_app", \
     "--host", "0.0.0.0", \
     "--port", "8080", \
     "--workers", "1", \
     "--log-level", "info", \
     "--no-access-log"]
