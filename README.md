# Secure-AirGap-AI

> **On-premises Egyptian Sign Language translation & AI chat assistant**
> Built for the **DevOpsDays Cairo 2026 Hackathon** — Team **Takamol**
> Track: *Accelerate Development with AI & DevOps* / *Automate Deployment & Operations*

---

## What It Does

Secure-AirGap-AI lets a deaf person communicate with a customer-service agent using **Egyptian Sign Language (ESL)**. The user signs in front of a webcam; the app translates the gesture to Arabic text in real time, then forwards it to a conversational AI assistant that replies in Egyptian Arabic. The entire stack runs on a single machine with **zero cloud SaaS dependencies** beyond the Google Gemini API itself.

---

## Architecture

```
┌──────────────────────────────────────────────────────┐
│  Browser  (camera + chat UI — index.html)            │
│  WebSocket frames  /  REST  /  SSE streaming         │
└────────────────────┬─────────────────────────────────┘
                     │  localhost:8080
┌────────────────────▼─────────────────────────────────┐
│  FastAPI + python-socketio  (app.py)                 │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────┐ │
│  │ /api/v1/*    │  │ Socket.IO    │  │ /metrics   │ │
│  │ translate    │  │ frame events │  │ prometheus │ │
│  │ chat         │  │ (real-time)  │  │ client     │ │
│  └──────┬───────┘  └──────┬───────┘  └─────┬──────┘ │
│         └─────────────────┼────────────────┘        │
│                           │  HTTPS (only egress)     │
└───────────────────────────┼──────────────────────────┘
                            │
                 ┌──────────▼──────────┐
                 │  Google Gemini API  │
                 │  gemini-2.0-flash   │
                 └─────────────────────┘

┌──────────────────────────────────────────────────────┐
│  Observability Stack (docker compose)                │
│  Prometheus :9090  ──scrapes──▶  /metrics :8080      │
│  Grafana    :3000  ──queries──▶  Prometheus          │
└──────────────────────────────────────────────────────┘
```

### Why "Air-Gapped"?

| Concern | How it's handled |
|---|---|
| No service-account / Vertex AI binding | Single `GEMINI_API_KEY` env var — no JSON key file to leak |
| No dependency on any other SaaS backend | Direct `google.genai` SDK call — zero intermediate hops |
| Data sovereignty | Video frames processed **in-memory and discarded** — never persisted |
| Network egress | One outbound HTTPS rule to `generativelanguage.googleapis.com` only |
| Shared-network protection | Optional `APP_ACCESS_KEY` gate on all REST + WebSocket endpoints |

---

## DevOps & DevSecOps Highlights

### CI/CD Pipeline (GitHub Actions — 7 stages)

```
push to main / PR
      │
      ├─ 1. lint      ─ Flake8 + Black formatting check
      ├─ 2. sast      ─ Bandit Python SAST → JSON artifact
      ├─ 3. test      ─ pytest 30+ tests, coverage ≥ 60%, XML artifact
      ├─ 4. build     ─ Docker multi-stage build (BuildKit cache)
      ├─ 5. scan      ─ Trivy CRITICAL/HIGH scan → SARIF → GitHub Security tab
      ├─ 6. push      ─ Push to GHCR (main branch only, GITHUB_TOKEN)
      └─ 7. summary   ─ DORA metrics table in GitHub Actions step summary
```

### Security Hardening

| Layer | Control |
|---|---|
| **Container** | Multi-stage build, non-root user (uid 10001), read-only filesystem, `no-new-privileges` |
| **SAST** | Bandit scans `app.py` on every push |
| **Image CVEs** | Trivy scans built image for CRITICAL/HIGH vulnerabilities |
| **Runtime** | Per-client rate limiting (sliding window), payload size caps, base64 frame validation |
| **Secrets** | All config via environment variables; `.env` in `.gitignore`; no hardcoded keys |
| **Auth gate** | Optional `APP_ACCESS_KEY` (`X-App-Key` header / WebSocket `auth` event) |

### Observability (Prometheus + Grafana)

| Metric | Description |
|---|---|
| `airgap_requests_total` | HTTP request count by method, endpoint, status code |
| `airgap_request_latency_seconds` | End-to-end HTTP latency histogram (p50/p95/p99) |
| `airgap_ai_response_latency_seconds` | Gemini API call latency per operation (translation / chat) |
| `airgap_errors_total` | Errors by type (rate_limit, auth_failure, corrupt_frame, …) |
| `airgap_active_websocket_connections` | Live WebSocket connection gauge |
| `airgap_translations_total` | Sign translation count by result type (word / no_gesture) |
| `airgap_chat_messages_total` | Total chat messages processed |

The Grafana dashboard is **auto-provisioned** on first boot — no manual setup.

---

## Hackathon Track Alignment

| Track | How this project demonstrates it |
|---|---|
| **Automate Deployment & Operations** | Full CI/CD pipeline (lint → SAST → test → build → scan → push → DORA summary); Docker Compose one-command deployment; automated HEALTHCHECK probes |
| **Accelerate Development with AI & DevOps** | FastAPI async backend; Gemini 2.0 Flash for sub-second sign translation; structured JSON logging; Prometheus + Grafana observability; Pydantic data validation; 30+ automated tests |
| **Innovate with AI-powered Solutions for Business** | Accessibility solution for deaf users in customer-service contexts; real-time sign-to-text-to-chat pipeline; zero-configuration monitoring dashboard |

---

## Quick Start — Docker Compose (Recommended)

```bash
# 1. Clone
git clone https://github.com/eltaweelactuary/Secure-AirGap-AI.git
cd Secure-AirGap-AI

# 2. Configure
cp .env.example .env
# Edit .env — set GEMINI_API_KEY=<your key from https://aistudio.google.com/apikey>

# 3. Launch full stack (app + Prometheus + Grafana)
docker compose up --build -d

# 4. Open
#   App        → http://localhost:8080
#   Prometheus → http://localhost:9090
#   Grafana    → http://localhost:3000  (admin / changeme)
```

### Stop & clean up

```bash
docker compose down -v
```

---

## Quick Start — Local Python

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

pip install -r requirements.txt

# Set API key
$env:GEMINI_API_KEY = "your_key_here"   # PowerShell
# export GEMINI_API_KEY="your_key_here" # bash

python app.py
# App → http://localhost:8080
```

---

## Running the Tests

```bash
pip install -r requirements.txt
pytest tests/ -v --cov=app --cov-report=term-missing
```

All tests mock the Gemini API — **no real API key required** to run the test suite.

---

## Configuration Reference

All configuration is via environment variables (see `.env.example`):

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `GEMINI_API_KEY` | **Yes** | — | Google Gemini API key |
| `APP_ACCESS_KEY` | No | *(empty)* | Optional shared secret gate |
| `TRANSLATION_MODEL` | No | `gemini-2.0-flash` | Model for sign translation |
| `CHAT_MODEL` | No | `gemini-2.0-flash` | Model for chat assistant |
| `RATE_LIMIT_PER_MIN` | No | `30` | Requests per client per minute |
| `MAX_PAYLOAD_SIZE_BYTES` | No | `100000` | Max base64 frame size (~100 KB) |
| `MAX_FRAMES_PER_REQUEST` | No | `5` | Max frames per REST translate call |
| `LOG_LEVEL` | No | `INFO` | Logging level (structured JSON) |
| `PORT` | No | `8080` | Listening port |
| `GF_SECURITY_ADMIN_PASSWORD` | No | `changeme` | Grafana admin password |

---

## API Reference

### `GET /api/v1/health`
Liveness/readiness probe. Returns app status, model names, and feature flags.

### `GET /metrics`
Prometheus scrape endpoint. Exposes all `airgap_*` metrics.

### `POST /api/v1/translate`
REST fallback for sign-language translation.
```json
Request:  { "images_base64": ["data:image/webp;base64,..."] }
Response: { "translation": "شكرا", "processing_time_ms": 320, "frames_analyzed": 1 }
```

### `POST /chat`
Chat with the AI assistant.
```json
Request:  { "text": "مساعدة" }
Response: { "reply": "أكيد، إيه اللي تحتاجه؟" }
```

### WebSocket (Socket.IO at `/socket.io`)
| Event (client → server) | Payload |
|---|---|
| `auth` | `{ access_key: "..." }` *(only if APP_ACCESS_KEY is set)* |
| `frame` | `{ image: "data:image/webp;base64,..." }` |

| Event (server → client) | Payload |
|---|---|
| `translation_result` | `{ translation, processing_time_ms, frames_analyzed }` |
| `translation_error` | `{ error: "rate_limited" \| "AI Processing Error" \| … }` |

---

## Repository Structure

```
Secure-AirGap-AI/
├── app.py                          # FastAPI + Socket.IO backend
├── index.html                      # Single-page frontend UI
├── Dockerfile                      # Multi-stage production image
├── docker-compose.yml              # App + Prometheus + Grafana stack
├── requirements.txt
├── .env.example
├── .gitignore
├── CHANGELOG.md
├── monitoring/
│   ├── prometheus.yml              # Prometheus scrape config
│   └── grafana/
│       └── provisioning/
│           ├── datasources/        # Auto-wires Prometheus
│           └── dashboards/         # Auto-loads Grafana dashboard
└── .github/
    └── workflows/
        └── main.yml                # 7-stage DevSecOps CI/CD pipeline
└── tests/
    └── test_app.py                 # 30+ pytest tests (no API key needed)
```

---

## Security Notes

- Never commit `.env` — it is in `.gitignore`
- The Docker container runs as uid `10001` with a read-only filesystem
- Trivy scans the built image for known CVEs on every CI run
- Bandit performs static analysis for common Python security issues on every push
- The Gemini API key is the **only** secret this project requires

---

## Team

**Team Takamol** — DevOpsDays Cairo 2026 Hackathon
Ahmed Eltaweel

---

*Built with FastAPI · google-genai · python-socketio · Prometheus · Grafana · Docker · GitHub Actions*
