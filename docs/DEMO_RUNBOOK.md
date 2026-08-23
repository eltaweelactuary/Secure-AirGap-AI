# Secure-AirGap-AI — Pre-final Live Demo Runbook

## Judge narrative (90 seconds)

> **Secure-AirGap-AI is an on-device accessibility service for Egyptian Sign Language.**
> Gesture recognition runs entirely inside the user's browser using MediaPipe Hands and a local tensor dictionary — no image, video frame, or biometric data is ever sent to any server. The FastAPI platform around it handles authentication, rate limiting, structured logs, and a local rule-based Egyptian-Arabic reply engine. There is no external AI API, no API key, and no ongoing inference cost anywhere in this system.

## Before judges join (10 minutes)

1. Confirm Docker Desktop is running.
2. Copy `.env.example` to `.env`; set a unique `GF_SECURITY_ADMIN_PASSWORD`. For a private laptop-only demo, leave `APP_ACCESS_KEY` empty. For a shared network, set a strong value and enter it into the UI when prompted.
3. There is no AI-provider key to prepare — skip straight to starting the stack:

   ```powershell
   docker compose up --build -d
   ```

4. Validate before presenting:

   ```powershell
   Invoke-RestMethod http://localhost:8080/api/v1/health
   Start-Process http://localhost:8080
   Start-Process http://localhost:3000
   ```

5. Open Grafana and select **Secure-AirGap-AI — Observability Dashboard**. Send a couple of chat messages so the charts contain data.
6. Keep one browser tab open at GitHub Actions showing the latest successful pipeline run.
7. Open browser DevTools (F12) → Network tab, ready to show it stays empty during gesture recognition.

## Five-minute live demo flow

| Time | What to show | What to say |
|---|---|---|
| 0:00–0:30 | UI and camera | "The user signs naturally. MediaPipe Hands extracts landmarks locally, entirely inside this browser tab." |
| 0:30–1:20 | Sign one clear supported gesture; show DevTools Network staying empty | "Recognition and the tensor-dictionary match both run on-device. No image or video ever leaves this page." |
| 1:20–2:10 | Edit/send text; show local reply | "The recognized word is editable before it triggers a deterministic, zero-cost local reply — no AI model call." |
| 2:10–2:50 | Grafana latency, request, and error panels | "We expose request latency, error rates, and reply-match statistics — real runtime signals, not a chatbot facade." |
| 2:50–3:40 | Docker Compose and `/api/v1/health` | "The application, Prometheus, and Grafana launch through one reproducible Compose command. The service runs as a non-root user with a read-only filesystem, and there is no AI secret to mount." |
| 3:40–4:40 | GitHub Actions | "Every change runs formatting, SAST, tests, image build, and vulnerability scanning before an image is published using the short-lived GitHub Actions token. A second guarded workflow deploys our static GitHub Pages demo." |
| 4:40–5:00 | Closing | "Zero external AI dependency means zero secrets to leak and zero quota to run out of — a stronger reliability story for a live demo." |

## Demo gestures

Rehearse only the gestures in the built-in dictionary (`GESTURE_DICTIONARY` in `index.html`):

- Open hand → recognized as `سلام`.
- Thumbs-up → recognized as `تمام`.
- Closed fist → recognized as `لا`.
- Partially open hand → recognized as `مساعدة`.

Do not claim certified Egyptian Sign Language accuracy. Present this as a high-level prototype with a small, extensible demonstration dictionary.

## Contingencies

| Failure | Recovery statement/action |
|---|---|
| Recognition does not match | State that the threshold is intentionally conservative for reliability; retry once with a clearer gesture, then use the typed text box. |
| Camera permission issue | Use the typed sentence box to demonstrate the local reply engine and dashboard, then switch to a 60–90 second backup screen recording. |
| Docker image not yet built | The MediaPipe runtime is vendored in the image (`static/mediapipe/`), so there is no CDN call at page-load time to fail. Run `docker compose up --build` ahead of time with internet available; after that, the stack runs with zero runtime egress. |
| Grafana empty | Send one chat message, wait 10 seconds for the Prometheus scrape, refresh the dashboard. |
| Docker issue | Run the application locally with `python app.py` and use the recorded Grafana evidence. |

## Honest DORA positioning

The current prototype demonstrates **deployment frequency evidence** via GitHub Actions history and runtime reliability indicators via Prometheus. It does not fabricate lead time, change-failure rate, or MTTR. The production roadmap is to emit deployment events and integrate incident/recovery timestamps so all four DORA metrics are measured from real data, alongside growing the on-device gesture dictionary with community-validated signs.
