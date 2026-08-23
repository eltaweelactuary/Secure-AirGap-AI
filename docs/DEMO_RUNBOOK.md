# Secure-AirGap-AI — Pre-final Live Demo Runbook

## Judge narrative (90 seconds)

> **Secure-AirGap-AI is a local-first accessibility service for Egyptian Sign Language.**
> The browser, FastAPI service, operational telemetry, Prometheus, Grafana, and logs run on one local machine. Only the minimum inference payload crosses a controlled outbound path directly to Gemini; frames are never persisted by our application. We combine inclusive AI with a deployable, observable, and security-aware operating model.

## Before judges join (15 minutes)

1. Confirm Docker Desktop is running and you are signed in to GitHub in a browser.
2. Create a Google AI Studio API key that is allowed for the selected free-tier model.
3. Prepare the local Docker secret, **without placing the key in Git or chat**:

   ```powershell
   New-Item -ItemType Directory -Force .secrets
   Set-Content -NoNewline .secrets/gemini_api_key "YOUR_GEMINI_API_KEY"
   ```

   Or use AWS Secrets Manager with least-privilege AWS credentials:

   ```powershell
   .\scripts\fetch_secret_from_aws.ps1 -SecretId secure-airgap-ai/gemini-api-key -Region eu-central-1
   ```

4. Copy `.env.example` to `.env`; set a unique `GF_SECURITY_ADMIN_PASSWORD`. For a private laptop-only demo, leave `APP_ACCESS_KEY` empty. For a shared network, set a strong value and enter it into the UI when prompted.
5. Start the stack:

   ```powershell
   docker compose up --build -d
   ```

6. Validate before presenting:

   ```powershell
   Invoke-RestMethod http://localhost:8080/api/v1/health
   Start-Process http://localhost:8080
   Start-Process http://localhost:3000
   ```

7. Open Grafana and select **Secure-AirGap-AI — Observability Dashboard**. Generate two or three translations so the charts contain data.
8. Keep one browser tab open at GitHub Actions showing the latest successful pipeline run.

## Five-minute live demo flow

| Time | What to show | What to say |
|---|---|---|
| 0:00–0:30 | UI and camera | “The user signs naturally. Frames are motion-gated in the browser, resized, validated, and processed in memory.” |
| 0:30–1:20 | Sign one clear supported phrase; edit/send text | “A controlled Gemini call translates the gesture. The Arabic text can be corrected before a concise customer-service reply.” |
| 1:20–2:10 | Grafana latency, request, and error panels | “This is not just a chatbot. We expose request latency, AI latency, error rates, WebSocket connections, and free-tier protection events.” |
| 2:10–3:00 | Docker Compose and `/api/v1/health` | “The application, Prometheus, and Grafana launch through one reproducible Compose command. The service runs as a non-root user with a read-only filesystem.” |
| 3:00–4:00 | GitHub Actions | “Every change runs formatting, SAST, tests, image build, and vulnerability scanning before an image is published using the short-lived GitHub Actions token.” |
| 4:00–5:00 | Security/impact closing | “We avoid persistent video storage, keep secrets out of images and Git, and cap global Gemini usage to protect the free-tier demo from an uncontrolled camera loop.” |

## Demo phrases

Rehearse only gestures the model recognizes reliably. Keep a typed fallback ready:

- `مساعدة` — show customer-service intent.
- `شكراً` — show short sign translation.
- `أريد مساعدة` — show correction/accumulation then chat.

Do not claim certified Egyptian Sign Language accuracy. Present this as a high-level prototype requiring community-led dataset evaluation before production use.

## Contingencies

| Failure | Recovery statement/action |
|---|---|
| Gemini returns 429 | “The free-tier guard intentionally protects quota. The dashboard records that event.” Wait for the displayed retry time, then use the typed chat fallback. |
| Camera permission issue | Use the typed sentence box to demonstrate the chat and switch to a 60–90 second backup screen recording. |
| Internet/CDN unavailable | Explain that controlled Gemini egress is required by the selected inference provider; show the local FastAPI health, Compose configuration, and recorded end-to-end demo. |
| Grafana empty | Generate one chat and one translation, wait 10 seconds for the Prometheus scrape, refresh the dashboard. |
| Docker issue | Run the application locally with `python app.py` and use the recorded Grafana evidence. |

## Honest DORA positioning

The current prototype demonstrates **deployment frequency evidence** via GitHub Actions history and runtime reliability indicators via Prometheus. It does not fabricate lead time, change-failure rate, or MTTR. The production roadmap is to emit deployment events and integrate incident/recovery timestamps so all four DORA metrics are measured from real data.
