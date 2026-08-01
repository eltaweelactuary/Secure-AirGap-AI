# Changelog — Secure-AirGap-AI

This document lists every edit, addition, and improvement made to turn the original prototype (`cv_gimini`, a Colab-notebook-derived Flask app) into **Secure-AirGap-AI**, a submission-ready, genuinely air-gappable on-premises deployment for the DevOpsDays Cairo 2026 Hackathon.

Baseline: original `cv_gimini/app.py` (single-file Flask app that proxied every video frame to a separately hosted `Wasel_SaaS_Engine` Cloud Run service).

---

## 1. Architecture change (the core fix)

| Before | After |
|---|---|
| `cv_gimini` received a frame from the browser, then made an outbound WebSocket/REST call to a **live public Cloud Run URL** (`wasel-saas-engine-...run.app`) owned by a separate SaaS backend, which then called Gemini. | `app.py` calls the **Gemini API directly** with `google.genai.Client(api_key=...)`. No intermediate service, no dependency on any other deployed backend. |
| Auth to the translation engine happened via an `X-API-Key` header sent to the remote SaaS service. | Auth is a single `GEMINI_API_KEY` environment variable, consumed once, locally, by this process. |

**Why this matters:** the original design directly contradicted an "air-gapped" pitch — it required outbound access to a specific third-party production service that the operator does not control from inside the air-gapped network. Removing that hop is what makes the "zero cloud egress beyond the Gemini API itself" claim true.

## 2. Security additions (none of these existed before)

- **Per-client rate limiting** — an in-memory sliding-window limiter (`RATE_LIMIT_PER_MIN`, default 30/min) applied to both REST endpoints and WebSocket frame events, keyed by client IP / socket ID / access key.
- **Optional access-key gate (`APP_ACCESS_KEY`)** — new `require_access_key` decorator for REST routes and an `auth` WebSocket event handler. Lets the same codebase run as either a fully open local-only tool or a gated service on a shared network, without code changes.
- **Payload validation** — every incoming base64 frame is size-checked (`MAX_PAYLOAD_SIZE_BYTES`, default 100KB) and decode-validated (`base64.b64decode(..., validate=True)`) before it is ever handed to PIL or Gemini. Corrupt or oversized frames are rejected and logged, not silently passed through.
- **Frame cap per request** (`MAX_FRAMES_PER_REQUEST`) on the REST translate endpoint to bound worst-case payload size and Gemini token usage.
- **Non-root Docker container** — the original Dockerfile ran as root (default). The new Dockerfile creates and switches to an unprivileged `appuser`.

## 3. Reliability / operability additions

- **`GET /api/v1/health` endpoint** — did not exist before. Returns `status`, whether `GEMINI_API_KEY` is configured, active model names, and whether an access key is required. Used by the Docker `HEALTHCHECK` and is what a CI pipeline or orchestrator would probe.
- **`HEALTHCHECK` in the Dockerfile** — the original Dockerfile had none.
- **`docker-compose.yml`** — new file. Lets a judge or operator deploy with a single `docker compose up --build` instead of manually running `gcloud run deploy` (which assumed a Google Cloud project and was not an on-prem path at all).
- **Structured logging** — `logging.basicConfig` with a configurable `LOG_LEVEL`, consistent log lines for rate-limit rejections, decode failures, and Gemini errors (quota exhaustion is now distinguished from generic failures and mapped to HTTP 429 with a distinct log line).

## 4. Configuration hygiene

- **`.env.example`** — did not exist before. Documents every environment variable the app reads (`GEMINI_API_KEY`, `APP_ACCESS_KEY`, `TRANSLATION_MODEL`, `CHAT_MODEL`, `RATE_LIMIT_PER_MIN`, `MAX_PAYLOAD_SIZE_BYTES`, `MAX_FRAMES_PER_REQUEST`, `LOG_LEVEL`, `PORT`).
- **`.gitignore`** — explicit `.env` / `.env.*` / `*.env` exclusion, plus standard Python/OS noise, so secrets cannot be accidentally committed.
- All previously hardcoded values (the remote SaaS URL, the model name) are now environment-driven with sane defaults, instead of being baked into source.

## 5. Correctness fix in the WebSocket handling

- **Removed a cross-session data leak risk.** The original `handle_frame` used one shared global `saas_socket` connection for *all* browser clients and dynamically attached a new `sio.on('result')` listener per incoming frame. Under concurrent users this could deliver one user's translation result to a different user's session. The rewritten handler processes each frame synchronously against Gemini within the request's own Socket.IO context (`request.sid`), so results are always scoped to the client that sent the frame.
- Added an explicit `translation_error` WebSocket event (distinct from a normal "no gesture detected" result) so the frontend can distinguish "quota exceeded / processing error" from "no sign was made," and back off accordingly.

## 6. Dependency and requirements cleanup

- Removed `python-socketio` (client library used only to proxy to the old SaaS engine) and `requests` (used only for the REST proxy fallback) from `requirements.txt`, since there is no longer an outbound service to proxy to.
- Kept `flask-socketio` + `eventlet` for the browser-facing WebSocket, `google-genai` for direct Gemini calls, `pillow` for frame decoding, and `gunicorn` as the production WSGI/eventlet entrypoint.

## 7. Documentation

- **New `README.md`** rewritten from scratch to describe the actual architecture (direct-to-Gemini, no SaaS hop), the real quick-start steps (`docker compose up`, or local venv), the full configuration table, and the API contract.
- **This `CHANGELOG.md`** — added to make the diff between "original prototype" and "hackathon submission" auditable at a glance for judges reviewing technical implementation quality.

## 8. Verification performed

- Installed all dependencies into a clean virtual environment (Python 3.11) — completed with no errors.
- Imported `app.py` directly (`python -c "import app"`) — succeeded, correctly logged a warning about the missing `GEMINI_API_KEY`, and exposed both the `app` (Flask) and `socketio` objects.
- Booted the server (`python app.py`) and issued `GET /api/v1/health` — received `HTTP 200` with the expected JSON body (`{"status": "online", "gemini_configured": false, ...}` when no key is set).

What was **not** independently verified (requires a real `GEMINI_API_KEY` and a webcam-equipped browser to exercise end-to-end): actual sign-language translation accuracy and the full WebSocket video-frame round trip. The code path was reviewed for correctness but live model output was not evaluated as part of this changelog.
