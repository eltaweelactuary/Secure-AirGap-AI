# Secure-AirGap-AI

> **Local-first Egyptian Sign Language assistance with controlled Gemini egress**
> DevOpsDays Cairo 2026 Hackathon · **Team Takamol**

Secure-AirGap-AI is a high-level accessibility prototype that helps a deaf user turn an Egyptian Sign Language gesture into Arabic text and continue with a concise Egyptian-Arabic customer-service conversation.

It is deliberately built as more than an AI demo: a reproducible local stack, free-tier-aware AI guardrails, security controls, observable runtime signals, and CI/CD quality gates are part of the product.

## Honest deployment model

This is **not a fully disconnected air-gapped inference system**. Gemini inference requires outbound Internet access. The accurate claim is:

> **The web application, FastAPI service, user session, logs, Prometheus, Grafana, and Docker runtime operate locally. Only the minimal inference payload is sent directly to Google Gemini through a controlled outbound HTTPS path. This application does not persist video frames or require a service account, Vertex AI, or an intermediary SaaS backend.**

The frontend uses the Socket.IO public CDN for the browser client; that is an explicit Internet dependency. A backup recording is included in the demo plan for network-loss scenarios.

## Why it matters

- **Accessibility impact:** creates a sign-to-text-to-chat interaction path for Egyptian Arabic customer-service scenarios.
- **Operational impact:** turns a prototype into a monitored service with measurable latency, errors, request volume, and quota protection.
- **Security impact:** does not embed credentials in source, Docker images, Git history, or CI logs.
- **DevOps impact:** enforces formatting, SAST, automated tests, container build, and vulnerability scanning before image publication.

> This is a proof of concept, not a certified Egyptian Sign Language interpreter. Production deployment requires community-led evaluation, consent, accessibility testing, and a curated ESL benchmark.

---

## Try the static demo (GitHub Pages, no setup)

A free, always-available **client-only demo** is published from [`demo/index.html`](demo/index.html) via GitHub Pages:

> **<https://eltaweelactuary.github.io/Secure-AirGap-AI/>**

This page is a UI/workflow simulation only. It does **not** call Gemini, does **not** open a backend or Socket.IO connection, and contains no API key or access token. It exists to let judges explore the sign-to-text-to-chat interaction pattern instantly, with zero installation. The real Gemini-backed live mode below requires Docker and a local Gemini key.

A CI guard (`.github/workflows/pages.yml`) fails the deployment if `demo/index.html` ever gains a backend call, Socket.IO reference, `X-App-Key` header, or a Gemini-key-shaped string, so the public artifact cannot silently regain a secret dependency.

---

## Architecture

```text
Browser UI + Camera
  │  Socket.IO (authenticated frames) / HTTPS (chat)
  ▼
FastAPI + Socket.IO ────────────────────────────────────────────┐
  │  image/text validation · rate limits · free-tier governor   │
  │  structured JSON logs · Prometheus metrics                  │
  │                                                              │
  └── controlled direct HTTPS egress ──► Google Gemini API      │
                                                                 │
Docker Compose local network                                    │
  ├── Secure-AirGap-AI :8080                                    │
  ├── Prometheus       :9090  ◄── scrapes /metrics              │
  └── Grafana          :3000  ◄── dashboard + alerts            │
```

### Request lifecycle

1. The browser detects significant movement locally and sends at most one compressed frame at the configured cadence.
2. FastAPI validates the access key, caller rate limit, image data URL, encoded payload size, and image pixel count.
3. A shared free-tier governor reserves a Gemini slot before any inference request is made.
4. Gemini returns a short Arabic translation. If no gesture is clear, the UI asks the user to retry.
5. The user can correct accumulated Arabic text before sending it to the assistant.
6. Prometheus records request/AI latency, errors, WebSocket activity, translations, and free-tier guard events.

Frames are processed in memory and discarded by this application after the request.

---

## Free-tier Gemini strategy

Google applies Gemini limits by model, project, and account tier; these values can change. This repository does **not** hard-code a marketing claim about a permanent quota.

Instead, demo-safe defaults make the camera loop sustainable:

| Guardrail | Default | Purpose |
|---|---:|---|
| `TRANSLATION_MODEL` | `gemini-2.0-flash` | Multimodal sign-frame analysis |
| `CHAT_MODEL` | `gemini-2.0-flash-lite` | Lower-cost concise chat responses |
| `FREE_TIER_MODE` | `true` | Enables the shared local quota governor |
| `GEMINI_REQUESTS_PER_MIN` | `12` | Conservative global ceiling across users |
| `GEMINI_MIN_INTERVAL_SECONDS` | `3.5` | Stops a webcam loop from sending continuous requests |
| `MAX_PAYLOAD_SIZE_BYTES` | `100000` | Caps base64 frame size |
| `MAX_IMAGE_PIXELS` | `262144` | Protects against image decompression abuse |

When capacity is unavailable, the service returns a clear retry message and increments a Prometheus metric rather than retrying aggressively or silently losing data.

Google's current model/tier rate-limit details are available in the official [Gemini API rate-limit documentation](https://ai.google.dev/gemini-api/docs/rate-limits). Content here is rephrased for compliance; check AI Studio before changing the limits for a real account.

---

## Security controls

| Layer | Implemented control |
|---|---|
| Secrets | `GEMINI_API_KEY_FILE` reads a Docker secret mounted at runtime. Keys never enter the Dockerfile or CI workflow. |
| Optional access gate | A constant-time `APP_ACCESS_KEY` check protects REST routes and the **initial Socket.IO handshake**. |
| API inputs | Bounded text, bounded frame count, MIME/data-URL validation, base64 validation, encoded-size cap, and pixel cap. |
| Abuse prevention | Per-client sliding-window limit plus a shared Gemini free-tier governor. |
| Container | Multi-stage Python 3.11-slim build, non-root uid `10001`, read-only application filesystem, `tmpfs`, `no-new-privileges`, and dropped Linux capabilities. |
| Network exposure | App, Prometheus, and Grafana publish only to `127.0.0.1` by default. |
| CI security | Bandit SAST and Trivy CRITICAL/HIGH vulnerability gate. |
| Logging | JSON logs exclude secret values and user image payloads. |

---

## Run locally with Docker Compose

### Prerequisites

- Docker Desktop with Docker Compose v2
- A Gemini API key from Google AI Studio
- Optional: AWS CLI with least-privilege access to `secretsmanager:GetSecretValue`

### 1. Create local configuration

```powershell
Copy-Item .env.example .env
```

Edit `.env` and replace `GF_SECURITY_ADMIN_PASSWORD=CHANGE_ME_BEFORE_DEMO` with a unique password. Do not commit `.env`.

Set `APP_ACCESS_KEY` only if you need an extra application gate. If it is set, enter the same value in the UI when prompted; the key is held in browser session storage only for the current tab.

### 2. Provide Gemini as a Docker secret

**Manual local setup:**

```powershell
New-Item -ItemType Directory -Force .secrets
Set-Content -NoNewline .secrets/gemini_api_key "YOUR_GEMINI_API_KEY"
```

**AWS Secrets Manager option:**

Store either a plain API-key value or JSON such as:

```json
{ "gemini_api_key": "YOUR_GEMINI_API_KEY" }
```

Then run:

```powershell
.\scripts\fetch_secret_from_aws.ps1 -SecretId secure-airgap-ai/gemini-api-key -Region eu-central-1
```

The script writes `.secrets/gemini_api_key` without displaying its value. `.secrets/` is Git-ignored. It does not create AWS resources or transmit a key beyond the authenticated AWS CLI request you explicitly execute.

### 3. Launch the stack

```powershell
docker compose up --build -d
```

Open:

| Component | URL |
|---|---|
| Application | <http://localhost:8080> |
| FastAPI health | <http://localhost:8080/api/v1/health> |
| Prometheus metrics | <http://localhost:8080/metrics> |
| Prometheus UI | <http://localhost:9090> |
| Grafana | <http://localhost:3000> |

Grafana uses the credentials from `.env`. The Prometheus datasource and the dashboard are provisioned automatically.

### Stop and remove local volumes

```powershell
docker compose down -v
```

---

## Local Python development

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

$env:GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"
python app.py
```

For local Python use, `GEMINI_API_KEY` is read from the environment. For Docker, `GEMINI_API_KEY_FILE` takes precedence and points to the Docker secret mount.

---

## Quality gates and GitHub Actions

The workflow in [`.github/workflows/main.yml`](.github/workflows/main.yml) runs on pull requests and pushes:

```text
Black + Flake8
      ↓
Bandit SAST
      ↓
pytest + coverage (no Gemini key)
      ↓
Multi-stage Docker build
      ↓
Trivy vulnerability gate (CRITICAL/HIGH, fixable)
      ↓
Publish to GHCR only from successful main-branch pushes
      ↓
Deployment-frequency evidence summary
```

### GitHub secret handling

- The test/build/scan jobs deliberately receive **no Gemini key**.
- The workflow uses GitHub's built-in short-lived `secrets.GITHUB_TOKEN` solely to publish a trusted image to GHCR after all gates pass.
- No personal access token is required for normal CI publishing.
- Do **not** add `GEMINI_API_KEY` to the workflow unless a future integration test genuinely needs it; such a test should be isolated, manually approved, and spend-controlled.

### Run the same checks locally

```powershell
pip install -r requirements-dev.txt
python -m black --check --diff app.py tests
python -m flake8 app.py tests --max-line-length=100 --extend-ignore=E203,W503 --statistics
python -m pytest -v --cov=app --cov-report=term-missing --cov-fail-under=60
```

---

## Observability and responsible DORA positioning

### Prometheus metrics

| Metric family | What it demonstrates |
|---|---|
| `airgap_requests_total` | HTTP request volume and status distribution |
| `airgap_request_latency_seconds` | End-to-end p50/p95/p99 request latency |
| `airgap_ai_response_latency_seconds` | Gemini latency by operation and model |
| `airgap_errors_total` | Invalid frame, authentication, quota, and service error trends |
| `airgap_gemini_requests_total` | AI request volume by model/operation |
| `airgap_gemini_throttled_total` | Local free-tier protection events |
| `airgap_active_websocket_connections` | Active realtime sessions |
| `airgap_translations_total` | Translation result types |

`monitoring/alerts.yml` includes app-down and free-tier-protection alert rules, ready for an Alertmanager integration in the production roadmap.

### DORA statement for judges

The project provides **deployment-frequency evidence** through successful main-branch CI image publications and runtime reliability indicators through Prometheus. It does not invent lead time, change-failure rate, or MTTR. Those require real deployment and incident events; the roadmap is to emit those events into a production telemetry pipeline.

---

## API reference

### `GET /api/v1/health`

Returns liveness plus readiness for Gemini configuration:

```json
{
  "status": "ready",
  "ready_for_ai": true,
  "access_key_required": false,
  "free_tier_mode": true,
  "translation_model": "gemini-2.0-flash",
  "chat_model": "gemini-2.0-flash-lite",
  "version": "2.1.0"
}
```

### `GET /api/v1/public-config`

Returns safe browser configuration only; it never returns secret values.

### `POST /api/v1/translate`

```json
{ "images_base64": ["data:image/webp;base64,..."] }
```

When `APP_ACCESS_KEY` is configured, send it as `X-App-Key`.

### `POST /chat`

```json
{ "text": "أريد مساعدة" }
```

When `APP_ACCESS_KEY` is configured, send it as `X-App-Key`.

### Socket.IO `/socket.io`

The initial Socket.IO auth payload is:

```json
{ "access_key": "OPTIONAL_APP_ACCESS_KEY" }
```

Then send frames as:

```json
{ "image": "data:image/webp;base64,..." }
```

---

## Demo kit

Use [`docs/DEMO_RUNBOOK.md`](docs/DEMO_RUNBOOK.md) for the five-minute English presentation flow, the exact judge narrative, rehearsal checklist, and contingency plan.

---

## Repository layout

```text
Secure-AirGap-AI/
├── app.py                         # FastAPI, Socket.IO, security, free-tier governor
├── index.html                     # Arabic browser UI
├── Dockerfile                     # Multi-stage, non-root production image
├── docker-compose.yml             # App + Prometheus + Grafana local stack
├── requirements.txt               # Runtime dependencies
├── requirements-dev.txt           # CI/test/lint dependencies
├── pyproject.toml                 # Black + pytest configuration
├── monitoring/
│   ├── prometheus.yml
│   ├── alerts.yml
│   └── grafana/provisioning/
├── scripts/fetch_secret_from_aws.ps1
├── docs/DEMO_RUNBOOK.md
├── tests/test_app.py
└── .github/workflows/main.yml
```

## Team

**Team Takamol** · DevOpsDays Cairo 2026 Hackathon
Ahmed Eltaweel
