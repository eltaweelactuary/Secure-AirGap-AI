# Secure-AirGap-AI — Judge Q&A Preparation

Use short, precise answers. Do not overclaim model accuracy, the size of the gesture dictionary, or full DORA coverage.

## Architecture and trust boundary

### "Is this really zero-dependency, or is there a hidden AI API somewhere?"

> "There is genuinely no external AI API in this project. Gesture recognition runs entirely in the browser using MediaPipe Hands plus a local tensor dictionary. You can open DevTools Network during recognition and confirm no request leaves the page. The FastAPI backend never receives an image, video frame, or biometric payload — only the matched word label as text."

### "Do you persist camera frames?"

> "No image or video frame ever reaches our backend at all — recognition happens entirely in the browser process. The backend only ever sees a short recognized-word string and free-text chat input, never image data."

### "Why on-device recognition instead of a cloud AI model?"

> "We deliberately removed the earlier cloud-AI dependency. A small, local, auditable tensor dictionary avoids API keys, rate limits, billing, and outages entirely, and every gesture in it can be reviewed as plain code in a pull request."

## Scope and resilience

### "How many gestures does the dictionary support today?"

> "A small demonstration set of canonical hand poses. This is a proof-of-concept dictionary, not a certified Egyptian Sign Language interpreter. Extending it needs no training pipeline — just a new reference tensor and a matching reply."

### "What happens when recognition doesn't match anything?"

> "The UI simply waits for a clearer gesture; there is no error state to recover from because there is no external call that can fail or throttle."

## Security and delivery

### "What secrets does this project manage?"

> "None related to AI. There is no AI-provider key anywhere in source code, the Docker image, or GitHub Actions. The only optional secret is a local `APP_ACCESS_KEY` gate for the chat endpoint, checked with a constant-time comparison."

### "Why use an application access key if there's no AI cost to protect?"

> "It's a simple, optional gate for a shared network so the local reply endpoint isn't open to anyone on the same Wi-Fi. By default the published ports are localhost-only anyway."

### "What happens in CI?"

> "The pipeline runs Black, Flake8, Bandit, pytest with coverage, Docker build, and a Trivy vulnerability gate. Only after success can GitHub Actions publish to GHCR using the short-lived GITHUB_TOKEN. A second, independently guarded workflow deploys our static GitHub Pages demo, and an automated test fails that deployment if the static page ever gains a backend or API-key dependency."

## Impact and evaluation

### "How does this align with the hackathon tracks?"

> "It accelerates AI development with a repeatable, dependency-free backend; it automates operations through Compose, health checks, monitoring, alerts, and CI gates; and it addresses a practical accessibility workflow for customer-service organizations."

### "Which DORA metrics do you demonstrate?"

> "We provide deployment-frequency evidence through successful main-branch image publications and runtime reliability signals through Prometheus. We do not claim lead time, change-failure rate, or MTTR until real deployment and incident events exist to measure them."

### "How accurate is the sign recognition?"

> "This is a high-level prototype with a small demonstration dictionary. We do not claim certification or production-level Egyptian Sign Language accuracy. Production requires evaluation with the deaf community, consent-led data collection, dialect coverage, and a formal benchmark against a much larger sign vocabulary."

## Strong closing line

> "Our innovation is not only the accessibility interaction. It is making that interaction run entirely on the user's device, with nothing to leak, nothing to meter, and everything to audit."
