# Secure-AirGap-AI

> **On-device Egyptian Sign Language assistance — zero external AI API, fully auditable**
> DevOpsDays Cairo 2026 Hackathon · **Team Takamol**

Secure-AirGap-AI helps a deaf user turn an Egyptian Sign Language gesture into Arabic text and continue with a short Egyptian-Arabic customer-service exchange — **entirely on the user's own device**.

This is deliberately more than an AI demo: the gesture-recognition engine, the DevOps platform around it, and the public demo are all designed to run with **no Gemini, no third-party AI API, and no API key of any kind**.

## Honest architecture — a true local/air-gapped claim

Earlier iterations of this project called an external LLM (Gemini) for gesture interpretation, which meant outbound Internet access was required at inference time. **That dependency has been removed.** The current architecture is:

> **Hand-gesture recognition runs fully on-device in the browser** using MediaPipe Hands (loaded once from a CDN, then cached and usable offline) to extract 21 hand landmarks, converted into a small numeric tensor and matched against a local, auditable tensor dictionary. No camera frame, video, or landmark data is ever sent to this backend or to any external AI service. The FastAPI backend only serves the page, enforces authentication/rate limits, exposes Prometheus metrics, and returns a **fixed, local, rule-based Egyptian-Arabic reply** for the recognized word — no network call, no model, no bill.

## Why it matters

- **Accessibility impact:** a sign-to-text-to-chat interaction path for Egyptian Arabic customer-service scenarios that works with no Internet connection after the first page load.
- **Security impact:** there is no AI-provider API key anywhere in this codebase, image, or CI pipeline — there is nothing to leak.
- **DevOps impact:** the project is the **platform and engine**, not a thin wrapper around a third-party model: authentication, rate limiting, structured logs, Prometheus/Grafana observability, and a full CI/CD security pipeline (Black, Flake8, Bandit, pytest, Trivy) around a small, understandable local engine.
- **Cost impact:** zero inference cost, zero quota limits, zero vendor lock-in.

> This is a proof-of-concept gesture dictionary (a handful of demonstration signs), not a certified Egyptian Sign Language interpreter. A production system needs a much larger, community-validated sign dictionary and accessibility-led evaluation.

---

## Two ways to try it — GitHub only, no installation required

### 1. Static interactive demo (GitHub Pages) — recommended, zero setup

**<https://eltaweelactuary.github.io/Secure-AirGap-AI/>**

A click-through simulation of the same user journey (sign → recognized word → editable text → local reply), running entirely as static HTML/CSS/JS with no camera, no backend, and no network call. A CI guard (`.github/workflows/pages.yml`) fails the deployment if this page ever gains a backend/socket/API-key dependency.

### 2. Full on-device engine, run locally with Docker

Runs the real camera-based MediaPipe tensor engine plus the full observability platform (Prometheus/Grafana). See [Run locally](#run-locally-with-docker-compose) below. No AI-provider account or API key is needed — only a webcam and a browser.

Both paths above are served entirely from GitHub (GitHub Pages for the static demo, GitHub Container Registry for the built image), so no Streamlit or other third-party hosting is required to review this project.

---

## Architecture

```text
Browser (camera + MediaPipe Hands, on-device)
  │  21 hand landmarks → normalized tensor (63 floats)
  │  compared locally against a small tensor dictionary (cosine distance)
  │  ONLY the matched WORD LABEL leaves the recognition step
  ▼
FastAPI (local platform) ──────────────────────────────────────┐
  │  access-key auth · per-client rate limiting                │
  │  structured JSON logs · Prometheus metrics                 │
  │  local rule-based Egyptian-Arabic reply dictionary          │
  │  NO external AI call, NO API key, NO network egress         │
  └──────────────────────────────────────────────────────────────┘

Docker Compose local network
  ├── Secure-AirGap-AI :8080
  ├── Prometheus       :9090  ◄── scrapes /metrics
  └── Grafana          :3000  ◄── dashboard + alerts
```

### Request lifecycle

1. The browser runs MediaPipe Hands on the live camera feed, entirely on-device.
2. Each detected hand pose is converted to a normalized 63-value tensor (wrist-relative, scale-invariant).
3. The tensor is compared against a small local dictionary using cosine distance; the closest match under a threshold becomes the recognized word.
4. The user can edit the accumulated Arabic text before sending it.
5. The backend looks up the text in a fixed local reply dictionary and returns a deterministic Egyptian-Arabic reply — no AI model, no network call beyond the browser-to-backend request itself.
6. Prometheus records request latency, errors, and reply-match statistics.

No image, video frame, or camera data is ever transmitted to the backend or to any third party.

---

## Local gesture tensor dictionary

The demonstration dictionary in `index.html` (`GESTURE_DICTIONARY`) ships a handful of canonical hand-pose tensors (open hand, fist, thumbs-up, partially open hand), built programmatically — not sourced from any third-party dataset. Extending it is straightforward and needs no AI training pipeline:

```js
GESTURE_DICTIONARY.push({
  label: "كلمة جديدة",
  reply: "customLabel",
  vector: buildOpenHandTensor(0.8), // or capture a real landmark tensor and normalize it
});
```

Add the matching Egyptian-Arabic reply to `REPLY_DICTIONARY` in `app.py`.

---

## Security controls

| Layer | Implemented control |
|---|---|
| AI-provider secrets | **None exist.** There is no Gemini/OpenAI/any external AI key anywhere in this repository, image, or CI pipeline. |
| Optional access gate | A constant-time `APP_ACCESS_KEY` check protects the `/chat` route. |
| API inputs | Bounded chat text length and strict Pydantic validation. |
| Abuse prevention | Per-client sliding-window rate limiting on `/chat`. |
| Container | Multi-stage Python 3.11-slim build, non-root uid `10001`, read-only application filesystem, `tmpfs`, `no-new-privileges`, and dropped Linux capabilities. |
| Network exposure | App, Prometheus, and Grafana publish only to `127.0.0.1` by default. |
| CI security | Bandit SAST and Trivy CRITICAL/HIGH vulnerability gate on every push. |
| Logging | JSON logs exclude secret values; no image or video payload is ever logged (none reaches the backend). |
| Privacy | Camera frames never leave the browser process; only a recognized word label and free-text chat message reach the backend. |

---

## Run locally with Docker Compose

### Prerequisites

- Docker Desktop with Docker Compose v2
- A webcam and a modern browser (for the on-device recognition engine)
- **No API key of any kind is required.**

### 1. Create local configuration

```powershell
Copy-Item .env.example .env
```

Edit `.env` and replace `GF_SECURITY_ADMIN_PASSWORD=CHANGE_ME_BEFORE_DEMO` with a unique password. Do not commit `.env`.

Set `APP_ACCESS_KEY` only if you need an extra application gate. If it is set, enter the same value in the UI when prompted; the key is held in browser session storage only for the current tab.

### 2. Launch the stack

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
python app.py
```

No environment variable for an AI-provider key is read anywhere in `app.py`; there is none to set.

---

## Quality gates and GitHub Actions

The workflow in [`.github/workflows/main.yml`](.github/workflows/main.yml) runs on pull requests and pushes:

```text
Black + Flake8
      ↓
Bandit SAST
      ↓
pytest + coverage
      ↓
Multi-stage Docker build
      ↓
Trivy vulnerability gate (CRITICAL/HIGH, fixable)
      ↓
Publish to GHCR only from successful main-branch pushes
      ↓
Deployment-frequency evidence summary
```

A second, independent workflow ([`.github/workflows/pages.yml`](.github/workflows/pages.yml)) deploys the static demo in `demo/` to GitHub Pages, gated by [`tests/test_static_demo.py`](tests/test_static_demo.py), which fails the deployment if the static page ever gains a backend, socket, or API-key dependency.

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
| `airgap_errors_total` | Authentication and rate-limit error trends |
| `airgap_chat_messages_total` | Local reply-dictionary match rate |

`monitoring/alerts.yml` includes an app-down alert and an elevated-error-rate alert, ready for an Alertmanager integration in the production roadmap.

### DORA statement for judges

The project provides **deployment-frequency evidence** through successful main-branch CI image publications and runtime reliability indicators through Prometheus. It does not invent lead time, change-failure rate, or MTTR. Those require real deployment and incident events; the roadmap is to emit those events into a production telemetry pipeline.

---

## API reference

### `GET /api/v1/health`

```json
{
  "status": "ready",
  "engine": "on-device-tensor-dictionary",
  "access_key_required": false,
  "version": "3.0.0"
}
```

### `GET /api/v1/public-config`

Returns safe browser configuration only; no secret values exist to return.

### `POST /chat`

```json
{ "text": "سلام" }
```

Returns a fixed local Egyptian-Arabic reply looked up from `REPLY_DICTIONARY`:

```json
{ "reply": "وعليكم السلام، أهلًا بك! تحت أمرك في أي استفسار.", "matched": true }
```

When `APP_ACCESS_KEY` is configured, send it as `X-App-Key`.

---

## Demo kit

Use [`docs/DEMO_RUNBOOK.md`](docs/DEMO_RUNBOOK.md) for the five-minute English presentation flow and [`docs/GUIDE_AR.md`](docs/GUIDE_AR.md) for a full non-technical Arabic guide with a glossary, run cycle example, and judge-facing demo script.

---
