# Secure-AirGap-AI — Final English Presentation Script

**Target:** 10 minutes presentation + 5 minutes live demo + 5 minutes Q&A
**Audience:** DevOps, SRE, platform, product, and AI judges

Do not memorize every word. Use the bold sentences as anchors and keep the delivery conversational.

## 0. Before the call

- Run the full preflight from [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md).
- Keep these tabs ready: application, Grafana dashboard, GitHub Actions workflow, and the repository README.
- Keep a 60–90 second screen recording ready, but do not mention it unless a live dependency fails.

## 1. Opening — 45 seconds

> "Good morning, and thank you for the opportunity. I am presenting Secure-AirGap-AI for Team Takamol.
>
> Secure-AirGap-AI recognizes Egyptian Sign Language gestures entirely on the user's device, turns the recognized word into Arabic text, lets the user correct it, and replies with a concise Egyptian-Arabic message — with zero external AI API calls anywhere in the pipeline.
>
> Our goal was not only to make a gesture-recognition feature work. Our goal was to make it deployable, secure, observable, and free of any external dependency that could fail, leak, or run out of quota."

## 2. Problem and impact — 75 seconds

> "Deaf users can face a communication barrier in customer-service journeys. At the same time, many AI prototypes are difficult to operate: they expose secrets, depend on a third-party API's uptime and pricing, have no telemetry, and cannot be reproduced by another team.
>
> We solved both problems together. We used an accessibility workflow as the product value, and an on-device recognition engine plus DevOps discipline as the way to make that workflow trustworthy and dependency-free."

## 3. Explain the architecture honestly — 75 seconds

> "There is no external AI trust boundary to explain in this system, because there is no external AI call. MediaPipe Hands runs fully in the browser, served entirely from our own backend with zero CDN calls; the hand-landmark tensor comparison against our dictionary also runs in the browser.
>
> Only the recognized word — a short text label — ever reaches our own local FastAPI service, which looks it up in a fixed local reply dictionary. No camera frame, video, or biometric data is transmitted anywhere."

## 4. Architecture — 90 seconds

> "The browser runs MediaPipe Hands against the live camera feed and extracts 21 hand landmarks per frame. Those landmarks become a normalized 63-value tensor, which is compared against a small local dictionary using cosine distance.
>
> The closest match under a threshold becomes the recognized word, shown immediately in the UI. The user can edit the accumulated Arabic text before sending it. Our FastAPI service then returns a deterministic local reply — no model inference, no network call beyond the browser-to-backend request itself.
>
> At the same time, Prometheus scrapes application metrics, and Grafana turns those into operational evidence."

## 5. DevSecOps — 90 seconds

> "The runtime is a multi-stage Python image. It runs as a non-root user, has a read-only filesystem, uses a temporary filesystem for runtime scratch space, drops Linux capabilities, and exposes only localhost ports by default.
>
> There is no AI-provider credential to manage, because none exists in this project — nothing to inject, nothing to rotate, nothing that can leak.
>
> On every change, GitHub Actions runs Black, Flake8, Bandit, pytest with coverage, Docker build, and a Trivy vulnerability gate. Only a successful main-branch pipeline can publish to GHCR using GitHub's short-lived GITHUB_TOKEN. A separate, independently guarded workflow deploys our static GitHub Pages demo, which is verified by an automated test to never regain a backend or API-key dependency."

## 6. Why zero external dependency matters — 60 seconds

> "A live demo that depends on an external AI API's uptime, quota, or billing is fragile by construction. We removed that risk entirely: the recognition engine is small, auditable, and runs on the device in front of you.
>
> Extending the gesture dictionary needs no training pipeline — just a new reference tensor and a matching Egyptian-Arabic reply, both reviewable in a pull request."

## 7. Transition to demo — 15 seconds

> "Now I will show the complete user and operator loop in five minutes."

Follow [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md) exactly.

## 8. Close after demo — 45 seconds

> "To summarize: we built an on-device accessibility AI workflow and wrapped it with the delivery and operations practices that make it credible.
>
> The result is a reproducible local stack, zero external secrets, validated inputs, quality gates, and observable runtime signals.
>
> We do not ask you to trust a slide: the repository, pipeline, and dashboard are all part of the demonstration. Thank you, and we welcome your questions."

## 9. Three answers to remember

**Why is there no Gemini or external AI API in this version?**
> "We removed it deliberately. On-device MediaPipe Hands plus a local tensor dictionary gives us gesture recognition with zero external dependency, zero API key, and zero inference cost — a stronger security and reliability story for a live demo."

**How accurate or broad is the on-device recognition?**
> "This is a small, auditable demonstration dictionary of a few canonical hand poses, not a certified Egyptian Sign Language interpreter. Extending it is straightforward and does not require an AI training pipeline."

**Which DORA metrics do you show?**
> "We show deployment-frequency evidence and runtime reliability signals. We do not fabricate lead time, change failure rate, or MTTR without real deployment and incident data."
