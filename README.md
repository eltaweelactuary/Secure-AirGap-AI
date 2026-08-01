# Secure-AirGap-AI

A standalone, self-contained Egyptian Sign Language translation and chat assistant, built for secure on-premises / air-gapped deployment.

Built for the **DevOpsDays Cairo 2026 Hackathon** — Theme: *Automate, Accelerate, and Innovate with DevOps & AI*.

> See [`CHANGELOG.md`](./CHANGELOG.md) for the full list of edits, additions, and improvements made relative to the original prototype this project evolved from.

## Why "Air-Gapped"?

This service has exactly **one external dependency**: HTTPS access to the Google Gemini API. There is:
- No service account / Vertex AI project binding
- No dependency on any other internal microservice or third-party SaaS backend
- No persistent storage of user video/images — frames are processed in memory and discarded

This means the entire stack can be deployed inside a network with strict data-sovereignty or firewall constraints, with a single outbound allow-rule to the Gemini API endpoint.

## Architecture

```
Browser (camera + chat UI)
   │  WebSocket (Socket.IO) / REST fallback
   ▼
Flask + Socket.IO app (this repo)
   │  HTTPS (google-genai SDK, API key auth)
   ▼
Google Gemini API (gemini-2.0-flash)
```

- **Auth model:** a single `GEMINI_API_KEY` environment variable — no OAuth flow, no service-account JSON key to manage or leak.
- **Optional access gate:** set `APP_ACCESS_KEY` to require clients to present a shared secret (`X-App-Key` header for REST, `access_key` in the `auth` WebSocket event) before using the API. Leave unset for a fully trusted local network.
- **Defense in depth:** per-client rate limiting (sliding window), a hard payload-size cap (100KB/frame by default) to reject oversized uploads, and frame validation before any data reaches the model.

## Quick Start (Docker Compose — recommended)

```bash
cp .env.example .env
# edit .env and set GEMINI_API_KEY=<your key from https://aistudio.google.com/apikey>

docker compose up --build
```

The app will be available at `http://localhost:8080`.

## Quick Start (local Python)

```bash
python -m venv .venv
.venv\Scripts\activate      # Windows (PowerShell: .venv\Scripts\Activate.ps1)
pip install -r requirements.txt

set GEMINI_API_KEY=your_key_here   # Windows (PowerShell: $env:GEMINI_API_KEY="...")
python app.py
```

## Configuration

All configuration is via environment variables (see `.env.example`):

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `GEMINI_API_KEY` | Yes | — | Google Gemini API key |
| `APP_ACCESS_KEY` | No | *(empty)* | Optional shared secret to gate access |
| `TRANSLATION_MODEL` | No | `gemini-2.0-flash` | Model used for sign translation |
| `CHAT_MODEL` | No | `gemini-2.0-flash` | Model used for the chat assistant |
| `RATE_LIMIT_PER_MIN` | No | `30` | Requests per client per minute |
| `MAX_PAYLOAD_SIZE_BYTES` | No | `100000` | Max size per base64 image frame |
| `MAX_FRAMES_PER_REQUEST` | No | `5` | Max frames per REST translate call |

## API

### `GET /api/v1/health`
Liveness/readiness probe used by Docker `HEALTHCHECK` and orchestrators.

### `POST /api/v1/translate`
REST fallback for clients that cannot use WebSockets.
```json
{ "images_base64": ["data:image/webp;base64,..."] }
```

### WebSocket (`Socket.IO`)
- `auth` → `{ access_key: "..." }` (only required if `APP_ACCESS_KEY` is set)
- `frame` → `{ image: "data:image/webp;base64,..." }`
- `translation_result` ← `{ translation, processing_time_ms, frames_analyzed }`

### `POST /chat`
```json
{ "text": "شكرا" }
```

## Deployment Notes

- The Docker image runs as a **non-root user** and exposes a `HEALTHCHECK`.
- Production entrypoint is `gunicorn` with the `eventlet` worker to support WebSockets under real concurrency.
- Never commit `.env`. It is excluded via `.gitignore`.

## Verified

- Dependencies install cleanly into a fresh virtual environment.
- `app.py` imports without errors and both the Flask app and Socket.IO server initialize correctly.
- The server boots and `GET /api/v1/health` returns `200 OK` with the expected JSON payload.
