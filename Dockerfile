# syntax=docker/dockerfile:1
# Secure-AirGap-AI — production runtime image. No AI-provider secret is used:
# gesture recognition runs on-device in the browser.

FROM python:3.11-slim AS builder
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /build
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends gcc \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
# Upgrade the setuptools that ships with the base image: an older vendored
# jaraco.context is affected by CVE-2026-23949 (path traversal). The app
# does not need setuptools/pip at runtime; both are removed below.
RUN pip install --no-cache-dir --upgrade pip setuptools \
    && pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PORT=8080
# Patch known-fixed OS package vulnerabilities in the base image (e.g. the
# util-linux/bsdutils CVE-2026-53612 TOCTOU issue) before the app is added.
RUN apt-get update \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*
COPY --from=builder /install /usr/local
WORKDIR /app
COPY app.py index.html ./
COPY static ./static
RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --no-create-home --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appgroup /app \
    && rm -rf /usr/local/lib/python3.11/site-packages/pip \
              /usr/local/lib/python3.11/site-packages/setuptools* \
              /usr/local/lib/python3.11/site-packages/pkg_resources \
              /usr/local/bin/pip* 2>/dev/null || true
# Declared this late so varying BUILD_DATE on every CI run doesn't bust the
# cache for the (expensive, identical-across-builds) layers above it.
ARG BUILD_DATE=""
ENV BUILD_DATE=${BUILD_DATE}
USER appuser
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8080\")}/api/v1/health', timeout=4)" || exit 1
CMD ["python", "app.py"]
