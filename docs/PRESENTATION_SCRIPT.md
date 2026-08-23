# Secure-AirGap-AI — Final English Presentation Script

**Target:** 10 minutes presentation + 5 minutes live demo + 5 minutes Q&A
**Audience:** DevOps, SRE, platform, product, and AI judges

Do not memorize every word. Use the bold sentences as anchors and keep the delivery conversational.

## 0. Before the call

- Run the full preflight from [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md).
- Keep these tabs ready: application, Grafana dashboard, GitHub Actions workflow, and the repository README.
- Keep a 60–90 second screen recording ready, but do not mention it unless a live dependency fails.

## 1. Opening — 45 seconds

> “Good morning, and thank you for the opportunity. I am presenting Secure-AirGap-AI for Team Takamol.
>
> Secure-AirGap-AI is a local-first Egyptian Sign Language assistance prototype. It converts a sign into Arabic text, allows the user to correct it, and continues with a concise Arabic customer-service conversation.
>
> Our goal was not only to make an AI feature work. Our goal was to make it deployable, secure, observable, and realistic on a constrained API budget.”

## 2. Problem and impact — 75 seconds

> “Deaf users can face a communication barrier in customer-service journeys. At the same time, many AI prototypes are difficult to operate: they expose secrets, ignore cost control, have no telemetry, and cannot be reproduced by another team.
>
> We combined these two problems. We used an accessibility workflow as the product value, and DevOps discipline as the way to make that workflow trustworthy in a real organization.”

## 3. Explain the honest trust boundary — 75 seconds

> “I want to be precise about the term local-first. The browser workflow, FastAPI service, logs, metrics, Prometheus, Grafana, and Docker runtime execute locally.
>
> Gemini inference still requires controlled outbound HTTPS. We do not claim that this is a fully disconnected inference system. Instead, we minimize the external trust boundary to a direct Gemini call and avoid service accounts, Vertex AI integration, intermediary SaaS backends, or persistent video storage.”

## 4. Architecture — 90 seconds

> “The browser captures a camera frame only when it detects meaningful motion. The FastAPI service validates the data URL, base64 payload, image dimensions, and per-client rate limit before it considers an AI call.
>
> A shared free-tier governor then controls the global Gemini request cadence. Translation results return over an authenticated Socket.IO session. The user can correct the accumulated Arabic text before sending it to the assistant.
>
> At the same time, Prometheus scrapes application metrics, and Grafana turns those into operational evidence.”

## 5. DevSecOps — 90 seconds

> “The runtime is a multi-stage Python image. It runs as a non-root user, has a read-only filesystem, uses a temporary filesystem for runtime scratch space, drops Linux capabilities, and exposes only localhost ports by default.
>
> Gemini credentials are injected at runtime as a Docker secret. For organizations using AWS Secrets Manager, we included a least-privilege retrieval script that writes the local Docker-secret file without printing the key.
>
> On every change, GitHub Actions runs Black, Flake8, Bandit, pytest with coverage, Docker build, and a Trivy vulnerability gate. Only a successful main-branch pipeline can publish to GHCR using GitHub’s short-lived GITHUB_TOKEN.”

## 6. Free-tier resilience — 60 seconds

> “Free-tier API usage is an operational constraint, not an afterthought. A webcam can consume a quota in seconds if it sends every frame.
>
> We intentionally slow the request cadence, share the limit across clients, and make quota protection visible in both the UI and Prometheus. When the system returns a retry response, it is a controlled behavior—not an unexplained failure.”

## 7. Transition to demo — 15 seconds

> “Now I will show the complete user and operator loop in five minutes.”

Follow [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md) exactly.

## 8. Close after demo — 45 seconds

> “To summarize: we built an accessible AI workflow and wrapped it with the delivery and operations practices that make it credible.
>
> The result is a reproducible local stack, protected secrets, validated inputs, free-tier-aware AI behavior, quality gates, and observable runtime signals.
>
> We do not ask you to trust a slide: the repository, pipeline, and dashboard are all part of the demonstration. Thank you, and we welcome your questions.”

## 9. Three answers to remember

**Why is it called local-first if Gemini is remote?**
> “Because the product runtime and observability data plane are local; Gemini is one explicit, controlled inference egress boundary. We do not claim fully offline inference.”

**How do you protect a free Gemini tier?**
> “Motion gating in the browser, server-side request scheduling, a global request ceiling, bounded payloads, and a clear 429 recovery path.”

**Which DORA metrics do you show?**
> “We show deployment-frequency evidence and runtime reliability signals. We do not fabricate lead time, change failure rate, or MTTR without real deployment and incident data.”
