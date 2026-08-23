# Secure-AirGap-AI — Judge Q&A Preparation

Use short, precise answers. Do not overclaim model accuracy, full air-gapping, or full DORA coverage.

## Architecture and trust boundary

### “Is this really air-gapped when Gemini is remote?”

> “No. The accurate description is local-first with controlled Gemini egress. The application, session, logs, monitoring, and runtime stay local. One explicit outbound HTTPS path carries the minimum inference payload directly to Gemini. A future provider adapter can replace Gemini with a local model for true zero-egress inference.”

### “Do you persist camera frames?”

> “No. The service decodes frames in memory, validates them, sends the minimum required payload for inference, and discards them. It does not use a database or write image content into application logs.”

### “Why Gemini instead of a fully local model?”

> “For the hackathon prototype, Gemini provides a practical multimodal baseline with a simple API. We deliberately isolated inference in one backend boundary so that a local vision-language model can replace it later without changing the UI, observability, security controls, or delivery path.”

## Free tier and resilience

### “What prevents the camera from exhausting the free tier?”

> “Two layers. The browser sends frames only after meaningful motion, and the backend uses a shared quota governor with a minimum interval and request-per-minute ceiling. A quota event becomes an observable, recoverable 429—not a hidden retry storm.”

### “What happens when Gemini is unavailable?”

> “The UI gets a clear retry message, the event is counted in Prometheus, and the operator can see it in Grafana. The typed correction and chat demonstration remain available as the presentation fallback.”

## Security and delivery

### “How do you manage the Gemini key?”

> “For Docker, the key is mounted as a runtime secret file. It is not in source code, the image, or GitHub Actions. The repository includes an optional AWS Secrets Manager retrieval script for a least-privilege local secret-preparation workflow.”

### “Why use an application access key?”

> “It is an optional additional gate for a shared network. It is checked with a constant-time comparison on both REST endpoints and the initial Socket.IO handshake. By default the published ports are localhost-only.”

### “What happens in CI?”

> “The pipeline runs Black, Flake8, Bandit, pytest with coverage, Docker build, and a Trivy vulnerability gate. Only after success can GitHub Actions publish to GHCR using the short-lived GITHUB_TOKEN. Gemini credentials are intentionally absent from CI.”

## Impact and evaluation

### “How does this align with the hackathon tracks?”

> “It accelerates AI development through a repeatable backend and free-tier controls; it automates operations through Compose, health checks, monitoring, alerts, and CI gates; and it addresses a practical accessibility workflow for customer-service organizations.”

### “Which DORA metrics do you demonstrate?”

> “We provide deployment-frequency evidence through successful main-branch image publications and runtime reliability signals through Prometheus. We do not claim lead time, change-failure rate, or MTTR until real deployment and incident events exist to measure them.”

### “How accurate is the sign recognition?”

> “This is a high-level prototype. We do not claim certification or production-level Egyptian Sign Language accuracy. Production requires evaluation with the deaf community, consent-led data collection, dialect coverage, and a formal benchmark.”

## Strong closing line

> “Our innovation is not only the AI interaction. It is making that interaction testable, governed, reproducible, observable, and honest about its operational boundaries.”
